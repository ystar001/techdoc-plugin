"""번호 꼴 — 절·표제·캡션·별첨 번호를 설정(`numbering.section`)에 따라 (v1.11-b, 설계 D3.2·F82).

시리즈 게이트는 아라비아 번호(`3.2`)를 가정했다. 로마 숫자로 부를 나눈 문서(`II.6.3`)나 문자가
가운데 오는 번호(`2.A.7`)는 표제를 못 알아보거나 절 참조를 끊어진 참조로 잘못 잡는다.

이식한 게이트는 **아라비아일 때 원본 정규식을 그대로 쓰고**, 다른 꼴일 때만 이 모듈의 조각을 쓴다
(차분 회귀에서 원본과 같은 건수를 지키기 위해).

로마 숫자 글자 집합은 `ROMAN`(`[IVXLC]` — `techdoc_core.card_id`와 같음, v1.11-c)으로 통일한다.
"""
from __future__ import annotations

import re

from techdoc_core.constants import (
    CAPTION_KINDS as CAPTION_KINDS,  # 재노출 — qc 게이트들이 여기서 import
)

# 로마 숫자 부 번호 — card_id._ROMAN_RE와 같은 글자 집합(I·V·X·L·C, 부 100개까지)
ROMAN = r"[IVXLC]+"

SECTION_NUM = {
    "arabic": r"\d+(?:\.\d+)+",
    "roman": rf"{ROMAN}(?:\.\d+)+",
    "letter_middle": r"\d+\.[A-Z]\.\d+(?:\.\d+)*",
}
_HEAD_NUM = {
    "arabic": r"[0-9][0-9A-Za-z.\-]*",  # 원본 prose_gates.HEAD
    # 로마 숫자 뒤에 영문자가 바로 붙으면 낱말(「Introduction」·「Cloud」)이지 번호가 아니다
    "roman": rf"(?:{ROMAN}(?![A-Za-z])|[0-9])[0-9A-Za-z.\-]*",
    "letter_middle": r"[0-9][0-9A-Za-z.\-]*",
}
_CAPTION_NUM = {
    "arabic": r"\d+(?:\.\d+)*-\d+",
    # 별첨 캡션 「표 A.1-1」·「그림 B.2-3」 — 머리가 별첨 문자 한 자(F82)
    "roman": rf"(?:{ROMAN}|\d+|[A-Z])(?:\.\d+)*-\d+",
    "letter_middle": r"\d+(?:\.[A-Z0-9]+)*-\d+",
}


def _style(style: str | None) -> str:
    return style if style in SECTION_NUM else "arabic"


def section_num(style: str | None) -> str:
    """절 번호 정규식 조각(묶음 없음)."""
    return SECTION_NUM[_style(style)]


def section_ref_re(style: str | None) -> re.Pattern:
    """본문 속 절 참조 「3.2절」·「II.6.3절」 — 1번 묶음이 번호."""
    return re.compile(rf"(?<![\w.])({section_num(style)})\s*절")


def head_re(style: str | None) -> re.Pattern:
    """`##`~`####` 표제 — 묶음 (레벨 #들, 번호, 표제 글)."""
    return re.compile(rf"^(#{{2,4}})\s+({_HEAD_NUM[_style(style)]})\s+(.+?)\s*$")


def caption_num_re(style: str | None) -> re.Pattern:
    """캡션 번호 「3-2」·「II.8-1」 (F82)."""
    return re.compile(_CAPTION_NUM[_style(style)])


# 캡션 정의줄의 도표 종류와 번호 조각 — 카드 게이트(check_v2 CAP_PLAIN_AHEAD)와 산문 게이트(prose_gates
# CAP_PLAIN)가 같은 문자열을 따로 적던 것을 한 곳에(F82). 번호는 ASCII만 받는다(한글을 먹지 않게)
# CAPTION_KINDS는 렌더러도 쓰므로 하위 층 constants에 두고 여기서 다시 내보낸다(기존 import 유지).
CAPTION_TOKEN = r"[\dA-Za-z][0-9A-Za-z.\-]*"
_ROMAN_CAP_LINE = re.compile(
    rf"(?m)^((?:\*\*)?{CAPTION_KINDS}\s*)({_CAPTION_NUM['roman']})(?=[ \t])")
_ROMAN_CAP_CHART = re.compile(
    rf'("caption"\s*:\s*"{CAPTION_KINDS}\s*)({_CAPTION_NUM["roman"]})(?=\s)')


def normalize_captions(text: str, style: str | None) -> str:
    """번호 뒤 마침표 없는 캡션을 원본 캡션 꼴로 (F82) — arabic·letter_middle은 그대로 돌려준다.

    로마 숫자 문서는 캡션을 「**표 I.1-1 제목**」·「그림 IV.19-1 제목」처럼 번호 뒤 마침표 없이 적는다.
    원본 캡션 정규식은 번호 뒤 마침표를 요구하므로, roman이면 줄 첫머리(또는 차트 caption)의 캡션 번호
    (`caption_num_re`) 뒤에 마침표를 넣어 원본 정규식이 그대로 알아보게 한다. 줄 수는 바뀌지 않는다.
    본문 호출 「표 IV.18-8은」은 번호 뒤가 빈칸이 아니라 건드리지 않는다.
    """
    if _style(style) != "roman":
        return text
    text = _ROMAN_CAP_LINE.sub(r"\1\2.", text)
    return _ROMAN_CAP_CHART.sub(r"\1\2.", text)


_LEAD = {"arabic": r"[0-9]+", "roman": ROMAN, "letter_middle": r"[0-9]+"}
_SECTION_FILE = {
    "arabic": r"^(\d+)\.(\d+)([^.\s]*)\.\s",  # 원본 prose_gates._SEC_FILE
    "roman": rf"^({ROMAN})\.(\d+)([^.\s]*)\.\s",
    "letter_middle": r"^(\d+)\.([A-Z0-9]+(?:\.\d+)*)([^.\s]*)\.\s",
}


def lead_num(style: str | None) -> str:
    """번호의 첫 마디(부·장) 조각 — arabic `[0-9]+` · roman `[IVXLC]+`."""
    return _LEAD[_style(style)]


def head_num(style: str | None) -> str:
    """표제 번호 조각(묶음 없음) — arabic은 원본 prose_gates.HEAD의 번호 꼴."""
    return _HEAD_NUM[_style(style)]


def section_file_re(style: str | None) -> re.Pattern:
    """렌더 트리의 절 파일 이름 「3.1. 제목.md」·「II.6. 제목.md」."""
    return re.compile(_SECTION_FILE[_style(style)])


def appendix_letters(extra: dict | None) -> str:
    """별첨 문자 범위(정규식 문자 집합 안쪽) — 기본 A-Z, `extra.structure.appendix_letters`로."""
    return ((extra or {}).get("structure") or {}).get("appendix_letters") or "A-Z"
