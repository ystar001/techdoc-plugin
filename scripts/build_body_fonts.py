"""동봉 본문 글꼴 만들기 — Pretendard 정적 TTF → WOFF2 (검증 V-90, 개발자용·LLM 호출 0회).

`techdoc_core/design/fonts.py`의 `FILES` 굵기마다 원본 정적 TTF(OFL 1.1)를 글자 하나 빼지 않고(부분집합
없음) WOFF2 그릇으로만 다시 담아 `renderers/assets/vendor/pretendard/`에 쓴다. 글꼴 안의 시각 값
(`head.modified`)을 다시 계산하지 않아 같은 원본 → 같은 바이트다. 끝나면 파일마다 `sha256  상대경로`를
출력한다 — 그 줄을 `vendor/MANIFEST.sha256`에 옮겨 적는다(이 도구는 목록 파일을 고치지 않는다).

필요: fontTools + brotli (`pip install fonttools brotli`). 원본 폴더에는 `Pretendard-<굵기 이름>.ttf`
(대소문자 무관)가 있어야 한다.

사용법:
    python -m scripts.build_body_fonts --src <원본 TTF 폴더> [--out <출력 폴더>]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from techdoc_core.design.fonts import FILES, FONT_DIR


def find_source(src_dir: Path, style: str) -> Path | None:
    want = f"pretendard-{style}.ttf".lower()
    return next((p for p in sorted(src_dir.iterdir()) if p.name.lower() == want), None)


def build(src_dir: Path, out_dir: Path) -> list[tuple[Path, str]]:
    """굵기마다 TTF → WOFF2. [(출력 경로, sha256)]. 원본이 없거나 가변 글꼴이면 ValueError."""
    from fontTools.ttLib import TTFont

    out_dir.mkdir(parents=True, exist_ok=True)
    done = []
    for weight, name, style in FILES:
        src = find_source(src_dir, style)
        if src is None:
            raise ValueError(f"원본 없음: Pretendard-{style}.ttf ({src_dir})")
        font = TTFont(src, recalcTimestamp=False, recalcBBoxes=False)
        if "fvar" in font:
            raise ValueError(f"가변 글꼴은 쓰지 않는다(정적 굵기 파일만): {src}")
        if font["OS/2"].usWeightClass != weight:
            raise ValueError(f"굵기 불일치: {src} = {font['OS/2'].usWeightClass}, 기대 {weight}")
        font.flavor = "woff2"
        dest = out_dir / name
        font.save(dest)
        done.append((dest, hashlib.sha256(dest.read_bytes()).hexdigest()))
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="build_body_fonts", description=__doc__.splitlines()[0])
    ap.add_argument("--src", required=True, help="원본 정적 TTF 폴더")
    ap.add_argument("--out", default=str(FONT_DIR), help="출력 폴더 (기본: 동봉 글꼴 폴더)")
    args = ap.parse_args(argv)
    try:
        done = build(Path(args.src), Path(args.out))
    except (ValueError, OSError, ImportError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    for dest, sha in done:
        print(f"{sha}  pretendard/{dest.name}   ({dest.stat().st_size:,} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
