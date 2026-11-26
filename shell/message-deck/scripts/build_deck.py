"""message-deck 껍데기 — 설계 YAML → PPTX. 원래 `build_deck.py` 인자 그대로 플러그인 덱 생성기로 넘긴다.

Usage: python build_deck.py [--config deck.yaml] [spec.yaml …] [--out X.pptx] [--date YYYY-MM-DD] [--word-wrap on|off]
(플러그인 `scripts.deck_build` — 설정 `theme:`이 이 스킬 `themes/<이름>.yaml`이면 그 테마 파일을 쓴다)
"""
import sys

from _techdoc import main

if __name__ == "__main__":
    sys.exit(main("build_deck"))
