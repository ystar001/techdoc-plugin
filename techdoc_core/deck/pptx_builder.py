"""덱 IR → PPTX — 「한 장 한 메시지」 발표자료 생성기 (v1.12-h2, 결정 E23-1).

발표 생성기의 유형 함수(T1~T11·COVER·DIV·TOC)와 범용 부품(차트·표·단계·카드·매트릭스·타임라인·간트·
흐름·계층·트리·교환)을 옮겼다. 입력은 덱 IR(`techdoc-deck/1`), 색·글꼴·슬라이드 기하는 덱 토큰
(`load_tokens(media="deck")`, 원본 꼴 테마는 `load_legacy_theme`)에서 온다 — 코드에 색 값·경로를 두지 않는다.

    PptxDeckBuilder(tokens, base_dir=…, date=…).build(ir, out) -> BuildReport

- 원본의 `!` 경고는 `BuildReport.warnings[{slide_id, kind, msg}]` — kind는 `capacity`(용량 상한 넘음,
  `spec.check_limits`, 용량 검사를 못 한 장도) · `overflow_pred`(측정으로 예측한 넘침) · `missing_image`(그림
  없음·대체 PNG 실패) · `shrink`(칸 맞춤으로 글자를 줄임 — 부품·「시작→끝pt」) · `below_min`(줄인 끝 크기가
  `deck.size.min` 아래). 내용은 자르지 않는다. 칸 맞춤 축소 단계는 원본 그대로 두되(호환 지문) 줄이면 경고한다.
- 표지 기준일: `date` 인자 > `SOURCE_DATE_EPOCH` 날짜 > 1980-01-01(고정값 — 오늘을 쓰지 않음). 「오늘」 기본값은
  원본 CLI 호환 경로(`scripts.deck_build`)에만 있다.
- 발표자 노트(`notes`)·숨김 장(`hidden`)·어절 줄바꿈(장마다 `word_wrap`)·편집 가능한 도판(`options.editable`
  + `<이름>.shapes.json`) 동작은 원본 그대로.
- 결정성(G13): 문서 속성(만든·고친 시각·고친 사람·판)을 `SOURCE_DATE_EPOCH`(없으면 1980-01-01)와 IR
  `source_hash`로 고정하고, 저장 뒤 `normalize_pptx_zip`이 항목 차례 그대로 고정 시각으로 다시 묶는다
  (차트의 내장 통합문서도).
- `deck_fingerprint(pptx)`: 호환 지문 — 「같은 덱」의 정의(zip 바이트가 아님).

python-pptx·Pillow는 `[deck]` 선택 의존성 — 없으면 이 모듈을 import할 때 설치 안내와 함께 `ImportError`.
LLM 호출 0회.
"""
# 원본 생성기의 기하·색 이름(K·CV·ML·CW·TOP·T1~T11·COVER …)을 그대로 둔다 — 대조하며 읽기 쉽게
# ruff: noqa: N802, N806
from __future__ import annotations

import contextlib
import io
import math
import os
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from techdoc_core.deck.measure import Measure, resolve_fonts, runs
from techdoc_core.deck.spec import (
    COMMON_FIELDS,
    HOT_MEANINGS,
    SlideSpec,
    check_limits,
    legacy_palette,
    tone_fill,
    tone_meaning,
    tone_seqs,
    tone_tokens,
)

DECK_EXTRA_HINT = ("PPTX 덱 생성에는 선택 의존성 [deck]이 필요하다 — "
                   "pip install \"techdoc-plugin[deck]\" (python-pptx·Pillow)")

try:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import (
        XL_CHART_TYPE,
        XL_LABEL_POSITION,
        XL_LEGEND_POSITION,
        XL_MARKER_STYLE,
        XL_TICK_LABEL_POSITION,
    )
    from pptx.enum.dml import MSO_FILL, MSO_LINE
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import qn
    from pptx.util import Inches, Pt
except ImportError as e:  # pragma: no cover - 설치 여부에 따라
    raise ImportError(f"{DECK_EXTRA_HINT} ({e})") from e

__all__ = ["DECK_EXTRA_HINT", "BuildReport", "DeckBuildError", "PptxDeckBuilder", "deck_fingerprint",
           "normalize_pptx_zip"]


class DeckBuildError(RuntimeError):
    """장 하나를 그리다 실패 — 어느 장인지 붙여 알린다."""


@dataclass
class BuildReport:
    slides: int = 0
    warnings: list[dict[str, str]] = field(default_factory=list)
    out: Path | None = None


def _rgb(h: str) -> RGBColor:
    return RGBColor.from_string(str(h).lstrip("#"))


def I(v: float) -> int:  # noqa: E743 - 원본 표기(인치) 그대로
    return Inches(v)


# 색 이름 → (글자·선 색, 옅은 면) 토큰은 `spec.tone_tokens` 한 길(웹 덱과 같은 토큰, 검증 F4 V-58).
# 색을 적지 않은 칸의 기본 차례·차트 계열색은 `spec.tone_seqs`(웹과 같음) — 첫 칸 장식색, 나머지 중립.
# 장식(장 알약·글머리 점·규선 표식·시사점 띠 기본·도식 화살표)은 `ornament`(뜻 없는 장식색, 검증 F4 fix 1)
EMPH_NAME = "techdoc-emph"  # 강조 단서 도형 이름표(막대·굵은 테두리) — 흑백에서도 가르는 표식(시험이 읽는다)
HOT_LW = 2.25  # 색을 적은 칸·강조 칸의 굵은 테두리(pt) — 보통 칸 테두리 0.75pt

# 매트릭스 칸 상태 → (면, 선, 글자, 기호, 굵게)
MSTYLE = {
    "done": ("ornament_soft", "ornament", "heading", "✔ ", True),
    "hi": ("ornament_soft", "ornament", "heading", "", True),
    "doing": ("caution_soft", "caution_line", "heading", "▶ ", True),
    "mid": ("caution_soft", "caution_line", "heading", "", True),
    "risk": ("risk_soft", "risk", "heading", "", True), "info": ("info_soft", "info", "heading", "", True),
    "todo": ("bg", "border", "muted", "", False), "lo": ("bg", "border", "text", "", False),
    "na": ("surface3", "border", "muted", "", False), "plain": ("on_accent", "border", "text", "", False),
}

CHART_KINDS = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS, "stacked": XL_CHART_TYPE.COLUMN_STACKED,
    "stacked_bar": XL_CHART_TYPE.BAR_STACKED, "doughnut": XL_CHART_TYPE.DOUGHNUT,
}
_VISUAL_KINDS = ("table", "steps", "kpis", "boxes", "bars", "stages", "bullets", "matrix", "timeline",
                 "gantt", "flow", "tiers", "tree", "exchange", "text", "image")

# 본문 글꼴에 없을 수 있는 원문자·도형 기호 — 기호 글꼴로 런을 나눈다
SYM = set("①②③④⑤⑥⑦⑧⑨⑩◔◑◕●○◎■□▲△▶▷◆◇★☆✔✓")
_CRUMB_SEP = f"  {chr(0x203A)}  "  # 절 경로와 항 제목 사이 꺾쇠(U+203A)
SVG_EXT_URI = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_COLOR_NAMES = ("bg", "surface", "surface2", "surface3", "border", "border_strong", "text", "muted",
                "heading", "accent", "accent_soft", "ornament", "ornament_soft", "info", "info_soft", "caution", "caution_soft",
                "caution_line", "risk", "risk_soft", "neutral", "on_accent")
_COVER_NAMES = ("bg", "bg2", "text", "muted", "highlight", "accent", "card", "line")


# ════════════════════════════ 기본 도형 (색 무관) ════════════════════════════

def box(s, x, y, w, h, fill=None, line=None, lw=0.75, shape=MSO_SHAPE.RECTANGLE, radius=None, dash=False):
    sh = s.shapes.add_shape(shape, I(x), I(y), I(w), I(h))
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(lw)
        if dash:
            sh.line.dash_style = MSO_LINE.DASH
    if radius is not None:
        with contextlib.suppress(Exception):
            sh.adjustments[0] = radius
    sh.shadow.inherit = False
    return sh


def rbox(s, x, y, w, h, fill=None, line=None, lw=0.75, radius=0.08, dash=False):
    return box(s, x, y, w, h, fill, line, lw, MSO_SHAPE.ROUNDED_RECTANGLE, radius, dash)


def cell_borders(cell, top=None, bottom=None, left=None):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("lnL", "lnR", "lnT", "lnB"):
        for e in tcPr.findall(qn(f"a:{tag}")):
            tcPr.remove(e)

    def ln(tag, spec):
        w, col = spec or (0, None)
        fill = f'<a:solidFill><a:srgbClr val="{col}"/></a:solidFill>' if col else "<a:noFill/>"
        return parse_xml(f'<a:{tag} xmlns:a="{_A_NS}" w="{int(w * 12700)}">{fill}</a:{tag}>')

    for k, e in enumerate([ln("lnL", left), ln("lnR", None), ln("lnT", top), ln("lnB", bottom)]):
        tcPr.insert(k, e)


def _bold(text) -> str:
    """글 전체를 굵게 표기(`<br>` 줄마다 닫음) — 굵게 그리는 글을 굵은 글자 폭으로 재고 나누려고."""
    return "<br>".join(f"**{seg}**" if seg else seg for seg in str(text).replace("**", "").split("<br>"))


def _emit(p, items, style):
    """lruns 결과를 문단에 붙인다. None은 줄바꿈."""
    for it in items:
        if it is None:
            p.add_line_break()
            continue
        r = p.add_run()
        r.text = it[0]
        style(r, it[1], it[2])


def _fixed_time() -> datetime:
    """문서 속성 시각 — `SOURCE_DATE_EPOCH`(초)가 있으면 그 시각(UTC), 없으면 1980-01-01."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.strip().lstrip("-").isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc).replace(tzinfo=None)
    return datetime(1980, 1, 1)


def _default_date() -> str:
    """표지 기준일 기본값 — `SOURCE_DATE_EPOCH`가 있으면 그 날짜, 없으면 고정값 1980-01-01(문서 속성 시각과
    같은 값). 오늘 날짜는 쓰지 않는다 — 「오늘」 기본값은 원본 CLI 호환 경로(`scripts.deck_build`)에만 있다."""
    return _fixed_time().date().isoformat()


# ════════════════════════════ 생성기 ════════════════════════════

class PptxDeckBuilder:
    """덱 토큰으로 덱 IR을 PPTX로 그린다. `base_dir`: 그림 상대 경로의 기준 폴더(보통 deck.yaml 폴더)."""

    def __init__(self, tokens: Any, *, base_dir: str | Path = ".", date: str | None = None) -> None:
        self.t = tokens
        self.base_dir = Path(base_dir)
        self.date = date or _default_date()
        self.K = {n: _rgb(tokens.get(f"deck.color.{n}")) for n in _COLOR_NAMES}
        self._seq, self._card_seq, self._series = tone_seqs(tokens)
        self._xdef = ("green", "blue") if legacy_palette(tokens) else ("accent", "neutral")
        self.CV = {n: _rgb(tokens.get(f"deck.cover.{n}")) for n in _COVER_NAMES}
        self.shades = [str(v).lstrip("#") for v in tokens.get("deck.timeline_shades")]
        self.fonts = resolve_fonts(tokens)
        self.FONT = self.fonts.family
        sym = tokens.get("deck.font.symbol")
        self.SYMBOL_FONT = str(sym if isinstance(sym, str) else sym[0])
        self.m = Measure(self.fonts)
        self.W = tokens.inch("deck.slide.width")
        self.H = tokens.inch("deck.slide.height")
        self.ML = tokens.inch("deck.slide.margin_x")
        self.CW = tokens.inch("deck.slide.content_width")
        self.TOP = tokens.inch("deck.body_area.top")
        self.BOT = tokens.inch("deck.body_area.bottom")
        self.RULE = tokens.inch("deck.slide.header_rule")
        self.HL_TOP = tokens.inch("deck.slide.headline_top")
        self.FOOT = tokens.inch("deck.body_area.footer_rule")
        self.HS = tokens.pt("deck.size.headline")
        self.HS_TIGHT = tokens.pt("deck.size.headline_tight")
        self.MIN = tokens.pt("deck.size.min")
        self.word_wrap = False
        self._reset()

    # ── 상태 ──

    def _reset(self) -> None:
        self.warnings: list[dict[str, str]] = []
        self.sid = ""
        self.n = 0
        self.chap_start: dict[Any, int] = {}
        self.ir_title = self.ir_org = self.version = ""
        self.label = "내부 검토용"
        self.cover: dict[str, Any] = {}
        self.show_source = True
        self.editable = False

    def warn(self, kind: str, msg: str) -> None:
        self.warnings.append({"slide_id": self.sid, "kind": kind, "msg": msg})

    def shrunk(self, part: str, start: float, end: float) -> None:
        """칸 맞춤 축소 알림 — 줄였으면 `shrink`, 끝 크기가 `deck.size.min` 아래면 `below_min`도."""
        if end >= start:
            return
        self.warn("shrink", f"{part} 칸 맞춤 축소 {start:g}→{end:g}pt — 글을 줄이거나 장을 나눈다")
        if end < self.MIN:
            self.warn("below_min", f"{part} 글자 {end:g}pt < 최소 {self.MIN:g}pt(deck.size.min) — "
                                   f"축소로 숨기지 말고 장을 나눈다")

    def set_word_wrap(self, on: bool) -> None:
        """한글 어절 단위 줄바꿈 — 줄 위치를 미리 계산해 줄바꿈을 넣는다(PowerPoint 글자 단위 끊김 방지)."""
        self.word_wrap = bool(on)
        self.m.set_word_wrap(bool(on))

    # ── 글자 ──

    def sruns(self, text):
        """(글자, 굵게, 글꼴) — 본문 글꼴에 없는 원문자·도형 기호는 기호 글꼴로 나눈다."""
        out = []
        for t, b in runs(text):
            buf, sym = "", None
            for ch in t:
                is_sym = ch in SYM
                if sym is not None and is_sym != sym:
                    out.append((buf, b, self.SYMBOL_FONT if sym else self.FONT))
                    buf = ""
                buf += ch
                sym = is_sym
            if buf:
                out.append((buf, b, self.SYMBOL_FONT if sym else self.FONT))
        return out

    def lruns(self, text, width_in, size):
        """sruns + 줄바꿈 위치(None). `<br>`은 언제나 줄바꿈, 어절 단위 줄바꿈은 word_wrap일 때만."""
        if "<br>" in text:
            out = []
            for k, seg in enumerate(text.split("<br>")):
                if k:
                    out.append(None)
                out += self.lruns(seg, width_in, size)
            return out
        rs = self.sruns(text)
        if not self.word_wrap or width_in <= 0:
            return rs
        bps = set(self.m.break_points(text, width_in, size))
        if not bps:
            return rs
        out, pos = [], 0
        for t, b, fn in rs:
            buf = ""
            for ch in t:
                if pos in bps and pos > 0:
                    if buf:
                        out.append((buf, b, fn))
                        buf = ""
                    if out and out[-1] is not None:
                        last = out[-1]
                        out[-1] = (last[0].rstrip(" "), last[1], last[2])
                    out.append(None)
                buf += ch
                pos += 1
            if buf:
                out.append((buf, b, fn))
        return [r for r in out if r is None or r[0]]

    def n_lines(self, s, w, size):
        return self.m.n_lines(s, w, size)

    def text_h(self, text, w, size, ls=1.15):
        return self.m.n_lines(text, w - 0.05, size) * size * ls * 1.2 / 72 + 0.06

    def tx(self, s, x, y, w, h, text, size, color=None, *, bold=False, align=PP_ALIGN.LEFT,
           anchor=MSO_ANCHOR.TOP, ls=1.15, tracking=None, space=0):
        """text: 문자열(`**굵게**` 허용) 또는 문자열 목록(문단)."""
        if h < 0.1:
            h = 0.1
        tb = s.shapes.add_textbox(I(x), I(y), I(w), I(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Pt(1.5)
        tf.margin_top = tf.margin_bottom = Pt(1)
        paras = text if isinstance(text, list) else [text]
        for k, para in enumerate(paras):
            p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
            p.alignment = align
            p.line_spacing = ls
            p.space_after = Pt(space)

            def _st(r, b, fn):
                f = r.font
                f.size = Pt(size)
                f.name = fn
                f.bold = bold or b
                f.color.rgb = color or self.K["text"]
                if tracking:
                    r.font._rPr.set("spc", str(int(tracking)))
            _emit(p, self.lruns(str(para), w - 0.05, size), _st)
        return tb

    def arrow(self, s, x1, y1, x2, y2, color=None, width=1.25, dash=False, head=True):
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, I(x1), I(y1), I(x2), I(y2))
        c.line.color.rgb = color or self.K["border_strong"]
        c.line.width = Pt(width)
        if dash:
            c.line.dash_style = MSO_LINE.DASH
        if head:
            ln = c.line._get_or_add_ln()
            ln.append(parse_xml(f'<a:tailEnd xmlns:a="{_A_NS}" type="triangle" w="med" len="med"/>'))
        return c

    def bullets(self, s, x, y, w, items, size=15, gap=7, color=None, mark="•", em=None):
        """글머리 — 굵게 표식 허용, 걸린 들여쓰기. 차지한 높이(in)를 돌려준다.
        `em`: 강조 칸(`{bullet: 번호, tone}`) — 그 글머리는 뜻 색·굵게 + 왼쪽 막대(흑백 단서, V-58)."""
        K = self.K
        hit = em.get("bullet") if em and "bullet" in em else None
        efg = self.emph_colors(em)[0] if hit else None
        ys: list[float] = []
        tb = s.shapes.add_textbox(I(x), I(y), I(w), I(0.5))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Pt(1.5)
        tf.margin_top = tf.margin_bottom = Pt(0)
        total = 0.0
        for k, it in enumerate(items):
            p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
            p.line_spacing = 1.15
            p.space_after = Pt(gap)
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(int(I(0.26))))
            pPr.set("indent", str(int(-I(0.26))))
            on = hit == k + 1
            r = p.add_run()
            r.text = f"{mark}\t"
            r.font.size = Pt(size)
            r.font.name = self.FONT
            r.font.color.rgb = efg if on else K["ornament"]
            r.font.bold = True

            def _st(r, b, fn, on=on):
                r.font.size = Pt(size)
                r.font.name = fn
                r.font.bold = b or on
                r.font.color.rgb = efg if on else (K["heading"] if b else (color or K["text"]))
            # 강조 글머리는 굵게 그리므로 줄바꿈·높이도 굵은 글로 잰다(막대가 짧아지지 않게 — fix 1 Minor 4)
            src = _bold(it) if on else it
            _emit(p, self.lruns(src, w - 0.26 - 0.05, size), _st)
            ys.append(total)
            total += self.text_h(src, w - 0.26, size) + gap / 72
        tb.height = I(total)
        if hit and hit <= len(ys):
            k = hit - 1
            self.emph_bar(s, x - 0.16, y + ys[k] + 0.03, self.text_h(_bold(items[k]), w - 0.26, size) - 0.06, efg)
        return total

    def takeaway(self, s, text, y=None, tone=None):
        """아래쪽 시사점 띠 — 강조색 왼쪽 선 + 옅은 강조색 바탕. `tone`: 강조 칸의 뜻(그 뜻 색으로, V-58)."""
        K, ML, CW = self.K, self.ML, self.CW
        fg, bg = self.tone(tone) if tone else (K["ornament"], K["ornament_soft"])
        h = max(0.5, self.text_h(text, CW - 0.5, 14) + 0.2)
        y = y if y is not None else self.BOT - h
        box(s, ML, y, CW, h, bg)
        box(s, ML, y, 0.06, h, fg)
        self.tx(s, ML + 0.25, y, CW - 0.4, h, text, 14, K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
        return y

    def table(self, s, x, y, w, header, rows, widths=None, size=12.5, hsize=12, fill_to=None, em=None):
        """표 — 세로선 없음, 위 2pt 굵은 선, 회색 머리행, 옅은 줄무늬.
        `em`: 강조 칸(`{row|col: 번호, tone}`) — 그 행·열은 옅은 뜻 면·뜻 색 굵은 글 + 행은 왼쪽 굵은 선,
        열은 머리 칸 아래 굵은 선(흑백 단서, V-58)."""
        K = self.K
        strong = str(self.t.get("deck.color.border_strong")).lstrip("#")
        thin = str(self.t.get("deck.color.border")).lstrip("#")
        er = (em or {}).get("row")
        ec = (em or {}).get("col")
        efg, ebg = self.emph_colors(em) if (er or ec) else (None, None)
        ehex = str(efg) if efg is not None else ""
        nc = len(header)
        ws = [v / sum(widths) * w for v in widths] if widths else [w / nc] * nc

        def rh(r, sz):
            return max(self.text_h(str(c), ws[i] - 0.16, sz) for i, c in enumerate(r)) + 0.12
        hs = [rh(header, hsize)] + [rh(r, size) for r in rows]
        if fill_to and sum(hs) < fill_to:  # 남는 높이를 본문 행에 고르게(행당 최대 +0.45in)
            extra = max(0.0, min(0.45, (fill_to - sum(hs) - 0.1) / max(1, len(rows))))
            if extra > 0:
                hs = [hs[0] + 0.08] + [h + extra for h in hs[1:]]
        gt = s.shapes.add_table(len(rows) + 1, nc, I(x), I(y), I(w), I(sum(hs))).table
        gt._tbl.tblPr.set("firstRow", "0")
        gt._tbl.tblPr.set("bandRow", "0")
        for c in range(nc):
            gt.columns[c].width = I(ws[c])
        data = [header, *rows]
        for ri, r in enumerate(data):
            gt.rows[ri].height = I(hs[ri])
            for c in range(nc):
                cell = gt.cell(ri, c)
                cell.margin_left = cell.margin_right = Pt(5)
                cell.margin_top = cell.margin_bottom = Pt(3)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                on = (er is not None and ri == er) or (ec is not None and c + 1 == ec)
                cell.fill.solid()
                cell.fill.fore_color.rgb = ebg if on else (
                    K["surface2"] if ri == 0 else (K["surface3"] if ri % 2 == 0 else K["bg"]))
                left = (3.0, ehex) if on and er is not None and c == 0 else None
                if ri == 0:
                    cell_borders(cell, top=(2.0, strong), bottom=(3.0, ehex) if on else (1.0, strong), left=left)
                elif ri == len(data) - 1:
                    cell_borders(cell, bottom=(1.0, strong), left=left)
                else:
                    cell_borders(cell, bottom=(0.75, thin), left=left)
                p = cell.text_frame.paragraphs[0]
                p.line_spacing = 1.12
                p._p.get_or_add_endParaRPr().set("sz", str(int((hsize if ri == 0 else size) * 100)))

                def _st(rr, b, fn, ri=ri, on=on):
                    rr.font.size = Pt(hsize if ri == 0 else size)
                    rr.font.name = fn
                    rr.font.bold = b or ri == 0 or on
                    rr.font.color.rgb = efg if on else (K["heading"] if (ri == 0 or b) else K["text"])
                _emit(p, self.lruns(str(r[c]), ws[c] - 0.16, hsize if ri == 0 else size), _st)
        return sum(hs)

    # ── 차트 ──

    def chart(self, s, x, y, w, h, spec, *, kind=XL_CHART_TYPE.COLUMN_CLUSTERED, colors=None,
              highlight=None, fmt="#,##0.0", hl_color=None):
        K = self.K
        cd = CategoryChartData()
        cd.categories = spec["categories"]
        for name, vals in spec["series"]:
            cd.add_series(name, vals)
        gf = s.shapes.add_chart(kind, I(x), I(y), I(w), I(h), cd)
        ch = gf.chart
        ch.font.name = self.FONT
        ch.font.size = Pt(11)
        ch.font.color.rgb = K["muted"]
        ch.has_title = False
        ch.has_legend = len(spec["series"]) > 1
        if ch.has_legend:
            ch.legend.position = XL_LEGEND_POSITION.TOP
            ch.legend.include_in_layout = False
            ch.legend.font.size = Pt(11)
            ch.legend.font.color.rgb = K["text"]
        plot = ch.plots[0]
        line = kind in (XL_CHART_TYPE.LINE_MARKERS, XL_CHART_TYPE.LINE)
        if not line:
            plot.gap_width = 70
            plot.overlap = -10 if len(spec["series"]) > 1 else 0
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.size = Pt(11)
        dl.font.bold = True
        dl.font.color.rgb = K["heading"]
        dl.number_format = fmt
        dl.number_format_is_linked = False
        dl.position = XL_LABEL_POSITION.ABOVE if line else XL_LABEL_POSITION.OUTSIDE_END
        colors = colors or [self.col(f"deck.color.{n}") for n in self._series]
        for i, ser in enumerate(plot.series):
            if line:
                ser.format.line.color.rgb = colors[i % len(colors)]
                ser.format.line.width = Pt(2.5)
                ser.smooth = False
                ser.marker.style = XL_MARKER_STYLE.CIRCLE
                ser.marker.size = 8
                ser.marker.format.fill.solid()
                ser.marker.format.fill.fore_color.rgb = colors[i % len(colors)]
                ser.marker.format.line.color.rgb = K["on_accent"]
            else:
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = colors[i % len(colors)]
                ser.invert_if_negative = False
            if highlight is not None and i == 0:
                for j in range(len(spec["categories"])):
                    pt = ser.points[j]
                    pt.format.fill.solid()
                    pt.format.fill.fore_color.rgb = (hl_color or K["ornament"]) if j == highlight else K["neutral"]
        va = ch.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = K["border"]
        va.format.line.fill.background()
        va.tick_labels.font.size = Pt(10)
        va.tick_labels.font.color.rgb = K["muted"]
        _vals = [abs(v) for _n, vs in spec.get("series", []) for v in vs if isinstance(v, (int, float))]
        _dflt = "#,##0.0" if _vals and max(_vals) < 10 else "#,##0"  # 작은 값은 눈금도 소수 한 자리
        va.tick_labels.number_format = spec.get("axis_fmt", _dflt)
        va.tick_labels.number_format_is_linked = False
        if "axis" in spec:
            va.minimum_scale, va.maximum_scale = spec["axis"]
        ca = ch.category_axis
        ca.format.line.color.rgb = K["border_strong"]
        ca.tick_labels.font.size = Pt(12)
        ca.tick_labels.font.color.rgb = K["heading"]
        with contextlib.suppress(Exception):
            ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        return ch

    def chart2(self, s, x, y, w, h, v):
        K = self.K
        kind = CHART_KINDS[v.get("kind", "column")]
        if kind == XL_CHART_TYPE.DOUGHNUT:
            cd = CategoryChartData()
            cd.categories = v["categories"]
            cd.add_series(v["series"][0][0], v["series"][0][1])
            ch = s.shapes.add_chart(kind, I(x), I(y), I(w), I(h), cd).chart
            ch.font.name = self.FONT
            ch.font.size = Pt(11)
            ch.has_title = False
            ch.has_legend = True
            ch.legend.position = XL_LEGEND_POSITION.RIGHT
            ch.legend.include_in_layout = False
            ch.legend.font.size = Pt(11)
            ch.legend.font.color.rgb = K["text"]
            pl = ch.plots[0]
            pl.has_data_labels = True
            dl = pl.data_labels
            dl.show_value = True
            dl.show_category_name = False
            dl.show_percentage = False
            dl.number_format = v.get("fmt", "#,##0.0")
            dl.number_format_is_linked = False
            pl.data_labels.font.size = Pt(11)
            pl.data_labels.font.bold = True
            pl.data_labels.font.color.rgb = K["on_accent"]
            cols = [K["ornament"], K["info"], K["caution"], K["risk"], K["neutral"],
                    *(_rgb(c) for c in self.shades[1:3])]
            for j in range(len(v["categories"])):
                pt = pl.series[0].points[j]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = cols[j % len(cols)]
            return ch
        colors = [self.col(f"deck.color.{n}") for n in self._series]  # 웹과 같은 차례(spec.tone_seqs)
        hl = None
        if v.get("tone"):  # 차트 `tone` — 첫 계열(강조 막대가 있으면 그 막대)을 뜻 색으로(웹과 같은 `tone_fill`, V-58)
            hl = self.col(tone_fill(v["tone"]))
            if v.get("highlight") is None:
                colors[0] = hl
        stacked = kind in (XL_CHART_TYPE.COLUMN_STACKED, XL_CHART_TYPE.BAR_STACKED)
        fmt = v.get("fmt", "#,##0.0")
        if stacked and fmt.count(";") < 2:  # 0인 조각의 라벨은 숨긴다
            base = fmt.split(";")[0]
            fmt = f"{base};-{base};;"
        ch = self.chart(s, x, y, w, h, v, kind=kind, colors=colors, highlight=v.get("highlight"), fmt=fmt,
                        hl_color=hl)
        if stacked:
            ch.plots[0].overlap = 100
            ch.plots[0].data_labels.position = XL_LABEL_POSITION.CENTER
            ch.plots[0].data_labels.font.color.rgb = K["on_accent"]
        if kind == XL_CHART_TYPE.BAR_CLUSTERED:
            try:
                ch.category_axis.reverse_order = True
                ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
            except Exception:
                pass
        return ch

    def vtitle(self, s, x, y, w, t):
        if t:
            self.tx(s, x, y, w, 0.3, t, 12, self.K["heading"], bold=True)
            return 0.34
        return 0.0

    # ── 그림 ──

    def _png_for_svg(self, svg: Path) -> Path | None:
        """SVG의 대체 PNG — 같은 이름의 .png(또는 ../png/이름.png)가 SVG보다 새것이면 쓰고, 없으면
        playwright로 렌더한다(선택). 못 만들면 경고하고 None."""
        for cand in (svg.with_suffix(".png"), svg.parent.parent / "png" / (svg.stem + ".png")):
            if cand.exists() and cand.stat().st_mtime >= svg.stat().st_mtime:
                return cand
        out = svg.with_suffix(".png")
        try:
            from playwright.sync_api import sync_playwright

            m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text(encoding="utf-8"))
            vw, vh = (int(float(m.group(1))), int(float(m.group(2)))) if m else (1600, 900)
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page(viewport={"width": vw, "height": vh}, device_scale_factor=1.5)
                pg.goto(svg.resolve().as_uri())
                pg.wait_for_timeout(200)
                pg.screenshot(path=str(out), omit_background=True)
                b.close()
        except Exception as e:
            self.warn("missing_image", f"SVG 대체 PNG 생성 실패 {svg.name}: {type(e).__name__}: {e}")
            return None
        return out

    def picture(self, s, src, x, y, w, h, align="center"):
        """영역 안에 그림을 비율 유지(contain)로 넣는다. SVG면 PNG 대체 이미지 + SVG 원본을 함께 연결한다."""
        p = Path(src)
        if not p.is_absolute():
            p = (self.base_dir / p).resolve()
        if not p.exists():
            self.warn("missing_image", f"그림 없음 {src}")
            return None
        svg = p if p.suffix.lower() == ".svg" else None
        sj = p.with_suffix(".shapes.json")
        if svg and self.editable and sj.exists():  # 편집 가능한 도판 — 도형 그룹으로 그린다
            from techdoc_core.deck.shapes import draw_shapes

            return draw_shapes(s, sj, x, y, w, h, font=self.FONT, symbol_font=self.SYMBOL_FONT,
                               bg_cb=lambda shapes, bp, bx, by, bw, bh: self._add_pic(
                                   s, shapes, bp, bx, by, bw, bh))
        return self._add_pic(s, s.shapes, p, x, y, w, h, align)

    def _add_pic(self, s, shapes, p, x, y, w, h, align="center"):
        """그림 하나를 shapes(슬라이드 또는 그룹)에 넣는다. SVG면 PNG 대체 이미지에 SVG 원본을 연결한다."""
        from PIL import Image

        svg = p if p.suffix.lower() == ".svg" else None
        raster = self._png_for_svg(p) if svg else p
        if raster is None:
            return None
        with Image.open(raster) as im:
            iw, ih = im.size
        r = min(w / iw, h / ih)
        pw_, ph_ = iw * r, ih * r
        px = x + (w - pw_) / 2 if align == "center" else x
        py = y + (h - ph_) / 2
        pic = shapes.add_picture(str(raster), I(px), I(py), I(pw_), I(ph_))
        if svg:
            from pptx.opc.constants import RELATIONSHIP_TYPE as RT
            from pptx.opc.package import Part

            pkg = s.part.package
            part = Part(pkg.next_partname("/ppt/media/image%d.svg"), "image/svg+xml", pkg, svg.read_bytes())
            rid = s.part.relate_to(part, RT.IMAGE)
            blip = pic._element.find(qn("p:blipFill")).find(qn("a:blip"))
            blip.append(parse_xml(
                f'<a:extLst xmlns:a="{_A_NS}">'
                f'<a:ext uri="{SVG_EXT_URI}"><asvg:svgBlip '
                f'xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main" '
                f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                f'r:embed="{rid}"/></a:ext></a:extLst>'))
        return pic

    # ── 시각 요소 ──

    def col(self, token: str) -> RGBColor:
        return _rgb(self.t.get(token))

    def tone(self, name, i=0, seq=None):
        seq = seq or self._seq
        fg, bg = tone_tokens(name or seq[i % len(seq)])
        return self.col(fg), self.col(bg)

    @staticmethod
    def hot(name) -> bool:
        """색을 적었고 회색이 아닌 뜻 — 굵은 테두리를 단다(흑백 단서, 웹 `.hot`와 같음)."""
        return bool(name) and tone_meaning(name) in HOT_MEANINGS

    def card_box(self, s, x, y, w, h, fg, hot, radius=0.05):
        """카드 바탕 — 보통은 옅은 테두리, `hot`이면 뜻 색 굵은 테두리(이름표 EMPH_NAME)."""
        sh = rbox(s, x, y, w, h, self.K["on_accent"], fg if hot else self.K["border"],
                  lw=HOT_LW if hot else 0.75, radius=radius)
        if hot:
            sh.name = EMPH_NAME
        return sh

    def emph_bar(self, s, x, y, h, color):
        """강조 막대(글머리·lead 왼쪽) — 이름표 EMPH_NAME."""
        sh = box(s, x, y, 0.06, h, color)
        sh.name = EMPH_NAME
        return sh

    def lead(self, s, x, y, w, h, text, size, em=None):
        """lead 한 줄 — 보통은 흐린 글, 강조 칸 `{lead: true}`면 뜻 색·굵게 + 왼쪽 막대(V-58)."""
        if em and em.get("lead"):
            fg = self.emph_colors(em)[0]
            self.tx(s, x, y, w, h, _bold(text), size, fg, bold=True)
            self.emph_bar(s, x - 0.16, y + 0.04, self.lead_h(text, w, size, em) - 0.08, fg)
        else:
            self.tx(s, x, y, w, h, text, size, self.K["muted"])

    def lead_h(self, text, w, size, em=None):
        """lead 높이 — 강조한 lead는 굵은 글로 잰다(fix 1 Minor 4)."""
        return self.text_h(_bold(text) if em and em.get("lead") else text, w, size)

    def emph_colors(self, em):
        """강조 칸 → (글 색, 옅은 면). 뜻이 없거나 회색 뜻이면 헤드라인 색(굵기·막대로 강조)."""
        tone = (em or {}).get("tone")
        if tone and tone_meaning(tone) in HOT_MEANINGS:
            return self.tone(tone)
        _fg, bg = self.tone(tone or "neutral")
        return self.K["heading"], bg

    def draw_visual(self, s, v, x, y, w, h):
        """영역(x, y, w, h) 안에 시각 요소 하나를 그린다."""
        K, tx = self.K, self.tx
        kind = v.get("kind", "chart") if "kind" in v and v.get("kind") not in CHART_KINDS else "chart"
        if "kind" in v and v["kind"] in _VISUAL_KINDS:
            kind = v["kind"]
        th = self.vtitle(s, x, y, w, v.get("title"))
        y += th
        h -= th
        note = v.get("note")
        if note:
            h -= 0.26
            tx(s, x, y + h + 0.02, w, 0.24, note, 9, K["muted"], align=PP_ALIGN.RIGHT)
        if kind == "chart":
            self.chart2(s, x, y, w, h, v)
        elif kind == "table":
            size = v.get("size", 12.5)
            while size > 9.5:
                nc = len(v["header"])
                widths = v.get("widths")
                ws = [c / sum(widths) * w for c in widths] if widths else [w / nc] * nc
                tot = sum(max(self.text_h(str(c), ws[i] - 0.16, size) for i, c in enumerate(r)) + 0.12
                          for r in [v["header"], *v["rows"]])
                if tot <= h:
                    break
                size -= 0.5
            self.shrunk("표", v.get("size", 12.5), size)
            used = self.table(s, x, y, w, v["header"], v["rows"], widths=v.get("widths"), size=size,
                              hsize=size - 0.5, fill_to=h if v.get("fill") else None, em=v.get("_em"))
            if used > h + 0.05:
                self.warn("overflow_pred", f"표 넘침 {used:.2f}>{h:.2f}in: {v['header']}")
        elif kind == "steps":
            st = v["steps"]
            n = len(st)
            gap = 0.35
            bw = (w - gap * (n - 1)) / n
            bh = min(1.1, h)
            yy = y + (h - bh) / 2
            for k, (lab, val) in enumerate(st):
                bx = x + k * (bw + gap)
                rbox(s, bx, yy, bw, bh, K["on_accent"], K["border"], radius=0.06)
                box(s, bx, yy, bw, 0.05, K["ornament"])
                tx(s, bx + 0.05, yy + 0.1, bw - 0.1, 0.3, lab, 10.5, K["muted"], align=PP_ALIGN.CENTER)
                vs = 17 if self.n_lines(str(val), bw - 0.1, 17) <= 1 else 13
                tx(s, bx + 0.05, yy + 0.38, bw - 0.1, bh - 0.45, str(val), vs, K["ornament"], bold=True,
                   align=PP_ALIGN.CENTER)
                if k < n - 1:
                    self.arrow(s, bx + bw + 0.04, yy + bh / 2, bx + bw + gap - 0.04, yy + bh / 2, K["ornament"], 1.5)
        elif kind == "kpis":
            it = v["items"]
            n = len(it)
            gap = 0.2
            cw = (w - gap * (n - 1)) / n
            vs = 24 if all(self.n_lines(str(r[1]), cw - 0.3, 24) <= 1 for r in it) else 17
            for k, row in enumerate(it):
                lab, val, sub = ([*list(row), "", "", ""])[:3]
                name = row[3] if len(row) > 3 else None
                fg, _ = self.tone(name, k)
                bx = x + k * (cw + gap)
                self.card_box(s, bx, y, cw, h, fg, self.hot(name))
                box(s, bx, y, cw, 0.05, fg)
                tx(s, bx + 0.15, y + 0.1, cw - 0.3, 0.28, lab, 10.5, K["muted"], bold=True)
                tx(s, bx + 0.15, y + 0.36, cw - 0.3, 0.5, str(val), vs, fg, bold=True)
                if sub:
                    if h < 1.2:
                        self.warn("overflow_pred", f"수치 카드 영역 낮음({h:.2f}in) — 설명이 잘릴 수 있다: {lab}")
                    tx(s, bx + 0.15, y + 0.9, cw - 0.3, max(0.2, h - 0.95), sub, 10, K["text"])
        elif kind == "boxes":
            it = v["items"]
            n = len(it)
            gap = 0.12
            bh = (h - gap * (n - 1)) / n
            for k, row in enumerate(it):
                t, b = ([*list(row), ""])[:2]
                yy = y + k * (bh + gap)
                rbox(s, x, yy, w, bh, K["on_accent"], K["border"], radius=0.05)
                box(s, x, yy, 0.05, bh, K["ornament"])
                tsz, bsz = 12.5, 11
                tx(s, x + 0.2, yy + 0.06, w - 0.3, 0.3, t, tsz, K["heading"], bold=True)
                if b:
                    tx(s, x + 0.2, yy + 0.36, w - 0.3, bh - 0.4, b, bsz, K["text"])
                if self.text_h(b, w - 0.3, bsz) + 0.4 > bh + 0.05:
                    self.warn("overflow_pred", f"상자 넘침: {t}")
        elif kind == "image":
            self.picture(s, v["src"], x, y, w, h)
        elif kind == "bars":
            it = v["items"]
            mx = v.get("max") or max(r[1] for r in it) or 1
            unit = v.get("unit", "")
            n = len(it)
            rh = min(0.62, h / n)
            if rh < 0.5:
                self.warn("overflow_pred", f"막대 목록 행 좁음({n}행/{h:.2f}in) — 항목을 줄이거나 영역을 키운다")
                rh = 0.5
            for j, (lab, val) in enumerate(it):
                yy = y + j * rh
                top = j == 0 and v.get("highlight_first", True)
                tx(s, x, yy, w - 1.0, 0.28, lab, 12, K["heading"] if top else K["text"], bold=top)
                tx(s, x + w - 1.0, yy, 1.0, 0.28,
                   f"{val:,.1f}{unit}" if isinstance(val, float) else f"{val:,}{unit}",
                   12, K["ornament"] if top else K["muted"], bold=True, align=PP_ALIGN.RIGHT)
                box(s, x, yy + 0.32, w, 0.11, K["surface2"])
                box(s, x, yy + 0.32, max(0.02, w * val / mx), 0.11, K["ornament"] if top else K["neutral"])
        elif kind == "stages":
            cols = v.get("cols", ["0단계", "1단계", "2단계", "3단계"])
            it = v["items"]
            rbox(s, x, y, w, h, K["surface3"], K["border"], radius=0.04)
            lw_ = 1.0
            cw = (w - lw_ - 0.4) / len(cols)
            for j, c in enumerate(cols):
                tx(s, x + 0.2 + lw_ + j * cw, y + 0.12, cw, 0.25, c, 9, K["muted"], align=PP_ALIGN.CENTER)
            rh = (h - 0.85) / len(it)
            for i, (name, stg, lab) in enumerate(it):
                yy = y + 0.45 + i * rh
                tx(s, x + 0.2, yy, lw_, 0.34, name, 12.5, K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
                for j in range(len(cols)):
                    fill = K["ornament"] if j < stg else (K["caution"] if j == stg else K["surface2"])
                    box(s, x + 0.2 + lw_ + j * cw + 0.03, yy + 0.06, cw - 0.06, 0.22, fill)
                tx(s, x + 0.2 + lw_, yy + 0.3, w - lw_ - 0.4, 0.24, lab, 9,
                   K["caution"] if stg >= 0 else K["muted"])
            lx = x + 0.2
            for col, lab in [(K["ornament"], "확보"), (K["caution"], "진행 중"), (K["surface2"], "착수 전")]:
                box(s, lx, y + h - 0.3, 0.2, 0.15, col)
                tx(s, lx + 0.25, y + h - 0.36, 0.9, 0.26, lab, 9, K["muted"])
                lx += 1.05
        elif kind in ("bullets", "text"):
            items = v.get("items") or v.get("bullets") or []
            size = v.get("size", 13)
            while size > 10.5 and sum(self.text_h(t, w - 0.26, size) + 6 / 72 for t in items) > h:
                size -= 0.5
            self.shrunk("시각 글머리", v.get("size", 13), size)
            self.bullets(s, x, y, w, items, size=size, gap=6)
        elif kind == "matrix":
            self.draw_matrix(s, v, x, y, w, h)
        elif kind == "timeline":
            self.draw_timeline(s, v, x, y, w, h)
        elif kind == "gantt":
            self.draw_gantt(s, v, x, y, w, h)
        elif kind in ("flow", "tiers", "tree", "exchange"):
            self.draw_diagram(s, dict(v, kind=kind), x, y, w, h)

    def draw_matrix(self, s, v, x, y, w, h):
        K, tx = self.K, self.tx
        cols = v["cols"]
        rows = v["rows"]
        legend = v.get("legend")
        lw_ = v.get("label_w", 1.75)
        gap = 0.07
        cw = (w - lw_ - gap * len(cols)) / len(cols)
        hh = 0.38
        for j, c in enumerate(cols):
            cx = x + lw_ + gap + j * (cw + gap)
            tx(s, cx, y, cw, 0.32, c, 12, K["heading"], bold=True, align=PP_ALIGN.CENTER)
            box(s, cx, y + 0.33, cw, 0.03, K["border_strong"])
        avail = h - hh - (0.36 if legend else 0)
        rh = min(v.get("row_max", 0.95), (avail - gap * (len(rows) - 1)) / len(rows))
        size = v.get("size") or (10.5 if rh >= 0.55 else 9.5)
        for i, row in enumerate(rows):
            label, cells = row[0], row[-1]
            sub = row[1] if len(row) == 3 else ""
            yy = y + hh + 0.05 + i * (rh + gap)
            tx(s, x, yy, lw_, rh if not sub else 0.34, label, 12.5, K["heading"], bold=True,
               anchor=MSO_ANCHOR.MIDDLE if not sub else MSO_ANCHOR.TOP)
            if sub:
                tx(s, x, yy + 0.32, lw_, rh - 0.32, sub, 9.5, K["muted"])
            for j, cell in enumerate(cells):
                st, t = (cell if isinstance(cell, list) else ["plain", cell])
                fill, line, fg, mark, bold = MSTYLE.get(st, MSTYLE["plain"])
                cx = x + lw_ + gap + j * (cw + gap)
                rbox(s, cx, yy, cw, rh, K[fill], K[line], lw=1.0 if bold else 0.75, radius=0.06)
                tx(s, cx + 0.08, yy, cw - 0.16, rh, mark + str(t), size, K[fg], bold=bold, anchor=MSO_ANCHOR.MIDDLE)
                if self.text_h(mark + str(t), cw - 0.16, size) > rh + 0.05:
                    self.warn("overflow_pred", f"매트릭스 칸 넘침: {label}/{cols[j]}")
        if legend:
            ly = y + hh + 0.05 + len(rows) * (rh + gap) + 0.02
            lx = x + lw_ + gap
            for st, lab in legend:
                fill, line, fg, mark, bold = MSTYLE.get(st, MSTYLE["plain"])
                rbox(s, lx, ly + 0.05, 0.28, 0.17, K[fill], K[line], radius=0.2)
                tx(s, lx + 0.36, ly, 1.5, 0.26, (mark + lab).strip(), 10, K["muted"])
                lx += 1.6

    def draw_timeline(self, s, v, x, y, w, h):
        K, tx = self.K, self.tx
        per = v["periods"]
        lanes = v["lanes"]
        lw_ = v.get("label_w", 2.35)
        gx = x + lw_ + 0.15
        gw = w - lw_ - 0.15
        pw = gw / len(per)
        for j, p in enumerate(per):
            tx(s, gx + j * pw, y, pw, 0.3, p, 12.5, K["heading"], bold=True, align=PP_ALIGN.CENTER)
            box(s, gx + j * pw + 0.04, y + 0.33, pw - 0.08, 0.03, K["border_strong"])
        shades = [str(c).lstrip("#") for c in v.get("shades", self.shades)]
        rh = min(1.1, (h - 0.5) / len(lanes) - 0.12)
        size = 11.5 if rh >= 0.8 else 10.5
        for i, (name, cells) in enumerate(lanes):
            yy = y + 0.5 + i * (rh + 0.12)
            box(s, x, yy + rh + 0.06, w, 0.008, K["border"])
            tx(s, x, yy, lw_, rh, name, 13, K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            for j, c in enumerate(cells):
                if not c:
                    continue
                bx = gx + j * pw + 0.05
                fill = _rgb(shades[min(j, len(shades) - 1)]) if len(cells) > 1 else K["ornament_soft"]
                dark = j >= 2 and len(cells) > 1
                b = s.shapes.add_shape(MSO_SHAPE.PENTAGON if j < len(cells) - 1 else MSO_SHAPE.ROUNDED_RECTANGLE,
                                       I(bx), I(yy + 0.08), I(pw - 0.1), I(rh - 0.16))
                b.fill.solid()
                b.fill.fore_color.rgb = fill
                b.line.fill.background()
                b.shadow.inherit = False
                tx(s, bx + 0.12, yy + 0.08, pw - 0.45, rh - 0.16, c, size,
                   K["on_accent"] if dark else K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
                if self.text_h(c, pw - 0.45, size) > rh - 0.1:
                    self.warn("overflow_pred", f"타임라인 칸 넘침: {name}/{per[j]}")

    def draw_gantt(self, s, v, x, y, w, h):
        K, tx = self.K, self.tx
        years = [str(a) for a in v["years"]]
        rows = v["rows"]
        lw_ = v.get("label_w", 3.0)
        gx = x + lw_ + 0.1
        gw = w - lw_ - 0.1
        yw = gw / len(years)
        for j, yr in enumerate(years):
            tx(s, gx + j * yw, y, yw, 0.28, yr, 10.5, K["heading"], bold=True, align=PP_ALIGN.CENTER)
            if j % 2 == 0:
                box(s, gx + j * yw, y + 0.3, yw, h - 0.3 - (0.3 if v.get("legend", True) else 0), K["surface3"])
        box(s, gx, y + 0.3, gw, 0.02, K["border_strong"])
        legend_h = 0.3 if v.get("legend", True) else 0
        rh = min(0.55, (h - 0.35 - legend_h) / len(rows))
        size = 11 if rh >= 0.42 else 9.5
        for i, (name, bars) in enumerate(rows):
            yy = y + 0.35 + i * rh
            tx(s, x, yy, lw_, rh, name, size, K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            box(s, x, yy + rh - 0.005, w, 0.006, K["border"])
            for bar in bars:
                a, b, kd = str(bar[0]), str(bar[1]), bar[2] if len(bar) > 2 else "build"
                lab = bar[3] if len(bar) > 3 else ""
                if a not in years or b not in years:
                    self.warn("overflow_pred", f"간트 연도 범위 밖: {name} {a}~{b}")
                    continue
                i0, i1 = years.index(a), years.index(b)
                bx, bw = gx + i0 * yw + 0.03, (i1 - i0 + 1) * yw - 0.06
                if kd == "build":
                    box(s, bx, yy + rh * 0.2, bw, rh * 0.6, K["ornament"])
                    fg = K["on_accent"]
                elif kd == "operate":
                    box(s, bx, yy + rh * 0.2, bw, rh * 0.6, K["ornament_soft"], K["ornament"], lw=0.75)
                    fg = K["ornament"]
                else:
                    box(s, bx, yy + rh * 0.2, bw, rh * 0.6, K["caution_soft"], K["caution_line"], lw=0.75, dash=True)
                    fg = K["caution"]
                if lab:
                    tx(s, bx + 0.04, yy, bw - 0.08, rh, lab, 9, fg, bold=True, anchor=MSO_ANCHOR.MIDDLE,
                       align=PP_ALIGN.CENTER)
        if legend_h:
            ly = y + h - 0.26
            lx = gx
            for kd, lab in [("build", "구축"), ("operate", "운영"), ("plan", "준비·검토")]:
                if kd == "build":
                    box(s, lx, ly + 0.05, 0.35, 0.15, K["ornament"])
                elif kd == "operate":
                    box(s, lx, ly + 0.05, 0.35, 0.15, K["ornament_soft"], K["ornament"])
                else:
                    box(s, lx, ly + 0.05, 0.35, 0.15, K["caution_soft"], K["caution_line"], dash=True)
                tx(s, lx + 0.42, ly, 1.2, 0.26, lab, 9.5, K["muted"])
                lx += 1.5

    def _side(self, s, side, x, y, w, h, default="accent"):
        """exchange의 좌우 상자 — [제목, 부제, [글머리], 색]. 색을 적지 않으면 `default`(웹과 같음)."""
        K, tx = self.K, self.tx
        t, sub, items, col = ([*list(side), "", "", [], None])[:4]
        fg, _bg = self.tone(col or default)
        self.card_box(s, x, y, w, h, fg, self.hot(col), radius=0.04)
        box(s, x, y, w, 0.07, fg)
        tx(s, x + 0.18, y + 0.2, w - 0.36, 0.4, t, 17, fg, bold=True)
        yy = y + 0.2 + self.text_h(t, w - 0.36, 17)
        if sub:
            tx(s, x + 0.18, yy, w - 0.36, 0.3, sub, 12, K["muted"])
            yy += self.text_h(sub, w - 0.36, 12) + 0.06
        if items:
            size = 13.0
            while size > 10.5 and yy + sum(self.text_h(i, w - 0.5, size) + 3 / 72 for i in items) > y + h - 0.1:
                size -= 0.5
            self.shrunk(f"교환 상자 글머리({t})", 13.0, size)
            self.bullets(s, x + 0.14, yy + 0.04, w - 0.28, items, size=size, gap=3)

    def _give(self, s, x, y, w, item, col, direction):
        """exchange의 주고받는 화살표 — [라벨, 설명]. 화살표 안에 라벨, 아래에 설명."""
        lab, desc = ([*list(item), "", ""])[:2]
        fg, bg = self.tone(col)
        shape = MSO_SHAPE.RIGHT_ARROW if direction > 0 else MSO_SHAPE.LEFT_ARROW
        ah = 0.62
        a = s.shapes.add_shape(shape, I(x), I(y), I(w), I(ah))
        a.fill.solid()
        a.fill.fore_color.rgb = bg
        a.line.color.rgb = fg
        a.line.width = Pt(1)
        a.shadow.inherit = False
        try:
            a.adjustments[0] = 0.62
            a.adjustments[1] = 0.42
        except Exception:
            pass
        pad = 0.45
        self.tx(s, x + (0.15 if direction > 0 else pad), y, w - pad - 0.15, ah, lab, 13, fg, bold=True,
                align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if desc:
            self.tx(s, x + 0.05, y + ah + 0.04, w - 0.1, 0.6, desc, 11, self.K["text"], align=PP_ALIGN.CENTER)

    def draw_exchange(self, s, v, x, y, w, h):
        """상호 보완 구조 — 좌우 두 주체가 화살표로 주고받고, 아래 progress 띠에서 단계별로 결합한다.
        left/right: [제목, 부제, [글머리 ≤3], 색] · to_right/to_left: [라벨, 설명]
        progress(선택): {cols: [단계…], lanes: [[이름, 시작칸, 끝칸, 색, 글자]], merge: [칸, 글자]}"""
        K, tx = self.K, self.tx
        pg = v.get("progress")
        top_h = h * 0.56 if pg else h
        sw = w * 0.31
        mw = w - 2 * sw
        mx = x + sw + 0.18
        mww = mw - 0.36
        xl, xr = self._xdef  # 색을 적지 않은 두 편 — 장식색·중립(원본 꼴 테마면 원본 차례, 웹과 같음)
        self._side(s, v["left"], x, y, sw, top_h, xl)
        self._side(s, v["right"], x + w - sw, y, sw, top_h, xr)
        lc = ([*list(v["left"]), "", "", [], None])[3] or xl
        rc = ([*list(v["right"]), "", "", [], None])[3] or xr
        if v.get("to_right"):
            self._give(s, mx, y + top_h * 0.12, mww, v["to_right"], lc, +1)
        if v.get("to_left"):
            self._give(s, mx, y + top_h * 0.56, mww, v["to_left"], rc, -1)
        if not pg:
            return
        y2 = y + top_h + 0.25
        h2 = h - top_h - 0.25
        cols = pg["cols"]
        lanes = pg.get("lanes", [])
        merge = pg.get("merge")
        lw_ = 1.7
        cw_ = (w - lw_) / len(cols)
        hh = 0.3
        for k, c in enumerate(cols):
            tx(s, x + lw_ + k * cw_, y2, cw_, hh, c, 11.5, K["muted"], bold=True, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
            if k:
                box(s, x + lw_ + k * cw_, y2 + hh, 0.012, h2 - hh, K["border"])
        box(s, x, y2 + hh, w, 0.012, K["border_strong"])
        n = max(1, len(lanes))
        lh = (h2 - hh - 0.1) / n
        for i, ln in enumerate(lanes):
            name, a0, a1, col, txt = ([*list(ln), "", 0, 0, None, ""])[:5]
            fg, bg = self.tone(col or "accent")
            ly = y2 + hh + 0.08 + i * lh
            tx(s, x, ly, lw_ - 0.1, lh - 0.08, name, 12.5, fg, bold=True, anchor=MSO_ANCHOR.MIDDLE)
            bx = x + lw_ + a0 * cw_ + 0.06
            bw_ = (a1 - a0 + 1) * cw_ - 0.12
            rbox(s, bx, ly + 0.04, bw_, lh - 0.16, bg, fg, radius=0.3)
            tx(s, bx + 0.1, ly + 0.04, bw_ - 0.2, lh - 0.16, txt, 12, K["heading"], align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
        if merge:
            c0, txt = merge[0], merge[1]
            bx = x + lw_ + c0 * cw_ + 0.06
            bw_ = (len(cols) - c0) * cw_ - 0.12
            by = y2 + hh + 0.12
            bh_ = h2 - hh - 0.2
            rbox(s, bx, by, bw_, bh_, K["ornament"], None, radius=0.12)
            tx(s, bx + 0.12, by, bw_ - 0.24, bh_, txt, 13, K["on_accent"], bold=True, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)

    def draw_diagram(self, s, v, x, y, w, h):
        K, tx = self.K, self.tx
        kind = v["kind"]
        if kind == "flow":
            st = v["steps"]
            n = len(st)
            gap = 0.32
            bw = (w - gap * (n - 1)) / n

            def need(sz):  # 글자 크기: 영역에 들어가는 가장 큰 크기(본문 13 → 10.5)
                hh = 0
                for row in st:
                    t, b = ([*list(row), ""])[:2]
                    items = b if isinstance(b, list) else ([b] if b else [])
                    hh = max(hh, self.text_h(t, bw - 0.24, sz + 1.5)
                             + sum(self.text_h(i, bw - 0.46, sz) + 3 / 72 for i in items) + 0.45)
                return hh
            bs = 13.0
            while bs > 10.5 and need(bs) > h:
                bs -= 0.5
            self.shrunk("흐름 본문", 13.0, bs)
            bh = min(h, max(need(bs), min(h, 1.8)))
            yy = y + (h - bh) / 2
            for k, row in enumerate(st):
                t, b = ([*list(row), ""])[:2]
                name = row[2] if len(row) > 2 else None
                fg, _bg = self.tone(name, 0)
                bx = x + k * (bw + gap)
                self.card_box(s, bx, yy, bw, bh, fg, self.hot(name))
                box(s, bx, yy, bw, 0.06, fg)
                tx(s, bx + 0.12, yy + 0.16, bw - 0.24, 0.6, t, bs + 1.5, K["heading"], bold=True)
                th_ = self.text_h(t, bw - 0.24, bs + 1.5)
                if b:
                    if isinstance(b, list):
                        self.bullets(s, bx + 0.1, yy + 0.24 + th_, bw - 0.2, b, size=bs, gap=3)
                    else:
                        tx(s, bx + 0.12, yy + 0.24 + th_, bw - 0.24, bh - th_ - 0.3, b, bs, K["text"])
                if k < n - 1:
                    ax = bx + bw + 0.03
                    a = s.shapes.add_shape(MSO_SHAPE.CHEVRON, I(ax + 0.03), I(yy + bh / 2 - 0.16),
                                           I(gap - 0.12), I(0.32))
                    a.fill.solid()
                    a.fill.fore_color.rgb = K["ornament"]
                    a.line.fill.background()
                    a.shadow.inherit = False
        elif kind == "exchange":
            self.draw_exchange(s, v, x, y, w, h)
        elif kind == "tiers":
            ly = v["layers"]
            n = len(ly)
            gap = 0.1
            bh = (h - gap * (n - 1)) / n
            lw_ = v.get("label_w", 2.6)
            for k, row in enumerate(ly):
                lab, body = ([*list(row), ""])[:2]
                fg, bg = self.tone(row[2] if len(row) > 2 else None, k)
                yy = y + k * (bh + gap)
                box(s, x, yy, lw_, bh, fg)
                tx(s, x + 0.12, yy, lw_ - 0.24, bh, lab, 13, K["on_accent"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
                box(s, x + lw_, yy, w - lw_, bh, bg)
                items = body if isinstance(body, list) else [body]
                if isinstance(body, list):
                    bh_ = sum(self.text_h(t, w - lw_ - 0.5, 11.5) for t in items)
                    self.bullets(s, x + lw_ + 0.2, yy + max(0.05, (bh - bh_) / 2), w - lw_ - 0.35, items,
                                 size=11.5, gap=2)
                else:
                    tx(s, x + lw_ + 0.2, yy, w - lw_ - 0.35, bh, body, 12, K["text"], anchor=MSO_ANCHOR.MIDDLE)
        elif kind == "tree":
            self._tree(s, v, x, y, w, h)

    def _tree(self, s, v, x, y, w, h):
        K, tx = self.K, self.tx
        root = v["root"]
        lv = v["level"]
        ch_ = v.get("children", [])
        band = v.get("band")
        n = len(lv)
        gap = 0.22
        pw = (w - gap * (n - 1)) / n
        rh_ = 0.9
        rw = min(w, max(6.0, w - 3.2))
        rx = x + (w - rw) / 2
        rbox(s, rx, y, rw, rh_, K["ornament"], radius=0.08)
        r = [*list(root), "", "", ""]
        tx(s, rx, y + 0.06, rw, 0.26, r[0], 10.5, K["ornament_soft"], bold=True, align=PP_ALIGN.CENTER)
        tx(s, rx, y + 0.3, rw, 0.34, r[1], 16, K["on_accent"], bold=True, align=PP_ALIGN.CENTER)
        if r[2]:
            tx(s, rx, y + 0.62, rw, 0.25, r[2], 10, K["ornament_soft"], align=PP_ALIGN.CENTER)
        band_h = 0.5 if band else 0
        has_ch = bool(ch_)
        py = y + rh_ + 0.4
        ph = 0.9 if has_ch else h - rh_ - 0.4 - band_h - (0.15 if band else 0)
        if has_ch:
            # 하위 상자에 보조 설명이 있으면 0.8in를 먼저 확보하고 목적 상자를 줄인다(최소 0.66in)
            need = 0.8 if any(len(r_) > 2 and r_[2] for r_ in ch_) else 0.45
            room = h - rh_ - 0.4 - 0.4 - band_h - (0.15 if band else 0)
            ph = max(0.66, min(0.9, room - need))
        pc = []
        for k, row in enumerate(lv):
            tag, name = ([*list(row), ""])[:2]
            bx = x + k * (pw + gap)
            pc.append(bx)
            rbox(s, bx, py, pw, ph, K["surface2"], K["border_strong"], radius=0.06)
            tx(s, bx, py + 0.08, pw, 0.26, tag, 10.5, K["ornament"], bold=True, align=PP_ALIGN.CENTER)
            tx(s, bx + 0.08, py + 0.34, pw - 0.16, ph - 0.38, name, 12, K["heading"], bold=True,
               align=PP_ALIGN.CENTER)
            self.arrow(s, rx + rw * (k + 0.5) / n, y + rh_, bx + pw / 2, py, K["border_strong"])
        if has_ch:
            sy = py + ph + 0.4
            sh_ = h - (sy - y) - band_h - (0.15 if band else 0)
            groups: dict[int, list] = {}
            for row in ch_:
                groups.setdefault(int(row[0]), []).append(row[1:])
            for p, items in groups.items():
                m = len(items)
                x0 = pc[p - 1]
                sw = (pw - 0.1 * (m - 1)) / m
                for j, it in enumerate(items):
                    t, sub = ([*list(it), ""])[:2]
                    bx = x0 + j * (sw + 0.1)
                    rbox(s, bx, sy, sw, sh_, K["on_accent"], K["ornament"], lw=1.0, radius=0.06)
                    tx(s, bx + 0.05, sy + 0.08, sw - 0.1, 0.3, t, 12, K["ornament"], bold=True, align=PP_ALIGN.CENTER)
                    if sub:
                        if sh_ < 0.72 or self.n_lines(sub, sw - 0.17, 10) * 0.2 > sh_ - 0.45:
                            self.warn("overflow_pred", f"트리 하위 상자 보조 설명 넘침: {t}")
                        tx(s, bx + 0.06, sy + 0.4, sw - 0.12, sh_ - 0.45, sub, 10, K["muted"], align=PP_ALIGN.CENTER)
                    self.arrow(s, x0 + pw / 2, py + ph, bx + sw / 2, sy, K["ornament"])
        if band:
            by = y + h - band_h
            rbox(s, x, by, w, band_h, K["ornament_soft"], K["ornament"], lw=1.0, radius=0.2, dash=True)
            tx(s, x, by, w, band_h, f"**{band[0]}**  —  {band[1]}", 12.5, K["heading"], align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)

    # ════════════════════════════ 슬라이드 골격 ════════════════════════════

    def new(self, bg=None):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.n += 1
        box(s, 0, 0, self.W, self.H, bg or self.K["bg"])
        return s

    def base(self, sp):
        K, tx, ML, CW = self.K, self.tx, self.ML, self.CW
        s = self.new()
        if sp.get("mark"):
            self.chap_start[sp["mark"]] = self.n
        chap = sp.get("chap", "")
        pw = len(chap) * 10 / 72 * 0.95 + 0.36
        rbox(s, ML, 0.4, pw, 0.3, K["ornament_soft"], radius=0.5)
        tx(s, ML, 0.4, pw, 0.3, chap, 10, K["ornament"], bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        bw = len(sp["badge"]) * 10 / 72 + 0.4 if sp.get("badge") else 0
        if sp.get("item"):
            # 항 제목 표시: 절 경로(작게·흐리게) + 항 제목(크게·진하게)을 한 줄에
            cw_ = CW - pw - 0.15 - (bw + 0.2 if bw else 0)
            tb = s.shapes.add_textbox(I(ML + pw + 0.15), I(0.36), I(cw_), I(0.38))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = Pt(1.5)
            tf.margin_top = tf.margin_bottom = Pt(0)
            p_ = tf.paragraphs[0]
            for txt, sz, col in ((f"{sp.get('crumb', '')}{_CRUMB_SEP}" if sp.get("crumb") else "", 10, K["muted"]),
                                 (sp["item"], 13, K["ornament"])):
                if not txt:
                    continue
                r = p_.add_run()
                r.text = txt
                r.font.size = Pt(sz)
                r.font.name = self.FONT
                r.font.bold = True
                r.font.color.rgb = col
            if self.n_lines(f"{sp.get('crumb', '')}{_CRUMB_SEP}{sp['item']}", cw_ - 0.05, 12) > 1:
                self.warn("overflow_pred", f"항 제목 줄 넘침 [{sp.get('id')}] {sp['item']}")
        else:
            tx(s, ML + pw + 0.15, 0.4, 8.0, 0.3, sp.get("crumb", ""), 10, K["muted"], bold=True,
               anchor=MSO_ANCHOR.MIDDLE)
        if sp.get("badge"):
            rbox(s, ML + CW - bw, 0.4, bw, 0.3, K["caution_soft"], K["caution_line"], radius=0.5)
            tx(s, ML + CW - bw, 0.4, bw, 0.3, sp["badge"], 10, K["caution"], bold=True, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
        box(s, ML, self.RULE, CW, 0.012, K["border"])
        box(s, ML, self.RULE - 0.015, 0.45, 0.04, K["ornament"])
        hl = sp["headline"]
        # 헤드라인 크기 — 한 줄에 안 들면 한 번만(headline_tight) 줄이고, 그래도 두 줄이면 경고(더 줄이지 않음)
        hs = self.HS if self.n_lines(hl, CW, self.HS) <= 1 else self.HS_TIGHT
        if self.n_lines(hl, CW, hs) > 1:
            self.warn("overflow_pred", f"헤드라인 두 줄 [{sp.get('id')}] {hl}")
        tx(s, ML, self.HL_TOP, CW, 0.85, hl, hs, K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE, ls=1.08)
        box(s, ML, self.FOOT, CW, 0.012, K["border"])
        if sp.get("refs"):  # 대표 참조(수치 중심 장) — show_source와 상관없이 찍는다
            rf = sp["refs"] if isinstance(sp["refs"], str) else " · ".join(sp["refs"])
            line = rf if rf.startswith("예시") else f"자료  {rf}"  # 가정값 예시 장은 「예시 계산 …」 그대로
            tx(s, ML, 6.98, 8.3, 0.3, line, 9, K["muted"], anchor=MSO_ANCHOR.MIDDLE)
            if self.n_lines(line, 8.3, 9) > 1:
                self.warn("overflow_pred", f"자료 줄 넘침 [{sp.get('id')}] {rf}")
        elif sp.get("source") and self.show_source:
            tx(s, ML, 6.98, 9.5, 0.3, f"출처  {sp.get('source', '')}", 9, K["muted"], anchor=MSO_ANCHOR.MIDDLE)
        tx(s, ML + CW - 3.2, 6.98, 3.2, 0.3, f"{self.label} · {self.version}   {self.n}", 9, K["muted"],
           align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        return s

    def body_area(self, s, sp):
        """시사점 띠를 그리고 본문 영역의 아래 끝을 돌려준다."""
        if sp.get("takeaway"):
            em = sp.get("emphasis") or {}
            return self.takeaway(s, sp["takeaway"], tone=em.get("tone") if em.get("takeaway") else None) - 0.22
        return self.BOT

    # ════════════════════════════ 유형 ════════════════════════════

    def T1(self, sp):
        ML, CW, TOP = self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        side = sp.get("side")
        bw = 6.9 if side else CW
        y = TOP
        em = sp.get("emphasis")
        if sp.get("lead"):
            self.lead(s, ML, y, bw, 0.5, sp["lead"], 16, em)
            y += self.lead_h(sp["lead"], bw, 16, em) + 0.2
        items = sp.get("bullets", [])
        size = 16
        while size > 13 and sum(self.text_h(t, bw - 0.26, size) + 12 / 72 for t in items) > bot - y:
            size -= 0.5
        self.shrunk("T1 글머리", 16, size)
        self.bullets(s, ML, y, bw, items, size=size, gap=12, em=em)
        if side:
            self.draw_visual(s, side, ML + 7.5, TOP, CW - 7.5, bot - TOP)

    def T2(self, sp):
        ML, CW, TOP = self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        items = sp.get("bullets", [])
        lw = sp.get("left_w", 5.7)
        size = 15
        while size > 12.5 and sum(self.text_h(t, lw - 0.26, size) + 10 / 72 for t in items) > bot - TOP:
            size -= 0.5
        self.shrunk("T2 글머리", 15, size)
        self.bullets(s, ML, TOP, lw, items, size=size, gap=10, em=sp.get("emphasis"))
        vis = sp.get("visuals") or []
        x0 = ML + lw + 0.45
        w0 = CW - lw - 0.45
        tot = bot - TOP + 0.05
        ratios = sp.get("ratios") or [1] * len(vis)
        y = TOP - 0.05
        for v, r in zip(vis, ratios, strict=False):  # 원본처럼 짧은 쪽에 맞춘다
            hh = tot * r / sum(ratios) - (0.15 if len(vis) > 1 else 0)
            self.draw_visual(s, v, x0, y, w0, hh)
            y += hh + 0.15

    def T3(self, sp):
        K, ML, CW, TOP = self.K, self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        cards = sp["cards"]
        n = len(cards)
        gap = 0.3
        cw = (CW - gap * (n - 1)) / n
        vis = sp.get("visuals") or []
        chh = 1.55 if vis else min(2.6, bot - TOP)
        vsz = 34 if all(self.n_lines(str(r[1]), cw - 0.44, 34) <= 1 for r in cards) else 24
        em = sp.get("emphasis") or {}
        for k, row in enumerate(cards):
            lab, val, sub = ([*list(row), "", "", ""])[:3]
            hit = em.get("card") == k + 1
            name = em["tone"] if hit and em.get("tone") else (row[3] if len(row) > 3 else None)
            fg, _ = self.tone(name, k, self._card_seq)
            x = ML + k * (cw + gap)
            # 강조 칸이면 회색 뜻이어도 굵은 테두리(흑백 단서, V-58)
            self.card_box(s, x, TOP, cw, chh, fg, self.hot(name) or hit)
            box(s, x, TOP, cw, 0.06, fg)
            self.tx(s, x + 0.22, TOP + 0.14, cw - 0.44, 0.3, lab, 12, K["muted"], bold=True)
            self.tx(s, x + 0.22, TOP + 0.42, cw - 0.44, 0.65, str(val), vsz, fg, bold=True)
            self.tx(s, x + 0.22, TOP + 1.06, cw - 0.44, chh - 1.1, sub, 11, K["text"])
        if vis:
            y = TOP + chh + 0.25
            hh = bot - y
            ratios = sp.get("ratios") or [1] * len(vis)
            x = ML
            for v, r in zip(vis, ratios, strict=False):
                ww = (CW - 0.4 * (len(vis) - 1)) * r / sum(ratios)
                self.draw_visual(s, v, x, y, ww, hh)
                x += ww + 0.4

    def T4(self, sp):
        ML, CW, TOP = self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        t = sp["table"]
        em = sp.get("emphasis")
        y = TOP
        if sp.get("lead"):
            self.lead(s, ML, y, CW, 0.4, sp["lead"], 14, em)
            y += self.lead_h(sp["lead"], CW, 14, em) + 0.12
        self.draw_visual(s, dict(t, kind="table", fill=True, size=t.get("size", 14), _em=em), ML, y, CW, bot - y)

    def T5(self, sp):
        ML, CW, TOP = self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        dg = sp["diagram"]
        self.draw_diagram(s, dg, ML, TOP - 0.05, CW, bot - TOP + 0.05 - (0.3 if dg.get("note") else 0))
        if dg.get("note"):
            self.tx(s, ML, bot - 0.26, CW, 0.26, f"※ {dg['note']}", 11, self.K["muted"])

    def T6(self, sp):
        s = self.base(sp)
        bot = self.body_area(s, sp)
        self.draw_matrix(s, sp["matrix"], self.ML, self.TOP, self.CW, bot - self.TOP)

    def T7(self, sp):
        ML, CW, TOP = self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        note = sp.get("note")
        hh = bot - TOP - (0.35 if note else 0)
        if "gantt" in sp:
            self.draw_gantt(s, sp["gantt"], ML, TOP, CW, hh)
        else:
            self.draw_timeline(s, sp["timeline"], ML, TOP, CW, hh)
        if note:
            self.tx(s, ML, bot - 0.3, CW, 0.3, f"※ {note}", 11.5, self.K["muted"])

    def T8(self, sp):
        ML, CW, TOP = self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        items = sp.get("bullets") or []
        cw = sp.get("chart_w", 6.6 if items else CW)
        self.draw_visual(s, dict(sp["chart"]), ML, TOP - 0.05, cw, bot - TOP + 0.05)
        if items:
            size = 14
            while size > 12 and sum(self.text_h(t, CW - cw - 0.4 - 0.26, size) + 9 / 72 for t in items) > bot - TOP:
                size -= 0.5
            self.shrunk("T8 글머리", 14, size)
            self.bullets(s, ML + cw + 0.4, TOP, CW - cw - 0.4, items, size=size, gap=9, em=sp.get("emphasis"))

    def T9(self, sp):
        K, tx, ML, CW, TOP = self.K, self.tx, self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        cards = sp["cards"]
        n = len(cards)
        gap = 0.3
        cw = (CW - gap * (n - 1)) / n
        ch = bot - TOP - (0.3 if sp.get("note") else 0)
        for k, c in enumerate(cards):
            x = ML + k * (cw + gap)
            fg, _ = self.tone(c.get("tone"), 0)
            self.card_box(s, x, TOP, cw, ch, fg, self.hot(c.get("tone")), radius=0.04)
            box(s, x, TOP, 0.06, ch, fg)
            tx(s, x + 0.25, TOP + 0.14, cw - 0.4, 0.34, c["title"], 14, K["heading"], bold=True)
            yy = TOP + 0.14 + self.text_h(c["title"], cw - 0.4, 14) + 0.12
            if c.get("sub"):
                tx(s, x + 0.25, yy - 0.05, cw - 0.4, 0.3, c["sub"], 10.5, K["muted"])
                yy += 0.3
            if c.get("items"):
                it = c["items"]
                rowh = min(0.8, (TOP + ch - yy - 0.1) / len(it))
                mx = c.get("max") or max(v for _, v in it) * 1.0
                mx = max(mx, 100) if c.get("unit", "%") == "%" else mx
                for j, (lab, val) in enumerate(it):
                    y = yy + j * rowh
                    top = j == 0
                    tx(s, x + 0.25, y, cw - 1.3, 0.3, lab, 12.5, K["heading"] if top else K["text"], bold=top)
                    vt = (f"{val:.1f}{c.get('unit', '%')}" if isinstance(val, float)
                          else f"{val:,}{c.get('unit', '%')}")
                    tx(s, x + cw - 1.1, y, 0.9, 0.3, vt, 12.5, fg if top else K["muted"], bold=True,
                       align=PP_ALIGN.RIGHT)
                    box(s, x + 0.25, y + 0.36, cw - 0.5, 0.11, K["surface2"])
                    box(s, x + 0.25, y + 0.36, max(0.02, (cw - 0.5) * val / mx), 0.11,
                        fg if top else K["neutral"])
            elif c.get("bullets"):
                items = c["bullets"]
                size = 13
                while size > 10.5 and sum(self.text_h(t, cw - 0.5 - 0.26, size) + 6 / 72
                                          for t in items) > TOP + ch - yy - 0.1:
                    size -= 0.5
                self.shrunk(f"T9 카드 글머리({c['title']})", 13, size)
                self.bullets(s, x + 0.22, yy, cw - 0.4, items, size=size, gap=6)
        if sp.get("note"):
            tx(s, ML, TOP + ch + 0.05, CW, 0.26, sp["note"], 9.5, K["muted"], align=PP_ALIGN.RIGHT)

    def T10(self, sp):
        K, tx, ML, CW, TOP, BOT = self.K, self.tx, self.ML, self.CW, self.TOP, self.BOT
        s = self.base(sp)
        lw_ = 6.55
        tx(s, ML, TOP - 0.05, lw_, 0.3, "핵심 메시지", 12, K["muted"], bold=True, tracking=60)
        msgs = sp["messages"]
        y = TOP + 0.3
        h = min(1.35, (BOT - TOP - 0.3 - 0.18 * (len(msgs) - 1)) / len(msgs))
        for k, m in enumerate(msgs, 1):
            rbox(s, ML, y, lw_, h, K["on_accent"], K["border"], radius=0.05)
            c = s.shapes.add_shape(MSO_SHAPE.OVAL, I(ML + 0.22), I(y + 0.2), I(0.46), I(0.46))
            c.fill.solid()
            c.fill.fore_color.rgb = K["ornament"]
            c.line.fill.background()
            tx(s, ML + 0.22, y + 0.2, 0.46, 0.46, str(k), 15, K["on_accent"], bold=True, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
            tx(s, ML + 0.85, y + 0.12, lw_ - 1.0, 0.34, m["title"], 15, K["heading"], bold=True)
            tx(s, ML + 0.85, y + 0.46, lw_ - 1.0, h - 0.7, m["body"], 12, K["text"])
            tx(s, ML + 0.85, y + h - 0.32, lw_ - 1.0, 0.25, m.get("ref", ""), 9.5, K["ornament"], bold=True)
            y += h + 0.18
        x0 = ML + lw_ + 0.45
        w0 = CW - lw_ - 0.45
        tx(s, x0, TOP - 0.05, w0, 0.3, "절 구성", 12, K["muted"], bold=True, tracking=60)
        rows = sp["sections"]
        rh = min(0.46, (BOT - TOP - 0.35) / len(rows))
        for i, row in enumerate(rows):
            sid, name, rng = ([*list(row), "", "", ""])[:3]
            yy = TOP + 0.35 + i * rh
            box(s, x0, yy + rh - 0.01, w0, 0.008, K["border"])
            tx(s, x0, yy, 0.75, rh, sid, 12, K["ornament"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            tx(s, x0 + 0.75, yy, w0 - 1.8, rh, name, 12.5, K["heading"], anchor=MSO_ANCHOR.MIDDLE)
            tx(s, x0 + w0 - 1.05, yy, 1.05, rh, rng, 10, K["muted"], align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    def T11(self, sp):
        """그림 한 장 — 헤드라인 + 본문 영역 전체 도판(SVG·PNG) + 시사점 띠(선택)."""
        K, ML, CW, TOP = self.K, self.ML, self.CW, self.TOP
        s = self.base(sp)
        bot = self.body_area(s, sp)
        im = sp["image"]
        y = TOP - 0.1
        if sp.get("lead"):
            self.lead(s, ML, y, CW, 0.4, sp["lead"], 14, sp.get("emphasis"))
            y += self.lead_h(sp["lead"], CW, 14, sp.get("emphasis")) + 0.08
        cap = im.get("caption")
        hh = bot - y - (0.3 if cap else 0)
        self.picture(s, im["src"], ML, y, CW, hh)
        if cap:
            self.tx(s, ML, bot - 0.26, CW, 0.26, cap, 11, K["muted"], align=PP_ALIGN.CENTER)

    # ── 구조 슬라이드: 표지·목차·장 간지 ──

    def dark(self):
        CV = self.CV
        s = self.new(CV["bg"])
        g = box(s, 0, 0, self.W, self.H, CV["bg"])
        g.fill.gradient()
        g.fill.gradient_angle = 60
        st = g.fill.gradient_stops
        st[0].color.rgb = CV["bg2"]
        st[0].position = 0
        st[1].color.rgb = CV["bg"]
        st[1].position = 1
        return s

    def dark_footer(self, s, text=""):
        CV, ML, CW = self.CV, self.ML, self.CW
        box(s, ML, 7.0, CW, 0.012, CV["line"])
        self.tx(s, ML, 7.06, 9.0, 0.28, text or f"{self.ir_title} · {self.label} · {self.version}", 8.5,
                CV["muted"], anchor=MSO_ANCHOR.MIDDLE)
        self.tx(s, ML + CW - 1.2, 7.06, 1.2, 0.28, str(self.n), 9, CV["muted"], align=PP_ALIGN.RIGHT,
                anchor=MSO_ANCHOR.MIDDLE)

    def pill(self, s, text, x, y, fg, bg, size=9.5):
        w = len(text) * size / 72 * 0.95 + 0.4
        rbox(s, x, y, w, 0.3, bg, radius=0.5)
        self.tx(s, x, y, w, 0.3, text, size, fg, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        return x + w

    def COVER(self, sp):
        CV, tx, ML, CW = self.CV, self.tx, self.ML, self.CW
        t = self.t
        s = self.dark()
        cv = self.cover

        def curve(fn, color, width):
            pts = [(7.3 + 5.6 * i / 60, fn(i / 60)) for i in range(61)]
            ff = s.shapes.build_freeform(I(pts[0][0]), I(pts[0][1]))
            ff.add_line_segments([(I(a), I(b)) for a, b in pts[1:]], close=False)
            shp = ff.convert_to_shape()
            shp.fill.background()
            shp.line.color.rgb = color
            shp.line.width = Pt(width)
        img = sp.get("image", cv.get("image"))
        if img:  # 표지 도판(오른쪽) — 곡선 모티프 대신
            self.picture(s, img, 6.6, 0.85, 6.35, 5.0)
        else:
            curve(lambda u: 5.6 - 3.6 / (1 + math.exp(-10 * (u - 0.55))), CV["highlight"], 2.2)
            curve(lambda u: 5.6 - 2.2 * math.exp(-((u - 0.62) / 0.2) ** 2), CV["accent"], 1.5)
            box(s, 7.3, 5.62, 5.6, 0.01, CV["line"])
            for k, lab in enumerate(cv.get("motif_labels", [])[:4]):
                tx(s, 7.3 + 1.4 * k, 5.72, 1.4, 0.25, lab, 8, CV["muted"], align=PP_ALIGN.CENTER)
        logo = sp.get("logo", cv.get("logo"))
        if logo:  # 기관 시그니처(원본 이미지) — 왼쪽 아래
            self.picture(s, logo, ML, 4.55, 2.6, 0.9, align="left")
        x = self.pill(s, self.label, ML, 0.45, CV["highlight"], CV["card"])
        self.pill(s, f"기준 {self.version} · {self.date}", x + 0.12, 0.45, CV["muted"], CV["card"])
        tx(s, ML, 1.55, 6.8, 0.35, sp.get("kicker", cv.get("kicker", "")), t.pt("deck.cover.size.kicker"),
           CV["highlight"], bold=True, tracking=220)
        title_size = t.pt("deck.cover.size.title")
        tx(s, ML, 2.0, 7.0, 0.9, sp.get("title1", cv.get("title1", self.ir_title)), title_size, CV["text"],
           bold=True)
        tx(s, ML, 2.85, 7.0, 0.9, sp.get("title2", cv.get("title2", "")), title_size, CV["accent"], bold=True)
        tx(s, ML, 3.85, 6.8, 0.45, sp.get("subtitle", ""), t.pt("deck.cover.size.subtitle"), CV["muted"])
        box(s, ML, 5.98, CW, 0.012, CV["line"])
        stats = sp.get("stats", [])
        for k, (lab, val) in enumerate(stats):
            bx = ML + 1.75 * k
            last = k == len(stats) - 1  # 마지막 칸은 오른쪽이 비어 있어 넓게 쓴다(복합 값)
            tx(s, bx, 6.08, 2.9 if last else 1.6, 0.22, lab, 8, CV["muted"], bold=True, tracking=60)
            tx(s, bx, 6.3, 2.6 if last else 1.5, 0.5, str(val), 24, CV["text"], bold=True)
        tx(s, 8.5, 6.45, 4.03, 0.3, self.ir_org, 9, CV["muted"], align=PP_ALIGN.RIGHT)
        tx(s, ML, 7.08, CW, 0.28, sp.get("colophon", ""), 8, CV["muted"])

    def DIV(self, sp):
        CV, tx, ML, CW = self.CV, self.tx, self.ML, self.CW
        s = self.dark()
        self.chap_start[sp["no"]] = self.n
        tx(s, ML, 1.05, 6.0, 0.35, f"제{sp['no']}장  ·  CHAPTER {sp['no']:02d}", 12, CV["highlight"], bold=True,
           tracking=200)
        tx(s, ML, 1.45, 11.5, 1.0, sp["name"], 46, CV["text"], bold=True)
        secs = sp["sections"]
        cols = 2 if len(secs) > 5 else 1
        cw = (CW - 0.3 * (cols - 1)) / cols
        per = -(-len(secs) // cols)
        ch = min(0.62, (6.6 - 2.9) / per - 0.1)
        for k, row in enumerate(secs):
            sid, st = row[0], row[1]
            c, r = divmod(k, per)
            bx, by = ML + c * (cw + 0.3), 2.9 + r * (ch + 0.1)
            rbox(s, bx, by, cw, ch, CV["card"], CV["line"], radius=0.12)
            box(s, bx, by + 0.08, 0.04, ch - 0.16, CV["accent"])
            tx(s, bx + 0.22, by, 0.9, ch, sid, 10, CV["highlight"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            tx(s, bx + 1.0, by, cw - 1.1, ch, st, 13, CV["text"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
        self.dark_footer(s)

    def TOC(self, sp):
        """목차 — 장별 시작 쪽은 조립 후 채운다(§P1§ 자리표시)."""
        K, tx, ML, CW, TOP, BOT = self.K, self.tx, self.ML, self.CW, self.TOP, self.BOT
        s = self.new()
        box(s, ML, self.RULE, CW, 0.012, K["border"])
        box(s, ML, self.RULE - 0.015, 0.45, 0.04, K["ornament"])
        tx(s, ML, self.HL_TOP, CW, 0.8, sp.get("headline") or "목차", self.HS, K["heading"], bold=True,
           anchor=MSO_ANCHOR.MIDDLE)
        items = sp["items"]
        rh = min(0.7, (BOT - TOP) / len(items))
        for i, row in enumerate(items):
            no, name, desc = ([*list(row), "", "", ""])[:3]
            y = TOP + i * rh
            box(s, ML, y + rh - 0.01, CW, 0.008, K["border"])
            tx(s, ML, y, 1.1, rh, f"제{no}장" if str(no).isdigit() else str(no), 14, K["ornament"], bold=True,
               anchor=MSO_ANCHOR.MIDDLE)
            tx(s, ML + 1.2, y, 3.6, rh, name, 16, K["heading"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            tx(s, ML + 4.9, y, 5.9, rh, desc, 12, K["muted"], anchor=MSO_ANCHOR.MIDDLE)
            tx(s, ML + CW - 0.9, y, 0.9, rh, f"§P{no}§", 13, K["muted"], bold=True, align=PP_ALIGN.RIGHT,
               anchor=MSO_ANCHOR.MIDDLE)
        box(s, ML, self.FOOT, CW, 0.012, K["border"])
        tx(s, ML + CW - 3.2, 6.98, 3.2, 0.3, f"{self.label} · {self.version}   {self.n}", 9, K["muted"],
           align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    # ════════════════════════════ 조립 ════════════════════════════

    def _finish_slide(self, sl, sp):
        """장 공통 꼬리 — `notes` → 발표자 노트, `hidden: true` → 슬라이드 쇼·인쇄에서 숨김."""
        notes = sp.get("notes")
        if notes:
            if isinstance(notes, (list, tuple)):
                notes = "\n".join(str(x) for x in notes)
            sl.notes_slide.notes_text_frame.text = str(notes).replace("**", "")
        if sp.get("hidden"):
            sl._element.set("show", "0")

    def _fill_placeholders(self):
        for sl in self.prs.slides:
            for sh in sl.shapes:
                if sh.has_text_frame and "§P" in sh.text_frame.text:
                    for p in sh.text_frame.paragraphs:
                        for r in p.runs:
                            m = re.search(r"§P([^§]+)§", r.text)
                            if m:
                                key = int(m.group(1)) if m.group(1).isdigit() else m.group(1)
                                r.text = str(self.chap_start.get(key, ""))

    def _capacity(self, slide: dict) -> None:
        """용량 상한(spec.check_limits) — 넘으면 capacity 경고(장을 나누라는 뜻, 자르지 않는다)."""
        try:
            spec = SlideSpec(**{k: v for k, v in slide.items() if k in COMMON_FIELDS},
                             body=slide.get("body") or {})
        except Exception as e:
            first = " ".join(str(e).split())[:160]
            self.warn("capacity", f"용량 검사 못 함 — 설계 모양 검증 실패, 상한 넘음을 확인하지 못했다: {first}")
            return
        for msg in check_limits(spec):
            self.warn("capacity", msg)

    def _user_slide(self, api: Any, slide: dict, opts: dict) -> None:
        """사용자 장 유형(설정 slide_types, v1.12-h6) — `legacy_api.LegacyAPI`로 원본처럼 `TYPES[type](d, sp)`."""
        ut = slide.get("user_type") or {}
        self.sid = str(slide.get("id", ""))
        if api is None or not api.is_user(str(slide.get("type"))):
            raise DeckBuildError(f"생성 실패 [{self.sid}] 사용자 유형 {slide.get('type')!r}을 등록한 slide_types 모듈이 "
                                 f"없다(모듈 {ut.get('module', '?')})")
        sp = {"id": slide.get("id"), "type": slide.get("type"), **(slide.get("body") or {})}
        self.set_word_wrap(bool(slide.get("word_wrap", opts.get("word_wrap", False))))
        api.SPEC_DIR[0] = (self.base_dir / ut.get("spec_dir", ".")).resolve()
        n0 = self.n
        try:
            api.draw(sp)
        except Exception as e:
            raise DeckBuildError(f"생성 실패 [{self.sid}] 사용자 유형 {sp['type']}(모듈 {api.user.get(sp['type'])}) "
                                 f"{type(e).__name__}: {e}") from e
        for w in api.WARN:
            self.warn("user_type", str(w))
        api.WARN.clear()
        if self.n > n0:
            self._finish_slide(self.prs.slides[n0], sp)

    def build(self, ir: Any, out: str | Path) -> BuildReport:
        """덱 IR(`DeckIR` 또는 그 dict) → `out`(.pptx). 저장 뒤 zip을 고정 시각으로 다시 묶는다."""
        api = getattr(ir, "user_types", None)
        d = ir.to_dict() if hasattr(ir, "to_dict") else dict(ir)
        self._reset()
        if api is None and d.get("slide_types"):  # dict IR — 설정 폴더 기준으로 모듈을 다시 불러온다
            from techdoc_core.deck.legacy_api import load_user_types, read_theme

            tf = d.get("theme_file")
            theme = read_theme(self.base_dir / tf if tf and not Path(tf).is_absolute() else tf)
            api = load_user_types(d["slide_types"], base_dir=self.base_dir, theme=theme)
        if api is not None:
            api.bind(self)
        opts = d.get("options") or {}
        self.ir_title, self.ir_org = d.get("title", ""), d.get("org", "")
        self.version = str(d.get("version", ""))
        self.label = d.get("label", "내부 검토용")
        self.cover = dict(d.get("cover") or {})
        self.show_source = bool(opts.get("show_source", True))
        self.editable = bool(opts.get("editable", False))
        self.prs = Presentation()
        self.prs.slide_width = I(self.W)
        self.prs.slide_height = I(self.H)
        for slide in d.get("slides") or []:
            if slide.get("user_type"):  # 사용자 장 유형 — 원본 필드 그대로 모듈 함수에(원본 생성기와 같음)
                self._user_slide(api, slide, opts)
                continue
            sp = {**{k: v for k, v in slide.items() if k != "body"}, **(slide.get("body") or {})}
            self.sid = str(sp.get("id", ""))
            self.set_word_wrap(bool(sp.get("word_wrap", opts.get("word_wrap", False))))
            self._capacity(slide)
            n0 = self.n
            fn = getattr(self, str(sp.get("type")), None)
            if fn is None or sp.get("type") not in ("COVER", "TOC", "DIV", *(f"T{i}" for i in range(1, 12))):
                raise DeckBuildError(f"생성 실패 [{self.sid}] 모르는 유형 {sp.get('type')!r}")
            try:
                fn(sp)
            except Exception as e:
                raise DeckBuildError(f"생성 실패 [{self.sid}] {type(e).__name__}: {e}") from e
            if self.n > n0:
                self._finish_slide(self.prs.slides[n0], sp)
        self.sid = ""
        self.chap_start["TOTAL"] = self.n
        self._fill_placeholders()
        cp = self.prs.core_properties
        when = _fixed_time()
        cp.created = when
        cp.modified = when
        cp.last_modified_by = "techdoc"
        cp.revision = 1
        cp.identifier = str(d.get("source_hash", ""))
        if d.get("title"):
            cp.title = str(d["title"])
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(out))
        normalize_pptx_zip(out)
        return BuildReport(slides=self.n, warnings=list(self.warnings), out=out)


# ════════════════════════════ 결정성·지문 ════════════════════════════

_FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
_W3CDTF = re.compile(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:)")


def _normalize_zip_bytes(data: bytes, inner: bool = False) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as dst:
        for info in src.infolist():  # 원래 항목 차례 그대로
            blob = src.read(info.filename)
            if info.filename.lower().endswith(".xlsx"):
                blob = _normalize_zip_bytes(blob, inner=True)
            elif inner and info.filename == "docProps/core.xml":
                # 차트 내장 통합문서의 만든·고친 시각(생성 시각이 들어간다) → 고정 시각
                blob = _W3CDTF.sub(rb"\g<1>1980-01-01T00:00:00Z\g<2>", blob)
            zi = zipfile.ZipInfo(info.filename, date_time=_FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 0
            zi.external_attr = 0
            dst.writestr(zi, blob, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return buf.getvalue()


def normalize_pptx_zip(path: str | Path) -> Path:
    """저장된 PPTX(zip)를 원래 항목 차례 그대로, 고정 시각(1980-01-01)·고정 속성으로 다시 묶는다."""
    p = Path(path)
    p.write_bytes(_normalize_zip_bytes(p.read_bytes()))
    return p


def _r2(emu: Any) -> float | None:
    return None if emu is None else round(int(emu) / 914400, 2)


def _fill_of(sh: Any) -> str | None:
    try:
        ft = sh.fill.type
    except Exception:
        return None
    if ft == MSO_FILL.SOLID:
        try:
            return str(sh.fill.fore_color.rgb)
        except Exception:
            return "solid"
    if ft == MSO_FILL.GRADIENT:
        return "gradient"
    if ft == MSO_FILL.BACKGROUND:
        return "none"
    return None


def _shape_fp(sh: Any) -> dict[str, Any]:
    st = sh.shape_type
    d: dict[str, Any] = {"kind": st.name if st is not None else type(sh).__name__,
                         "x": _r2(sh.left), "y": _r2(sh.top), "w": _r2(sh.width), "h": _r2(sh.height)}
    if st == MSO_SHAPE_TYPE.AUTO_SHAPE:
        with contextlib.suppress(Exception):
            d["shape"] = sh.auto_shape_type.name
    fill = _fill_of(sh)
    if fill is not None:
        d["fill"] = fill
    if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
        tf = sh.text_frame
        d["text"] = tf.text
        d["runs"] = [[r.font.size.pt if r.font.size is not None else None, r.font.bold]
                     for p in tf.paragraphs for r in p.runs]
    if st == MSO_SHAPE_TYPE.GROUP:
        d["children"] = [_shape_fp(c) for c in sh.shapes]
    if getattr(sh, "has_table", False) and sh.has_table:
        d["cells"] = [[c.text for c in row.cells] for row in sh.table.rows]
        d["cell_runs"] = [[[r.font.size.pt if r.font.size is not None else None, r.font.bold]
                           for p in c.text_frame.paragraphs for r in p.runs]
                          for row in sh.table.rows for c in row.cells]
    if getattr(sh, "has_chart", False) and sh.has_chart:
        ch = sh.chart
        d["chart"] = ch.chart_type.name
        d["series"] = [[s.name, list(s.values)] for s in ch.plots[0].series]
    return d


def deck_fingerprint(pptx: str | Path) -> dict[str, Any]:
    """호환 지문 — 장 수, 장마다 도형 목록(종류·위치·크기(0.01in)·글·글자 pt·굵기·채움색), 노트 글, 숨김.

    「같은 덱」의 정의: 지문이 같음(zip 바이트가 아님 — 원본 생성기는 저장 시각이 들어간다).
    """
    prs = Presentation(str(pptx))
    slides = []
    for sl in prs.slides:
        notes = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
        slides.append({"hidden": sl._element.get("show") == "0", "notes": notes,
                       "shapes": [_shape_fp(sh) for sh in sl.shapes]})
    return {"count": len(slides), "slides": slides}
