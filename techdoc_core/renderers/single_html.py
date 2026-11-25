"""단일 HTML from IR — 혼자 서는 한 파일 (v1.12-d4, 설계 Q6 · F92·F93).

옛 단일파일 HTML(`HTMLRenderer` + `design_templates/*.css`, `render --legacy`에서만)을 대신한다.
웹북과 같은 md 변환(`md_to_html` — 인용 저자-연도·상자·차트 SVG·표 정규화)과 같은 CSS
(`webbook._css` 기본 층 + 읽기 층 — 값은 모두 토큰)를 쓰고, 쪽을 나누지 않고 `<main class="article">`
하나에 잇는다.

**파일 하나만 옮겨도 깨지지 않는다**(d4 리뷰 1차): 차트는 원래 인라인 SVG, 도표(mermaid)·수식(MathJax)은
빌드 때 동봉 라이브러리로 인라인 SVG로 미리 그리고(`render.raster.PlaywrightRasterizer`), 그림 파일은
data URI로 싣는다. 스크립트도 외부 파일도 없다. 브라우저가 없어 미리 못 그린 것만 예전처럼 동봉 라이브러리를
`<출력>/assets/vendor/`에 복사해 브라우저에서 그리고, 통계 `vendor_fallback`에 사유를 남긴다.

LLM 호출 0회·결정론적(시각·랜덤 id 없음 — 도표 id는 순번).
"""
from __future__ import annotations

import base64
import html as _html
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
from techdoc_core.renderers.webbook_md2html import md_to_html

_IMG_SRC = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")')
# 단일 HTML 전용 — 미리 그린 따로 선 수식·도표를 사진·캡션처럼 가운데로(웹북 CSS 바이트는 그대로, d4 리뷰 2차).
# 넓은 수식은 줄이지 않고 가로로 밀어 본다.
_SINGLE_CSS = """
.article .math-display{display:flex;justify-content:center;margin:1.2em 0;overflow-x:auto}
.article figure.diagram{margin:1.4em 0;text-align:center}
.article figure.diagram svg{max-width:100%;height:auto}
"""
_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
         ".svg": "image/svg+xml", ".webp": "image/webp", ".bmp": "image/bmp"}

# 브라우저가 없을 때만 — 웹북·책 PDF와 같은 공용 설정(assets/mermaid-config.js), 글꼴·크기는 토큰 CSS 변수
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
    """IR → 혼자 서는 한 파일 HTML."""

    def __init__(self, tokens: Tokens) -> None:
        self.t = tokens

    def _images(self, body: str, book: IRBook, asset_dirs: list[Path]) -> str:
        """그림 경로 → data URI (IR `figs/` → 주어진 폴더 순). 못 찾으면 그대로 두고 기록."""
        def repl(m: re.Match) -> str:
            src = _html.unescape(m.group(2))
            if re.match(r"(?i)([a-z][a-z0-9+.-]+:|#)", src):
                return m.group(0)
            name = src[len("figs/"):] if src.startswith("figs/") else None
            hits = ([book.assets[name]] if name in book.assets else []) + \
                [d / src for d in asset_dirs]
            for f in hits:
                if Path(f).is_file():
                    mime = _MIME.get(Path(f).suffix.lower(), "application/octet-stream")
                    data = base64.b64encode(Path(f).read_bytes()).decode("ascii")
                    return f"{m.group(1)}data:{mime};base64,{data}{m.group(3)}"
            self.missing.append(src)
            return m.group(0)

        return _IMG_SRC.sub(repl, body)

    def export(self, book: IRBook, out: Path | str, *, cite: CiteIndex | None = None,
               attr_list: bool = False, asset_dirs: list[Path | str] | None = None,
               title: str = "", rasterizer=None) -> dict:
        """`out`에 HTML을 쓰고 통계(장 수·인용·차트 오류·폴백)를 돌려준다.

        rasterizer: `mermaid_svg(code)`·`math_svg(tex, display)`를 가진 것. 없으면 Playwright —
            쓰일 때만 브라우저를 띄운다(도표·수식이 없으면 띄우지 않음).
        """
        out = Path(out)
        out_dir = out.parent
        dirs = [Path(d) for d in (asset_dirs or [])]
        own = rasterizer is None
        if own:
            from techdoc_core.render.raster import PlaywrightRasterizer
            rasterizer = PlaywrightRasterizer(self.t)
        self.missing: list[str] = []
        fails: list[str] = []
        need = {"mermaid": False, "mathjax": False}

        def mermaid_html(code: str) -> str | None:
            try:
                return f'<figure class="diagram">{rasterizer.mermaid_svg(code)}</figure>'
            except Exception as e:
                fails.append(f"도표 — {e}")
                need["mermaid"] = True
                return None

        def math_html(tex: str, display: bool) -> str | None:
            try:
                svg = rasterizer.math_svg(tex, display)
            except Exception as e:
                fails.append(f"수식 — {e}")
                need["mathjax"] = True
                return None
            tag = "div" if display else "span"
            cls = "math-display" if display else "math"
            return f'<{tag} class="{cls}" title="{_html.escape(tex, quote=True)}">{svg}</{tag}>'

        sub = None
        stats: dict = {"chapters": len(book.chapters())}
        if cite is not None:
            used = list(dict.fromkeys(i for ch in book.chapters() for i in cited_ids(ch.md, cite)))
            sub = cite.subset(i for i in used if i in cite)
            stats["citations"] = {"style": cite.style, "cited": sum(1 for i in used if i in cite),
                                  "missing": sorted({i for i in used if i not in cite})}
        errors: list[str] = []
        parts: list[str] = []
        doc_title = book.title or title
        if doc_title:
            parts.append(f'<h1 class="book-title">{_esc(doc_title)}</h1>')
        multi = len(book.parts) > 1
        try:
            for part in book.parts:
                if multi:
                    parts.append(f'<h1 class="part-title" id="part-{_esc(part.id)}">'
                                 f"{_esc(part.label or part.id)}</h1>")
                for ch in part.chapters:
                    errs: list[str] = []
                    # 참고문헌은 같은 파일 끝 — 인용 링크는 자기 파일 이름 + `#ref-<번호>`
                    body, _toc = md_to_html(ch.md, refs_href="" if sub is None else out.name,
                                            attr_list=attr_list, cite=sub, chart_tokens=self.t,
                                            chart_errors=errs, mermaid_html=mermaid_html,
                                            math_html=math_html)
                    errors += [f"{ch.id}: {e}" for e in errs]
                    body = self._images(_mark_captions(body), book, dirs)
                    parts.append(f'<section class="chapter" id="ch-{_esc(ch.id)}">\n{body}\n'
                                 f"</section>")
        finally:
            if own:
                rasterizer.close()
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
            f"<style>\n{_css(self.t)}\n{_asset_text(_READER_CSS, self.t)}\n{_SINGLE_CSS}</style>",
        ]
        self._vendor(out_dir, need["mermaid"], need["mathjax"])
        if need["mathjax"]:
            head += [_MATHJAX_CONFIG,
                     f'<script defer src="assets/vendor/mathjax/{_MATHJAX_FILE}"></script>']
        if need["mermaid"]:
            head += ['<script defer src="assets/vendor/mermaid/mermaid.min.js"></script>',
                     f"<script>\n{mermaid_config_js()}\n{_MERMAID_BOOT}</script>"]
        page = ("<!doctype html>\n<html lang=\"ko\">\n<head>\n" + "\n".join(head) + "\n</head>\n"
                '<body class="wb-page single">\n<main class="article" id="main">\n'
                + "\n".join(parts) + "\n</main>\n</body>\n</html>\n")
        out_dir.mkdir(parents=True, exist_ok=True)
        out.write_bytes(page.encode("utf-8"))
        if errors:
            stats["chart_errors"] = errors
        if fails:  # 미리 못 그린 것만 동봉 라이브러리로 — 이때는 파일 하나로 서지 않는다
            stats["vendor_fallback"] = (f"{len(fails)}건을 미리 그리지 못해 동봉 라이브러리를 "
                                        f"{out_dir / 'assets' / 'vendor'}에 복사함(첫 사유: {fails[0]})")
        if self.missing:
            stats["missing_images"] = sorted(set(self.missing))
        return stats

    @staticmethod
    def _vendor(out_dir: Path, mermaid: bool, math: bool) -> None:
        """쓰는 라이브러리만 `assets/vendor/<lib>/`로 복사(바이트 그대로) — 브라우저 없을 때의 폴백."""
        for lib, need in (("mermaid", mermaid), ("mathjax", math)):
            if not need:
                continue
            dest = out_dir / "assets" / "vendor" / lib
            dest.mkdir(parents=True, exist_ok=True)
            for src in sorted((VENDOR_DIR / lib).iterdir(), key=lambda p: p.name):
                if src.is_file():
                    shutil.copyfile(src, dest / src.name)
