"""편집이 원고에 더하지 않았고 지키던 것을 잃지 않았는지 보는 바탕 (v1.14 Task 2·3).

수치 추출·카드 글 모으기(Task 2)와 고침 보존 대조·백업·상태(Task 3). LLM 호출 0회.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Literal

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.qc.card_text import BLOCKS_META_KEYS, card_level_fields, sections_of

# 수치로 세지 않는 것 — 캡션 라벨 번호·REF 번호·「N장」·「N.N절」
_CAPTION_LABEL = re.compile(rf"{CAPTION_KINDS}\s*[\dA-Za-z]+[.\-][0-9A-Za-z.\-]*")
_REF_ID = re.compile(r"\[REF-[^\]]*\]")
_SECTION_REF = re.compile(r"\d+(?:\.\d+)+\s*절")
_CHAPTER_REF = re.compile(r"제\s*\d+\s*장")  # 「30장」(사진 30장)은 수치 — 「제N장」만 장 번호
# 규칙·참고 id(`REF-020`·`QF-008`·`Q5-002`·`V87`) — 괄호 없이 적혀도 수치가 아니다(REF는 refs_in으로 따로 견준다)
_RULE_ID = re.compile(r"(?<![A-Za-z0-9])(?:[A-Z][A-Z0-9]{0,4}-\d+[A-Za-z0-9.\-]*|[A-Z]{1,5}\d+[A-Za-z0-9]*)")
# 줄(또는 글) 맨 앞의 차례 번호 `1. `·`2) ` — 줄 가운데 「1. 2.」는 그대로 센다
_LINE_ORDINAL = re.compile(r"(?m)^[ \t]*\d{1,2}[.)](?=\s)")
_CIRCLED = re.compile("[①-⑳]")  # ①~⑳
# 숫자(천 단위 쉼표·소수) + 붙은 단위 묶음(% · 영문 단위 · 한글 단위 글자 이어진 만큼)
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(%|°C|℃|[A-Za-z]+|[가-힣]+)?")
# 연도 — 「2024년」·인용 괄호의 「, 2020」은 수치로 세지 않는다
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}\s*년|,\s*(?:19|20)\d{2}(?!\d)")
# 숫자에 붙은 한글 한 글자 중 단위로 세는 것(그 밖의 글자는 조사·어미로 보고 뗀다)
_KO_UNITS = frozenset("원개명대분초월일배회곳건점종톤근평호번쪽만억천조년시간주세살도장")
MAX_EDIT_ROUNDS = 2


def _ko_unit(tail: str) -> str:
    """수치 뒤 한글 덩어리에서 단위 묶음만(`만원`·`시간`) — 단위 글자가 이어지는 만큼, 그 밖(조사·어미)은 뗀다."""
    n = 0
    while n < len(tail) and tail[n] in _KO_UNITS:
        n += 1
    unit = tail[:n]
    if len(unit) > 1 and unit.endswith("도"):  # `30개도`의 보조사 「도」 — `30년도`는 `년`으로 맞춘다
        unit = unit[:-1]
    return unit


def numbers_in(text: str, *, exclude_years: bool = False) -> set[str]:
    """글 속 수치의 정규형 집합 — 천 단위 쉼표 없애고, 숫자와 단위 사이 빈칸 없앰(단위는 붙여 둠).

    판단: 단위는 비교에 든다 — `30%`→`30`은 달라진 수치(위반)이고 `1,200`·`1200`, `30 %`·`30%`는
    같은 수치다. 한글은 단위 글자가 이어진 만큼을 한 단위로 본다(`30만원`≠`30억원`, `30시간`≠`30주`);
    단위 글자가 아닌 것(조사·어미, `1200이다`)은 뗀다. 애매한 「도」는 단위로 본다(거짓 위반이 거짓 통과보다 낫다).
    `1,200원`과 맨 `1200`은 다르다(단위를 잃음 — 보존 대조 위반, 인용 확인 fix는 `bare_values`로 값만 견줌).
    장 번호(`제3장`)·절 번호(`1.2절`)·캡션 라벨 번호·REF 번호·규칙 id(`QF-008`·괄호 없는 `REF-020`)·
    줄머리 차례 번호(`1. `·`2) `·`①`)는 뺀다. 연도(`2024년`·`, 2020`)는 기본으로
    센다(`2020년`→`2021년`은 위반) — fix 인용 확인처럼 필요한 곳만 `exclude_years=True`.
    """
    s = _REF_ID.sub(" ", text or "")
    rxs = (_CAPTION_LABEL, _SECTION_REF, _CHAPTER_REF, _RULE_ID, _LINE_ORDINAL, _CIRCLED) + (
        (_YEAR,) if exclude_years else ())
    for rx in rxs:
        s = rx.sub(" ", s)
    out: set[str] = set()
    for m in _NUMBER.finditer(s):
        out.add(m.group(1).replace(",", "") + (m.group(2) or "") + _unit_after(m, s))
    return out


def _unit_names() -> list[tuple[str, str]]:
    """(한글 이름, 단위 기호) 긴 이름부터 — `bundles/core/dicts/unit_names.json`. 못 읽으면 빈 목록."""
    try:
        from techdoc_core.bundles.loader import core_bundle_dir

        data = json.loads((core_bundle_dir() / "dicts" / "unit_names.json").read_text(encoding="utf-8"))
        pairs = [(str(n), str(sym)) for sym, names in (data.get("names") or {}).items() for n in names or []]
    except (OSError, ValueError, AttributeError):
        return []
    return sorted(pairs, key=lambda p: len(p[0]), reverse=True)


_UNIT_NAMES = _unit_names()
# 숫자 바로 뒤 괄호 풀이(숫자 없는 글) 다음의 단위 — `30(흙이 물을 당기는 세기) kPa`
_GLOSS_THEN_UNIT = re.compile(r"\s*\([^()\n\d]{1,60}\)\s*(%|°C|℃|[A-Za-z]+)(?![A-Za-z])")


def _unit_after(m: re.Match, s: str) -> str:
    """수치 뒤 단위 정규형(Task 8e) — 붙은 단위, 한글 단위 이름(사전으로 기호로 맞춤 — `30킬로파스칼`=`30kPa`), 그것이
    없으면 숫자와 단위 사이에 든 괄호 풀이 뒤의 단위. 값이나 단위 기호가 바뀌면 정규형도 달라진다."""
    unit = m.group(3) or ""
    if unit and "가" <= unit[0] <= "힣":
        named = next((sym for name, sym in _UNIT_NAMES if unit.startswith(name)), None)
        return named if named is not None else _ko_unit(unit)
    if not unit:
        g = _GLOSS_THEN_UNIT.match(s, m.end())
        unit = g.group(1) if g else ""
    return "°C" if unit == "℃" else unit   # 섭씨 기호 두 꼴은 같은 단위(Task 8e 리뷰)


# 목록·차례를 가리키는 말 — 두 글자 말은 그대로, 한 글자 말(행·열·절·장)은 앞이 한글이 아닐 때만(「성장」·「주행」·
# 「계절」·「시행」 속 글자는 아님, Task 8e 리뷰)
_ORD_LONG = r"(?:번호|차례|목록|단계|항목)"
_ORD_WORD_BEFORE = re.compile(
    rf"(?:{_ORD_LONG}|(?<![가-힣])(?:행|열|절|장))\s*(?:목록\s*)?\(?\s*(\d{{1,2}})"
    r"(?:\s*[~∼\-–]\s*(\d{1,2}))?(?![\d.])")  # noqa: RUF001
# 말 앞의 작은 정수 — 「2번 항목」·「3단계」·「4행」. 「N장」은 뺀다(「사진 30장」 — `_CHAPTER_REF`처럼 「제N장」만 장 번호)
_ORD_WORD_AFTER = re.compile(
    rf"(?<![\d.])(\d{{1,2}})\s*(?:번째|번|{_ORD_LONG}|(?:행|열|절)(?=[^가-힣]|[은는이가을를의에로와과도만]|$))")
# 단위 없는 작은 정수 범위 「1~3」 — 같은 절에 목록 말이 있거나 앞값이 1일 때만
_ORD_RANGE = re.compile(r"(?<![\d.])(\d{1,2})\s*[~∼]\s*(\d{1,2})(?![\d.])")  # noqa: RUF001
_CLAUSE = re.compile(r"[^.!?\n,;]+")


def _unit_free(text: str, start: int) -> bool:
    """`text[start:]`에서 시작하는 수치에 단위가 붙지 않았는가 — 보존 대조의 단위 인식(`_unit_after`)을 그대로 쓴다."""
    m = _NUMBER.match(text, start)
    return m is None or _unit_after(m, text) == ""


def list_ordinals(text: str) -> set[str]:
    """fix 문구 속 목록·차례 번호 값(Task 8e·리뷰) — fix 수치 확인이 이 값을 원고에 없는 수치로 세지 않게 한다.

    「번호·차례·목록·단계·항목」(과 앞이 한글 아닌 「행·열·절·장」) 뒤의 작은 정수(범위 포함, 단위가 붙으면 아님),
    「번·번째·단계·항목·행·열·절」 앞의 작은 정수(「N장」은 아님), 단위 없는 작은 정수 범위(같은 절에 목록 말이 있거나
    앞값이 1일 때만 — 「기준을 20~25로」는 아님). ①~⑳은 `numbers_in`이 뺀다."""
    t = text or ""
    out: set[str] = set()
    for m in _ORD_WORD_BEFORE.finditer(t):
        for g in (1, 2):
            if m.group(g) and _unit_free(t, m.start(g)):
                out.add(m.group(g))
    for m in _ORD_WORD_AFTER.finditer(t):
        out.add(m.group(1))
    for cl in _CLAUSE.finditer(t):
        for m in _ORD_RANGE.finditer(cl.group(0)):
            if not _unit_free(cl.group(0), m.start(2)):
                continue
            if m.group(1) == "1" or re.search(_ORD_LONG, cl.group(0)):
                out.update((m.group(1), m.group(2)))
    return out


def bare_value(num: str) -> str:
    """정규형 수치에서 값만(단위 뗌)."""
    m = re.match(r"\d+(?:\.\d+)?", num)
    return m.group(0) if m else num


def bare_values(text: str, *, exclude_years: bool = False) -> set[str]:
    return {bare_value(n) for n in numbers_in(text, exclude_years=exclude_years)}


def _summary_split(card: dict) -> tuple[str, str]:
    """(핵심요약 칸의 글, 그 밖의 카드 글)."""
    summ = "\n".join(b for k, _t, b in card_level_fields(card) if k == "quick_summary")
    rest = card_text({k: v for k, v in card.items() if k != "quick_summary"})
    return summ, rest


def _flat(value) -> list[str]:
    """dict·list에 든 글(str)을 차례대로 모은다."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _flat(v)]
    if isinstance(value, list):
        return [t for v in value for t in _flat(v)]
    return []


def card_text(card: dict) -> str:
    """독자가 보는 카드 글 — 본문·핵심요약·캡션·표·별첨 칸을 한 글로 이은 것(인용 확인의 대상)."""
    parts: list[str] = [str(card.get("title") or "")]
    parts += [body for _k, _t, body in card_level_fields(card)]
    for _k, title, body in sections_of(card):
        parts += [title, body]
    for key in ("figures", "diagrams"):
        for item in card.get(key) or []:
            if isinstance(item, dict):
                parts.append(str(item.get("caption") or ""))
    for key in ("conclusion", "formal_blocks", "tables", "meta", "split_summary"):
        parts += _flat(card.get(key))
    return "\n".join(p for p in parts if p)


def refs_in(text: str) -> set[str]:
    return set(re.findall(r"REF-\d+", text or ""))


# 보존 대조의 식별자 — 붙임표 꼴(`X-30`·`RCP-4.5`·`Q5-002`)만. 붙은 꼴(`V87`·`C2`)은 장 번호 「C2장」을 제목으로
# 바꾸는 고침을 막지 않도록 넣지 않는다(이 꼴은 예전에도 수치로 세지 않았다)
# 붙은 꼴도 대문자 접두 2~5글자(`IP67`·`RCP85`)는 규격 식별자로 넣는다 — 접두 1글자(`C2`·`V87`)만 뺀다(리뷰 2회차)
_IDENT = re.compile(r"(?<![A-Za-z0-9])(?:[A-Z][A-Z0-9]{0,4}-\d+[A-Za-z0-9.\-]*|[A-Z]{2,5}\d+[A-Za-z0-9]*)")


def idents_in(text: str) -> set[str]:
    """REF 밖의 규칙·규격 식별자 집합 — 수치 집합에서는 빼고(이중 보고 막음) 보존 대조에서 REF처럼 따로 견준다."""
    s = _REF_ID.sub(" ", text or "")
    for rx in (_CAPTION_LABEL, _SECTION_REF):
        s = rx.sub(" ", s)
    out = {m.group(0).rstrip(".-") for m in _IDENT.finditer(s)}
    return {t for t in out if not t.startswith("REF-")}


def check_preserve(before: dict, after: dict, *, chart_numbers: set[str], chapter_text: str,
                   summary_restored: bool, excused_numbers: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """고치기 전·후 카드를 견줘 위반 까닭 목록(빈 목록 = 통과) — 설계 4.4.

    ① REF 집합이 같다. 예외: 핵심요약에 조건을 되살린 경우 새 REF가 같은 장 본문(`chapter_text`)에 있으면 됨.
    ② 사라진 수치는 고친 글 또는 도표 수치(`chart_numbers`, 값만 견줌)에 있다 — 같은 수치 문장을 하나
       지우는 것은 집합이 같아 통과. ③ 새 수치는 핵심요약을 되살렸고 같은 장 본문에 있을 때만.
    그 밖에 근거 귀속 바뀜(`ref_attribution`)·도표 부름 사라짐(`figure_calls_lost`, Task 8g — qc V6 부름 판정).
    """
    return [msg for msg, _tok in check_preserve_detail(before, after, chart_numbers=chart_numbers,
                                                       chapter_text=chapter_text,
                                                       summary_restored=summary_restored,
                                                       excused_numbers=excused_numbers)]


def check_preserve_detail(before: dict, after: dict, *, chart_numbers: set[str], chapter_text: str,
                          summary_restored: bool, excused_numbers: frozenset[str] | set[str] = frozenset(),
                          ) -> list[tuple[str, set[str]]]:
    """`check_preserve`와 같되 위반마다 (까닭, 까닭이 된 REF·수치 정규형 집합) — 칸 단위 되돌림이 쓴다.
    `excused_numbers`(측정 3 — 지적 문장과 함께 지운 수치, `numbers_with_findings`)는 사라져도 위반으로 보지 않는다."""
    tb, ta = card_text(before), card_text(after)
    out: list[tuple[str, set[str]]] = []
    rb, ra = refs_in(tb), refs_in(ta)
    chapter_refs = refs_in(chapter_text)
    sum_after, rest_after = _summary_split(after)
    sum_refs, rest_refs = refs_in(sum_after), refs_in(rest_after)
    for r in sorted(rb - ra):
        out.append((f"REF 사라짐: {r}", {r}))
    for r in sorted(ra - rb):
        # 예외는 핵심요약 칸에 되살린 REF가 같은 장 본문에 있을 때뿐 — 다른 칸의 새 REF는 안 된다
        if not (summary_restored and r in chapter_refs and r in sum_refs and r not in rest_refs):
            out.append((f"REF 새로 생김: {r}", {r}))
    ib, ia = idents_in(tb), idents_in(ta)   # 식별자(`X-30`)가 바뀌면 사실이 바뀐 것 — 집합으로 견줌(리뷰 1회차)
    for x in sorted(ib - ia):
        out.append((f"식별자 사라짐: {x}", {x}))
    chapter_ids = idents_in(chapter_text)
    sum_ids, rest_ids = idents_in(sum_after), idents_in(rest_after)
    for x in sorted(ia - ib):
        # REF·수치와 같은 예외 — 핵심요약 칸에만 되살렸고 같은 장 본문에 있는 식별자는 넘긴다
        if not (summary_restored and x in chapter_ids and x in sum_ids and x not in rest_ids):
            out.append((f"식별자 새로 생김: {x}", {x}))
    nb, na = numbers_in(tb), numbers_in(ta)
    rest_nums = numbers_in(rest_after)
    sum_nums = numbers_in(sum_after)
    chart_vals = {bare_value(c) for c in chart_numbers}  # 도표 값에는 단위가 없어 값만 견준다
    accounted: set[str] = set()  # 단위만 바뀐 새 수치 — 한 번만 알린다
    for n in sorted(nb - na):
        if bare_value(n) in chart_vals or n in excused_numbers:
            continue
        v = bare_value(n)
        if n[len(v):] in _YEARISH_UNITS and _YEAR_VALUE.fullmatch(v):
            # 연도·범위 꼴(Task 8c) — 같은 값이 연도(`2020년`)·범위(`2020~`·`2020-2022`)·맨값 꼴로 남았으면 사라짐 아님
            same = [x for x in na if bare_value(x) == v and x[len(v):] in _YEARISH_UNITS]
            if same:
                accounted.update(x for x in same if x not in nb)
                continue
        swapped = sorted(x for x in na - nb if bare_value(x) == bare_value(n))
        if swapped:
            accounted.update(swapped)
            out.append((f"수치 단위 바뀜: {n} -> {swapped[0]}", {n, *swapped}))
        else:
            out.append((f"수치 사라짐: {n}", {n}))
    chapter_nums = numbers_in(chapter_text)
    for n in sorted(na - nb - accounted):
        if not (summary_restored and n in chapter_nums and n in sum_nums and n not in rest_nums):
            out.append((f"수치 새로 생김: {n}", {n}))
    out += ref_attribution(before, after)
    for name in figure_calls_lost(before, after):
        out.append((f"도표 부름 사라짐: {name}", {_call_token(name)}))
    return out


# ---------------------------------------------------------------- 지적 문장과 함께 지운 수치 (측정 3)

MIN_EXCUSE_QUOTE = 8   # 이보다 짧은 quote는 문장으로 보지 않는다 — 숫자 하나만 짚은 지적으로 수치를 지우지 못하게
_EXCUSE_KINDS = ("production_word", "figure")


def _is_fig_line(line: str) -> bool:
    from techdoc_core.text.caption import is_caption_line

    return line.lstrip().startswith("|") or is_caption_line(line)


def _figure_numbers(card: dict, labels: set[tuple[str, str]] | None = None) -> set[str]:
    """카드의 표 칸·캡션에 남은 수치(값+단위 정규형) — 마크다운 표 줄(`|`로 시작)·캡션 정의줄·캡션 칸·`tables` 칸.

    `labels`(도표 (종류, 번호))를 주면 그 도표만 — 캡션 정의줄과 바로 뒤 표 줄(빈 줄 건너뜀), 캡션 칸은 그 번호를
    부르는 것만. 비었거나 None이면 카드 전체."""
    from techdoc_core.qc.gates.structure import cap_defs
    from techdoc_core.text.caption import is_caption_line

    def wanted(line: str) -> bool:   # 이 캡션 줄·캡션 칸이 정의하는 도표가 고른 도표인가
        return bool({(k, n.rstrip(".")) for k, n in cap_defs(line)} & (labels or set()))

    lines: list[str] = []
    for path, raw in leaves(card).items():
        if path.endswith("/caption") or path.startswith("/tables"):
            if not labels or path.startswith("/tables") or wanted(raw):
                lines.append(raw)
            continue
        if not labels:
            lines += [ln for ln in raw.splitlines() if _is_fig_line(ln)]
            continue
        take = False
        for ln in raw.splitlines():
            if is_caption_line(ln):
                take = wanted(ln)
                if take:
                    lines.append(ln)
            elif ln.lstrip().startswith("|"):
                if take:
                    lines.append(ln)
            elif ln.strip():
                take = False
    return numbers_in("\n".join(lines))


def _prose_outside(card: dict, quoted: set[str], *, with_figures: bool = False) -> str:
    """카드 글에서 지적 문장(접은 꼴 `quoted`)을 뺀 나머지 — 같은 수치가 지적 밖에도 있었는지 본다.
    `with_figures`가 거짓이면 표 줄·캡션도 뺀다(figure 값 옮김은 표에 값이 남았는지를 따로 본다)."""
    parts: list[str] = []
    for path, raw in leaves(card).items():
        if path.endswith("/caption") or path.startswith("/tables"):
            if with_figures:
                parts.append(raw)
            continue
        if with_figures:
            parts += [ln for ln in raw.splitlines() if _is_fig_line(ln)]
        body = "\n".join(ln for ln in raw.splitlines() if not _is_fig_line(ln))
        parts += [s for a, b in _sentences(body) if (s := squash(body[a:b])) and s not in quoted]
    return "\n".join(parts)


def numbers_with_findings(before: dict, after: dict, findings: list[dict]) -> dict[str, str]:
    """편집 뒤 카드에서 사라진 수치 가운데, 지우라고 한 지적 문장에만 있던 것 → 지적 id (측정 3, 5.9).

    - 지적 quote가 회차 백업 카드(`before`)에 실제로 있어야 한다(`quote_sentences`가 None이면 허용 안 함).
    - `production_word`(작성 틀 문장 — 「20년 역사 개관은 …」): quote 안의 수치.
    - `figure`(도표 값을 글로 옮긴 문장): quote 안의 수치이고, 같은 값이 편집 뒤 카드의 표 칸·캡션에 남았을 때만 —
      값+단위 정규형이 같거나, 표 칸이 단위 없는 맨값이면 값이 같을 때(단위는 표 머리에 있다). 지적 문장이 도표를
      번호로 부르면 그 도표만 본다.
    - 같은 수치가 백업 카드의 지적 문장 밖(표 줄·캡션 제외) 문장에도 있었으면 허용하지 않는다 — 사실 문장을
      함께 지운 것일 수 있다(측정 3 리뷰).
    - quote가 없거나 `MIN_EXCUSE_QUOTE`자보다 짧으면 허용하지 않는다. 그 밖의 수치 소실은 그대로 위반이다."""
    from techdoc_core.qc.gates.captions import call_pattern
    from techdoc_core.qc.gates.structure import cap_defs

    gone = numbers_in(card_text(before)) - numbers_in(card_text(after))
    if not gone:
        return {}
    picked: list[tuple[dict, str, tuple[str, ...]]] = []
    for f in findings:
        kind, quote = str(f.get("kind") or ""), str(f.get("quote") or "")
        if kind not in _EXCUSE_KINDS or len(squash(quote)) < MIN_EXCUSE_QUOTE:
            continue
        hit = quote_sentences(before, quote)
        if hit is None:
            continue
        # 지적 문장은 quote가 처음 맞은 한 자리만 — 같은 quote가 다른 사실 문장에도 맞으면 그 문장은 지적 밖이다
        picked.append((f, quote, tuple(hit[0][1])))
    if not picked:
        return {}
    quoted = {s for _f, _q, ss in picked for s in ss}
    outside = numbers_in(_prose_outside(before, quoted))
    outside_all = numbers_in(_prose_outside(before, quoted, with_figures=True))
    # 편집은 표·캡션의 값을 지우지 않는다 — 편집 뒤 표·캡션에서 사라진 수치는 kind와 관계없이 허용하지 않는다
    fig_gone = _figure_numbers(before) - _figure_numbers(after)
    caps = {(k, n.rstrip(".")) for k, n in cap_defs(card_text(before))}
    out: dict[str, str] = {}
    for f, quote, sents in picked:
        seen = outside_all if f.get("kind") == "production_word" else outside
        for n in sorted((gone & numbers_in(quote)) - seen - fig_gone):
            if n in out:
                continue
            if f.get("kind") == "figure":
                said = " ".join(sents)
                labels = {(k, n2) for k, n2 in caps if re.search(call_pattern(k, n2), said)}
                figs = _figure_numbers(after, labels)
                v = bare_value(n)
                if not (n in figs or any(x == bare_value(x) == v for x in figs)):
                    continue
            out[n] = str(f.get("id") or "")
    return out


# ---------------------------------------------------------------- 도표 부름 (Task 8g)

_CALL_HEAD = "도표부름:"


def _call_token(name: str) -> str:
    """도표 부름 원인 토큰 「도표부름:<종류> <번호>」 — 칸 되돌림이 이 도표를 부르던 칸을 찾는 열쇠."""
    return _CALL_HEAD + name


def _calls_in(text: str, culprits: set[str]) -> set[str]:
    """원인 토큰 가운데 이 글 잎이 본문(캡션 줄 밖)에서 부르는 도표의 것 — 부름 꼴은 V6와 같다(`call_pattern`)."""
    from techdoc_core.qc.gates.captions import call_pattern, strip_caption_lines

    body = strip_caption_lines(text or "")
    out = set()
    for tok in culprits:
        if tok.startswith(_CALL_HEAD):
            kind, _sp, num = tok[len(_CALL_HEAD):].partition(" ")
            if re.search(call_pattern(kind, num), body):
                out.add(tok)
    return out


def _whole(card: dict) -> str:
    from techdoc_core.qc.card_text import card_texts

    return "\n".join(b for _k, _t, b in card_texts(card))


def _uncalled(card: dict) -> set[str]:
    """본문이 번호로 부르지 않는 도표 이름 — qc V6과 같은 판정(`captions.uncalled_captions`, 카드 글 `card_texts`)."""
    from techdoc_core.qc.gates.captions import uncalled_captions

    return {f"{k} {n}" for k, n in uncalled_captions(_whole(card))}


def _captions(card: dict) -> set[str]:
    from techdoc_core.qc.gates.structure import cap_defs

    return {f"{k} {n.rstrip('.')}" for k, n in cap_defs(_whole(card))}


def figure_calls_lost(before: dict, after: dict) -> list[str]:
    """편집 전 캡션이 있고 본문이 부르던 도표 가운데 편집 뒤 한 번도 불리지 않는 것(Task 8g — 값 되풀이 문장을
    지우다 그 도표의 유일한 부름 문장까지 지운 꼴, qc V6 막음). 원래 부르지 않던 도표·편집 뒤 새 캡션은 보지 않는다."""
    return sorted((_uncalled(after) & _captions(before)) - _uncalled(before))


# 단위 차이로 보지 않는 꼴 — 연도 단위 「년」과 단위 없음(범위 기호 `~`·줄표는 numbers_in이 단위로 붙이지 않는다)
_YEARISH_UNITS = frozenset({"", "년"})
_YEAR_VALUE = re.compile(r"1[89]\d\d|20\d\d")  # 연도 꼴 값만 — 「30」→「30년」은 여전히 단위 바뀜


def _ref_sentences(card: dict) -> list[tuple[set[str], set[str]]]:
    """독자 칸 글 잎의 문장마다 (REF 집합, 수치 집합)."""
    out: list[tuple[set[str], set[str]]] = []
    for raw in leaves(card).values():
        for a, b in _sentences(raw):
            sent = raw[a:b]
            out.append((refs_in(sent), numbers_in(sent)))
    return out


def ref_attribution(before: dict, after: dict) -> list[tuple[str, set[str]]]:
    """근거 귀속 바뀜(Task 8c) — 고친 글의 REF 달린 문장마다, 그 문장의 수치를 고치기 전에 품었던 REF 달린 문장들의
    REF 집합이 모두 이 문장의 REF와 겹치지 않으면 위반 「근거 귀속 바뀜: 수치 → REF-…」(원인 토큰 = 그 수치).

    REF 없는 문장끼리는 보지 않는다. 같은 수치가 고치기 전에 여러 REF 문장에 있었으면 하나라도 겹치면 통과 —
    같은 REF끼리 합친 문장, 손대지 않은 문장은 늘 통과한다."""
    old: dict[str, list[set[str]]] = {}
    for refs, nums in _ref_sentences(before):
        if refs:
            for n in nums:
                old.setdefault(n, []).append(refs)
    out: list[tuple[str, set[str]]] = []
    seen: set[str] = set()
    for refs, nums in _ref_sentences(after):
        if not refs:
            continue
        for n in sorted(nums):
            prev = old.get(n)
            if not prev or any(p & refs for p in prev):
                continue
            msg = f"근거 귀속 바뀜: {n} → {', '.join(sorted(refs))}"
            if msg not in seen:
                seen.add(msg)
                out.append((msg, {n}))
    return out


# ---------------------------------------------------------------- 글 잎(leaf) — 칸 단위 되돌림·고침 판정 (Task 8b)

def _esc(key) -> str:
    return str(key).replace("~", "~0").replace("/", "~1")


# 독자가 보는 칸(card_text가 읽는 곳) — 그 밖의 메타 칸(card_id·type·figures[].path·작성 메모 등)은 잎으로 보지 않는다
_READER_KEYS = frozenset({"title", "quick_summary", "section_overview", "scope_note", "sections", "blocks",
                          "conclusion", "formal_blocks", "tables", "meta", "split_summary"})


def leaves(card) -> dict[str, str]:
    """카드 JSON의 독자 칸 글 잎 `{JSON 포인터: 글}` — 글(str)만, 차례는 카드 그대로.

    `figures`·`diagrams`는 `caption`만, `blocks`(dict)는 메타 키(`BLOCKS_META_KEYS`)를 뺀다."""
    out: dict[str, str] = {}

    def walk(v, path: str) -> None:
        if isinstance(v, str):
            out[path] = v
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{path}/{_esc(k)}")
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{path}/{i}")
    if not isinstance(card, dict):
        return out
    for key, v in card.items():
        if key in ("figures", "diagrams") and isinstance(v, list):
            for i, it in enumerate(v):
                if isinstance(it, dict) and isinstance(it.get("caption"), str):
                    out[f"/{_esc(key)}/{i}/caption"] = it["caption"]
        elif key == "blocks" and isinstance(v, dict):
            for k, x in v.items():
                if k not in BLOCKS_META_KEYS:
                    walk(x, f"/blocks/{_esc(k)}")
        elif key in _READER_KEYS:
            walk(v, f"/{_esc(key)}")
    return out


def _set_leaf(card, path: str, value: str) -> None:
    keys = [k.replace("~1", "/").replace("~0", "~") for k in path.split("/")[1:]]
    node = card
    for k in keys[:-1]:
        node = node[int(k)] if isinstance(node, list) else node[k]
    last = keys[-1]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value


def _tokens_of(text: str) -> set[str]:
    return refs_in(text) | idents_in(text) | numbers_in(text)


def revert_fields(before: dict, after: dict, culprits: set[str]) -> tuple[dict, list[str]] | None:
    """위반 까닭의 REF·수치를 (전에) 품었거나 (뒤에) 새로 품은, 백업과 달라진 글 잎만 백업 값으로 되돌린 카드와
    되돌린 잎의 경로. 잎의 짜임(경로 집합)이 백업과 다르면 칸으로 가를 수 없어 None(카드 통째로 되돌린다)."""
    lb, la = leaves(before), leaves(after)
    if set(lb) != set(la):
        return None
    paths = [p for p in lb if lb[p] != la[p]
             and (_tokens_of(lb[p]) | _tokens_of(la[p]) | _calls_in(lb[p], culprits)
                  | _calls_in(la[p], culprits)) & culprits]
    if not paths:
        return None
    patched = json.loads(json.dumps(after, ensure_ascii=False))
    for p in paths:
        _set_leaf(patched, p, lb[p])
    return patched, paths


_SENT_END = re.compile(r"(?<=[.?!])\s+|\n+")


def _sentences(text: str) -> list[tuple[int, int]]:
    """문장 자리 (시작, 끝) — 경계는 `.`·`?`·`!` 뒤 빈칸, 줄바꿈, 잎 경계."""
    spans: list[tuple[int, int]] = []
    pos = 0
    for m in _SENT_END.finditer(text):
        spans.append((pos, m.start()))
        pos = m.end()
    spans.append((pos, len(text)))
    return [(a, b) for a, b in spans if b > a]


def quote_sentences(card: dict, quote: str) -> list[tuple[str, tuple[str, ...]]] | None:
    """카드 글 잎에서 `quote`를 품은 문장(들) `[(잎 경로, (문장, …))]` — quote가 문장 경계를 넘으면 걸친 문장을 모두.
    공백은 견주기 전에 하나로 접는다. 어느 잎에도 글자 그대로 없으면 None(잎에 걸치는 인용)."""
    q = squash(quote)
    if not q:
        return None
    found: list[tuple[str, tuple[str, ...]]] = []
    for path, raw in leaves(card).items():
        # 문장마다 접은 글을 빈칸 하나로 이어 붙인 위에서 quote 자리를 찾고, 그 자리에 걸친 문장들을 고른다
        pieces = [squash(raw[a:b]) for a, b in _sentences(raw)]
        pieces = [pc for pc in pieces if pc]
        joined, starts = "", []
        for pc in pieces:
            starts.append(len(joined) + (1 if joined else 0))
            joined = f"{joined} {pc}" if joined else pc
        i = joined.find(q)
        while i >= 0:
            j = i + len(q)
            hit = tuple(pieces[k] for k, st in enumerate(starts) if st < j and st + len(pieces[k]) > i)
            if hit:
                found.append((path, hit))
            i = joined.find(q, i + 1)
    return found or None


_SEP = "\x00"


def sentence_stream(card: dict) -> str:
    """카드 모든 글 잎의 문장을 경계 표지로 이은 글 — 문장이 「그대로 남았는가」를 문장 단위로 견주는 데 쓴다
    (덧붙여 고친 문장 「조건 + 옛 문장」이 옛 문장을 품어도 같은 문장으로 치지 않게)."""
    parts: list[str] = []
    for raw in leaves(card).values():
        parts += [pc for pc in (squash(raw[a:b]) for a, b in _sentences(raw)) if pc]
    return _SEP + _SEP.join(parts) + _SEP


def sentences_kept(stream: str, pieces: tuple[str, ...]) -> bool:
    """`pieces`(이어진 문장들)가 `sentence_stream` 글에 같은 문장으로 그대로 있는가."""
    return (_SEP + _SEP.join(pieces) + _SEP) in stream


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def chart_numbers_of(out_dir: Path, card_id: str) -> set[str]:
    """`figures/<카드 id>_charts.json` 속 모든 값에서 뽑은 수치(숫자는 글로, 글은 numbers_in) — 없으면 빈 집합."""
    path = Path(out_dir) / "figures" / f"{card_id}_charts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    nums: set[str] = set()

    def walk(v):
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            nums.add(format(v, "g") if isinstance(v, float) else str(v))
        elif isinstance(v, str):
            nums.update(numbers_in(v))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(data)
    return nums


def chapter_of(card_id: str) -> str:
    return card_id.split(".")[0]


def chapter_text_of(cards: dict[str, dict], card_id: str) -> str:
    """같은 장(카드 id 첫 마디가 같은) 다른 카드들의 글."""
    ch = chapter_of(card_id)
    return "\n".join(card_text(c) for cid, c in cards.items() if cid != card_id and chapter_of(cid) == ch)


def edit_backup_path(out_dir: Path, card_id: str, round_no: int, cards_dir: Path | None = None) -> Path:
    """편집 회차 백업 — 고치기 전 카드. `--after`의 대조·되돌림 기준은 이 파일 하나다(작성자 백업과 섞이지 않게).
    `cards_dir`가 없으면 `<출력>/cards`."""
    cdir = Path(cards_dir) if cards_dir is not None else Path(out_dir) / "cards"
    return cdir / "_backup" / f"{card_id}_card_pre_edit_r{round_no}.json"


def make_edit_backups(out_dir: Path, round_no: int, targets: list[str],
                      cards_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """대상 카드마다 회차 백업을 만든다 — 이미 있으면 덮어쓰지 않는다. (만든 카드, 이미 있던 카드). 카드가 없으면 OSError."""
    cdir = Path(cards_dir) if cards_dir is not None else Path(out_dir) / "cards"
    made: list[str] = []
    kept: list[str] = []
    for cid in targets:
        dst = edit_backup_path(out_dir, cid, round_no, cdir)
        if dst.exists():
            kept.append(cid)
            continue
        src = cdir / f"{cid}_card.json"
        if not src.is_file():
            raise OSError(f"카드 파일 없음: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        made.append(cid)
    return made, kept


_RESULT_NAME = re.compile(r"edit_result_r(\d+)\.json")


def result_files(edit_dir: Path) -> list[Path]:
    """회차 결과 `edit_result_r<N>.json`만 회차 차례로 — 재실행 사본(`edit_result_r<N>.prev.json`)은 빼고 본다."""
    d = Path(edit_dir)
    if not d.is_dir():
        return []
    files = [p for p in d.glob("edit_result_r*.json") if _RESULT_NAME.fullmatch(p.name)]
    return sorted(files, key=lambda p: int(_RESULT_NAME.fullmatch(p.name).group(1)))


_KEEP_ON_RESTART = "reader_terms.json"   # 작성 단계 산출(편집 회차 파일 아님)


def restart_edit(out_dir: Path, cards_dir: Path | None = None, stamp: str | None = None) -> Path:
    """편집 검토를 처음부터 다시 돌릴 준비 — `edit/`의 곁 파일(앞 재시작 폴더 `_prev_*`와 작성 단계가 만든
    `reader_terms.json`은 두고)과 회차 백업
    (`<카드 폴더>/_backup/*_card_pre_edit_r*.json`)을 `edit/_prev_<시각>/`(백업은 그 아래 `backup/`)으로 옮긴다.
    지우지 않는다. 옮긴 폴더를 돌려준다. 이어서 1회차부터 돈다(`edit_status`가 `none`)."""
    from datetime import datetime, timezone

    out = Path(out_dir)
    d = out / "edit"
    cdir = Path(cards_dir) if cards_dir is not None else out / "cards"
    stamp = stamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dst = d / f"_prev_{stamp}"
    n = 1
    while dst.exists():
        n += 1
        dst = d / f"_prev_{stamp}_{n}"
    moves: list[tuple[Path, Path]] = []
    if d.is_dir():
        moves += [(p, dst / p.name) for p in sorted(d.iterdir())
                  if not p.name.startswith("_prev_") and p.name != _KEEP_ON_RESTART]
    bdir = cdir / "_backup"
    if bdir.is_dir():
        moves += [(p, dst / "backup" / p.name) for p in sorted(bdir.glob("*_card_pre_edit_r*.json"))]
    dst.mkdir(parents=True)
    for src, to in moves:
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(to))
    return dst


def edit_status(out_dir: Path) -> Literal["none", "in_progress", "done"]:
    """편집 순환의 상태 — 결과 파일이 없으면 판정·넘김 파일이 있어도 `in_progress`, 아무것도 없으면 `none`.

    `done` = 마지막 결과가 빈 결과(넘긴 지적 0건 — fixed·kept·retry·remaining 모두 없고 carry에 dropped도 없음), 또는 `MAX_EDIT_ROUNDS`회차
    결과가 있음(남은 지적은 기록). 마지막 회차 전에 지적이 하나라도 있었으면 `in_progress` — 명령 ⑥대로 다음 회차
    검토자가 고친 자리·carry를 다시 판정한다.
    """
    d = Path(out_dir) / "edit"
    results = result_files(d)
    if not results:
        return "in_progress" if d.is_dir() and any(d.glob("*_r*.json")) else "none"
    last = results[-1]
    n = int(re.search(r"_r(\d+)\.json$", last.name).group(1))
    if n >= MAX_EDIT_ROUNDS:
        return "done"
    try:
        data = json.loads(last.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "in_progress"
    busy = (any(data.get(k) for k in ("fixed", "kept", "retry", "remaining"))
            or any(isinstance(c, dict) and c.get("status") == "dropped" for c in data.get("carry") or [])
            ) if isinstance(data, dict) else True
    return "in_progress" if busy else "done"


def edit_remaining(out_dir: Path) -> dict:
    """마지막 결과 회차와 그 회차 남은 지적 수 `{round, remaining_total}` — 결과가 없거나 못 읽으면 회차 0·남음 0."""
    results = result_files(Path(out_dir) / "edit")
    if not results:
        return {"round": 0, "remaining_total": 0}
    last = results[-1]
    n = int(re.search(r"_r(\d+)\.json$", last.name).group(1))
    try:
        data = json.loads(last.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    rem = data.get("remaining") if isinstance(data, dict) else None
    return {"round": n, "remaining_total": len(rem) if isinstance(rem, list) else 0}


# ---------------------------------------------------------------- 근거 새로 붙음 (Task 8f)

def _ref_sentence_list(card: dict) -> list[tuple[set[str], str, bool]]:
    """독자 칸 글 잎의 문장마다 (REF 집합, REF를 뺀 접은 문장, 캡션인가) — 문장 나누기는 `sentence_stream`과 같은
    `_sentences`. 캡션은 캡션 칸(`figures`·`diagrams`의 caption)과 본문의 캡션 정의줄(「**표 1.1-1.** …」)이다."""
    from techdoc_core.edit.inventory import _CAPTION_DEF

    out: list[tuple[set[str], str, bool]] = []
    for path, raw in leaves(card).items():
        cap_leaf = path.endswith("/caption")
        for a, b in _sentences(raw):
            sent = raw[a:b]
            body = squash(_REF_ID.sub(" ", sent))
            if body:
                out.append((refs_in(sent), body, cap_leaf or bool(_CAPTION_DEF.match(sent.strip()))))
    return out


_LEN_RATIO = 0.7   # 다듬기로 볼 두 문장 길이 비율 하한(Task 8f 리뷰) — 값 문장을 품은 긴 판단 문장은 다듬기가 아니다


def _same_sentence(a: str, b: str) -> bool:
    """다듬은 같은 문장인가 — 글자 그대로 같음(`sentences_kept` 기준), 또는 두 문장 길이 비율이 0.7 이상이면서 한쪽이
    다른 쪽을 품거나 글자 겹침이 많음(SequenceMatcher 비율 0.6 이상). 판단: 다듬기는 조사·어미·낱말 몇 개를 바꾸지
    값 문장에 판단을 덧붙여 길게 늘이지 않는다(「A는 30%였다」→「A는 30%였으므로 먼저 본다」는 다듬기가 아니다)."""
    if a == b:
        return True
    if min(len(a), len(b)) < _LEN_RATIO * max(len(a), len(b)):
        return False
    if a in b or b in a:
        return True
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.6


def refs_newly_attached(before: dict, after: dict, *, captions: bool = False) -> list[tuple[str, str]]:
    """편집 뒤 문장 가운데 편집 전에는 그 REF가 없던 문장에 그 REF가 붙은 것 `[(REF, 문장)]`(Task 8f — 지운 값 문장의
    근거를 판단·부재 문장이나 다른 표 칸에 옮겨 붙인 꼴). `captions=True`면 캡션에 붙은 것만, 아니면 캡션 밖만 —
    캡션 옮김은 지시문이 허용한 자리(카드에 그 REF가 안 남을 때)라도 사람이 확인하게 따로 센다(리뷰). 편집 전 같은
    REF를 가진 문장과 같은 문장(다듬음, `_same_sentence`)이면 뺀다. 편집 전 카드에 없던 REF·사라지기만 한 REF는 보존
    대조(`check_preserve`) 몫이라 여기서 보지 않는다. 막지 않는다 — 알림 재료."""
    old: dict[str, list[str]] = {}
    for refs, body, _cap in _ref_sentence_list(before):
        for r in refs:
            old.setdefault(r, []).append(body)
    out: list[tuple[str, str]] = []
    for refs, body, cap in _ref_sentence_list(after):
        if cap != captions:
            continue
        for r in sorted(refs):
            if r not in old:   # 편집 전 카드에 없던 REF — 보존 대조의 「REF 새로 생김」 몫
                continue
            if not any(_same_sentence(body, ob) for ob in old[r]):
                out.append((r, body))
    return out
