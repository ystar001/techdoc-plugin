"""통화 `$` 판별 하나 — 웹북 수식 보호와 qc 수식 게이트가 같이 쓴다 (F74①·F83⑤).

수식의 형태는 열려 있고 통화의 형태는 닫혀 있다. 그래서 「수식 표식(_ ^ = { })이 없으면
통화」(열린 쪽을 정의)가 아니라 **통화 꼴을 닫힌 목록으로 정의**하고, 거기에 맞을 때만 통화로 본다.
`$2(m+s)$`·`$1/n$`·`$0 < e(X) < 1$`·`$n \\ge 15/q$` 같은 수식은 표식 없이도 수식으로 남는다.
"""
from __future__ import annotations

import re

# 여는 `$` 바로 뒤부터 다음 `$`·줄 끝 앞까지의 조각(segment)에 대한 닫힌 통화 꼴
_CLOSED = (
    re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?"),  # 1,220
    re.compile(r"^\d+(?:\.\d+)?\s*(?:[MBK]\b|USD|EUR|JPY|KRW|달러|원|억|만)"),  # 670M·25 USD·210달러
    # 소수 둘째 자리까지 쓴 금액 — 뒤에 글이 이어질 때만(`$3.14$`처럼 수식으로 닫히는 꼴은 제외)
    re.compile(r"^\d+\.\d{2}(?=[\s,.;:)…]|[^\x00-\x7f])"),
)


def is_currency(segment: str) -> bool:
    """`$` 뒤 조각이 통화 금액이면 True. 백슬래시로 끝나면 LaTeX이므로 False."""
    if segment.rstrip().endswith("\\"):
        return False
    return any(p.match(segment) for p in _CLOSED)
