"""message-deck 껍데기 — 렌더 PNG 폴더(sNNN.png)를 여러 장씩 모은 확인용 이미지(_sheet_NN.png)로 만든다.

Usage: python contact_sheet.py <png폴더> [장수=12]
(플러그인 `scripts.deck_render_check.contact_sheet`)
"""
import sys

from _techdoc import main

if __name__ == "__main__":
    sys.exit(main("contact_sheet"))
