"""단일 HTML from IR — 한 파일에 장 전부 + 참고문헌 (v1.12-d4, 설계 Q6 · F92·F93).

옛 단일파일 HTML(`HTMLRenderer` + `design_templates/*.css`, `render --legacy`에서만)을 대신한다.
웹북과 같은 md 변환(`md_to_html` — 인용 저자-연도·상자·차트 SVG·mermaid·표 정규화)과 같은 CSS
(`webbook._css` 기본 층 + 읽기 층 — 값은 모두 토큰)를 쓰고, 쪽을 나누지 않고 `<main class="article">`
하나에 잇는다. 도표·수식이 있으면 동봉 mermaid·MathJax를 `<출력>/assets/vendor/`로 복사해 오프라인으로 그린다.

LLM 호출 0회·결정론적(시각·랜덤 id 없음).
"""
from __future__ import annotations

import html as _html
import os
import re
import shutil
from pathlib import Path

from techdoc_core.design.tokens import Tokens
from techdoc_core.render.ir import IRBook
from techdoc_core.renderers.cite import CiteIndex, cited_ids
from techdoc_core.renderers.webbook import (
    _MATHJAX_CONFIG,
    _MATHJAX_FILE,
    _READER_CSS,
    VENDOR_DIR,
    _asset_text,
    _css,
    _mark_captions,
    mermaid_config_js,
)
from techdoc_core.renderers.webbook_md2html import has_math, md_to_html

_IMG_SRC = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")')

# 도표 — 웹북·책 PDF와 같은 공용 설정(assets/mermaid-config.js), 글꼴·크기는 토큰 CSS 변수에서
_MERMAID_BOOT = """
window.addEventListener('load', function () {
  if (!window.mermaid) return;
  var cs = getComputedStyle(document.documentElement);
  var small = parseFloat(cs.getPropertyValue('--tok-web-size-small'));
  window.mermaid.initialize(window.tdMermaidConfig(
    cs.getPropertyValue('--tok-font-body').trim(), isFinite(small) ? small + 'px' : '', 'neutral'));
  window.mermaid.run({querySelector: 'pre.mermaid'});
});
"""


def _esc(s: str) -> str:
    return _html.escape(s or "")


class SingleHtmlExporter:
    """IR → 한 파일 HTML."""

    def __init__(self, tokens: Tokens) -> None:
        self.t = tokens

    def _images(self, body: str, out_dir: Path, asset_dirs: list[Path]) -> str:
        """md 이미지 상대 경로 → 출력 파일에서 본 경로(찾은 첫 폴더 기준). 못 찾으면 그대로."""
        def repl(m: re.Match) -> str:
            src = _html.unescape(m.group(2))
            if re.match(r"(?i)([a-z]+:|/|#)", src):
                return m.group(0)
            for d in asset_dirs:
                f = (d / src)
                if f.is_file():
                    try:
                        rel = os.path.relpath(f.resolve(), out_dir.resolve())
                        new = Path(rel).as_posix()
                    except ValueError:  # 다른 드라이브 — 절대 주소
                        new = f.resolve().as_uri()
                    return m.group(1) + _html.escape(new, quote=True) + m.group(3)
            return m.group(0)

        return _IMG_SRC.sub(repl, body)

    def export(self, book: IRBook, out: Path | str, *, cite: CiteIndex | None = None,
               attr_list: bool = False, asset_dirs: list[Path | str] | None = None,
               title: str = "") -> dict:
        """`out`에 HTML을 쓰고 통계(장 수·인용·차트 오류)를 돌려준다."""
        out = Path(out)
        out_dir = out.parent
        dirs = [Path(d) for d in (asset_dirs or [])]
        sub = None
        stats: dict = {"chapters": len(book.chapters())}
        if cite is not None:
            used = list(dict.fromkeys(i for ch in book.chapters() for i in cited_ids(ch.md, cite)))
            sub = cite.subset(i for i in used if i in cite)
            stats["citations"] = {"style": cite.style, "cited": sum(1 for i in used if i in cite),
                                  "missing": sorted({i for i in used if i not in cite})}
        errors: list[str] = []
        parts: list[str] = []
        mermaid = math = False
        doc_title = book.title or title
        if doc_title:
            parts.append(f'<h1 class="book-title">{_esc(doc_title)}</h1>')
        multi = len(book.parts) > 1
        for part in book.parts:
            if multi:
                parts.append(f'<h1 class="part-title" id="part-{_esc(part.id)}">'
                             f"{_esc(part.label or part.id)}</h1>")
            for ch in part.chapters:
                errs: list[str] = []
                # 참고문헌은 같은 파일 끝 — 인용 링크는 자기 파일 이름 + `#ref-<번호>`
                body, _toc = md_to_html(ch.md, refs_href="" if sub is None else out.name,
                                        attr_list=attr_list, cite=sub, chart_tokens=self.t,
                                        chart_errors=errs)
                errors += [f"{ch.id}: {e}" for e in errs]
                body = self._images(_mark_captions(body), out_dir, dirs)
                mermaid |= 'class="mermaid"' in body
                math |= has_math(ch.md)
                parts.append(f'<section class="chapter" id="ch-{_esc(ch.id)}">\n{body}\n</section>')
        if sub is not None and sub.by_id:
            parts.append(f'<section class="chapter" id="references-section">\n'
                         f"{sub.references_html(sub.by_id)}\n</section>")
        if sub is not None:
            stats["citations"]["missing"] = sorted(set(stats["citations"]["missing"])
                                                   | set(sub.missing))
            stats["citations"]["in_math"] = sorted(sub.in_math)
        head = [
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{_esc(doc_title or 'TechDoc')}</title>",
            f"<style>\n{_css(self.t)}\n{_asset_text(_READER_CSS, self.t)}\n</style>",
        ]
        self._vendor(out_dir, mermaid, math)
        if math:
            head += [_MATHJAX_CONFIG,
                     f'<script defer src="assets/vendor/mathjax/{_MATHJAX_FILE}"></script>']
        if mermaid:
            head += ['<script defer src="assets/vendor/mermaid/mermaid.min.js"></script>',
                     f"<script>\n{mermaid_config_js()}\n{_MERMAID_BOOT}</script>"]
        page = ("<!doctype html>\n<html lang=\"ko\">\n<head>\n" + "\n".join(head) + "\n</head>\n"
                '<body class="wb-page single">\n<main class="article" id="main">\n'
                + "\n".join(parts) + "\n</main>\n</body>\n</html>\n")
        out_dir.mkdir(parents=True, exist_ok=True)
        out.write_bytes(page.encode("utf-8"))
        if errors:
            stats["chart_errors"] = errors
        return stats

    @staticmethod
    def _vendor(out_dir: Path, mermaid: bool, math: bool) -> None:
        """쓰는 라이브러리만 `assets/vendor/<lib>/`로 복사(바이트 그대로) — 오프라인."""
        for lib, need in (("mermaid", mermaid), ("mathjax", math)):
            if not need:
                continue
            dest = out_dir / "assets" / "vendor" / lib
            dest.mkdir(parents=True, exist_ok=True)
            for src in sorted((VENDOR_DIR / lib).iterdir(), key=lambda p: p.name):
                if src.is_file():
                    shutil.copyfile(src, dest / src.name)
