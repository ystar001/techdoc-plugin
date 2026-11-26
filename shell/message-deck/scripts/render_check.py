"""message-deck 껍데기 — PowerPoint로 렌더해 넘침을 재고 PNG로 내보낸다(원래 `render_check.py` 인자 그대로).

Usage: python render_check.py <deck.pptx> [--png] [--limit 6.9]
(플러그인 `scripts.deck_render_check` — Windows·PowerPoint가 없으면 건너뜀을 보고)
"""
import sys

from _techdoc import main

if __name__ == "__main__":
    sys.exit(main("render_check"))
