"""self-model 섹션 키 → 한글 헤딩 매핑 (F12·F83②).

카드 절에 고유 `title`이 있으면 그것이 헤딩이다(F83② — 원문 절 제목을 고정 라벨로 바꾸지 않음).
없을 때만 Plan G의 위치 기본 헤딩(constants.DEFAULT_SECTION_TITLES)을 쓴다.
구 서술형 키(sec3_trends_*)도 위치(sec3)로 정규화해 매핑한다.
"""
from __future__ import annotations

import re

from techdoc_core.constants import DEFAULT_SECTION_TITLES

_SEC_PREFIX_RE = re.compile(r"^(sec[1-6])")


def section_key_to_heading(key: str, fallback: str = "", *,
                           card_title: str | None = None) -> str:
    """섹션 키 → 헤딩. 카드 절 제목 우선 → 위치(sec1~6) 기본 헤딩 → fallback 또는 키."""
    if card_title and card_title.strip():
        return card_title.strip()
    m = _SEC_PREFIX_RE.match(key)
    if m and m.group(1) in DEFAULT_SECTION_TITLES:
        return DEFAULT_SECTION_TITLES[m.group(1)]
    return fallback or key
