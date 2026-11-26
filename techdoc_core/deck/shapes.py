"""편집 가능한 도판 — 평면 SVG → 도형 목록(`<이름>.shapes.json`) → PowerPoint 도형 그룹 (v1.12-h2, E23-1).

발표 생성기의 도판 변환기·도형 그리기를 옮겼다.

- `svg_to_shapes(svg, fonts, hybrid=False)`: 변형·그라데이션 없는 평면 SVG(rect·polygon·line·circle·ellipse·
  path·text, `translate() scale()` 그룹 하나 깊이)를 읽어 동작 목록을 만든다. 같은 x·정렬·크기·굵기·색으로
  일정 간격 이어지는 글자 줄은 문단 하나로 묶는다. `hybrid`면 글자를 뺀 배경 `<이름>.bg.svg`를 남기고 목록에는
  글자만 둔다. 글자 폭은 덱 글꼴(`measure.resolve_fonts`)의 굵기별 파일로 잰다.
- `draw_shapes(slide, json, x, y, w, h, …)`: 목록을 같은 좌표로 도형 그룹 하나에 그린다(글자는 글자 상자).

python-pptx·Pillow는 `[deck]` 선택 의존성. LLM 호출 0회·결정론적.
"""
# 원본 도판 변환기의 좌표 이름(W·H·X·Y·L·C)을 그대로 둔다
# ruff: noqa: N802, N806
from __future__ import annotations

import html
import json
import math
import re
from pathlib import Path
from typing import Any

from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from techdoc_core.deck.measure import FontMissingError, FontSet, find_font

__all__ = ["CIRCLED", "draw_shapes", "merge_lines", "parse_svg", "svg_to_shapes"]


# ════════════════════════════ SVG → 도형 목록 ════════════════════════════

_WEIGHTS = (300, 400, 500, 600, 700, 800, 900)


class _TextWidth:
    """굵기별 글꼴 파일로 글자 줄 폭(px)을 잰다."""

    def __init__(self, fonts: FontSet) -> None:
        self.family = fonts.family
        self._fc: dict[tuple[int, int], Any] = {}

    def __call__(self, t: str, size: float, weight: int = 400, ls: float = 0.0) -> float:
        from PIL import ImageFont

        wk = min(_WEIGHTS, key=lambda k: abs(k - weight))
        key = (wk, round(size * 4))
        if key not in self._fc:
            path = find_font(self.family, wk)
            if path is None:
                raise FontMissingError(f"도판 글꼴 {self.family}({wk})을 시스템에서 찾지 못함")
            self._fc[key] = ImageFont.truetype(path, size * 4)
        return self._fc[key].getlength(t) / 4 + ls * max(len(t) - 1, 0)


_ELEM = re.compile(r"<(rect|polygon|line|circle|ellipse|path|text)\b([^>]*?)(/>|>(.*?)</\1>)", re.S)
_ATTR = re.compile(r'([\w:-]+)="([^"]*)"')
_GT = re.compile(r'<g transform="translate\(([-\d.]+)[ ,]+([-\d.]+)\)\s*scale\(([\d.]+)\)">(.*?)</g>', re.S)


def _f(a: dict, k: str, d: float = 0.0) -> float:
    try:
        return float(a.get(k, d))
    except ValueError:
        return d


def _xf(o: dict, dx: float, dy: float, k: float) -> dict:
    """translate(dx,dy) scale(k) 그룹 안의 동작을 바깥 좌표로 옮긴다."""
    def X(v):
        return dx + v * k

    def Y(v):
        return dy + v * k

    op = o["op"]
    if op in ("rect", "text"):
        o["x"], o["y"] = X(o["x"]), Y(o["y"])
    if op == "rect":
        o["w"] *= k
        o["h"] *= k
        o["rx"] *= k
    if op == "text":
        o["size"] *= k
        o["w"] *= k
        o["ls"] *= k
    if op == "poly":
        o["pts"] = [[X(a), Y(b)] for a, b in o["pts"]]
    if op == "line":
        o["a"] = [X(o["a"][0]), Y(o["a"][1])]
        o["b"] = [X(o["b"][0]), Y(o["b"][1])]
    if op == "ellipse":
        o["c"] = [X(o["c"][0]), Y(o["c"][1])]
        o["rx"] *= k
        o["ry"] *= k
    if op == "path":  # 절대 좌표 명령만 옮긴다(상대 명령은 비율만)
        toks = re.findall(r"[A-Za-z]|-?\d*\.?\d+(?:e-?\d+)?", o["d"])
        out, cmd, idx = [], None, 0
        for t in toks:
            if re.match(r"[A-Za-z]", t):
                cmd, idx = t, 0
                out.append(t)
                continue
            v = float(t)
            if cmd in "MLCQST":
                v = X(v) if idx % 2 == 0 else Y(v)
            elif cmd == "H":
                v = X(v)
            elif cmd == "V":
                v = Y(v)
            elif cmd in "Aa":
                if idx % 7 in (0, 1, 5, 6) and (cmd == "a" or idx % 7 in (0, 1)):
                    v = v * k
                elif idx % 7 == 5:
                    v = X(v)
                elif idx % 7 == 6:
                    v = Y(v)
            else:
                v *= k
            idx += 1
            out.append(f"{v:.1f}")
        o["d"] = " ".join(out)
    if "sw" in o:
        o["sw"] = o["sw"] * k
    return o


def parse_svg(svg_text: str, tw: Any) -> tuple[float, float, list[dict]]:
    """SVG 글 → (폭, 높이, 동작 목록). `tw(t, size, weight, ls)`는 글자 줄 폭."""
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg_text)
    if not m:
        raise ValueError("SVG에 viewBox=\"0 0 W H\"가 없음")
    W, H = float(m.group(1)), float(m.group(2))
    ops: list[dict] = []
    pos = 0
    for g in _GT.finditer(svg_text):  # 변환 그룹은 따로 읽어 좌표를 옮긴다
        ops += _parse_flat(svg_text[pos:g.start()], tw)
        dx, dy, k = float(g.group(1)), float(g.group(2)), float(g.group(3))
        ops += [_xf(o, dx, dy, k) for o in _parse_flat(g.group(4), tw)]
        pos = g.end()
    ops += _parse_flat(svg_text[pos:], tw)
    return W, H, ops


def _parse_flat(svg_text: str, tw: Any) -> list[dict]:
    ops: list[dict] = []
    for em in _ELEM.finditer(svg_text):
        tag, a, inner = em.group(1), dict(_ATTR.findall(em.group(2))), em.group(4)
        op_ = _f(a, "opacity", 1)
        fill = a.get("fill", "#000000" if tag != "line" else "none")
        fop = op_ * _f(a, "fill-opacity", 1)
        stroke = a.get("stroke", "none")
        sw = _f(a, "stroke-width", 1)
        dash = "stroke-dasharray" in a
        if tag == "rect":
            ops.append({"op": "rect", "x": _f(a, "x"), "y": _f(a, "y"), "w": _f(a, "width"),
                        "h": _f(a, "height"), "fill": fill, "rx": _f(a, "rx"), "stroke": stroke,
                        "sw": sw, "opacity": fop, "dash": dash,
                        "sop": op_ * _f(a, "stroke-opacity", 1)})
        elif tag == "polygon":
            nums = [float(v) for v in re.findall(r"-?\d*\.?\d+", a.get("points", ""))]
            pts = [[nums[i], nums[i + 1]] for i in range(0, len(nums) - 1, 2)]
            ops.append({"op": "poly", "pts": pts, "fill": fill, "stroke": stroke, "sw": sw,
                        "opacity": fop, "dash": dash})
        elif tag == "line":
            ops.append({"op": "line", "a": [_f(a, "x1"), _f(a, "y1")], "b": [_f(a, "x2"), _f(a, "y2")],
                        "color": stroke, "sw": sw, "dash": dash,
                        "opacity": op_ * _f(a, "stroke-opacity", 1)})
        elif tag in ("circle", "ellipse"):
            rx = _f(a, "r") if tag == "circle" else _f(a, "rx")
            ry = _f(a, "r") if tag == "circle" else _f(a, "ry")
            ops.append({"op": "ellipse", "c": [_f(a, "cx"), _f(a, "cy")], "rx": rx, "ry": ry,
                        "fill": fill, "stroke": stroke, "sw": sw, "opacity": fop})
        elif tag == "path":
            ops.append({"op": "path", "d": a.get("d", ""), "fill": a.get("fill", "#000000"),
                        "stroke": stroke, "sw": sw, "opacity": fop, "dash": dash})
        elif tag == "text":
            t = html.unescape(re.sub(r"<[^>]+>", "", inner or "")).strip()
            if not t:
                continue
            size = _f(a, "font-size", 16)
            weight = int(_f(a, "font-weight", 400))
            ls = _f(a, "letter-spacing", 0)
            ops.append({"op": "text", "x": _f(a, "x"), "y": _f(a, "y"), "t": t, "size": size,
                        "color": fill, "weight": weight, "anchor": a.get("text-anchor", "start"),
                        "opacity": op_, "ls": ls, "w": tw(t, size, weight, ls), "blk": None,
                        "lh": None})
    return ops


def merge_lines(ops: list[dict]) -> list[dict]:
    """같은 x·정렬·크기·굵기·색이고 세로 간격이 일정한 연속 글자 줄에 같은 문단 번호를 매긴다."""
    nb = 0
    prev = None
    for o in ops:
        if o["op"] != "text":
            continue
        if prev is not None and all(o[k] == prev[k] for k in ("x", "anchor", "size", "weight", "color")):
            dy = o["y"] - prev["y"]
            if 1.0 * o["size"] <= dy <= 1.9 * o["size"] and \
                    (prev["lh"] is None or abs(dy / o["size"] - prev["lh"]) < 0.05):
                if prev["blk"] is None:
                    nb += 1
                    prev["blk"] = nb
                prev["lh"] = dy / o["size"]
                o["blk"], o["lh"] = prev["blk"], prev["lh"]
        prev = o
    for o in ops:  # 문단 안 줄 간격을 첫 줄에도 맞춘다
        if o["op"] == "text" and o["blk"]:
            o["lh"] = next(p["lh"] for p in ops if p["op"] == "text" and p["blk"] == o["blk"] and p["lh"])
    return ops


def svg_to_shapes(svg_path: str | Path, fonts: FontSet, hybrid: bool = False) -> tuple[Path, int, int]:
    """SVG 옆에 `<이름>.shapes.json`을 쓴다. 돌려줌: (json 경로, 동작 수, 글자 동작 수)."""
    p = Path(svg_path)
    txt = p.read_text(encoding="utf-8")
    W, H, ops = parse_svg(txt, _TextWidth(fonts))
    ops = merge_lines(ops)
    data: dict[str, Any] = {"w": W, "h": H, "ops": ops}
    if hybrid:
        bg = p.with_name(p.stem + ".bg.svg")
        bg.write_text(re.sub(r"<text\b.*?</text>\s*", "", txt, flags=re.S), encoding="utf-8",
                      newline="\n")
        data = {"w": W, "h": H, "bg": bg.name, "ops": [o for o in ops if o["op"] == "text"]}
    out = p.with_suffix(".shapes.json")
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8", newline="\n")
    nt = sum(o["op"] == "text" for o in data["ops"])
    return out, len(data["ops"]), nt


# ════════════════════════════ 도형 목록 → PowerPoint ════════════════════════════

def _rgb(c: Any) -> RGBColor | None:
    if not c or c == "none" or not str(c).startswith("#"):
        return None
    h = c.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return RGBColor.from_string(h[:6].upper())


def _alpha(shape_el: Any, opacity: float | None, tag: str = "solidFill") -> None:
    if opacity is None or opacity >= 0.999:
        return
    for sf in shape_el.iter(qn(f"a:{tag}")):
        clr = sf.find(qn("a:srgbClr"))
        if clr is not None:
            a = etree.SubElement(clr, qn("a:alpha"))
            a.set("val", str(int(opacity * 100000)))


def _fill(shape: Any, fill: Any, opacity: float = 1) -> None:
    c = _rgb(fill)
    if c is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = c
        _alpha(shape._element.spPr, opacity)


def _line(shape: Any, stroke: Any, sw: float, k: float, dash: bool = False, opacity: float = 1) -> None:
    c = _rgb(stroke)
    if c is None or not sw:
        shape.line.fill.background()
        return
    shape.line.color.rgb = c
    shape.line.width = Emu(int(Inches(sw * k)))
    if dash:
        shape.line.dash_style = MSO_LINE.DASH
    if opacity < 0.999:
        ln = shape._element.spPr.find(qn("a:ln"))
        if ln is not None:
            _alpha(ln, opacity)


def _flatten_path(d: str) -> list[tuple[list, bool]]:
    """SVG path d → 하위 경로 목록 [(점 목록, 닫힘)] (곡선은 짧은 직선으로)."""
    toks = re.findall(r"[MmLlHhVvCcQqZzAa]|-?\d*\.?\d+(?:e-?\d+)?", d)
    subs: list[tuple[list, bool]] = []
    pts: list = []
    i, cur, start, cmd, closed = 0, (0.0, 0.0), (0.0, 0.0), None, False

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        t = toks[i]
        if re.match(r"[A-Za-z]", t):
            cmd = t
            i += 1
            if cmd in "Zz":
                closed = True
                if pts:
                    subs.append((pts, True))
                    pts = []
                cur = start
                continue
        rel = cmd.islower()
        C = cmd.upper()
        ox, oy = (cur if rel else (0.0, 0.0))
        if C == "M":
            if pts:
                subs.append((pts, False))
            cur = (ox + num(), oy + num())
            start = cur
            pts = [cur]
            cmd = "l" if rel else "L"
        elif C == "L":
            cur = (ox + num(), oy + num())
            pts.append(cur)
        elif C == "H":
            cur = ((cur[0] if rel else 0) + num(), cur[1])
            pts.append(cur)
        elif C == "V":
            cur = (cur[0], (cur[1] if rel else 0) + num())
            pts.append(cur)
        elif C == "C":
            p1 = (ox + num(), oy + num())
            p2 = (ox + num(), oy + num())
            p3 = (ox + num(), oy + num())
            p0 = cur
            for s in range(1, 13):
                u = s / 12
                pts.append(((1-u)**3*p0[0] + 3*(1-u)**2*u*p1[0] + 3*(1-u)*u**2*p2[0] + u**3*p3[0],
                            (1-u)**3*p0[1] + 3*(1-u)**2*u*p1[1] + 3*(1-u)*u**2*p2[1] + u**3*p3[1]))
            cur = p3
        elif C == "Q":
            p1 = (ox + num(), oy + num())
            p2 = (ox + num(), oy + num())
            p0 = cur
            for s in range(1, 11):
                u = s / 10
                pts.append(((1-u)**2*p0[0] + 2*(1-u)*u*p1[0] + u**2*p2[0],
                            (1-u)**2*p0[1] + 2*(1-u)*u*p1[1] + u**2*p2[1]))
            cur = p2
        elif C == "A":
            rx, _ry, _rot, large, sweep = num(), num(), num(), num(), num()
            end = (ox + num(), oy + num())
            # 근사: 시작·끝을 잇는 원호(반지름 rx)를 12토막
            p0 = cur
            mx, my = (p0[0] + end[0]) / 2, (p0[1] + end[1]) / 2
            dx, dy = end[0] - p0[0], end[1] - p0[1]
            dist = math.hypot(dx, dy) or 1
            r = max(rx, dist / 2)
            h = math.sqrt(max(r * r - (dist / 2) ** 2, 0))
            sgn = 1 if (large != sweep) else -1
            cx, cy = mx - sgn * h * dy / dist, my + sgn * h * dx / dist
            a0 = math.atan2(p0[1] - cy, p0[0] - cx)
            a1 = math.atan2(end[1] - cy, end[0] - cx)
            if sweep and a1 < a0:
                a1 += 2 * math.pi
            if not sweep and a1 > a0:
                a1 -= 2 * math.pi
            for s in range(1, 13):
                a = a0 + (a1 - a0) * s / 12
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
            cur = end
        else:
            i += 1
    if pts:
        subs.append((pts, closed))
    return subs


# 원문자 ①~⑮ — 본문 글꼴의 원문자 글리프가 작게 뭉개지는 경우가 있어 이 글자만 런을 떼어 기호 글꼴로 그린다
# (본문 글상자의 기호 분리와 같은 일을 도판 글상자에도 한다). symbol_font=None이면 분리하지 않는다.
CIRCLED = {chr(c) for c in range(0x2460, 0x246F)}


def _split_circled(text: str) -> list[tuple[str, bool]]:
    """'① 평시' → [('①', True), (' 평시', False)] — 원문자 연속 구간과 나머지로 나눈다."""
    out: list[tuple[str, bool]] = []
    buf, cur = "", None
    for ch in text:
        c = ch in CIRCLED
        if cur is not None and c != cur:
            out.append((buf, cur))
            buf = ""
        buf += ch
        cur = c
    if buf:
        out.append((buf, bool(cur)))
    return out


def draw_shapes(slide: Any, json_path: str | Path, x: float, y: float, w: float, h: float, *,
                font: str, bg_cb: Any = None, symbol_font: str | None = None) -> Any:
    """도형 목록을 영역(인치)에 비율 유지로 그린 그룹을 돌려준다.

    bg_cb(shapes, svg_path, x, y, w, h): 목록에 배경 그림(bg)이 있으면 그룹 맨 아래에 그림을 넣는 함수.
    symbol_font: 원문자 ①~⑮ 만 이 글꼴로 그린다(None이면 분리하지 않음).
    """
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    W, H = data["w"], data["h"]
    k = min(w / W, h / H)  # inch / px
    x0 = x + (w - W * k) / 2
    y0 = y + (h - H * k) / 2

    def X(v):
        return Emu(int(Inches(x0 + v * k)))

    def Y(v):
        return Emu(int(Inches(y0 + v * k)))

    def L(v):
        return Emu(int(Inches(max(v, 0.01) * k)))

    grp = slide.shapes.add_group_shape()
    sh = grp.shapes
    if data.get("bg") and bg_cb:
        bg_cb(sh, Path(json_path).parent / data["bg"], x0, y0, W * k, H * k)
    ops: list[dict] = []
    for o in data["ops"]:  # 같은 문단(blk)의 줄은 글자 상자 하나로 합친다
        if o["op"] == "text" and o.get("blk") and ops and ops[-1]["op"] == "text" \
                and ops[-1].get("blk") == o["blk"]:
            ops[-1]["lines"].append(o["t"])
            ops[-1]["w"] = max(ops[-1]["w"], o["w"])
            continue
        if o["op"] == "text":
            o = dict(o, lines=[o["t"]])
        ops.append(o)
    for o in ops:
        op = o["op"]
        if op == "rect":
            kind = MSO_SHAPE.ROUNDED_RECTANGLE if o.get("rx") else MSO_SHAPE.RECTANGLE
            s = sh.add_shape(kind, X(o["x"]), Y(o["y"]), L(o["w"]), L(o["h"]))
            if o.get("rx"):
                s.adjustments[0] = min(float(o["rx"]) / max(min(o["w"], o["h"]), 1), 0.5)
            _fill(s, o["fill"], o.get("opacity", 1))
            _line(s, o.get("stroke"), o.get("sw", 1), k, o.get("dash"), o.get("sop", 1))
            s.shadow.inherit = False
        elif op == "ellipse":
            cx, cy = o["c"]
            s = sh.add_shape(MSO_SHAPE.OVAL, X(cx - o["rx"]), Y(cy - o["ry"]), L(2 * o["rx"]),
                             L(2 * o["ry"]))
            _fill(s, o["fill"], o.get("opacity", 1))
            _line(s, o.get("stroke"), o.get("sw", 1), k)
            s.shadow.inherit = False
        elif op == "line":
            (ax, ay), (bx, by) = o["a"], o["b"]
            s = sh.add_connector(MSO_CONNECTOR.STRAIGHT, X(ax), Y(ay), X(bx), Y(by))
            _line(s, o["color"], o.get("sw", 1.5), k, o.get("dash"), o.get("opacity", 1))
        elif op in ("poly", "path"):
            subs = [(o["pts"], True)] if op == "poly" else _flatten_path(o["d"])
            for pts, closed in subs:
                if len(pts) < 2:
                    continue
                fb = sh.build_freeform(X(pts[0][0]), Y(pts[0][1]), scale=1.0)
                fb.add_line_segments([(X(px), Y(py)) for px, py in pts[1:]], close=closed or op == "poly")
                s = fb.convert_to_shape()
                fill = o.get("fill") if (closed or op == "poly") else "none"
                _fill(s, fill, o.get("opacity", 1))
                _line(s, o.get("stroke"), o.get("sw", 1), k, o.get("dash"), o.get("opacity", 1))
                s.shadow.inherit = False
        elif op == "text":
            size = o["size"]
            tw_ = o["w"] * 1.04 + 4
            lines = o["lines"]
            lh = o.get("lh") or 1.25
            left = o["x"] - (tw_ / 2 if o["anchor"] == "middle" else tw_ if o["anchor"] == "end" else 0)
            top = o["y"] - size * 0.93
            tb = sh.add_textbox(X(left), Y(top), L(tw_), L(size * (1.25 + lh * (len(lines) - 1))))
            tf = tb.text_frame
            tf.word_wrap = False
            tf.auto_size = None
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.vertical_anchor = MSO_ANCHOR.TOP
            for li, ln in enumerate(lines):
                p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
                p.alignment = {"middle": PP_ALIGN.CENTER, "end": PP_ALIGN.RIGHT}.get(o["anchor"], PP_ALIGN.LEFT)
                if len(lines) > 1:
                    p.line_spacing = Pt(size * lh * k * 72)
                parts = _split_circled(ln) if symbol_font else [(ln, False)]
                for seg, circ in parts:
                    r = p.add_run()
                    r.text = seg
                    _style_run(r, o, size, k, symbol_font if circ and symbol_font else font)
    return grp


def _style_run(r: Any, o: dict, size: float, k: float, font: str) -> None:
    f = r.font
    f.size = Pt(size * k * 72)
    f.name = font
    f.bold = o.get("weight", 400) >= 600
    c = _rgb(o.get("color"))
    if c is not None:
        f.color.rgb = c
    rpr = r._r.get_or_add_rPr()
    spc = o.get("ls", 0) * k * 72 * 100
    if spc:
        rpr.set("spc", str(int(spc)))
    for tag in ("a:latin", "a:ea"):
        el = rpr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rpr, qn(tag))
        el.set("typeface", font)
