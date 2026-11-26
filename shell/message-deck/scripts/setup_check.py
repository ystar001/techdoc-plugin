"""message-deck 껍데기 — 실행 환경 점검(파이썬 패키지·테마 글꼴·PowerPoint).

Usage: python setup_check.py [테마 이름]
(테마 이름이 이 스킬 `themes/<이름>.yaml`이면 그 글꼴을, 아니면 플러그인 덱 토큰 글꼴을 본다)
"""
import sys

from _techdoc import main

if __name__ == "__main__":
    sys.exit(main("setup_check"))
