"""FX-abbr_origin — 약어의 장 첫 풀이에 영문 원어를 덧붙인다 (Q3-010 · 게이트 V64).

Q3-010 꼴: 본문 「한글 풀이(약어, 영문 원어)」, 「주:」 줄 「주: SOP(Standard Operating Procedure): …」.

**근거 있는 원어만 적용한다(P0-01 — 근거 없는 사실을 넣지 않음).** 원어의 근거는 문서 자체다 — 다른
자리에 이미 있는 정의 「풀이(약어, 원어)」·「풀이(원어, 약어)」·「주: 약어(원어): 풀이」·약어표 행. 장 첫 풀이의
한글 풀이가 그 정의의 풀이와 **그대로** 같으면(빈칸만 무시, 아무것도 자르지 않음 — `gloss_exact`)
`confirmed`(--apply로 적용), 아니면:

- 마지막 낱말만 같음(「물 관리 시스템」·「창고 관리 시스템」 — 같은 약어 다른 뜻일 수 있음) → 「제안」.
- 제목 칸(`title`·`heading`)·표제(`#`)·상자 제목(`!!! 종류 "…"`)에는 원어를 넣지 않는 것이 기본 → 「제안」.
- 꾸밈·이음말(「…의」·「와」·「및」)을 잘라 내야 같아지는 풀이(「토양의 관리 시스템」·「창고의 관리 시스템」)
  → 「제안」(N1' — 자른 앞부분이 뜻을 가를 수 있다).

- 사전(`dicts/abbr_origin.json` 층 겹침 또는 `--abbr-dict`)에만 있는 원어 → 「제안」(적용은 지적 id 승인만).
  사전 값이 뜻 목록 `[{ko, origin}]`이면 풀이 앞 글이 `ko`와 맞는 원어만 고르고, 못 고르면 보류.
- 문서 정의가 여럿이거나 사전 원어와 어긋남 · 괄호 앞이 한글 풀이가 아님(「회사 B(SOP)」) · 원어가 이미
  풀이 앞에 있음 · 풀이 말이 문서 정의와 다름(같은 약어 다른 뜻일 수 있음) → 「보류」.

장(카드 id 첫 마디)마다 약어의 **첫** 풀이 자리 하나만 본다(원어 있는 풀이도 첫 풀이로 셈 — 멱등).
약어표 카드(설정 `extra.terms.abbr_rule_sentence`)·표 행·인용·코드·수식·링크·굵게 쓴 이름은 건드리지 않는다.
덧붙이기만 한다 — 원문 글자는 모두 남는다.
"""
from __future__ import annotations

import re
from collections.abc import Mapping

from techdoc_core.qc.fixers import (
    Change,
    FixContext,
    Fixer,
    Hold,
    in_spans,
    protected_spans,
    register,
    text_leaves,
)

_ABBR = r"[A-Z][A-Za-z0-9&/\-]{1,15}"
_PAREN = re.compile(r"(?<=[^\s(])\s?\(([^()\n]*)\)")
_NOTE_LINE = re.compile(r"(?m)^주:[^\n]*")
_TABLE_ROW = re.compile(r"(?m)^\s*\|[^\n]*")
_DEF_FWD = re.compile(rf"\(({_ABBR}),\s*([A-Za-z][^()\n가-힣]*?)\)")  # (약어, 원어)
_DEF_REV = re.compile(rf"\(([A-Za-z][^()\n가-힣]*?),\s*({_ABBR})\)")  # (원어, 약어)
_DEF_NOTE = re.compile(rf"(?:(?<=^주: )|(?<= · )|(?<=; ))({_ABBR})\(([A-Za-z][^()\n가-힣]*)\):\s*([^·;\n]*)")
_KO_TAIL = re.compile(r"[가-힣][가-힣0-9·\s]*$")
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


def _key(s: str) -> str:
    return re.sub(r"[^가-힣A-Za-z0-9]", "", s).casefold()


def acronym_like(abbr: str, origin: str) -> bool:
    """괄호 속 영문이 약어의 원어로 보이는가 — 첫 글자가 같고 약어의 글자(영숫자)가 원어 글자 안에
    차례대로 들어 있다. 단위(「kg/m³」)·판 번호(「v1.4.0」)·인용(「Ayers & Westcot」)은 걸러진다."""
    a = [c for c in abbr.casefold() if c.isalnum()]
    o = [c for c in origin.casefold() if c.isalnum()]
    if not a or not o or a[0] != o[0] or not re.search(r"[A-Za-z]{2}", origin):
        return False
    it = iter(o)
    return all(c in it for c in a)


# 풀이 앞 이음말 — 이 토막에서 풀이가 끊긴다(「…와 식량농업기구」·「자사의 연구개발」)
_GLOSS_STOP = frozenset({"등", "및", "곧", "즉", "또는", "와", "과", "의", "그리고"})


def gloss(s: str) -> str:
    """한글 풀이 전체(빈칸·문장부호 걷음) — 끝에서부터 이음말(「와」·「및」·「…의」 꼴 꾸밈)을 만나기 전까지의
    토막. 「창고 관리 시스템」→「창고관리시스템」, 「…자료와 식량농업기구」→「식량농업기구」."""
    out: list[str] = []
    for tok in reversed(s.split()):
        if tok in _GLOSS_STOP or (len(tok) >= 3 and tok.endswith("의")) or tok.endswith(("와", "및")):
            break
        out.append(tok)
    return _key("".join(reversed(out)))


def gloss_exact(s: str) -> str:
    """자르지 않은 풀이 — 빈칸·문장부호만 걷는다. 어떤 토막도 걷지 않는다(N1'·N1'')."""
    return _key(s)


def _same_ko(a: str, b: str) -> bool:
    """두 한글 풀이가 **그대로** 같은가 — 빈칸만 무시하고 아무것도 자르지 않는다(N1'). 꾸밈·이음말을
    잘라 내야 같아지는 풀이(「토양의 관리 시스템」·「창고의 관리 시스템」, 「토양 및 …」·「창고 및 …」)는 다른
    뜻일 수 있어 적용하지 않는다(`_cut_same`이면 제안). 같음 관계라 멱등이다. 왼쪽 경계가 깨끗한지는
    `_ko_before`가 따로 판정한다(둘 다 깨끗해야 적용)."""
    ga, gb = gloss_exact(a), gloss_exact(b)
    return len(ga) >= 2 and ga == gb


def _cut_same(a: str, b: str) -> bool:
    """이음말 앞을 잘라 내면 같아지는가(`gloss`) — 적용 근거는 아니고 「제안」 근거."""
    ga, gb = gloss(a), gloss(b)
    return len(ga) >= 2 and ga == gb


# 풀이 왼쪽이 깨끗한 경계 — 이 글자(빈칸 건너뜀) 뒤에서 풀이가 시작하면 앞 꾸밈이 잘리지 않았다
_CLEAN_LEFT = frozenset(".!?。:;,\n")
_KO_WINDOW = 40


def _ko_before(text: str, pos: int) -> tuple[str, bool]:
    """`pos` 앞 한글 풀이 말과 그 왼쪽 경계가 깨끗한가(N1'').

    풀이는 `pos` 앞 한글·숫자·가운뎃점·빈칸이 이어진 토막이다. 깨끗함 = 토막 왼쪽(빈칸 건너뜀)이 글 처음·줄
    처음·문장부호(`. ! ? : ; ,`)이고, 토막 첫 낱말이 이음말(「와·및·의…」)이 아니다. 한글 밖 글자(괄호·따옴표·
    영문·빗금)에 붙어 있으면 꾸밈(「(토양)의 …」·「IoT …」·「토양/창고 …」)이 잘린 것일 수 있어 깨끗하지 않다.
    창(40자)을 넘어 이어지는 토막도 잘린 것이라 깨끗하지 않다."""
    lo = max(0, pos - _KO_WINDOW)
    m = _KO_TAIL.search(text[lo:pos])
    if not m:
        return "", False
    run = m.group(0).strip()
    if lo > 0 and m.start() == 0:
        return run, False
    i = lo + m.start() - 1
    while i >= 0 and text[i] in " \t":
        i -= 1
    toks = run.split()
    clean = (i < 0 or text[i] in _CLEAN_LEFT) and bool(toks) and toks[0] not in _GLOSS_STOP
    return run, clean


def doc_definitions(cards: dict[str, dict], ctx: FixContext
                    ) -> dict[str, list[tuple[str, str, bool]]]:
    """문서 안 약어 정의 {약어: [(한글 풀이, 원어, 풀이 경계 깨끗함)]} — 본문 괄호 두 꼴·「주:」 줄·약어표 행.
    경계가 깨끗하지 않은 정의(「…Procedure)와 식량농업기구(FAO, …)」)는 적용 근거가 되지 못한다(제안 근거만)."""
    out: dict[str, list[tuple[str, str, bool]]] = {}

    def add(abbr: str, ko_clean: tuple[str, bool], origin: str) -> None:
        ko, clean = ko_clean[0].strip(), ko_clean[1]
        origin = origin.strip()
        if not acronym_like(abbr, origin):
            return
        if (ko, origin, clean) not in out.setdefault(abbr, []):
            out[abbr].append((ko, origin, clean))

    for card in cards.values():
        for _, text in text_leaves(card, render_fields=ctx.render_fields):
            for m in _DEF_FWD.finditer(text):
                add(m.group(1), _ko_before(text, m.start()), m.group(2))
            for m in _DEF_REV.finditer(text):
                if " " in m.group(1).strip():  # 원어는 낱말 둘 이상(「(Kim, AI)」 같은 이름 쌍 제외)
                    add(m.group(2), _ko_before(text, m.start()), m.group(1))
            for line in _NOTE_LINE.finditer(text):
                for m in _DEF_NOTE.finditer(line.group(0)):
                    add(m.group(1), (m.group(3).rstrip(". "), True), m.group(2))
            for row in _TABLE_ROW.finditer(text):
                cells = [c.strip() for c in row.group(0).strip().strip("|").split("|")]
                abbrs = [c for c in cells if re.fullmatch(_ABBR, c)]
                if len(abbrs) != 1:
                    continue
                for c in cells:
                    m = re.search(r"([가-힣][^()|]*?)\s?\(([A-Za-z][^()가-힣]*)\)", c)
                    if m:  # 칸 처음에서 시작한 풀이만 깨끗함(「양분(질소)이용효율」의 「이용효율」은 아님)
                        add(abbrs[0], (m.group(1), not c[:m.start(1)].strip()), m.group(2))
    return out


def _expansions(text: str, abbr: str) -> list[tuple[int, int, bool, str]]:
    """풀이 자리 [(괄호 시작, 원어를 넣을 자리, 원어 있음, 꼴)] — 본문 괄호 꼴과 「주:」 줄 꼴."""
    out: list[tuple[int, int, bool, str]] = []
    rows = [m.span() for m in _TABLE_ROW.finditer(text)]
    for m in _PAREN.finditer(text):
        if in_spans(m.start(), rows):
            continue
        parts = [p.strip() for p in m.group(1).split(",")]
        if parts[0] == abbr:  # (약어) · (약어, 원어)
            out.append((m.start(1) - 1, m.start(1) + m.group(1).index(abbr) + len(abbr),
                        len(parts) > 1, "paren"))
        elif len(parts) > 1 and parts[-1] == abbr:  # (원어, 약어) — 원어가 이미 있음
            out.append((m.start(1) - 1, m.end(1), True, "paren"))
    a = re.escape(abbr)
    for line in _NOTE_LINE.finditer(text):
        for m in re.finditer(rf"(?:(?<=^주: )|(?<= · )|(?<=; ))({a})(\([^)\n]*\))?:", line.group(0)):
            base = line.start()
            out.append((base + m.start(), base + m.end(1), m.group(2) is not None, "note"))
    return sorted(out)


def _note_ko(text: str, at: int) -> str:
    """「주: 약어: 풀이」의 풀이 말."""
    m = re.match(r"(?:\([^)\n]*\))?:\s*([^·;\n]*)", text[at:])
    return m.group(1).rstrip(". ").strip() if m else ""


@register
class AbbrOrigin(Fixer):
    id = "FX-abbr_origin"
    title = "약어 장 첫 풀이에 영문 원어 — 문서 안 정의가 근거, 사전만이면 제안"
    rules = ("Q3-010", "W-077")
    gates = ("V64",)
    nature = "규칙"
    additive = True

    def plan(self, cards: dict[str, dict], ctx: FixContext) -> list[Change | Hold]:
        book = {str(k): entries(v) for k, v in (ctx.abbr or {}).items() if not str(k).startswith("_")}
        book = {k: v for k, v in book.items() if v}
        defs = doc_definitions(cards, ctx)
        abbrs = sorted(set(book) | set(defs), key=lambda a: (-len(a), a))
        out: list[Change | Hold] = []
        if not abbrs:
            return out
        seen: set[tuple[str, str]] = set()  # (장, 약어)
        table_rx = re.compile(ctx.abbr_rule_sentence) if ctx.abbr_rule_sentence else None
        for cid, card in cards.items():
            chap = chapter_of(cid)
            leaves = list(text_leaves(card, render_fields=ctx.render_fields))
            if table_rx and any(table_rx.search(t) for _, t in leaves):
                continue  # 약어표 카드(V64 규약 문장) — 정의 자리라 장 첫 풀이가 아니다
            for path, text in leaves:
                guard = protected_spans(text)
                found: list[tuple[int, int, bool, str, str]] = []
                for abbr in abbrs:
                    if (chap, abbr) in seen or abbr not in text:
                        continue
                    hits = [h for h in _expansions(text, abbr) if not in_spans(h[0], guard)]
                    if hits:
                        found.append((*hits[0], abbr))
                for start, at, has, form, abbr in sorted(found):
                    seen.add((chap, abbr))
                    if not has:
                        out.append(self._decide(cid, path, text, start, at, form, abbr,
                                                book.get(abbr, []), defs.get(abbr, [])))
        return out

    def _decide(self, cid, path, text, start, at, form, abbr, options, doc_defs) -> Change | Hold:
        ko, ko_clean = (_note_ko(text, at), True) if form == "note" else _ko_before(text, start)
        heading = self.is_heading(path, text, start)
        if form == "paren" and not re.search(r"[가-힣]\s?$", text[:start]):
            return Hold(cid, path, start, f"약어 {abbr} — 괄호 앞이 한글 풀이가 아님(이름·기호 뒤 괄호) — 둔다")
        dict_origin = self._pick(options, _key(text[:start])[-_CTX_CHARS:]) if options else ""
        if dict_origin is None:
            kos = "·".join(k for k, _ in options)
            return Hold(cid, path, start, f"약어 {abbr} — 풀이가 사전의 뜻({kos})과 맞지 않아 원어를 "
                                          "고르지 못함 — 사람이 가른다")
        origins = {_key(o): o for _, o, _clean in doc_defs}
        if len(origins) > 1:
            return Hold(cid, path, start, f"약어 {abbr} — 문서 안 정의가 여럿({' · '.join(origins.values())})"
                                          " — 사람이 가른다")
        if origins and dict_origin and _key(dict_origin) not in origins:
            return Hold(cid, path, start, f"약어 {abbr} — 사전 원어 「{dict_origin}」가 문서 정의 "
                                          f"「{next(iter(origins.values()))}」와 어긋남 — 사람이 가른다")
        origin = next(iter(origins.values())) if origins else dict_origin
        if not origin:
            return Hold(cid, path, start, f"약어 {abbr} — 원어 근거 없음")
        # 같은 줄의 풀이 앞(덧붙임으로 밀려도 같은 줄에 남는다 — 판정이 다시 돌려도 같다), 「주:」 꼴은
        # 그 항목의 풀이 글까지
        line_start = text.rfind("\n", 0, start) + 1
        near = text[line_start:start] + (_note_ko(text, at) if form == "note" else "")
        if _key(origin) in _key(near):
            return Hold(cid, path, start, f"약어 {abbr} — 원어 「{origin}」가 이미 풀이 곁(앞 또는 「주:」 "
                                          "풀이)에 있음 — 둔다")
        add = f", {origin}" if form == "paren" else f"({origin})"
        msg = f"약어 {abbr} 장 첫 풀이에 원어 「{origin}」 덧붙임"
        if origins:
            # 적용 근거: 양쪽 풀이 경계가 깨끗하고(잘린 꾸밈 없음) 풀이가 그대로 같다
            same = [d for d, _, d_clean in doc_defs if ko_clean and d_clean and _same_ko(ko, d)]
            if same and not heading:
                return Change(cid, path, at, "", add, msg + " (문서 안 정의와 같은 풀이)")
            if same:
                return Change(cid, path, at, "", add, msg + " (제목·상자 제목 — 원어는 넣지 않는 것이 "
                                                         "기본)", confirmed=False)
            near_same = [d for d, _, _c in doc_defs
                         if _same_ko(ko, d) or _cut_same(ko, d)
                         or (ko.split() or [""])[-1:] == (d.split() or [""])[-1:]]
            if dict_origin or near_same:
                return Change(cid, path, at, "", add, msg + " (사전·문서 정의, 풀이 말이 다름)",
                              confirmed=False)
            return Hold(cid, path, start, f"약어 {abbr} — 풀이 「{ko}」가 문서 정의의 풀이 "
                                          f"「{doc_defs[0][0]}」와 다름(다른 뜻일 수 있음) — 사람이 가른다",
                        f"({abbr}, {origin})")
        return Change(cid, path, at, "", add, msg + " (사전에만 있음)", confirmed=False)

    @staticmethod
    def is_heading(path: tuple, text: str, start: int) -> bool:
        """제목 칸(`title`·`heading`·`name`)이거나 그 줄이 표제(`#`)·상자 제목(`!!! 종류 "제목"`)인가 —
        제목에는 원어를 넣지 않는 것이 기본(독자는 본문 첫 풀이에서 원어를 본다)."""
        if path and str(path[-1]) in ("title", "heading", "name"):
            return True
        line = text[text.rfind("\n", 0, start) + 1:]
        line = line.split("\n", 1)[0]
        return bool(re.match(r"\s{0,3}#{1,6}\s|\s*(?:!!!|\?\?\?\+?)\s", line))

    @staticmethod
    def _pick(options: list[tuple[str, str]], before: str) -> str | None:
        """문맥 없는 값 하나면 그 원어, 뜻 목록이면 풀이 앞 글이 ko로 끝나는 원어(없으면 None)."""
        if len(options) == 1 and not options[0][0]:
            return options[0][1]
        for ko, origin in options:
            if ko and before.endswith(_key(ko)[-_CTX_CHARS:]):
                return origin
        return None
