"""동봉 본문 글꼴 — Pretendard 정적 굵기 파일과 그 @font-face (검증 V-90).

본문 글꼴(토큰 `font.body` 첫 이름)이 시스템에 없는 PC에서도 책 PDF 본문이 내장 글꼴(Type3 아님)로 찍히고
웹북도 같은 글꼴로 보이도록 플러그인 안에 둔다(`renderers/assets/vendor/pretendard/`). 파일은 공식 배포본
(Pretendard 1.3.9 `dist/web/static/woff2/` — 전체 글자, 부분집합 판 아님)을 **고치지 않고** 그대로 두고, 공식
`LICENSE`(SIL OFL 1.1, 예약 글꼴 이름 Pretendard)를 같이 둔다 — 예약 이름 때문에 변환·부분집합본은 이 이름으로
동봉하지 않는다. **가변(Variable) 글꼴이 아니라 정적 굵기 파일**만 — 굵기는 인쇄·웹 CSS가 실제로 쓰는 값을 세어 정했다
(400·600·700·800, 사이 값은 CSS 굵기 맞춤 규칙이 가까운 면을 고른다).

- 인쇄(`print`): `url()`만 — 시스템 글꼴을 먼저 찾지 않는다. 시스템에 가변 글꼴이 깔려 있으면 Chromium이
  그것을 Type3로 박을 수 있어서다. 절대 `file:` URI 접두를 받는다.
- 웹(`web`): `local()`(전체 이름·PostScript 이름) 뒤 `url()` — 설치돼 있으면 내려받지 않는다. 접두는 CSS
  파일 기준 상대 경로.
기호 글꼴 면(`pdf_book.symbol_font_css`, V-60)은 따로 그대로 둔다.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

FAMILY = "Pretendard"
FONT_DIR = Path(__file__).resolve().parent.parent / "renderers" / "assets" / "vendor" / "pretendard"
LICENSE_FILE = "LICENSE"   # 공식 배포본 원문 그대로(저작권·예약 글꼴 이름·OFL 1.1)
# (굵기, 파일 이름, 굵기 이름) — 파일 이름은 공식 배포본의 정적 파일 이름 그대로
FILES: tuple[tuple[int, str, str], ...] = (
    (400, "Pretendard-Regular.woff2", "Regular"),
    (600, "Pretendard-SemiBold.woff2", "SemiBold"),
    (700, "Pretendard-Bold.woff2", "Bold"),
    (800, "Pretendard-ExtraBold.woff2", "ExtraBold"),
)


@dataclass(frozen=True)
class BundledFont:
    family: str
    weight: int
    path: Path

    @property
    def style_name(self) -> str:
        return next((s for w, _f, s in FILES if w == self.weight), "Regular")


def bundled_body_fonts(font_dir: Path | None = None) -> list[BundledFont]:
    """동봉된 본문 글꼴 파일(있는 것만, 굵기 차례). 폴더가 없으면 빈 목록."""
    d = font_dir or FONT_DIR
    return [BundledFont(FAMILY, w, d / name) for w, name, _s in FILES if (d / name).is_file()]


def _q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def body_font_face_css(mode: Literal["print", "web"], href_prefix: str,
                       family: str | None = None, font_dir: Path | None = None) -> str:
    """동봉 글꼴의 @font-face 규칙(굵기마다 하나). 동봉 파일이 없거나 `family`(토큰 `font.body` 첫 이름)가
    동봉 가족과 다르면 빈 문자열 — 다른 글꼴을 고른 프로젝트에 엉뚱한 면을 걸지 않는다."""
    if mode not in ("print", "web"):
        raise ValueError(f"mode는 print|web: {mode!r}")
    if family is not None and family.strip().strip("'\"").lower() != FAMILY.lower():
        return ""
    rules = []
    for f in bundled_body_fonts(font_dir):
        url = f"url({_q(href_prefix + f.path.name)}) format(\"woff2\")"
        if mode == "web":
            names = [f"{FAMILY} {f.style_name}", f"{FAMILY}-{f.style_name}"]
            src = ",".join(f"local({_q(n)})" for n in names) + "," + url
        else:
            src = url
        display = "block" if mode == "print" else "swap"   # 인쇄는 글꼴을 다 받은 뒤 찍는다
        rules.append(f"@font-face{{font-family:{_q(FAMILY)};src:{src};font-weight:{f.weight};"
                     f"font-style:normal;font-display:{display}}}")
    return "\n".join(rules) + ("\n" if rules else "")
