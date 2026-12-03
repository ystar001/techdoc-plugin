"""CLI 공용 — Windows cp949 콘솔에서 한글·「—」 출력으로 죽지 않게 stdout·stderr를 UTF-8로 (G14).

`scripts/__init__.py`가 패키지를 읽을 때 한 번 부른다 — 모든 `python -m scripts.*` 진입점에 걸린다(V-39).
CLI의 main() 앞에서 다시 불러도 해가 없다.
"""
from __future__ import annotations

import contextlib
import sys


def ensure_utf8_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
