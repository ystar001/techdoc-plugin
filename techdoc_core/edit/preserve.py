"""편집이 원고에 더하지 않았는지 보는 바탕 — 수치 추출·카드 글 모으기 (v1.14 Task 2).

Task 3이 보존 대조를 이 모듈에 더한다. 여기서는 두 함수만 둔다. LLM 호출 0회.
"""
from __future__ import annotations

import re

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.qc.card_text import card_level_fields, sections_of

# 수치로 세지 않는 것 — 캡션 라벨 번호·REF 번호·「N장」·「N.N절」
_CAPTION_LABEL = re.compile(rf"{CAPTION_KINDS}\s*[\dA-Za-z][0-9A-Za-z.\-]*")
_REF_ID = re.compile(r"\[REF-[^\]]*\]")
_SECTION_REF = re.compile(r"\d+(?:\.\d+)+\s*절")
_CHAPTER_REF = re.compile(r"(?:제\s*)?\d+\s*장")
# 숫자(천 단위 쉼표·소수) + 붙은 단위(% · 영문 단위 · 한글 한 글자)
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(%|[A-Za-z]+|[가-힣])?")


def numbers_in(text: str) -> set[str]:
    """글 속 수치의 정규형 집합 — 천 단위 쉼표 없애고, 숫자와 단위 사이 빈칸 없앰(단위는 붙여 둠)."""
    s = _REF_ID.sub(" ", text or "")
    for rx in (_CAPTION_LABEL, _SECTION_REF, _CHAPTER_REF):
        s = rx.sub(" ", s)
    out: set[str] = set()
    for m in _NUMBER.finditer(s):
        out.add(m.group(1).replace(",", "") + (m.group(2) or "") + (m.group(3) or ""))
    return out


def _flat(value) -> list[str]:
    """dict·list에 든 글(str)을 차례대로 모은다."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _flat(v)]
    if isinstance(value, list):
        return [t for v in value for t in _flat(v)]
    return []


def card_text(card: dict) -> str:
    """독자가 보는 카드 글 — 본문·핵심요약·캡션·표·별첨 칸을 한 글로 이은 것(인용 확인의 대상)."""
    parts: list[str] = [str(card.get("title") or "")]
    parts += [body for _k, _t, body in card_level_fields(card)]
    for _k, title, body in sections_of(card):
        parts += [title, body]
    for key in ("figures", "diagrams"):
        for item in card.get(key) or []:
            if isinstance(item, dict):
                parts.append(str(item.get("caption") or ""))
    for key in ("conclusion", "formal_blocks", "tables", "meta", "split_summary"):
        parts += _flat(card.get(key))
    return "\n".join(p for p in parts if p)
