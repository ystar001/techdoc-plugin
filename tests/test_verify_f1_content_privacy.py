"""검증 결함 F1 묶음 (v1.12 발행 전 전문가 검증) — 내용 누락·개인 경로·가짜 메타·라우팅.

- V-04: 카드 `conclusion`이 모든 형식에서 조용히 빠짐 → 「결론」 절로 싣는다.
- V-08: `quick_summary.one_sentence`·`key_points`가 핵심요약 상자에서 빠짐 → 상자에 싣는다.
- V-04/V-08 보고: 렌더가 싣지 않는 칸은 명시 목록(작성 메모)이거나 「실리지 않은 칸」으로 센다.
- V-05: PDF에 로컬 파일 링크가 `file:///<사용자 폴더>` 절대 경로로 박힘 → 링크를 떼고 글은 남긴다.
- V-13: PDF·DOCX 메타 날짜가 해시로 만든 가짜 고정값, 지은이 빈칸 → 입력에서 온 날짜·지은이만.
- V-07: 로마 숫자 본문 장(`I.1`~`IV.19`)이 기본 라우팅에서 별첨으로 → 본문.

픽스처는 모두 합성(실제 원고 글 없음).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from techdoc_core.renderers import markdown_tree as mt

CONC = ["첫째 결론 문장이다.", "둘째 결론 문장이다."]


def _card(**more) -> dict:
    return {"card_id": "1.1", "title": "센서 교정",
            "sections": {"sec1": {"title": "원리", "body": "교정은 기준값과 비교한다."}}, **more}


# ── V-04 결론 ───────────────────────────────────────────────────────
def test_v04_conclusion_list_rendered_as_last_section():
    _t, md = mt.render_group_md("1.1", [_card(conclusion=CONC)])
    assert "## 결론" in md
    assert md.index("## 원리") < md.index("## 결론")
    assert "- 첫째 결론 문장이다." in md and "- 둘째 결론 문장이다." in md
    # 참고문헌 줄보다 앞
    _t, md = mt.render_group_md("1.1", [_card(conclusion=CONC, references_used=["REF-001"])])
    assert md.index("## 결론") < md.index("**인용 참고문헌")


def test_v04_conclusion_string_rendered():
    _t, md = mt.render_group_md("1.1", [_card(conclusion="한 문단 결론이다.")])
    assert "## 결론\n\n한 문단 결론이다." in md


def test_v04_empty_conclusion_unchanged():
    base = mt.render_group_md("1.1", [_card()])[1]
    assert mt.render_group_md("1.1", [_card(conclusion=[])])[1] == base
    assert mt.render_group_md("1.1", [_card(conclusion="  ")])[1] == base


def test_v04_split_cards_keep_each_conclusion():
    a = {**_card(), "card_id": "1.1.L1", "conclusion": ["앞 조각 결론이다."]}
    b = {"card_id": "1.1.L2", "sections": {"sec2": {"title": "사례", "body": "사례 글."}},
         "conclusion": ["뒤 조각 결론이다."]}
    _t, md = mt.render_group_md("1.1", [a, b])
    assert md.index("앞 조각 결론") < md.index("## 사례") < md.index("뒤 조각 결론")


def test_v04_v08_fields_in_rendered_constant():
    for f in ("conclusion", "quick_summary.one_sentence", "quick_summary.key_points"):
        assert f in mt.RENDERED_CARD_FIELDS, f


# ── V-08 핵심요약 상자 ─────────────────────────────────────────────
def test_v08_one_sentence_and_key_points_in_box():
    qs = {"one_sentence": "한 줄 정리 문장이다.", "summary": "요약 문장이다.",
          "key_points": ["요점 하나", "요점 둘"]}
    box = mt.quick_summary_box(_card(quick_summary=qs))
    assert box.startswith('!!! 핵심 "핵심요약"')
    lines = box.splitlines()
    assert lines[1].strip() == "한 줄 정리 문장이다."  # 상자 첫 줄
    assert "    - 요점 하나" in box and "    - 요점 둘" in box
    assert box.index("요약 문장이다.") < box.index("요점 하나")


def test_v08_only_key_points_still_makes_box():
    box = mt.quick_summary_box(_card(quick_summary={"key_points": ["요점만 있다"]}))
    assert "요점만 있다" in box


# ── V-04/V-08 실리지 않는 칸 보고 ────────────────────────────────────
def test_v04_field_report_counts_notes_and_unknown():
    cards = [_card(scope_note="작성 범위 메모.", conclusion=CONC, foo="모르는 칸 글"),
             _card(scope_note="또 메모.", self_check={"ok": True}, split_summary="분할 요약"),
             _card(quick_summary={"summary": "요약.", "tldr": "모르는 하위 칸"},
                   blocks_meta=None)]
    rep = mt.card_field_report(cards)
    assert rep["notes"] == {"scope_note": 2, "split_summary": 1}
    assert rep["unknown"] == {"foo": 1, "quick_summary.tldr": 1}
    # 메타(식별·점검) 칸은 세지 않는다, 실리는 칸(conclusion)도
    assert "self_check" not in rep["notes"] and "conclusion" not in rep["unknown"]
    lines = mt.card_field_report_lines(rep)
    assert any("scope_note 2" in ln for ln in lines)
    assert any(ln.startswith("경고") and "foo 1" in ln for ln in lines)


def test_v04_note_fields_are_explicit_and_disjoint():
    notes, meta = set(mt.CARD_NOTE_FIELDS), set(mt.CARD_META_FIELDS)
    assert {"scope_note", "split_summary"} <= notes
    assert not notes & meta
    assert not (notes | meta) & set(mt.RENDERED_CARD_FIELDS)


def _write_cards(d: Path, cards: dict[str, dict]) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    for cid, c in cards.items():
        (d / f"{cid}_card.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return d


def test_v04_v08_all_formats_carry_conclusion_and_box(tmp_path):
    """IR·웹북·MD·DOCX가 같은 장 md를 거쳐 결론·한 줄 정리·요점을 모두 싣는다(V-04·V-08 재현)."""
    from techdoc_core.render import build_ir_from_cards
    from techdoc_core.render.ir import load_ir
    from techdoc_core.renderers.docx_export import DocxExporter
    from techdoc_core.renderers.md_export import MarkdownExporter
    from techdoc_core.renderers.webbook import WebbookExporter
    from tests.test_docx_from_ir import FakeRaster

    qs = {"one_sentence": "합성 한 줄 정리.", "summary": "합성 요약 문장.",
          "key_points": ["합성 요점 갑", "합성 요점 을"]}
    cards = _write_cards(tmp_path / "doc" / "cards",
                         {"1.1": _card(conclusion=["합성 결론 갑.", "합성 결론 을."],
                                       quick_summary=qs)})
    needles = ["합성 결론 갑", "합성 결론 을", "합성 한 줄 정리", "합성 요점 갑", "합성 요점 을"]
    out = tmp_path / "out"
    build_ir_from_cards(cards, out)
    ir_dir = out / "render" / "ir"
    md = "\n".join(ch.md for ch in load_ir(ir_dir).chapters())
    assert all(n in md for n in needles)
    md_file = MarkdownExporter().from_ir(ir_dir, out / "a.md")
    assert all(n in Path(md_file).read_text(encoding="utf-8") for n in needles)
    docx = out / "a.docx"
    DocxExporter().from_ir(ir_dir, docx, rasterizer=FakeRaster())
    from docx import Document as Docx
    text = "\n".join(p.text for p in Docx(str(docx)).paragraphs)
    assert all(n in text for n in needles)
    wb = tmp_path / "wb"
    WebbookExporter().export(cards, wb, title="합성")
    html = "".join(p.read_text(encoding="utf-8") for p in wb.rglob("*.html"))
    assert all(n in html for n in needles)


def test_v04_render_cli_reports_unrendered_fields(tmp_path, monkeypatch, capsys):
    from scripts.render import main

    cards = _write_cards(tmp_path / "doc" / "cards",
                         {"1.1": _card(scope_note="메모.", mystery="모르는 칸")})
    monkeypatch.setattr(sys, "argv", ["render", "--tree", "--cards-dir", str(cards),
                                      "-o", str(tmp_path / "tree")])
    assert main() == 0
    cap = capsys.readouterr()
    assert "scope_note 1" in cap.out
    assert "mystery 1" in cap.err


# ── V-05 PDF 로컬 파일 링크 ─────────────────────────────────────────
def test_v05_local_file_anchor_dropped_resources_kept(tmp_path):
    from techdoc_core.renderers import pdf_book as pb

    wb = tmp_path / "wb"
    (wb / "P" / "assets").mkdir(parents=True)
    (wb / "P" / "fig.png").write_bytes(b"x")
    (wb / "P" / "assets" / "있는표.xlsx").write_bytes(b"x")
    page = ('<main class="article" id="main">\n<h1 id="t">제목</h1>'
            '<p><a href="assets/downloads/없는표.xlsx">내려받기 표</a> '
            '<a href="assets/있는표.xlsx">있는 표</a> <img src="fig.png"> '
            '<a href="https://example.org/x.xlsx">밖</a></p>\n</main>')
    (wb / "P" / "a.html").write_text(page, encoding="utf-8")
    pages = pb.collect_pages(wb, ["P/a.html"])
    body = pages[0].body
    assert "file:" not in body.replace((wb / "P" / "fig.png").resolve().as_uri(), "")
    assert ">내려받기 표</a>" in body and ">있는 표</a>" in body  # 글은 남는다
    assert (wb / "P" / "fig.png").resolve().as_uri() in body  # 그림 자원은 그대로
    assert 'href="https://example.org/x.xlsx"' in body
    assert pages[0].dropped_links == ["P/assets/downloads/없는표.xlsx", "P/assets/있는표.xlsx"]
    assert str(tmp_path) not in " ".join(pages[0].dropped_links)


def _pdf_with_links(path: Path, uris: list[str], launch: bool = False) -> Path:
    from pypdf import PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DictionaryObject,
        FloatObject,
        NameObject,
        TextStringObject,
    )

    w = PdfWriter()
    page = w.add_blank_page(width=595, height=842)
    annots = []
    for u in uris:
        act = DictionaryObject({NameObject("/S"): NameObject("/URI"),
                                NameObject("/URI"): TextStringObject(u)})
        annots.append(DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject([FloatObject(x) for x in (10, 10, 100, 30)]),
            NameObject("/A"): act}))
    if launch:
        act = DictionaryObject({NameObject("/S"): NameObject("/Launch"),
                                NameObject("/F"): TextStringObject("x.xlsx")})
        annots.append(DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject([FloatObject(x) for x in (10, 40, 100, 60)]),
            NameObject("/A"): act}))
    page[NameObject("/Annots")] = ArrayObject([w._add_object(a) for a in annots])
    with open(path, "wb") as f:
        w.write(f)
    return path


def test_v05_inspect_counts_local_links(tmp_path):
    from techdoc_core.renderers.pdf_book import inspect_pdf

    bad = _pdf_with_links(tmp_path / "bad.pdf", ["file:///C:/somewhere/x.xlsx",
                                                   "https://example.org"], launch=True)
    assert inspect_pdf(bad)["local_links"] == 2
    ok = _pdf_with_links(tmp_path / "ok.pdf", ["https://example.org"])
    assert inspect_pdf(ok)["local_links"] == 0


def test_v05_report_local_links_is_problem():
    from techdoc_core.renderers.pdf_book import PdfReport

    rep = PdfReport(path="o.pdf", kind="tech_report", pages=1, body_pt_mode=10.5, body_share=1,
                    type3_fonts=0, title_meta=True, outline_count=1, link_count=0,
                    chapter_start_wrong=[], overflow=[])
    assert not rep.problems()
    rep.dropped_links = ["P/assets/x.xlsx"]
    assert not rep.problems()  # 뗀 링크는 알림 — 막지 않는다
    assert any("로컬 파일 링크" in ln and "1" in ln for ln in rep.lines())
    rep.local_links = 1
    assert rep.problems()


# ── V-13 메타 날짜·지은이 ──────────────────────────────────────────
def _blank(path: Path) -> Path:
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    with open(path, "wb") as f:
        w.write(f)
    return path


def _fin(src, dst, **kw):
    from techdoc_core.renderers import pdf_book as pb

    pb.finalize_pdf(src, dst, title="합성", outline=[], front_pages=0,
                    source_hash="sha256:" + "ab" * 32, **kw)
    from pypdf import PdfReader
    return PdfReader(dst).metadata


def test_v13_no_date_means_no_fake_date(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    src = _blank(tmp_path / "a.pdf")
    meta = _fin(src, tmp_path / "b.pdf")
    assert "/CreationDate" not in meta and "/ModDate" not in meta
    assert "/Author" not in meta
    _fin(src, tmp_path / "c.pdf")
    assert (tmp_path / "b.pdf").read_bytes() == (tmp_path / "c.pdf").read_bytes()


def test_v13_date_and_author_from_input(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    src = _blank(tmp_path / "a.pdf")
    meta = _fin(src, tmp_path / "b.pdf", author="합성 연구팀",
                date=datetime(2026, 11, 1, tzinfo=timezone.utc))
    assert meta["/Author"] == "합성 연구팀"
    assert meta["/CreationDate"].startswith("D:20261101") and meta["/ModDate"] == meta["/CreationDate"]


def test_v13_resolve_doc_meta_order(tmp_path, monkeypatch):
    from techdoc_core.render.docmeta import parse_date_text, resolve_doc_meta

    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    assert parse_date_text("2026") == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert parse_date_text("2026. 11") == datetime(2026, 11, 1, tzinfo=timezone.utc)
    assert parse_date_text("2026-11-25") == datetime(2026, 11, 25, tzinfo=timezone.utc)
    assert parse_date_text("2026년 3월") == datetime(2026, 3, 1, tzinfo=timezone.utc)
    assert parse_date_text("언젠가") is None
    m = resolve_doc_meta()
    assert m.date is None and m.author == ""
    doc = tmp_path / "doc"
    (doc / "plan").mkdir(parents=True)
    (doc / "plan" / "approval.json").write_text(
        json.dumps({"at": "2026-10-05T09:00:00+00:00"}), encoding="utf-8")
    m = resolve_doc_meta(doc_dir=doc)
    assert m.date == datetime(2026, 10, 5, 9, tzinfo=timezone.utc) and m.date_source == "plan"
    m = resolve_doc_meta(cover={"date": "2026. 11", "institutions": ["갑 기관", "을 기관"]},
                         doc_dir=doc)
    assert m.date == datetime(2026, 11, 1, tzinfo=timezone.utc) and m.date_source == "cover"
    assert m.author == "갑 기관 · 을 기관"
    m = resolve_doc_meta(cover={"authors": ["합성 저자"], "institutions": ["갑 기관"]})
    assert m.author == "합성 저자"
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    m = resolve_doc_meta(cover={"date": "2026"}, doc_dir=doc)
    assert int(m.date.timestamp()) == 1700000000 and m.date_source == "SOURCE_DATE_EPOCH"


def test_v13_docx_no_fake_date(tmp_path, monkeypatch):
    from docx import Document as Docx
    from techdoc_core.render.docmeta import DocMeta

    from techdoc_core.render import build_ir_from_cards
    from techdoc_core.renderers.docx_export import DocxExporter
    from tests.test_docx_from_ir import FakeRaster

    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    cards = _write_cards(tmp_path / "cards", {"1.1": _card()})
    build_ir_from_cards(cards, tmp_path / "out")
    ir_dir = tmp_path / "out" / "render" / "ir"
    a, b = tmp_path / "a.docx", tmp_path / "b.docx"
    DocxExporter().from_ir(ir_dir, a, rasterizer=FakeRaster())
    DocxExporter().from_ir(ir_dir, b, rasterizer=FakeRaster())
    assert a.read_bytes() == b.read_bytes()
    props = Docx(str(a)).core_properties
    assert props.created is None and props.modified is None  # 템플릿의 2013년 값도 없다
    c = tmp_path / "c.docx"
    DocxExporter().from_ir(ir_dir, c, rasterizer=FakeRaster(),
                           meta=DocMeta(author="합성 저자",
                                        date=datetime(2026, 11, 1, tzinfo=timezone.utc)))
    props = Docx(str(c)).core_properties
    assert props.author == "합성 저자" and props.created.year == 2026


# ── V-07 라우팅 ─────────────────────────────────────────────────────
def test_v07_roman_chapters_are_body_and_ordered():
    from techdoc_core.routing_config import parse_card_id

    for cid in ("I.1", "II.10", "III.14", "IV.19", "IX.2", "XII.3.1"):
        assert parse_card_id(cid)[0] == "body", cid
    for cid in ("A-1", "C-1", "C.1", "D.1", "D1.L2", "C1-2", "I-1", "V-2"):
        assert parse_card_id(cid)[0] == "appendix", cid
    order = sorted(["IV.19", "II.10", "I.1", "II.6", "0"], key=lambda c: parse_card_id(c)[1])
    assert order == ["0", "I.1", "II.6", "II.10", "IV.19"]


def test_v07_digit_first_ids_with_letters_are_body():
    from techdoc_core.routing_config import parse_card_id

    for cid in ("2.1a", "3.A.1", "1.1", "C2.1"):
        assert parse_card_id(cid)[0] == "body", cid


def test_v07_series_key_of_roman_chapter():
    assert mt.series_key_of("II.10") == "II"
    assert mt.series_key_of("II.10.L2", 2) == "II.10"
    assert mt.series_key_of("1.2") == "1" and mt.series_key_of("A-1.4") == "A-1"


def test_v07_tree_buckets_roman_as_body(tmp_path):
    cards = _write_cards(tmp_path / "cards", {
        "0": _card(card_id="0"), "I.1": _card(card_id="I.1"), "II.10.L1": _card(card_id="II.10.L1"),
        "A-1": _card(card_id="A-1")})
    b = mt.bucket_cards(sorted(cards.glob("*_card.json")))
    assert [mt.card_id_of(f) for f in b["body"]] == ["0", "I.1", "II.10.L1"]
    assert [mt.card_id_of(f) for f in b["appendix"]] == ["A-1"]


@pytest.mark.parametrize("cid", ["1.1", "A-1.4", "0.2", "16.3", "G-1"])
def test_v07_existing_forms_unchanged(cid):
    from techdoc_core.routing_config import _NUM_RE, parse_card_id

    part, key = parse_card_id(cid)
    assert part == ("body" if cid[0].isdigit() else "appendix")
    assert key == tuple(int(n) for n in _NUM_RE.findall(cid))
