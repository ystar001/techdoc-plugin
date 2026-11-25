"""FX-figure_call — 본문이 부르지 않는 도표에 호출을 단다 (Q7-006 · 게이트 V6).

Q7-006 「없는 문장을 짓기보다 있는 문장이 부르게 한다」대로, 캡션 아래(표 행·그림·코드 울타리 뒤) 첫
설명 문단의 첫 문장 끝에 「(표 N)」·「(그림 N)」을 덧붙인다. 인용 표기로 끝나는 문장이면 인용 앞에 단다
(「…다(표 N) [REF-012].」). 설명 문단이 없거나 목록·상자·제목이면 고치지 않고 보류한다 — 설명 문장은
사람이 쓴다. 덧붙이기만 하므로 원문 글자는 모두 남는다.
"""
from __future__ import annotations

import re

from techdoc_core.qc.card_text import card_texts
from techdoc_core.qc.fixers import Change, FixContext, Fixer, Hold, register, text_leaves
from techdoc_core.qc.gates.captions import uncalled_captions
from techdoc_core.qc.gates.structure import CAP_DEF_LINE

_SKIP_LINE = re.compile(r"^\s*(?:\||!\[)")
_NOT_DESC = re.compile(
    r"^\s*(?:!!!|#|>|<|[-*+]\s|\d+[.)]\s|주:|출처|\*\*(?:그림|표|차트|사진|다이어그램)\s)")
_SENT_END = re.compile(r"(?<=[가-힣\]%)*])\.(?=\s|$)")
_CITE_TAIL = re.compile(r"\s*\[REF-[^\]\n]*\](?:\([^)\n]*\))?\s*$")


def call_site(text: str, pos: int) -> int | str:
    """캡션 끝 `pos` 뒤 첫 설명 문단의 첫 문장 끝(호출을 넣을 자리) — 없으면 까닭 글."""
    i = text.find("\n", pos)
    if i < 0:
        return "캡션 뒤 글 없음"
    i += 1
    fence = False
    while i < len(text):
        j = text.find("\n", i)
        j = len(text) if j < 0 else j
        line = text[i:j]
        st = line.strip()
        if st.startswith("```"):
            fence = not fence
        elif not (fence or not st or _SKIP_LINE.match(line)):
            if _NOT_DESC.match(line) or CAP_DEF_LINE.match(line):
                return f"설명 문단이 아님({st[:20]})"
            m = _SENT_END.search(line)
            if not m:
                return "문장 끝을 찾지 못함"
            cite = _CITE_TAIL.search(line[:m.start()])
            return i + (cite.start() if cite else m.start())
        i = j + 1
    return "캡션 뒤 설명 문단 없음"


@register
class FigureCall(Fixer):
    id = "FX-figure_call"
    title = "본문이 부르지 않는 도표 — 아래 설명 문단 첫 문장이 번호로 부르게"
    rules = ("Q7-006", "W-077")
    gates = ("V6",)
    nature = "규칙"
    additive = True

    def plan(self, cards: dict[str, dict], ctx: FixContext) -> list[Change | Hold]:
        out: list[Change | Hold] = []
        for cid, card in cards.items():
            whole = "\n".join(b for _, _, b in card_texts(card))
            uncalled = set(uncalled_captions(whole))
            if not uncalled:
                continue
            done: set[tuple[str, str]] = set()
            for path, text in text_leaves(card, body_only=True, render_fields=ctx.render_fields):
                for m in CAP_DEF_LINE.finditer(text):
                    key = (m.group(1), m.group(2).rstrip("."))
                    if key not in uncalled or key in done:
                        continue
                    done.add(key)
                    name = f"{key[0]} {key[1]}"
                    site = call_site(text, m.end())
                    if isinstance(site, str):
                        out.append(Hold(cid, path, m.start(),
                                        f"{name} — 본문이 부르지 않음, {site} — 설명 문장은 사람이 쓴다"))
                    else:
                        out.append(Change(cid, path, site, "", f"({name})",
                                          f"{name} — 아래 설명 문단 첫 문장이 부르게 「({name})」 덧붙임"))
            for kind, num in sorted(uncalled - done):
                out.append(Hold(cid, (), 0, f"{kind} {num} — 본문이 부르지 않음, 캡션 줄이 본문 칸에 "
                                            "없음(차트 블록 캡션 등) — 사람이 부르는 문장을 쓴다"))
        return out
