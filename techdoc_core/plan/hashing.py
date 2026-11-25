"""기획서 해시 — 승인 도장·낡음 판정의 기준 (v1.12-p1, 노트 5절).

`plan_sha256 = sha256(기획서.md를 UTF-8·`\\n` 줄끝·줄 끝 공백 제거로 정규화한 바이트)`.
편집기가 바꾸는 줄끝(CRLF)·BOM·줄 끝 공백만으로는 해시가 바뀌지 않는다. 내용이 한 글자라도 바뀌면 바뀐다.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

_TRAILING_WS = re.compile(r"[ \t]+$", flags=re.M)


def normalize_plan_text(text: str | bytes) -> bytes:
    """해시용 정규화: BOM 제거, `\\r\\n`·`\\r` → `\\n`, 줄 끝 공백·탭 제거 → UTF-8 바이트."""
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    text = text.removeprefix("﻿").replace("\r\n", "\n").replace("\r", "\n")
    return _TRAILING_WS.sub("", text).encode("utf-8")


def text_sha256(text: str | bytes) -> str:
    return hashlib.sha256(normalize_plan_text(text)).hexdigest()


def plan_sha256(path: str | Path) -> str:
    """기획서 파일의 정규화 해시(소문자 16진 64자)."""
    return text_sha256(Path(path).read_bytes())
