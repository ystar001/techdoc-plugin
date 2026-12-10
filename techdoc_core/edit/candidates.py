"""편집 검토 후보 추출 (v1.14 Task 8c) — 검토자가 「눈에 띈 것만」 적지 않게, 판정할 후보를 결정론으로 뽑는다.

`<out>/edit/candidates_r<N>.json`의 세 목록:

- `terms` — 카드마다 독자가 읽는 차례(제목 → 핵심요약 → 절 제목·본문, 표·캡션은 놓인 자리대로)로 훑어 처음
  나온 라틴 문자 약어·낱말, 숫자 뒤 라틴 단위(`kPa`·`m3`)·면적 단위(`10a`)·통계 기호(`R²`·`p 값`·`F`), 본문보다
  표에 먼저 나온 표 머리·첫 열 낱말, 괄호 풀이 꼴 `X(Y)`의 X. 첫 자리에 풀이가 붙었는지(`glossed_at_first`)를 단다.
  한글 전문어(한자어)는 결정론으로 못 잡아 넣지 않는다 — 지시문이 맡는다.
- `variants` — 문서 전체에서 띄어쓰기·붙임표만 다른 꼴, 같은 괄호 풀이를 단 다른 낱말·같은 낱말의 다른 풀이,
  표준 낱말(기획서 용어표·독자 용어 목록)과 띄어쓰기·붙임표만 다른 꼴.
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


def reading_units(card: dict) -> list[tuple[str, str, str]]:
    """카드 글을 독자가 읽는 차례로 `[(자리, 종류 text|table|caption, 글)]`.

    제목 → 카드 수준 칸(핵심요약은 카드 맨 위 상자라 본문보다 앞) → 절마다 제목·본문(표 조각은 놓인 자리대로)
    → `figures`·`diagrams` 캡션 → 그 밖의 독자 칸(맺음·서식 블록·표 칸·메타)."""
    out: list[tuple[str, str, str]] = []
    title = str(card.get("title") or "")
    if title.strip():
        out.append(("제목", "text", title))
    for key, _t, body in card_level_fields(card):
        out.append((_LEVEL_NAMES.get(key, key), "text", body))
    for key, title, body in sections_of(card):
        if title.strip():
            out.append((f"{key} 제목", "text", title))
        for kind, chunk in _split_tables(body):
            out.append((f"{key} 표" if kind == "table" else key, kind, chunk))
    for key in ("figures", "diagrams"):
        for i, it in enumerate(card.get(key) or []):
            if isinstance(it, dict) and str(it.get("caption") or "").strip():
                out.append((f"{key}[{i}] 캡션", "caption", str(it["caption"])))
    for key in ("conclusion", "formal_blocks", "tables", "meta", "split_summary"):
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
_NUM_UNIT = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?\s?([A-Za-z]+[0-9²³]?)(?![A-Za-z0-9])")
_AREA = re.compile(r"(?<![\w.])\d+\s?a(?![A-Za-z0-9])")
_STATS = (
    ("R²", re.compile(r"(?<![A-Za-z])R(?:²|\^2)")),
    ("p 값", re.compile(r"(?<![A-Za-z])p\s?(?:값|-?value|[<=>≤≥]\s?0?\.\d)")),
    ("F", re.compile(r"(?<![A-Za-z])F\s?(?:값|[=(]\s?\d)")),
)
# 괄호 풀이 꼴 X(Y) — X는 괄호 바로 앞 낱말 하나, Y는 숫자·REF·도표 번호가 아닌 말
_PAREN = re.compile(r"([가-힣A-Za-z][가-힣A-Za-z0-9]*)\s?\(([^()\n]{2,60})\)")
_AFTER_PAREN = re.compile(r"^(?:\*\*|__)?\s?\((?!\s*(?:REF|그림|표|\d))[^()\n]{2,}\)")
_BEFORE_PAREN = re.compile(r"[가-힣A-Za-z][^()\n]{1,60}\(\s*$")
_DEF = re.compile(r"^(?:\*\*|__)?(?:이란|란|(?:이)?라(?:\s?함은|고\s?(?:한다|부른다|하는|부르는))"
                  r"|(?:은|는)\s[^.!?\n]{2,120}?\s?(?:말한다|뜻한다|가리킨다|일컫는다|이른다)"
                  r"|\s*[—–:]\s)")  # noqa: RUF001 — 줄표(em·en)·쌍점


def _gloss_y(y: str) -> str:
    """괄호 속 글이 풀이로 쓰일 꼴이면 접은 글, 아니면 빈 글(숫자·REF·도표 번호·「예」 덧말)."""
    y = squash(y)
    if re.search(r"\d", y) or re.match(r"(?:REF|그림|표|예|주|참고)\b", y) or not re.search(r"[가-힣A-Za-z]", y):
        return ""
    return y


def _glossed(text: str, a: int, b: int) -> bool:
    """`text[a:b]`의 낱말이 그 자리에서 풀렸는가 — 뒤 괄호 풀이, 「풀이(낱말)」, 「~(이)란」·정의 문장·줄표."""
    before, after = text[:a], text[b:]
    if _AFTER_PAREN.match(after) or _DEF.match(after):
        return True
    return bool(_BEFORE_PAREN.search(before.rstrip("*_")) and re.match(r"\s*(?:\*\*|__)?\s*[),]", after))


def _word_rx(word: str) -> re.Pattern:
    if re.fullmatch(r"[A-Za-z0-9]+", word):
        return re.compile(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z0-9])")
    return re.compile(rf"(?<![가-힣A-Za-z0-9]){re.escape(word)}")


def term_candidates(card_id: str, card: dict) -> list[dict]:
    """카드 하나의 용어 후보 `{card_id, term, first_where, glossed_at_first}` — 읽는 차례의 첫 자리 차례로."""
    units = reading_units(card)
    masked = [_mask(t) for _w, _k, t in units]
    rxs: dict[str, re.Pattern] = {}
    table_only: set[str] = set()   # 표 머리·첫 열 규칙으로만 들어온 낱말 — 첫 자리가 표일 때만 후보
    other: set[str] = set()

    def add(term: str, rx: re.Pattern, *, table: bool = False) -> None:
        rxs.setdefault(term, rx)
        (table_only if table else other).add(term)

    for (_w, kind, _t), m_text in zip(units, masked, strict=True):
        for m in _LATIN.finditer(m_text):
            tok = m.group(0)
            if sum(c.isalpha() for c in tok) >= 2:
                add(tok, _word_rx(tok))
        for m in _NUM_UNIT.finditer(m_text):
            unit = m.group(1)
            if re.search(r"[0-9²³]$", unit) and len(unit) >= 2:
                add(unit, re.compile(rf"(?<![A-Za-z]){re.escape(unit)}(?![A-Za-z0-9])"))
        if _AREA.search(m_text):
            add("\x00area", _AREA)
        for name, rx in _STATS:
            if rx.search(m_text):
                add(name, rx)
        for m in _PAREN.finditer(m_text):
            if _gloss_y(m.group(2)) and m.group(1) not in ("표", "그림"):
                add(m.group(1), _word_rx(m.group(1)))
        if kind == "table":
            rows = _table_rows(m_text)
            cells = (rows[0] if rows else []) + [r[0] for r in rows[1:] if r]
            for c in cells:
                w = _cell_word(c)
                if w:
                    add(w, _word_rx(w), table=True)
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
        if term not in other and kind != "table":
            continue  # 표 머리 낱말이 표보다 앞 글에 이미 나왔다
        shown = squash(m.group(0)).replace(" ", "") if term == "\x00area" else term
        out.append({"card_id": card_id, "term": shown, "first_where": where,
                    "glossed_at_first": _glossed(text, m.start(), m.end())})
    return out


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


def _surfaces(text: str) -> list[str]:
    """빈칸 하나로 이어진 낱말 1~3개 창의 표면형(마지막 낱말은 조사를 뗀 꼴)."""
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
            out.append(" ".join([*words[:-1], _stem(words[-1])]))
    return out


def variant_candidates(cards: dict[str, dict], standards=(), only: set[str] | None = None) -> list[dict]:
    """문서 전체의 여러 낱말 후보 `{group, why}` — `only`가 있으면 그 카드 글에 낱말이 나오는 묶음만."""
    surf: dict[str, list[str]] = {}
    by_y: dict[str, list[str]] = {}
    by_x: dict[str, list[str]] = {}
    for cid in cards:
        for _w, _k, text in reading_units(cards[cid]):
            m_text = _mask(text)
            for s in _surfaces(m_text):
                k = _vkey(s)
                if len(k) >= 2 and s not in surf.setdefault(k, []):
                    surf[k].append(s)
            for m in _PAREN.finditer(m_text):
                x, y = m.group(1), _gloss_y(m.group(2))
                if not y or x in ("표", "그림") or _vkey(x) == _vkey(y):
                    continue
                if x not in by_y.setdefault(y, []):
                    by_y[y].append(x)
                if y not in by_x.setdefault(x, []):
                    by_x[x].append(y)
    groups: list[dict] = []
    std = {_vkey(w): w for w in (str(s).strip() for s in standards) if w}
    for k, forms in surf.items():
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

def _standard_words(out_dir: Path) -> list[str]:
    """표준 낱말 — 기획서 8절 용어표의 용어와 독자 용어 목록의 `term`(읽지 못하면 빈 목록)."""
    words: list[str] = []
    try:
        from techdoc_core.qc.adapters_plan import load_plan

        plan, _err = load_plan(out_dir)
        for row in getattr(getattr(plan, "style", None), "terms", None) or []:
            t = str(getattr(row, "term", "") or "").strip()
            if t:
                words.append(t)
    except Exception:  # 기획서를 못 읽어도 후보 추출은 막지 않는다
        pass
    from techdoc_core.edit.reader_terms import load_reader_terms

    rows, _notes = load_reader_terms(out_dir)
    words += [r.term for r in rows if r.term not in words]
    return words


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
