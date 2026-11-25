"""FX-ledger — 사람이 쓴 치환 대장을 카드에 적용한다 (W-021).

표현 다듬기·용어 일괄·결함 교정처럼 사람이 문장마다 판단한 고침을 대장 행 `{id, card, before, after,
field?, values_change?}`으로 받아 적용하는 엔진이다(교정 내용은 대장이 갖고, 교정기는 안전장치만 갖는다).

- `before`는 그 카드(필드를 주면 그 글 칸)에서 **정확히 한 번** 나와야 한다. 0곳·여러 곳이면 보류.
- 이미 적용된 행(그 자리에 `after`가 있음)은 건너뛴다 — 다시 돌려도 같다(멱등).
- W-021: 값·출처 표시·도표 번호(숫자·`REF-…`)가 전후로 같아야 한다. 사실 정정처럼 값을 바꾸는 행은
  `values_change: true`를 명시해야 하고 지적 nature가 「사실」이 된다.
- 내용 보존: `after`가 `before`보다 짧은 행(문장 지우기·줄이기)은 `delete: true`를 명시해야 적용한다.
"""
from __future__ import annotations

import re
from collections import Counter

from techdoc_core.qc.fixers import Change, FixContext, Fixer, Hold, path_str, register, text_leaves

_VALUE = re.compile(r"REF-\d+[A-Za-z]?|\d+(?:[.,]\d+)*")


def values_of(s: str) -> Counter:
    """값·출처·도표 번호 — 숫자(소수·천 단위 포함)와 REF 번호."""
    return Counter(_VALUE.findall(s))


def _occurrences(text: str, before: str, after: str) -> list[int]:
    """`before`가 나오는 자리 — 이미 `after` 안에 든 자리(적용된 행)는 뺀다."""
    covered: list[tuple[int, int]] = []
    if after:
        i = text.find(after)
        while i >= 0:
            covered.append((i, i + len(after)))
            i = text.find(after, i + 1)
    out: list[int] = []
    i = text.find(before)
    while i >= 0:
        if not any(a <= i and i + len(before) <= b for a, b in covered):
            out.append(i)
        i = text.find(before, i + 1)
    return out


@register
class LedgerFixer(Fixer):
    id = "FX-ledger"
    title = "치환 대장 적용 — 행마다 정확히 한 곳, 값·출처·도표 번호 불변"
    rules = ("W-021", "W-077")
    gates = ()
    nature = "표현"

    def ready(self, ctx: FixContext) -> str | None:
        return None if ctx.ledger else "치환 대장 없음(--ledger)"

    def plan(self, cards: dict[str, dict], ctx: FixContext) -> list[Change | Hold]:
        out: list[Change | Hold] = []
        for n, row in enumerate(ctx.ledger or [], 1):
            rid = str(row.get("id") or f"#{n}")
            cid = str(row.get("card") or "")
            before, after = str(row.get("before") or ""), str(row.get("after") or "")
            if cid not in cards:
                out.append(Hold(cid or "?", (), 0, f"{rid} 카드 「{cid}」 없음"))
                continue
            if not before or before == after:
                out.append(Hold(cid, (), 0, f"{rid} before가 비었거나 after와 같음"))
                continue
            deleting = row.get("delete") is True
            field = str(row.get("field") or "")
            leaves = [(p, t) for p, t in text_leaves(cards[cid], render_fields=ctx.render_fields)
                      if not field or path_str(p) == field]
            hits = [(p, i) for p, t in leaves for i in _occurrences(t, before, after)]
            if not hits:
                # 이미 적용됨(after가 있음, 또는 명시한 지움 행) — 건너뜀(멱등)
                if not (deleting or any(after and after in t for _, t in leaves)):
                    out.append(Hold(cid, (), 0, f"{rid} before를 찾지 못함: {before[:30]}"))
                continue
            if len(hits) > 1:
                out.append(Hold(cid, hits[0][0], hits[0][1],
                                f"{rid} before가 {len(hits)}곳에서 맞음 — 한 곳이어야 함(문맥을 늘린다)"))
                continue
            path, at = hits[0]
            if len(after) < len(before) and not deleting:
                out.append(Hold(cid, path, at, f"{rid} 글이 줄어드는 행 — 지우거나 줄이는 행은 "
                                               "delete: true로 명시해야 적용한다(내용 보존)", after))
                continue
            if values_of(before) != values_of(after) and not row.get("values_change"):
                gone = sorted((values_of(before) - values_of(after)).elements())
                new = sorted((values_of(after) - values_of(before)).elements())
                out.append(Hold(cid, path, at, f"{rid} 값·출처·도표 번호가 바뀜(W-021) — 뺌 {gone} · "
                                               f"더함 {new} — 사실 정정이면 values_change: true", after))
                continue
            out.append(Change(cid, path, at, before, after,
                              f"{rid} 대장 행 적용: {before[:30]} → {after[:30]}",
                              "사실" if row.get("values_change") else ""))
        return out
