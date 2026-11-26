"""글 속 숫자 — 찾기·정규화 공용 (v1.12-h4, 결정 E23-1 · 요구 R3).

덱 수치 대조(qc V96)와 판 사실 보존(i4 V106 `edition.facts`)이 **같은 함수**로 숫자를 맞춘다 — 한쪽만
「1,187」과 「1187」을 같게 보면 두 게이트의 판정이 어긋난다.

- `to_halfwidth`: 전각 숫자·쉼표·마침표·부호·퍼센트(입력기·편집기 차이)를 반각으로.
- `iter_numbers(text)`: 숫자 토큰 [(찾은 글, NumTok)] — 숫자 꼴은 발표 생성기 수치 대조의
  `[-+]?\\d[\\d,]*(\\.\\d+)?`. 바로 뒤 만·억·조는 값에 곱하고, 바로 뒤 단위(`%p`·`%`·`°C`·`km` 등)는 단위로 싣는다.
  토큰 규칙(h4 리뷰 1차 I1):
  · 앞 글자가 **ASCII** 글자·숫자·밑줄·마침표면 토큰이 아니다 — 「A12」·「v1.12」·「x2.5」는 이름·판 번호다.
    한글 바로 뒤 숫자는 토큰이다(「약30%」→30, 「총3,000명」→3,000, 「연12회」→12, 「제3장」→3).
  · 마침표로 **셋 이상** 이은 숫자 열(날짜 「2026.11.24」·절 번호 「4.5.6」)은 성분마다 토큰(2026·11·24) —
    「11월 24일」과 맞는다. 마침표 하나는 소수(「1.5」·「2026.11」도 소수로 읽는다).
  · 「2026-11-24」의 `-11`은 앞이 숫자라 부호가 아니고 `11`이 토큰이다.
- `normalize_number(token)`: 숫자 글 하나 → `NumTok(value, unit, raw)` — 쉼표·`+`를 걷고 소수 끝 0을 지운
  값 글(「3.50」→「3.5」, 「1만」→「10000」). `raw`는 만·억·조를 곱하기 전 값(「1만」의 「1」).
- `digits(token)`: 부호·쉼표·소수점을 뺀 숫자 자릿수 — 한 자리 수는 대조하지 않는다(원본 규칙).

결정적, LLM 0회. 단위 목록은 i4가 넓힐 수 있다(값 비교는 단위와 무관).
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

__all__ = ["NUM_RE", "NumTok", "digits", "iter_numbers", "normalize_number", "to_halfwidth"]

# 전각 0~9(U+FF10~), 쉼표·마침표·더하기·빼기·퍼센트 — 글자는 코드 번호로 적는다(눈으로 헷갈리지 않게)
_FW_FROM = "".join(chr(0xFF10 + i) for i in range(10)) + chr(0xFF0C) + chr(0xFF0E) + chr(0xFF0B) \
    + chr(0xFF0D) + chr(0xFF05)
_FW_TO = "0123456789,.+-%"
_FW = str.maketrans(_FW_FROM, _FW_TO)

# 숫자 꼴 — 발표 생성기 수치 대조(numcheck)의 `[-+]?\d[\d,]*(\.\d+)?`. 앞 글자는 ASCII 글자·숫자·밑줄·마침표만
# 막는다(원본 `\w`는 한글까지 막아 「약30%」·「총3,000명」에서 숫자를 놓쳤다 — h4 리뷰 1차 I1). 마침표로 셋 이상 이은
# 숫자 열(날짜 2026.11.24·절 번호 4.5.6)은 `seq` 무리로 잡아 성분마다 토큰으로 낸다.
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])(?:(?P<seq>\d+(?:\.\d+){2,})|[-+]?\d[\d,]*(?:\.\d+)?)")
_MULT = {"만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
_UNIT = re.compile(r"\s?(%p|%|‰|°C|℃|㎡|㎞|㎏|km|cm|mm|kg|ha|m²|m|g|t)(?![A-Za-z])")


class NumTok(NamedTuple):
    value: str  # 정규화한 값 글(부호 포함, 만·억·조 곱함)
    unit: str = ""
    raw: str = ""  # 곱하기 전 값 글(만·억·조가 없으면 value와 같음)


def to_halfwidth(text: str) -> str:
    return str(text).translate(_FW)


def _canon(num: str) -> str | None:
    s = num.replace(",", "").lstrip("+")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return _fmt(d)


def _fmt(d: Decimal) -> str:
    out = format(d.normalize(), "f")
    return "0" if out in ("-0", "0") else out


def normalize_number(token: str) -> NumTok:
    """숫자 글 하나(「1,187」·「+3.50%」·「1만」·전각 꼴) → NumTok. 숫자가 없으면 ValueError."""
    s = to_halfwidth(token).strip()
    m = re.match(r"[-+]?\d[\d,]*(?:\.\d+)?", s)
    if not m:
        raise ValueError(f"숫자가 아님: {token!r}")
    raw = _canon(m.group(0))
    if raw is None:
        raise ValueError(f"숫자가 아님: {token!r}")
    rest = s[m.end():]
    value = raw
    if rest[:1] in _MULT:
        value = _fmt(Decimal(raw) * _MULT[rest[0]])
        rest = rest[1:]
    u = _UNIT.match(rest)
    return NumTok(value, u.group(1) if u else "", raw)


def iter_numbers(text: str) -> Iterator[tuple[str, NumTok]]:
    """글 속 숫자 토큰 [(찾은 숫자 글, NumTok)] — 찾은 글은 원래 꼴(쉼표·부호 그대로, 반각으로 바꾼 뒤)."""
    s = to_halfwidth(text)
    for m in NUM_RE.finditer(s):
        if m.group("seq"):  # 마침표로 이은 숫자 열 — 성분마다(단위·배수는 붙지 않음)
            for part in m.group("seq").split("."):
                yield part, normalize_number(part)
            continue
        yield m.group(0), normalize_number(s[m.start():m.end() + 4])


def digits(token: str) -> int:
    """부호·쉼표·소수점을 뺀 숫자 자릿수."""
    return sum(ch.isdigit() for ch in to_halfwidth(token))
