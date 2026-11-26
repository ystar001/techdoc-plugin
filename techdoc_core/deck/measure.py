"""글자 폭 실측·줄 수 추정 — PPTX 덱 생성기 공용 (v1.12-h2, 결정 E23-1).

발표 생성기의 측정기를 옮겼다. 글꼴 파일로 글자 폭을 재고 PowerPoint 한국어 기본(어절 단위) 줄바꿈을
흉내 낸다. 넘침 예측(`n_lines`)과 어절 줄바꿈 위치(`break_points`)가 이 값에 기대므로:

- 글꼴 파일은 토큰 `deck.font.body`(이름 목록)로 **시스템 글꼴**에서 찾는다 — 코드에 경로를 두지 않는다.
  목록에서 처음 설치된 글꼴을 쓰고, 덱에도 그 이름을 적는다(잰 글꼴 = 그리는 글꼴).
- 원본 꼴 테마의 `font_files`(토큰 `deck.font.files`, 파일 이름 두 개)가 있으면 그 파일 이름을 시스템 글꼴
  목록에서 찾는다.
- 못 찾으면 `FontMissingError` — 대략치로 조용히 바꾸지 않는다(넘침 예측이 틀어진다).

Pillow는 `[deck]` 선택 의존성이다(함수 안에서 import). LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import functools
import os
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = ["FontFallbackWarning", "FontMissingError","FontSet", "Measure", "find_font", "plain", "resolve_fonts", "runs"]

DOCTOR_HINT = ("글꼴 진단: `python -m scripts.doctor` — 덱 글꼴을 설치하거나 프로젝트 토큰 "
               "`deck.font.body`에 설치된 글꼴 이름을 앞에 둔다")

# 글꼴 스타일 이름 → 굵기 (가까운 굵기 고르기)
_STYLE_WEIGHT = {"thin": 100, "extralight": 200, "ultralight": 200, "light": 300, "semilight": 350,
                 "regular": 400, "normal": 400, "book": 400, "medium": 500, "semibold": 600,
                 "demibold": 600, "bold": 700, "extrabold": 800, "ultrabold": 800, "heavy": 900,
                 "black": 900}


class FontMissingError(RuntimeError):
    """덱 글꼴을 시스템에서 찾지 못함 — 넘침 예측이 틀어지므로 대체하지 않고 멈춘다."""


class FontFallbackWarning(UserWarning):
    """굵은 글꼴 파일이 없어 보통 굵기 파일로 대신 잰다 — 조용히 넘기지 않고 알린다."""


def runs(s: str) -> list[tuple[str, bool]]:
    """'**굵게**' 표기를 (text, bold) 런으로. 짝이 안 맞으면 표식만 지운다."""
    parts = s.split("**")
    if len(parts) % 2 == 0:
        return [(s.replace("**", ""), False)]
    return [(t, i % 2 == 1) for i, t in enumerate(parts) if t]


def plain(s: str) -> str:
    return s.replace("**", "")


# ── 시스템 글꼴 찾기 ──

@functools.lru_cache(maxsize=1)
def _system_fonts() -> tuple[str, ...]:
    """시스템 글꼴 파일 목록(정렬) — OS 표준 글꼴 폴더·등록 정보에서(matplotlib 목록 함수)."""
    from matplotlib import font_manager

    return tuple(sorted(set(font_manager.findSystemFonts())))


@functools.lru_cache(maxsize=4096)
def _font_name(path: str) -> tuple[str, str] | None:
    from PIL import ImageFont

    try:
        fam, style = ImageFont.truetype(path, 10).getname()
    except Exception:
        return None
    return (fam or "", style or "")


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _family_files(family: str) -> dict[str, str]:
    """글꼴 이름 → {스타일: 파일}. 파일 이름에 글꼴 이름이 든 것부터 보고, 없으면 모두 읽는다."""
    key = _norm(family)
    files = _system_fonts()
    quick = [p for p in files if key and key in _norm(Path(p).stem)]
    for pool in (quick, files):
        out: dict[str, str] = {}
        for p in pool:
            nm = _font_name(p)
            if nm and _norm(nm[0]) == key:
                out.setdefault(_norm(nm[1]) or "regular", p)
        if out:
            return out
    return {}


def find_font(family: str, weight: int = 400) -> str | None:
    """글꼴 이름·굵기 → 가장 가까운 굵기의 파일 경로(없으면 None)."""
    styles = _family_files(family)
    if not styles:
        return None
    return styles[min(sorted(styles), key=lambda s: abs(_STYLE_WEIGHT.get(s, 400) - weight))]


def _find_file(name: str) -> str | None:
    want = name.lower()
    for p in _system_fonts():
        if os.path.basename(p).lower() == want:
            return p
    return None


@dataclass(frozen=True)
class FontSet:
    """덱이 쓰는 글꼴 — 이름(덱에 적는 이름)과 보통·굵게 파일."""

    family: str
    regular: str
    bold: str


def resolve_fonts(tokens: Any) -> FontSet:
    """토큰 → 덱 글꼴. `deck.font.files`가 있으면 그 파일 이름, 없으면 `deck.font.body` 이름 목록."""
    names = tokens.get("deck.font.body")
    names = [names] if isinstance(names, str) else [str(n) for n in names]
    families = [n for n in names if n.lower() not in ("sans-serif", "serif", "monospace")]
    if "deck.font.files" in tokens.names():
        files = [str(f) for f in tokens.get("deck.font.files")]
        found = [_find_file(f) for f in files[:2]]
        if len(found) < 2 or not all(found):
            miss = [f for f, p in zip(files[:2], found, strict=False) if not p] or files
            raise FontMissingError(f"덱 글꼴 파일을 시스템 글꼴에서 찾지 못함: {', '.join(miss)} "
                                   f"(토큰 deck.font.files). {DOCTOR_HINT}")
        return FontSet(families[0] if families else Path(found[0]).stem, found[0], found[1])
    for fam in families:
        reg = find_font(fam, 400)
        if reg:
            bold = find_font(fam, 700)
            if not bold or bold == reg:
                warnings.warn(f"덱 글꼴 {fam}의 굵은 파일이 없어 굵은 글자도 보통 굵기 파일로 잰다 — "
                              f"굵은 글자 넘침 예측이 어긋날 수 있다. {DOCTOR_HINT}",
                              FontFallbackWarning, stacklevel=2)
                bold = reg
            return FontSet(fam, reg, bold)
    raise FontMissingError(f"덱 글꼴을 시스템 글꼴에서 찾지 못함: {', '.join(names)} "
                           f"(토큰 deck.font.body). {DOCTOR_HINT}")


# ── 측정 ──

class Measure:
    """글꼴 파일로 잰 글자 폭(em)과 단어 단위 줄 접기. `wrap_factor`는 어절 줄바꿈일 때 0.93."""

    def __init__(self, fonts: FontSet) -> None:
        from PIL import ImageFont

        self.fonts = fonts
        self._f = {False: ImageFont.truetype(fonts.regular, 100),
                   True: ImageFont.truetype(fonts.bold, 100)}
        self._w: dict[tuple[bool, str], float] = {}
        self.wrap_factor = 0.97

    def cw(self, ch: str, bold: bool) -> float:
        key = (bold, ch)
        v = self._w.get(key)
        if v is None:
            v = self._f[bold].getlength(ch) / 100
            self._w[key] = v
        return v

    def _starts(self, para: str, avail: float, words_only: bool = False) -> list[int]:
        """한 문단을 단어 단위로 접었을 때 각 줄이 시작하는 글자 위치(굵게 표식 제외한 기준)."""
        chars = [(c, b) for txt, b in runs(para) for c in txt]
        words, cur, wstart = [], [], 0
        for pos, (c, b) in enumerate(chars):
            if not cur:
                wstart = pos
            cur.append((c, b))
            if c == " ":
                words.append((wstart, cur))
                cur = []
        if cur:
            words.append((wstart, cur))
        starts, x = [0], 0.0
        for ws, wd in words:
            body = sum(self.cw(c, b) for c, b in wd if c != " ")
            sp = sum(self.cw(c, b) for c, b in wd if c == " ")
            if x + body <= avail:
                x += body + sp
                continue
            if body > avail and words_only:  # 단어 안은 끊지 않는다 — 넘치는 단어는 PowerPoint에 맡긴다
                if x > 0:
                    starts.append(ws)
                x = body + sp
                continue
            if body > avail:  # 한 단어가 한 줄보다 길면 글자 단위로 끊긴다
                for k, (c, b) in enumerate(wd):
                    w_ = self.cw(c, b)
                    if x + w_ > avail and x > 0:
                        starts.append(ws + k)
                        x = 0.0
                    x += w_
                continue
            if x > 0:
                starts.append(ws)
            x = body + sp
        return starts

    def _avail(self, width_in: float, size: float) -> float:
        return max(0.3, (width_in * 72 - 5) * self.wrap_factor / size)  # em 단위 한 줄 폭

    def n_lines(self, s: str, width_in: float, size: float) -> int:
        avail = self._avail(width_in, size)
        return sum(len(self._starts(para, avail))
                   for para in s.replace("<br>", "\n").split("\n"))

    def break_points(self, para: str, width_in: float, size: float) -> list[int]:
        """줄바꿈을 넣을 글자 위치(첫 줄 제외). 한글 어절 단위 줄바꿈에 쓴다."""
        return self._starts(para, self._avail(width_in, size), words_only=True)[1:]

    def set_word_wrap(self, on: bool) -> None:
        self.wrap_factor = 0.93 if on else 0.97
