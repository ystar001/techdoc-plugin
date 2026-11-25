"""웹북 책 표지 (v1.12) — 첫 페이지는 일반 책처럼 표지만, 디자인은 책 내용에 맞춘다 (LLM 0회).

- 표지(`index.html`)에는 본문·목차·통계·사이드바가 없다. 목차는 `contents.html`.
- 「내용에 맞춘 디자인」은 표지 설계(cover spec)로 정한다:
  모티프(생성 선화 8종) · 배치(4종) · 팔레트 · 머리말(eyebrow) · 한 줄 문구(tagline) · 지은이.
  · 설계 파일은 `/techdoc-render --webbook` 단계에서 Claude가 `prompts/webbook_cover.md`를 따라
    책의 목차·요지를 읽고 쓴다(`--cover cover.json`).
  · 설계 파일이 없으면 `suggest_cover`가 제목·Part·페이지 제목의 낱말로 모티프·팔레트를 고른다.
- 선화(SVG)는 seed(제목 CRC32 기본)로 결정론적이며, 색은 CSS 변수(--cv-*)로만 칠해
  팔레트만 바꿔도 같은 그림을 다른 색으로 쓸 수 있다.
"""
from __future__ import annotations

import html as _html
import json
import math
import random
import re
import zlib
from functools import lru_cache
from pathlib import Path

from techdoc_core.design.tokens import Tokens, load_tokens

COVER_MOTIFS: tuple[str, ...] = (
    "blueprint", "contour", "network", "wave", "orbit", "lattice", "circuit", "strata",
)
COVER_LAYOUTS: tuple[str, ...] = ("classic", "centered", "split", "band")
PALETTE_KEYS: tuple[str, ...] = ("bg", "fg", "accent", "accent2")
SPEC_KEYS: frozenset[str] = frozenset({
    "title", "eyebrow", "subtitle", "tagline", "authors", "institutions", "date",
    "edition", "version", "motif", "layout", "palette", "image", "seed",
})

# 모티프별 어울리는 낱말 (제목 3점·Part/페이지 제목 1점). 영문 낱말은 단어 경계로 센다.
MOTIF_KEYWORDS: dict[str, tuple[str, ...]] = {
    "blueprint": ("설계", "CAD", "기구", "기계", "구조", "건축", "제조", "공정", "로봇", "자동화",
                  "엔지니어링", "도면", "모델링", "design", "engineering", "mechanical", "robot",
                  "manufacturing"),
    "contour": ("토양", "작물", "농업", "지형", "수자원", "관수", "생육", "환경", "기후", "산림",
                "지리", "수문", "재배", "soil", "crop", "terrain", "climate", "agriculture"),
    "network": ("데이터", "AI", "인공지능", "딥러닝", "머신러닝", "학습", "플랫폼", "네트워크",
                "통신", "IoT", "클라우드", "소프트웨어", "알고리즘", "디지털", "data", "network",
                "learning", "software", "cloud"),
    "wave": ("에너지", "전력", "배터리", "신호", "음향", "해양", "파동", "전파", "진동", "수소",
             "태양광", "energy", "power", "signal", "ocean"),
    "orbit": ("우주", "위성", "궤도", "항공", "천문", "물리", "양자", "space", "satellite", "orbit",
              "quantum"),
    "lattice": ("소재", "화학", "분자", "바이오", "생명", "의료", "의약", "식품", "세포", "유전",
                "재료", "material", "chemical", "bio", "medical", "molecule"),
    "circuit": ("반도체", "칩", "회로", "전자", "센서", "임베디드", "하드웨어", "PCB",
                "semiconductor", "circuit", "chip", "sensor", "electronic"),
    "strata": ("정책", "시장", "경제", "산업", "금융", "사회", "교육", "경영", "전략", "동향",
               "제도", "투자", "policy", "market", "economy", "strategy"),
}
_GENERIC_MOTIFS = ("network", "wave", "strata")

# 모티프별 기본 배치 — 분위기가 내용과 맞도록. 팔레트 색은 토큰 `cover.<모티프>.{bg,fg,accent,
# accent2}`(bundles/core/tokens_cover.yaml, 글자 대비 4.5:1 이상)에서만 읽는다 (v1.12-a3, F92).
MOTIF_LAYOUT: dict[str, str] = {
    "blueprint": "classic", "contour": "band", "network": "classic", "wave": "band",
    "orbit": "centered", "lattice": "split", "circuit": "split", "strata": "classic",
}
_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


@lru_cache(maxsize=1)
def _default_tokens() -> Tokens:
    """설정이 없을 때의 토큰 — 표지 값은 테마와 무관하므로 본체 + 기본 테마."""
    return load_tokens()


def motif_palette(motif: str, tokens: Tokens | None = None) -> dict:
    """모티프 기본 팔레트 {bg, fg, accent, accent2} — 토큰에서 (시리즈·프로젝트 층이 덮을 수 있다)."""
    t = tokens if tokens is not None else _default_tokens()
    return {k: t.get(f"cover.{motif}.{k}") for k in PALETTE_KEYS}


class CoverSpecError(ValueError):
    """표지 설계 파일이 잘못되었을 때."""


def _esc(s: str) -> str:
    return _html.escape(s or "")


# ── 색 대비 ─────────────────────────────────────────────────────────
def _rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _luminance(hex_color: str) -> float:
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in _rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 대비율 (1~21)."""
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


# ── 설계 읽기·제안·확정 ──────────────────────────────────────────────
def load_cover_spec(path: Path | str) -> dict:
    """표지 설계 파일(JSON 또는 YAML) → 검사한 dict. 잘못되면 CoverSpecError."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        import yaml
        data = yaml.safe_load(text) or {}
    else:
        data = json.loads(text)
    return validate_cover_spec(data)


def validate_cover_spec(data: dict) -> dict:
    if not isinstance(data, dict):
        raise CoverSpecError("표지 설계는 객체(dict)여야 합니다")
    unknown = sorted(set(data) - SPEC_KEYS)
    if unknown:
        raise CoverSpecError(f"모르는 항목 {unknown} — 쓸 수 있는 항목: {sorted(SPEC_KEYS)}")
    if "motif" in data and data["motif"] not in COVER_MOTIFS:
        raise CoverSpecError(f"motif '{data['motif']}' — 다음 중 하나: {', '.join(COVER_MOTIFS)}")
    if "layout" in data and data["layout"] not in COVER_LAYOUTS:
        raise CoverSpecError(f"layout '{data['layout']}' — 다음 중 하나: {', '.join(COVER_LAYOUTS)}")
    pal = data.get("palette")
    if pal is not None and pal != "theme":
        if not isinstance(pal, dict):
            raise CoverSpecError("palette는 'theme' 또는 {bg, fg, accent, accent2} 색 객체")
        for k, v in pal.items():
            if k not in PALETTE_KEYS or not isinstance(v, str) or not _HEX.match(v):
                raise CoverSpecError(f"palette.{k}='{v}' — 키는 {PALETTE_KEYS}, 값은 #rrggbb")
    for k in ("authors", "institutions"):
        if isinstance(data.get(k), str):
            data[k] = [s.strip() for s in data[k].split(",") if s.strip()]
    if "seed" in data and not isinstance(data["seed"], int):
        raise CoverSpecError("seed는 정수")
    return data


def _score(text: str, kw: str) -> int:
    if kw.isascii():
        return len(re.findall(rf"(?<![A-Za-z]){re.escape(kw)}(?![A-Za-z])", text, re.IGNORECASE))
    return text.count(kw)


def suggest_cover(title: str, labels: list[str], tokens: Tokens | None = None) -> dict:
    """설계 파일이 없을 때 — 제목·목차 낱말로 모티프·배치·팔레트를 고른다(결정론)."""
    body = " ".join(labels or [])
    best, best_score = "", 0
    for motif in COVER_MOTIFS:
        s = sum(3 * _score(title or "", kw) + _score(body, kw) for kw in MOTIF_KEYWORDS[motif])
        if s > best_score:
            best, best_score = motif, s
    seed = zlib.crc32((title or "").encode("utf-8"))
    if not best:
        best = _GENERIC_MOTIFS[seed % len(_GENERIC_MOTIFS)]
    return {"motif": best, "layout": MOTIF_LAYOUT[best], "palette": motif_palette(best, tokens),
            "seed": seed}


def resolve_cover(spec: dict | None, title: str, labels: list[str],
                  tokens: Tokens | None = None) -> dict:
    """제안 위에 설계 파일 값을 덮어 최종 표지 설계를 만든다.

    글자 대비는 토큰 `contrast.text_min`(4.5:1) 이상으로 맞춘다 — 모자라면 `cover.fallback.*` 중
    바탕과 대비가 큰 쪽.
    """
    t = tokens if tokens is not None else _default_tokens()
    spec = validate_cover_spec(dict(spec or {}))
    base = suggest_cover(title, labels, t)
    if "motif" in spec and "layout" not in spec:
        base["layout"] = MOTIF_LAYOUT[spec["motif"]]
    if "motif" in spec and "palette" not in spec:
        base["palette"] = motif_palette(spec["motif"], t)
    out = {**base, **{k: v for k, v in spec.items() if k != "palette" and v not in (None, "", [])}}
    pal = spec.get("palette")
    if pal == "theme":
        out["palette"] = "theme"
    else:
        merged = {**base["palette"], **(pal or {})}
        if contrast_ratio(merged["fg"], merged["bg"]) < t.get("contrast.text_min"):
            candidates = (t.get("cover.fallback.light"), t.get("cover.fallback.dark"))
            merged["fg"] = max(candidates, key=lambda c: contrast_ratio(c, merged["bg"]))
        out["palette"] = merged
    return out


# ── 생성 선화 (viewBox 1000x1000, 색은 class → CSS 변수) ─────────────
def _f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _poly(points: list[tuple[float, float]], cls: str, closed: bool = False, extra: str = "") -> str:
    d = "M" + " L".join(f"{_f(x)} {_f(y)}" for x, y in points) + (" Z" if closed else "")
    return f'<path class="{cls}" d="{d}"{extra}/>'


def _art_blueprint(r: random.Random) -> list[str]:
    el = [f'<line class="ln-fg o1" x1="{x}" y1="0" x2="{x}" y2="1000"/>' for x in range(0, 1001, 25)]
    el += [f'<line class="ln-fg o1" x1="0" y1="{y}" x2="1000" y2="{y}"/>' for y in range(0, 1001, 25)]
    el += [f'<line class="ln-fg o2" x1="{x}" y1="0" x2="{x}" y2="1000"/>' for x in range(0, 1001, 100)]
    el += [f'<line class="ln-fg o2" x1="0" y1="{y}" x2="1000" y2="{y}"/>' for y in range(0, 1001, 100)]
    cx, cy = r.uniform(600, 760), r.uniform(260, 380)
    rad, teeth = r.uniform(150, 200), r.choice((18, 20, 24))
    gear = []
    for i in range(teeth * 4):
        a = 2 * math.pi * i / (teeth * 4)
        rr = rad + (22 if (i // 2) % 2 == 0 else 0)
        gear.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    el.append(_poly(gear, "ln-a1 w2", closed=True))
    el.append(f'<circle class="ln-a1 w1" cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(rad * .42)}"/>')
    el.append(f'<circle class="ln-fg o4 dash" cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(rad * 1.6)}"/>')
    el.append(f'<line class="ln-fg o4" x1="{_f(cx - rad * 1.9)}" y1="{_f(cy)}" x2="{_f(cx + rad * 1.9)}" y2="{_f(cy)}"/>')
    el.append(f'<line class="ln-fg o4" x1="{_f(cx)}" y1="{_f(cy - rad * 1.9)}" x2="{_f(cx)}" y2="{_f(cy + rad * 1.9)}"/>')
    for _ in range(4):
        x, y, rr = r.uniform(380, 960), r.uniform(80, 700), r.uniform(30, 110)
        el.append(f'<circle class="ln-fg o5" cx="{_f(x)}" cy="{_f(y)}" r="{_f(rr)}"/>')
        el.append(f'<path class="ln-fg o5" d="M{_f(x - 8)} {_f(y)} H{_f(x + 8)} M{_f(x)} {_f(y - 8)} V{_f(y + 8)}"/>')
    y = cy + rad * 2.05
    x1, x2 = cx - rad, cx + rad
    el.append(f'<path class="ln-a2 w1" d="M{_f(x1)} {_f(y)} H{_f(x2)} M{_f(x1)} {_f(y - 12)} V{_f(y + 12)} '
              f'M{_f(x2)} {_f(y - 12)} V{_f(y + 12)}"/>')
    el.append(f'<path class="ln-a2 w1" d="M{_f(x1 + 14)} {_f(y - 6)} L{_f(x1)} {_f(y)} L{_f(x1 + 14)} {_f(y + 6)} '
              f'M{_f(x2 - 14)} {_f(y - 6)} L{_f(x2)} {_f(y)} L{_f(x2 - 14)} {_f(y + 6)}"/>')
    el.append(_poly([(r.uniform(420, 520), 960), (r.uniform(560, 640), r.uniform(620, 700)),
                     (960, r.uniform(560, 620))], "ln-a2 o6 dash"))
    return el


def _art_contour(r: random.Random) -> list[str]:
    """지형 등고선 — 가우스 봉우리 합의 높이장을 marching squares로 잘라 겹치지 않는 선을 얻는다."""
    peaks = [(r.uniform(150, 950), r.uniform(80, 700), r.uniform(.6, 1.0) * r.choice((1, 1, 1, -.6)),
              r.uniform(110, 260)) for _ in range(6)]

    def z(x: float, y: float) -> float:
        return sum(a * math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * sg * sg)) for cx, cy, a, sg in peaks)

    step, n = 16, 63
    grid = [[z(i * step, j * step) for i in range(n + 1)] for j in range(n + 1)]
    flat = sorted(v for row in grid for v in row)
    lo, hi = flat[int(len(flat) * .08)], flat[int(len(flat) * .995)]
    levels = 15
    hot = r.randrange(levels // 2, levels - 2)
    el = []
    for li in range(levels):
        t = lo + (hi - lo) * (li + .5) / levels
        segs = []
        for j in range(n):
            for i in range(n):
                v = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
                c = [(i * step, j * step), ((i + 1) * step, j * step),
                     ((i + 1) * step, (j + 1) * step), (i * step, (j + 1) * step)]
                pts = []
                for k in range(4):
                    a, b = v[k], v[(k + 1) % 4]
                    if (a < t) != (b < t):
                        f = (t - a) / (b - a)
                        (x1, y1), (x2, y2) = c[k], c[(k + 1) % 4]
                        pts.append((x1 + f * (x2 - x1), y1 + f * (y2 - y1)))
                for q in range(0, len(pts) - 1, 2):
                    (x1, y1), (x2, y2) = pts[q], pts[q + 1]
                    segs.append(f"M{_f(x1)} {_f(y1)}L{_f(x2)} {_f(y2)}")
        if not segs:
            continue
        cls = "ln-a1 w3" if li == hot else ("ln-a2 w1 o6" if li % 4 == 0 else "ln-fg o4")
        el.append(f'<path class="{cls}" d="{"".join(segs)}"/>')
    return el


def _art_network(r: random.Random) -> list[str]:
    nodes = [(r.uniform(330, 980), r.uniform(30, 760)) for _ in range(38)]
    nodes += [(r.uniform(20, 980), r.uniform(20, 980)) for _ in range(14)]

    def nearest(i: int, k: int) -> list[int]:
        x, y = nodes[i]
        return sorted(range(len(nodes)), key=lambda j: (nodes[j][0] - x) ** 2 + (nodes[j][1] - y) ** 2)[1:k + 1]

    el, seen = [], set()
    hubs = r.sample(range(38), 5)
    for i, (x, y) in enumerate(nodes):
        for j in nearest(i, 3):
            key = (min(i, j), max(i, j))
            if key not in seen:
                seen.add(key)
                el.append(f'<line class="ln-fg o4" x1="{_f(x)}" y1="{_f(y)}" '
                          f'x2="{_f(nodes[j][0])}" y2="{_f(nodes[j][1])}"/>')
    for h in hubs:  # 허브에서 뻗는 강조 연결
        hx, hy = nodes[h]
        for j in nearest(h, 5):
            el.append(f'<line class="ln-a2 w1 o6" x1="{_f(hx)}" y1="{_f(hy)}" '
                      f'x2="{_f(nodes[j][0])}" y2="{_f(nodes[j][1])}"/>')
    for i, (x, y) in enumerate(nodes):
        if i in hubs:
            el.append(f'<circle class="fl-a1 o2" cx="{_f(x)}" cy="{_f(y)}" r="{_f(r.uniform(26, 40))}"/>')
            el.append(f'<circle class="ln-a1 o5" cx="{_f(x)}" cy="{_f(y)}" r="{_f(r.uniform(14, 18))}"/>')
            el.append(f'<circle class="fl-a1" cx="{_f(x)}" cy="{_f(y)}" r="{_f(r.uniform(6, 8))}"/>')
        else:
            el.append(f'<circle class="fl-fg o6" cx="{_f(x)}" cy="{_f(y)}" r="{_f(r.uniform(2, 4.5))}"/>')
    return el


def _art_wave(r: random.Random) -> list[str]:
    el = []
    mu, sig = r.uniform(450, 750), r.uniform(160, 260)
    f, ph = r.uniform(1.6, 2.6), r.uniform(0, 2 * math.pi)
    lines = 30
    hi = {r.randrange(9, 21) for _ in range(3)}  # 강조선은 진폭이 큰 가운데 띠에서
    hi2 = r.randrange(11, 19)
    for i in range(lines):
        y0 = 120 + i * 24
        amp = 90 * math.exp(-((i - lines / 2) ** 2) / 120) + 12
        pts = []
        for x in range(0, 1001, 10):
            env = math.exp(-((x - mu) ** 2) / (2 * sig ** 2))
            pts.append((x, y0 + amp * env * math.sin(2 * math.pi * f * x / 1000 + ph + i * .21)))
        cls = "ln-a2 w2" if i == hi2 else ("ln-a1 w2" if i in hi else "ln-fg o4")
        el.append(_poly(pts, cls))
    return el


def _art_orbit(r: random.Random) -> list[str]:
    el = [f'<circle class="fl-fg o{r.choice((3, 4, 5, 6))}" cx="{_f(r.uniform(0, 1000))}" '
          f'cy="{_f(r.uniform(0, 1000))}" r="{_f(r.uniform(.8, 2.2))}"/>' for _ in range(90)]
    cx, cy = 500, 420
    rot = r.uniform(-28, -12)
    for i in range(7):
        rx = 120 + i * 58
        ry = rx * r.uniform(.32, .46)
        cls = "ln-a1 w2" if i == 3 else "ln-fg o4"
        el.append(f'<ellipse class="{cls}" cx="{cx}" cy="{cy}" rx="{_f(rx)}" ry="{_f(ry)}" '
                  f'transform="rotate({_f(rot + i * r.uniform(-2, 2))} {cx} {cy})"/>')
        a = r.uniform(0, 2 * math.pi)
        t = math.radians(rot)
        px, py = rx * math.cos(a), ry * math.sin(a)
        bx, by = cx + px * math.cos(t) - py * math.sin(t), cy + px * math.sin(t) + py * math.cos(t)
        el.append(f'<circle class="{"fl-a2" if i % 2 else "fl-a1"}" cx="{_f(bx)}" cy="{_f(by)}" '
                  f'r="{_f(r.uniform(4, 13))}"/>')
    el.append(f'<circle class="fl-a1 o3" cx="{cx}" cy="{cy}" r="70"/>')
    el.append(f'<circle class="fl-a1" cx="{cx}" cy="{cy}" r="34"/>')
    el.append(f'<circle class="ln-a1 o6" cx="{cx}" cy="{cy}" r="52"/>')
    return el


def _art_lattice(r: random.Random) -> list[str]:
    el, size = [], 48
    w, h = size * math.sqrt(3), size * 1.5
    cx, cy, rad = r.uniform(550, 700), r.uniform(380, 520), r.uniform(330, 420)
    phase = r.uniform(0, 2 * math.pi)
    for row in range(-1, int(1000 / h) + 2):
        for col in range(-1, int(1000 / w) + 2):
            x = col * w + (w / 2 if row % 2 else 0)
            y = row * h
            d = math.hypot(x - cx, y - cy)
            ang = math.atan2(y - cy, x - cx)
            if d > rad * (1 + .18 * math.sin(3 * ang + phase)):
                continue
            pts = [(x + size * math.cos(math.radians(60 * k - 30)),
                    y + size * math.sin(math.radians(60 * k - 30))) for k in range(6)]
            roll = r.random()
            cls = "ln-fg o5 fl-a1-soft" if roll < .12 else "ln-fg o4"
            el.append(_poly(pts, cls, closed=True))
            if roll > .86:
                vx, vy = pts[r.randrange(6)]
                el.append(f'<circle class="fl-a2" cx="{_f(vx)}" cy="{_f(vy)}" r="{_f(r.uniform(5, 9))}"/>')
            elif roll < .05:
                el.append(f'<circle class="fl-a1" cx="{_f(x)}" cy="{_f(y)}" r="{_f(r.uniform(5, 8))}"/>')
    return el


def _art_circuit(r: random.Random) -> list[str]:
    el, g = [], 40
    chip = (r.randrange(13, 17) * g, r.randrange(7, 11) * g, 6 * g, 5 * g)
    x0, y0, cw, ch = chip
    for k in range(1, 6):
        el.append(f'<line class="ln-a1 o6" x1="{x0 + k * cw / 6:.0f}" y1="{y0 - 18}" x2="{x0 + k * cw / 6:.0f}" y2="{y0}"/>')
        el.append(f'<line class="ln-a1 o6" x1="{x0 + k * cw / 6:.0f}" y1="{y0 + ch}" x2="{x0 + k * cw / 6:.0f}" y2="{y0 + ch + 18}"/>')
    for _ in range(34):
        x, y = r.randrange(0, 26) * g, r.randrange(0, 26) * g
        pts = [(x, y)]
        dx, dy = r.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
        for _s in range(r.randint(3, 8)):
            if r.random() < .35:
                dx, dy = r.choice(((dx + dy, dy + dx), (dx - dy, dy - dx)))
                dx, dy = max(-1, min(1, dx)), max(-1, min(1, dy))
                if dx == dy == 0:
                    dx = 1
            n = r.randint(1, 3)
            x, y = x + dx * g * n, y + dy * g * n
            pts.append((x, y))
        cls = "ln-a1 w2" if r.random() < .3 else "ln-fg o4 w2"
        el.append(_poly(pts, cls))
        ex, ey = pts[-1]
        el.append(f'<circle class="fl-bg ln-a2 w2" cx="{_f(ex)}" cy="{_f(ey)}" r="6"/>')
    el.append(f'<rect class="fl-bg ln-a1 w2" x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="10"/>')
    el.append(f'<rect class="ln-a1 o4" x="{x0 + 24}" y="{y0 + 24}" width="{cw - 48}" height="{ch - 48}" rx="6"/>')
    return el


def _art_strata(r: random.Random) -> list[str]:
    """지층 — 아래 층은 위 층보다 늘 아래(두께 > 0)라 층이 서로 엇갈리지 않는다."""
    xs = list(range(0, 1001, 20))

    def wave(amp: float) -> list[float]:
        harm = [(r.uniform(.4, 1.1), r.uniform(.5, 1) * amp, r.uniform(0, 6.3)),
                (r.uniform(1.5, 2.8), r.uniform(.15, .35) * amp, r.uniform(0, 6.3))]
        return [sum(a * math.sin(2 * math.pi * f * x / 1000 + p) for f, a, p in harm) for x in xs]

    top = [260 + v for v in wave(60)]
    el, prev = [], None
    bands = 10
    hi, hi2 = r.randrange(3, bands - 2), r.randrange(1, bands - 1)
    cur = top
    for i in range(bands):
        if i:
            thick = [max(14.0, 58 + v) for v in wave(30)]
            cur = [c + t for c, t in zip(cur, thick, strict=True)]
        pts = list(zip(xs, cur, strict=True))
        if prev is not None:
            fill = "fl-a1 o7" if i == hi else ("fl-fg o1" if i % 2 else "fl-fg o2")
            el.append(_poly(prev + pts[::-1], fill, closed=True))
        el.append(_poly(pts, "ln-a2 w2" if i == hi2 else "ln-fg o5"))
        prev = pts
    return el


_ART = {"blueprint": _art_blueprint, "contour": _art_contour, "network": _art_network,
        "wave": _art_wave, "orbit": _art_orbit, "lattice": _art_lattice,
        "circuit": _art_circuit, "strata": _art_strata}


def cover_art_svg(motif: str, seed: int) -> str:
    """모티프 선화 SVG (결정론). 색은 class(ln-*/fl-*)로 CSS 변수에 맡긴다."""
    if motif not in _ART:
        raise CoverSpecError(f"motif '{motif}'")
    body = "".join(_ART[motif](random.Random(seed)))
    return ('<svg xmlns="http://www.w3.org/2000/svg" class="cv-svg" viewBox="0 0 1000 1000" '
            f'preserveAspectRatio="xMidYMid slice" aria-hidden="true">{body}</svg>')


# ── 표지 CSS (webbook.css에 덧붙인다 — 테마와 무관하게 --cv-* 로 칠함) ──
# 치수·선은 토큰 var(--tok-*), @media 조건은 `$tok(이름)` — webbook._css가 토큰 값으로 채운다.
COVER_CSS = """
/* ── 책 표지 (v1.12) ── */
.cover-body{margin:0;background:var(--cv-bg)}
.book-cover{position:relative;min-height:100vh;overflow:hidden;isolation:isolate;
  background:var(--cv-bg);color:var(--cv-fg);display:grid;grid-template-rows:auto 1fr auto;
  padding:clamp(1.6rem,5vh,3.4rem) clamp(1.6rem,6vw,5.5rem);font-family:var(--sans)}
.cv-art{position:absolute;inset:0;z-index:-2}
.cv-svg,.cv-image{width:100%;height:100%;display:block;object-fit:cover}
.cv-shade{position:absolute;inset:0;z-index:-1;pointer-events:none}
.book-cover .ln-fg,.book-cover .ln-a1,.book-cover .ln-a2{fill:none;stroke-width:1;
  stroke-linecap:round;stroke-linejoin:round}
.book-cover .ln-fg{stroke:var(--cv-fg)}.book-cover .ln-a1{stroke:var(--cv-accent)}
.book-cover .ln-a2{stroke:var(--cv-accent2)}
.book-cover .fl-fg{fill:var(--cv-fg);stroke:none}.book-cover .fl-a1{fill:var(--cv-accent);stroke:none}
.book-cover .fl-a2{fill:var(--cv-accent2);stroke:none}.book-cover .fl-bg{fill:var(--cv-bg)}
.book-cover .fl-a1-soft{fill:color-mix(in srgb,var(--cv-accent) 22%,transparent)}
.book-cover .w1{stroke-width:1.5}.book-cover .w2{stroke-width:2.4}.book-cover .w3{stroke-width:3.4}
.book-cover .o1{opacity:.07}.book-cover .o2{opacity:.16}.book-cover .o3{opacity:.24}
.book-cover .o4{opacity:.32}.book-cover .o5{opacity:.45}.book-cover .o6{opacity:.62}
.book-cover .o7{opacity:.5}.book-cover .dash{stroke-dasharray:6 8}
.cv-top{display:flex;justify-content:space-between;align-items:flex-start;gap:1rem}
.cv-eyebrow{font-size:.8rem;font-weight:800;letter-spacing:.14em;text-transform:uppercase;
  color:var(--cv-accent)}
.cv-badges{display:flex;gap:.5rem;flex-wrap:wrap;justify-content:flex-end}
.cv-badges .badge{border:var(--tok-web-line-hair) solid color-mix(in srgb,var(--cv-fg) 35%,transparent);
  color:var(--cv-fg);border-radius:var(--tok-web-radius-pill);padding:.3rem .9rem;font-size:.76rem;font-weight:650}
.cv-badges .badge.edition{background:var(--cv-accent);border-color:transparent;color:var(--cv-bg)}
.cv-main{align-self:end;max-width:min(62rem,62%)}
.cv-logo{height:var(--tok-cover-logo-h);width:auto;display:block;margin-bottom:1.6rem}
.cv-title{font-size:clamp(2.8rem,6.4vw,5.8rem);line-height:1.04;letter-spacing:-.035em;
  font-weight:850;margin:0;word-break:keep-all;overflow-wrap:break-word;text-wrap:balance}
.cv-title.title-long{font-size:clamp(2.3rem,4.8vw,4.2rem)}
.cv-title.title-xlong{font-size:clamp(1.9rem,3.7vw,3.2rem)}
.cv-rule{width:var(--tok-cover-rule-w);height:var(--tok-cover-rule-h);border-radius:var(--tok-cover-rule-radius);margin:1.6rem 0 1.2rem;
  background:linear-gradient(90deg,var(--cv-accent),var(--cv-accent2))}
.cv-subtitle{font-size:clamp(1rem,1.6vw,1.3rem);font-weight:500;margin:0 0 .5rem;opacity:.86;
  letter-spacing:.01em}
.cv-tagline{font-size:clamp(1.05rem,1.8vw,1.45rem);font-weight:600;margin:.9rem 0 0;line-height:1.5;
  max-width:34ch;word-break:keep-all;color:color-mix(in srgb,var(--cv-fg) 92%,var(--cv-accent))}
.cv-foot{display:flex;justify-content:space-between;align-items:flex-end;gap:1.4rem;flex-wrap:wrap;
  margin-top:2.6rem;padding-top:1.3rem;border-top:var(--tok-web-line-hair) solid color-mix(in srgb,var(--cv-fg) 22%,transparent)}
.cv-by{display:flex;flex-direction:column;gap:.35rem;font-size:.95rem}
.cv-authors{font-weight:700}
.cv-insts{display:flex;gap:.45rem 1.1rem;flex-wrap:wrap;opacity:.78;font-size:.88rem}
.cv-date{opacity:.7;font-size:.85rem;letter-spacing:.06em}
.cv-open{display:flex;gap:.7rem;align-items:center}
.cv-open a{color:var(--cv-fg);font-size:.88rem;font-weight:700;padding:.55rem 1.2rem;border-radius:var(--tok-web-radius-pill);
  border:var(--tok-web-line-hair) solid color-mix(in srgb,var(--cv-fg) 34%,transparent);text-decoration:none;
  backdrop-filter:blur(var(--tok-cover-blur));transition:background .15s,border-color .15s}
.cv-open a:hover{border-color:var(--cv-accent);background:color-mix(in srgb,var(--cv-accent) 18%,transparent)}
.cv-open a.go{background:var(--cv-accent);border-color:transparent;color:var(--cv-bg)}
.cv-open a.go:hover{filter:brightness(1.08);background:var(--cv-accent)}
/* 배치 4종 */
.layout-classic .cv-shade{background:linear-gradient(20deg,var(--cv-bg) 26%,
  color-mix(in srgb,var(--cv-bg) 55%,transparent) 52%,transparent 78%)}
.layout-band .cv-art{inset:0 0 38% 0;-webkit-mask-image:linear-gradient(var(--tok-web-mask-solid) 62%,transparent);
  mask-image:linear-gradient(var(--tok-web-mask-solid) 62%,transparent)}
.layout-band .cv-main{max-width:min(66rem,78%)}
.layout-centered{text-align:center}
.layout-centered .cv-art{-webkit-mask-image:radial-gradient(circle at 50% 40%,var(--tok-web-mask-solid) 26%,transparent 64%);
  mask-image:radial-gradient(circle at 50% 40%,var(--tok-web-mask-solid) 26%,transparent 64%)}
.layout-centered .cv-shade{background:linear-gradient(transparent 45%,var(--cv-bg) 82%)}
.layout-centered .cv-main{justify-self:center;max-width:min(60rem,86%)}
.layout-centered .cv-rule{margin-left:auto;margin-right:auto}
.layout-centered .cv-tagline{margin-left:auto;margin-right:auto}
.layout-split .cv-art{left:50%}
.layout-split .cv-shade{background:linear-gradient(90deg,var(--cv-bg) 50%,transparent 50%);
  border-left:0}
.layout-split::after{content:"";position:absolute;top:0;bottom:0;left:50%;width:var(--tok-cover-split-w);z-index:-1;
  background:linear-gradient(var(--cv-accent),var(--cv-accent2))}
.layout-split .cv-main{max-width:calc(50% - 3rem);align-self:center}
@media (max-width:$tok(cover.breakpoint)){
  .cv-main,.layout-band .cv-main,.layout-split .cv-main{max-width:100%;align-self:end}
  .layout-split .cv-art{left:0;bottom:55%}
  .layout-split .cv-shade{background:linear-gradient(transparent 30%,var(--cv-bg) 48%)}
  .layout-split::after{display:none}
  .layout-classic .cv-shade{background:linear-gradient(transparent 10%,var(--cv-bg) 62%)}
  .cv-foot{flex-direction:column;align-items:flex-start}
}
@media print{.cv-open{display:none}.book-cover{min-height:100vh}}
/* ── 목차 페이지 ── */
.contents-page .back{display:inline-block;margin-bottom:1.4rem;color:var(--ink-mut);font-size:.85rem;
  font-weight:650;letter-spacing:.04em}
.contents-page .hero h1{font-size:clamp(2rem,4.4vw,3.2rem);max-width:28ch}
"""


def _title_class(title: str) -> str:
    n = len(title or "")
    return " title-xlong" if n > 34 else (" title-long" if n > 18 else "")


def _palette_style(pal) -> str:
    if pal == "theme":
        return ("--cv-bg:var(--ink);--cv-fg:var(--ink-fg);"
                "--cv-accent:var(--accent);--cv-accent2:var(--gold)")
    return ";".join(f"--cv-{k}:{pal[k]}" for k in PALETTE_KEYS)


def render_cover_page(spec: dict, *, title: str, head: str, first_url: str,
                      logo_src: str = "", image_src: str = "") -> str:
    """확정된 표지 설계 → 표지 HTML (사이드바·목차·본문 없음)."""
    title = spec.get("title") or title
    art = (f'<img class="cv-image" src="{_esc(image_src)}" alt="">' if image_src
           else cover_art_svg(spec["motif"], int(spec.get("seed", 0))))
    ed_style = (f' style="background:{_esc(spec["edition_color"])}"'
                if spec.get("edition_color") else "")  # 판본 배지 색(토큰, F62)
    badges = "".join(
        f'<span class="badge {cls}"{ed_style if k == "edition" else ""}>{_esc(spec[k])}</span>'
        for k, cls in (("edition", "edition"), ("version", "version")) if spec.get(k)
    )
    top = (f'<div class="cv-top"><span class="cv-eyebrow">{_esc(spec.get("eyebrow", ""))}</span>'
           f'<div class="cv-badges">{badges}</div></div>')
    logo = f'<img class="cv-logo cover-logo" src="{_esc(logo_src)}" alt="logo">' if logo_src else ""
    sub = f'<p class="cv-subtitle">{_esc(spec["subtitle"])}</p>' if spec.get("subtitle") else ""
    tag = f'<p class="cv-tagline">{_esc(spec["tagline"])}</p>' if spec.get("tagline") else ""
    main = (f'<div class="cv-main">{logo}<h1 class="cv-title{_title_class(title)}">{_esc(title)}</h1>'
            f'<div class="cv-rule"></div>{sub}{tag}</div>')
    authors = spec.get("authors") or []
    insts = spec.get("institutions") or []
    by = ""
    if authors or insts:
        by = ('<div class="cv-by">'
              + (f'<span class="cv-authors">{_esc(" · ".join(authors))}</span>' if authors else "")
              + ('<span class="cv-insts">' + "".join(f"<span>{_esc(x)}</span>" for x in insts)
                 + "</span>" if insts else "")
              + "</div>")
    date = f'<span class="cv-date">{_esc(spec["date"])}</span>' if spec.get("date") else ""
    go = f'<a class="go" href="{_esc(first_url)}">읽기 시작 →</a>' if first_url else ""
    foot = (f'<div class="cv-foot"><div>{by}{date}</div>'
            f'<nav class="cv-open"><a href="contents.html">목차</a>{go}</nav></div>')
    cls = f'book-cover layout-{spec["layout"]} motif-{spec["motif"]}'
    return (
        f'<!doctype html>\n<html lang="ko">\n<head>\n{head}\n<title>{_esc(title)}</title>\n</head>\n'
        f'<body class="cover-body">\n<main class="{cls}" style="{_palette_style(spec["palette"])}">'
        f'<div class="cv-art">{art}</div><div class="cv-shade"></div>{top}{main}{foot}</main>\n'
        "<script>document.addEventListener('keydown',function(e){"
        "if(e.key==='ArrowRight'||e.key==='Enter'){location.href='contents.html';}});</script>\n"
        "</body>\n</html>\n"
    )


def cover_labels(nav: list) -> list[str]:
    """nav [(part_label, [(url, page_label)])] → 제안에 쓸 낱말 목록."""
    out: list[str] = []
    for part_label, pages in nav:
        out.append(part_label)
        out.extend(label for _url, label in pages)
    return out
