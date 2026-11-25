"""DOCX·MD를 IR에서 (v1.12-d4, F84①·F93·F92·설계 Q6).

- F84①: DOCX가 HTML을 문장 평문으로 풀지 않고 표·목록·그림·캡션·상자를 구조로 싣는다
- Word 차례 필드 · 저자-연도 인용(독자에게 REF 번호 없음) · 참고문헌 절
- 결정성(G13): 같은 IR → 같은 DOCX 바이트(zip 시각·core properties 고정), 같은 MD
- 단일파일 기본 경로 = IR + 토큰(F92), 옛 `document_final.json → HTML` 경로는 `--legacy`
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path

import pytest

pytest.importorskip("docx")

from docx import Document as Docx

from techdoc_core.render import build_ir_from_cards, load_ir
from techdoc_core.renderers.cite import CiteIndex

REFS = [
    {"id": "REF-001", "authors": ["Kim, C."], "year": 2020, "title": "Irrigation"},
    {"id": "REF-002", "authors": ["Lee, H."], "year": 2021, "title": "Sensors"},
]

CHART = json.dumps({"type": "bar", "title": "수확량", "categories": ["가", "나"],
                    "values": [3, 5], "caption": "그림 2. 수확량 비교 [REF-002]"},
                   ensure_ascii=False)

BODY1 = (
    "관개 시스템은 물을 아낀다 [REF-001].\n\n"
    "| 항목 | 값 |\n|---|---|\n| 유량 | 3 |\n| 압력 | 5 |\n\n"
    "*표 1. 관개 지표*\n\n"
    "- 첫째\n    - 둘째 안\n- 셋째\n\n"
    "1. 하나\n2. 둘\n\n"
    "> 인용 글이다.\n\n"
    "```python\nprint('x')\n```\n\n"
    '!!! 핵심 "요점"\n    상자 안 글이다.\n'
)
BODY2 = f"수확량은 그림 2와 같다.\n\n```chart\n{CHART}\n```\n"


def _png(w: int = 4, h: int = 3) -> bytes:
    """작은 유효 PNG (python-docx가 크기를 읽는다)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


class FakeRaster:
    """브라우저 없이 그림 자리를 시험 — 받은 원문을 기록하고 작은 PNG를 준다."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.svgs: list[str] = []
        self.mermaids: list[str] = []

    def svg_png(self, svg: str) -> bytes:
        self.svgs.append(svg)
        if self.fail:
            raise RuntimeError("브라우저 없음")
        return _png()

    def mermaid_png(self, code: str) -> bytes:
        self.mermaids.append(code)
        if self.fail:
            raise RuntimeError("브라우저 없음")
        return _png()

    def close(self) -> None:
        pass


@pytest.fixture
def ir(tmp_path: Path) -> Path:
    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "fig.png").write_bytes(_png(8, 6))
    card = {"card_id": "1.1", "title": "관개 개요",
            "sections": {"sec1": {"title": "정의", "body": BODY1},
                         "sec2": {"title": "성과", "body": BODY2}},
            "diagrams": [{"mermaid": "graph TD; A-->B", "caption": "그림 1. 처리 흐름"}],
            "figures": [{"path": "fig.png", "caption": "그림 3. 현장 사진"}]}
    (cards / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    refs = tmp_path / "reference_list.json"
    refs.write_text(json.dumps({"refs": REFS}, ensure_ascii=False), encoding="utf-8")
    build_ir_from_cards(cards, tmp_path / "out", refs=refs)
    return tmp_path / "out" / "render" / "ir"


def _cite(ir_dir: Path) -> CiteIndex:
    return CiteIndex.from_reference_list(ir_dir.parent.parent.parent / "reference_list.json")


def _export(ir_dir: Path, out: Path, raster=None, cite=True):
    from techdoc_core.renderers.docx_export import DocxExporter

    return DocxExporter().from_ir(ir_dir, out, cite=_cite(ir_dir) if cite else None,
                                  rasterizer=raster or FakeRaster(),
                                  asset_dirs=[ir_dir.parent.parent.parent / "cards"])


def _ir_counts(ir_dir: Path) -> tuple[int, int]:
    """IR md의 (표 수, 목록 항목 수) — 코드 펜스 밖."""
    tables = items = 0
    for ch in load_ir(ir_dir).chapters():
        fenced = False
        for line in ch.md.splitlines():
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            if re.match(r"^\|?\s*:?-{3,}", line):
                tables += 1
            if re.match(r"^\s*(?:[-*+]|\d+\.)\s", line):
                items += 1
    return tables, items


def _all_text(doc) -> str:
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            parts += [c.text for c in row.cells]
    return "\n".join(parts)


# ── F84① 구조 보존 ───────────────────────────────────────────────
def test_f84_docx_keeps_tables_lists_images(ir: Path, tmp_path: Path):
    """F84① — 표 수·목록 항목 수·그림 수가 IR과 같고, 캡션·상자·인용·코드가 남는다."""
    out = tmp_path / "a.docx"
    rep = _export(ir, out)
    doc = Docx(str(out))
    tables, items = _ir_counts(ir)
    assert tables == 1 and items == 5
    assert len(doc.tables) == tables
    lists = [p for p in doc.paragraphs if p.style.name.startswith("List")]
    assert len(lists) == items
    # 중첩 목록 — 둘째 단계 항목은 둘째 단계 스타일
    nested = next(p for p in lists if p.text == "둘째 안")
    assert nested.style.name.endswith("2")
    # 번호 목록은 번호 스타일
    assert next(p for p in lists if p.text == "하나").style.name.startswith("List Number")
    assert len(doc.inline_shapes) == len(load_ir(ir).figures) == 3
    assert rep.figures == 3 and not rep.fallbacks
    # 표 머리 행 반복(w:tblHeader)
    assert doc.tables[0].rows[0]._tr.xpath("./w:trPr/w:tblHeader")
    assert [c.text for c in doc.tables[0].rows[1].cells] == ["유량", "3"]
    caps = [p.text for p in doc.paragraphs if p.style.name == "Caption"]
    for cap in ("표 1. 관개 지표", "그림 1. 처리 흐름", "현장 사진", "수확량 비교"):
        assert any(cap in c for c in caps), (cap, caps)
    text = _all_text(doc)
    assert "인용 글이다." in text and "상자 안 글이다." in text and "요점" in text
    code = next(p for p in doc.paragraphs if "print('x')" in p.text)
    assert code.style.name == "Code"


def test_f84_docx_author_year_and_references(ir: Path, tmp_path: Path):
    """인용은 저자-연도(독자에게 REF 번호 없음), 쓰인 문헌만 참고문헌 절에."""
    out = tmp_path / "a.docx"
    _export(ir, out)
    doc = Docx(str(out))
    text = _all_text(doc)
    assert "REF-" not in text
    assert "(Kim, 2020)" in text
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert "참고문헌" in heads
    assert any(p.text.startswith("Kim, C. (2020).") for p in doc.paragraphs)
    # 본문 인용은 참고문헌 항목 책갈피로 가는 문서 안 링크
    xml = doc.element.xml
    anchors = set(re.findall(r'w:anchor="([^"]+)"', xml))
    marks = set(re.findall(r'w:bookmarkStart [^>]*w:name="([^"]+)"', xml))
    assert anchors and anchors <= marks


def test_docx_toc_field(ir: Path, tmp_path: Path):
    """Word 차례 필드(TOC \\o) — 열 때 갱신하도록 설정에 updateFields."""
    out = tmp_path / "a.docx"
    _export(ir, out)
    with zipfile.ZipFile(out) as z:
        body = z.read("word/document.xml").decode("utf-8")
        settings = z.read("word/settings.xml").decode("utf-8")
    assert re.search(r"<w:instrText[^>]*>\s*TOC \\o &quot;1-3&quot;", body) or \
        re.search(r'<w:instrText[^>]*>\s*TOC \\o "1-3"', body)
    assert "w:updateFields" in settings


def test_docx_deterministic(ir: Path, tmp_path: Path, monkeypatch):
    """G13 — 같은 IR → 같은 DOCX 바이트. 시각은 SOURCE_DATE_EPOCH 또는 IR 원천 해시."""
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    a, b = tmp_path / "a.docx", tmp_path / "b.docx"
    _export(ir, a)
    _export(ir, b)
    assert hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest()
    with zipfile.ZipFile(a) as z:
        assert len({i.date_time for i in z.infolist()}) == 1
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    c = tmp_path / "c.docx"
    _export(ir, c)
    props = Docx(str(c)).core_properties
    assert int(props.created.timestamp()) == 1700000000
    assert props.modified == props.created



def test_docx_figure_fallback_keeps_caption(ir: Path, tmp_path: Path):
    """그림을 못 그리면 버리지 않는다 — 캡션 + 오류 표지 + (도표는) 원문 코드 블록, 보고에 남김."""
    out = tmp_path / "a.docx"
    rep = _export(ir, out, raster=FakeRaster(fail=True))
    doc = Docx(str(out))
    text = _all_text(doc)
    assert "그림 1. 처리 흐름" in text and "수확량 비교" in text
    assert "graph TD; A-->B" in text
    assert len(rep.fallbacks) == 2  # 도표 1 + 차트 1 (사진 파일은 그대로 들어감)
    assert sum("그림을 넣지 못함" in p.text for p in doc.paragraphs) == 2
    assert len(doc.inline_shapes) == 1


def test_docx_uses_tokens(ir: Path, tmp_path: Path):
    """글꼴·크기·색은 토큰 — 본문 크기 print.size.body, 제목 색 테마 heading."""
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.docx_export import DocxExporter

    t = load_tokens(theme="green")
    out = tmp_path / "a.docx"
    DocxExporter().from_ir(ir, out, t, cite=_cite(ir), rasterizer=FakeRaster())
    doc = Docx(str(out))
    normal = doc.styles["Normal"].font
    assert normal.size.pt == pytest.approx(t.pt("print.size.body"))
    assert normal.name == t.get("font.body")[0]
    h = doc.styles["Heading 1"].font
    assert str(h.color.rgb) == str(t.get("color.theme.heading")).lstrip("#").upper()


# ── MD ───────────────────────────────────────────────────────────
def test_md_from_ir_equals_ir_md(ir: Path, tmp_path: Path):
    """F93 — MD = IR 장 md 그대로(인용 색인 없을 때). 색인이 있으면 인용만 독자 표기로 + 참고문헌 절."""
    from techdoc_core.renderers.md_export import MarkdownExporter

    book = load_ir(ir)
    plain = MarkdownExporter().from_ir(ir, tmp_path / "a.md")
    text = plain.read_text(encoding="utf-8")
    for ch in book.chapters():
        assert ch.md in text
    again = MarkdownExporter().from_ir(ir, tmp_path / "b.md").read_bytes()
    assert again == plain.read_bytes()

    cited = MarkdownExporter().from_ir(ir, tmp_path / "c.md", cite=_cite(ir))
    ctext = cited.read_text(encoding="utf-8")
    body = ctext.split("## 참고문헌")[0]
    outside_fences = re.sub(r"```.*?```", "", body, flags=re.S)
    assert "REF-" not in outside_fences
    assert "(Kim, 2020)" in body
    assert "## 참고문헌" in ctext and "Kim, C. (2020)." in ctext


# ── render.py — 기본 = IR, --legacy = 옛 경로 ────────────────────
def _doc_json(tmp_path: Path) -> Path:
    from techdoc_core.models import Document, DocumentSection, TechCard

    doc = Document(
        title="관개 보고서",
        sections=[DocumentSection(section_id="1", title="관개",
                                  html_content="<p>개요 글이다 [REF-001].</p>")],
        tech_cards=[TechCard(id="1.1", name="점적 관개",
                             overview="<p>점적 관개는 물을 아낀다.</p>",
                             performance="<table><tr><th>지표</th><th>값</th></tr>"
                                         "<tr><td>효율</td><td>90%</td></tr></table>",
                             principle="<ul><li>압력</li><li>유량</li></ul>")],
    )
    p = tmp_path / "document_final.json"
    doc.save(p)
    (tmp_path / "reference_list.json").write_text(json.dumps({"refs": REFS}, ensure_ascii=False),
                                                  encoding="utf-8")
    return p


def test_render_legacy_flag_keeps_old_path(tmp_path: Path, monkeypatch):
    """--legacy — 옛 document_final.json → HTML(design_templates) 경로 그대로, IR을 만들지 않는다."""
    from scripts.render import main

    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(_doc_json(tmp_path)), "--formats",
                                      "html", "--legacy", "--gate", "off", "-o", str(out)])
    assert main() == 0
    html = next(out.glob("*.html")).read_text(encoding="utf-8")
    assert 'class="doc-section"' in html
    assert not (out / "render" / "ir").exists()


def test_default_render_uses_ir(tmp_path: Path, monkeypatch, capsys):
    """F93·설계 Q6 — 기본 단일파일 경로 = IR — `render/ir/` 생성, HTML·DOCX·MD가 IR에서, design_templates 없음."""
    from scripts.render import main

    out = tmp_path / "out"
    doc = _doc_json(tmp_path)
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(doc), "--formats", "html,docx,md",
                                      "--refs", str(tmp_path / "reference_list.json"),
                                      "--gate", "off", "-o", str(out)])
    assert main() == 0
    assert (out / "render" / "ir" / "book.json").is_file()
    html = next(out.glob("*.html")).read_text(encoding="utf-8")
    visible = re.sub(r"<[^>]+>", "", html)
    assert 'class="doc-section"' not in html and "REF-" not in visible
    assert "점적 관개는 물을 아낀다." in visible and "(Kim, 2020)" in visible
    assert 'href="' + next(out.glob("*.html")).name + '#ref-001"' in html  # 같은 파일 참고문헌으로
    d = Docx(str(next(out.glob("*.docx"))))
    assert len(d.tables) == 1
    assert [p.text for p in d.paragraphs if p.style.name.startswith("List")] == ["압력", "유량"]
    md = next(out.glob("*.md")).read_text(encoding="utf-8")
    assert "점적 관개는 물을 아낀다." in md and "## 참고문헌" in md


def test_f92_default_render_project_tokens_and_theme(tmp_path: Path, monkeypatch):
    """F92 — 기본 경로 DOCX·HTML이 설정 층 토큰과 설정 design.theme(웹북과 같게)을 따른다."""
    import yaml

    from scripts.render import main
    from techdoc_core.design.tokens import load_tokens

    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "techdoc.project.yaml").write_text("design:\n  theme: green\n  tokens: t.yaml\n",
                                               encoding="utf-8")
    (proj / "t.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": [
        {"name": "print.size.body", "value": 11.5, "unit": "pt", "class": "readability",
         "why": "프로젝트 본문 크기", "override": True}]}, allow_unicode=True), encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(_doc_json(tmp_path)), "--formats",
                                      "html,docx", "--project", str(proj), "--gate", "off",
                                      "-o", str(out)])
    assert main() == 0
    d = Docx(str(next(out.glob("*.docx"))))
    assert d.styles["Normal"].font.size.pt == pytest.approx(11.5)
    green = load_tokens(theme="green").get("color.theme.heading")
    assert str(d.styles["Heading 1"].font.color.rgb) == str(green).lstrip("#").upper()
    html = next(out.glob("*.html")).read_text(encoding="utf-8")
    assert str(green) in html


def test_default_render_pdf_goes_through_book_pdf(tmp_path: Path, monkeypatch):
    """기본 경로 PDF = IR 웹북을 인쇄하는 책 조판 PDF(F84② 책갈피·F90) — 옛 pdf_export가 아니다."""
    from scripts.render import main
    from techdoc_core.renderers import pdf_book

    seen = {}

    class _Rep:
        def __init__(self) -> None:
            self.figure_errors: list = []
            self.figures_below_min: list = []

        def lines(self):
            return []

        def problems(self):
            return []

    def fake_export(self, webbook_dir, book, out, **kw):
        seen["webbook"] = Path(webbook_dir)
        seen["out"] = Path(out)
        seen["chapters"] = len(book.chapters())
        return _Rep()

    monkeypatch.setattr(pdf_book.PdfBookExporter, "export", fake_export)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(_doc_json(tmp_path)), "--formats", "pdf",
                                      "--gate", "off", "-o", str(out)])
    assert main() == 0
    assert (seen["webbook"] / "index.html").is_file()
    assert seen["out"].suffix == ".pdf" and seen["out"].parent == out
    assert seen["chapters"] == 2
