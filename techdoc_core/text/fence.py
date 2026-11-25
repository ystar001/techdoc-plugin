"""md 코드 펜스 — 여는 줄·닫는 줄 판별과 본문에 맞는 펜스 길이 (F83① 리뷰 1차).

CommonMark 규칙: 백틱 3개 이상으로 열고, 같은 길이 이상의 백틱만 있는 줄로 닫는다. 본문에 ```가
든 mermaid를 펜스 4개로 감싸면 안쪽 ```에서 일찍 닫히지 않는다. 렌더러(`markdown_tree`)·IR
(`render.ir`)·웹북 md2html이 같은 규칙을 쓴다. LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import re

_OPEN_RE = re.compile(r"^[ \t]*(`{3,})[ \t]*([\w-]*)")
_BACKTICK_RUN = re.compile(r"`+")


def fence_open(line: str) -> tuple[int, str] | None:
    """여는 펜스 줄이면 (백틱 수, 언어), 아니면 None."""
    m = _OPEN_RE.match(line)
    if not m:
        return None
    return len(m.group(1)), m.group(2)


def is_fence_close(line: str, width: int) -> bool:
    """`width`개 이상의 백틱만 있는 줄(앞뒤 공백 허용)이면 닫는 줄."""
    s = line.strip()
    return len(s) >= width and set(s) == {"`"}


def fence_for(body: str) -> str:
    """본문 안 최장 백틱 연속 + 1 (최소 3)."""
    longest = max((len(m.group(0)) for m in _BACKTICK_RUN.finditer(body or "")), default=0)
    return "`" * max(3, longest + 1)
