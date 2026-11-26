"""message-deck 껍데기 — 평면 SVG → 도형 목록(<이름>.shapes.json), 편집 가능한 도판용.

    python svg2shapes.py a.svg b.svg ...            # 전부 도형
    python svg2shapes.py --hybrid scene.svg ...     # 배경 그림 + 글자 상자
(플러그인 `techdoc_core.deck.shapes.svg_to_shapes` — 글자 폭은 이 스킬 기본 테마의 글꼴로 잰다)
"""
import sys

from _techdoc import main

if __name__ == "__main__":
    sys.exit(main("svg2shapes"))
