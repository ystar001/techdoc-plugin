"""DOCX Exporter.

- `DocxExporter.from_ir` (v1.12-d4 기본, F84①) — IR 장 md를 구조 그대로 Word로(표·목록·그림·캡션·
  상자·차례 필드·저자-연도 인용). 구현은 `docx_ir.py`.
- `DOCXExporter.export` (옛 경로, `render --legacy`에서만 — v2.0 제거) — HTML → 문장 평문.
  색·글자 크기·판형·여백은 토큰에서만 읽는다(v1.12-a3, F92): 판형 `print.page.*`,
  여백 `legacy.page.margin.*`, 색 `color.legacy.*`, 표지 글자 `legacy.docx.size.*`.
"""

from __future__ import annotations

import re
from pathlib import Path

from rich.console import Console

from techdoc_core.design.tokens import Tokens, load_tokens

console = Console()


def _rgb(tokens: Tokens, name: str):
    from docx.shared import RGBColor
    h = str(tokens.get(name)).lstrip("#").upper()
    if len(h) == 3:  # 줄인 꼴(fff) → 펼친 꼴(FFFFFF)
        h = "".join(c * 2 for c in h)
    return RGBColor.from_string(h)


class DOCXExporter:
    """HTML 파일을 DOCX로 변환."""

    def export(
        self,
        html_path: Path,
        output_dir: Path,
        title: str = "",
        filename: str = "document.docx",
        tokens: Tokens | None = None,
    ) -> Path | None:
        """HTML → DOCX 변환. python-docx 미설치 시 건너뜀. tokens 없으면 본체 토큰."""
        try:
            from docx import Document as DocxDocument
            from docx.shared import Mm
        except ImportError:
            console.print("  [dim]DOCX 변환 건너뜀 (python-docx 필요)[/dim]")
            return None

        output_path = output_dir / filename
        t = tokens if tokens is not None else load_tokens()

        try:
            html_text = html_path.read_text(encoding="utf-8")

            doc = DocxDocument()

            # 페이지 설정
            section = doc.sections[0]
            section.page_width = Mm(t.mm("print.page.width"))
            section.page_height = Mm(t.mm("print.page.height"))
            section.top_margin = Mm(t.mm("legacy.page.margin.top"))
            section.bottom_margin = Mm(t.mm("legacy.page.margin.bottom"))
            section.left_margin = Mm(t.mm("legacy.page.margin.left"))
            section.right_margin = Mm(t.mm("legacy.page.margin.right"))

            # 표지
            self._add_cover(doc, title, t)

            # 본문 파싱
            sections = self._extract_sections(html_text)
            for sec_title, sec_html in sections:
                # 섹션 제목
                h = doc.add_heading(sec_title, level=1)
                for run in h.runs:
                    run.font.color.rgb = _rgb(t, "color.legacy.primary")

                # 본문
                text = re.sub(r'<[^>]+>', '', sec_html)
                text = re.sub(r'\s+', ' ', text).strip()
                paragraphs = text.split('. ')
                for para in paragraphs:
                    para = para.strip()
                    if para:
                        doc.add_paragraph(para + ('.' if not para.endswith('.') else ''))

            doc.save(str(output_path))
            console.print(f"  DOCX: {output_path}")
            return output_path

        except Exception as e:
            console.print(f"  [yellow]DOCX 변환 실패: {str(e)[:50]}[/yellow]")
            return None

    @staticmethod
    def _add_cover(doc, title: str, tokens: Tokens | None = None) -> None:
        """표지 페이지 추가."""
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt

        t = tokens if tokens is not None else load_tokens()

        # 제목 파싱
        main_title = title
        part_label = ""
        chapter_label = ""

        if " - " in title:
            parts = title.split(" - ", 1)
            main_title = parts[0].strip()
            rest = parts[1].strip()

            part_match = re.search(r'(Part\s*[A-Z]\.\s*[^\d]+?)(?=\d+장|$)', rest, re.IGNORECASE)
            if part_match:
                part_label = part_match.group(1).strip()
            ch_match = re.search(r'(\d+장[\.\s]*.*)', rest)
            if ch_match:
                chapter_label = ch_match.group(1).strip()

        for _ in range(5):
            doc.add_paragraph()

        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(main_title)
        run.font.size = Pt(t.pt("legacy.docx.size.title"))
        run.font.bold = True
        run.font.color.rgb = _rgb(t, "color.legacy.primary")

        if part_label:
            doc.add_paragraph()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(part_label)
            run.font.size = Pt(t.pt("legacy.docx.size.part"))
            run.font.bold = True
            run.font.color.rgb = _rgb(t, "color.legacy.secondary")

        if chapter_label:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(chapter_label)
            run.font.size = Pt(t.pt("legacy.docx.size.chapter"))
            run.font.color.rgb = _rgb(t, "color.legacy.muted")

        for _ in range(4):
            doc.add_paragraph()

        from datetime import date
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(date.today().strftime("%Y년 %m월"))
        run.font.size = Pt(t.pt("legacy.docx.size.date"))
        run.font.color.rgb = _rgb(t, "color.legacy.muted")

        doc.add_page_break()

    @staticmethod
    def _extract_sections(html: str) -> list[tuple[str, str]]:
        """HTML에서 섹션 추출."""
        sections = []
        parts = re.split(r'<div class="doc-section"[^>]*>', html)
        for part in parts[1:]:
            end = part.find('</div>')
            content = part if end == -1 else part[:end]

            title_match = re.search(r'<h2[^>]*>(.*?)</h2>', content, re.DOTALL)
            if title_match:
                title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip()
                sections.append((title, content))

        return sections


# 기본 경로(IR → DOCX, v1.12-d4) — 이 모듈 이름으로도 부른다
from techdoc_core.renderers.docx_ir import DocxExporter, DocxReport  # noqa: E402

__all__ = ["DOCXExporter", "DocxExporter", "DocxReport"]
