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


_PARA = ("스마트시티 교통 기술은 관측·판단·실행의 고리를 현장에 맞게 잇는 체계이며, 이 문단은 "
         "본문 글자 크기를 실측하기 위한 합성 문단이다. 같은 글을 여러 번 이어 본문 글자가 다른 "
         "글자보다 많게 한다. ")


def _sample_cards(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    body = (_PARA * 6) + "\n\n*핵심 정의*는 기울임 대신 굵기로 강조한다."
    fig = "\n\n```mermaid\ngraph LR\n  A[관측] --> B[판단]\n```\n\n*그림 1. 관측과 판단*"
    _card(d, "1.1", "관측 체계", body + fig, _PARA * 16)  # 두 쪽 이상 — 장 첫 쪽·이은 쪽 머리글 시험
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
    assert (t.chapter_start, t.dividers, t.volume_max_pages, t.blank_pages, t.recto_level) == \
        ("any", False, None, False, "none")
    m = load_pdf_profile("methodology")
    # 홀수 시작은 부·간지 단위(장마다 빈 쪽을 넣지 않음), 분권 쪽 수는 시리즈 층 몫(토큰 결정 노트)
    assert (m.chapter_start, m.dividers, m.volume_max_pages, m.blank_pages, m.recto_level) == \
        ("odd", True, None, True, "part")
    assert "Q8-061" in m.layout_rules  # kind.yaml 주석이던 책 조판 규칙이 실제로 읽힌다
    # 프로필이 없는 문서 종류는 tech_report 기본
    assert load_pdf_profile("policy_report").chapter_start == "any"


def test_pdf_profile_series_layer_sets_volume_pages(tmp_path):
    """분권 쪽 수(1,000)는 시리즈 층 pdf_profile.yaml이 준다 — 문서 종류 값을 키마다 덮는다."""
    from techdoc_core.qc.config import load_config

    series = tmp_path / "series"
    series.mkdir()
    (series / "pdf_profile.yaml").write_text(
        "schema: techdoc-pdf-profile/1\nvolume_max_pages: 1000\n", encoding="utf-8")
    (tmp_path / "techdoc.project.yaml").write_text(
        "kind: methodology\nseries: series\n", encoding="utf-8")
    p = load_pdf_profile(config=load_config(tmp_path))
    assert (p.kind, p.volume_max_pages, p.chapter_start, p.dividers) == \
        ("methodology", 1000, "odd", True)


def test_pdf_profile_rejects_bad_values(tmp_path):
    p = tmp_path / "pdf_profile.yaml"
    p.write_text("schema: techdoc-pdf-profile/1\nchapter_start: left\n", encoding="utf-8")
    with pytest.raises(ValueError, match="chapter_start"):
        pb.read_pdf_profile(p)
    p.write_text("schema: techdoc-pdf-profile/1\nrecto_level: section\n", encoding="utf-8")
    with pytest.raises(ValueError, match="recto_level"):
        pb.read_pdf_profile(p)


def _ir_two_parts(labels: dict | None):
    chs = [IRChapter(cid, cid, f"md/{cid}.md") for cid in ("1.1", "1.2", "2.1")]
    parts = [IRPart("body", "본문", chs), IRPart("appendix", "별첨",
                                                [IRChapter("A-1", "A-1", "md/A-1.md")])]
    front = {"chapter_labels": labels} if labels else {}
    book = IRBook("책", parts, [], front, [], "sha256:" + "00" * 32)
    pages = [pb.PageBody(f"{i}.html", i, "", t) for i, t in enumerate(["1.1", "1.2", "2.1", "A-1"])]
    return book, pages


def _recto(units) -> list[str]:
    return [u.key for u in units if u.recto and not u.front]


def test_plan_units_recto_level():
    """recto_level — part: 간지·부 첫 장만 홀수 시작 / chapter: 독자가 보는 장(routing `chapters` 층)
    첫 쪽, 층 라벨이 없으면 부 단위 / none: 없음. 장(카드 묶음)마다 빈 쪽을 넣지 않는다."""
    book, pages = _ir_two_parts(None)
    part = pb.PdfProfile(kind="x", chapter_start="odd", dividers=True, recto_level="part")
    assert _recto(pb.plan_units(book, pages, part, "책")) == ["u-part-1", "u-part-2"]
    nodiv = pb.PdfProfile(kind="x", chapter_start="odd", dividers=False, recto_level="part")
    assert _recto(pb.plan_units(book, pages, nodiv, "책")) == ["pg-0", "pg-3"]
    chap = pb.PdfProfile(kind="x", chapter_start="odd", dividers=False, recto_level="chapter")
    assert _recto(pb.plan_units(book, pages, chap, "책")) == ["pg-0", "pg-3"]  # 라벨 없음 → 부 단위
    book_l, pages_l = _ir_two_parts({"1": "제1장 관측", "2": "제2장 실행"})
    assert _recto(pb.plan_units(book_l, pages_l, chap, "책")) == ["pg-0", "pg-2", "pg-3"]
    none = pb.PdfProfile(kind="x", chapter_start="odd", dividers=True, recto_level="none")
    assert _recto(pb.plan_units(book, pages, none, "책")) == []
    anyp = pb.PdfProfile(kind="x", chapter_start="any", dividers=True, recto_level="part")
    assert _recto(pb.plan_units(book, pages, anyp, "책")) == []


def test_skew_uses_combined_matrix():
    """합성 기울임 판별은 글자 행렬(tm)과 그래픽 행렬(cm)을 합친 행렬로 — 어느 쪽에 기울기가 있어도 잡는다."""
    upright_cm = [0.75, 0, 0, -0.75, 0, 800]
    assert not pb.is_skewed(upright_cm, [1, 0, 0, -1, 10, 20])
    assert pb.is_skewed(upright_cm, [1, 0, 0.25, -1, 10, 20])
    assert pb.is_skewed([0.75, 0, 0.2, -0.75, 0, 800], [1, 0, 0, -1, 10, 20])
    # 90° 돌린 글은 기울임이 아니다
    assert not pb.is_skewed([0, 0.75, -0.75, 0, 0, 0], [1, 0, 0, 1, 0, 0])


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
    assert t.blank_ratio == 0.0
    _, m, _ = method
    assert m.chapter_start_wrong == []
    # 홀수 시작은 간지(부) 단위 — 장마다 빈 쪽을 넣지 않는다
    assert m.dividers == 2 and m.recto_starts and all(p % 2 == 1 for p in m.recto_starts)
    assert len(m.recto_starts) == 2 + 3  # 간지 2 + 반표제지·표제지·차례
    assert m.blank_ratio == pytest.approx(m.blank_pages / m.pages, abs=1e-4)
    assert m.blank_pages <= len(m.recto_starts)  # 홀수 시작 단위마다 많아야 빈 쪽 하나


def _texts(path: Path) -> list[str]:
    return [p.extract_text() or "" for p in PdfReader(path).pages]


def test_f90_chapter_first_page_has_no_running_head(tech):
    """장 첫 쪽에는 머리글(장 제목·책 제목)을 찍지 않는다 — 본문 제목과 겹쳐 보인다. 이은 쪽에는 찍는다."""
    out, rep, _ = tech
    texts = _texts(out)
    first = rep.chapter_starts[0] - 1  # 1.1 (인쇄 쪽 번호 1부터)
    assert texts[first].count("1.1 — 관측 체계") == 1  # 본문 제목만, 머리글 없음
    assert "합성 기술보고서" not in texts[first]
    nxt = texts[first + 1]  # 1.1이 두 쪽 이상 — 이은 쪽은 머리글(왼쪽 쪽 = 책 제목)
    assert "합성 기술보고서" in nxt or "1.1 — 관측 체계" in nxt


def test_f90_no_screen_only_text(tech):
    """화면 전용 문구(가로 이동 안내·검색·「이 페이지」·인쇄 단추)가 PDF에 없다."""
    out, _rep, _ = tech
    text = "\n".join(_texts(out))
    for s in ("좌우로 밀어", "본문 전체 검색", "이 페이지", "인쇄 · PDF로 저장", "처음부터 읽기"):
        assert s not in text


def _min_x(page) -> float:
    xs: list[float] = []

    def visit(text, cm, tm, _fd, _fs):
        if text.strip():
            xs.append(tm[4] * cm[0] + tm[5] * cm[2] + cm[4])
    page.extract_text(visitor_text=visit)
    return min(xs)


def test_f90_mirrored_margins(tech):
    """거울 여백 — 오른쪽(홀수) 쪽 왼쪽 여백 = 안쪽(19mm), 왼쪽(짝수) 쪽 = 바깥쪽(13mm)."""
    out, rep, tokens = tech
    r = PdfReader(out)
    first = rep.chapter_starts[0] - 1  # 쪽 0부터
    right, left = (first, first + 1) if first % 2 == 0 else (first + 1, first)
    assert _min_x(r.pages[right]) == pytest.approx(tokens.pt("print.page.margin.inner"), abs=1.5)
    assert _min_x(r.pages[left]) == pytest.approx(tokens.pt("print.page.margin.outer"), abs=1.5)


def _fake_book(wb: Path, body: str, title: str = "시험") -> IRBook:
    (wb / "P").mkdir(parents=True)
    (wb / "P" / "a.html").write_text(
        f'<main class="article" id="main">\n{body}\n</main>', encoding="utf-8")
    return IRBook(title, [IRPart("P", "부", [IRChapter("1", "장", "md/1.md")])],
                  [], {}, [], "sha256:" + "00" * 32)


def _fake_export(tmp_path: Path, body: str):
    _require_browser()
    wb = tmp_path / "wb"
    book = _fake_book(wb, body)
    try:
        return PdfBookExporter(load_tokens(), load_pdf_profile("tech_report")).export(
            wb, book, tmp_path / "o.pdf", page_urls=["P/a.html"])
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")


def test_f90_table_caption_note_pt(tmp_path):
    """표·캡션 글자 = print.size.small, 주(위첨자) = print.size.note — 조립 뒤 PDF에서 잰다."""
    rows = "".join(f"<tr><td>표 칸 글자 {i}</td><td>값 {i}</td></tr>" for i in range(8))
    body = ('<h1 id="t">크기</h1><p>본문 문단은 본문 글자로 찍힌다.<sup>주1</sup></p>'
            f'<div class="table-wrap"><table><thead><tr><th>이름</th><th>값</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>"
            '<p class="caption"><em>표 1. 캡션 글자</em></p>')
    _fake_export(tmp_path, body)
    t = load_tokens()
    sizes = inspect_pdf(tmp_path / "o.pdf")["size_chars"]
    assert sizes.get(t.pt("print.size.small"), 0) >= 40  # 표 칸·캡션
    assert sizes.get(t.pt("print.size.note"), 0) >= 2  # 위첨자 주


def test_f90_mermaid_failure_reported(tmp_path):
    """도표를 못 그리면 원문이 조용히 찍히지 않게 PdfReport에 건수·자리를 싣는다."""
    body = ('<h1 id="t">도표</h1><pre class="mermaid">graph LR\n  A[[[ --&gt;&gt;&gt; ((B</pre>'
            "<p>본문.</p>")
    rep = _fake_export(tmp_path, body)
    assert len(rep.figure_errors) == 1
    assert rep.figure_errors[0]["page"] == "pg-0"
    assert "점검 필요" in rep.lines()[0] and any("도표" in x for x in rep.lines())


def test_f84_outline_three_levels(tech):
    out, rep, _ = tech
    levels = _levels(PdfReader(out))
    assert sorted(set(levels)) == [1, 2, 3]
    assert rep.outline_count == len(levels)


def test_f90_toc_links_exist(tech):
    out, rep, _ = tech
    assert rep.link_count >= 4  # 장 4개(1.1·1.2·2.1·A-1)로 가는 차례 링크
    r = PdfReader(out)
    toc_links = [a for a in (r.pages[rep.toc_page - 1].get("/Annots") or [])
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


def test_volume_report_per_volume(tmp_path):
    """분권하면 권마다 파일과 점검 값(쪽·본문 pt·장 시작 면·빈 쪽·도표 실패)을 따로 보고한다."""
    _require_browser()
    wb, book, urls = _webbook(tmp_path)
    prof = pb.PdfProfile(kind="tech_report", volume_max_pages=5)
    out = tmp_path / "out" / "book.pdf"
    try:
        rep = PdfBookExporter(load_tokens(), prof).export(wb, book, out, page_urls=urls)
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    assert len(rep.volumes) == 2
    for n, v in enumerate(rep.volumes, 1):
        assert (out.parent / v["path"]).is_file() and v["path"].endswith(f"_{n}권.pdf")
        for key in ("pages", "body_pt_mode", "chapter_start_wrong", "blank_pages",
                    "figure_errors", "type3_fonts", "outline_count", "link_count"):
            assert key in v
    assert rep.pages == sum(v["pages"] for v in rep.volumes)
    assert sum("분권" in x for x in rep.lines()) == 2


def test_render_cli_reports_figure_errors_to_stderr(tmp_path, monkeypatch, capsys):
    """도표 실패는 render 끝에 stderr로 알리고 종료 1."""
    _require_browser()
    from scripts import render

    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "도표", "본문.\n\n```mermaid\ngraph LR\n  A[[[ -->>> ((B\n```")
    out = tmp_path / "o"
    monkeypatch.setattr("sys.argv", ["render", "--pdf", "--cards-dir", str(cards), "-o", str(out),
                                     "--title", "도표 시험", "--gate", "off"])
    code = render.main()
    if code == 2:
        pytest.skip("PDF 인쇄 불가")
    err = capsys.readouterr().err
    assert code == 1 and "도표" in err and "1건" in err
