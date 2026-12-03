"""DOCX from IR — 장 md → (웹북과 같은 md 변환) HTML 구조 → python-docx (v1.12-d4, F84①·F93).

옛 `DOCXExporter`(HTML 태그를 지우고 문장 단위로 쪼갬 — 표·목록·그림 소실, F84)를 대신한다.
md 해석은 웹북과 같은 `md_to_html`(표 정규화·상자·인용 자리표시·차트 SVG·mermaid 보호)을 쓰고,
그 HTML 구조를 Word 구조로 옮긴다.

- 제목 단계(Heading 1~) · 표(머리 행 반복 `w:tblHeader`, 머리 칸 음영) · 목록(중첩 단계 스타일,
  번호 목록은 목록마다 1부터) · 인용(Quote) · 코드(Code) · 상자(왼쪽 선 + 제목) · 캡션(Caption)
- 그림: 차트는 `charts.render_chart`가 낸 SVG, 도표는 동봉 mermaid를 PNG로(`render.raster`), 이미지 파일은
  그대로. 못 넣으면 **버리지 않고** 오류 표지 + (도표면) 원문 코드 블록 + 캡션을 남기고 보고서에 적는다
- Word 차례 필드(`TOC \\o "1-3" \\h \\z \\u`, 열 때 갱신 `w:updateFields`)
- 인용: 저자-연도(`renderers/cite.py`, 독자에게 REF 번호 없음) — 참고문헌 항목 책갈피로 가는 문서 안 링크,
  끝에 참고문헌 절(쓰인 문헌만, APA 순서, 발췌 전문)
- 글꼴·크기·색·판면은 토큰에서만(F92) — 리터럴 0(`scripts/check_design_literals`)
- 결정성(G13): core properties 시각과 zip 항목 시각은 입력에서 온 문서 날짜(`render.docmeta` —
  SOURCE_DATE_EPOCH → 표지 date → 기획서 승인 시각)에서. 날짜가 없으면 시각 칸을 지우고 zip 시각은
  1980-01-01(가짜 날짜 금지, 검증 V-13). 지은이도 입력에서 온 값만

LLM 호출 0회.
"""
from __future__ import annotations

import io
import re
import struct
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from techdoc_core.design.tokens import Tokens, load_tokens
from techdoc_core.render.docmeta import DocMeta, source_date_epoch
from techdoc_core.render.ir import load_ir
from techdoc_core.renderers.cite import CiteIndex, cited_ids
from techdoc_core.renderers.webbook_md2html import md_to_html

REF_HREF = "tdref"  # 인용 링크 표지 — `tdref#ref-012` → 문서 안 책갈피 `ref_012`
_TOC_INSTR = 'TOC \\o "1-3" \\h \\z \\u'
_SVG_RE = re.compile(r"<svg\b.*?</svg>", re.S | re.I)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # XML 1.0 밖 제어 문자 (탭·줄끝은 허용)
_VOID = {"br", "img", "hr", "meta", "input", "wbr", "col", "source", "link", "tdsvg", "tdmath",
         "tdmathd"}
_INLINE = {"a", "strong", "b", "em", "i", "code", "span", "sup", "sub", "br", "img", "u", "s",
           "del", "mark", "small", "abbr", "kbd", "q", "cite", "label", "time", "var", "ins",
           "tdmath"}
_CALLOUT = {"key": "color.callout.key", "formula": "color.callout.formula",
            "example": "color.callout.example", "caution": "color.semantic.caution",
            "definition": "color.semantic.info"}
_HEADING_SIZE = {1: "print.size.h1", 2: "print.size.h2", 3: "print.size.h3"}
_SCALE_HINT = 2  # render.raster 기기 배율 — PNG 픽셀을 CSS 픽셀로 되돌린다
_CSS_PX_PER_IN = 96
_MM_PER_IN = 25.4
_SETTINGS_AFTER_UPDATE = ("w:hdrShapeDefaults", "w:footnotePr", "w:endnotePr", "w:compat",
                          "w:docVars", "w:rsids", "m:mathPr", "w:attachedSchema",
                          "w:themeFontLang", "w:clrSchemeMapping", "w:doNotIncludeSubdocsInStats",
                          "w:doNotAutoCompressPictures", "w:forceUpgrade", "w:captions",
                          "w:readModeInkLockDown", "w:smartTagType", "sl:schemaLibrary",
                          "w:shapeDefaults", "w:doNotEmbedSmartTags", "w:decimalSymbol",
                          "w:listSeparator")
_SETTINGS_AFTER_MIRROR = ("w:alignBordersAndEdges", "w:bordersDoNotSurroundHeader",
                          "w:bordersDoNotSurroundFooter", "w:gutterAtTop", "w:hideSpellingErrors",
                          "w:hideGrammaticalErrors", "w:activeWritingStyle", "w:proofState",
                          "w:formsDesign", "w:attachedTemplate", "w:linkStyles",
                          "w:stylePaneFormatFilter", "w:stylePaneSortMethod", "w:documentType",
                          "w:mailMerge", "w:revisionView", "w:trackRevisions", "w:doNotTrackMoves",
                          "w:doNotTrackFormatting", "w:documentProtection",
                          "w:autoFormatOverride", "w:styleLockTheme", "w:styleLockQFSet",
                          "w:defaultTabStop", *_SETTINGS_AFTER_UPDATE)
_PBDR_AFTER = ("w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
               "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi",
               "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
               "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection",
               "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle",
               "w:rPr", "w:sectPr", "w:pPrChange")
_SHD_AFTER = ("w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")


@dataclass
class DocxReport:
    """DOCX 한 벌의 결과 — 넣은 그림 수와 못 넣은 그림(자리·사유)."""

    path: Path
    figures: int = 0
    fallbacks: list[str] = field(default_factory=list)
    chart_errors: list[str] = field(default_factory=list)
    control_chars: int = 0  # 뺀 제어 문자 수(XML에 못 싣는 글자 — 폼 피드 등, d4 리뷰 2차)
    citations: dict | None = None
    dropped_links: list[str] = field(default_factory=list)  # 글만 남기고 뗀 상대 링크(로컬 파일 등)


# ── 고정 시각 (G13) ──────────────────────────────────────────────
def _zip_time(dt: datetime | None) -> tuple:
    """zip 항목 시각 — 문서 날짜, 없으면 zip 날짜 하한(1980-01-01, 날짜 없음의 관례)."""
    floor = datetime(1980, 1, 1, tzinfo=timezone.utc)  # zip 날짜 하한
    return (max(dt, floor) if dt is not None else floor).timetuple()[:6]


def _set_dates(props, when: datetime | None) -> None:
    """core properties 만든·고친 시각 — 날짜가 없으면 칸을 지운다(python-docx 틀의 2013년 값을 남기지 않음,
    검증 V-13)."""
    if when is not None:
        props.created = when
        props.modified = when
        return
    el = props._element
    for tag in ("created", "modified"):
        for node in el.findall(f"{{http://purl.org/dc/terms/}}{tag}"):
            el.remove(node)


def _stable_zip(data: bytes, dt: datetime | None) -> bytes:
    """python-docx가 벽시계로 찍은 zip 항목 시각을 고정 시각으로 다시 쓴다(항목 순서·내용 그대로)."""
    stamp = _zip_time(dt)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zin, \
            zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            zi = zipfile.ZipInfo(info.filename, date_time=stamp)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            zi.create_system = 0
            zout.writestr(zi, zin.read(info.filename))
    return out.getvalue()


# ── HTML → 작은 트리 ─────────────────────────────────────────────
class _N:
    __slots__ = ("attrs", "kids", "tag")

    def __init__(self, tag: str, attrs: dict) -> None:
        self.tag = tag
        self.attrs = attrs
        self.kids: list = []

    def cls(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def text(self) -> str:
        return "".join(k if isinstance(k, str) else k.text() for k in self.kids)


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _N("root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        n = _N(tag, {k: (v or "") for k, v in attrs})
        self.stack[-1].kids.append(n)
        if tag not in _VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(_N(tag, {k: (v or "") for k, v in attrs}))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def _parse(html: str) -> _N:
    p = _Tree()
    p.feed(html)
    p.close()
    return p.root


def _mark_name(raw: str) -> str:
    """앵커 → Word 책갈피 이름(영숫자·밑줄, 글자로 시작, 40자 안)."""
    name = re.sub(r"[^0-9A-Za-z_]", "_", raw or "")
    if not name[:1].isalpha():
        name = "b_" + name
    return name[:40]


def _png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    return None


# ── 내보내기 ─────────────────────────────────────────────────────
class _Ctx:
    """블록 흐름의 문맥 — 문단 스타일·목록 단계·상자 종류·표 칸."""

    __slots__ = ("admon", "caption", "cell", "indent", "quote")

    def __init__(self, **kw) -> None:
        self.quote = kw.get("quote", False)
        self.admon = kw.get("admon", "")
        self.cell = kw.get("cell")
        self.indent = kw.get("indent", 0)
        self.caption = kw.get("caption", False)

    def but(self, **kw) -> _Ctx:
        d = {k: getattr(self, k) for k in self.__slots__}
        d.update(kw)
        return _Ctx(**d)


class DocxExporter:
    """IR(`render/ir/`) → DOCX. 옛 HTML 평문 변환(`DOCXExporter.export`)은 `--legacy`에만 남는다."""

    def from_ir(self, ir_dir: Path | str, out: Path | str, tokens: Tokens | None = None, *,
                cite: CiteIndex | None = None, rasterizer=None,
                asset_dirs: list[Path | str] | None = None, attr_list: bool = False,
                title: str = "", meta: DocMeta | None = None) -> DocxReport:
        """IR 폴더 → `out` DOCX. tokens 없으면 본체 + light.

        cite: 인용 색인(전체 목록). 주면 본문 인용을 저자-연도로, 쓰인 문헌만 참고문헌 절에.
        rasterizer: `svg_png(svg)`·`mermaid_png(code)`·`close()`를 가진 것. 없으면 Playwright
            (`render.raster.PlaywrightRasterizer`) — 없거나 실패하면 그림 자리에 표지·원문·캡션.
        asset_dirs: md 이미지 상대 경로를 찾을 폴더들(앞에서부터). IR 폴더는 늘 마지막에 본다.
        """
        from docx import Document as Docx

        ir_dir = Path(ir_dir)
        out = Path(out)
        book = load_ir(ir_dir)
        self.t = tokens if tokens is not None else load_tokens()
        own_raster = rasterizer is None
        if own_raster:
            from techdoc_core.render.raster import PlaywrightRasterizer
            rasterizer = PlaywrightRasterizer(self.t)
        self.raster = rasterizer
        self.dirs = [Path(d) for d in (asset_dirs or [])] + [ir_dir]
        self.report = DocxReport(out)
        self._marks: dict[str, str] = {}
        self._nums: dict[str, tuple[str, int]] = {}
        self._svgs: list[str] = []
        self._maths: list[str] = []
        self.doc = Docx()
        try:
            self._setup()
            doc_title = book.title or title
            self._front(self._clean(doc_title or ""))
            used_cite = self._cite_for(book, cite)
            offset = 1 if len(book.parts) > 1 else 0
            for part in book.parts:
                if offset:
                    self.doc.add_heading(self._clean(part.label or part.id), level=1)
                for ch in part.chapters:
                    errs: list[str] = []
                    html, _toc = md_to_html(ch.md, refs_href=REF_HREF if used_cite else "",
                                            attr_list=attr_list, cite=used_cite,
                                            chart_tokens=self.t, chart_errors=errs,
                                            math_html=self._math_mark)
                    self.report.chart_errors += [f"{ch.id}: {e}" for e in errs]
                    self._body(html, offset, ch.id)
            if used_cite is not None and used_cite.by_id:
                self._body(used_cite.references_html(used_cite.by_id), 0, "참고문헌")
            self._prune_links()
            # 문서 정보 — 입력에서 온 지은이·날짜만(검증 V-13). 날짜: meta → SOURCE_DATE_EPOCH → 없음
            meta = meta or DocMeta()
            when = meta.date if meta.date is not None else source_date_epoch()
            props = self.doc.core_properties
            props.title = _CTRL_RE.sub("", doc_title or "")
            props.author = _CTRL_RE.sub("", meta.author)
            props.last_modified_by = "TechDoc"
            props.revision = 1
            _set_dates(props, when)
            buf = io.BytesIO()
            self.doc.save(buf)
        finally:
            if own_raster:
                rasterizer.close()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(_stable_zip(buf.getvalue(), when))
        return self.report

    # ── 준비 ──
    def _cite_for(self, book, cite: CiteIndex | None) -> CiteIndex | None:
        if cite is None:
            return None
        used = list(dict.fromkeys(i for ch in book.chapters() for i in cited_ids(ch.md, cite)))
        sub = cite.subset(i for i in used if i in cite)
        self.report.citations = {"style": cite.style, "cited": sum(1 for i in used if i in cite),
                                 "missing": sorted({i for i in used if i not in cite})}
        return sub

    def _rgb(self, name: str):
        from docx.shared import RGBColor

        h = str(self.t.get(name)).strip().lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if not re.fullmatch(r"[0-9A-Fa-f]{6}", h):
            return None  # rgba()·그러데이션 같은 값은 Word 색이 아니다 — 지정하지 않는다
        return RGBColor.from_string(h.upper())

    def _hexval(self, name: str, fallback: str = "color.ink.print") -> str:
        rgb = self._rgb(name) or self._rgb(fallback)
        return str(rgb) if rgb is not None else "auto"

    def _font(self, style, family_token: str, size_token: str | None = None,
              color_token: str | None = None) -> None:
        from docx.oxml.ns import qn
        from docx.shared import Pt

        fam = self.t.get(family_token)
        name = fam[0] if isinstance(fam, list) else str(fam)
        style.font.name = name
        rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rfonts.attrib.pop(qn(attr), None)
        rfonts.set(qn("w:eastAsia"), name)
        if size_token:
            style.font.size = Pt(self.t.pt(size_token))
        if color_token:
            rgb = self._rgb(color_token)
            if rgb is not None:
                style.font.color.rgb = rgb

    def _setup(self) -> None:
        from docx.enum.style import WD_STYLE_TYPE
        from docx.shared import Mm, Pt

        t, st = self.t, self.doc.styles
        sec = self.doc.sections[0]
        sec.page_width = Mm(t.mm("print.page.width"))
        sec.page_height = Mm(t.mm("print.page.height"))
        sec.top_margin = Mm(t.mm("print.page.margin.top"))
        sec.bottom_margin = Mm(t.mm("print.page.margin.bottom"))
        sec.left_margin = Mm(t.mm("print.page.margin.inner"))
        sec.right_margin = Mm(t.mm("print.page.margin.outer"))
        self.text_width = Mm(t.mm("print.page.text_width"))
        normal = st["Normal"]
        self._font(normal, "font.body", "print.size.body", "color.ink.print")
        normal.paragraph_format.line_spacing = float(t.get("print.leading.body"))
        for lv in range(1, 10):
            try:
                h = st[f"Heading {lv}"]
            except KeyError:
                continue
            self._font(h, "font.body", _HEADING_SIZE.get(lv, "print.size.h4"), "color.theme.heading")
            h.font.bold = True
            h.font.italic = False
        self._font(st["Title"], "font.body", "print.size.h1", "color.theme.heading")
        cap = st["Caption"]
        self._font(cap, "font.body", "print.size.small", "color.ink.print")
        cap.font.italic = False  # 한글은 기울임 꼴이 없다 — 합성 기울임 금지(quote.style, P21)
        cap.font.bold = False
        quote = st["Quote"]
        self._font(quote, "font.body", "print.size.body", "color.ink.print")
        quote.font.italic = str(t.get("quote.style")) == "italic"
        quote.font.bold = float(t.get("quote.weight")) >= 600
        code = st.add_style("Code", WD_STYLE_TYPE.PARAGRAPH)
        code.base_style = normal
        self._font(code, "font.mono", "print.size.small")
        table = st.add_style("Table Text", WD_STYLE_TYPE.PARAGRAPH)
        table.base_style = normal
        self._font(table, "font.body", "print.size.small")
        ref = st.add_style("Reference", WD_STYLE_TYPE.PARAGRAPH)
        ref.base_style = normal
        hang = Pt(t.pt("print.size.body") * 2)
        ref.paragraph_format.left_indent = hang
        ref.paragraph_format.first_line_indent = -hang
        note = st.add_style("Figure Note", WD_STYLE_TYPE.PARAGRAPH)
        note.base_style = normal
        self._font(note, "font.body", "print.size.small", "color.semantic.caution")
        self._settings(bool(t.get("print.page.mirror")))

    def _settings(self, mirror: bool) -> None:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        settings = self.doc.settings.element

        def put(el, after: tuple[str, ...]) -> None:
            for tag in after:
                hit = settings.find(qn(tag)) if ":" in tag and not tag.startswith(("m:", "sl:")) \
                    else None
                if hit is not None:
                    hit.addprevious(el)
                    return
            settings.append(el)

        uf = OxmlElement("w:updateFields")
        uf.set(qn("w:val"), "true")
        put(uf, _SETTINGS_AFTER_UPDATE)
        if mirror:
            put(OxmlElement("w:mirrorMargins"), _SETTINGS_AFTER_MIRROR)

    def _front(self, title: str) -> None:
        """표지(제목) + 차례 필드 — 쪽 나눔으로 본문과 가른다."""
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        if title:
            self.doc.add_paragraph(title, style="Title")
        head = self.doc.add_paragraph("차례", style="TOC Heading")
        head.runs[0].font.bold = True
        p = self.doc.add_paragraph()

        def fld(kind: str):
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
            p.add_run()._r.append(el)

        fld("begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = _TOC_INSTR
        p.add_run()._r.append(instr)
        fld("separate")
        p.add_run("차례는 Word에서 필드를 갱신하면 채워진다(F9 또는 열 때 「예」).")
        fld("end")
        # 앞붙이(표지·차례) 구획은 로마 숫자, 본문 구획은 1부터 아라비아 — 바닥글 쪽 번호는 본문 구획이 잇는다
        from docx.enum.section import WD_SECTION

        self._page_numbers(self.doc.sections[0], "lowerRoman", start=1)
        self._footer_page(self.doc.sections[0])
        body = self.doc.add_section(WD_SECTION.NEW_PAGE)
        self._page_numbers(body, "decimal", start=1)

    def _page_numbers(self, section, fmt: str, start: int) -> None:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        sp = section._sectPr
        pg = sp.find(qn("w:pgNumType"))
        if pg is None:
            pg = OxmlElement("w:pgNumType")
            # sectPr 순서: … pgSz·pgMar·paperSrc·pgBorders·lnNumType 뒤, cols·formProt… 앞
            sp.insert_element_before(pg, "w:cols", "w:formProt", "w:vAlign", "w:noEndnote",
                                     "w:titlePg", "w:textDirection", "w:bidi", "w:rtlGutter",
                                     "w:docGrid", "w:printerSettings", "w:sectPrChange")
        pg.set(qn("w:fmt"), fmt)
        pg.set(qn("w:start"), str(start))

    def _footer_page(self, section) -> None:
        """바닥글 가운데 PAGE 필드 — 글꼴·크기는 토큰(`font.body`·`print.size.folio`)."""
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Pt

        p = section.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fam = self.t.get("font.body")
        name = fam[0] if isinstance(fam, list) else str(fam)

        def run(child=None, text: str | None = None):
            r = p.add_run(text or "")
            r.font.size = Pt(self.t.pt("print.size.folio"))
            r.font.name = name
            r._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
            if child is not None:
                r._r.append(child)
            return r

        def fld(kind: str):
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
            return el

        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = "PAGE"
        run(fld("begin"))
        run(instr)
        run(fld("separate"))
        run(text="1")
        run(fld("end"))

    def _math_mark(self, tex: str, display: bool) -> str:
        """md_to_html 수식 자리 → 자리표시(`tdmath`·`tdmathd`). 그림은 `_math`가 넣는다."""
        self._maths.append(tex)
        tag = "tdmathd" if display else "tdmath"
        return f'<{tag} data-i="{len(self._maths) - 1}">'

    def _math_png(self, tex: str, display: bool) -> bytes | None:
        try:
            return self.raster.math_png(tex, display)
        except Exception as e:
            self.report.fallbacks.append(f"{self._where}: 수식 {tex[:40]} — {e}")
            return None

    def _math_picture(self, p, png: bytes, tex: str) -> None:
        from docx.shared import Mm

        size = _png_size(png)
        width = None
        if size:
            width = min(Mm(size[0] / _SCALE_HINT / _CSS_PX_PER_IN * _MM_PER_IN), self.text_width)
        shape = p.add_run().add_picture(io.BytesIO(png), width=width)
        shape._inline.docPr.set("descr", tex)  # 대체 글 = LaTeX 원문(읽기 도구·검색)
        self.report.figures += 1

    # ── 본문 ──
    def _body(self, html: str, offset: int, where: str) -> None:
        from techdoc_core.renderers.webbook import _mark_captions

        html = _mark_captions(self._clean(html))

        def keep(m: re.Match) -> str:
            self._svgs.append(m.group(0))
            return f'<tdsvg data-i="{len(self._svgs) - 1}">'

        html = _SVG_RE.sub(keep, html)
        self._offset = offset
        self._where = where
        self._flow(self.doc, _parse(html).kids, _Ctx())

    def _clean(self, text: str) -> str:
        """XML 1.0에 못 싣는 제어 문자 → 쪽·줄 나눔 꼴(`\\x0b`·`\\x0c`)은 빈칸, 나머지는 뺀다. 건수는 보고서에.

        lxml이 이 글자에서 멈춰 DOCX 전체가 나오지 않던 것을 막는다(d4 리뷰 2차) — 글자는 지우지 않는다."""
        n = len(_CTRL_RE.findall(text))
        if not n:
            return text
        self.report.control_chars += n
        return _CTRL_RE.sub(lambda m: " " if m.group(0) in "\x0b\x0c" else "", text)

    def _new_par(self, container, style: str | None = None):
        if hasattr(container, "_tc"):  # 표 칸 — 빈 첫 문단을 먼저 쓴다
            ps = container.paragraphs
            if len(ps) == 1 and not ps[0].text and not ps[0].runs and \
                    not getattr(ps[0], "_td_used", False):
                p = ps[0]
                if style:
                    p.style = self.doc.styles[style]
                p._td_used = True
                return p
            return container.add_paragraph(style=style)
        return container.add_paragraph(style=style)

    def _par(self, container, ctx: _Ctx, style: str | None = None):
        from docx.shared import Pt

        if style is None:
            if ctx.caption:
                style = "Caption"
            elif ctx.cell is not None:
                style = "Table Text"
            elif ctx.quote:
                style = "Quote"
        p = self._new_par(container, style)
        if ctx.indent:
            p.paragraph_format.left_indent = Pt(self.t.pt("print.size.body") * 2 * ctx.indent)
        if ctx.admon:
            self._left_rule(p, _CALLOUT.get(ctx.admon, "color.print.rule"))
        return p

    def _left_rule(self, p, color_token: str) -> None:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        ppr = p._p.get_or_add_pPr()
        bdr = OxmlElement("w:pBdr")
        left = OxmlElement("w:left")
        left.set(qn("w:val"), "single")
        left.set(qn("w:sz"), str(max(2, round(self.t.pt("print.table.rule.top_bottom") * 8 * 3))))
        left.set(qn("w:space"), str(round(self.t.pt("print.size.small"))))
        left.set(qn("w:color"), self._hexval(color_token))
        bdr.append(left)
        ppr.insert_element_before(bdr, *_PBDR_AFTER)

    def _flow(self, container, nodes: list, ctx: _Ctx) -> None:
        """블록 흐름 — 이어진 인라인 조각은 문단 하나로, 블록 요소는 제 규칙으로."""
        pending: list = []

        def flush() -> None:
            if any((isinstance(n, str) and n.strip()) or
                   (not isinstance(n, str) and (n.tag in ("img", "tdsvg", "tdmath")
                                                or n.text().strip()))
                   for n in pending):
                p = self._par(container, ctx)
                self._inline_into(p, pending, {}, ctx)
            pending.clear()

        for i, n in enumerate(nodes):
            if isinstance(n, str) or n.tag in _INLINE:
                pending.append(n)
                continue
            flush()
            if n.tag == "pre" and "mermaid" in n.cls():  # 대체 글용 — 바로 뒤 캡션 문단
                nxt = next((k for k in nodes[i + 1:] if not (isinstance(k, str) and not k.strip())),
                           None)
                self._next_caption = (re.sub(r"\s+", " ", nxt.text()).strip()
                                      if isinstance(nxt, _N) and nxt.tag == "p"
                                      and "caption" in nxt.cls() else "")
            self._block(container, n, ctx)
        flush()

    def _block(self, container, n: _N, ctx: _Ctx) -> None:
        tag, cls = n.tag, n.cls()
        if re.fullmatch(r"h[1-6]", tag):
            level = int(tag[1])
            if ctx.cell is not None or ctx.admon or ctx.quote:
                p = self._par(container, ctx)
                self._inline_into(p, n.kids, {"bold": True}, ctx)
            else:
                p = self.doc.add_heading(level=min(9, level + self._offset))
                self._inline_into(p, n.kids, {}, ctx)
                if n.attrs.get("id"):
                    self._bookmark(p, n.attrs["id"])
            return
        if tag == "p":
            if "admonition-title" in cls:
                p = self._par(container, ctx)
                self._inline_into(p, n.kids, {"bold": True, "color": _CALLOUT.get(ctx.admon)},
                                  ctx)
                return
            sub = ctx.but(caption=True) if "caption" in cls else ctx
            p = self._par(container, sub)
            self._inline_into(p, n.kids, {}, sub)
            if n.attrs.get("id"):
                self._bookmark(p, n.attrs["id"])
            return
        if tag in ("ul", "ol"):
            if "references" in cls:
                for li in (k for k in n.kids if isinstance(k, _N) and k.tag == "li"):
                    self._ref_entry(container, li, ctx)
                return
            self._list(container, n, ctx, 0)
            return
        if tag == "li":
            self._flow(container, n.kids, ctx)
            return
        if tag == "table":
            self._table(container, n, ctx)
            return
        if tag == "blockquote":
            self._flow(container, n.kids, ctx.but(quote=True))
            return
        if tag == "pre":
            if "mermaid" in cls:
                self._mermaid(container, n.text(), ctx)
            else:
                self._code(container, n.text(), ctx)
            return
        if tag == "tdsvg":
            self._svg_figure(container, self._svgs[int(n.attrs.get("data-i", "0"))], ctx)
            return
        if tag == "tdmathd":  # 따로 선 수식 — 가운데 그림 한 문단, 못 그리면 원문 글
            from docx.enum.text import WD_ALIGN_PARAGRAPH

            tex = self._maths[int(n.attrs.get("data-i", "0"))]
            png = self._math_png(tex, True)
            p = self._par(container, ctx)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if png is None:
                p.add_run(f"$${tex}$$")
            else:
                self._math_picture(p, png, tex)
            return
        if tag == "figure":
            for k in n.kids:
                if isinstance(k, _N) and k.tag == "figcaption":
                    p = self._par(container, ctx.but(caption=True))
                    self._inline_into(p, k.kids, {}, ctx.but(caption=True))
                elif isinstance(k, _N):
                    self._block(container, k, ctx)
            return
        if tag == "figcaption":
            p = self._par(container, ctx.but(caption=True))
            self._inline_into(p, n.kids, {}, ctx.but(caption=True))
            return
        if tag == "div" and "admonition" in cls:
            kind = next((c for c in ("definition", "caution", "formula", "key", "example")
                         if c in cls), "note")
            self._flow(container, n.kids, ctx.but(admon=kind))
            return
        if tag == "div" and "chart-error" in cls:
            p = self._par(container, ctx, style="Figure Note")
            p.add_run(re.sub(r"\s+", " ", n.text()).strip())
            return
        if tag == "hr":
            self._par(container, ctx)
            return
        if tag == "dt":
            p = self._par(container, ctx)
            self._inline_into(p, n.kids, {"bold": True}, ctx)
            return
        if tag == "dd":
            self._flow(container, n.kids, ctx.but(indent=ctx.indent + 1))
            return
        if tag == "summary":
            p = self._par(container, ctx)
            self._inline_into(p, n.kids, {"bold": True}, ctx)
            return
        if tag in ("script", "style", "nav", "button", "input"):
            return
        self._flow(container, n.kids, ctx)  # div·section·details·dl·thead… — 안을 그대로 흐름

    # ── 목록 ──
    def _restart_num(self, style_name: str) -> str | None:
        """번호 목록 스타일의 번호 정의로 새 번호(1부터)를 만든다 — 목록마다 다시 1."""
        style = self.doc.styles[style_name]
        ppr = style.element.pPr
        if ppr is None or ppr.numPr is None or ppr.numPr.numId is None:
            return None
        numbering = self.doc.part.numbering_part.numbering_definitions._numbering
        base = numbering.num_having_numId(ppr.numPr.numId.val)
        num = numbering.add_num(base.abstractNumId.val)
        num.add_lvlOverride(ilvl=0).add_startOverride(1)
        return str(num.numId)

    def _list(self, container, n: _N, ctx: _Ctx, level: int) -> None:
        ordered = n.tag == "ol"
        base = "List Number" if ordered else "List Bullet"
        style = base if level == 0 else f"{base} {min(level + 1, 3)}"
        num_id = self._restart_num(style) if ordered else None
        for li in (k for k in n.kids if isinstance(k, _N) and k.tag == "li"):
            self._list_item(container, li, ctx, level, style, num_id)

    def _list_item(self, container, li: _N, ctx: _Ctx, level: int, style: str,
                   num_id: str | None) -> None:
        head: list = []
        rest: list = []
        for k in li.kids:
            if rest or (isinstance(k, _N) and k.tag not in _INLINE):
                rest.append(k)
            else:
                head.append(k)
        if not any((isinstance(k, str) and k.strip()) or isinstance(k, _N) for k in head) and \
                rest and isinstance(rest[0], _N) and rest[0].tag == "p":
            head, rest = rest[0].kids, rest[1:]  # 느슨한 목록(`<li><p>…`) — 첫 문단이 항목 글
        p = self._new_par(container, style)
        if num_id is not None:
            numpr = p._p.get_or_add_pPr().get_or_add_numPr()
            numpr.get_or_add_ilvl().val = 0
            numpr.get_or_add_numId().val = int(num_id)
        if ctx.admon:
            self._left_rule(p, _CALLOUT.get(ctx.admon, "color.print.rule"))
        self._inline_into(p, head, {}, ctx)
        if li.attrs.get("id"):
            self._bookmark(p, li.attrs["id"])
        cont = ctx.but(indent=level + 1)
        for k in rest:
            if isinstance(k, _N) and k.tag in ("ul", "ol"):
                self._list(container, k, ctx, level + 1)
            elif isinstance(k, _N):
                self._block(container, k, cont)
            elif k.strip():
                q = self._par(container, cont)
                self._inline_into(q, [k], {}, cont)

    def _ref_entry(self, container, li: _N, ctx: _Ctx) -> None:
        """참고문헌 항목 — 내어쓰기 문단 + 책갈피(인용 링크 대상). 발췌는 작은 글로 전문."""
        p = self._new_par(container, "Reference")
        head = [k for k in li.kids if not (isinstance(k, _N) and k.tag == "details")]
        self._inline_into(p, head, {}, ctx)
        if li.attrs.get("id"):
            self._bookmark(p, li.attrs["id"])
        for d in (k for k in li.kids if isinstance(k, _N) and k.tag == "details"):
            body = [k for k in d.kids if not (isinstance(k, _N) and k.tag == "summary")]
            label = next((k.text().strip() for k in d.kids
                          if isinstance(k, _N) and k.tag == "summary"), "")
            q = self._new_par(container, "Table Text")
            q.paragraph_format.left_indent = p.style.paragraph_format.left_indent
            if label:
                r = q.add_run(f"{label}: ")
                r.bold = True
            self._inline_into(q, [x for b in body for x in (b.kids if isinstance(b, _N)
                                                              and b.tag == "p" else [b])],
                              {}, ctx)

    # ── 표 ──
    def _table(self, container, n: _N, ctx: _Ctx) -> None:
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        rows: list[tuple[_N, bool]] = []

        def collect(node: _N, head: bool) -> None:
            for k in node.kids:
                if not isinstance(k, _N):
                    continue
                if k.tag == "tr":
                    cells = [c for c in k.kids if isinstance(c, _N) and c.tag in ("th", "td")]
                    rows.append((k, head or (bool(cells) and all(c.tag == "th" for c in cells))))
                elif k.tag in ("thead", "tbody", "tfoot"):
                    collect(k, k.tag == "thead")

        collect(n, False)
        if not rows:
            return
        cells_of = [[c for c in r.kids if isinstance(c, _N) and c.tag in ("th", "td")]
                    for r, _ in rows]

        def span(c: _N, key: str) -> int:
            m = re.match(r"\s*(\d+)", c.attrs.get(key, "") or "")
            return max(1, int(m.group(1))) if m else 1

        # 칸 자리 — colspan·rowspan이 차지한 자리는 건너뛴다(HTML 표 배치 규칙)
        taken: set[tuple[int, int]] = set()
        places: list[tuple[int, int, int, int, _N]] = []
        for ri, cells in enumerate(cells_of):
            ci = 0
            for c in cells:
                while (ri, ci) in taken:
                    ci += 1
                rs, cs = min(span(c, "rowspan"), len(rows) - ri), span(c, "colspan")
                taken.update((r, k) for r in range(ri, ri + rs) for k in range(ci, ci + cs))
                places.append((ri, ci, rs, cs, c))
                ci += cs
        ncols = max((k for _, k in taken), default=0) + 1
        table = container.add_table(rows=len(rows), cols=ncols)
        table.style = self.doc.styles["Table Grid"]
        for ri, ci, rs, cs, _c in places:  # 병합 먼저(글을 채운 뒤 병합하면 문단이 섞인다)
            if rs > 1 or cs > 1:
                table.cell(ri, ci).merge(table.cell(ri + rs - 1, ci + cs - 1))
        th_fill = self._hexval("color.theme.th-bg")
        th_fg = self._rgb("color.theme.th-fg")
        head_done = False
        for ri, (_tr, is_head) in enumerate(rows):
            if is_head and not head_done:
                trpr = table.rows[ri]._tr.get_or_add_trPr()
                trpr.append(OxmlElement("w:tblHeader"))
            else:
                head_done = True
        for ri, ci, _rs, _cs, c in places:
            is_head = rows[ri][1]
            cell = table.cell(ri, ci)
            cctx = _Ctx(cell=cell)
            start = len(cell.paragraphs)
            self._flow(cell, c.kids, cctx)
            align = re.search(r"text-align:\s*(left|right|center)",
                              c.attrs.get("style", "") + " " + c.attrs.get("align", ""))
            if not align and c.attrs.get("align") in ("left", "right", "center"):
                align = re.match(r"(.*)", c.attrs["align"])
            for p in cell.paragraphs[max(0, start - 1):]:
                if align:
                    p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT,
                                   "right": WD_ALIGN_PARAGRAPH.RIGHT,
                                   "center": WD_ALIGN_PARAGRAPH.CENTER}[align.group(1)]
                if c.tag == "th" or is_head:
                    for r in p.runs:
                        r.bold = True
                        if th_fg is not None:
                            r.font.color.rgb = th_fg
            if c.tag == "th" or is_head:
                tcpr = cell._tc.get_or_add_tcPr()
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), th_fill)
                tcpr.insert_element_before(shd, *_SHD_AFTER)
        if hasattr(container, "_tc"):
            container.add_paragraph()  # 칸 안 표 뒤에는 문단이 있어야 한다(Word 규칙)

    # ── 코드·그림 ──
    def _code(self, container, text: str, ctx: _Ctx) -> None:
        from docx.enum.text import WD_BREAK

        p = self._par(container, ctx, style="Code")
        lines = text.rstrip("\n").split("\n")
        for i, line in enumerate(lines):
            r = p.add_run(line)
            if i < len(lines) - 1:
                r.add_break(WD_BREAK.LINE)

    def _fallback(self, container, ctx: _Ctx, why: str, where: str) -> None:
        self.report.fallbacks.append(f"{self._where}: {where} — {why}")
        p = self._par(container, ctx, style="Figure Note")
        p.add_run(f"[그림을 넣지 못함: {why}]")

    def _picture(self, container, png: bytes, ctx: _Ctx, *, scale: int = _SCALE_HINT,
                 alt: str = "") -> None:
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm

        size = _png_size(png)
        width = None
        if size:
            mm = size[0] / scale / _CSS_PX_PER_IN * _MM_PER_IN
            width = min(Mm(mm), self.text_width)
        p = self._par(container, ctx)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        shape = p.add_run().add_picture(io.BytesIO(png), width=width)
        if alt:
            shape._inline.docPr.set("descr", alt)
        self.report.figures += 1

    def _svg_figure(self, container, svg: str, ctx: _Ctx) -> None:
        try:
            png = self.raster.svg_png(svg)
        except Exception as e:
            self._fallback(container, ctx, str(e) or type(e).__name__, "차트")
            return
        self._picture(container, png, ctx)

    def _mermaid(self, container, code: str, ctx: _Ctx) -> None:
        try:
            png = self.raster.mermaid_png(code)
        except Exception as e:
            self._fallback(container, ctx, str(e) or type(e).__name__, "도표")
            self._code(container, code, ctx)  # 원문은 남긴다 — 고칠 수 있게
            return
        # 대체 글 — 바로 뒤 캡션, 없으면 도표 원문 첫 줄(d4 리뷰 2차)
        first = next((ln.strip() for ln in code.splitlines() if ln.strip()), "")
        alt = getattr(self, "_next_caption", "") or first
        self._next_caption = ""
        self._picture(container, png, ctx, alt=alt)

    def _image_run(self, p, src: str, ctx: _Ctx) -> None:
        from docx.shared import Mm

        path = None
        cand = Path(src)
        if cand.is_absolute() and cand.is_file():
            path = cand
        else:
            for d in self.dirs:
                if (d / src).is_file():
                    path = d / src
                    break
        if path is None:
            self.report.fallbacks.append(f"{self._where}: 이미지 — 파일 없음 {src}")
            p.add_run(f"[그림을 넣지 못함: 파일 없음 {src}]")
            return
        try:
            if path.suffix.lower() == ".svg":
                png = self.raster.svg_png(path.read_text(encoding="utf-8"))
                size = _png_size(png)
                width = None
                if size:
                    width = min(Mm(size[0] / _SCALE_HINT / _CSS_PX_PER_IN * _MM_PER_IN),
                                self.text_width)
                p.add_run().add_picture(io.BytesIO(png), width=width)
            else:
                shape = p.add_run().add_picture(str(path))
                if shape.width > self.text_width:
                    shape.height = int(shape.height * self.text_width / shape.width)
                    shape.width = self.text_width
        except Exception as e:
            self.report.fallbacks.append(f"{self._where}: 이미지 {src} — {e}")
            p.add_run(f"[그림을 넣지 못함: {src} — {e}]")
            return
        self.report.figures += 1

    # ── 인라인 ──
    def _inline_into(self, p, nodes: list, fmt: dict, ctx: _Ctx) -> None:
        self._first = True
        for n in nodes:
            self._inline(p, n, fmt, ctx, None)
        # 문단 끝 공백 — 들여쓴 HTML의 줄바꿈 흔적. 문단 XML의 맨 끝 글 run만 다룬다(링크 run은
        # `w:hyperlink` 안에 있어 `p.runs`에 없다 — 링크 앞 공백을 끝 공백으로 잘못 지우지 않게, 리뷰 1차)
        tail = p._p[-1] if len(p._p) else None
        if p.runs and tail is p.runs[-1]._r and p.runs[-1].text:
            p.runs[-1].text = p.runs[-1].text.rstrip()

    def _run(self, p, text: str, fmt: dict, ctx: _Ctx, link):
        from docx.shared import Pt

        r = p.add_run(text)
        if fmt.get("bold"):
            r.bold = True
        if fmt.get("italic") and not ctx.caption:
            r.italic = True
        if fmt.get("code"):
            fam = self.t.get("font.mono")
            r.font.name = fam[0] if isinstance(fam, list) else str(fam)
            r.font.size = Pt(self.t.pt("print.size.small"))
        if fmt.get("sup"):
            r.font.superscript = True
        if fmt.get("sub"):
            r.font.subscript = True
        if fmt.get("color"):
            rgb = self._rgb(fmt["color"])
            if rgb is not None:
                r.font.color.rgb = rgb
        if link is not None:
            rgb = self._rgb("color.theme.accent")
            if rgb is not None:
                r.font.color.rgb = rgb
            link.append(r._r)
        return r

    def _inline(self, p, n, fmt: dict, ctx: _Ctx, link) -> None:
        from docx.enum.text import WD_BREAK

        if isinstance(n, str):
            text = re.sub(r"\s+", " ", n)
            if self._first:
                text = text.lstrip()
            if text:
                self._first = False
                self._run(p, text, fmt, ctx, link)
            return
        tag = n.tag
        if tag == "br":
            r = p.add_run()
            r.add_break(WD_BREAK.LINE)
            if link is not None:
                link.append(r._r)
            self._first = True
            return
        if tag == "img":
            self._image_run(p, n.attrs.get("src", ""), ctx)
            self._first = False
            return
        if tag == "tdmath":  # 줄 안 수식 — 그림(대체 글 = LaTeX), 못 그리면 원문 글
            tex = self._maths[int(n.attrs.get("data-i", "0"))]
            png = self._math_png(tex, False)
            if png is None:
                self._run(p, f"${tex}$", fmt, ctx, link)
            else:
                self._math_picture(p, png, tex)
            self._first = False
            return
        if tag == "tdsvg":
            try:
                png = self.raster.svg_png(self._svgs[int(n.attrs.get("data-i", "0"))])
                p.add_run().add_picture(io.BytesIO(png))
                self.report.figures += 1
            except Exception as e:
                self.report.fallbacks.append(f"{self._where}: 인라인 SVG — {e}")
                p.add_run(f"[그림을 넣지 못함: {e}]")
            return
        sub = dict(fmt)
        if tag in ("strong", "b"):
            sub["bold"] = True
        elif tag in ("em", "i", "cite", "var"):
            sub["italic"] = True
        elif tag in ("code", "kbd"):
            sub["code"] = True
        elif tag == "sup":
            sub["sup"] = True
        elif tag == "sub":
            sub["sub"] = True
        elif tag == "a" and link is None:
            link = self._hyperlink(p, n.attrs.get("href", ""))
        for k in n.kids:
            self._inline(p, k, sub, ctx, link)

    def _hyperlink(self, p, href: str):
        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        if not href:
            return None
        el = OxmlElement("w:hyperlink")
        if "#" in href and (href.startswith("#") or href.split("#", 1)[0] == REF_HREF):
            el.set(qn("w:anchor"), _mark_name(href.split("#", 1)[1]))
        elif re.match(r"(?i)(https?|mailto|ftp):", href):
            el.set(qn("r:id"), self.doc.part.relate_to(href, RT.HYPERLINK, is_external=True))
        else:  # 상대 주소(로컬 파일·다른 쪽)는 DOCX에서 갈 곳이 없다 — 글만 남기고 알린다(검증 V-05 짝)
            self.report.dropped_links.append(href)
            return None
        p._p.append(el)
        return el

    def _bookmark(self, p, raw: str) -> None:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        name = _mark_name(raw)
        if name in self._marks:
            return
        bid = str(len(self._marks) + 1)
        self._marks[name] = bid
        start = OxmlElement("w:bookmarkStart")
        start.set(qn("w:id"), bid)
        start.set(qn("w:name"), name)
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), bid)
        ppr = p._p.pPr
        p._p.insert(1 if ppr is not None else 0, start)
        p._p.append(end)

    def _prune_links(self) -> None:
        """갈 책갈피가 없는 문서 안 링크는 풀어 글만 남긴다(깨진 링크 0)."""
        from docx.oxml.ns import qn

        body = self.doc.element.body
        for hl in list(body.iter(qn("w:hyperlink"))):
            anchor = hl.get(qn("w:anchor"))
            if anchor is None or anchor in self._marks:
                continue
            for r in list(hl):
                hl.addprevious(r)
            hl.getparent().remove(hl)

