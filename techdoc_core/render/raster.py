"""그림 → PNG (Playwright) — DOCX처럼 SVG·mermaid를 직접 못 싣는 형식용 (v1.12-d4, F84①).

- 차트: `charts.render_chart`가 낸 인라인 SVG를 그대로 띄워 그 요소만 찍는다
- 도표: 동봉 mermaid(`renderers/assets/vendor/mermaid`, 오프라인)로 웹북·책 PDF와 같은 공용 설정
  (`mermaid-config.js` — 본문 글꼴 토큰·작은 글자 토큰)으로 그린 뒤 찍는다

브라우저는 처음 쓸 때 한 번 띄우고 `close()`까지 재사용한다. 못 그리면 `RasterError` — 부르는 쪽이
그림을 버리지 않고 캡션·원문·오류 표지를 남긴다. 같은 입력·같은 브라우저면 같은 PNG(배율 고정).
"""
from __future__ import annotations

import contextlib
from pathlib import Path

from techdoc_core.design.tokens import Tokens, load_tokens


class RasterError(RuntimeError):
    """그림을 PNG로 못 바꿈 (브라우저 없음·도표 문법 오류 등)."""


_SCALE = 2  # 기기 배율 — 인쇄에서 흐리지 않게(96dpi의 2배)


class PlaywrightRasterizer:
    """SVG·mermaid 원문 → PNG 바이트."""

    def __init__(self, tokens: Tokens | None = None, channel: str = "chromium") -> None:
        self.t = tokens if tokens is not None else load_tokens()
        self.channel = channel
        self._pw = None
        self._browser = None
        self._page = None
        self._n = 0
        self._fail = ""  # 브라우저를 못 띄운 사유 — 그림마다 다시 띄우려 하지 않는다
        self._mpage = None  # 수식 전용 쪽(MathJax를 한 번만 싣는다)

    def _ensure(self):
        if self._page is not None:
            return self._page
        if self._fail:
            raise RasterError(self._fail)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:
            self._fail = "playwright가 설치되어 있지 않다 (pip install techdoc-plugin[pdf])"
            raise RasterError(self._fail) from e
        try:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(
                channel=None if self.channel == "chromium" else self.channel)
            self._page = self._browser.new_page(device_scale_factor=_SCALE)
        except Exception as e:
            self.close()
            self._fail = (f"브라우저를 띄우지 못했다 — {str(e).splitlines()[0] if str(e) else e} "
                          f"(playwright install chromium)")
            raise RasterError(self._fail) from e
        return self._page

    def _shoot(self, html: str, font_px: float | None = None) -> bytes:
        page = self._ensure()
        bg = self.t.get("color.theme.sheet")
        fs = f"font-size:{font_px}px;" if font_px else ""
        page.set_content(f'<!doctype html><html><head><meta charset="utf-8"></head>'
                         f'<body style="margin:0;background:{bg};{fs}">'
                         f'<div id="fig" style="display:inline-block">{html}</div></body></html>')
        el = page.locator("#fig svg").first
        if el.count() == 0:
            raise RasterError("그릴 SVG가 없다")
        return el.screenshot(omit_background=False)

    def svg_png(self, svg: str) -> bytes:
        try:
            return self._shoot(svg)
        except RasterError:
            raise
        except Exception as e:
            raise RasterError(f"SVG를 찍지 못했다 — {e}") from e

    def mermaid_png(self, code: str) -> bytes:
        return self.svg_png(self.mermaid_svg(code, web=False))

    def mermaid_svg(self, code: str, web: bool = True) -> str:
        """mermaid 원문 → SVG 글(id는 `tdm<n>` 순번 — 결정적). web: 화면 글자(`web.size.small`),
        아니면 인쇄 글자(`print.size.small`, 하한 `print.size.min`)."""
        from techdoc_core.renderers.webbook import VENDOR_DIR, mermaid_config_js

        page = self._ensure()
        lib = VENDOR_DIR / "mermaid" / "mermaid.min.js"
        if not Path(lib).is_file():
            raise RasterError("동봉 mermaid가 없다")
        self._n += 1
        try:
            page.set_content('<!doctype html><html><head><meta charset="utf-8"></head><body></body></html>')
            page.add_script_tag(path=str(lib))
            page.add_script_tag(content=mermaid_config_js())
            fam = ", ".join(self.t.get("font.body"))
            if web:
                size = f"{self.t.px('web.size.small')}px"
            else:
                size = f"{max(self.t.pt('print.size.small'), self.t.pt('print.size.min')) * 4 / 3}px"
            svg = page.evaluate(
                """async ([code, id, fam, size]) => {
                    window.mermaid.initialize(window.tdMermaidConfig(fam, size, 'neutral'));
                    const r = await window.mermaid.render(id, code);
                    return r.svg;
                }""", [code, f"tdm{self._n}", fam, size])
        except Exception as e:
            raise RasterError(f"도표를 그리지 못했다 — {str(e).splitlines()[0]}") from e
        if 'aria-roledescription="error"' in svg:
            raise RasterError("도표 문법 오류")
        return svg

    # ── 수식 (동봉 MathJax tex-svg-full, 오프라인) ──
    def _math_page(self):
        if self._mpage is not None:
            return self._mpage
        from techdoc_core.renderers.webbook import _MATHJAX_FILE, VENDOR_DIR

        self._ensure()
        lib = VENDOR_DIR / "mathjax" / _MATHJAX_FILE
        if not Path(lib).is_file():
            raise RasterError("동봉 MathJax가 없다")
        try:
            page = self._browser.new_page(device_scale_factor=_SCALE)
            page.set_content('<!doctype html><html><head><meta charset="utf-8"><script>'
                             'window.MathJax={tex:{inlineMath:[]},svg:{fontCache:"none"},'
                             'startup:{typeset:false},options:{enableMenu:false,menuOptions:'
                             '{settings:{explorer:false,assistiveMml:false}}}};</script>'
                             '</head><body></body></html>')
            page.add_script_tag(path=str(lib))
            page.wait_for_function("window.MathJax && MathJax.tex2svg && MathJax.startup"
                                   " && MathJax.startup.promise", timeout=60_000)
            page.evaluate("() => MathJax.startup.promise")
        except Exception as e:
            raise RasterError(f"MathJax를 띄우지 못했다 — {str(e).splitlines()[0]}") from e
        self._mpage = page
        return page

    def math_svg(self, tex: str, display: bool) -> str:
        """LaTeX → SVG 글(글꼴 경로를 SVG 안에 — 외부 참조 없음). 문법 오류면 `RasterError`."""
        page = self._math_page()
        try:
            out = page.evaluate(
                """([tex, display]) => {
                    const node = MathJax.tex2svg(tex, {display: display});
                    const err = node.querySelector('[data-mjx-error], merror');
                    return {svg: node.querySelector('svg').outerHTML,
                            err: err ? (err.getAttribute('data-mjx-error') || 'error') : ''};
                }""", [tex, display])
        except Exception as e:
            raise RasterError(f"수식을 그리지 못했다 — {str(e).splitlines()[0]}") from e
        if out["err"]:
            raise RasterError(f"수식 문법 오류 — {out['err']}")
        return out["svg"]

    def math_png(self, tex: str, display: bool) -> bytes:
        """LaTeX → PNG — 본문 글자 크기(`print.size.body`)로 그린다(DOCX 수식 그림)."""
        svg = self.math_svg(tex, display)
        try:
            return self._shoot(svg, font_px=self.t.pt("print.size.body") * 4 / 3)
        except RasterError:
            raise
        except Exception as e:
            raise RasterError(f"수식을 찍지 못했다 — {e}") from e

    def close(self) -> None:
        self._mpage = None
        for obj, meth in ((self._browser, "close"), (self._pw, "stop")):
            if obj is not None:
                with contextlib.suppress(Exception):
                    getattr(obj, meth)()
        self._pw = self._browser = self._page = None
