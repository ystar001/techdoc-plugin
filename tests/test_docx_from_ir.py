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

    def mermaid_svg(self, code: str) -> str:
        self.mermaids.append(code)
        if self.fail:
            raise RuntimeError("브라우저 없음")
        return '<svg class="fake-mermaid" viewBox="0 0 10 10"><text>도표</text></svg>'

    def math_svg(self, tex: str, display: bool) -> str:
        self.maths.append(tex)
        if self.fail:
            raise RuntimeError("브라우저 없음")
        return f'<svg class="fake-math" data-display="{int(display)}"><title>{tex}</title></svg>'

    def math_png(self, tex: str, display: bool) -> bytes:
        self.maths.append(tex)
        if self.fail:
            raise RuntimeError("브라우저 없음")
        return _png(6, 2)

    @property
    def maths(self) -> list[str]:
        if not hasattr(self, "_maths"):
            self._maths: list[str] = []
        return self._maths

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
    """F84 ① 재현 — 표 수·목록 항목 수·그림 수가 IR과 같고, 캡션·상자·인용·코드가 남는다."""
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


# ── d4 리뷰 1차 ──────────────────────────────────────────────────
MATH_MD = "에너지는 $E_k = mc^2$ 이다.\n\n$$\\int_0^1 x\\,dx$$\n"


def _external_refs(html: str, own: str) -> list[str]:
    """HTML이 밖에서 끌어오는 주소 — data:·#·http(s)·자기 파일 앵커가 아닌 src·href."""
    out = []
    for m in re.finditer(r'\b(?:src|href)="([^"]*)"', html):
        u = m.group(1)
        if u.startswith(("data:", "#", "http://", "https://", "mailto:")) or \
                u.split("#")[0] == own:
            continue
        out.append(u)
    return out


def test_single_html_is_self_contained(ir: Path, tmp_path: Path):
    """리뷰 1차 ① — 한 파일만 다른 폴더로 옮겨도 그림·도표·수식이 깨지지 않는다(외부 상대 경로 0).

    도표·수식은 빌드 때 인라인 SVG로, 이미지는 data URI로, 차트는 이미 인라인 SVG."""
    import shutil

    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.single_html import SingleHtmlExporter

    book = load_ir(ir)
    book.parts[0].chapters[0].md += "\n" + MATH_MD
    a = tmp_path / "a" / "book.html"
    raster = FakeRaster()
    stats = SingleHtmlExporter(load_tokens()).export(book, a, cite=_cite(ir), rasterizer=raster,
                                                     asset_dirs=[ir])
    moved = tmp_path / "elsewhere" / "book.html"
    moved.parent.mkdir()
    shutil.move(str(a), moved)
    html = moved.read_text(encoding="utf-8")
    assert _external_refs(html, "book.html") == []
    assert "<script" not in html  # 동봉 라이브러리 불필요
    assert not (tmp_path / "a" / "assets").exists()
    assert 'class="fake-mermaid"' in html and html.count('class="fake-math"') == 2
    assert re.search(r'<img[^>]+src="data:image/png;base64,', html)
    assert 'class="chart' in html and "<svg" in html
    assert "vendor_fallback" not in stats


def test_single_html_vendor_fallback_without_browser(ir: Path, tmp_path: Path):
    """브라우저가 없을 때만 동봉 라이브러리 폴백 — 통계에 사유 한 줄(렌더가 stderr로 알림)."""
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.single_html import SingleHtmlExporter

    out = tmp_path / "b" / "book.html"
    stats = SingleHtmlExporter(load_tokens()).export(load_ir(ir), out,
                                                     rasterizer=FakeRaster(fail=True))
    assert stats["vendor_fallback"]
    assert (out.parent / "assets" / "vendor" / "mermaid").is_dir()
    assert 'class="mermaid"' in out.read_text(encoding="utf-8")


def _md_tree(tmp_path: Path) -> Path:
    md_dir = tmp_path / "tree"
    ch = md_dir / "Part-본문" / "1"
    ch.mkdir(parents=True)
    (ch / "photo.png").write_bytes(_png(5, 5))
    (ch / "1.1. 관개.md").write_text("# 1.1 — 관개\n\n현장이다.\n\n![현장 사진](photo.png)\n\n"
                                    "*그림 1. 현장 사진*\n", encoding="utf-8")
    return md_dir


def test_from_md_images_resolved_into_ir(tmp_path: Path, monkeypatch):
    """리뷰 1차 ② — md 트리의 장 폴더 기준 이미지가 IR `figs/`로 들어가 HTML·DOCX·웹북 모두에 실린다."""
    from scripts.render import main

    md_dir = _md_tree(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "--from-md", str(md_dir), "--formats",
                                      "html,docx", "--gate", "off", "-o", str(out)])
    import techdoc_core.render.raster as raster_mod
    monkeypatch.setattr(raster_mod, "PlaywrightRasterizer", lambda *a, **k: FakeRaster())
    assert main() == 0
    ir_dir = out / "render" / "ir"
    figs = [p for p in (ir_dir / "figs").iterdir() if p.suffix == ".png"]
    assert len(figs) == 1
    md = load_ir(ir_dir).chapters()[0].md
    assert f"(figs/{figs[0].name})" in md
    html = next(out.glob("*.html")).read_text(encoding="utf-8")
    assert re.search(r'<img[^>]+src="data:image/png;base64,', html)
    assert len(Docx(str(next(out.glob("*.docx")))).inline_shapes) == 1

    from techdoc_core.renderers.webbook import WebbookExporter
    wb = tmp_path / "wb"
    WebbookExporter().export_md_dir(md_dir, wb)
    page = next(wb.glob("Part-*/**/*.html"))
    src = re.search(r'<img[^>]+src="([^"]+)"', page.read_text(encoding="utf-8")).group(1)
    assert (page.parent / src).resolve().is_file()


def test_default_pdf_failure_is_nonzero(tmp_path: Path, monkeypatch, capsys):
    """리뷰 1차 ③ — PDF를 요청했는데 못 만들면(Chromium 131 미만 등) 종료 코드가 0이 아니다.
    다른 형식은 그대로 만들고, 메시지는 「Chromium 131+ 또는 --legacy」를 알린다."""
    from scripts.render import main
    from techdoc_core.renderers import pdf_book

    def boom(self, *a, **k):
        raise pdf_book.PdfBookError("chromium 120은 @page 여백 상자를 지원하지 않는다")

    monkeypatch.setattr(pdf_book.PdfBookExporter, "export", boom)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(_doc_json(tmp_path)), "--formats",
                                      "pdf,md", "--gate", "off", "-o", str(out)])
    assert main() != 0
    err = capsys.readouterr().err
    assert "Chromium 131" in err and "--legacy" in err
    assert next(out.glob("*.md")).is_file()


def test_docx_page_numbers(ir: Path, tmp_path: Path):
    """리뷰 1차 ④ — 바닥글 쪽 번호(PAGE 필드, 토큰 글꼴·크기), 앞붙이 로마 숫자 · 본문 1부터 아라비아."""
    from techdoc_core.design.tokens import load_tokens

    out = tmp_path / "a.docx"
    _export(ir, out)
    doc = Docx(str(out))
    assert len(doc.sections) == 2
    front, body = (s._sectPr for s in doc.sections)
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    assert front.find(f"{ns}pgNumType").get(f"{ns}fmt") == "lowerRoman"
    pg = body.find(f"{ns}pgNumType")
    assert pg.get(f"{ns}start") == "1" and pg.get(f"{ns}fmt") == "decimal"
    foot = doc.sections[0].footer
    assert "PAGE" in foot._element.xml
    run = next(r for p in foot.paragraphs for r in p.runs if r.font.size is not None)
    assert run.font.size.pt == pytest.approx(load_tokens().pt("print.size.folio"))


def _ir_with(tmp_path: Path, body: str) -> Path:
    cards = tmp_path / "c2"
    cards.mkdir()
    (cards / "1.1_card.json").write_text(json.dumps(
        {"card_id": "1.1", "title": "수식", "sections": {"sec1": {"title": "본문", "body": body}}},
        ensure_ascii=False), encoding="utf-8")
    build_ir_from_cards(cards, tmp_path / "o2")
    return tmp_path / "o2" / "render" / "ir"


def test_docx_math_as_picture_with_alt(tmp_path: Path):
    """리뷰 1차 ⑤ — 수식은 동봉 MathJax로 그린 그림(alt = LaTeX 원문). 못 그리면 원문 글 + 보고."""
    from techdoc_core.renderers.docx_export import DocxExporter

    ir_dir = _ir_with(tmp_path, MATH_MD)
    raster = FakeRaster()
    out = tmp_path / "m.docx"
    rep = DocxExporter().from_ir(ir_dir, out, rasterizer=raster)
    doc = Docx(str(out))
    assert raster.maths == ["E_k = mc^2", "\\int_0^1 x\\,dx"]
    assert len(doc.inline_shapes) == 2 and rep.figures == 2
    descr = re.findall(r'<wp:docPr [^>]*descr="([^"]*)"', doc.element.xml)
    assert "E_k = mc^2" in descr
    text = _all_text(doc)
    assert "$" not in text and "에너지는" in text

    bad = tmp_path / "m2.docx"
    rep2 = DocxExporter().from_ir(ir_dir, bad, rasterizer=FakeRaster(fail=True))
    assert "E_k = mc^2" in _all_text(Docx(str(bad)))
    assert any("수식" in f for f in rep2.fallbacks)


def test_docx_merged_header_cells(tmp_path: Path):
    """리뷰 1차 ⑥ — 표의 colspan·rowspan은 Word 병합 칸으로."""
    from techdoc_core.renderers.docx_export import DocxExporter

    table = ('<table><tr><th colspan="2">묶은 머리</th><th rowspan="2">세로</th></tr>'
             "<tr><td>가</td><td>나</td></tr></table>")
    ir_dir = _ir_with(tmp_path, table)
    out = tmp_path / "t.docx"
    DocxExporter().from_ir(ir_dir, out, rasterizer=FakeRaster())
    t = Docx(str(out)).tables[0]
    xml = t._tbl.xml
    assert 'w:gridSpan w:val="2"' in xml and "w:vMerge" in xml
    assert t.cell(0, 0).text == "묶은 머리" and t.cell(1, 1).text == "나"
    assert t.cell(1, 2).text == "세로"


def test_docx_reference_url_keeps_space(tmp_path: Path):
    """리뷰 1차 ⑥ — 참고문헌 항목 끝 URL 앞 공백이 지워지지 않는다."""
    from techdoc_core.renderers.docx_export import DocxExporter

    ir_dir = _ir_with(tmp_path, "근거다 [REF-001].")
    refs = tmp_path / "r.json"
    refs.write_text(json.dumps({"refs": [{"id": "REF-001", "authors": ["Kim, C."], "year": 2020,
                                          "title": "T", "url": "https://x.org/a"}]}),
                    encoding="utf-8")
    out = tmp_path / "u.docx"
    DocxExporter().from_ir(ir_dir, out, cite=CiteIndex.from_reference_list(refs),
                           rasterizer=FakeRaster())
    entry = next(p for p in Docx(str(out)).paragraphs if p.style.name == "Reference")
    assert entry.text == "Kim, C. (2020). T. https://x.org/a"


LEGACY_FIX = Path(__file__).resolve().parent / "fixtures" / "legacy_d4"


def _lf(b: bytes) -> bytes:
    """줄끝만 맞춘다 — 옛 경로는 `write_text`(Windows에서 CRLF)로 쓰고, git은 체크아웃 줄끝을 바꾼다."""
    return b.replace(b"\r\n", b"\n")


def test_legacy_output_bytes_unchanged(tmp_path: Path, monkeypatch):
    """리뷰 1·2차 — `--legacy` HTML·MD가 d4 첫 커밋(92c731c) 옛 경로 출력과 같다(줄끝 외 바이트 동일).

    기대 파일은 92c731c 작업 트리에서 같은 입력(`fixtures/legacy_d4/document_final.json`)으로
    `render --legacy --formats html,md --gate off`를 돌려 얻은 것(트리 안 함수와 비교하지 않음)."""
    import scripts.render as r

    out = tmp_path / "legacy"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(LEGACY_FIX / "document_final.json"),
                                      "--formats", "html,md", "--legacy", "--gate", "off",
                                      "-o", str(out)])
    assert r.main() == 0
    assert _lf(next(out.glob("*.html")).read_bytes()) == \
        _lf((LEGACY_FIX / "expected_92c731c.html").read_bytes())
    assert _lf(next(out.glob("*.md")).read_bytes()) == \
        _lf((LEGACY_FIX / "expected_92c731c.md").read_bytes())


# ── d4 리뷰 2차 ──────────────────────────────────────────────────
def test_single_html_centres_display_math_and_diagrams(tmp_path: Path):
    """리뷰 2차 ① — 단일 HTML 전용 CSS: 따로 선 수식·도표 가운데(웹북 CSS 바이트는 그대로)."""
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.single_html import SingleHtmlExporter
    from techdoc_core.renderers.webbook import _css

    ir_dir = _ir_with(tmp_path, MATH_MD + "\n```mermaid\ngraph TD; A-->B\n```\n")
    out = tmp_path / "s.html"
    t = load_tokens()
    SingleHtmlExporter(t).export(load_ir(ir_dir), out, rasterizer=FakeRaster())
    css = "".join(re.findall(r"<style>(.*?)</style>", out.read_text(encoding="utf-8"), re.S))
    flat = re.sub(r"\s+", "", css)
    assert ".article.math-display{display:flex;justify-content:center;" in flat
    assert ".articlefigure.diagram{" in flat and "text-align:center" in flat
    assert ".articlefigure.diagramsvg{max-width:100%;height:auto}" in flat
    assert ".math-display" not in _css(t)  # 웹북 기본 층은 그대로


def test_table_column_alignment_kept(tmp_path: Path):
    """리뷰 2차 ② — md 열 정렬(`:--`·`--:`·`:-:`)이 HTML(단일·웹북 공용 md_to_html)과 DOCX에 남는다."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    from techdoc_core.renderers.docx_export import DocxExporter
    from techdoc_core.renderers.webbook_md2html import md_to_html

    md = "| 왼 | 오른 | 가운데 |\n|:--|--:|:-:|\n| 1 | 2 | 3 |\n"
    html = md_to_html(md)[0]
    assert re.findall(r'<td style="text-align: (\w+);">', html) == ["left", "right", "center"]
    ir_dir = _ir_with(tmp_path, md)
    out = tmp_path / "a.docx"
    DocxExporter().from_ir(ir_dir, out, rasterizer=FakeRaster())
    row = Docx(str(out)).tables[0].rows[1]
    assert [c.paragraphs[0].alignment for c in row.cells] == [
        WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.CENTER]


def test_docx_control_characters_stripped_and_counted(tmp_path: Path):
    """리뷰 2차 ③ — md 속 제어 문자(폼 피드 등)가 lxml을 죽이지 않는다: 빼고 건수 보고, 글은 남는다."""
    from techdoc_core.renderers.docx_export import DocxExporter

    ir_dir = _ir_with(tmp_path, "앞 글\x0c뒤 글이다.\x01 끝.")
    out = tmp_path / "c.docx"
    rep = DocxExporter().from_ir(ir_dir, out, rasterizer=FakeRaster())
    text = _all_text(Docx(str(out)))
    assert "앞 글" in text and "뒤 글이다." in text and "끝." in text
    assert "\x0c" not in text and rep.control_chars == 2


def test_docx_mermaid_picture_has_alt(ir: Path, tmp_path: Path):
    """리뷰 2차 ④ — 도표 그림의 대체 글 = 캡션(있으면) 또는 원문 첫 줄."""
    out = tmp_path / "a.docx"
    _export(ir, out)
    descr = re.findall(r'<wp:docPr [^>]*descr="([^"]*)"', Docx(str(out)).element.xml)
    assert "그림 1. 처리 흐름" in descr
