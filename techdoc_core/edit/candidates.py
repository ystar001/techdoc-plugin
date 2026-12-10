"""편집 검토 후보 추출 (v1.14 Task 8c) — 검토자가 「눈에 띈 것만」 적지 않게, 판정할 후보를 결정론으로 뽑는다.

`<out>/edit/candidates_r<N>.json`의 세 목록:

- `terms` — 카드마다 독자가 읽는 차례(제목 → 핵심요약 → 절 제목·본문, 표·캡션은 놓인 자리대로)로 훑어 처음
  나온 라틴 문자 약어·낱말, 숫자 뒤 라틴 단위(`kPa`·`m3`)·면적 단위(`10a`)·통계 기호(`R²`·`p 값`·`F`), 본문보다
  표에 먼저 나온 표 머리·첫 열 낱말, 괄호 풀이 꼴 `X(Y)`의 X. 첫 자리에 풀이가 붙었는지(`glossed_at_first`)를 단다.
  한글 전문어(한자어)는 같은 카드 뒤에서 풀이 꼴(「X는 …를 말한다/…이다」·`X(풀이)`)이 붙는데 그보다 앞에 풀이
  없이 나온 것만 잡는다(`late_gloss`, Task 8d) — 나머지는 지시문이 맡는다.
- `variants` — 문서 전체에서 띄어쓰기·붙임표만 다른 꼴, 같은 괄호 풀이를 단 다른 낱말·같은 낱말의 다른 풀이,
  표준 낱말(용어 대장 — V93과 같은 정본)과 띄어쓰기·붙임표만 다른 꼴. 절 제목 칸에만 나온 꼴은 뺀다.
- `figure_overlaps` — 도표 칸의 수치·행 머리 낱말이 본문 문장에 둘 이상 다시 나오는 문장(문장마다 하나).

판정은 검토자(LLM)가 한다 — 여기서는 후보만 뽑는다. LLM 호출 0회.
"""
from __future__ import annotations

import json
import re
from itertools import pairwise
from pathlib import Path

from techdoc_core.edit import EDIT_DIR
from techdoc_core.edit.inventory import _CAPTION_DEF
from techdoc_core.edit.preserve import (
    _CAPTION_LABEL,
    _REF_ID,
    _RULE_ID,
    _flat,
    _sentences,
    bare_values,
    squash,
)
from techdoc_core.qc.card_text import card_level_fields, sections_of

_LEVEL_NAMES = {"quick_summary": "핵심요약", "section_overview": "절 개요", "scope_note": "범위 메모"}
_URL = re.compile(r"https?://\S+")


def candidates_path(out_dir: Path, round_no: int) -> Path:
    return Path(out_dir) / EDIT_DIR / f"candidates_r{round_no}.json"


# ---------------------------------------------------------------- 읽는 차례

def _split_tables(body: str) -> list[tuple[str, str]]:
    """본문을 (종류, 글) 조각으로 — 이어진 `|` 줄은 표(`table`), 그 밖은 글(`text`). 차례는 그대로."""
    out: list[tuple[str, list[str]]] = []
    for line in (body or "").split("\n"):
        kind = "table" if line.lstrip().startswith("|") else "text"
        if out and out[-1][0] == kind:
            out[-1][1].append(line)
        else:
            out.append((kind, [line]))
    return [(k, "\n".join(ls)) for k, ls in out if "\n".join(ls).strip()]


def _paragraph_chunks(body: str) -> list[tuple[str, str]]:
    """본문을 (종류, 글) 조각으로 — 표 조각, 글은 빈 줄로 나눈 문단마다(도표 캡션을 문단 뒤에 끼우려고)."""
    out: list[tuple[str, str]] = []
    for kind, chunk in _split_tables(body):
        if kind == "table":
            out.append((kind, chunk))
        else:
            out += [("text", p) for p in re.split(r"\n[ \t]*\n", chunk) if p.strip()]
    return out


def reading_units(card: dict) -> list[tuple[str, str, str]]:
    """카드 글을 독자가 읽는 차례로 `[(자리, 종류 text|table|caption, 글)]` — 렌더러(`markdown_tree.render_card_md`,
    웹북이 쓰는 장 md)의 놓임과 같게 맞춘다.

    제목 → 카드 수준 칸(핵심요약 상자는 카드 맨 위) → 카드 `meta`(「개요 정보」 절, 본문 앞) → 절마다 제목·본문
    (표 조각은 놓인 자리대로, `figures`→`diagrams` 캡션은 그 캡션 번호를 처음 부르는 문단 바로 뒤, 부르는 문단이
    없으면 모든 절 뒤) → 맺음·서식 블록·표 칸·분할 요약."""
    from techdoc_core.renderers.markdown_tree import _caption_number, _mentions, visual_caption

    out: list[tuple[str, str, str]] = []
    title = str(card.get("title") or "")
    if title.strip():
        out.append(("제목", "text", title))
    for key, _t, body in card_level_fields(card):
        out.append((_LEVEL_NAMES.get(key, key), "text", body))
    meta = "\n".join(_flat(card.get("meta")))
    if meta.strip():
        out.append(("meta", "text", meta))
    body_units: list[tuple[str, str, str]] = []
    for key, title, body in sections_of(card):
        if title.strip():
            body_units.append((f"{key} 제목", "text", title))
        for kind, chunk in _paragraph_chunks(body):
            body_units.append((f"{key} 표" if kind == "table" else key, kind, chunk))
    after: dict[int, list[tuple[str, str, str]]] = {}
    tail: list[tuple[str, str, str]] = []
    for key in ("figures", "diagrams"):
        for i, it in enumerate(card.get(key) or []):
            if not (isinstance(it, dict) and str(it.get("caption") or "").strip()):
                continue
            unit = (f"{key}[{i}] 캡션", "caption", str(it["caption"]))
            num = _caption_number(visual_caption(it))
            spot = None
            if num is not None:
                spot = next((j for j, (_w, k, t) in enumerate(body_units)
                             if k == "text" and t.strip() and _mentions(t, num)), None)
            (after.setdefault(spot, []) if spot is not None else tail).append(unit)
    for j, u in enumerate(body_units):
        out.append(u)
        out += after.get(j, [])
    out += tail
    for key in ("conclusion", "formal_blocks", "tables", "split_summary"):
        txt = "\n".join(_flat(card.get(key)))
        if txt.strip():
            out.append((key, "text", txt))
    return out


def _mask(text: str) -> str:
    """REF·캡션 번호·규칙 id·주소를 같은 길이 빈칸으로 — 자리(오프셋)는 그대로 둔다."""
    s = text
    for rx in (_URL, _REF_ID, _CAPTION_LABEL, _RULE_ID):
        s = rx.sub(lambda m: " " * len(m.group(0)), s)
    return s


def _table_rows(chunk: str) -> list[list[str]]:
    """표 조각의 줄마다 칸 글 — 가름줄(`|---|`)은 뺀다."""
    rows: list[list[str]] = []
    for line in chunk.split("\n"):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    return rows


# 표 머리에 흔히 쓰는 틀 낱말 — 용어 후보로 내지 않는다(판단: 뜻이 아니라 칸 이름이다)
_GENERIC_HEADS = frozenset((
    "구분", "항목", "비고", "내용", "값", "출처", "단위", "기간", "연도", "대상", "방법", "특징", "장점", "단점", "예",
    "예시", "설명", "근거", "순위", "번호", "이름", "명칭", "종류", "분류", "범위", "수", "합계", "계", "평균", "소계",
    "시기", "기관", "지역", "결과", "요약", "참고", "자료", "비교", "기준"))


def _cell_word(cell: str) -> str:
    """표 칸 글에서 낱말 후보 — 꾸밈표·괄호 덧말을 걷고, 짧은 이름꼴만(숫자·문장·틀 낱말은 빈 글)."""
    s = re.sub(r"[*_`]", "", cell)
    s = re.sub(r"\([^)]*\)", "", s)
    s = _REF_ID.sub("", s)
    s = squash(s)
    if not (1 < len(s) <= 20) or s in _GENERIC_HEADS:
        return ""
    if not re.search(r"[가-힣A-Za-z]", s) or re.search(r"[.!?,;:]", s):
        return ""
    return s


# ---------------------------------------------------------------- 용어 후보

_LATIN = re.compile(r"(?<![A-Za-z])[A-Za-z][A-Za-z0-9]*")
_NUM_UNIT = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?\s?([A-Za-z]+(?:/[A-Za-z]+)?[0-9²³]?)(?![A-Za-z0-9/])")
_AREA = re.compile(r"(?<![\w.])\d+\s?a(?![A-Za-z0-9])")
_STATS = (
    ("R²", re.compile(r"(?<![A-Za-z])R(?:²|\^2)")),
    ("p 값", re.compile(r"(?<![A-Za-z])p\s?(?:값|-?value|[<=>≤≥]\s?0?\.\d)")),
    ("F", re.compile(r"(?<![A-Za-z])F\s?(?:값|[=(]\s?\d)")),
)
# 괄호 꼴 X(Y) — X는 괄호 바로 앞 낱말 하나. Y가 X의 풀이 꼴인지는 `_gloss_y`가 가른다
_PAREN = re.compile(r"([가-힣A-Za-z][가-힣A-Za-z0-9]*)\s?\(([^()\n]{2,60})\)")
_AFTER_PAREN = re.compile(r"^(?:\*\*|__)?\s?\((?!\s*(?:REF|그림|표|\d))[^()\n]{2,}\)")
_BEFORE_PAREN = re.compile(r"[가-힣A-Za-z][^()\n]{1,60}\(\s*$")
_DEF = re.compile(r"^(?:\*\*|__)?(?:이란|란|(?:이)?라(?:\s?함은|고\s?(?:한다|부른다|하는|부르는))"
                  r"|(?:은|는)\s[^.!?\n]{2,120}?\s?(?:말한다|뜻한다|가리킨다|일컫는다|이른다)"
                  r"|\s*[—–:]\s)")  # noqa: RUF001 — 줄표(em·en)·쌍점
_LATIN_ABBR = re.compile(r"[A-Za-z][A-Za-z0-9\-]*")
_LATIN_PHRASE = re.compile(r"[A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z][A-Za-z0-9\-]*)+")
_LIST_SEP = re.compile(r"[,，·/、;]|\s(?:및|또는|와|과)\s|등$")  # noqa: RUF001 — 전각 쉼표
_COND_END = re.compile(r"(?:때|경우|기준|이상|이하|이전|이후|전|후|중|시)$")


def _common_units() -> frozenset[str]:
    """흔한 단위 사전 `bundles/core/dicts/common_units.json` — 읽지 못하면 빈 집합(후보가 늘 뿐)."""
    try:
        from techdoc_core.bundles.loader import core_bundle_dir

        data = json.loads((core_bundle_dir() / "dicts" / "common_units.json").read_text(encoding="utf-8"))
        return frozenset(str(u) for u in data.get("units") or [])
    except (OSError, ValueError, AttributeError):
        return frozenset()


_COMMON_UNITS = _common_units()


def _is_latin(x: str) -> bool:
    return bool(_LATIN_ABBR.fullmatch(x))


def _x_ok(x: str) -> bool:
    """괄호 앞 낱말이 후보가 될 꼴 — 라틴 낱말(글자 둘 이상) 또는 두 음절 이상 한글 낱말, 도표 종류 이름은 아님."""
    if x in ("표", "그림", "차트", "사진"):
        return False
    return sum(c.isalpha() for c in x) >= 2


def _gloss_y(x: str, y: str) -> str:
    """X(Y)의 Y가 X의 풀이 꼴이면 접은 Y, 아니면 빈 글(Task 8c 리뷰 — 목록·조건·사람 이름 괄호는 풀이 아님).

    풀이 꼴: 라틴 약어 하나(`토양유기탄소(SOC)`) · 라틴 풀이(라틴 낱말 이음) · X가 라틴이면 한글 이름(`SOC(토양유기탄소)`)
    · X가 한글이면 여러 낱말로 된 정의 꼴(조건 끝말 「때·경우·이상…」은 아님). 숫자·REF·도표 번호·나열 기호가 들면 아님."""
    y = squash(y)
    if re.search(r"\d", y) or re.match(r"(?:REF|그림|표|예|주|참고)(?![가-힣A-Za-z])", y) or _LIST_SEP.search(y):
        return ""
    if _is_latin(y) and sum(c.isalpha() for c in y) >= 2:
        return y
    if _LATIN_PHRASE.fullmatch(y):
        return y
    if not re.search(r"[가-힣]", y):
        return ""
    if _is_latin(x):   # 약어·라틴 낱말의 한글 이름
        return y
    return y if " " in y and not _COND_END.search(y) else ""


def _definition_heads() -> tuple[frozenset[str], frozenset[str]]:
    """(정의 분류어, 평가 꾸밈말) — `bundles/core/dicts/definition_heads.json`. 읽지 못하면 빈 집합(「N이다」 꼴을
    풀이로 보지 않을 뿐)."""
    try:
        from techdoc_core.bundles.loader import core_bundle_dir

        data = json.loads((core_bundle_dir() / "dicts" / "definition_heads.json").read_text(encoding="utf-8"))
        return (frozenset(str(h) for h in data.get("heads") or []),
                frozenset(str(e) for e in data.get("evaluative") or []))
    except (OSError, ValueError, AttributeError):
        return frozenset(), frozenset()


_DEF_HEADS, _EVALUATIVE = _definition_heads()
# 「X는 … N이다」 정의 문장(Task 8d·리뷰) — N은 정의 분류어(값·지표·방법·상태…)만, 숫자 없는 한 문장, 끝 REF 허용
_DEF_IDA = re.compile(
    r"^(?:\*\*|__)?(?:은|는)\s([^.!?\n\d]{2,80}?)("
    + "|".join(sorted((re.escape(h) for h in _DEF_HEADS), key=len, reverse=True) or ["(?!)"])
    + r")이다(?:\s*\[[^\]\n]*REF-[^\]\n]*\])*\s*(?:[.!?]|$)")


def _ida_definition(after: str) -> bool:
    """「X는 … N이다」가 정의 문장인가 — N 바로 앞 낱말이 평가 꾸밈(「중요한」·「좋은」…)이면 평가 서술이라 아니다.
    N이 앞 낱말에 붙은 합성어(「생육지표」)는 그 앞 낱말을 꾸밈으로 보지 않는다."""
    m = _DEF_IDA.match(after)
    if not m:
        return False
    lead = m.group(1)
    if not lead.endswith((" ", "\t")):
        return True
    words = lead.split()
    return not words or words[-1] not in _EVALUATIVE


def _glossed(text: str, a: int, b: int) -> bool:
    """`text[a:b]`의 낱말이 그 자리에서 풀렸는가 — 뒤 괄호 풀이, 「풀이(낱말)」, 「~(이)란」·정의 문장·줄표."""
    before, after = text[:a], text[b:]
    if _AFTER_PAREN.match(after) or _DEF.match(after) or _ida_definition(after):
        return True
    return bool(_BEFORE_PAREN.search(before.rstrip("*_")) and re.match(r"\s*(?:\*\*|__)?\s*[),]", after))


def _word_rx(word: str) -> re.Pattern:
    if re.fullmatch(r"[A-Za-z0-9/]+", word):
        return re.compile(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z0-9/])")
    return re.compile(rf"(?<![가-힣A-Za-z0-9]){re.escape(word)}")


def _head_ok(word: str) -> bool:
    """표 머리 칸 낱말 가운데 후보로 낼 꼴 — 라틴·숫자가 든 꼴(`100립중`) 또는 세 음절 이상 한글 낱말 하나.
    두 음절 한글 일반 낱말(「연도」·「면적」)과 여러 낱말 칸 이름은 뺀다(결정론으로 가를 수 있는 만큼)."""
    if re.search(r"[A-Za-z0-9]", word):
        return True
    return " " not in word and len(word) >= 3


def _blank(text: str, spans: list[tuple[int, int]]) -> str:
    for a, b in spans:
        text = text[:a] + " " * (b - a) + text[b:]
    return text


TERM_SOURCES = ("latin", "unit", "stat", "table_head", "table_row", "paren", "late_gloss")

# 문장 머리 낱말(목록 기호·꾸밈표 뒤) — 「X는 …를 말한다/…이다」 정의 문장의 X 자리
_SENT_HEAD = re.compile(r"(?:^|(?<=[.!?])[ \t]+)[ \t]*(?:[-*][ \t]+|\d+\.[ \t]+)?(?:\*\*|__)?"
                        r"([가-힣][가-힣A-Za-z0-9]*)", re.M)
# 정의 문장 머리에 와도 용어가 아닌 낱말 — 지시어·틀 낱말(판단: 뜻을 풀 낱말이 아니다)
_NOT_TERMS = frozenset(("이것", "그것", "이번", "여기", "이때", "목적", "목표", "문제", "차이", "핵심", "요점", "까닭",
                        "이유", "원인", "장점", "단점", "특징", "한계", "의미", "효과", "과제", "전망", "결론", "방향"))


def _masked_units(card: dict) -> tuple[list[tuple[str, str, str]], list[str], list[str]]:
    """(읽는 차례 조각, 가린 글, 풀이 괄호를 가리기 전 글) — 가린 글은 REF·캡션 번호·주소와 풀이 괄호 Y(라틴 약어 하나는
    남김)를 같은 길이 빈칸으로 바꾼 것. 자리(오프셋)는 원래 글과 같다."""
    units = reading_units(card)
    masked: list[str] = []
    plain: list[str] = []
    for _w, _k, t in units:
        m_text = _mask(t)
        spans = [m.span(2) for m in _PAREN.finditer(m_text)
                 if _gloss_y(m.group(1), m.group(2)) and not _is_latin(squash(m.group(2)))]
        plain.append(m_text)
        masked.append(_blank(m_text, spans))
    return units, masked, plain


def term_glossed_at_first(card: dict, term: str, surfaces=()) -> bool | None:
    """카드에서 `term`이 읽는 차례로 처음 나온 자리에 풀이 꼴(괄호·정의 문장·줄표)이 붙었는가 — 후보 추출의
    `glossed_at_first`와 같은 판정(Task 8d, `--after`가 term 지적 고침을 가를 때 같이 쓴다). 낱말이 없으면 None.
    `surfaces`(후보의 원고 글자, `p=`)도 그 용어의 자리로 본다 — 용어 이름과 원고 글자 가운데 먼저 나온 자리(Task 8e 리뷰).
    풀이 괄호 속(「유의확률(p 값)」)도 그 용어의 자리다 — 고침이 「풀이(약어)」 꼴로 푼 자리를 찾게 가리지 않은 글을 본다."""
    units, _masked, plain = _masked_units(card)
    rxs = [_word_rx(w) for w in dict.fromkeys([term, *surfaces]) if w]
    for (_w, _k, text), m_text in zip(units, plain, strict=True):
        hits = [m for m in (rx.search(m_text) for rx in rxs) if m]
        if hits:
            m = min(hits, key=lambda x: (x.start(), -x.end()))
            return _glossed(text, m.start(), m.end())
    return None


def _late_gloss_words(masked: list[str], plain: list[str]) -> set[str]:
    """카드 안에서 풀이 꼴이 붙는 한글 낱말 — 정의 문장 머리(「X는 …를 말한다/…이다」, 조사를 뗀 X)와 한글 괄호 풀이
    `X(Y)`의 X. 그보다 앞에 풀이 없이 나왔는지는 `term_candidates`가 첫 자리로 가른다."""
    out: set[str] = set()
    for m_text, p_text in zip(masked, plain, strict=True):
        for m in _SENT_HEAD.finditer(m_text):
            tok = m.group(1)
            for j in ("은", "는", "이란", "란"):
                x = tok[: -len(j)] if tok.endswith(j) and len(tok) - len(j) >= 2 else ""
                if x and x not in _NOT_TERMS and x not in _GENERIC_HEADS \
                        and _glossed(m_text, m.start(1), m.start(1) + len(x)):
                    out.add(x)
                    break
        for m in _PAREN.finditer(p_text):
            x = m.group(1)
            if re.fullmatch(r"[가-힣]{2,}", x) and x not in _NOT_TERMS and _gloss_y(x, m.group(2)):
                out.add(x)
    return out


def term_candidates(card_id: str, card: dict) -> list[dict]:
    """카드 하나의 용어 후보 `{card_id, term, source, first_where, glossed_at_first, surface}` — 읽는 차례의 첫 자리 차례로.
    `surface`는 그 카드 원고에 실제로 나온 글자 목록(`p 값` 후보의 `p=`·`p<` 꼴 — 결함 판정 짝 맞춤에 쓴다, Task 8e).

    `source`: latin(라틴 낱말) · unit(숫자 뒤 단위, 흔한 단위 사전 밖) · stat(통계 기호) · table_head(표 머리) ·
    table_row(표 첫 열 — 그 카드 본문에 다시 나올 때만) · paren(괄호 풀이 꼴 X(Y)의 X) · late_gloss(같은 카드 뒤에서
    풀이 꼴이 붙는 한글 낱말인데 그보다 앞에 풀이 없이 먼저 나옴 — Task 8d). 풀이 괄호 속 라틴 낱말은 X의 풀이라
    후보로 내지 않는다 — Y가 약어 하나면 그 약어는 후보로 두고 풀린 것으로 본다."""
    units, masked, plain = _masked_units(card)
    body = "\n".join(mt for (_w, k, _t), mt in zip(units, masked, strict=True) if k != "table")
    rxs: dict[str, re.Pattern] = {}
    source: dict[str, str] = {}

    def add(term: str, rx: re.Pattern, src: str) -> None:
        rxs.setdefault(term, rx)
        source.setdefault(term, src)

    for (_w, kind, _t), m_text, p_text in zip(units, masked, plain, strict=True):
        unit_spans: list[tuple[int, int]] = []
        for m in _NUM_UNIT.finditer(m_text):
            unit = m.group(1)
            unit_spans.append(m.span(1))
            if unit in _COMMON_UNITS:
                continue
            if "/" in unit or re.search(r"[0-9²³]$", unit) or sum(c.isalpha() for c in unit) >= 2:
                add(unit, _word_rx(unit), "unit")
        if _AREA.search(m_text):
            add("\x00area", _AREA, "unit")
        for name, rx in _STATS:
            if rx.search(m_text):
                add(name, rx, "stat")
        for m in _LATIN.finditer(m_text):
            tok = m.group(0)
            if tok in _COMMON_UNITS or any(a <= m.start() < b for a, b in unit_spans):
                continue
            if sum(c.isalpha() for c in tok) >= 2:
                add(tok, _word_rx(tok), "latin")
        for m in _PAREN.finditer(p_text):
            x = m.group(1)
            if _x_ok(x) and _gloss_y(x, m.group(2)):
                add(x, _word_rx(x), "paren")
        if kind == "table":
            rows = _table_rows(m_text)
            for c in rows[0] if rows else []:
                w = _cell_word(c)
                if w and _head_ok(w):
                    add(w, _word_rx(w), "table_head")
            for r in rows[1:]:
                w = _cell_word(r[0]) if r else ""
                if w and _word_rx(w).search(body):   # 첫 열 낱말은 그 카드 본문에 다시 나올 때만
                    add(w, _word_rx(w), "table_row")
    late = _late_gloss_words(masked, plain)
    for x in sorted(late):
        add(x, _word_rx(x), "late_gloss")
    found: list[tuple[int, int, str, re.Match]] = []
    for term, rx in rxs.items():
        for i, m_text in enumerate(masked):
            m = rx.search(m_text)
            if m:
                found.append((i, m.start(), term, m))
                break
    out: list[dict] = []
    for i, _pos, term, m in sorted(found, key=lambda x: (x[0], x[1], x[2])):
        where, kind, text = units[i]
        if source[term].startswith("table") and kind != "table":
            continue  # 표 머리·첫 열 낱말이 표보다 앞 글에 이미 나왔다
        shown = squash(m.group(0)).replace(" ", "") if term == "\x00area" else term
        glossed = _glossed(text, m.start(), m.end())
        src = source[term]
        if term in late and src in ("paren", "late_gloss"):
            if glossed:
                if src == "late_gloss":
                    continue   # 처음 자리에서 풀린 한글 낱말 — 후보 아님
            else:
                src = "late_gloss"
        surface = sorted({_surface_form(x.group(0)) for mt in masked for x in rxs[term].finditer(mt)})
        out.append({"card_id": card_id, "term": shown, "source": src, "first_where": where,
                    "glossed_at_first": glossed, "surface": surface})
    return out


def _surface_form(match: str) -> str:
    """후보가 원고에 실제로 나온 글자(Task 8e) — 비교 기호 뒤 수치는 뗀다(`p=0.03`→`p=`, `F(2`→`F(`)."""
    s = re.sub(r"\s+", "", match)
    return re.sub(r"([<=>≤≥(])[\d.,]*$", r"\1", s)


# ---------------------------------------------------------------- 여러 낱말 후보

_TOK = re.compile(r"[가-힣A-Za-z][가-힣A-Za-z0-9]*(?:-[가-힣A-Za-z0-9]+)*")
# 낱말 끝 조사 — 긴 것부터. 떼고 남은 말이 두 글자 이상일 때만 뗀다
_JOSA = sorted(("은", "는", "이", "가", "을", "를", "의", "에", "로", "와", "과", "도", "만", "으로", "에서", "에게",
                "까지", "부터", "보다", "처럼", "마다", "에는", "에도", "으로는", "에서는", "에서도", "이라는", "라는",
                "이나", "와는", "과는", "로는"), key=len, reverse=True)


def _stem(tok: str) -> str:
    if re.search(r"[가-힣]$", tok):
        for j in _JOSA:
            if tok.endswith(j) and len(tok) - len(j) >= 2:
                return tok[: -len(j)]
    return tok


def _vkey(s: str) -> str:
    return re.sub(r"[\s\-]", "", s)


# 창에서 빼는 꼴(Task 8c 리뷰) — 의존명사 한 음절이 든 창, 서술 어미로 끝나는 창(「일이다」·「일이 다」)
_BOUND_NOUNS = frozenset(("수", "번", "것", "때", "등", "데", "줄", "뿐", "바", "채", "듯", "만큼", "적"))
_PRED_ENDS = ("다", "며", "는", "하고", "되고", "이고", "하면", "되면", "하여", "해서", "하게", "되어")


def _surfaces(text: str) -> list[str]:
    """빈칸 하나로 이어진 낱말 1~3개 창의 표면형(마지막 낱말은 조사를 뗀 꼴). 의존명사 한 음절이 든 창과
    서술 어미로 끝나는 창은 뺀다 — 띄어쓰기 묶음이 문장 끝 꼴로 차지 않게."""
    toks = list(_TOK.finditer(text))
    out: list[str] = []
    for i in range(len(toks)):
        for n in (1, 2, 3):
            seq = toks[i:i + n]
            if len(seq) < n:
                break
            if n > 1 and any(not re.fullmatch(r"[ \t]", text[a.end():b.start()])
                             for a, b in pairwise(seq)):
                break
            words = [t.group(0) for t in seq]
            last = _stem(words[-1])
            if any(w in _BOUND_NOUNS or _stem(w) in _BOUND_NOUNS for w in words) or last.endswith(_PRED_ENDS):
                continue
            out.append(" ".join([*words[:-1], last]))
    return out


def variant_candidates(cards: dict[str, dict], standards=(), only: set[str] | None = None) -> list[dict]:
    """문서 전체의 여러 낱말 후보 `{group, why}` — `only`가 있으면 그 카드 글에 낱말이 나오는 묶음만.

    띄어쓰기·붙임표 묶음은 원고 글에 나온 꼴만 센다 — 절 제목 칸(`sections.*.title`, 틀에서 온 이름)에만 나온 꼴은
    빼서, 틀 제목의 붙여 쓴 꼴이 본문 띄어쓰기의 짝으로 묶이지 않게 한다(Task 8d)."""
    surf: dict[str, list[str]] = {}
    by_y: dict[str, list[str]] = {}
    by_x: dict[str, list[str]] = {}
    in_prose: set[str] = set()   # 절 제목 틀 밖(원고 글)에 나온 꼴 — 틀 제목에만 나온 꼴은 묶음에서 뺀다(Task 8d)
    for cid in cards:
        for where, _k, text in reading_units(cards[cid]):
            m_text = _mask(text)
            for s in _surfaces(m_text):
                k = _vkey(s)
                if len(k) >= 2 and s not in surf.setdefault(k, []):
                    surf[k].append(s)
                if not where.endswith(" 제목"):
                    in_prose.add(s)
            for m in _PAREN.finditer(m_text):
                x = m.group(1)
                y = _gloss_y(x, m.group(2))
                if not y or not _x_ok(x) or _vkey(x) == _vkey(y):
                    continue
                if x not in by_y.setdefault(y, []):
                    by_y[y].append(x)
                if y not in by_x.setdefault(x, []):
                    by_x[x].append(y)
    groups: list[dict] = []
    std = {_vkey(w): w for w in (str(s).strip() for s in standards) if w}
    for k, all_forms in surf.items():
        forms = [f for f in all_forms if f in in_prose]
        w = std.get(k)
        if w is not None and [f for f in forms if f != w]:
            groups.append({"group": [w, *[f for f in forms if f != w]],
                           "why": f"표준 낱말 「{w}」과 띄어쓰기·붙임표만 다른 꼴"})
        elif len(forms) >= 2:
            groups.append({"group": list(forms), "why": "띄어쓰기·붙임표만 다른 꼴"})
    for y, xs in by_y.items():
        if len({_vkey(x) for x in xs}) >= 2:
            groups.append({"group": list(xs), "why": f"같은 괄호 풀이 「{y}」를 단 다른 낱말"})
    for x, ys in by_x.items():
        if len({_vkey(y) for y in ys}) >= 2:
            groups.append({"group": [x, *ys], "why": f"같은 낱말 「{x}」에 다른 괄호 풀이"})
    seen: set[frozenset] = set()
    out: list[dict] = []
    texts = None
    if only is not None:
        from techdoc_core.edit.preserve import card_text

        texts = [squash(card_text(cards[c])) for c in cards if c in only]
    for g in groups:
        key = frozenset(g["group"])
        if key in seen:
            continue
        seen.add(key)
        if texts is not None and not any(w in t for w in g["group"] for t in texts):
            continue
        out.append(g)
    return out


# ---------------------------------------------------------------- 도표 겹침 후보

_CAPTION_NO = re.compile(r"(?:그림|표|차트|사진|다이어그램)\s*[\dA-Za-z][0-9A-Za-z.\-]*[0-9A-Za-z]")
_MERMAID_LABEL = re.compile(r"\[([^\]\n]+)\]|\(([^()\n]+)\)|\{([^{}\n]+)\}")


def _card_tables(card: dict) -> list[tuple[str, set[str], set[str]]]:
    """카드 도표마다 (이름, 칸 값 집합, 행 머리 낱말 집합) — 캡션 정의줄이 붙은 본문 표와 `diagrams` 마디 이름."""
    out: list[tuple[str, set[str], set[str]]] = []
    for _key, _t, body in sections_of(card):
        chunks = _split_tables(body)
        for j, (kind, chunk) in enumerate(chunks):
            if kind != "table":
                continue
            label = ""
            if j > 0:
                lines = [ln for ln in chunks[j - 1][1].split("\n") if ln.strip()]
                m = _CAPTION_DEF.match(lines[-1]) if lines else None
                if m:
                    label = f"{m.group(1)} {m.group(2)}"
            if not label and j + 1 < len(chunks):
                lines = [ln for ln in chunks[j + 1][1].split("\n") if ln.strip()]
                m = _CAPTION_DEF.match(lines[0]) if lines else None
                if m:
                    label = f"{m.group(1)} {m.group(2)}"
            if not label:
                continue
            rows = _table_rows(chunk)
            vals: set[str] = set()
            words: set[str] = set()
            for r in rows[1:]:
                for c in r:
                    vals |= bare_values(c)
                if r and _cell_word(r[0]):
                    words.add(_cell_word(r[0]))
            out.append((label, vals, words))
    for i, it in enumerate(card.get("diagrams") or []):
        if not isinstance(it, dict):
            continue
        cap = str(it.get("caption") or "")
        m = _CAPTION_NO.search(cap)
        label = squash(m.group(0)) if m else f"diagrams[{i}]"
        vals, words = set(), set()
        for mm in _MERMAID_LABEL.finditer(str(it.get("mermaid") or "")):
            lab = next(g for g in mm.groups() if g is not None).strip("\"' ")
            vals |= bare_values(lab)
            if _cell_word(lab):
                words.add(_cell_word(lab))
        out.append((label, vals, words))
    return out


def figure_overlaps(card_id: str, card: dict) -> list[dict]:
    """도표 칸의 수치·행 머리 낱말이 본문 문장(캡션·표 줄 밖)에 둘 이상 다시 나오는 문장 `{card_id, figure, sentence}`."""
    tables = _card_tables(card)
    if not tables:
        return []
    out: list[dict] = []
    for _key, _t, body in sections_of(card):
        for kind, chunk in _split_tables(body):
            if kind != "text":
                continue
            prose = "\n".join(ln for ln in chunk.split("\n") if not _CAPTION_DEF.match(ln))
            for a, b in _sentences(prose):
                sent = squash(prose[a:b])
                if not sent:
                    continue
                vals = bare_values(sent)
                for label, tvals, twords in tables:
                    hits = len(vals & tvals) + sum(1 for w in twords if w in sent)
                    if hits >= 2:
                        out.append({"card_id": card_id, "figure": label, "sentence": sent})
    return out


# ---------------------------------------------------------------- 묶기

def ledger_book(out_dir: Path):
    """용어 대장(`TermBook`) 또는 None — V93·V109가 읽는 그 정본(`qc.adapters._load_terms`: 층 대장 terms.yaml +
    기획서 8절 용어표 + 독자 용어 목록)을 그대로 읽는다(Task 8d). `--doc` 폴더를 출력 폴더로, 그 부모를 프로젝트
    뿌리로 본다. 대장을 못 읽으면(오류) None — 편집 검토는 옛 흐름으로 간다."""
    from techdoc_core.qc.adapters import _load_terms
    from techdoc_core.qc.adapters_plan import load_plan
    from techdoc_core.qc.config import ConfigError, _default_paths, default_config, load_config

    out = Path(out_dir)
    root = out.parent
    try:
        cfg = load_config(root)
    except ConfigError:
        cfg = default_config(root)
    cfg.paths = _default_paths(root, out)
    plan, _err = load_plan(out)
    book, _rules, errors, _notes = _load_terms(cfg, plan)
    return None if errors else book


def _standard_words(out_dir: Path) -> list[str]:
    """표준 낱말 — 용어 대장(`ledger_book`)의 표준 용어(읽지 못하면 빈 목록)."""
    book = ledger_book(out_dir)
    return list(book.terms) if book is not None else []


def build_candidates(out_dir: Path, round_no: int, cards: dict[str, dict]) -> dict:
    """회차 후보 묶음 — 대상 카드는 `coverage_targets`와 같다(1회차 전부, 2회차 직전 handoff 대상).

    여러 낱말은 문서 전체 카드에서 뽑되, 2회차부터는 대상 카드 글에 낱말이 나오는 묶음만 싣는다."""
    from techdoc_core.edit.review_file import coverage_targets

    targets = coverage_targets(out_dir, round_no, cards)
    return {
        "round": round_no,
        "targets": targets,
        "terms": [t for cid in targets for t in term_candidates(cid, cards[cid])],
        "variants": variant_candidates(cards, _standard_words(out_dir),
                                       only=set(targets) if round_no >= 2 else None),
        "figure_overlaps": [o for cid in targets for o in figure_overlaps(cid, cards[cid])],
    }


def write_candidates(out_dir: Path, round_no: int, cards: dict[str, dict]) -> tuple[Path, dict]:
    data = build_candidates(out_dir, round_no, cards)
    path = candidates_path(out_dir, round_no)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path, data
