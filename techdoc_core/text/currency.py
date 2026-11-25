"""통화 `$` 판별 하나 — 웹북 수식 보호와 qc 수식 게이트가 같이 쓴다 (F74①·F83⑤).

수식의 형태는 열려 있고 통화의 형태는 닫혀 있다. 그래서 「수식 표식(_ ^ = { })이 없으면
통화」(열린 쪽을 정의)가 아니라 **통화 꼴을 닫힌 목록으로 정의**하고, 거기에 맞을 때만 통화로 본다.
`$2(m+s)$`·`$1/n$`·`$0 < e(X) < 1$`·`$n \\ge 15/q$` 같은 수식은 표식 없이도 수식으로 남는다.
"""
from __future__ import annotations

import re

# 여는 `$` 바로 뒤부터 다음 `$`·줄 끝 앞까지의 조각(segment)에 대한 닫힌 통화 꼴
_UNIT_FORMS = (
    re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?"),  # 1,220
    re.compile(r"^\d+(?:\.\d+)?\s*(?:(?:[MBKT]|bn)(?![A-Za-z])|USD|EUR|JPY|KRW|달러|원|억|만|조)"),  # 670M·$570B의·25 USD·210달러
)
_BARE_AMOUNT = re.compile(r"^\d+(?:\.\d+)?")  # 단위 없는 금액 — 아래 조건을 만족할 때만
# 숫자 뒤가 수식 연산자·LaTeX 명령이면 수식이다
_MATH_TAIL = re.compile(r"^\s*[<>=+\-*/^_\\|]")


def is_currency(segment: str) -> bool:
    r"""`$` 뒤 조각이 통화 금액이면 True. 백슬래시로 끝나면 LaTeX이므로 False.

    - 단위가 붙은 꼴(`1,220`·`670M`·`25 USD`·`210달러`)은 뒤가 수식 연산자가 아닐 때 통화.
    - 단위 없는 금액(`$420 이다 …`·`$2889.39 … `)은 조각이 공백으로 끝날 때만 통화 —
      TeX에서 닫는 `$` 앞에는 공백이 올 수 없으므로 그 `$`는 짝이 아니라 다음 금액의 여는 `$`다.
      숫자 뒤가 연산자·LaTeX 명령(`0.05 < p`·`0.95 \le x`·`1.00 + x`)이면 수식이다.
    """
    if segment.rstrip().endswith("\\"):
        return False
    for pat in _UNIT_FORMS:
        m = pat.match(segment)
        if m:
            return not _MATH_TAIL.match(segment[m.end():])
    m = _BARE_AMOUNT.match(segment)
    if m and segment[-1:].isspace() and len(segment) > m.end():
        return not _MATH_TAIL.match(segment[m.end():])
    return False
