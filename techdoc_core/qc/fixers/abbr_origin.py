"""FX-abbr_origin — 약어의 장 첫 풀이에 영문 원어를 덧붙인다 (Q3-010 · 게이트 V64).

Q3-010 꼴: 본문 「한글 풀이(약어, 영문 원어)」, 「주:」 줄 「주: SOP(Standard Operating Procedure): …」.
원어는 사전(`dicts/abbr_origin.json` 층 겹침 또는 `--abbr-dict`)에서만 가져온다 — 사전에 없는 약어와
고유 이름은 건드리지 않는다. 사전 값은 원어 글 하나이거나, 같은 약어가 뜻마다 다를 때
`[{ko: 한글 풀이, origin: 원어}, …]` 목록이다 — 목록이면 풀이 바로 앞 글이 `ko`와 맞는 원어만 달고,
맞는 것이 없으면 보류한다(사람이 뜻을 가른다).

- 장(카드 id 첫 마디)마다 약어의 **첫** 풀이 자리 하나만 본다. 원어가 이미 있는 풀이
  (「(SOP, Standard …)」·「(standard operating procedure, SOP)」)도 그 장의 첫 풀이로 센다(멱등).
- 약어표 카드(설정 `extra.terms.abbr_rule_sentence`가 든 카드 — V64와 같은 판정)는 정의 자리라 둔다.
- 표 행(「|」로 시작)·코드 울타리(mermaid·chart) 안은 건드리지 않는다(Q3-011 표 속 약어는 「주:」 줄, W-088).
- 덧붙이기만 한다 — 원문 글자는 모두 남는다.
"""
from __future__ import annotations

import re
from collections.abc import Mapping

from techdoc_core.qc.fixers import (
    Change,
    FixContext,
    Fixer,
    Hold,
    fence_spans,
    in_spans,
    register,
    text_leaves,
)

_PAREN = re.compile(r"(?<=[가-힣A-Za-z)])\s?\(([^()\n]*)\)")
_NOTE_LINE = re.compile(r"(?m)^주:[^\n]*")
_TABLE_ROW = re.compile(r"(?m)^\s*\|[^\n]*")
_CTX_CHARS = 8  # 풀이 앞에서 뜻을 가를 때 보는 글자 수(빈칸 제외)


def chapter_of(cid: str) -> str:
    """카드 id → 장 머리(「3.2」→「3」). 마침표가 없는 id(「A-1」)는 그대로 한 장."""
    return cid.split(".", 1)[0]


def entries(value) -> list[tuple[str, str]]:
    """사전 값 → [(ko, 원어)] — 글 하나면 ko 빈 글(문맥을 보지 않음)."""
    if isinstance(value, str):
        return [("", value.strip())] if value.strip() else []
    if isinstance(value, list):
        out = []
        for v in value:
            if isinstance(v, Mapping) and str(v.get("origin") or "").strip():
                out.append((str(v.get("ko") or "").strip(), str(v["origin"]).strip()))
        return out
    return []


def _expansions(text: str, abbr: str) -> list[tuple[int, int, bool, str]]:
    """풀이 자리 [(시작, 원어를 넣을 자리, 원어 있음, 꼴)] — 본문 괄호 꼴과 「주:」 줄 꼴."""
    out: list[tuple[int, int, bool, str]] = []
    rows = [m.span() for m in _TABLE_ROW.finditer(text)]
    for m in _PAREN.finditer(text):
        if in_spans(m.start(), rows):
            continue
        parts = [p.strip() for p in m.group(1).split(",")]
        if parts[0] == abbr:  # (약어) · (약어, 원어)
            out.append((m.start(), m.start(1) + m.group(1).index(abbr) + len(abbr),
                        len(parts) > 1, "paren"))
        elif len(parts) > 1 and parts[-1] == abbr:  # (원어, 약어) — 원어가 이미 있음
            out.append((m.start(), m.end(1), True, "paren"))
    a = re.escape(abbr)
    for line in _NOTE_LINE.finditer(text):
        for m in re.finditer(rf"(?:(?<=^주: )|(?<= · )|(?<=; ))({a})(\([^)\n]*\))?:", line.group(0)):
            base = line.start()
            out.append((base + m.start(), base + m.end(1), m.group(2) is not None, "note"))
    return sorted(out)


def _key(s: str) -> str:
    return re.sub(r"\s+", "", s)


@register
class AbbrOrigin(Fixer):
    id = "FX-abbr_origin"
    title = "약어 장 첫 풀이에 영문 원어 — 「풀이(약어, 원어)」·「주: 약어(원어):」"
    rules = ("Q3-010", "W-077")
    gates = ("V64",)
    nature = "규칙"
    additive = True

    def ready(self, ctx: FixContext) -> str | None:
        return None if ctx.abbr else "약어 원어 사전 없음(dicts/abbr_origin.json 또는 --abbr-dict)"

    def plan(self, cards: dict[str, dict], ctx: FixContext) -> list[Change | Hold]:
        book = {str(k): entries(v) for k, v in (ctx.abbr or {}).items() if not str(k).startswith("_")}
        book = {k: v for k, v in book.items() if v}
        out: list[Change | Hold] = []
        seen: set[tuple[str, str]] = set()  # (장, 약어)
        table_rx = re.compile(ctx.abbr_rule_sentence) if ctx.abbr_rule_sentence else None
        for cid, card in cards.items():
            chap = chapter_of(cid)
            leaves = list(text_leaves(card, render_fields=ctx.render_fields))
            if table_rx and any(table_rx.search(t) for _, t in leaves):
                continue  # 약어표 카드(V64 규약 문장) — 정의 자리라 장 첫 풀이가 아니다
            for path, text in leaves:
                fences = fence_spans(text)
                found: list[tuple[int, int, bool, str, str]] = []
                for abbr in book:
                    if (chap, abbr) in seen or abbr not in text:
                        continue
                    hits = [h for h in _expansions(text, abbr) if not in_spans(h[0], fences)]
                    if hits:
                        found.append((*hits[0], abbr))
                for start, at, has, form, abbr in sorted(found):
                    seen.add((chap, abbr))
                    if has:
                        continue
                    origin = self._pick(book[abbr], _key(text[:start])[-_CTX_CHARS:])
                    if origin is None:
                        kos = "·".join(k for k, _ in book[abbr])
                        out.append(Hold(cid, path, start, f"약어 {abbr} — 풀이가 사전의 뜻({kos})과 "
                                                          "맞지 않아 원어를 고르지 못함 — 사람이 가른다"))
                        continue
                    add = f", {origin}" if form == "paren" else f"({origin})"
                    out.append(Change(cid, path, at, "", add,
                                      f"약어 {abbr} 장 첫 풀이에 원어 「{origin}」 덧붙임"))
        return out

    @staticmethod
    def _pick(options: list[tuple[str, str]], before: str) -> str | None:
        """문맥 없는 값 하나면 그 원어, 뜻 목록이면 풀이 앞 글이 ko로 끝나는 원어(없으면 None)."""
        if len(options) == 1 and not options[0][0]:
            return options[0][1]
        for ko, origin in options:
            if ko and before.endswith(_key(ko)[-_CTX_CHARS:]):
                return origin
        return None
