"""마크다운 표의 끊김 판정 — 렌더러(표 정규화)와 qc(PLG-RD-table_split)가 같은 규칙을 쓴다 (v1.12-c5, F71③).

잇는 자리는 둘뿐이다(빈 줄이 정확히 하나일 때):
① 머리행과 구분선 사이 — 머리행 바로 뒤 빈 줄, 그다음 줄이 구분선
② 머리행·구분선을 가진 표 안의 연속 행 사이 — 빈 줄 뒤 행이 새 표의 머리행(다음 줄이 구분선)이 아님
구분선 없는 파이프 문단끼리, 빈 줄 둘 이상 떨어진 행(표 아래 「| 주: … |」)은 잇지 않는다. 코드 펜스 안은 보지 않는다.
"""

from __future__ import annotations

import re

ROW = re.compile(r"^\s*\|.*\|\s*$")
SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def table_gaps(lines: list[str]) -> list[tuple[int, int]]:
    """이을 빈 줄 구간 [(빈 줄 시작 인덱스, 다음 행 인덱스)] — 본문 차례대로."""
    gaps: list[tuple[int, int]] = []
    fence: str | None = None
    in_table = False  # 지금 줄까지가 머리행·구분선을 가진 표 안인가
    i, n = 0, len(lines)
    while i < n:
        ln = lines[i]
        fm = _FENCE.match(ln)
        if fence is not None:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if fm:
            fence, in_table = fm.group(1), False
            i += 1
            continue
        if ROW.match(ln):
            if SEP.match(ln) and i > 0 and ROW.match(lines[i - 1]):
                in_table = True
            j = i + 1
            if j + 1 < n and not lines[j].strip() and ROW.match(lines[j + 1]):
                nxt = j + 1
                header_split = (
                    not in_table
                    and SEP.match(lines[nxt])
                    and not (i > 0 and ROW.match(lines[i - 1]))
                )
                new_table = not SEP.match(lines[nxt]) and nxt + 1 < n and SEP.match(lines[nxt + 1])
                if header_split or (in_table and not SEP.match(lines[nxt]) and not new_table):
                    gaps.append((j, nxt))
                    if header_split:
                        in_table = True
                    i = nxt
                    continue
            i += 1
            continue
        in_table = False
        i += 1
    return gaps
