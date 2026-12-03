"""덱 IR → 웹 프레젠테이션 (v1.12-h3, 결정 E23-1).

PPTX 생성기(`pptx_builder`)와 같은 덱 IR·같은 덱 토큰에서 웹 발표 쪽 하나를 만든다::

    HtmlDeckExporter(tokens, base_dir=…, date=…).export(ir, out) -> <out>/render/deck/web/index.html

    render/deck/web/
      ├── index.html                       (장마다 <section class="slide"> — 16:9 상자 하나)
      └── assets/{tokens.css, deck.css, deck.js, img-<해시>.<확장자>}

- 토큰 CSS(`assets/tokens.css`)는 웹북과 같은 `Tokens.css_vars()`(`--tok-*`)다. deck.css·deck.js는 토큰 변수만
  쓴다(디자인 값 리터럴 lint 대상 — `scripts.check_design_literals`). `@page` 크기처럼 var()를 못 쓰는 자리는
  `$tok(이름)`을 토큰 값으로 채운다(웹북 자산과 같은 꼴).
- 유형별 배치는 PPTX와 **같은 필드 의미·같은 순서**로 HTML 격자에 놓는다(위치 수치를 베끼지 않고 같은 비율).
  쌍둥이 시험은 장 수·헤드라인·본문 글 차례·숫자 목록·숨김 장이 같은지 본다(기하 동치는 요구하지 않음).
- 장 크기는 토큰 `deck.slide.*`(13.333 x 7.5in). 화면에는 장 전체를 **배율만** 바꿔 맞춘다(글 흐름은 그대로).
  키보드(←/→·PageUp/PageDown·Space·Home/End·숫자+Enter·`n` 발표자 노트·`o` 전체 보기)·주소 `#/<번호>`는
  deck.js. 숨김 장(`hidden`)은 넘김·인쇄에서 빠진다. 인쇄는 한 장 = 한 쪽(`@page`).
- 내용을 자르거나 글자를 줄여 맞추지 않는다(E17·E18). 넘침은 `measure_overflow`가 장마다 재서 보고한다
  (Playwright 선택 — h4 V97 입력).
- 오프라인: 외부 요청 0(CDN·원격 글꼴 없음). SVG 그림은 문서에 인라인, 그 밖의 그림은 `assets/`로 복사.
  차트는 c3 `render_chart` 인라인 SVG(덱 색).
- 결정성(G13): 장 id = 내용 해시, 시각 없음(표지 기준일: `date` 인자 > `SOURCE_DATE_EPOCH` > 1980-01-01),
  UTF-8·`\\n` 줄끝.

LLM 호출 0회. python-pptx 없이 돈다.
"""
# 유형 메서드 이름은 PPTX 생성기와 같이 유형 이름 그대로(T1~T11·COVER·DIV·TOC) — 대조하며 읽기 쉽게
# ruff: noqa: N802
from __future__ import annotations

import hashlib
import html as _html
import json
import math
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from techdoc_core.deck.measure import runs
from techdoc_core.deck.spec import (
    HOT_MEANINGS,
    TONE_SEQ,
    legacy_palette,
    tone_class,
    tone_css,
    tone_fill,
    tone_meaning,
    tone_seqs,
)
from techdoc_core.design.tokens import Token, Tokens
from techdoc_core.plan.trace import DECK_IR
from techdoc_core.renderers.charts import render_chart

__all__ = ["DECK_WEB_DIR", "HtmlDeckExporter", "deck_web_index", "measure_overflow"]

# `<out>/render/deck/web/` — IR(`render/deck/deck.json`)과 같은 폴더 아래
DECK_WEB_DIR = DECK_IR.parent / "web"
ASSETS_DIR = Path(__file__).resolve().parents[1] / "renderers" / "assets"
_TOK_FILL = re.compile(r"\$tok\(([a-z0-9_.-]+)\)")
_BR = re.compile(r"<br\s*/?>", re.I)
_HEX = re.compile(r"^(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

# 색 이름 → CSS 클래스 `tone-<뜻>` — `spec.tone_class`/`tone_tokens` 한 길(PPTX와 같은 토큰, 검증 F4 V-58).
# 색을 적지 않은 칸의 기본 차례는 `spec.tone_seqs`(PPTX와 같음) — 첫 칸 장식색, 나머지 중립
# 매트릭스 칸 상태 → 앞에 붙는 기호(PPTX와 같음). 색은 deck.css `st-<상태>`
_MARK = {"done": "✔ ", "doing": "▶ "}
_STATES = ("done", "hi", "doing", "mid", "risk", "info", "todo", "lo", "na", "plain")
# 덱 차트 종류 → c3 차트 종류
_CHART = {"column": "column", "bar": "hbar", "line": "line", "stacked": "stacked",
          "stacked_bar": "stacked_hbar", "doughnut": "doughnut"}
_CRUMB_SEP = f" {chr(0x203A)} "
# 차트 계열색 = PPTX 차트 계열색 차례(덱 색, `spec.tone_seqs`) — 웹북 차트 팔레트를 덱 토큰으로 덮는다
_HL_BAR = re.compile(r'(<(?:rect|circle)\b[^>]*class="ch-s0 ch-(?:bar|dot)"[^>]*?)\sfill="[^"]*"')
# 강조(highlight)를 칠하는 차트 — PPTX(`chart`)가 첫 계열 점을 칠하는 종류와 같다(F4 재검토 사소 ①). 도넛은 PPTX도
# 조각마다 범주색이라 칠하지 않는다. 누적은 첫 계열 조각, 선은 첫 계열 점 표지.
_HL_KINDS = ("column", "hbar", "stacked", "stacked_hbar", "line")
_CHART_THEME = {"fg": "text", "mut": "muted", "line": "border", "sheet": "bg", "heading": "heading"}


def deck_web_index(out_dir: str | Path) -> Path:
    return Path(out_dir) / DECK_WEB_DIR / "index.html"


def _default_date() -> str:
    """표지 기준일 기본값 — `SOURCE_DATE_EPOCH` 날짜, 없으면 1980-01-01(PPTX 생성기와 같음, 오늘을 쓰지 않음)."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.strip().lstrip("-").isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc).date().isoformat()
    return "1980-01-01"


def _e(s: Any) -> str:
    return _html.escape("" if s is None else str(s), quote=True)


def _t(s: Any) -> str:
    """글 → HTML — `**굵게**`는 <strong>, `<br>`은 줄바꿈. 나머지는 이스케이프."""
    out: list[str] = []
    for k, seg in enumerate(_BR.split("" if s is None else str(s))):
        if k:
            out.append("<br>")
        for txt, bold in runs(seg):
            e = _html.escape(txt, quote=False)
            out.append(f"<strong>{e}</strong>" if bold else e)
    return "".join(out)


def _pad(row: Any, n: int, fill: list) -> list:
    return ([*list(row), *fill])[:n]


def _tone(name: Any, i: int = 0, seq: tuple[str, ...] | list[str] = TONE_SEQ) -> str:
    """`tone-<뜻>` 클래스. 색을 적었고 회색이 아닌 뜻이면 ` hot`(굵은 테두리 — 흑백에서도 가르는 단서, V-58)."""
    if name:
        return tone_class(name) + (" hot" if tone_meaning(name) in HOT_MEANINGS else "")
    return tone_class(seq[i % len(seq)])


def _emph_cls(em: dict | None, slot: str, idx: Any = True) -> str:
    """강조 칸이 이 자리면 ` emph tone-<뜻>`(뜻 없으면 ` emph`), 아니면 빈 글."""
    if not em or em.get(slot) != idx:
        return ""
    return " emph" + (f" {tone_class(em['tone'])}" if em.get("tone") else "")


def _num_text(val: Any, unit: str, *, one_decimal: bool) -> str:
    if isinstance(val, float):
        return f"{val:,.1f}{unit}" if one_decimal else f"{val:.1f}{unit}"
    return f"{val:,}{unit}"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _asset_text(name: str, t: Tokens) -> str:
    src = (ASSETS_DIR / name).read_bytes().decode("utf-8").replace("\r\n", "\n")
    return _TOK_FILL.sub(lambda m: t.css(m.group(1)), src)


def _chart_tokens(t: Tokens, series0: str | None = None) -> Tokens:
    """차트용 토큰 — 계열색·글자색을 덱 색으로(PPTX 차트와 같은 색 차례 `spec.tone_seqs`). 나머지는 그대로.
    `series0`: 첫 계열 색 토큰 이름(차트 `tone`의 뜻 색, V-58)."""
    chart_series = tone_seqs(t)[2]
    entries = {n: t.token(n) for n in sorted(t.names())}

    def put(name: str, src: str) -> None:
        if name in entries and src in entries:
            old, s = entries[name], entries[src]
            entries[name] = Token(name, s.value, old.unit, old.cls, old.why, s.layer)

    for i, n in enumerate(chart_series):
        put(f"color.chart.s{i}", f"deck.color.{n}")
    if series0:
        put("color.chart.s0", series0)
    for web, deck in _CHART_THEME.items():
        put(f"color.theme.{web}", f"deck.color.{deck}")
    put("font.body", "deck.font.body")
    return Tokens(entries, theme=t.theme)


class HtmlDeckExporter:
    """덱 토큰으로 덱 IR을 웹 발표 쪽으로 그린다. `base_dir`: 그림 상대 경로의 기준 폴더(보통 deck.yaml 폴더)."""

    def __init__(self, tokens: Tokens, *, base_dir: str | Path = ".", date: str | None = None) -> None:
        self.t = tokens
        self.base_dir = Path(base_dir)
        self.date = date or _default_date()
        self.warnings: list[dict[str, str]] = []
        self._chart_tok = _chart_tokens(tokens)
        # 색을 적지 않은 칸의 기본 차례(PPTX와 같음, `spec.tone_seqs`) · 교환 도식 두 편의 기본
        self._seq, self._card_seq, _series = tone_seqs(tokens)
        self._xdef = ("green", "blue") if legacy_palette(tokens) else ("accent", "neutral")

    # ── 상태 ──

    def _reset(self, d: dict[str, Any]) -> None:
        self.warnings = []
        self.sid = ""
        opts = d.get("options") or {}
        self.title = str(d.get("title", ""))
        self.org = str(d.get("org", ""))
        self.version = str(d.get("version", ""))
        self.label = str(d.get("label", "내부 검토용"))
        self.cover = dict(d.get("cover") or {})
        self.show_source = bool(opts.get("show_source", True))
        self.images: dict[str, Path] = {}
        self.chart_seen: dict[str, int] = {}

    def warn(self, kind: str, msg: str) -> None:
        self.warnings.append({"slide_id": self.sid, "kind": kind, "msg": msg})

    # ── 부품 ──

    def _bullets(self, items: list, cls: str = "", em: dict | None = None) -> str:
        lis = ""
        for k, it in enumerate(items or [], 1):
            ec = _emph_cls(em, "bullet", k).strip()
            lis += (f'<li class="{ec}">' if ec else "<li>") + f"{_t(it)}</li>"
        return f'<ul class="bl{(" " + cls) if cls else ""}">{lis}</ul>'

    def _chart(self, v: dict) -> str:
        kind = _CHART.get(str(v.get("kind", "column")), "column")
        # 계열은 [{name, values}] 목록으로 넘긴다 — 같은 이름 계열도 덮어쓰지 않고, 화면 글은 원래 이름 그대로
        series = [{"name": str(name), "values": list(vals)}
                  for name, vals in (_pad(row, 2, ["", []]) for row in v.get("series") or [])]
        spec: dict[str, Any] = {"type": kind, "categories": [str(c) for c in v.get("categories") or []],
                                "series": series}
        if kind == "line":
            spec["labels"] = True
        key = json.dumps(spec, sort_keys=True, ensure_ascii=False)
        self.chart_seen[key] = self.chart_seen.get(key, 0) + 1
        tok = self._chart_tok
        hl = v.get("highlight")
        # 차트 `tone` — 강조 막대가 없으면 첫 계열 막대 면을 그 뜻 색으로(PPTX와 같은 `spec.tone_fill`, V-58)
        if v.get("tone") and hl is None:
            tok = _chart_tokens(self.t, series0=tone_fill(v["tone"]))
        svg = render_chart(spec, tok, self.chart_seen[key])
        if svg.startswith('<div class="chart-error"'):
            self.warn("chart", re.sub(r"<[^>]+>", "", _html.unescape(svg)).strip())
        elif isinstance(hl, int) and not isinstance(hl, bool) and kind in _HL_KINDS:
            svg = self._highlight(svg, hl, len(spec["categories"]), v.get("tone"))
        return f'<div class="vchart">{svg}</div>'

    def _highlight(self, svg: str, hl: int, ncat: int, tone: Any) -> str:
        """강조 막대(highlight) — PPTX와 같이 첫 계열의 그 막대만 뜻 색(`tone_fill`, 뜻 없으면 장식색), 나머지는
        차트 회색. 첫 계열 막대는 범주 차례로 그려진다(범례 상자는 막대 뒤)."""
        hot = str(self.t.get(tone_fill(tone) if tone else "deck.color.ornament"))
        grey = str(self.t.get("deck.color.neutral"))
        k = -1

        def repl(m: re.Match) -> str:
            nonlocal k
            k += 1
            if k >= ncat:
                return m.group(0)
            return f'{m.group(1)} fill="{hot if k == hl else grey}"'
        return _HL_BAR.sub(repl, svg)

    def _image(self, src: Any, cls: str = "fig") -> str:
        p = Path(str(src))
        if not p.is_absolute():
            p = self.base_dir / p
        if not p.is_file():
            self.warn("missing_image", f"그림 없음 {src}")
            return f'<div class="{cls} missing" role="img">그림 없음 {_e(src)}</div>'
        data = p.read_bytes()
        if p.suffix.lower() == ".svg":
            text = data.decode("utf-8").replace("\r\n", "\n")
            text = re.sub(r"<\?xml[^>]*\?>|<!DOCTYPE[^>]*>|<!--.*?-->", "", text, flags=re.S).strip()
            return f'<div class="{cls}">{text}</div>'
        name = f"img-{hashlib.sha1(data).hexdigest()[:10]}{p.suffix.lower()}"
        self.images[name] = p
        return f'<div class="{cls}"><img src="assets/{name}" alt=""></div>'

    def _table(self, header: list, rows: list, widths: list | None = None, cls: str = "vtable",
               em: dict | None = None) -> str:
        cols = ""
        if widths and len(widths) == len(header) and sum(widths) > 0:
            tot = float(sum(widths))
            cols = "<colgroup>" + "".join(f'<col style="width:{w / tot * 100:.2f}%">' for w in widths) \
                + "</colgroup>"

        def cell(tag: str, c: Any, j: int) -> str:
            ec = _emph_cls(em, "col", j).strip()
            return (f'<{tag} class="{ec}">' if ec else f"<{tag}>") + f"{_t(c)}</{tag}>"

        head = "".join(cell("th", c, j) for j, c in enumerate(header, 1))
        body = ""
        for i, r in enumerate(rows, 1):
            rc = _emph_cls(em, "row", i).strip()
            body += ((f'<tr class="{rc}">' if rc else "<tr>")
                     + "".join(cell("td", c, j) for j, c in enumerate(r, 1)) + "</tr>")
        return f'<table class="{cls}">{cols}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'

    def _visual(self, v: dict, style: str = "") -> str:
        """시각 요소 하나 — 제목 · 본문 · 주석(PPTX `draw_visual`과 같은 종류·필드)."""
        kind = str(v.get("kind", "column"))
        inner = ""
        if kind in _CHART:
            inner = self._chart(v)
        elif kind == "table":
            inner = self._table(v["header"], v["rows"], v.get("widths"))
        elif kind == "steps":
            st = v["steps"]
            inner = '<div class="vsteps">' + "".join(
                f'<div class="step"><span class="lab">{_t(lab)}</span><span class="val">{_t(val)}</span></div>'
                + ('<span class="arrow" aria-hidden="true"></span>' if k < len(st) - 1 else "")
                for k, (lab, val) in enumerate(_pad(r, 2, ["", ""]) for r in st)) + "</div>"
        elif kind == "kpis":
            inner = '<div class="vkpis">' + "".join(
                f'<div class="kpi {_tone(row[3] if len(row) > 3 else None, k, self._seq)}">'
                f'<span class="lab">{_t(lab)}</span><span class="val">{_t(val)}</span>'
                + (f'<span class="sub">{_t(sub)}</span>' if sub else "") + "</div>"
                for k, row in enumerate(v["items"]) for lab, val, sub in [_pad(row, 3, ["", "", ""])]) + "</div>"
        elif kind == "boxes":
            inner = '<div class="vboxes">' + "".join(
                f'<div class="vbox"><span class="ttl">{_t(t)}</span>'
                + (f'<span class="body">{_t(b)}</span>' if b else "") + "</div>"
                for t, b in (_pad(r, 2, ["", ""]) for r in v["items"])) + "</div>"
        elif kind == "image":
            inner = self._image(v["src"])
        elif kind == "bars":
            it = v["items"]
            mx = v.get("max") or max(r[1] for r in it) or 1
            unit = v.get("unit", "")
            hl = v.get("highlight_first", True)
            inner = '<div class="vbars">' + "".join(
                f'<div class="brow{" top" if j == 0 and hl else ""}"><span class="lab">{_t(lab)}</span>'
                f'<span class="val">{_e(_num_text(val, unit, one_decimal=True))}</span>'
                f'<span class="track"><span class="fill" style="width:{max(0.0, min(100.0, val / mx * 100)):.2f}%">'
                "</span></span></div>"
                for j, (lab, val) in enumerate(it)) + "</div>"
        elif kind == "stages":
            cols = v.get("cols", ["0단계", "1단계", "2단계", "3단계"])
            head = '<span class="name"></span>' + "".join(f'<span class="col">{_t(c)}</span>' for c in cols)
            rows = ""
            for name, stg, lab in v["items"]:
                cells = "".join(
                    f'<span class="cell {"got" if j < stg else ("now" if j == stg else "todo")}"></span>'
                    for j in range(len(cols)))
                rows += (f'<div class="srow"><span class="name">{_t(name)}</span>{cells}'
                         f'<span class="lab{" now" if stg >= 0 else ""}">{_t(lab)}</span></div>')
            legend = "".join(f'<span class="lg {c}">{t}</span>'
                             for c, t in (("got", "확보"), ("now", "진행 중"), ("todo", "착수 전")))
            inner = (f'<div class="vstages" style="--cols:{len(cols)}"><div class="srow head">{head}</div>'
                     f'{rows}<div class="legend">{legend}</div></div>')
        elif kind in ("bullets", "text"):
            inner = self._bullets(v.get("items") or v.get("bullets") or [], "small")
        elif kind == "matrix":
            inner = self._matrix(v)
        elif kind == "timeline":
            inner = self._timeline(v)
        elif kind == "gantt":
            inner = self._gantt(v)
        elif kind in ("flow", "tiers", "tree", "exchange"):
            inner = self._diagram(dict(v, kind=kind))
        else:
            self.warn("visual", f"모르는 시각 요소 종류 {kind!r}")
            inner = f'<div class="missing">모르는 시각 요소 {_e(kind)}</div>'
        title = f'<div class="vis-title">{_t(v["title"])}</div>' if v.get("title") else ""
        note = f'<div class="vis-note">{_t(v["note"])}</div>' if v.get("note") else ""
        st = f' style="{style}"' if style else ""
        return f'<div class="vis vis-{_e(kind)}"{st}>{title}<div class="vis-body">{inner}</div>{note}</div>'

    def _matrix(self, v: dict) -> str:
        cols = v["cols"]
        head = '<span class="mlab"></span>' + "".join(f'<span class="mcol">{_t(c)}</span>' for c in cols)
        rows = ""
        for row in v["rows"]:
            label, cells = row[0], row[-1]
            sub = row[1] if len(row) == 3 else ""
            lab = f'<span class="mlab"><strong>{_t(label)}</strong>' \
                  + (f'<span class="sub">{_t(sub)}</span>' if sub else "") + "</span>"
            cs = ""
            for cell in cells:
                st, t = cell if isinstance(cell, list) else ["plain", cell]
                st = st if st in _STATES else "plain"
                cs += f'<span class="mcell st-{st}">{_e(_MARK.get(st, ""))}{_t(t)}</span>'
            rows += f'<div class="mrow">{lab}{cs}</div>'
        legend = ""
        if v.get("legend"):
            legend = '<div class="legend">' + "".join(
                f'<span class="lg st-{st if st in _STATES else "plain"}">'
                f'{_e((_MARK.get(st, "") + str(lab)).strip())}</span>' for st, lab in v["legend"]) + "</div>"
        return (f'<div class="vmatrix" style="--cols:{len(cols)}"><div class="mrow head">{head}</div>'
                f"{rows}{legend}</div>")

    def _timeline(self, v: dict) -> str:
        per = v["periods"]
        shades = v.get("shades")
        style = f"--cols:{len(per)}"
        if shades:  # 시각 요소가 정한 음영(설계 파일 값) — 토큰 음영 대신. hex만 싣는다(속성 주입 막음)
            for i, c in enumerate(shades):
                h = str(c).strip().lstrip("#")
                if _HEX.match(h):
                    style += f";--deck-shade-{i}:#{h.lower()}"
                else:
                    self.warn("visual", f"타임라인 shades[{i}] 값 {str(c)[:20]!r}이 hex 색이 아님 — 건너뜀")
        nshade = len(shades) if shades else len(self.t.get("deck.timeline_shades") or [1])
        head = '<span class="tlab"></span>' + "".join(f'<span class="tper">{_t(p)}</span>' for p in per)
        rows = ""
        for name, cells in v["lanes"]:
            cs = ""
            for j, c in enumerate(cells):
                if not c:
                    cs += '<span class="tcell empty"></span>'
                    continue
                multi = len(cells) > 1
                cls = f"sh-{min(j, nshade - 1)}" if multi else "soft"
                if multi and j >= 2:
                    cls += " dark"
                if j == len(cells) - 1:
                    cls += " last"
                cs += f'<span class="tcell {cls}">{_t(c)}</span>'
            rows += f'<div class="trow"><span class="tlab">{_t(name)}</span>{cs}</div>'
        return f'<div class="vtimeline" style="{style}"><div class="trow head">{head}</div>{rows}</div>'

    def _gantt(self, v: dict) -> str:
        years = [str(a) for a in v["years"]]
        n = len(years)
        head = '<span class="glab"></span>' + "".join(
            f'<span class="gyear" style="grid-column:{j + 2}">{_e(y)}</span>' for j, y in enumerate(years))
        rows = ""
        for name, bars in v["rows"]:
            bs = ""
            for bar in bars:
                a, b = str(bar[0]), str(bar[1])
                kd = bar[2] if len(bar) > 2 else "build"
                kd = kd if kd in ("build", "operate") else "plan"
                lab = bar[3] if len(bar) > 3 else ""
                if a not in years or b not in years:
                    self.warn("overflow_pred", f"간트 연도 범위 밖: {name} {a}~{b}")
                    continue
                i0, i1 = years.index(a), years.index(b)
                bs += (f'<span class="gbar g-{kd}" style="grid-column:{i0 + 2} / {i1 + 3}">'
                       f"{_t(lab)}</span>")
            rows += f'<div class="grow"><span class="glab">{_t(name)}</span>{bs}</div>'
        legend = ""
        if v.get("legend", True):
            legend = '<div class="legend">' + "".join(
                f'<span class="lg g-{k}">{t}</span>'
                for k, t in (("build", "구축"), ("operate", "운영"), ("plan", "준비·검토"))) + "</div>"
        return (f'<div class="vgantt" style="--cols:{n}"><div class="grow head">{head}</div>'
                f"{rows}{legend}</div>")

    def _diagram(self, v: dict) -> str:
        kind = v["kind"]
        if kind == "flow":
            st = v["steps"]
            out = []
            for k, row in enumerate(st):
                t, b = _pad(row, 2, ["", ""])
                tone = _tone(row[2] if len(row) > 2 else None)
                body = self._bullets(b, "small") if isinstance(b, list) else \
                    (f'<p class="body">{_t(b)}</p>' if b else "")
                out.append(f'<div class="fstep {tone}"><span class="ttl">{_t(t)}</span>{body}</div>')
                if k < len(st) - 1:
                    out.append('<span class="chev" aria-hidden="true"></span>')
            return f'<div class="dflow" style="--n:{len(st)}">{"".join(out)}</div>'
        if kind == "tiers":
            out = []
            for k, row in enumerate(v["layers"]):
                lab, body = _pad(row, 2, ["", ""])
                tone = _tone(row[2] if len(row) > 2 else None, k, self._seq)
                inner = self._bullets(body, "small") if isinstance(body, list) else f"<p>{_t(body)}</p>"
                out.append(f'<div class="tier {tone}"><span class="tl">{_t(lab)}</span>'
                           f'<div class="tb">{inner}</div></div>')
            return f'<div class="dtiers">{"".join(out)}</div>'
        if kind == "tree":
            return self._tree(v)
        if kind == "exchange":
            return self._exchange(v)
        self.warn("visual", f"모르는 도식 종류 {kind!r}")
        return f'<div class="missing">모르는 도식 {_e(kind)}</div>'

    def _tree(self, v: dict) -> str:
        r = _pad(v["root"], 3, ["", "", ""])
        root = (f'<div class="troot"><span class="tag">{_t(r[0])}</span><span class="name">{_t(r[1])}</span>'
                + (f'<span class="sub">{_t(r[2])}</span>' if r[2] else "") + "</div>")
        lv = v["level"]
        groups: dict[int, list] = {}
        for row in v.get("children", []):
            groups.setdefault(int(row[0]), []).append(row[1:])
        levels = "".join(f'<div class="tlevel"><span class="tag">{_t(tag)}</span>'
                         f'<span class="name">{_t(name)}</span></div>'
                         for tag, name in (_pad(row, 2, ["", ""]) for row in lv))
        # 자식은 부모 칸 아래 — PPTX처럼 부모가 처음 나온 차례로 싣는다(글 차례가 같게)
        kids = ""
        for p, items in groups.items():
            if not 1 <= p <= len(lv):  # 단계 수를 넘는 부모 번호 — 버리지 않고 마지막 칸 아래에 싣는다
                self.warn("visual", f"체계도 자식의 부모 번호 {p}가 단계 수({len(lv)})를 넘음")
            col = min(max(p, 1), len(lv))
            kids += f'<div class="tkids" style="grid-column:{col}">' + "".join(
                f'<div class="tkid"><span class="ttl">{_t(t)}</span>'
                + (f'<span class="sub">{_t(sub)}</span>' if sub else "") + "</div>"
                for t, sub in (_pad(it, 2, ["", ""]) for it in items)) + "</div>"
        band = v.get("band")
        bh = (f'<div class="tband"><strong>{_t(band[0])}</strong> — {_t(band[1])}</div>' if band else "")
        return (f'<div class="dtree" style="--n:{len(lv)}">{root}<div class="tlevels">{levels}</div>'
                + (f'<div class="tkidsrow">{kids}</div>' if kids else "") + f"{bh}</div>")

    def _side(self, side: list, default: str) -> str:
        t, sub, items, col = _pad(side, 4, ["", "", [], None])
        return (f'<div class="xside {_tone(col, 0, [default])}"><span class="ttl">{_t(t)}</span>'
                + (f'<span class="sub">{_t(sub)}</span>' if sub else "")
                + (self._bullets(items, "small") if items else "") + "</div>")

    def _give(self, item: list, col: str | None, direction: str, default: str) -> str:
        lab, desc = _pad(item, 2, ["", ""])
        return (f'<div class="xgive {direction} {_tone(col, 0, [default])}"><span class="arrowbox">{_t(lab)}</span>'
                + (f'<span class="desc">{_t(desc)}</span>' if desc else "") + "</div>")

    def _exchange(self, v: dict) -> str:
        # 색을 적지 않은 두 편의 기본: 왼쪽 장식색 · 오른쪽 중립(원본 꼴 테마면 원본 차례 — PPTX와 같음)
        xl, xr = self._xdef
        lc = _pad(v["left"], 4, ["", "", [], None])[3]
        rc = _pad(v["right"], 4, ["", "", [], None])[3]
        mid = ""
        if v.get("to_right"):
            mid += self._give(v["to_right"], lc, "to-right", xl)
        if v.get("to_left"):
            mid += self._give(v["to_left"], rc, "to-left", xr)
        # 글 차례는 PPTX와 같게(왼쪽 상자 → 오른쪽 상자 → 화살표), 자리는 격자 칸으로(가운데가 화살표)
        top = (f'<div class="xtop">{self._side(v["left"], xl)}{self._side(v["right"], xr)}'
               f'<div class="xmid">{mid}</div></div>')
        pg = v.get("progress")
        if not pg:
            return f'<div class="dexchange">{top}</div>'
        cols = pg["cols"]
        lanes = pg.get("lanes", [])
        head = '<span class="plab"></span>' + "".join(
            f'<span class="pcol" style="grid-column:{k + 2}">{_t(c)}</span>' for k, c in enumerate(cols))
        rows = ""
        for i, ln in enumerate(lanes):
            name, a0, a1, col, txt = _pad(ln, 5, ["", 0, 0, None, ""])
            tone = _tone(col, 0, ["accent"])
            rows += (f'<span class="plab {tone}" style="grid-row:{i + 2}">{_t(name)}</span>'
                     f'<span class="pbar {tone}" style="grid-row:{i + 2};grid-column:{int(a0) + 2} / '
                     f'{int(a1) + 3}">{_t(txt)}</span>')
        merge = pg.get("merge")
        if merge:
            rows += (f'<span class="pmerge" style="grid-row:2 / {len(lanes) + 2};grid-column:'
                     f'{int(merge[0]) + 2} / {len(cols) + 2}">{_t(merge[1])}</span>')
        prog = (f'<div class="xprog" style="--cols:{len(cols)};--rows:{max(1, len(lanes))}">'
                f"{head}{rows}</div>")
        return f'<div class="dexchange has-prog">{top}{prog}</div>'

    # ── 장 골격 ──

    def _header(self, sp: dict) -> str:
        chap = f'<span class="sl-chap">{_t(sp.get("chap", ""))}</span>' if sp.get("chap") else \
            '<span class="sl-chap empty"></span>'
        if sp.get("item"):
            crumb = ('<span class="sl-crumb has-item">' + (f'{_t(sp["crumb"])}{_e(_CRUMB_SEP)}'
                     if sp.get("crumb") else "") + f'<span class="sl-item">{_t(sp["item"])}</span></span>')
        else:
            crumb = f'<span class="sl-crumb">{_t(sp.get("crumb", ""))}</span>'
        badge = f'<span class="sl-badge">{_t(sp["badge"])}</span>' if sp.get("badge") else ""
        return f'<header class="sl-top">{chap}{crumb}{badge}</header>'

    def _footer(self, sp: dict, n: int) -> str:
        src = ""
        if sp.get("refs"):
            rf = sp["refs"] if isinstance(sp["refs"], str) else " · ".join(str(x) for x in sp["refs"])
            src = rf if rf.startswith("예시") else f"자료  {rf}"
        elif sp.get("source") and self.show_source:
            src = f"출처  {sp['source']}"
        return (f'<footer class="sl-foot"><span class="sl-src">{_t(src)}</span>'
                f'<span class="sl-pg">{_e(self.label)} · {_e(self.version)}   {n}</span></footer>')

    def _base(self, sp: dict, n: int, main: str, cls: str = "") -> str:
        em = sp.get("emphasis") or {}
        tk = f" {tone_class(em['tone'])}" if em.get("takeaway") and em.get("tone") else ""
        take = (f'<div class="sl-takeaway{tk}">{_t(sp["takeaway"])}</div>' if sp.get("takeaway") else "")
        return (self._header(sp)
                + f'<h2 class="sl-headline" data-fit="headline">{_t(sp.get("headline", ""))}</h2>'
                + f'<div class="sl-body" data-fit="body"><div class="sl-main {cls}">{main}</div>{take}</div>'
                + self._footer(sp, n))

    # ── 유형 (PPTX 생성기와 같은 필드·같은 차례) ──

    def T1(self, sp: dict, n: int) -> str:
        side = sp.get("side")
        em = sp.get("emphasis")
        lead = f'<p class="lead{_emph_cls(em, "lead")}">{_t(sp["lead"])}</p>' if sp.get("lead") else ""
        col = f'<div class="col-text">{lead}{self._bullets(sp.get("bullets", []), em=em)}</div>'
        if side:
            col += f'<div class="col-side">{self._visual(side)}</div>'
        return self._base(sp, n, col, "t1" + (" has-side" if side else ""))

    def _ratio_style(self, prop: str, vis: list, ratios: list | None) -> str:
        r = ratios or [1] * len(vis)
        r = [float(x) for x in r[:len(vis)]] + [1.0] * max(0, len(vis) - len(r))
        return f"{prop}:" + " ".join(f"{x:g}fr" for x in r)

    def T2(self, sp: dict, n: int) -> str:
        vis = sp.get("visuals") or []
        ratios = sp.get("ratios")
        if ratios and len(ratios) < len(vis):  # PPTX와 같이 짧은 쪽에 맞춘다
            vis = vis[:len(ratios)]
        right = "".join(self._visual(v) for v in vis)
        main = (f'<div class="col-text">{self._bullets(sp.get("bullets", []), em=sp.get("emphasis"))}</div>'
                f'<div class="col-vis" style="{self._ratio_style("grid-template-rows", vis, ratios)}">'
                f"{right}</div>")
        return self._base(sp, n, main, "t2")

    def T3(self, sp: dict, n: int) -> str:
        cards = sp["cards"]
        em = sp.get("emphasis") or {}
        cs = ""
        for k, row in enumerate(cards):
            lab, val, sub = _pad(row, 3, ["", "", ""])
            hit = em.get("card") == k + 1
            tone = _tone(em["tone"] if hit and em.get("tone") else (row[3] if len(row) > 3 else None),
                         k, self._card_seq)
            if hit and " hot" not in tone:  # 강조 칸 — 회색 뜻이어도 굵은 테두리(흑백 단서, V-58)
                tone += " hot"
            cs += (f'<div class="kcard {tone}">'
                   f'<span class="lab">{_t(lab)}</span><span class="val">{_t(val)}</span>'
                   f'<span class="sub">{_t(sub)}</span></div>')
        vis = sp.get("visuals") or []
        ratios = sp.get("ratios")
        if ratios and len(ratios) < len(vis):
            vis = vis[:len(ratios)]
        vh = ""
        if vis:
            vh = (f'<div class="row-vis" style="{self._ratio_style("grid-template-columns", vis, ratios)}">'
                  + "".join(self._visual(v) for v in vis) + "</div>")
        main = f'<div class="row-cards" style="--n:{len(cards)}">{cs}</div>{vh}'
        return self._base(sp, n, main, "t3" + (" has-vis" if vis else ""))

    def T4(self, sp: dict, n: int) -> str:
        t = sp["table"]
        em = sp.get("emphasis")
        lead = f'<p class="lead small{_emph_cls(em, "lead")}">{_t(sp["lead"])}</p>' if sp.get("lead") else ""
        return self._base(sp, n, lead + self._table(t["header"], t["rows"], t.get("widths"), "vtable big", em),
                          "t4")

    def T5(self, sp: dict, n: int) -> str:
        dg = sp["diagram"]
        note = f'<p class="note">※ {_t(dg["note"])}</p>' if dg.get("note") else ""
        return self._base(sp, n, self._diagram(dg) + note, "t5")

    def T6(self, sp: dict, n: int) -> str:
        return self._base(sp, n, self._matrix(sp["matrix"]), "t6")

    def T7(self, sp: dict, n: int) -> str:
        body = self._gantt(sp["gantt"]) if "gantt" in sp else self._timeline(sp["timeline"])
        note = f'<p class="note">※ {_t(sp["note"])}</p>' if sp.get("note") else ""
        return self._base(sp, n, body + note, "t7")

    def T8(self, sp: dict, n: int) -> str:
        items = sp.get("bullets") or []
        main = f'<div class="col-chart">{self._visual(dict(sp["chart"]))}</div>'
        if items:
            main += f'<div class="col-text">{self._bullets(items, "mid", sp.get("emphasis"))}</div>'
        return self._base(sp, n, main, "t8" + (" has-text" if items else ""))

    def T9(self, sp: dict, n: int) -> str:
        cards = []
        for c in sp["cards"]:
            tone = _tone(c.get("tone"), 0)
            inner = f'<span class="ttl">{_t(c["title"])}</span>'
            if c.get("sub"):
                inner += f'<span class="sub">{_t(c["sub"])}</span>'
            if c.get("items"):
                it = c["items"]
                unit = c.get("unit", "%")
                mx = c.get("max") or max(v for _, v in it) * 1.0
                mx = max(mx, 100) if unit == "%" else mx
                inner += '<div class="vbars">' + "".join(
                    f'<div class="brow{" top" if j == 0 else ""}"><span class="lab">{_t(lab)}</span>'
                    f'<span class="val">{_e(_num_text(val, unit, one_decimal=False))}</span>'
                    f'<span class="track"><span class="fill" style="width:'
                    f'{max(0.0, min(100.0, val / (mx or 1) * 100)):.2f}%"></span></span></div>'
                    for j, (lab, val) in enumerate(it)) + "</div>"
            elif c.get("bullets"):
                inner += self._bullets(c["bullets"], "small")
            cards.append(f'<div class="ccard {tone}">{inner}</div>')
        note = f'<p class="note right">{_t(sp["note"])}</p>' if sp.get("note") else ""
        return self._base(sp, n, f'<div class="row-cards" style="--n:{len(cards)}">{"".join(cards)}</div>'
                          + note, "t9")

    def T10(self, sp: dict, n: int) -> str:
        msgs = "".join(
            f'<div class="msg"><span class="no">{k}</span><div><span class="ttl">{_t(m["title"])}</span>'
            f'<p class="body">{_t(m["body"])}</p><span class="ref">{_t(m.get("ref", ""))}</span></div></div>'
            for k, m in enumerate(sp["messages"], 1))
        secs = "".join(
            f'<div class="sec"><span class="sid">{_t(sid)}</span><span class="name">{_t(name)}</span>'
            f'<span class="rng">{_t(rng)}</span></div>'
            for sid, name, rng in (_pad(r, 3, ["", "", ""]) for r in sp["sections"]))
        main = (f'<div class="col-msgs"><div class="cap">핵심 메시지</div>{msgs}</div>'
                f'<div class="col-secs"><div class="cap">절 구성</div>{secs}</div>')
        return self._base(sp, n, main, "t10")

    def T11(self, sp: dict, n: int) -> str:
        im = sp["image"]
        em = sp.get("emphasis")
        lead = f'<p class="lead small{_emph_cls(em, "lead")}">{_t(sp["lead"])}</p>' if sp.get("lead") else ""
        cap = f'<p class="caption">{_t(im["caption"])}</p>' if im.get("caption") else ""
        return self._base(sp, n, lead + self._image(im["src"], "fig big") + cap, "t11")

    # ── 구조 장: 표지·장 간지·목차 ──

    def _motif(self) -> str:
        """표지 곡선 모티프(PPTX와 같은 두 곡선) — 좌표는 결정적, 색은 deck.css."""
        def pts(fn) -> str:
            return " ".join(f"{560 * i / 60:.1f},{(fn(i / 60) - 2.0) * 100:.1f}" for i in range(61))

        a = pts(lambda u: 5.6 - 3.6 / (1 + math.exp(-10 * (u - 0.55))))
        b = pts(lambda u: 5.6 - 2.2 * math.exp(-((u - 0.62) / 0.2) ** 2))
        labels = "".join(f"<span>{_t(lab)}</span>" for lab in list(self.cover.get("motif_labels", []))[:4])
        return (f'<div class="cv-motif"><svg viewBox="0 0 560 360" preserveAspectRatio="none" aria-hidden="true">'
                f'<polyline class="c1" points="{a}"/><polyline class="c2" points="{b}"/>'
                f'<line class="base" x1="0" y1="360" x2="560" y2="360"/></svg>'
                f'<div class="cv-motif-labels">{labels}</div></div>')

    def COVER(self, sp: dict, n: int) -> str:
        cv = self.cover
        img = sp.get("image", cv.get("image"))
        art = self._image(img, "cv-art") if img else self._motif()
        logo = sp.get("logo", cv.get("logo"))
        stats = "".join(f'<div class="stat"><span class="lab">{_t(lab)}</span><span class="val">{_t(val)}</span>'
                        "</div>" for lab, val in (_pad(r, 2, ["", ""]) for r in sp.get("stats", [])))
        return (f"{art}"
                f'<div class="cv-pills"><span class="pill hl">{_e(self.label)}</span>'
                f'<span class="pill">기준 {_e(self.version)} · {_e(self.date)}</span></div>'
                f'<div class="cv-text" data-fit="cover">'
                f'<div class="cv-kicker">{_t(sp.get("kicker", cv.get("kicker", "")))}</div>'
                f'<h1 class="cv-title"><span class="l1">{_t(sp.get("title1", cv.get("title1", self.title)))}</span>'
                f'<span class="l2">{_t(sp.get("title2", cv.get("title2", "")))}</span></h1>'
                f'<p class="cv-sub">{_t(sp.get("subtitle", ""))}</p></div>'
                + (self._image(logo, "cv-logo") if logo else "")
                + f'<div class="cv-stats">{stats}</div>'
                f'<div class="cv-org">{_t(self.org)}</div>'
                f'<div class="cv-colophon">{_t(sp.get("colophon", ""))}</div>')

    def DIV(self, sp: dict, n: int) -> str:
        no = sp["no"]
        try:
            chap_no = f"{int(no):02d}"
        except (TypeError, ValueError):
            chap_no = str(no)
        secs = sp["sections"]
        cards = "".join(f'<div class="dv-sec"><span class="sid">{_t(r[0])}</span>'
                        f'<span class="name">{_t(r[1] if len(r) > 1 else "")}</span></div>' for r in secs)
        return (f'<div class="dv-kicker">제{_e(no)}장  ·  CHAPTER {_e(chap_no)}</div>'
                f'<h1 class="dv-name">{_t(sp["name"])}</h1>'
                f'<div class="dv-secs{" two" if len(secs) > 5 else ""}" style="--per:{-(-len(secs) // 2)}" '
                f'data-fit="sections">{cards}</div>'
                f'<footer class="dv-foot"><span>{_e(self.title)} · {_e(self.label)} · {_e(self.version)}</span>'
                f"<span>{n}</span></footer>")

    def TOC(self, sp: dict, n: int) -> str:
        rows = ""
        for row in sp["items"]:
            no, name, desc = _pad(row, 3, ["", "", ""])
            key: Any = int(no) if str(no).isdigit() else no
            page = self.chap_start.get(key, "")
            rows += (f'<div class="toc-row"><span class="no">{_e(f"제{no}장" if str(no).isdigit() else no)}</span>'
                     f'<span class="name">{_t(name)}</span><span class="desc">{_t(desc)}</span>'
                     f'<span class="pg">{_e(page)}</span></div>')
        return (f'<header class="sl-top"></header>'
                f'<h2 class="sl-headline" data-fit="headline">{_t(sp.get("headline") or "목차")}</h2>'
                f'<div class="sl-body" data-fit="body"><div class="sl-main toc">{rows}</div></div>'
                f'<footer class="sl-foot"><span class="sl-src"></span>'
                f'<span class="sl-pg">{_e(self.label)} · {_e(self.version)}   {n}</span></footer>')

    # ── 조립 ──

    def _notes(self, sp: dict) -> str:
        notes = sp.get("notes")
        if not notes:
            return ""
        if isinstance(notes, (list, tuple)):
            notes = "\n".join(str(x) for x in notes)
        lines = str(notes).replace("**", "").split("\n")
        return '<aside class="notes" hidden>' + "".join(f"<p>{_e(x)}</p>" for x in lines) + "</aside>"

    def _pptx_only(self, sp: dict, slide: dict, n: int) -> str:
        """사용자 장 유형 — 웹으로 그릴 수 없다. 장을 빼지 않고 표지·제목·노트를 내고 경고(`pptx_only`)."""
        module = (slide.get("user_type") or {}).get("module", "")
        title = next((str(sp[k]) for k in ("headline", "title", "name") if sp.get(k)), str(sp.get("type", "")))
        self.warn("pptx_only", f"사용자 장 유형 {sp.get('type')}(모듈 {module})은 웹으로 그리지 않는다 — "
                               "PPTX 전용 장 표지로 냄")
        return (f'<header class="sl-top"><span class="pptx-only">PPTX 전용 장</span></header>'
                f'<h2 class="sl-headline" data-fit="headline">{_t(title)}</h2>'
                f'<div class="sl-body" data-fit="body"><div class="sl-main"><p class="pptx-only-note">'
                f'이 장은 사용자 장 유형 {_e(sp.get("type"))}(으)로 PPTX에서만 그려진다.</p></div></div>'
                f'<footer class="sl-foot"><span class="sl-src"></span>'
                f'<span class="sl-pg">{_e(self.label)} · {_e(self.version)}   {n}</span></footer>')

    def _slides(self, slides: list[dict]) -> str:
        self.chap_start: dict[Any, int] = {}
        for n, slide in enumerate(slides, 1):
            body = slide.get("body") or {}
            if slide.get("mark"):
                self.chap_start[slide["mark"]] = n
            if slide.get("type") == "DIV" and "no" in body:
                self.chap_start[body["no"]] = n
        self.chap_start["TOTAL"] = len(slides)
        seen: dict[str, int] = {}
        out: list[str] = []
        for n, slide in enumerate(slides, 1):
            sp = {**{k: v for k, v in slide.items() if k != "body"}, **(slide.get("body") or {})}
            self.sid = str(sp.get("id", ""))
            typ = str(sp.get("type"))
            fn = getattr(self, typ, None)
            if slide.get("user_type"):  # 사용자 장 유형(slide_types, v1.12-h6) — 빼지 않고 「PPTX 전용 장」 표지
                inner = self._pptx_only(sp, slide, n)
            elif fn is None or typ not in ("COVER", "TOC", "DIV", *(f"T{i}" for i in range(1, 12))):
                raise ValueError(f"웹 덱 생성 실패 [{self.sid}] 모르는 유형 {typ!r}")
            else:
                try:
                    inner = fn(sp, n)
                except (KeyError, IndexError, TypeError, ValueError) as e:
                    raise ValueError(f"웹 덱 생성 실패 [{self.sid}] {type(e).__name__}: {e}") from e
            h = hashlib.sha1(json.dumps(slide, sort_keys=True, ensure_ascii=False, default=str)
                             .encode("utf-8")).hexdigest()[:10]
            seen[h] = seen.get(h, 0) + 1
            sid = f"s-{h}" + (f"-{seen[h]}" if seen[h] > 1 else "")
            dark = " dark" if typ in ("COVER", "DIV") else ""
            attrs = (f' id="{sid}" data-n="{n}" data-id="{_e(sp.get("id", ""))}" data-type="{typ}"'
                     + (' data-hidden="1"' if sp.get("hidden") else "")
                     + (' data-ww="1"' if sp.get("word_wrap") else ""))
            out.append(f'<section class="slide t-{typ.lower()}{dark}"{attrs}>{inner}{self._notes(sp)}</section>')
        self.sid = ""
        return "\n".join(out)

    def _tokens_css(self) -> str:
        shades = self.t.get("deck.timeline_shades") or []
        extra = "".join(f"--deck-shade-{i}: {c};\n" for i, c in enumerate(shades))
        # 뜻 색 클래스 `.tone-<뜻>` — PPTX와 같은 `spec.tone_tokens` 표에서 만든다(웹·PPTX 한 길, V-58)
        return ":root{\n" + self.t.css_vars() + extra + "}\n" + tone_css()

    def export(self, ir: Any, out_dir: str | Path, *, web_dir: str | Path | None = None) -> Path:
        """덱 IR(`DeckIR` 또는 그 dict) → `<out_dir>/render/deck/web/index.html` (+ `assets/`).
        `web_dir`를 주면 그 폴더에 쓴다(시안 `render/deck/draft/web/` — 정식 웹 덱을 덮지 않게, v1.12-h5)."""
        d = ir.to_dict() if hasattr(ir, "to_dict") else dict(ir)
        self._reset(d)
        body = self._slides(list(d.get("slides") or []))
        index = Path(web_dir) / "index.html" if web_dir is not None else deck_web_index(out_dir)
        web = index.parent
        assets = web / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        _write(assets / "tokens.css", self._tokens_css())
        _write(assets / "deck.css", _asset_text("deck.css", self.t))
        _write(assets / "deck.js", _asset_text("deck.js", self.t))
        for name in sorted(self.images):
            shutil.copyfile(self.images[name], assets / name)
        page = ("<!doctype html>\n"
                f'<html lang="ko" data-theme="{_e(self.t.theme)}">\n<head>\n<meta charset="utf-8">\n'
                '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                f"<title>{_e(self.title or '발표')}</title>\n"
                f'<meta name="generator" content="techdoc html_deck">\n'
                f'<meta name="techdoc-source-hash" content="{_e(d.get("source_hash", ""))}">\n'
                '<link rel="stylesheet" href="assets/tokens.css">\n'
                '<link rel="stylesheet" href="assets/deck.css">\n'
                '<script defer src="assets/deck.js"></script>\n</head>\n<body>\n'
                f'<main class="deck" aria-label="{_e(self.title)}">\n{body}\n</main>\n'
                '<div class="deck-notes" aria-live="polite" hidden></div>\n'
                '<div class="deck-goto" hidden></div>\n</body>\n</html>\n')
        _write(index, page)
        return index


# ── 넘침 재기 (h4 V97 입력) ──

_MEASURE_JS = """() => Array.from(document.querySelectorAll('section.slide')).map((s, i) => {
  const parts = [];
  s.querySelectorAll('[data-fit]').forEach(el => parts.push(
    {part: el.getAttribute('data-fit'), scroll: el.scrollHeight, client: el.clientHeight}));
  parts.push({part: 'slide', scroll: s.scrollHeight, client: s.clientHeight});
  return {n: i + 1, id: s.dataset.id || '', type: s.dataset.type || '',
          hidden: s.dataset.hidden === '1', overflow: parts.some(p => p.scroll > p.client + 1), parts};
})"""


def measure_overflow(index_html: str | Path) -> list[dict[str, Any]]:
    """웹 덱을 브라우저로 열어 장마다 `scrollHeight > clientHeight`를 잰다(원래 크기, 배율 없음).

    돌려주는 값: 장마다 `{n, id, type, hidden, overflow, parts:[{part, scroll, client}]}` — part는
    `headline`·`body`·`cover`·`sections`·`slide`. 넘친 장을 자르거나 줄이지 않고 보고만 한다(h4 V97이 읽는다).
    Playwright(선택 의존성)가 없으면 ImportError.
    """
    from playwright.sync_api import sync_playwright

    uri = Path(index_html).resolve().as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(uri)
            page.evaluate("() => document.documentElement.classList.add('deck-measure')")
            return page.evaluate(_MEASURE_JS)
        finally:
            browser.close()

