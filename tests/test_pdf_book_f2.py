"""책 PDF 검증 고침 F2 — V-01(쪽 폭 넘침 → 책 전체 축소) · V-02(돌린 순서도 글 잘림) ·
V-03(점검 지적 하나로 배포본 미생성) · V-60(Type3 글자 자리·처방).

합성 입력만 쓴다(원고 글 없음). 브라우저가 필요한 시험은 없으면 사유를 밝히고 건너뛴다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="pypdf 미설치 — pip install techdoc-plugin[pdf]")
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
)

from techdoc_core.design.tokens import load_tokens
from techdoc_core.render.ir import IRBook, IRChapter, IRPart
from techdoc_core.renderers import pdf_book as pb
from techdoc_core.renderers import pdf_release as pr
from techdoc_core.renderers.pdf_book import PdfBookExporter, PdfUnavailableError, load_pdf_profile
from tests.test_pdf_release import SECRET, _sample_pdf

_PARA = ("관측 체계는 현장의 값을 모아 판단으로 넘기는 고리다. 이 문단은 본문 글자 크기를 재려고 넣은 "
         "합성 문단이며 표가 없는 쪽에서도 글자가 줄지 않는지 본다. ")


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


def _export(tmp: Path, body: str, *, name: str = "o.pdf"):
    _require_browser()
    wb = tmp / "wb"
    (wb / "P").mkdir(parents=True, exist_ok=True)
    (wb / "P" / "a.html").write_text(f'<main class="article" id="main">\n{body}\n</main>',
                                     encoding="utf-8")
    book = IRBook("F2 시험", [IRPart("P", "부", [IRChapter("1", "장", "md/1.md")])],
                  [], {}, [], "sha256:" + "22" * 32)
    out = tmp / "out" / name
    try:
        rep = PdfBookExporter(load_tokens(), load_pdf_profile("tech_report")).export(
            wb, book, out, page_urls=["P/a.html"])
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    return out, rep


def _text(out: Path) -> str:
    return "".join(p.extract_text() or "" for p in PdfReader(out).pages)


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _cite(i: int) -> str:
    return f'<a class="ref cite" href="#r{i}">Allen, Pereira, Raes and Smith, 19{i:02d}d</a>'


def _table(cols: int, rows: int, cell) -> str:
    head = "".join(f"<th>열{c}</th>" for c in range(cols))
    body = "".join("<tr>" + "".join(f"<td>{cell(r, c)}</td>" for c in range(cols)) + "</tr>"
                   for r in range(rows))
    return (f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def _rotated_chars(page) -> tuple[int, int]:
    rot = [0, 0]

    def visit(text, cm, tm, _fd, _fs):
        n = len(text.strip())
        if not n:
            return
        a = tm[0] * cm[0] + tm[1] * cm[2]
        b = tm[0] * cm[1] + tm[1] * cm[3]
        rot[0 if abs(b) > abs(a) else 1] += n

    page.extract_text(visitor_text=visit)
    return rot[0], rot[1]


# ── V-01 쪽 폭 넘침 ───────────────────────────────────────────────
def test_v01_cite_table_no_shrink(tmp_path):
    """인용이 여러 개 든 표가 있어도 책 전체가 줄지 않는다 — 인용 줄바꿈 허용(인쇄 nowrap 해제)."""
    cell = lambda r, c: " ".join(_cite(r * 10 + c * 3 + k) for k in range(3))  # noqa: E731
    many = " ".join(_cite(i) for i in range(60))  # 줄 끝에서 나뉘는 인용 — 넘침으로 잘못 보지 않는다
    body = (f'<h1 id="t">표</h1><p>{_PARA * 30}</p><p>{_PARA * 8}</p>'
            + _table(5, 3, cell) + f"<p>{_PARA} {many}</p>")
    out, rep = _export(tmp_path, body)
    t = load_tokens()
    assert rep.overflow == [], rep.overflow
    assert rep.body_pt_mode == pytest.approx(t.pt("print.size.body"), abs=0.05)
    text = _squash(_text(out))
    for i in (0, 3, 6, 10, 13, 26):  # 표 인용 글이 PDF에 남는다(잘리지 않음)
        assert f"19{i:02d}d" in text


def test_v01_overflow_names_element(tmp_path):
    """판면보다 넓은 요소가 남으면 점검이 그 요소(쪽·선택자·폭)를 지목한다 — 「html」 한 줄이 아니다."""
    body = ('<h1 id="t">넓은 상자</h1><p>정상 문단.</p>'
            '<div class="wide-box" style="width:900px">판면보다 넓게 고정한 상자 글</div>')
    _out, rep = _export(tmp_path, body)
    named = [o for o in rep.overflow if o["selector"] != "html"]
    assert named, rep.overflow
    o = named[0]
    assert o["page"] == "pg-0" and "wide-box" in o["selector"]
    assert o["width"] == pytest.approx(900, abs=2)
    blocks = rep.blocking()
    assert blocks and any("wide-box" in b and "pg-0" in b for b in blocks)


_LONG = "ABCDEFGHIJKLMNOPQRS"  # 줄을 못 바꾸는 긴 낱말(칸 최소 폭이 커진다)


def test_v01_wide_table_rotated_not_shrunk(tmp_path):
    """판면보다 넓은 표(행이 적음)는 그 표만 90° 돌린 한 쪽에 둔다 — 책 전체는 줄지 않는다."""
    table = _table(5, 4, lambda r, c: f"{_LONG}{r}{c}")  # 판면 폭 < 최소 폭 < 판면 높이
    body = f'<h1 id="t">넓은 표</h1><p>{_PARA * 6}</p>{table}<p>{_PARA * 6}</p>'
    out, rep = _export(tmp_path, body)
    t = load_tokens()
    assert rep.overflow == [], rep.overflow
    assert [x["table"] for x in rep.tables_rotated] == ["tdtbl-0-1"]
    assert rep.tables_wrapped == []
    assert rep.body_pt_mode == pytest.approx(t.pt("print.size.body"), abs=0.05)
    page = PdfReader(out).pages[rep.tables_rotated[0]["page"] - 1]
    rot, upright = _rotated_chars(page)
    assert rot > upright
    text = _squash(_text(out))
    assert all(f"{_LONG}{r}{c}" in text for r in range(4) for c in range(5))


def test_v01_wide_table_many_rows_wraps_and_warns(tmp_path):
    """돌려도 한 쪽에 안 들어가는 넓은 표(행이 많음)는 그 표만 칸 안 끊기를 허용하고 경고 — 줄이지 않는다."""
    table = _table(5, 40, lambda r, c: f"{_LONG}{r}{c}")  # 돌린 높이 > 판면 폭
    body = f'<h1 id="t">긴 표</h1><p>{_PARA * 50}</p>{table}<p>{_PARA * 50}</p>'
    out, rep = _export(tmp_path, body)
    t = load_tokens()
    assert rep.overflow == [], rep.overflow
    assert [x["table"] for x in rep.tables_wrapped] == ["tdtbl-0-1"]
    assert rep.tables_rotated == []
    assert rep.body_pt_mode == pytest.approx(t.pt("print.size.body"), abs=0.05)
    assert any("tdtbl-0-1" in w for w in rep.warnings()) and not rep.blocking()
    text = _squash(_text(out))
    assert all(f"{_LONG}{r}{c}" in text for r in (0, 20, 39) for c in range(5))


# ── V-02 돌린 순서도 ──────────────────────────────────────────────
_FLOW = ("graph LR\n" + "\n".join(
    f"  N{i}[사람: 재배치 재수행 단계 {i}] --&gt; N{i + 1}[배선 시도와 결과 확인 {i + 1}]"
    for i in range(0, 8, 2)))


def test_v02_rotated_flowchart_labels_not_clipped(tmp_path, monkeypatch):
    """90° 돌림 배치 순서도 — mermaid는 돌리기 전(흐름)에 그리고 돌림은 그린 뒤에. 마디 글이 잘리지 않는다."""
    monkeypatch.setattr(pb, "place_figures",
                        lambda figm, t: {f["fig"]: "rotate90" for f in figm})
    body = (f'<h1 id="t">순서도</h1><p>{_PARA}</p><pre class="mermaid">{_FLOW}</pre>'
            '<p class="caption"><em>그림 1. 합성 순서도</em></p>' + f"<p>{_PARA}</p>")
    out, rep = _export(tmp_path, body)
    assert rep.figures and rep.figures[0]["placement"] == "rotate90"
    assert rep.figures_clipped == [], rep.figures_clipped
    text = _squash(_text(out))
    for i in range(0, 8, 2):
        assert _squash(f"사람: 재배치 재수행 단계 {i}") in text


def test_v02_clip_check_reports(tmp_path):
    """마지막 인쇄 점검 — foreignObject 안 글 상자가 상자보다 크면 「잘린 그림 글」(배포 막음)."""
    _require_browser()
    html = ('<!doctype html><html><head><meta charset="utf-8"><script>window.__tdDone=true;</script>'
            '</head><body><section class="unit" id="pg-3"><div class="td-fig" data-td-fig="tdfig-3-1">'
            '<svg width="200" height="120" viewBox="0 0 200 120"><g>'
            '<foreignObject width="19" height="97"><div style="display:inline-block;white-space:nowrap">'
            '사람: 재배치 재수행</div></foreignObject>'
            '<foreignObject x="40" width="160" height="40"><div style="display:inline-block">정상 글'
            '</div></foreignObject></g></svg></div></section></body></html>')
    src = tmp_path / "c.html"
    src.write_text(html, encoding="utf-8")
    try:
        _o, _v, _f, figm, _t = pb._print(src, tmp_path / "c.pdf", channel="chromium", width_px=600,
                                     tol=1, measure=False)
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    clipped = figm[0]["clipped"]
    assert len(clipped) == 1 and clipped[0]["text"].startswith("사람")
    rep = _report(figures_clipped=[{"fig": "tdfig-3-1", "page": 7, "text": "사람: 재배치 재수행"}])
    assert any("잘린 그림 글" in b and "tdfig-3-1" in b and "7쪽" in b for b in rep.blocking())


def test_split_check_ignores_end_marker_at_next_page_top():
    """그림이 한 쪽을 꽉 채워 끝 표지(높이 0)만 다음 쪽 맨 위로 밀리면 쪼개짐이 아니다(실문서 재렌더에서 본
    오탐 — 책 축소가 사라져 그림이 쪽을 꽉 채우게 됨). 다음 쪽 중간에 끝나면 쪼개짐."""
    ex = PdfBookExporter(load_tokens(), load_pdf_profile("tech_report"))
    top = ex._text_box()[1]
    assert ex._at_page_top(5, 4, (5, 841.92))
    assert ex._at_page_top(5, 4, (5, top))
    assert not ex._at_page_top(5, 4, (5, top - 40))  # 다음 쪽에 그림 일부(캡션 줄)가 있다
    assert not ex._at_page_top(6, 4, (6, 841.92))  # 두 쪽 넘게 걸침
    assert not ex._at_page_top(5, 4, (5, None))


# ── V-03 배포 막음 · 경고 ─────────────────────────────────────────
def _report(**kw) -> pb.PdfReport:
    base = {"path": "o.pdf", "kind": "tech_report", "pages": 3, "body_pt_mode": 10.5,
            "body_share": 0.9, "type3_fonts": 0, "title_meta": True, "outline_count": 1,
            "link_count": 0, "chapter_start_wrong": [], "overflow": []}
    base.update(kw)
    return pb.PdfReport(**base)


def test_v03_warnings_do_not_block():
    """합성 기울임·Type3·장 시작 면·제목 메타·그림 글꼴은 경고 — 배포를 막지 않고 종료 0."""
    rep = _report(type3_fonts=2, synthetic_italic=5, chapter_start_wrong=["장"], title_meta=False,
                  figure_fonts_off=[{"fig": "a", "page": 1, "fonts": ["serif"]}],
                  type3_chars=[{"page": 4, "chars": "㎡", "codes": ["U+33A1"]}])
    assert rep.blocking() == []
    assert not rep.problems()
    w = "\n".join(rep.warnings())
    for key in ("Type3", "합성 기울임", "장 시작 면", "제목 메타", "그림 글꼴"):
        assert key in w


def test_v03_blocking_list_names_each():
    """막음 지적(로컬 링크·쪼개진 그림·잘린 그림 글·못 그린 도표·넘침)은 줄마다 무엇·어디·고칠 길."""
    rep = _report(local_links=1, figures_split=["tdfig-1-2"],
                  figures_clipped=[{"fig": "tdfig-2-1", "page": 9, "text": "마디"}],
                  figure_errors=[{"page": "pg-4", "index": 1, "kind": "mermaid", "message": "x",
                                  "source": "graph"}],
                  overflow=[{"kind": "wide", "selector": "table", "page": "pg-5", "text": "표",
                             "width": 900, "right": 900, "scroll_w": 900, "client_w": 673}])
    blocks = rep.blocking()
    assert len(blocks) == 5
    assert all("—" in b for b in blocks)  # 무엇 — 고칠 길
    assert rep.problems()


def test_v03_small_figures_fail_but_do_not_block():
    """그림 글자 하한 미달은 Q8-064대로 빌드 실패(허용 옵션이면 경고)지만 독자 사본이 틀린 것은 아니라 배포는 막지 않는다."""
    small = [{"fig": "c", "page": 3, "min_pt": 5.0, "floor_pt": 7.0, "best_pt": 6.0,
              "placement": "flow"}]
    rep = _report(figures_below_min=small)
    assert rep.blocking() == [] and rep.problems()
    rep2 = _report(figures_below_min=small, allow_small_figures=True)
    assert rep2.blocking() == [] and not rep2.problems()
    assert any("하한" in w for w in rep2.warnings())


class _Book:
    title = "t"


class _Exp:
    last_book = _Book()
    last_page_urls: list = []  # noqa: RUF012


def _fake_book_pdf(monkeypatch, tmp_path, rep, *, args_extra=None):
    from scripts import render

    pdfdir = tmp_path / "pdf"
    pdfdir.mkdir(exist_ok=True)
    _sample_pdf(pdfdir / "t.pdf", pages=3)
    rep.path = "t.pdf"

    class Fake:
        def __init__(self, *a, **k):
            pass

        def export(self, *a, **k):
            rep.write(pdfdir)
            return rep
    monkeypatch.setattr(pb, "PdfBookExporter", Fake)
    ns = {"project": "", "pdf_channel": "chromium", "subtitle": "", "title": "t",
          "release": True, "stamp_org": "", "cards_dir": str(tmp_path / "cards")}
    ns.update(args_extra or {})
    return render._book_pdf(argparse.ArgumentParser(), argparse.Namespace(**ns), _Exp(), tmp_path)


def test_v03_warnings_only_makes_both_editions(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(pr.ENV, SECRET)
    rep = _report(synthetic_italic=3, type3_fonts=1,
                  type3_chars=[{"page": 2, "chars": "㎡", "codes": ["U+33A1"]}])
    code = _fake_book_pdf(monkeypatch, tmp_path, rep)
    assert code == 0
    assert (tmp_path / "원본" / "t.pdf").is_file() and (tmp_path / "배포본" / "t.pdf").is_file()
    data = json.loads((tmp_path / "release_report.json").read_text(encoding="utf-8"))
    assert data["blocking"] == []
    assert any("합성 기울임" in w for w in data["warnings"])
    assert any("㎡" in w and "2쪽" in w for w in data["warnings"])
    assert data["pdf_report"].endswith("pdf_report.json")
    assert data["qc_report"] is None and any("qc 보고" in w for w in data["warnings"])


def test_v03_qc_report_path_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv(pr.ENV, SECRET)
    (tmp_path / "qc_report.json").write_text("{}", encoding="utf-8")
    code = _fake_book_pdf(monkeypatch, tmp_path, _report())
    data = json.loads((tmp_path / "release_report.json").read_text(encoding="utf-8"))
    assert code == 0 and data["qc_report"].endswith("qc_report.json")
    assert not any("qc 보고" in w for w in data["warnings"])


def test_v03_blocking_skips_release_keeps_original(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(pr.ENV, SECRET)
    rep = _report(figure_errors=[{"page": "pg-0", "index": 1, "kind": "mermaid",
                                  "message": "Syntax error", "source": "graph LR"}])
    code = _fake_book_pdf(monkeypatch, tmp_path, rep)
    assert code == 1
    assert (tmp_path / "원본" / "t.pdf").is_file()
    assert not (tmp_path / "배포본").exists()
    err = capsys.readouterr().err
    assert "배포본" in err and "못 그린 도표" in err and "pg-0" in err
    data = json.loads((tmp_path / "release_report.json").read_text(encoding="utf-8"))
    assert data["blocking"] and data["editions"][0]["distribution"] is None


def test_v03_check_release_mismatch_blocks_distribution(tmp_path, monkeypatch):
    """배포본 점검(쪽·책갈피·링크·권한)이 어긋나면 배포본을 내놓지 않는다 — 원본은 둔다."""
    monkeypatch.setenv(pr.ENV, SECRET)
    monkeypatch.setattr(pr, "check_release", lambda a, b: ["쪽 수 3≠2"])
    src = _sample_pdf(tmp_path / "s.pdf")
    rs = pr.make_releases([src], tmp_path / "out")
    assert (tmp_path / "out" / "원본" / "s.pdf").is_file()
    assert not (tmp_path / "out" / "배포본" / "s.pdf").exists()
    assert rs.problems and rs.editions[0].distribution is None


def test_v03_original_dir_has_no_stale_distribution_claim(tmp_path, monkeypatch):
    """막힌 빌드는 이전 빌드의 배포본을 지우지 않고(파괴 금지) 「이번 원본과 다른 빌드」로 알린다."""
    monkeypatch.setenv(pr.ENV, SECRET)
    src = _sample_pdf(tmp_path / "s.pdf")
    pr.make_releases([src], tmp_path / "out")
    rs = pr.make_releases([src], tmp_path / "out", distribution=False,
                          blocked=["못 그린 도표 — 고칠 것"])
    assert (tmp_path / "out" / "배포본" / "s.pdf").is_file()
    assert rs.stale == ["배포본/s.pdf"] and any("이전 빌드" in x for x in rs.lines())


# ── V-60 · P21 · Type3 ───────────────────────────────────────────
def _type3_pdf(path: Path) -> Path:
    """Type3 글꼴 하나로 「㎡」 한 글자를 찍은 합성 PDF(ToUnicode 있음)."""
    w = PdfWriter()
    page = w.add_blank_page(width=300, height=300)
    proc = DecodedStreamObject()
    proc.set_data(b"500 0 d0")
    tou = DecodedStreamObject()
    tou.set_data(b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                 b"1 begincodespacerange <00> <FF> endcodespacerange\n"
                 b"1 beginbfchar <41> <33A1> endbfchar\nendcmap CMapName currentdict /CMap "
                 b"defineresource pop end end")
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type3"),
        NameObject("/FontBBox"): ArrayObject([NumberObject(0)] * 4),
        NameObject("/FontMatrix"): ArrayObject([FloatObject(0.001), FloatObject(0), FloatObject(0),
                                                FloatObject(0.001), FloatObject(0), FloatObject(0)]),
        NameObject("/CharProcs"): DictionaryObject({NameObject("/a"): w._add_object(proc)}),
        NameObject("/Encoding"): DictionaryObject({
            NameObject("/Type"): NameObject("/Encoding"),
            NameObject("/Differences"): ArrayObject([NumberObject(65), NameObject("/a")])}),
        NameObject("/FirstChar"): NumberObject(65), NameObject("/LastChar"): NumberObject(65),
        NameObject("/Widths"): ArrayObject([NumberObject(500)]),
        NameObject("/ToUnicode"): w._add_object(tou)})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/T3"): w._add_object(font)})})
    content = DecodedStreamObject()
    content.set_data(b"BT /T3 12 Tf 50 150 Td (A) Tj ET")
    page[NameObject("/Contents")] = w._add_object(content)
    with open(path, "wb") as f:
        w.write(f)
    return path


def test_v60_type3_report_names_page_and_char(tmp_path):
    """Type3로 박힌 글자는 쪽·글자·유니코드 값과 처방을 보고한다(수만 세지 않는다)."""
    m = pb.inspect_pdf(_type3_pdf(tmp_path / "t3.pdf"))
    assert m["type3_fonts"] == 1
    assert m["type3_chars"] == [{"page": 1, "chars": "㎡", "codes": ["U+33A1"]}]
    rep = _report(type3_fonts=1, type3_chars=m["type3_chars"])
    text = "\n".join(rep.lines() + rep.warnings())
    assert "1쪽" in text and "U+33A1" in text and "㎡" in text and "m²" in text


def _cards_export(tmp: Path, body: str):
    _require_browser()
    from techdoc_core.renderers.webbook import WebbookExporter

    cards = tmp / "cards"
    cards.mkdir(parents=True)
    card = {"card_id": "1.1", "title": "기호", "sections": {"s1": {"title": "개요", "body": body}}}
    (cards / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    wb = tmp / "wb"
    ex = WebbookExporter()
    ex.export(cards, wb, title="기호 시험")
    book = ex.last_book
    book.title = "기호 시험"
    out = tmp / "out" / "o.pdf"
    try:
        rep = PdfBookExporter(load_tokens(), load_pdf_profile("tech_report")).export(
            wb, book, out, page_urls=ex.last_page_urls)
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    return out, rep


def test_p21_mathjax_hangul_not_skewed(tmp_path):
    """수식 안 한글 식별자(MathJax가 serif 기울임 글로 찍는 것)가 합성 기울임으로 찍히지 않는다."""
    body = _PARA + "\n\n절감량은 $절감량 = 면적 \\times 단가$ 로 잰다.\n\n" + _PARA
    out, rep = _cards_export(tmp_path, body)
    assert "절감량" in _text(out)
    assert rep.synthetic_italic == 0


def test_type3_symbols_embedded_or_named(tmp_path):
    """단위·상자 기호(㎡·㎏·≡·ⓟ·└·▸)가 Type3로 박히지 않는다. 남으면 쪽·글자가 보고에 있다."""
    body = (_PARA + "\n\n면적 3,300㎡ · 무게 25㎏ · 정의 ≡ · 표시 ⓟ · 가지 └ · **굵게 ▸ ㎡ ≡**\n\n"
            "한자 병기: 운하(運河) · 제1장(第一章) · 부수 ⾈\n\n" + _PARA)
    _out, rep = _cards_export(tmp_path, body)
    if rep.type3_fonts:
        assert rep.type3_chars and all(x["page"] and x["chars"] for x in rep.type3_chars)
    if sys.platform == "win32":  # 기본 Windows 글꼴(맑은 고딕·Segoe UI Symbol)로 덮인다
        assert rep.type3_fonts == 0, rep.type3_chars
