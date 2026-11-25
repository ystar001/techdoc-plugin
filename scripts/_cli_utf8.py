"""CLI 공용 — Windows cp949 콘솔에서 한글·「—」 출력으로 죽지 않게 stdout·stderr를 UTF-8로 (G14).

새 CLI는 main() 앞에서 `ensure_utf8_streams()`를 부른다(다른 스크립트도 차차 이 함수로).
"""
from __future__ import annotations

import contextlib
import sys


def ensure_utf8_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
