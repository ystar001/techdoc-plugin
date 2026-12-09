"""편집 검토 훑음 목록 — 카드의 도표·핵심요약 목록 (v1.14 Task 2).

판정 파일이 이 목록을 빠짐없이 덮었는지 `edit_check --review`가 본다. LLM 호출 0회.
"""
from __future__ import annotations

import re

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.qc.card_text import card_level_fields, sections_of

# 캡션 정의줄 — 굵은 정본 꼴(`**표 1.1-1.** 제목`)과 굵게 없는 꼴(`표 1.1-1. 제목`)
_CAPTION_DEF = re.compile(
    rf"(?m)^(?:\*\*)?({CAPTION_KINDS})\s*([\dA-Za-z][0-9A-Za-z.\-]*?)\.(?:\*\*|[ \t])")


def card_figures(card: dict) -> list[str]:
    """카드 도표 이름 — 본문 캡션 정의줄 라벨(`표 1.1-1`)을 등장 순으로, 이어 `figures[i]`·`diagrams[i]`."""
    names: list[str] = []
    for _k, _t, body in sections_of(card):
        for m in _CAPTION_DEF.finditer(body):
            label = f"{m.group(1)} {m.group(2)}"
            if label not in names:
                names.append(label)
    for key in ("figures", "diagrams"):
        items = card.get(key)
        if isinstance(items, list):
            names += [f"{key}[{i}]" for i, it in enumerate(items) if isinstance(it, dict)]
    return names


def card_summaries(card: dict) -> list[str]:
    """핵심요약 칸이 있으면 `[카드 id]`, 없으면 `[]`."""
    if any(k == "quick_summary" for k, _t, _b in card_level_fields(card)):
        return [str(card.get("card_id") or "")]
    return []
