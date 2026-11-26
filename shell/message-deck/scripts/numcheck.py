"""message-deck 껍데기 — 설계 파일의 숫자가 원고에 있는지 대조한다(원래 `numcheck.py` 인자·출력 그대로).

Usage: python numcheck.py --config deck.yaml <spec.yaml> [원고키 …]
(플러그인 `techdoc_core.deck.checks.check_numbers` — qc V96과 같은 대조)
"""
import sys

from _techdoc import main

if __name__ == "__main__":
    sys.exit(main("numcheck"))
