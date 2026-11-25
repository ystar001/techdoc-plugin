"""기획서 해시 — 승인 도장·낡음 판정의 기준 (v1.12-p1, 노트 5절).

`plan_sha256 = sha256(기획서.md를 UTF-8·`\\n` 줄끝·줄 끝 공백 제거·끝 줄바꿈 하나로 정규화한 바이트)`.

정규화가 **무시하는 것**(편집기·운영체제 차이일 뿐 내용이 아님): 맨 앞 BOM 하나, 줄끝 꼴(CRLF·CR → LF),
줄 끝의 공백·탭, 파일 끝 줄바꿈 **하나**의 있고 없음(끝에 줄바꿈이 없으면 하나를 붙여 본다 — v1.12-p3 리뷰 1차 M8).
**무시하지 않는 것**(바뀌면 해시가 바뀜): 그 밖의 모든 글자 — 줄 앞 들여쓰기, 빈 줄의 수(파일 끝 빈 줄 포함),
유니코드 정규형(NFC·NFD 차이), 전각·반각, `>` 안내 줄·HTML 주석까지.
안내 줄·주석은 파서가 읽지 않아도 사람이 본 판의 일부이므로 해시에 넣는다(승인한 글 = 해시한 글).
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

_TRAILING_WS = re.compile(r"[ \t]+$", flags=re.M)
_BOM = chr(0xFEFF)


def normalize_plan_text(text: str | bytes) -> bytes:
    """해시용 정규화: BOM 제거, `\\r\\n`·`\\r` → `\\n`, 줄 끝 공백·탭 제거, 끝 줄바꿈이 없으면 하나 붙임 → UTF-8."""
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    text = text.removeprefix(_BOM).replace("\r\n", "\n").replace("\r", "\n")
    text = _TRAILING_WS.sub("", text)
    if text and not text.endswith("\n"):
        text += "\n"
    return text.encode("utf-8")


def text_sha256(text: str | bytes) -> str:
    return hashlib.sha256(normalize_plan_text(text)).hexdigest()


def plan_sha256(path: str | Path) -> str:
    """기획서 파일의 정규화 해시(소문자 16진 64자)."""
    return text_sha256(Path(path).read_bytes())
