"""FX-terms — 용어 대장의 버린 말을 핵심어로, 단위 변이 꼴을 정본 꼴로 (P-003 · 게이트 V93).

찾는 자리는 V93과 같다(같은 정규식). 뜻 한정 버린 말(`only_in_sense`)은 문맥 판단이라 건드리지 않는다.
바꾼 뒤 조사를 갈라야 하는 자리(받침이 달라지는데 뒤에 받침 따라 갈리는 조사 — 은/는·이/가·을/를·과/와·
(으)로 등)는 W-008(조사 판단은 기계로 고치지 않음)대로 보류해 사람에게 넘긴다. V93이 가리는 자리 —
인용(`>`)·코드·수식·인용 표지·저자-연도 괄호·링크·굵게 쓴 이름, 대장의 다른 핵심어(「섹션 구조」) — 는
건드리지 않는다(`protected_spans`, 원문 왜곡 방지). 바꾸는 것은 대장 낱말 자리뿐이다.
"""
from __future__ import annotations

import re

from techdoc_core.qc.fixers import (
    Change,
    FixContext,
    Fixer,
    Hold,
    overlaps,
    protected_spans,
    register,
    text_leaves,
)
from techdoc_core.qc.gates.terms import _PARTICLES, _unit_rx, _word_rx

_PARTICLE_AT = re.compile(rf"(?:{_PARTICLES})?(?![가-힣A-Za-z0-9])")
# 받침 따라 갈리는 조사 — (으)로 무리는 ㄹ 받침이 받침 없음과 같은 꼴을 쓴다
_RO = ("으로", "로", "으로는", "로는", "으로의", "로의", "로서", "로써")
_DEPENDENT = frozenset({"은", "는", "이", "가", "을", "를", "와", "과", "와의", "과의", "이다", "다",
                        "이며", "이고", "이나", "나", "이란", "란", "이라는", "라는", "이라고", "라고",
                        "이었다", "였다", "이므로", "이면", "면", *_RO})


def final_class(word: str) -> str | None:
    """끝 글자 받침 — 「none」(없음)·「rieul」(ㄹ)·「other」, 한글이 아니면 None."""
    if not word:
        return None
    c = ord(word[-1])
    if not 0xAC00 <= c <= 0xD7A3:
        return None
    jong = (c - 0xAC00) % 28
    return "none" if jong == 0 else ("rieul" if jong == 8 else "other")


def josa_safe(old: str, new: str, particle: str) -> bool:
    """`old`를 `new`로 바꿔도 뒤 조사 `particle`이 그대로 맞는가."""
    if particle not in _DEPENDENT:
        return True
    a, b = final_class(old), final_class(new)
    if a is None or b is None:
        return False
    if particle in _RO:
        return (a == "other") == (b == "other")
    return (a == "none") == (b == "none")


@register
class TermsFixer(Fixer):
    id = "FX-terms"
    title = "용어 대장 — 버린 말 → 핵심어, 단위 변이 꼴 → 정본 꼴"
    rules = ("P-003", "W-077")
    gates = ("V93",)
    nature = "표현"

    def ready(self, ctx: FixContext) -> str | None:
        book = ctx.termbook
        if book is None or not (getattr(book, "terms", None) or getattr(book, "units", None)):
            return "용어 대장 없음(terms.yaml)"
        return None

    def plan(self, cards: dict[str, dict], ctx: FixContext) -> list[Change | Hold]:
        book = ctx.termbook
        plain = {r.word: t.term for t in book.terms.values() for r in t.rejected
                 if not r.only_in_sense}
        word_rx = _word_rx(plain)
        unit_rx, canon = _unit_rx(book.units)
        # 대장의 핵심어(고유 이름) 자리는 가린다 — 「섹션 구조」가 핵심어면 그 안 「섹션」은 버린 말이 아니다
        # (V93 `_terms_rx`와 같다: 한 글자 한글 핵심어는 가리지 않음)
        names = sorted((t for t in book.terms if len(t) > 1 or not re.match(r"[가-힣]", t)),
                       key=len, reverse=True)
        keep = re.compile("|".join(re.escape(t) for t in names)) if names else None
        out: list[Change | Hold] = []
        for cid, card in cards.items():
            for path, text in text_leaves(card, render_fields=ctx.render_fields):
                guard = protected_spans(text, keep)
                found: list[Change | Hold] = []
                for m in (word_rx.finditer(text) if word_rx else ()):
                    if overlaps(m.start(1), m.end(1), guard):
                        continue
                    word, new = m.group(1), plain[m.group(1)]
                    particle = _PARTICLE_AT.match(text, m.end(1)).group(0)
                    if josa_safe(word, new, particle):
                        found.append(Change(cid, path, m.start(1), word, new,
                                            f"버린 말 「{word}」 → 대장 핵심어 「{new}」"))
                    else:
                        found.append(Hold(cid, path, m.start(1),
                                          f"버린 말 「{word}」 — 핵심어 「{new}」로 바꾸면 조사 「{particle}」를 "
                                          "갈라야 함(W-008) — 사람이 고친다", f"{new}{particle}"))
                for m in (unit_rx.finditer(text) if unit_rx else ()):
                    if overlaps(m.start(1), m.end(1), guard):
                        continue
                    v = m.group(1)
                    found.append(Change(cid, path, m.start(1), v, canon[v],
                                        f"단위 「{v}」 → 정본 꼴 「{canon[v]}」"))
                out += sorted(found, key=lambda x: x.offset)
        return out
