"""색각 이상 시뮬레이션(Machado 2009, 심각도 1.0)·sRGB→Lab ΔE76 — 차트 팔레트 검증용 테스트 도우미."""
from __future__ import annotations

import itertools

_MACHADO = {
    "protan": ((0.152286, 1.052583, -0.204868),
               (0.114503, 0.786281, 0.099216),
               (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968),
               (0.280085, 0.672501, 0.047413),
               (-0.011820, 0.042940, 0.968881)),
}


def rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _lin(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _gam(v: float) -> float:
    v = min(1.0, max(0.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def simulate(c: tuple[float, float, float], kind: str) -> tuple[float, float, float]:
    if kind == "normal":
        return c
    lin = [_lin(v) for v in c]
    m = _MACHADO[kind]
    return tuple(_gam(sum(m[i][j] * lin[j] for j in range(3))) for i in range(3))


def lab(c: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (_lin(v) for v in c)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e76(a: tuple, b: tuple) -> float:
    return sum((p - q) ** 2 for p, q in zip(lab(a), lab(b), strict=True)) ** 0.5


def min_pairwise(hexes: list[str], kind: str) -> tuple[float, tuple[int, int]]:
    sims = [simulate(rgb(h), kind) for h in hexes]
    return min((delta_e76(sims[i], sims[j]), (i, j))
               for i, j in itertools.combinations(range(len(sims)), 2))
