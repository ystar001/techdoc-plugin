# ruff: noqa: N803, N806, E702, RUF001, RUF002
"""```chart JSON 명세 → 인라인 SVG 차트 (순수 함수, 외부 의존·런타임 0) — v1.12-c3, F71① 부분 대응.

웹북 md→HTML 변환이 ```chart 펜스를 변환 전에 보호했다가 이 모듈의 SVG로 되돌린다. CSP 안전
(인라인 SVG, `<style>`·스크립트·외부 요청 없음) — 글꼴·글자 크기·색을 모두 **토큰**(`techdoc_core.design`)에서
읽어 SVG 속성(presentation attribute)으로 싣는다. 그래서 웹북 밖(PDF·덱·떼어 낸 SVG)에서도 같은 모습이고,
CSS 클래스(`ch-*`)는 덮어쓰기 훅으로만 남는다. 같은 명세·같은 토큰이면 같은 바이트다(id = 내용 해시).

지원 종류:
  bar         : {type, title?, categories:[...], values:[...], unit?, note?}
  paired_bar  : {type, title?, categories:[...], series:{name:[...],...}, unit?, note?}
  line        : {type, title?, x:[...], series:{name:[...],...}, xlabel?, ylabel?, note?}
  radar       : {type, title?, axes:[...], series:{name:[...],...}, max?, note?}
  heatmap     : {type, title?, rows:[...], cols:[...], matrix:[[...],...], note?}
  scatter     : {type, points:[[x,y]..] | series:{name:[[x,y]..]}, xlabel?, ylabel?, fit?, identity?, note?}
  box         : {type, categories:[...], boxes:[{min,q1,med,q3,max}..] | values:[[...]..], ylabel?, note?}
  timeline    : {type, rows:[{label,start,end,group?}..], ticks?, xlabel?, ylabel?, note?}
  stacked_bar : {type, parts_of:'sum', categories:[...], series:{...}, unit?, note?}
  덱 종류(v1.12-h3, 웹 덱 — 덱 IR 시각 요소를 받는다):
  column      : 세로 막대(= bar)            hbar         : 가로 막대(덱 `bar`)
  stacked     : 세로 누적(조각 값 라벨)      stacked_hbar : 가로 누적(덱 `stacked_bar`)
  doughnut    : {type, categories, series} 첫 계열의 몫
  line의 `labels: true` — 점 위 값 라벨(덱 선 차트). 없으면 이전 출력 그대로.
공통: title(차트 내부 제목), note(하단 각주). 계열 최대 6종(`color.chart.s0~s5`).

글자·배치 규칙(F91):
  · 글자는 한 크기(`fig.text_px`)다 — 제목·항목·눈금·값·각주를 크기가 아니라 굵기·색으로 가른다.
    하한 `web.size.diagram_min`(11 화면 픽셀) 아래로 내리지 않는다. 배치는 기준 크기(14)로 짜고, 토큰 크기가 다르면
    그림 전체를 같은 비율로 키우거나 줄인다(글자 크기 = 토큰 크기, 1:1). 하한 미만으로 줄이지 않는다.
  · 항목 이름은 **어절 단위**로만 접는다. 낱말 가운데에서 끊지 않으며, 한 어절이 칸보다 길면 글자를 자르지 않고
    **캔버스를 넓힌다**(왼쪽·오른쪽으로 삐져나온 글자 끝까지 실측해 viewBox를 키운다).
  · 항목 이름 속 `<br>`은 글자로 노출하지 않고 줄바꿈으로 바꾼다.
  · SVG는 `width`/`height`를 고유 크기로 명시한다(없으면 본문 폭까지 과대 렌더). 좁은 화면은 줄이지 않고 가로 이동
    (`.chart-fig`, webbook-reader.css).

축 이름: 축이 있는 종류는 `xlabel`(항목 축)·`ylabel`(값 축, 없으면 `unit`)을 그린다.
정확성 가드: stacked_bar는 `parts_of:'sum'` 선언이 없으면 렌더하지 않는다(곱으로 결합되는 지표를 쌓으면 높이의
합이 뜻 없는 수). box는 순서형 척도에 쓰지 않는다 — 저자가 지킨다.

명세 오류·렌더 예외는 `render_error()`의 가시적 오류 상자(`chart-error`)이고 호출자에게 메시지로 보고된다
(조용히 사라지지 않는다 — 캡션은 md 쪽에 그대로 남는다).
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import math
import re

from techdoc_core.design.tokens import Tokens

PALETTE_N = 6  # color.chart.s0 .. s5
BASE_FS = 14   # 배치 기준 글자 크기 — 토큰 크기와 다르면 그림 전체를 같은 비율로 키우거나 줄인다


class _SpecError(ValueError):
    """명세 오류 — render_chart가 오류 상자로 바꾼다."""


_BR = re.compile(r"<\s*br\s*/?\s*>", re.I)


def _clean(v):
    """명세 속 모든 글의 `<br>`을 줄바꿈으로 (글자로 노출하지 않는다)."""
    if isinstance(v, str):
        return _BR.sub("\n", v)
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return v


def _esc(s) -> str:
    return _html.escape(str(s).replace("\n", " "), quote=True)


class _SrcFloat(float):
    """```chart 펜스 JSON에 적힌 실수 — 값은 float, 원고 글자(`112.0`·`98.50`)를 함께 지닌다(검증 V-59).
    값 라벨은 이 글자 그대로 찍는다(유효 자릿수를 바꾸지 않음). 셈한 값(눈금·합)은 보통 float가 된다."""

    src: str

    def __new__(cls, text: str):
        obj = super().__new__(cls, text)
        obj.src = text
        return obj


def _num(v, default=0.0) -> float:
    if isinstance(v, _SrcFloat):
        return v
    try:
        if isinstance(v, str):
            v = v.strip().replace('%', '')
        return float(v)
    except (TypeError, ValueError):
        return default


def _fmt(v: float) -> str:
    """축 눈금·값 라벨용 숫자 포매팅. 원고 글자를 지닌 값은 그 글자 그대로(검증 V-59)."""
    if isinstance(v, _SrcFloat) and not any(c in v.src for c in "eE"):  # 지수 꼴(1.5e2)은 옛 꼴로(Minor 6)
        return v.src
    if v == int(v):
        return str(int(v))
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def _int_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    """정수 축(연·월·주) 눈금 — 정수 간격(1·2·5 × 10ⁿ)으로 lo~hi 안, 눈금 수 n+1 이하(검증 V-59)."""
    span = max(hi - lo, 1)
    k = 0
    while True:
        step = next((m * 10 ** k for m in (1, 2, 5) if span / (m * 10 ** k) <= n), None)
        if step is not None:
            break
        k += 1
    first = math.ceil(lo / step) * step
    return [float(t) for t in range(int(first), math.floor(hi) + 1, int(step))]


def _nice_max(vmax: float) -> float:
    """축 상한을 보기 좋은 값으로 올림."""
    if vmax <= 0:
        return 1.0
    exp = math.floor(math.log10(vmax))
    base = 10 ** exp
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if vmax <= m * base:
            return m * base
    return 10 * base


def _series_of(spec: dict) -> tuple[list, list]:
    """다양한 series 표기를 (names, values[][]) 로 정규화 — 관대 파서.

    허용: series={name:[..]} · series=[{label|name, y|values|data:[..]}] ·
          series=[숫자..] · values/data=[숫자..].
    """
    s = spec.get('series')
    if isinstance(s, dict) and s:
        names = list(s.keys())
        return names, [[_num(v) for v in s[n]] for n in names]
    if isinstance(s, list) and s:
        if all(isinstance(x, dict) for x in s):
            names, vals = [], []
            for x in s:
                names.append(str(x.get('label') or x.get('name') or ''))
                vals.append([_num(v) for v in (x.get('y') or x.get('values')
                             or x.get('data') or [])])
            return names, vals
        return [spec.get('unit', '')], [[_num(v) for v in s]]
    vals = spec.get('values') or spec.get('data')
    if vals:
        return [spec.get('unit', '')], [[_num(v) for v in vals]]
    return [], []


def render_error(msg: str, raw: str = '') -> str:
    """가시적 오류 상자 — V91 `chart_err`가 class `chart-error`를 잡는다."""
    body = _html.escape(str(msg), quote=True)
    if raw:
        cut = str(raw)[:200]
        body += ' <code>' + _html.escape(cut + ('…' if len(str(raw)) > 200 else ''), quote=True) + '</code>'
    return f'<div class="chart-error" role="note">차트 명세 오류: {body}</div>'


# ── 공통 프레임 ────────────────────────────────────────────────
def _svg_open(w: int, h: int, cls: str, title: str = '') -> str:
    """임시 루트 — `_finalize`가 크기·글꼴·id를 정해 다시 쓴다. 높이 조정(`_grow_for_note`)이 읽는다."""
    t = (f'<text x="{w//2}" y="20" class="ch-title" text-anchor="middle">'
         f'{_esc(title)}</text>') if title else ''
    return f'<svg class="chart {cls}" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{t}'


FS, LH = BASE_FS, 18           # 글자 크기 · 줄 간격(viewBox 단위)
NOTE_PX, NOTE_LH = FS, LH      # 하단 각주


def _w(s, px: float = FS) -> float:
    """글자 폭 어림 — 한글·한자는 글자 크기, 숫자·라틴은 0.6배, 공백·구두점은 0.35배."""
    w = 0.0
    for c in str(s):
        o = ord(c)
        if o >= 0x2E80:
            w += px
        elif c in ' .,:;·\'"()[]|/':
            w += px * 0.35
        else:
            w += px * 0.6
    return w


def _longest_word(s) -> float:
    """가장 긴 어절의 폭 — 이보다 좁은 칸에서는 낱말이 칸을 넘는다."""
    return max((_w(w) for w in str(s).split()), default=0.0)


def _lines(s, width: float) -> list[str]:
    """폭 안에 들도록 **어절 단위로만** 접는다. 한 어절이 폭보다 길면 자르지 않고 그 줄을 넘긴다
    (넘친 만큼은 `_finalize`가 캔버스를 넓혀 받는다). 원래 줄바꿈(\\n)은 지킨다."""
    out = []
    for para in str(s).split('\n'):
        cur = ''
        for word in para.split():
            cand = f'{cur} {word}' if cur else word
            if _w(cand) <= width or not cur:
                cur = cand
                continue
            out.append(cur)
            cur = word
        out.append(cur)
    return out or ['']


def _mtext(x: float, y: float, lines: list[str], cls: str, anchor: str = 'middle') -> str:
    """여러 줄 글자 — 첫 줄 기준선 y, 다음 줄은 LH 아래."""
    if len(lines) == 1:
        return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}">{_esc(lines[0])}</text>'
    spans = ''.join(f'<tspan x="{x:.1f}" dy="{0 if i == 0 else LH}">{_esc(t)}</tspan>' for i, t in enumerate(lines))
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}">{spans}</text>'


TOP = 62          # 그림 영역 시작 — 위 띠: 제목(y 20) · 축 이름/단위(y 42)


def _axis_label(text: str, x: float = 8, anchor: str = 'start') -> str:
    """축 이름·단위 — 제목 아래 띠(y 42), 그림 영역 위."""
    return f'<text x="{x:.1f}" y="42" class="ch-axis-label" text-anchor="{anchor}">{_esc(text)}</text>'


XL_H = 24        # 가로축 이름 한 줄 띠(눈금 이름 아래)


def _val_label(spec: dict) -> str:
    """값 축 이름 — ylabel, 없으면 unit. ylabel 에 괄호(단위 자리)가 없고 unit 이 따로 있으면 「ylabel(unit)」."""
    y = str(spec.get('ylabel') or '').strip()
    u = str(spec.get('unit') or '').strip()
    if not y:
        return u
    if u and u not in y and '(' not in y:
        return f'{y}({u})'
    return y


def _xlabel_at(spec: dict, x: float, y: float) -> str:
    """가로축 이름 — 눈금 이름 아래 가운데. 없으면 빈 글."""
    t = str(spec.get('xlabel') or '').strip()
    if not t:
        return ''
    return f'<text x="{x:.1f}" y="{y:.1f}" class="ch-axis-label" text-anchor="middle">{_esc(t)}</text>'


def _tick_ml(values: list[float], least: int = 46) -> int:
    """y 눈금 숫자가 들어갈 왼쪽 여백."""
    return int(max([least] + [_w(_fmt(v)) + 14 for v in values]))


def _note_w(s: str, px: float = NOTE_PX) -> float:
    """글자 폭 어림 — 한글·한자는 글자 크기만큼, 나머지는 0.56배."""
    return sum(px if ord(c) >= 0x2E80 else px * 0.56 for c in s)


def _wrap(s: str, width: float) -> list[str]:
    """어절 단위로 접는다. 한 어절이 폭보다 길어도 자르지 않는다(캔버스가 넓어진다)."""
    lines, cur = [], ''
    for word in s.split():
        cand = f'{cur} {word}' if cur else word
        if _note_w(cand) <= width or not cur:
            cur = cand
            continue
        lines.append(cur)
        cur = word
    if cur:
        lines.append(cur)
    return lines or ['']


def _note(w: int, h: int, note: str) -> str:
    """하단 각주 — 그림 아래 **자기 띠**(원래 높이 h 밖)에 둔다. 폭을 넘으면 여러 줄로 접는다.
    띠 높이는 `_grow_for_note`가 viewBox에 더한다."""
    if not note:
        return ''
    lines = _wrap(str(note).replace('\n', ' '), w - 24)
    spans = ''.join(f'<tspan x="{w//2}" dy="{0 if i == 0 else NOTE_LH}">{_esc(t)}</tspan>'
                    for i, t in enumerate(lines))
    return (f'<text x="{w//2}" y="{h + NOTE_LH - 2}" class="ch-note" text-anchor="middle" '
            f'data-lines="{len(lines)}">{spans}</text>')


def _grow_for_note(svg: str) -> str:
    """각주 띠(줄 수 × 줄 간격 + 여백)만큼 SVG 높이(viewBox·height)를 키운다."""
    m = re.search(r'class="ch-note"[^>]*data-lines="(\d+)"', svg)
    if not m:
        return svg
    extra = int(m.group(1)) * NOTE_LH + 6
    head = re.match(r'<svg [^>]*>', svg)
    if not head:
        return svg
    tag = head.group(0)
    tag2 = re.sub(r'viewBox="0 0 (\d+) (\d+)"', lambda v: f'viewBox="0 0 {v.group(1)} {int(v.group(2)) + extra}"', tag)
    tag2 = re.sub(r'height="(\d+)"', lambda v: f'height="{int(v.group(1)) + extra}"', tag2, count=1)
    return tag2 + svg[len(tag):]


# ── bar / paired_bar ───────────────────────────────────────────
def _bars(spec: dict, paired: bool) -> str:
    """막대. 항목 이름(2줄까지)이나 막대 위 값이 칸에 들지 않으면 **가로 막대**로 바꾼다 —
    글자가 한 크기라서 세로 막대의 긴 항목 이름이 옆 항목과 겹쳤다(2026-11-04 509개 중 57개)."""
    # 입력 별칭 관대 처리: categories|x, series 3변형 정규화 → 자동 판별.
    cats = spec.get('categories') or spec.get('x') or spec.get('labels') or []
    snames, seriesvals = _series_of(spec)
    if not seriesvals or not any(seriesvals):
        raise _SpecError('bar: values 또는 series 필요')
    paired = len(snames) > 1  # 다계열 → 그룹 막대
    if not cats:
        n = max((len(s) for s in seriesvals), default=0)
        cats = [str(i + 1) for i in range(n)]
    cats = [str(c) for c in cats]
    allv = [v for s in seriesvals for v in s]
    vmax = _nice_max(max([*allv, 0]))
    # 음수 값 지원 — 0 기준선을 축 안에 두고 아래로 뻗는 막대를 그린다.
    vmin = -_nice_max(-min([*allv, 0])) if min([*allv, 0]) < 0 else 0.0
    vspan = vmax - vmin if vmax > vmin else 1.0
    n, ns = len(cats), len(seriesvals)
    ticks = [vmin + vspan * i / 5 for i in range(6)]

    W = 660
    ml = _tick_ml(ticks, 54)
    plot_w = W - ml - 20
    group_w = plot_w / max(n, 1)
    bar_w = group_w * 0.7 / max(ns, 1)
    cat_lines = [_lines(c, group_w - 6) for c in cats]
    val_w = max((_w(_fmt(v)) for v in allv), default=0)
    fits = (all(len(L) <= 2 for L in cat_lines) and val_w <= (bar_w + 4 if ns > 1 else group_w - 4)
            and all(_longest_word(c) <= group_w - 6 for c in cats))   # 낱말이 칸보다 길면 눕힌다(끊지 않는다)
    # 음수 막대는 값이 막대 아래로 가서 항목 이름과 부딪힌다 — 가로 막대에서는 0 축 오른쪽에 둔다
    if not fits or vmin < 0:
        return _hbars(spec, cats, snames, seriesvals, vmin, vmax, paired)

    vlab = _val_label(spec)
    xl = XL_H if spec.get('xlabel') else 0
    nl = max(len(L) for L in cat_lines)
    leg_h = _legend_h(snames, W) if paired else 0
    mt, mb = TOP, 56 + (nl - 1) * LH + (24 if paired else 0) + leg_h + xl
    plot_h = 260
    H = mt + plot_h + mb
    parts = [_svg_open(W, H, 'chart-bar', spec.get('title', ''))]
    for i, gv in enumerate(ticks):
        y = mt + plot_h - plot_h * i / 5
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml+plot_w}" y2="{y:.1f}" class="ch-grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y+5:.1f}" class="ch-tick" text-anchor="end">{_fmt(gv)}</text>')
    if vlab:
        parts.append(_axis_label(vlab))
    y0 = mt + plot_h - plot_h * (0 - vmin) / vspan      # 0 기준선
    for ci, _cat in enumerate(cats):
        gx = ml + group_w * ci + group_w * 0.15
        for si in range(ns):
            v = seriesvals[si][ci] if ci < len(seriesvals[si]) else 0
            yv = mt + plot_h - plot_h * (v - vmin) / vspan      # 값 위치
            x = gx + bar_w * si
            parts.append(f'<rect x="{x:.1f}" y="{min(y0, yv):.1f}" width="{bar_w:.1f}" height="{abs(yv-y0):.1f}" class="ch-s{si} ch-bar"/>')
            lab_y = (yv - 5) if v >= 0 else (yv + 16)          # 음수는 막대 아래에 값 표기
            parts.append(f'<text x="{x+bar_w/2:.1f}" y="{lab_y:.1f}" class="ch-val" text-anchor="middle">{_fmt(v)}</text>')
        parts.append(_mtext(ml + group_w * ci + group_w / 2, mt + plot_h + 20, cat_lines[ci], 'ch-cat'))
    parts.append(f'<line x1="{ml}" y1="{y0:.1f}" x2="{ml+plot_w}" y2="{y0:.1f}" class="ch-axis"/>')
    parts.append(_xlabel_at(spec, ml + plot_w / 2, mt + plot_h + 20 + nl * LH + 8))
    if paired:
        parts.append(_legend(snames, mt + plot_h + 20 + nl * LH + 16 + xl, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


def _hbars(spec, cats, snames, seriesvals, vmin, vmax, paired) -> str:
    """가로 막대 — 항목 이름은 왼쪽(여러 줄), 값은 막대 끝."""
    W = 680
    _n, ns = len(cats), len(seriesvals)
    vspan = vmax - vmin if vmax > vmin else 1.0
    lab_w = min(max(_w(ln) for c in cats for ln in c.split('\n')) + 3, 230)
    cat_lines = [_lines(c, lab_w) for c in cats]
    val_w = max((_w(_fmt(v)) for s in seriesvals for v in s), default=0)
    ml = int(lab_w + 14)
    mr = int(val_w + 14)
    plot_w = W - ml - mr
    bar_h, bar_gap = 14, 3
    inner = ns * bar_h + (ns - 1) * bar_gap
    row_hs = [max(inner, len(L) * LH) + 12 for L in cat_lines]
    mt = TOP
    plot_h = sum(row_hs)
    leg_h = (24 + _legend_h(snames, W)) if paired else 0
    vlab = _val_label(spec)
    xl = XL_H if vlab else 0
    H = int(mt + plot_h + 30 + leg_h + 22 + xl)
    X = lambda v: ml + plot_w * (v - vmin) / vspan     # noqa: E731
    parts = [_svg_open(W, H, 'chart-bar chart-hbar', spec.get('title', ''))]
    for i in range(6):
        gv = vmin + vspan * i / 5
        x = X(gv)
        parts.append(f'<line x1="{x:.1f}" y1="{mt}" x2="{x:.1f}" y2="{mt+plot_h}" class="ch-grid"/>')
        parts.append(f'<text x="{x:.1f}" y="{mt+plot_h+20}" class="ch-tick" text-anchor="middle">{_fmt(gv)}</text>')
    # 누운 막대 — 항목 이름(xlabel)은 항목 열 위, 값 축 이름(ylabel)은 가로축 눈금 아래
    if spec.get('xlabel'):
        parts.append(_axis_label(spec['xlabel']))
    if vlab:
        parts.append(f'<text x="{ml + plot_w / 2:.1f}" y="{mt + plot_h + 42}" class="ch-axis-label" '
                     f'text-anchor="middle">{_esc(vlab)}</text>')
    x0 = X(0)
    y = mt
    for ci, _cat in enumerate(cats):
        rh = row_hs[ci]
        by = y + (rh - inner) / 2
        for si in range(ns):
            v = seriesvals[si][ci] if ci < len(seriesvals[si]) else 0
            xv = X(v)
            yy = by + si * (bar_h + bar_gap)
            parts.append(f'<rect x="{min(x0, xv):.1f}" y="{yy:.1f}" width="{abs(xv-x0):.1f}" height="{bar_h}" class="ch-s{si} ch-bar"/>')
            if v >= 0:
                parts.append(f'<text x="{xv+5:.1f}" y="{yy+bar_h-2:.1f}" class="ch-val" text-anchor="start">{_fmt(v)}</text>')
            else:
                parts.append(f'<text x="{x0+5:.1f}" y="{yy+bar_h-2:.1f}" class="ch-val" text-anchor="start">{_fmt(v)}</text>')
        L = cat_lines[ci]
        ty = y + rh / 2 - (len(L) - 1) * LH / 2 + 5
        parts.append(_mtext(ml - 10, ty, L, 'ch-cat', 'end'))
        y += rh
    parts.append(f'<line x1="{x0:.1f}" y1="{mt}" x2="{x0:.1f}" y2="{mt+plot_h}" class="ch-axis"/>')
    if paired:
        parts.append(_legend(snames, mt + plot_h + 52 + xl, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


def _text_w(s) -> float:
    """라벨 폭 어림(차트 글자 크기 FS)."""
    return _w(s)


LEG_BOX, LEG_GAP, LEG_ITEM, LEG_ROW = 12, 6, 20, 22


LEG_LINE = 26   # 선 그래프 범례의 선 견본 길이


# 색이 유일한 단서가 되지 않게 계열마다 다른 선 무늬·점 모양(색각 이상 대응)
_DASHES = ('', '9 4', '2 4', '9 3 2 3', '14 4', '4 2 1 2')
_MARKERS = ('circle', 'square', 'triangle', 'diamond', 'cross', 'ring')


def _marker(si: int, x: float, y: float, r: float = 4) -> str:
    """계열 si의 점 모양 — data-marker로 모양 이름을 싣는다."""
    k = _MARKERS[si % len(_MARKERS)]
    cls = f'class="ch-s{si % PALETTE_N} ch-dot" data-marker="{k}"'
    if k == 'circle':
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" {cls}/>'
    if k == 'ring':
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 0.5}" {cls} data-ring="1"/>'
    if k == 'square':
        return f'<rect x="{x - r:.1f}" y="{y - r:.1f}" width="{2 * r}" height="{2 * r}" {cls}/>'
    if k == 'triangle':
        pts = f'{x:.1f},{y - r - 1:.1f} {x + r + 1:.1f},{y + r:.1f} {x - r - 1:.1f},{y + r:.1f}'
    elif k == 'diamond':
        pts = f'{x:.1f},{y - r - 1:.1f} {x + r + 1:.1f},{y:.1f} {x:.1f},{y + r + 1:.1f} {x - r - 1:.1f},{y:.1f}'
    else:  # cross
        a, b = r + 1, 1.5
        pts = ' '.join(f'{x + dx:.1f},{y + dy:.1f}' for dx, dy in (
            (-b, -a), (b, -a), (b, -b), (a, -b), (a, b), (b, b), (b, a), (-b, a), (-b, b), (-a, b), (-a, -b), (-b, -b)))
    return f'<polygon points="{pts}" {cls}/>'


def _legend_rows(names: list, W: int, sw: int = LEG_BOX) -> list[list[int]]:
    """범례 항목을 폭 안에 들도록 줄로 나눈다 — 항목 수가 많거나 이름이 길면 여러 줄."""
    rows, cur, cw = [], [], 0.0
    for si, n in enumerate(names):
        w = sw + LEG_GAP + _w(n)
        if cur and cw + LEG_ITEM + w > W - 24:
            rows.append(cur)
            cur, cw = [], 0.0
        cur.append(si)
        cw += (LEG_ITEM if len(cur) > 1 else 0) + w
    if cur:
        rows.append(cur)
    return rows


def _legend_h(names: list, W: int, mode: str = 'box') -> int:
    """범례가 차지하는 높이 — 한 줄이면 0(기존 자리), 늘어난 줄만큼 더한다."""
    sw = LEG_LINE if mode == 'line' else LEG_BOX
    return (len(_legend_rows(names, W, sw)) - 1) * LEG_ROW if names else 0


def _legend(names: list, y: int, W: int, mode: str = 'box') -> str:
    """중앙 정렬 범례. 첫 줄 기준 y, 넘치면 다음 줄(LEG_ROW 아래).

    mode: box(색 칸) · line(선 무늬 + 점 모양 견본) · dot(점 모양 견본)."""
    items = []
    sw = LEG_LINE if mode == 'line' else LEG_BOX
    for ri, row in enumerate(_legend_rows(names, W, sw)):
        widths = [sw + LEG_GAP + _w(names[si]) for si in row]
        total = sum(widths) + LEG_ITEM * (len(row) - 1)
        x = max(8, (W - total) / 2)
        yy = y + ri * LEG_ROW
        for si, w in zip(row, widths, strict=False):
            k = si % PALETTE_N
            if mode == 'line':
                d = _DASHES[k]
                da = f' stroke-dasharray="{d}"' if d else ''
                items.append(f'<line x1="{x:.1f}" y1="{yy-LEG_BOX/2+2:.1f}" x2="{x+sw:.1f}" y2="{yy-LEG_BOX/2+2:.1f}" '
                             f'class="ch-s{k} ch-line-path"{da}/>')
                items.append(_marker(si, x + sw / 2, yy - LEG_BOX / 2 + 2, 3))
            elif mode == 'dot':
                items.append(_marker(si, x + sw / 2, yy - LEG_BOX / 2 + 2, 4))
            else:
                items.append(f'<rect x="{x:.1f}" y="{yy-LEG_BOX+2}" width="{LEG_BOX}" height="{LEG_BOX}" class="ch-s{k} ch-bar"/>')
            items.append(f'<text x="{x+sw+LEG_GAP:.1f}" y="{yy+3}" class="ch-legend">{_esc(names[si])}</text>')
            x += w + LEG_ITEM
    return ''.join(items)


# ── line ──────────────────────────────────────────────────────
def _line(spec: dict) -> str:
    xs = spec.get('x') or spec.get('categories') or []
    snames, seriesvals = _series_of(spec)
    if not xs or not seriesvals:
        raise _SpecError('line: x·series 필요')
    xs = [str(x) for x in xs]
    allv = [v for s in seriesvals for v in s]
    vmin = min([*allv, 0])
    vmax = _nice_max(max([*allv, 0.0001]))
    if vmin > 0:
        vmin = 0
    span = vmax - vmin or 1
    ticks = [vmin + span * i / 5 for i in range(6)]
    W = 680
    n = len(xs)
    ml = _tick_ml(ticks, 56)
    # x 이름이 첫·끝 점에서 그림 밖으로 나가지 않게 양끝을 들인다(14px, 개정_룰 69)
    pad = min(max(_w(xs[0]), _w(xs[-1])) / 2 + 4, 60) if n > 1 else 0
    plot_x0, plot_x1 = ml + pad, W - 20 - pad
    step = (plot_x1 - plot_x0) / max(n - 1, 1)
    x_lines = [_lines(x, max(step - 6, 36)) for x in xs]
    nl = min(max(len(L) for L in x_lines), 3)
    show = 1                                    # 이름이 칸보다 길면 몇 개 걸러 싣는다(점·선은 다 그린다)
    while n > 1 and (any(len(L) > 2 for L in x_lines[::show])
                     or any(_longest_word(x) > max(step * show - 6, 36) for x in xs[::show])) and show < n:   # 걸러 싣기 — 낱말이 칸보다 길어도
        show += 1
        x_lines = [_lines(x, max(step * show - 6, 36)) for x in xs]
    nl = max(len(L) for L in x_lines[::show])
    leg = len(snames) > 1 or (snames and snames[0])
    leg_h = _legend_h(snames, W, 'line') if leg else 0
    mt, plot_h = TOP, 250
    xl = XL_H if spec.get('xlabel') else 0
    mb = 34 + (nl - 1) * LH + (30 if leg else 0) + leg_h + 10 + xl
    H = mt + plot_h + mb
    parts = [_svg_open(W, H, 'chart-line' + (' ch-thin' if show > 1 else ''), spec.get('title', ''))]
    for i, gv in enumerate(ticks):
        y = mt + plot_h - plot_h * i / 5
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{W-20}" y2="{y:.1f}" class="ch-grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y+5:.1f}" class="ch-tick" text-anchor="end">{_fmt(gv)}</text>')
    if _val_label(spec):
        parts.append(_axis_label(_val_label(spec)))
    for xi in range(0, n, show):
        parts.append(_mtext(plot_x0 + step * xi, mt + plot_h + 24, x_lines[xi], 'ch-cat'))
    for si in range(len(snames)):
        pts = []
        for xi in range(n):
            v = seriesvals[si][xi] if xi < len(seriesvals[si]) else vmin
            pts.append((plot_x0 + step * xi, mt + plot_h - plot_h * ((v - vmin) / span)))
        poly = ' '.join(f'{p[0]:.1f},{p[1]:.1f}' for p in pts)
        da = f' stroke-dasharray="{_DASHES[si % PALETTE_N]}"' if _DASHES[si % PALETTE_N] else ''
        parts.append(f'<polyline points="{poly}" class="ch-s{si % PALETTE_N} ch-line-path" fill="none"{da}/>')
        for (px, py) in pts:
            parts.append(_marker(si, px, py, 3))
        if spec.get('labels'):  # 점 위 값 라벨(덱 선 차트 — v1.12-h3). 없으면 이전 출력 그대로
            for xi, (px, py) in enumerate(pts):
                if xi < len(seriesvals[si]):
                    parts.append(f'<text x="{px:.1f}" y="{py-9:.1f}" class="ch-val" '
                                 f'text-anchor="middle">{_fmt(seriesvals[si][xi])}</text>')
    parts.append(f'<line x1="{ml}" y1="{mt+plot_h}" x2="{W-20}" y2="{mt+plot_h}" class="ch-axis"/>')
    parts.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+plot_h}" class="ch-axis"/>')
    parts.append(_xlabel_at(spec, (ml + W - 20) / 2, mt + plot_h + 24 + nl * LH + 6))
    if leg:
        parts.append(_legend(snames, mt + plot_h + 24 + nl * LH + 12 + xl, W, 'line'))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


# ── scatter ───────────────────────────────────────────────────
def _points_of(spec: dict) -> tuple[list, list]:
    """산점도 입력 정규화 → (계열명[], [[(x,y)..]]).

    허용: points=[[x,y]..] · points=[{x,y}..] · series={name:[[x,y]..]} · series=[{label,x:[..],y:[..]}]
    """
    def pairs(raw):
        out = []
        for p in raw or []:
            if isinstance(p, dict):
                out.append((_num(p.get('x')), _num(p.get('y'))))
            elif isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append((_num(p[0]), _num(p[1])))
        return out

    s = spec.get('series')
    if isinstance(s, dict) and s:
        return list(s.keys()), [pairs(s[k]) for k in s]
    if isinstance(s, list) and s and all(isinstance(x, dict) for x in s):
        # series=[{label, x:[..], y:[..]}] — M2 의 옛 matplotlib 명세 꼴(2026-11-19 한 판으로 합침)
        return ([str(x.get('label') or x.get('name') or '') for x in s],
                [list(zip([_num(v) for v in (x.get('x') or [])], [_num(v) for v in (x.get('y') or [])], strict=False)) for x in s])
    pts = pairs(spec.get('points') or spec.get('data'))
    return ([spec.get('label', '')], [pts]) if pts else ([], [])


def _linfit(pts: list) -> tuple[float, float, float] | None:
    """최소제곱 직선 (기울기, 절편, R²). 점 2개 미만이거나 x 분산 0이면 None."""
    n = len(pts)
    if n < 3:
        return None
    sx = sum(p[0] for p in pts); sy = sum(p[1] for p in pts)
    mx, my = sx / n, sy / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    if sxx == 0:
        return None
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
    b = sxy / sxx
    a = my - b * mx
    syy = sum((p[1] - my) ** 2 for p in pts)
    r2 = (sxy ** 2) / (sxx * syy) if syy else 0.0
    return b, a, r2


def _scatter(spec: dict) -> str:
    """산점도 — 두 측정 수단의 상관, 실측 대 추정 등.

    {type:'scatter', points:[[x,y]..] | series:{name:[[x,y]..]},
     xlabel?, ylabel?, fit?:bool, identity?:bool, note?}

    fit:true 면 최소제곱 직선과 R² 를 함께 그린다. **R² 는 조건 라벨과 함께
    읽어야 한다** — 어떤 작목·생육단계·표본에서 얻은 값인지 캡션이 밝히지
    않으면 숫자가 혼자 돌아다닌다(정확성 가드).
    identity:true 면 1:1 선을 그어 계통 편의를 눈으로 잡게 한다.
    """
    snames, series = _points_of(spec)
    if not series or not any(series):
        raise _SpecError('scatter: points 또는 series 필요')
    W = 620
    leg = len(snames) > 1 or (snames and snames[0])
    ml, mr, mt = 62, 22, TOP
    ph = 270
    mb = 44 + (24 if spec.get('xlabel') else 0) + ((30 + _legend_h(snames, W)) if leg else 0) + 8
    H = mt + ph + mb
    pw = W - ml - mr
    allp = [p for s in series for p in s]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    xmin, xmax = min(xs), _nice_max(max(xs))
    ymin, ymax = min(ys), _nice_max(max(ys))
    xmin = 0 if xmin > 0 else -_nice_max(-xmin)
    ymin = 0 if ymin > 0 else -_nice_max(-ymin)
    xspan = (xmax - xmin) or 1
    yspan = (ymax - ymin) or 1
    X = lambda v: ml + pw * (v - xmin) / xspan          # noqa: E731
    Y = lambda v: mt + ph - ph * (v - ymin) / yspan     # noqa: E731

    parts = [_svg_open(W, H, 'chart-scatter', spec.get('title', ''))]
    for i in range(6):
        gy = ymin + yspan * i / 5
        y = Y(gy)
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml+pw}" y2="{y:.1f}" class="ch-grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y+4:.1f}" class="ch-tick" text-anchor="end">{_fmt(gy)}</text>')
        gx = xmin + xspan * i / 5
        x = X(gx)
        parts.append(f'<text x="{x:.1f}" y="{mt+ph+22:.1f}" class="ch-tick" text-anchor="middle">{_fmt(gx)}</text>')
    if _val_label(spec):
        parts.append(_axis_label(_val_label(spec)))
    if spec.get('xlabel'):
        parts.append(f'<text x="{ml+pw/2:.1f}" y="{mt+ph+44:.1f}" class="ch-axis-label" '
                     f'text-anchor="middle">{_esc(spec["xlabel"])}</text>')
    if spec.get('identity'):
        lo, hi = max(xmin, ymin), min(xmax, ymax)
        if hi > lo:
            parts.append(f'<line x1="{X(lo):.1f}" y1="{Y(lo):.1f}" x2="{X(hi):.1f}" y2="{Y(hi):.1f}" '
                         f'class="ch-grid" stroke-dasharray="4 3"/>')
    for si, pts in enumerate(series):
        for (px, py) in pts:
            parts.append(_marker(si, X(px), Y(py), 4))
        if spec.get('fit'):
            fit = _linfit(pts)
            if fit:
                b, a, r2 = fit
                parts.append(f'<line x1="{X(xmin):.1f}" y1="{Y(a+b*xmin):.1f}" '
                             f'x2="{X(xmax):.1f}" y2="{Y(a+b*xmax):.1f}" '
                             f'class="ch-s{si} ch-line-path" fill="none"/>')
                parts.append(f'<text x="{ml+pw-6}" y="{mt+18+si*LH}" class="ch-val" '
                             f'text-anchor="end">R²={r2:.2f}</text>')
    parts.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" class="ch-axis"/>')
    parts.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" class="ch-axis"/>')
    if leg:
        parts.append(_legend(snames, mt + ph + 44 + (24 if spec.get('xlabel') else 0) + 8, W, 'dot'))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


# ── box (분포) ────────────────────────────────────────────────
def _quartiles(vals: list) -> dict:
    v = sorted(_num(x) for x in vals)
    n = len(v)

    def q(p):
        if n == 1:
            return v[0]
        i = p * (n - 1)
        lo = math.floor(i); hi = min(lo + 1, n - 1)
        return v[lo] + (v[hi] - v[lo]) * (i - lo)

    return dict(min=v[0], q1=q(0.25), med=q(0.5), q3=q(0.75), max=v[-1])


def _box(spec: dict) -> str:
    """상자그림 — 반복 측정의 흩어짐, 관측자 간 편차, 표본 분포.

    {type:'box', categories:[...],
     boxes:[{min,q1,med,q3,max}..]  또는  values:[[관측값..], ..],
     unit?, ylabel?, note?}

    평균 하나로 뭉개면 사라지는 흩어짐을 보이려고 쓴다. **순서형 척도(BBCH
    등)에는 쓰지 않는다** — 사분위는 등간 척도를 전제한다(정확성 가드).
    """
    cats = spec.get('categories') or spec.get('labels') or []
    boxes = spec.get('boxes')
    if not boxes:
        raw = spec.get('values') or spec.get('data') or []
        if not raw or not isinstance(raw[0], (list, tuple)):
            raise _SpecError('box: boxes 또는 values(중첩 배열) 필요')
        boxes = [_quartiles(g) for g in raw]
    else:
        boxes = [{k: _num(b.get(k)) for k in ('min', 'q1', 'med', 'q3', 'max')} for b in boxes]
    if not cats:
        cats = [str(i + 1) for i in range(len(boxes))]
    W = 640
    ml, mr, mt = 58, 20, TOP
    pw, ph = W - ml - mr, 260
    slot0 = pw / max(len(boxes), 1)
    cat_lines = [_lines(str(cats[i] if i < len(cats) else i + 1), slot0 - 6) for i in range(len(boxes))]
    nlb = max(len(L) for L in cat_lines)
    mb = 40 + (nlb - 1) * LH + 8 + (XL_H if spec.get('xlabel') else 0)
    H = mt + ph + mb
    allv = [b[k] for b in boxes for k in ('min', 'max')]
    vmax = _nice_max(max([*allv, 0]))
    vmin = 0 if min([*allv, 0]) >= 0 else -_nice_max(-min(allv))
    span = (vmax - vmin) or 1
    Y = lambda v: mt + ph - ph * (v - vmin) / span      # noqa: E731

    parts = [_svg_open(W, H, 'chart-box', spec.get('title', ''))]
    for i in range(6):
        gv = vmin + span * i / 5
        y = Y(gv)
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml+pw}" y2="{y:.1f}" class="ch-grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y+4:.1f}" class="ch-tick" text-anchor="end">{_fmt(gv)}</text>')
    if _val_label(spec):
        parts.append(_axis_label(_val_label(spec)))
    slot = pw / max(len(boxes), 1)
    bw = min(slot * 0.5, 58)
    for i, b in enumerate(boxes):
        cx = ml + slot * i + slot / 2
        x = cx - bw / 2
        parts.append(f'<line x1="{cx:.1f}" y1="{Y(b["min"]):.1f}" x2="{cx:.1f}" y2="{Y(b["max"]):.1f}" class="ch-axis"/>')
        for k in ('min', 'max'):   # 수염 끝 캡
            parts.append(f'<line x1="{cx-bw/4:.1f}" y1="{Y(b[k]):.1f}" x2="{cx+bw/4:.1f}" y2="{Y(b[k]):.1f}" class="ch-axis"/>')
        top, bot = Y(b['q3']), Y(b['q1'])
        parts.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{max(bot-top,1):.1f}" '
                     f'class="ch-s{i % PALETTE_N} ch-bar"/>')
        parts.append(f'<line x1="{x:.1f}" y1="{Y(b["med"]):.1f}" x2="{x+bw:.1f}" y2="{Y(b["med"]):.1f}" class="ch-axis"/>')
        parts.append(f'<text x="{cx:.1f}" y="{Y(b["max"])-6:.1f}" class="ch-val" text-anchor="middle">{_fmt(b["med"])}</text>')
        parts.append(_mtext(cx, mt + ph + 22, cat_lines[i], 'ch-cat'))
    parts.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" class="ch-axis"/>')
    parts.append(_xlabel_at(spec, ml + pw / 2, mt + ph + 22 + nlb * LH + 4))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


# ── timeline (조사 일정) ──────────────────────────────────────
def _timeline(spec: dict) -> str:
    """구간 막대 — 연간 조사 일정, 생육단계별 조사 창(window).

    {type:'timeline', xlabel?, ticks?:[...],
     rows:[{label, start, end, group?}..], note?}

    start·end 는 같은 축의 숫자다(누적 GDD·주차·월). 달력일이 아니라 열시간
    좌표를 쓰면 지역·연차 간 발육 속도 차이가 보정된다.
    """
    rows = spec.get('rows') or spec.get('items') or []
    if not rows:
        raise _SpecError('timeline: rows 필요')
    norm = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        norm.append(dict(label=str(r.get('label') or r.get('name') or ''),
                         s=_num(r.get('start')), e=_num(r.get('end')),
                         g=str(r.get('group') or '')))
    if not norm:
        raise _SpecError('timeline: rows 형식 오류 ({label,start,end})')
    lab_w = min(max((_w(r['label']) for r in norm), default=60) + 17, 240)
    W = int(lab_w + 470)
    lab_lines = [_lines(r['label'], lab_w - 16) for r in norm]
    row_h = max(28, max(len(L) for L in lab_lines) * LH + 10)
    groups0 = []
    for r in norm:
        if r['g'] and r['g'] not in groups0:
            groups0.append(r['g'])
    mt, mr = (TOP + 4 if spec.get('ylabel') else TOP - 10), 22
    mb = 34 + (24 if spec.get('xlabel') else 0) + ((30 + _legend_h(groups0, W)) if groups0 else 0) + 6
    H = mt + row_h * len(norm) + mb
    ml = int(lab_w)
    pw = W - ml - mr
    xmin = min(r['s'] for r in norm)
    xmax = max(r['e'] for r in norm)
    xmin = 0 if xmin > 0 and xmin < (xmax - xmin) * 0.25 else xmin
    span = (xmax - xmin) or 1
    X = lambda v: ml + pw * (v - xmin) / span          # noqa: E731

    parts = [_svg_open(W, H, 'chart-timeline', spec.get('title', ''))]
    ticks = spec.get('ticks')
    if not ticks:  # 양 끝이 모두 정수인 축(연·월·주)은 정수 간격, 아니면 구간 5등분(검증 V-59)
        whole = all(float(r[k]).is_integer() for r in norm for k in ('s', 'e'))
        ticks = (_int_ticks(xmin, xmax) if whole else []) or [xmin + span * i / 5 for i in range(6)]
    for t in ticks:
        tv = _num(t)
        x = X(tv)
        parts.append(f'<line x1="{x:.1f}" y1="{mt-6}" x2="{x:.1f}" y2="{mt+row_h*len(norm)}" class="ch-grid"/>')
        parts.append(f'<text x="{x:.1f}" y="{mt+row_h*len(norm)+22:.1f}" class="ch-tick" text-anchor="middle">{_esc(t) if isinstance(t, str) else _fmt(tv)}</text>')
    groups: list[str] = []
    for i, r in enumerate(norm):
        y = mt + row_h * i + (row_h - 16) / 2
        if r['g'] and r['g'] not in groups:
            groups.append(r['g'])
        si = (groups.index(r['g']) if r['g'] in groups else i) % PALETTE_N
        x0, x1 = X(r['s']), X(r['e'])
        parts.append(f'<rect x="{x0:.1f}" y="{y:.1f}" width="{max(x1-x0,3):.1f}" height="16" '
                     f'rx="3" class="ch-s{si} ch-bar"/>')
        L = lab_lines[i]
        parts.append(_mtext(ml - 8, mt + row_h * i + row_h / 2 - (len(L) - 1) * LH / 2 + 5, L, 'ch-cat', 'end'))
    if spec.get('ylabel'):
        parts.append(_axis_label(spec['ylabel']))
    if spec.get('xlabel'):
        parts.append(f'<text x="{ml+pw/2:.1f}" y="{mt+row_h*len(norm)+44:.1f}" class="ch-axis-label" '
                     f'text-anchor="middle">{_esc(spec["xlabel"])}</text>')
    if groups:
        parts.append(_legend(groups, mt + row_h * len(norm) + 34 + (24 if spec.get('xlabel') else 0) + 16, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


# ── stacked_bar (누적막대) ────────────────────────────────────
def _stacked_bar(spec: dict) -> str:
    """누적막대 — **구성요소가 합해서 전체가 되는 경우에만.**

    {type:'stacked_bar', parts_of:'sum', categories:[...],
     series:{name:[...],...}, unit?, note?}

    `parts_of:'sum'` 을 명시하지 않으면 렌더하지 않는다. 이것은 형식이 아니라
    가드다 — 수량구성요소처럼 **곱셈으로 결합되는 지표**(수수 × 립수 × 천립중)
    를 누적막대로 그리면 높이의 합이 아무 뜻도 없는 수가 된다. 곱셈 관계는
    막대를 나란히 두거나(paired_bar) 단계별 기여를 따로 보여야 한다.
    """
    if str(spec.get('parts_of') or '').strip().lower() != 'sum':
        raise _SpecError(
            "stacked_bar: parts_of:'sum' 을 명시해야 한다 — 구성요소의 합이 전체와 같은 "
            "경우에만 쓴다. 곱셈으로 결합되는 지표(예: 수량구성요소 = 수수 × 립수 × 천립중)"
            "에는 누적막대를 쓰지 않는다(paired_bar 를 쓰라).")
    cats = spec.get('categories') or spec.get('x') or spec.get('labels') or []
    snames, series = _series_of(spec)
    if not series or len(series) < 2:
        raise _SpecError('stacked_bar: 계열 2개 이상 필요(series)')
    if any(v < 0 for s in series for v in s):
        raise _SpecError('stacked_bar: 음수 값은 누적할 수 없다')
    n = max(len(s) for s in series)
    if not cats:
        cats = [str(i + 1) for i in range(n)]
    totals = [sum(s[i] if i < len(s) else 0 for s in series) for i in range(n)]
    W = 660
    ml, mr, mt = 56, 20, TOP
    pw, ph = W - ml - mr, 260
    cat_lines = [_lines(str(cats[ci]), pw / max(n, 1) - 6) for ci in range(n)]
    nl = max(len(L) for L in cat_lines)
    xl = XL_H if spec.get('xlabel') else 0
    mb = 40 + (nl - 1) * LH + 30 + _legend_h(snames, W) + 8 + xl
    H = mt + ph + mb
    vmax = _nice_max(max([*totals, 0]))
    parts = [_svg_open(W, H, 'chart-stacked', spec.get('title', ''))]
    for i in range(6):
        gv = vmax * i / 5
        y = mt + ph - ph * i / 5
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml+pw}" y2="{y:.1f}" class="ch-grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y+4:.1f}" class="ch-tick" text-anchor="end">{_fmt(gv)}</text>')
    if _val_label(spec):
        parts.append(_axis_label(_val_label(spec)))
    slot = pw / max(n, 1)
    bw = min(slot * 0.6, 66)
    for ci in range(n):
        cx = ml + slot * ci + slot / 2
        acc = 0.0
        for si, s in enumerate(series):
            v = s[ci] if ci < len(s) else 0
            if v <= 0:
                continue
            y1 = mt + ph - ph * (acc + v) / (vmax or 1)
            y0 = mt + ph - ph * acc / (vmax or 1)
            parts.append(f'<rect x="{cx-bw/2:.1f}" y="{y1:.1f}" width="{bw:.1f}" '
                         f'height="{max(y0-y1,1):.1f}" class="ch-s{si % PALETTE_N} ch-bar"/>')
            acc += v
        parts.append(f'<text x="{cx:.1f}" y="{mt+ph-ph*acc/(vmax or 1)-6:.1f}" class="ch-val" '
                     f'text-anchor="middle">{_fmt(acc)}</text>')
        parts.append(_mtext(cx, mt + ph + 22, cat_lines[ci], 'ch-cat'))
    parts.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" class="ch-axis"/>')
    parts.append(_xlabel_at(spec, ml + pw / 2, mt + ph + 22 + nl * LH + 4))
    parts.append(_legend(snames, mt + ph + 22 + nl * LH + 12 + xl, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


# ── radar ─────────────────────────────────────────────────────
def _radar(spec: dict) -> str:
    axes = spec.get('axes') or spec.get('categories') or spec.get('x') or []
    snames, seriesvals = _series_of(spec)
    if len(axes) < 3 or not seriesvals:
        raise _SpecError('radar: axes(≥3)·series 필요')
    vmax = _num(spec.get('max')) or _nice_max(max(v for s in seriesvals for v in s) or 1)
    W = 620
    H = 510 + _legend_h(snames, W)
    cx, cy = W / 2, 250
    R = 162
    k = len(axes)
    parts = [_svg_open(W, H, 'chart-radar', spec.get('title', ''))]
    # 배경 링 4단
    for ring in range(1, 5):
        rr = R * ring / 4
        pts = []
        for i in range(k):
            ang = -math.pi / 2 + 2 * math.pi * i / k
            pts.append(f'{cx+rr*math.cos(ang):.1f},{cy+rr*math.sin(ang):.1f}')
        parts.append(f'<polygon points="{" ".join(pts)}" class="ch-grid ch-radar-ring"/>')
    # 축·라벨
    for i, ax in enumerate(axes):
        ang = -math.pi / 2 + 2 * math.pi * i / k
        ex, ey = cx + R * math.cos(ang), cy + R * math.sin(ang)
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" class="ch-grid"/>')
        lx, ly = cx + (R + 22) * math.cos(ang), cy + (R + 22) * math.sin(ang)
        anchor = 'middle'
        if math.cos(ang) > 0.3:
            anchor = 'start'
        elif math.cos(ang) < -0.3:
            anchor = 'end'
        parts.append(_mtext(lx, ly + 4, _lines(ax, 150), 'ch-cat', anchor))
    # 계열 폴리곤
    for si in range(len(snames)):
        pts = []
        for i in range(k):
            v = seriesvals[si][i] if i < len(seriesvals[si]) else 0
            rr = R * min(v / vmax, 1.0) if vmax else 0
            ang = -math.pi / 2 + 2 * math.pi * i / k
            pts.append(f'{cx+rr*math.cos(ang):.1f},{cy+rr*math.sin(ang):.1f}')
        parts.append(f'<polygon points="{" ".join(pts)}" class="ch-s{si} ch-radar-area"/>')
    parts.append(_legend(snames, 474, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


# ── heatmap ───────────────────────────────────────────────────
def _heatmap(spec: dict) -> str:
    rows = [str(r) for r in (spec.get('rows') or [])]
    cols = [str(c) for c in (spec.get('cols') or spec.get('categories') or [])]
    matrix = spec.get('matrix') or []
    if not rows or not cols or not matrix:
        raise _SpecError('heatmap: rows·cols·matrix 필요')
    flat = [_num(v) for r in matrix for v in r]
    vmin, vmax = min(flat), max(flat)
    span = (vmax - vmin) or 1
    cw, ch = 96, 46
    # 행·열 이름을 14px 로 접는다(개정_룰 69) — 열 이름은 칸 폭, 행 이름은 왼쪽 여백(최대 220)
    ml = int(min(max(_w(r) for r in rows) + 18, 220)) + 1     # int 버림으로 가장 긴 이름이 한 글자 넘어가 꺾였다
    ml = max(ml, math.ceil(max(_longest_word(r) for r in rows)) + 18)   # 낱말이 여백보다 길면 여백을 넓힌다
    row_lines = [_lines(r, ml - 18) for r in rows]
    # 열이 많으면 칸을 좁혀 본문 폭(약 680) 안에 넣는다 — 넓은 그림은 통째로 줄어 글자가 14px 아래로 보였다
    cw = int(max(56, min(cw, (670 - ml) / len(cols))))
    cw = max(cw, math.ceil(max(_longest_word(c) for c in cols)) + 8)   # 낱말이 칸보다 길면 칸을 넓힌다(끊지 않는다)
    col_lines = [_lines(c, cw - 8) for c in cols]
    head = max(len(L) for L in col_lines) * LH
    mt = (34 if spec.get('title') else 10) + head + 6
    ch = max(ch, max(len(L) for L in row_lines) * LH + 10)
    W = ml + len(cols) * cw + 10
    H = mt + len(rows) * ch + 30
    parts = [_svg_open(W, H, 'chart-heatmap', spec.get('title', ''))]
    for ci, L in enumerate(col_lines):
        parts.append(_mtext(ml + cw * ci + cw / 2, mt - 8 - (len(L) - 1) * LH, L, 'ch-cat'))
    for ri, _r in enumerate(rows):
        L = row_lines[ri]
        parts.append(_mtext(ml - 8, mt + ch * ri + ch / 2 - (len(L) - 1) * LH / 2 + 5, L, 'ch-cat', 'end'))
        for ci in range(len(cols)):
            v = _num(matrix[ri][ci]) if ri < len(matrix) and ci < len(matrix[ri]) else vmin
            t = (v - vmin) / span
            x = ml + cw * ci
            y = mt + ch * ri
            # 강도는 opacity 로 — 색은 CSS(.ch-heat) currentColor 계열
            parts.append(f'<rect x="{x+1}" y="{y+1}" width="{cw-2}" height="{ch-2}" class="ch-heat" '
                         f'fill-opacity="{0.12+0.8*t:.2f}"/>')
            # 짙은 칸(불투명도 0.6 넘음)은 흰 글자 — 진한 색 글자가 짙은 칸 위에서 대비가 모자랐다
            # 글자색은 칸 바탕과의 대비로 `_finalize`가 토큰에서 고른다(data-heat = 칸 불투명도)
            parts.append(f'<text x="{x+cw/2}" y="{y+ch/2+5}" class="ch-heatval" data-heat="{0.12+0.8*t:.2f}" '
                         f'text-anchor="middle">{_fmt(v)}</text>')
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)



# ── 덱 차트 종류 (v1.12-h3, 결정 E23-1) ───────────────────────────
# 덱 설계 파일의 시각 요소 종류(column·bar·line·stacked·stacked_bar·doughnut)를 웹 덱에서 그린다.
# 덱 `bar`(가로 막대)는 `hbar`, 덱 `stacked_bar`(가로 누적)는 `stacked_hbar`로 받는다 — c3의 `stacked_bar`
# (세로 누적 + parts_of 가드)와 이름이 겹쳐 뜻을 바꾸지 않으려고. 기존 종류의 출력은 바이트 그대로다.
def _hbar_only(spec: dict) -> str:
    """가로 막대(덱 `bar`) — 항목 이름이 짧아도 눕힌다(PPTX 가로 막대와 같은 뜻)."""
    cats = [str(c) for c in (spec.get('categories') or spec.get('x') or [])]
    snames, seriesvals = _series_of(spec)
    if not seriesvals or not any(seriesvals):
        raise _SpecError('hbar: series 필요')
    if not cats:
        cats = [str(i + 1) for i in range(max(len(s) for s in seriesvals))]
    allv = [v for s in seriesvals for v in s]
    vmax = _nice_max(max([*allv, 0]))
    vmin = -_nice_max(-min([*allv, 0])) if min([*allv, 0]) < 0 else 0.0
    return _hbars(spec, cats, snames, seriesvals, vmin, vmax, len(snames) > 1)


def _stack_parts(spec: dict, kind: str) -> tuple[list[str], list, list]:
    cats = [str(c) for c in (spec.get('categories') or spec.get('x') or [])]
    snames, series = _series_of(spec)
    if not series:
        raise _SpecError(f'{kind}: series 필요')
    if any(v < 0 for s in series for v in s):
        raise _SpecError(f'{kind}: 음수 값은 누적할 수 없다')
    n = max(len(s) for s in series)
    if not cats:
        cats = [str(i + 1) for i in range(n)]
    return cats, snames, series


def _stacked(spec: dict) -> str:
    """세로 누적 막대(덱 `stacked`) — 조각마다 값 라벨(0인 조각은 그리지 않는다), 범례.

    덱 설계 파일이 누적을 고른 것이라 c3 `stacked_bar`의 parts_of 선언은 요구하지 않는다."""
    cats, snames, series = _stack_parts(spec, 'stacked')
    n = len(cats)
    totals = [sum(s[i] if i < len(s) else 0 for s in series) for i in range(n)]
    W = 660
    ml, mr, mt = 56, 20, TOP
    pw, ph = W - ml - mr, 260
    cat_lines = [_lines(cats[ci], pw / max(n, 1) - 6) for ci in range(n)]
    nl = max(len(L) for L in cat_lines)
    H = mt + ph + 40 + (nl - 1) * LH + 30 + _legend_h(snames, W) + 8
    vmax = _nice_max(max([*totals, 0]))
    parts = [_svg_open(W, H, 'chart-stacked chart-deck', spec.get('title', ''))]
    for i in range(6):
        y = mt + ph - ph * i / 5
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml+pw}" y2="{y:.1f}" class="ch-grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y+4:.1f}" class="ch-tick" text-anchor="end">{_fmt(vmax * i / 5)}</text>')
    if _val_label(spec):
        parts.append(_axis_label(_val_label(spec)))
    slot = pw / max(n, 1)
    bw = min(slot * 0.6, 66)
    for ci in range(n):
        cx = ml + slot * ci + slot / 2
        acc = 0.0
        for si, s in enumerate(series):
            v = s[ci] if ci < len(s) else 0
            if v <= 0:
                continue
            y1 = mt + ph - ph * (acc + v) / vmax
            y0 = mt + ph - ph * acc / vmax
            parts.append(f'<rect x="{cx-bw/2:.1f}" y="{y1:.1f}" width="{bw:.1f}" '
                         f'height="{max(y0-y1,1):.1f}" class="ch-s{si % PALETTE_N} ch-bar"/>')
            parts.append(f'<text x="{cx:.1f}" y="{(y0+y1)/2+5:.1f}" class="ch-inval ch-s{si % PALETTE_N}" '
                         f'text-anchor="middle">{_fmt(v)}</text>')
            acc += v
        parts.append(_mtext(cx, mt + ph + 22, cat_lines[ci], 'ch-cat'))
    parts.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" class="ch-axis"/>')
    parts.append(_legend(snames, mt + ph + 22 + nl * LH + 12, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


def _stacked_hbar(spec: dict) -> str:
    """가로 누적 막대(덱 `stacked_bar`) — 항목 이름은 왼쪽, 조각마다 값 라벨, 범례."""
    cats, snames, series = _stack_parts(spec, 'stacked_hbar')
    n = len(cats)
    totals = [sum(s[i] if i < len(s) else 0 for s in series) for i in range(n)]
    W = 680
    lab_w = min(max(_w(ln) for c in cats for ln in c.split('\n')) + 3, 230)
    cat_lines = [_lines(c, lab_w) for c in cats]
    ml, mr, mt = int(lab_w + 14), 24, TOP
    pw = W - ml - mr
    row_hs = [max(26, len(L) * LH) + 14 for L in cat_lines]
    ph = sum(row_hs)
    H = int(mt + ph + 30 + 24 + _legend_h(snames, W) + 22)
    vmax = _nice_max(max([*totals, 0]))
    X = lambda v: ml + pw * v / vmax     # noqa: E731
    parts = [_svg_open(W, H, 'chart-stacked chart-hbar chart-deck', spec.get('title', ''))]
    for i in range(6):
        x = X(vmax * i / 5)
        parts.append(f'<line x1="{x:.1f}" y1="{mt}" x2="{x:.1f}" y2="{mt+ph}" class="ch-grid"/>')
        parts.append(f'<text x="{x:.1f}" y="{mt+ph+20}" class="ch-tick" text-anchor="middle">{_fmt(vmax * i / 5)}</text>')
    y = mt
    for ci in range(n):
        rh = row_hs[ci]
        by = y + (rh - 26) / 2
        acc = 0.0
        for si, s in enumerate(series):
            v = s[ci] if ci < len(s) else 0
            if v <= 0:
                continue
            x0, x1 = X(acc), X(acc + v)
            parts.append(f'<rect x="{x0:.1f}" y="{by:.1f}" width="{max(x1-x0,1):.1f}" height="26" '
                         f'class="ch-s{si % PALETTE_N} ch-bar"/>')
            parts.append(f'<text x="{(x0+x1)/2:.1f}" y="{by+18:.1f}" class="ch-inval ch-s{si % PALETTE_N}" '
                         f'text-anchor="middle">{_fmt(v)}</text>')
            acc += v
        L = cat_lines[ci]
        parts.append(_mtext(ml - 10, y + rh / 2 - (len(L) - 1) * LH / 2 + 5, L, 'ch-cat', 'end'))
        y += rh
    parts.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" class="ch-axis"/>')
    parts.append(_legend(snames, mt + ph + 52, W))
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


def _doughnut(spec: dict) -> str:
    """도넛(덱 `doughnut`) — 첫 계열의 항목별 몫. 조각 안 값 라벨, 오른쪽 범례(항목 이름).
    조각은 다각형으로 그린다(색은 토큰 계열색 — `_style_pass`가 싣는다)."""
    cats = [str(c) for c in (spec.get('categories') or spec.get('x') or [])]
    _names, series = _series_of(spec)
    if not series or not cats:
        raise _SpecError('doughnut: categories·series 필요')
    vals = [series[0][i] if i < len(series[0]) else 0 for i in range(len(cats))]
    if any(v < 0 for v in vals):
        raise _SpecError('doughnut: 음수 값은 몫이 될 수 없다')
    total = sum(vals) or 1.0
    leg_w = max(_w(c) for c in cats) + LEG_BOX + LEG_GAP
    R, r = 130, 74
    cx, cy = 40 + R, TOP + R
    W = int(cx + R + 40 + leg_w + 20)
    H = int(max(cy + R + 24, TOP + len(cats) * LEG_ROW + 24))
    parts = [_svg_open(W, H, 'chart-doughnut chart-deck', spec.get('title', ''))]
    acc = 0.0
    for j, v in enumerate(vals):
        if v <= 0:
            continue
        a0 = -math.pi / 2 + 2 * math.pi * acc / total
        a1 = -math.pi / 2 + 2 * math.pi * (acc + v) / total
        steps = max(2, int(abs(a1 - a0) / (math.pi / 90)) + 1)
        outer = [(cx + R * math.cos(a0 + (a1 - a0) * k / steps), cy + R * math.sin(a0 + (a1 - a0) * k / steps))
                 for k in range(steps + 1)]
        inner = [(cx + r * math.cos(a1 - (a1 - a0) * k / steps), cy + r * math.sin(a1 - (a1 - a0) * k / steps))
                 for k in range(steps + 1)]
        pts = ' '.join(f'{x:.1f},{y:.1f}' for x, y in outer + inner)
        parts.append(f'<polygon points="{pts}" class="ch-s{j % PALETTE_N} ch-bar"/>')
        am = (a0 + a1) / 2
        rm = (R + r) / 2
        parts.append(f'<text x="{cx + rm * math.cos(am):.1f}" y="{cy + rm * math.sin(am) + 5:.1f}" '
                     f'class="ch-inval ch-s{j % PALETTE_N}" text-anchor="middle">{_fmt(v)}</text>')
        acc += v
    lx = cx + R + 40
    for j, c in enumerate(cats):
        yy = TOP + 20 + j * LEG_ROW
        parts.append(f'<rect x="{lx:.1f}" y="{yy-LEG_BOX+2}" width="{LEG_BOX}" height="{LEG_BOX}" '
                     f'class="ch-s{j % PALETTE_N} ch-bar"/>')
        parts.append(f'<text x="{lx+LEG_BOX+LEG_GAP:.1f}" y="{yy+3}" class="ch-legend">{_esc(c)}</text>')
    parts.append(_note(W, H, spec.get('note', '')))
    parts.append('</svg>')
    return ''.join(parts)


_DISPATCH = {
    'bar': lambda s: _bars(s, paired=False),
    'column': lambda s: _bars(s, paired=False),
    'hbar': _hbar_only,
    'stacked': _stacked,
    'stacked_hbar': _stacked_hbar,
    'doughnut': _doughnut,
    'paired_bar': lambda s: _bars(s, paired=True),
    'grouped_bar': lambda s: _bars(s, paired=True),
    'line': _line,
    'radar': _radar,
    'heatmap': _heatmap,
    'scatter': _scatter,
    'box': _box,
    'timeline': _timeline,
    'stacked_bar': _stacked_bar,
}


# ── 마무리: 실측 확장 · 토큰 색·글꼴 속성 · 루트 ───────────────────
def _n(v: float) -> str:
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def _rgb(c: str) -> tuple[int, int, int]:
    c = str(c).lstrip('#')
    if len(c) == 3:
        c = ''.join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _lum(rgb: tuple[float, float, float]) -> float:
    def lin(v: float) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b) -> float:
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


class _Palette:
    """토큰에서 읽은 색 — 렌더러는 색 값을 갖지 않는다."""

    def __init__(self, t: Tokens) -> None:
        self.fg = t.get('color.theme.fg')
        self.mut = t.get('color.theme.mut')
        self.line = t.get('color.theme.line')
        self.sheet = t.get('color.theme.sheet')
        self.heading = t.get('color.theme.heading')
        self.on_a = t.get('color.on_accent.dark')
        self.on_b = t.get('color.on_accent.light')
        self.series = [t.get(f'color.chart.s{i}') for i in range(PALETTE_N)]

    def heat_text(self, opacity: float) -> tuple[str, bool]:
        """칸 바탕(계열 0 색을 시트색 위에 opacity로 섞은 색)과 가장 대비가 큰 글자색, 어두운 칸 여부."""
        base, sheet = _rgb(self.series[0]), _rgb(self.sheet)
        bg = tuple(opacity * b + (1 - opacity) * s for b, s in zip(base, sheet, strict=False))
        best = max((self.on_a, self.on_b, self.fg), key=lambda c: _contrast(bg, _rgb(c)))
        return best, _lum(bg) < 0.4


_SHAPES = re.compile(r'<(text|rect|line|circle|polyline|polygon)\b([^>]*?)(/?)>')
_CLASS = re.compile(r'\bclass="([^"]*)"')
_ATTR_X = re.compile(r'\bx="(-?\d+(?:\.\d+)?)"')
_ANCHOR = re.compile(r'text-anchor="(start|middle|end)"')
_HEAT = re.compile(r'\bdata-heat="([\d.]+)"')


def _style_attrs(cls: str, attrs: str, pal: _Palette) -> str:
    c = set(cls.split())
    m = re.search(r'\bch-s(\d+)', cls)
    sc = pal.series[(int(m.group(1)) if m else 0) % PALETTE_N]
    out: list[tuple[str, str]] = []
    if 'ch-title' in c:
        out += [('fill', pal.heading), ('font-weight', '700')]
    elif 'ch-axis-label' in c:
        out += [('fill', pal.mut), ('font-weight', '600')]
    elif 'ch-tick' in c or 'ch-note' in c:
        out += [('fill', pal.mut)]
    elif 'ch-val' in c:
        out += [('fill', pal.fg), ('font-weight', '600')]
    elif 'ch-cat' in c or 'ch-legend' in c:
        out += [('fill', pal.fg)]
    elif 'ch-heatval' in c:
        h = _HEAT.search(attrs)
        color, _dark = pal.heat_text(float(h.group(1))) if h else (pal.fg, False)
        out += [('fill', color), ('font-weight', '600')]
    elif 'ch-inval' in c:  # 계열색 면 안 값 라벨(덱 누적·도넛) — 면과 대비가 가장 큰 토큰 글자색
        best = max((pal.on_a, pal.on_b, pal.fg), key=lambda col: _contrast(_rgb(sc), _rgb(col)))
        out += [('fill', best), ('font-weight', '600')]
    elif 'ch-grid' in c:
        out += [('stroke', pal.line), ('stroke-width', '1')]
        if 'ch-radar-ring' in c:
            out += [('fill', 'none')]
    elif 'ch-axis' in c:
        out += [('stroke', pal.mut), ('stroke-width', '1.5')]
    elif 'ch-line-path' in c:
        out += [('stroke', sc), ('stroke-width', '2.5'), ('stroke-linejoin', 'round')]
    elif 'ch-radar-area' in c:
        out += [('fill', sc), ('fill-opacity', '0.25'), ('stroke', sc), ('stroke-width', '2')]
    elif 'ch-heat' in c:
        out += [('fill', pal.series[0])]
    elif 'ch-dot' in c and 'data-ring=' in attrs:
        out += [('fill', 'none'), ('stroke', sc), ('stroke-width', '2')]
    elif 'ch-bar' in c or 'ch-dot' in c:
        out += [('fill', sc)]
    have = set(re.findall(r'\s([\w-]+)=', ' ' + attrs))
    return ''.join(f' {k}="{v}"' for k, v in out if k not in have)


def _style_pass(body: str, pal: _Palette) -> str:
    def repl(m: re.Match) -> str:
        attrs = m.group(2)
        cm = _CLASS.search(attrs)
        if not cm:
            return m.group(0)
        return f'<{m.group(1)}{attrs}{_style_attrs(cm.group(1), attrs, pal)}{m.group(3)}>'
    return _SHAPES.sub(repl, body)


_TEXT = re.compile(r'<text\b([^>]*)>(.*?)</text>', re.S)
_TSPAN = re.compile(r'<tspan\b([^>]*)>(.*?)</tspan>', re.S)


def _extent(body: str) -> tuple[float, float]:
    """모든 글자 줄의 가로 범위 — 왼쪽 끝·오른쪽 끝(viewBox 단위). 글이 없으면 (0, 0)."""
    lo, hi = 0.0, 0.0
    seen = False
    for tm in _TEXT.finditer(body):
        attrs, inner = tm.group(1), tm.group(2)
        am = _ANCHOR.search(attrs)
        anchor = am.group(1) if am else 'start'
        bold = 1.06 if re.search(r'ch-(?:title|axis-label|val)', attrs) else 1.0
        items = [(_ATTR_X.search(sm.group(1)), sm.group(2)) for sm in _TSPAN.finditer(inner)]
        if not items:
            items = [(_ATTR_X.search(attrs), inner)]
        for xm, txt in items:
            if not xm:
                continue
            x = float(xm.group(1))
            w = _w(_html.unescape(re.sub(r'<[^>]+>', '', txt))) * bold
            a, b = {'start': (x, x + w), 'end': (x - w, x), 'middle': (x - w / 2, x + w / 2)}[anchor]
            lo, hi = (a, b) if not seen else (min(lo, a), max(hi, b))
            seen = True
    return lo, hi


def _finalize(svg: str, spec: dict, tokens: Tokens, serial: int = 1) -> str:
    m = re.match(r'<svg class="chart ([^"]*)" viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"[^>]*>', svg)
    if not m or not svg.endswith('</svg>'):
        raise _SpecError('내부 오류: SVG 루트를 읽지 못함')
    cls, W, H = m.group(1), float(m.group(2)), float(m.group(3))
    body = svg[m.end():-len('</svg>')]
    pad = 6
    lo, hi = _extent(body)
    shift = max(0, math.ceil(pad - lo))
    new_w = max(W + shift, math.ceil(hi + shift + pad))
    pal = _Palette(tokens)
    body = _style_pass(body, pal)
    if shift:
        body = f'<g transform="translate({shift},0)">{body}</g>'
    fs = max(tokens.px('fig.text_px'), tokens.px('web.size.diagram_min'))
    k = fs / BASE_FS
    if abs(k - 1) > 1e-9:
        body = f'<g transform="scale({_n(k)})">{body}</g>'
    vw, vh = _n(new_w * k), _n(H * k)
    ident = hashlib.sha1(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:10]
    if serial > 1:  # 한 쪽에 같은 명세가 또 나오면 id가 겹치지 않게 순번을 붙인다(쪽 안 등장 순서 — 결정적)
        ident = f'{ident}-{serial}'
    family = tokens.css('font.body').replace('"', "'")
    label = _esc(spec.get('title') or '차트')
    head = (f'<svg class="chart {cls}" id="chart-{ident}" viewBox="0 0 {vw} {vh}" width="{vw}" height="{vh}" '
            f'font-family="{_html.escape(family, quote=True)}" font-size="{_n(BASE_FS)}" data-text-px="{_n(fs)}" '
            f'role="img" aria-label="{label}" preserveAspectRatio="xMidYMid meet" '
            f'xmlns="http://www.w3.org/2000/svg">')
    return head + body + '</svg>'


def _build(spec, tokens: Tokens, serial: int = 1) -> str:
    if not isinstance(spec, dict):
        raise _SpecError('최상위는 객체여야 함')
    spec = _clean(spec)
    t = str(spec.get('type') or '').strip().lower()
    fn = _DISPATCH.get(t)
    if not fn:
        raise _SpecError(f'알 수 없는 type: {t!r} (지원: {", ".join(sorted(_DISPATCH))})')
    return _finalize(_grow_for_note(fn(spec)), spec, tokens, serial)


def render_chart(spec: dict, tokens: Tokens, serial: int = 1) -> str:
    """차트 명세(dict) → 인라인 SVG. 명세 오류·렌더 예외는 `render_error` 상자(HTML)를 돌려준다."""
    raw = json.dumps(spec, ensure_ascii=False, sort_keys=True, default=str)
    try:
        return _build(spec, tokens, serial)
    except _SpecError as e:
        return render_error(str(e), raw)
    except Exception as e:  # 방어 — 어떤 명세든 페이지를 깨지 않게
        return render_error(f'렌더 예외: {e}', raw)


def _cite_plain(s: str, cite) -> str:
    """글 속 원고 인용 `[REF-n]` → 링크 없는 저자-연도 글 (SVG 안 — c7 P5, F89). 목록에 없으면 「[출처 미확인]」."""
    if cite is None or 'REF-' not in s:
        return s
    from techdoc_core.renderers.cite import protect_refs, restore_plain
    protected, toks = protect_refs(s, cite)
    return restore_plain(protected, toks, cite) if toks else s


def _cite_spec(v, cite):
    """명세 속 모든 글(값·계열 이름 키)의 인용을 독자 표기로 — 제목·범례·축·각주·항목 이름."""
    if isinstance(v, str):
        return _cite_plain(v, cite)
    if isinstance(v, list):
        return [_cite_spec(x, cite) for x in v]
    if isinstance(v, dict):
        return {(_cite_plain(k, cite) if isinstance(k, str) else k): _cite_spec(x, cite)
                for k, x in v.items()}
    return v


def _caption_html(caption, cite, refs_href: str) -> str:
    """차트 명세 `caption` → `<figcaption>` (c7 P4 — 캡션 글을 버리지 않는다). 인용은 본문과 같은 링크."""
    from techdoc_core.renderers.cite import protect_refs, restore_refs
    text = str(caption).strip()
    protected, toks = protect_refs(text, cite)
    body = restore_refs(_html.escape(protected, quote=False), toks, cite, refs_href or None)
    return f'<figcaption class="chart-caption">{body}</figcaption>'


def render_chart_block(spec_json: str, tokens: Tokens, errors: list[str] | None = None,
                       serial: int = 1, *, cite=None, refs_href: str = '') -> str:
    """```chart 펜스 본문(JSON 글) → `<figure class="chart-fig">SVG<figcaption>…</figure>` 또는 오류 상자.

    errors: 주면 오류 메시지를 덧붙인다(호출자가 보고한다 — 조용히 사라지지 않게).
    cite: 인용 색인(`renderers.cite.CiteIndex`). 주면 SVG 글 속 `[REF-n]`을 링크 없는 저자-연도 글로
        (목록에 없으면 「[출처 미확인]」), 캡션 속 인용은 `refs_href` 링크로 바꾼다(c7 P5·P4).
    명세의 `caption`은 SVG 아래 `<figcaption>`으로 싣는다 — 그리지 못한 차트도 캡션은 남는다(c7 P4)."""
    try:
        spec = json.loads(spec_json, parse_float=_SrcFloat)  # 실수는 원고 글자를 지닌 채로(V-59)
    except json.JSONDecodeError as e:
        msg = f'JSON 파싱 실패({e.msg})'
        if errors is not None:
            errors.append(msg)
        return render_error(msg, spec_json)
    cap = ''
    if isinstance(spec, dict):
        caption = spec.pop('caption', None)
        if isinstance(caption, str) and caption.strip():
            cap = _caption_html(caption, cite, refs_href)
        spec = _cite_spec(spec, cite)
    out = render_chart(spec, tokens, serial)
    if out.startswith('<div class="chart-error"'):
        if errors is not None:
            errors.append(re.sub(r'<[^>]+>', '', _html.unescape(out)).strip())
        return f'<figure class="chart-fig chart-fig-error">{out}{cap}</figure>' if cap else out
    return f'<figure class="chart-fig">{out}{cap}</figure>'
