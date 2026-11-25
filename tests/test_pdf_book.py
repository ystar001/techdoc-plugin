"""책 조판 PDF (v1.12-d1 — F90 부분 대응, F84② 책갈피).

조립·후처리·분권·프로필은 브라우저 없이 합성 PDF로 항상 시험한다. 실제 인쇄(Playwright chromium)가
필요한 시험은 브라우저가 없으면 사유를 밝히고 건너뛴다. 원본·배포본 두 벌은 d2 몫이다.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="pypdf 미설치 — pip install techdoc-plugin[pdf]")
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject

from techdoc_core.design.tokens import load_tokens
from techdoc_core.render.ir import IRBook, IRChapter, IRPart, IRSection
from techdoc_core.renderers import pdf_book as pb
from techdoc_core.renderers.pdf_book import (
    PdfBookExporter,
    PdfUnavailableError,
    inspect_pdf,
    load_pdf_profile,
    place_blanks,
    split_volumes,
)

# ── 합성 입력 ────────────────────────────────────────────────────


def _card(d: Path, cid: str, title: str, body: str, sec2: str = "") -> None:
    sections = {"s1": {"title": "개요", "body": body}}
    if sec2:
        sections["s2"] = {"title": "세부", "body": sec2}
    card = {"card_id": cid, "title": title, "sections": sections}
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


_PARA = ("노지 스마트농업 기술은 관측·판단·실행의 고리를 현장에 맞게 잇는 체계이며, 이 문단은 "
         "본문 글자 크기를 실측하기 위한 합성 문단이다. 같은 글을 여러 번 이어 본문 글자가 다른 "
         "글자보다 많게 한다. ")


def _sample_cards(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    body = (_PARA * 6) + "\n\n*핵심 정의*는 기울임 대신 굵기로 강조한다."
    _card(d, "1.1", "관측 체계", body, _PARA * 4)
    _card(d, "1.2", "판단 체계", body)
    _card(d, "2.1", "실행 체계", body, _PARA * 3)
    _card(d, "A-1", "별첨 사례", body)


def _webbook(tmp: Path):
    from techdoc_core.renderers.webbook import WebbookExporter

    cards = tmp / "cards"
    _sample_cards(cards)
    wb = tmp / "wb"
    ex = WebbookExporter()
    ex.export(cards, wb, title="합성 기술보고서")
    book = ex.last_book
    book.title = "합성 기술보고서"
    return wb, book, ex.last_page_urls


def _require_browser() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright 미설치 — 실측 시험 건너뜀")
    try:
        with sync_playwright() as p:
            p.chromium.launch().close()
    except Exception as e:
        pytest.skip(f"chromium을 띄우지 못함 — {e}")


def _build(tmp: Path, kind: str):
    _require_browser()
    wb, book, urls = _webbook(tmp)
    tokens = load_tokens(theme="light")
    out = tmp / "out" / "book.pdf"
    try:
        rep = PdfBookExporter(tokens, load_pdf_profile(kind)).export(wb, book, out,
                                                                     page_urls=urls)
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    return out, rep, tokens


@pytest.fixture(scope="module")
def tech(tmp_path_factory):
    return _build(tmp_path_factory.mktemp("tech"), "tech_report")


@pytest.fixture(scope="module")
def method(tmp_path_factory):
    return _build(tmp_path_factory.mktemp("method"), "methodology")


def _blank_pdf(path: Path, n: int) -> Path:
    w = PdfWriter()
    for _ in range(n):
        w.add_blank_page(width=595, height=842)
    with open(path, "wb") as f:
        w.write(f)
    return path


def _outline_spec():
    return [
        pb.OutlineItem("차례", 1, 1),
        pb.OutlineItem("본문", 1, 2),
        pb.OutlineItem("1.1 관측 체계", 2, 2),
        pb.OutlineItem("개요", 3, 2),
        pb.OutlineItem("세부", 3, 3),
        pb.OutlineItem("1.2 판단 체계", 2, 4),
    ]


def _finalize(src: Path, dst: Path, **kw):
    args = dict(title="합성 보고서", outline=_outline_spec(), front_pages=2,
                source_hash="sha256:" + "ab" * 32)
    args.update(kw)
    pb.finalize_pdf(src, dst, **args)
    return PdfReader(dst)


def _levels(reader: PdfReader) -> list[int]:
    out: list[int] = []

    def walk(items, depth):
        for it in items:
            if isinstance(it, list):
                walk(it, depth + 1)
            else:
                out.append(depth)
    walk(reader.outline, 1)
    return out


# ── 프로필 ───────────────────────────────────────────────────────


def test_pdf_profiles_by_kind():
    """기본 tech_report는 빈 쪽·간지·분권 없음, 책 꼴 methodology만 책 관례(Review Focus 6)."""
    t = load_pdf_profile("tech_report")
    assert (t.chapter_start, t.dividers, t.volume_max_pages, t.blank_pages) == \
        ("any", False, None, False)
    m = load_pdf_profile("methodology")
    assert (m.chapter_start, m.dividers, m.volume_max_pages, m.blank_pages) == \
        ("odd", True, 1000, True)
    assert "Q8-061" in m.layout_rules  # kind.yaml 주석이던 책 조판 규칙이 실제로 읽힌다
    # 프로필이 없는 문서 종류는 tech_report 기본
    assert load_pdf_profile("policy_report").chapter_start == "any"


def test_pdf_profile_rejects_bad_values(tmp_path):
    p = tmp_path / "pdf_profile.yaml"
    p.write_text("schema: techdoc-pdf-profile/1\nchapter_start: left\n", encoding="utf-8")
    with pytest.raises(ValueError, match="chapter_start"):
        pb.read_pdf_profile(p)


# ── 빈 쪽·분권 (순수 함수) ─────────────────────────────────────────


def test_place_blanks_odd_start():
    """장 시작 면이 짝수 쪽(왼쪽)에 떨어지면 그 앞에 빈 쪽 — 뒤 단위는 한 쪽씩 밀린다."""
    units = [("title", True), ("toc", True), ("c1", True), ("c2", True), ("c3", False)]
    first = {"title": 0, "toc": 1, "c1": 2, "c2": 4, "c3": 7}
    blanks, final = place_blanks(units, first)
    assert blanks == ["toc", "c1"]  # toc: 쪽 1(0부터) = 2쪽 → 빈 쪽, 그 뒤 c1이 3→4쪽
    assert all(final[k] % 2 == 0 for k, recto in units if recto)
    assert final["c3"] == 9


def test_place_blanks_any_start_adds_nothing():
    units = [("title", False), ("c1", False), ("c2", False)]
    blanks, final = place_blanks(units, {"title": 0, "c1": 1, "c2": 4})
    assert blanks == [] and final == {"title": 0, "c1": 1, "c2": 4}


def test_volume_split_at_part_boundary():
    """분권은 부 경계 — 작은 쪽이 30% 미만이면 장 경계(상한으로 글을 자르지 않고 나눌 자리만 정함)."""
    chaps = [("A", "1.1", 0), ("A", "1.2", 150), ("A", "1.3", 300),
             ("B", "2.1", 450), ("B", "2.2", 700), ("B", "2.3", 850)]
    cuts, kind = split_volumes(chaps, total_pages=1000, max_pages=600)
    assert (cuts, kind) == ([3], "부")
    lopsided = [("A", "1.1", 0), ("B", "2.1", 100), ("B", "2.2", 450), ("B", "2.3", 600),
                ("B", "2.4", 800)]
    cuts, kind = split_volumes(lopsided, total_pages=1000, max_pages=600)
    assert kind == "장" and cuts == [2]  # 부 경계(100쪽, 10%)는 30% 미만 → 반에 가까운 장 경계
    assert split_volumes(chaps, total_pages=1000, max_pages=None) == ([], "")
    assert split_volumes(chaps, total_pages=500, max_pages=600) == ([], "")


# ── 후처리 (합성 PDF, 브라우저 없이) ───────────────────────────────


def test_f84_outline_three_levels_synthetic(tmp_path):
    r = _finalize(_blank_pdf(tmp_path / "a.pdf", 5), tmp_path / "b.pdf")
    assert sorted(set(_levels(r))) == [1, 2, 3]
    assert len(_levels(r)) == len(_outline_spec())


def test_f90_page_layout_two_page_right_synthetic(tmp_path):
    r = _finalize(_blank_pdf(tmp_path / "a.pdf", 5), tmp_path / "b.pdf")
    assert r.trailer["/Root"]["/PageLayout"] == "/TwoPageRight"
    labels = r.page_labels
    assert labels[:3] == ["i", "ii", "1"] and labels[4] == "3"


def test_f90_title_metadata_synthetic(tmp_path):
    r = _finalize(_blank_pdf(tmp_path / "a.pdf", 3), tmp_path / "b.pdf")
    assert r.metadata.title == "합성 보고서"
    assert bool(r.trailer["/Root"]["/ViewerPreferences"]["/DisplayDocTitle"]) is True


def test_pdf_metadata_deterministic(tmp_path, monkeypatch):
    """메타 시각은 벽시계가 아니라 SOURCE_DATE_EPOCH 또는 IR 원천 해시에서 — 두 번 만들어도 같은 바이트."""
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    src = _blank_pdf(tmp_path / "a.pdf", 4)
    _finalize(src, tmp_path / "b1.pdf")
    _finalize(src, tmp_path / "b2.pdf")
    b1, b2 = (tmp_path / "b1.pdf").read_bytes(), (tmp_path / "b2.pdf").read_bytes()
    assert hashlib.sha256(b1).digest() == hashlib.sha256(b2).digest()
    date1 = PdfReader(tmp_path / "b1.pdf").metadata["/CreationDate"]
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    _finalize(src, tmp_path / "b3.pdf")
    date3 = PdfReader(tmp_path / "b3.pdf").metadata["/CreationDate"]
    assert date3.startswith("D:20231114") and date1 != date3
    # 원천 해시가 다르면 시각도 다르다(해시에서 정한 고정값)
    monkeypatch.delenv("SOURCE_DATE_EPOCH")
    _finalize(src, tmp_path / "b4.pdf", source_hash="sha256:" + "cd" * 32)
    assert PdfReader(tmp_path / "b4.pdf").metadata["/CreationDate"] != date1


def test_f90_type3_counted(tmp_path):
    """점검이 Type3 글꼴을 센다 — 합성 PDF에 Type3 글꼴 하나를 넣으면 1."""
    src = _blank_pdf(tmp_path / "a.pdf", 1)
    w = PdfWriter(clone_from=src)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type3")})
    w.pages[0][NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/T3"): w._add_object(font)})})
    with open(tmp_path / "t3.pdf", "wb") as f:
        w.write(f)
    assert inspect_pdf(tmp_path / "t3.pdf")["type3_fonts"] == 1
    assert inspect_pdf(src)["type3_fonts"] == 0


def test_f90_no_synthetic_italic_korean_quote_css():
    """P21 — 인쇄 CSS는 em·인용의 꼴을 토큰 quote.style에서 읽고, 그 값은 기울임이 아니다."""
    css = (pb.ASSETS_DIR / "print.css").read_text(encoding="utf-8")
    assert re.search(r"em[^{]*\{[^}]*font-style:\s*var\(--tok-quote-style\)", css)
    t = load_tokens()
    assert t.get("quote.style") not in ("italic", "oblique")


def test_print_css_has_no_design_literals():
    from scripts.check_design_literals import scan

    hits = scan([pb.ASSETS_DIR / "print.css", Path(pb.__file__)])
    assert hits == []


def test_page_bodies_rewrite_links_and_ids(tmp_path):
    """쪽 본문 잇기 — id는 쪽 접두, 다른 쪽 링크는 그 쪽 앵커로, 자원은 절대 URI."""
    wb = tmp_path / "wb"
    (wb / "P").mkdir(parents=True)
    (wb / "P" / "fig.png").write_bytes(b"x")
    page = ('<main class="article" id="main">\n<h1 id="t">제목</h1>'
            '<p><a href="#s">절</a> <a href="../references.html#ref-3">(김, 2020)</a> '
            '<a href="../contents.html">목차</a> <img src="fig.png"></p><h2 id="s">절</h2>\n'
            '<nav class="pager"><a href="x.html">다음</a></nav>\n</main>')
    (wb / "P" / "a.html").write_text(page, encoding="utf-8")
    (wb / "references.html").write_text(
        '<main class="article" id="main">\n<h1 id="r">참고문헌</h1><li id="ref-3">김</li>\n</main>',
        encoding="utf-8")
    pages = pb.collect_pages(wb, ["P/a.html", "references.html"])
    a = pages[0].body
    assert 'id="p0-t"' in a and 'href="#p0-s"' in a and 'href="#p1-ref-3"' in a
    assert "pager" not in a and 'href="../contents.html"' not in a
    assert (wb / "P" / "fig.png").resolve().as_uri() in a
    assert pages[0].sections == [("p0-s", "절")]


# ── 실측 (브라우저) ──────────────────────────────────────────────


def test_f90_body_pt_equals_token(tech):
    _out, rep, tokens = tech
    assert rep.body_pt_mode == pytest.approx(tokens.pt("print.size.body"), abs=0.05)
    assert rep.body_share > 0.5


def test_f90_chapter_start_follows_profile(tech, method):
    _, t, _ = tech
    assert t.blank_pages == 0 and t.dividers == 0  # 기본: 빈 쪽·간지 없음
    _, m, _ = method
    assert m.chapter_start_wrong == []
    assert m.dividers == 2 and m.chapter_starts and all(p % 2 == 1 for p in m.chapter_starts)


def test_f84_outline_three_levels(tech):
    out, rep, _ = tech
    levels = _levels(PdfReader(out))
    assert sorted(set(levels)) == [1, 2, 3]
    assert rep.outline_count == len(levels)


def test_f90_toc_links_exist(tech):
    out, rep, _ = tech
    assert rep.link_count >= 4  # 장 4개(1.1·1.2·2.1·A-1)로 가는 차례 링크
    r = PdfReader(out)
    toc_links = [a for a in (r.pages[rep.toc_page].get("/Annots") or [])
                 if a.get_object().get("/Subtype") == "/Link"]
    assert len(toc_links) >= 4


def test_f90_page_layout_two_page_right(tech):
    out, _, _ = tech
    r = PdfReader(out)
    assert r.trailer["/Root"]["/PageLayout"] == "/TwoPageRight"
    assert r.page_labels[0] == "i" and "1" in r.page_labels


def test_f90_title_metadata(tech):
    out, rep, _ = tech
    assert rep.title_meta and PdfReader(out).metadata.title == "합성 기술보고서"


def test_f90_type3_zero(tech):
    _, rep, _ = tech
    assert rep.type3_fonts == 0


def test_f90_no_synthetic_italic_korean_quote(tech):
    """한글 `em`이 합성 기울임(글자 행렬 기울기)으로 찍히지 않는다."""
    _, rep, _ = tech
    assert rep.synthetic_italic == 0


def test_f90_overflow_detected(tmp_path):
    """P01 — overflow:hidden 상자 안에서 글이 넘치면(잘린 글자) 보고된다."""
    _require_browser()
    wb = tmp_path / "wb"
    (wb / "P").mkdir(parents=True)
    body = ('<h1 id="t">넘침</h1><p>정상 문단.</p>'
            '<div class="clip" style="overflow:hidden;width:3em;white-space:nowrap">'
            '잘려서 보이지 않는 아주 긴 한글 글자열</div>')
    (wb / "P" / "a.html").write_text(
        f'<main class="article" id="main">\n{body}\n</main>', encoding="utf-8")
    book = IRBook("넘침 시험", [IRPart("P", "부", [IRChapter("1", "넘침", "md/1.md",
                                                           [IRSection("1.s1", "x", "x")])])],
                  [], {}, [], "sha256:" + "00" * 32)
    try:
        rep = PdfBookExporter(load_tokens(), load_pdf_profile("tech_report")).export(
            wb, book, tmp_path / "o.pdf", page_urls=["P/a.html"])
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    assert rep.overflow and "clip" in rep.overflow[0]["selector"]


def test_pdf_report_written(tech):
    out, _rep, _ = tech
    data = json.loads((out.parent / "pdf_report.json").read_text(encoding="utf-8"))
    for key in ("pages", "body_pt_mode", "body_share", "type3_fonts", "title_meta",
                "outline_count", "link_count", "chapter_start_wrong", "overflow"):
        assert key in data
    assert data["kind"] == "tech_report"


def test_pdf_book_deterministic(tech, tmp_path):
    """G13 — 같은 입력이면 같은 PDF 바이트(Chromium 출력 + 고정 메타·식별자)."""
    out, _rep, _t = tech
    again, _r2, _t2 = _build(tmp_path, "tech_report")
    assert hashlib.sha256(out.read_bytes()).hexdigest() == \
        hashlib.sha256(again.read_bytes()).hexdigest()


def test_render_cli_pdf_uses_project_kind(tmp_path, monkeypatch, capsys):
    """`render --pdf --project`가 설정 kind의 프로필(methodology = 홀수 시작·간지)로 찍는다."""
    _require_browser()
    from scripts import render

    cards = tmp_path / "cards"
    _sample_cards(cards)
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "techdoc.project.yaml").write_text("kind: methodology\n", encoding="utf-8")
    out = tmp_path / "o"
    monkeypatch.setattr("sys.argv", ["render", "--pdf", "--cards-dir", str(cards), "-o", str(out),
                                     "--title", "명령줄 시험", "--project", str(proj),
                                     "--gate", "off"])
    code = render.main()
    rep = json.loads((out / "pdf" / "pdf_report.json").read_text(encoding="utf-8"))
    if code == 2:
        pytest.skip("PDF 인쇄 불가")
    assert code == 0 and rep["kind"] == "methodology" and rep["dividers"] == 2
    assert rep["chapter_start_wrong"] == []
    assert (out / "pdf" / "명령줄 시험.pdf").is_file()
