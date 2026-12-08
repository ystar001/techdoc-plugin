"""저자-연도 인용·참고문헌 (APA 7판) — 렌더 때만 바꾼다 (v1.12-c1, F89 부분 대응·F80②, 설계 D5.2).

원고 표기와 독자 표기를 층으로 가른다.

- **원고 표기**: `[REF-xxx]`를 마침표 바로 앞에 둔다. 카드·KeyRef·IR md·게이트가 이 꼴을 읽으므로
  원고와 IR은 바꾸지 않는다.
- **독자 표기**: 렌더러가 `(지은이, 연도)` 링크로 바꾸고 REF 번호는 숨긴다. 참고문헌 쪽은 쓰인 문헌만
  APA 순서로 싣고, 항목 끝 `[REF-xxx]` 꼬리표를 찍지 않는다(F89 — 꼬리표 두 번 찍기 제거).

markdown 변환 **전에** 인용을 자리표시로 바꾸고(`protect_refs`) 변환 뒤에 되살린다(`restore_refs`).
그래서 `[REF-852](16.5절)`이 인라인 링크 문법으로 삼켜지지 않는다(F80②).

바꾸는 꼴 (author_year)::

    [REF-001]                → (Kim, 2020)
    [REF-001][REF-012]       → (Kim, 2020; Lee, 2021)       APA 순서(영문 → 한글, 지은이 순)
    [REF-009][REF-010]       → (Smith, 2022a, 2022b)         같은 지은이는 연도만 잇는다
    [REF-205~208]            → (Adams, 2015; …; Davis, 2015) 범위는 펼친다
    [REF-136·144]            → (Brown, 2017; Green, 2016)    줄여 쓴 목록
    (REF-001)                → (Kim, 2020)                   맨 번호가 괄호를 다 차지할 때
    REF-006은                → 농촌진흥청(2021)은            서술형 — 뒤 조사는 이름 끝 받침에 맞춘다
    REF-013(2025): …         → Hagn(2025): …                 번호 바로 뒤 괄호는 출처 설명

건드리지 않는 곳: 코드 펜스(```·~~~, mermaid 포함)·인라인 `코드`. 목록에 없는 번호는 지어내지 않고
원고 표기 그대로 두고(`missing`에 기록) 렌더 앞 서지 게이트(v1.12-c2)가 잡는다.

지은이: `authors`(사람) → 없거나 자리표시면 `institution`(단체 지은이 — qc V68과 같은 설정
`extra.citation.group_author_fields`, `[]`면 끔) → 그것도 없으면 제목 앞부분. 연도가 없으면 `n.d.`
(한글 지은이는 `연도 미상`). 「et al.」 꼴이 겹치는 다른 지은이 목록은 이름을 더 적고(APA 8.18),
같은 표기·같은 해는 참고문헌 정렬 순서(제목 순)로 a·b. 시리즈 `apa_cite.Citer`에서 옮겼다.

설정 `render.citation: author_year | ref_number`(기본 author_year). ref_number는 옛 번호 꼴을
그대로 보여 주되 링크·앵커 규칙(`#ref-<번호>`)과 F80 보호는 같다.

LLM 0회·결정론적 — 입력 목록 순서와 무관하게 같은 표기를 낸다.
"""
from __future__ import annotations

import html as _html
import json
import re
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path

from markdown.extensions.toc import slugify

CITATION_STYLES = ("author_year", "ref_number")
DEFAULT_CITATION = "author_year"
REFERENCES_PAGE = "references.html"

_HANGUL = re.compile(r"[가-힣]")
# 머리글자만 있는 조각 — 성과 이름이 따로 들어온 목록(「Doğan」「Y.L.」)에서 머리글자 조각은 뺀다
_INITIALS = re.compile(r"^(?:[A-ZÀ-ÖØ-Þ][a-zà-ÿ]{0,2}\.\s*-?\s*)+$")
# 쉼표 없는 「이름 성」 꼴을 성으로 줄이지 않을 단체 이름
_ORG = re.compile(
    r"\b(?:Commission|Bank|Extension|Organi[sz]ation|Institute|University|Council|Agency|Service|"
    r"Ministry|Department|Association|Team|Group|Foundation|Cent(?:er|re)|Office|Government|"
    r"Program(?:me)?|Board|Committee|Consortium|Network|Initiative|Union|Society|Laboratory|"
    r"Corporation|Corp|Inc|Ltd|LLC|GmbH|Company|Industries|Instruments|Systems|Technolog(?:y|ies)|"
    r"Solutions|Labs?|Holdings|Partners|Press|Research)\b|[A-Z]{2,}")
# 지은이 자리표시 — 이것뿐이면 단체 지은이 또는 제목을 쓴다
_PLACEHOLDER = re.compile(
    r"^(?:|et al\.?|authors?|various|unknown|anonymous|n/?a|미상|저자 ?미상|연구진|저자진|게재 저자|"
    r"연구팀|개발팀|저자팀|공저자|다수|다수 공저|복수 ?저자|여러 ?저자|\(.*\)|「.*」 ?저자|[-—?])$", re.I)
_SKIP_AUTHOR = {"…", "...", "et al.", "외", "& 다수"}
# 연도 미상 — KeyRef `year: null`(v1.13 k9, 검증 V-87)은 빈 글로 와서 여기 걸린다
_NO_YEAR = {"", "0", "n.d.", "nd", "none", "null", "unknown", "미상", "연도 없음", "연도 미상", "연도미상"}
# 단체 지은이 칸 기본값 — qc V68(`gates/citation.GROUP_AUTHOR_FIELDS`)과 같다
GROUP_AUTHOR_FIELDS = ("institution",)

# ── 원고 인용 문법 ────────────────────────────────────────────────
# 항목 하나: REF-205 · REF-205~208(범위) · REF-136·144(줄여 쓴 목록 — 뒤 번호에 REF-가 없다)
_ITEM = (r"REF-\d{3,}(?:[ \t]*[~∼][ \t]*(?:REF-)?\d{3,}"  # noqa: RUF001
         r"|(?:·\d{3,4}(?![\dA-Za-z]))+)?")
_SEP = r"[ \t]*[,;·][ \t]*"
_BRACKET_ONE = rf"\[{_ITEM}(?:{_SEP}{_ITEM})*\]"
_BRACKET_RUN = rf"{_BRACKET_ONE}(?:[ \t]*[,;·]?[ \t]*{_BRACKET_ONE})*"
# 맨 번호 — 속성값(data-ref="…", #REF-…)·다른 문서 번호(「편:REF-162」)·낱말 속은 뺀다.
# 경계는 ASCII로만 본다 — \w는 한글도 받아 「REF-109는」 같은 서술형을 놓친다
# 대괄호 바로 안·뒤도 받는다 — 링크 글자 `[보기 REF-012](url)` 속 번호(리뷰 1차). `[REF-001]`
# 꼴은 앞선 대괄호 갈래(br)가 먼저 잡는다.
_BARE_RUN = rf"(?<![A-Za-z0-9_#=\"'/:\-]){_ITEM}(?:{_SEP}{_ITEM})*(?![A-Za-z0-9_])"
_PAREN = r"\((?:[^()\n]|\([^()\n]*\))*\)"
# 괄호 안 맨 번호 뒤 쪽 위치 — `(REF-001, p. 3)` → `(Kim, 2020, p. 3)` (APA 8.13)
_LOCATOR = re.compile(r"[ \t]*,(?:[^()\n]|\([^()\n]*\))*\)")  # 설명 속 괄호 한 겹까지(c7 P8)
MISSING_MARK = "[출처 미확인]"  # 참고문헌 목록에 없는 번호 — 번호 대신 보이는 표지(F89 리뷰 1차)
_MISSING_HTML = f'<span class="cite-missing">{MISSING_MARK}</span>'
# markdown이 만든 코드·링크 안의 자리표시 — 코드는 원고 글자 그대로, 링크 글자는 링크 없는 표기
_CODE_CTX = re.compile(r"<pre\b[^>]*>.*?</pre>|<code\b[^>]*>.*?</code>", re.S)
_LINK_CTX = re.compile(r"<a\b[^>]*>.*?</a>", re.S)
_CITE_RE = re.compile(rf"(?P<br>{_BRACKET_RUN})|(?P<bare>{_BARE_RUN})(?P<par>{_PAREN})?")
_ITEM_RE = re.compile(
    r"REF-(\d{3,})(?:[ \t]*[~∼][ \t]*(?:REF-)?(\d{3,})|((?:·\d{3,4})+))?")  # noqa: RUF001
_MAX_RANGE = 500  # 오타(REF-001~999)로 수백 건이 생기지 않게 — 그 이상이면 양 끝만 (IR과 같은 규칙)

# 코드 펜스(``` 또는 ~~~, 여는 수 이상으로 닫음)·인라인 코드 — 인용으로 보지 않는다
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[`~]*[ \t]*$", re.M | re.S)
_INLINE_CODE = re.compile(r"`[^`\n]+`")

# 서술형 인용 바로 뒤 조사 (뒤에 한글이 이어지면 조사가 아니라 낱말)
_PARTICLE = re.compile(r"(으로|은|는|이|가|을|를|과|와|로)(?![가-힣])")
_PAIRS = {"은": ("은", "는"), "는": ("은", "는"), "이": ("이", "가"), "가": ("이", "가"),
          "을": ("을", "를"), "를": ("을", "를"), "과": ("과", "와"), "와": ("과", "와"),
          "으로": ("으로", "로"), "로": ("으로", "로")}

_TEXT = "\x00text"  # 링크도 이스케이프도 없는 평문 표기 (내부 표지 — 주소로 쓰이지 않음)
_TOKEN = "CITETOK{}CITEEND"
_TOKEN_RE = re.compile(r"CITETOK(\d+)CITEEND")
_TOKEN_SLUG_RE = re.compile(r"citetok(\d+)citeend")
_LEGACY_REF = re.compile(r"(?<![\w#=\"/-])(\[)?REF-(\d{3,})(\])?")


def _esc(s: str) -> str:
    return _html.escape(s or "", quote=False)


def _attr(s: str) -> str:
    return _html.escape(s or "", quote=True)


def _is_ko(s: str) -> bool:
    return bool(_HANGUL.search(s or ""))


def anchor(rid: str) -> str:
    """참고문헌 쪽 앵커 — `REF-012` → `ref-012` (보이는 글이 아니다)."""
    return rid.lower()


def _particle(name: str, p: str) -> str:
    """지은이 이름 끝 글자의 받침으로 조사를 고른다. 이름 끝이 한글이 아니면 원고 그대로."""
    last = name.rstrip()[-1:] if name else ""
    c = ord(last) - 0xAC00 if last else -1
    if not 0 <= c < 11172:
        return p
    jong = c % 28
    with_j, without = _PAIRS[p]
    if p in ("으로", "로"):
        return without if jong in (0, 8) else with_j  # ㄹ 받침은 「로」
    return with_j if jong else without


def _persons(ref: dict) -> list[str]:
    raw = [str(a).strip() for a in (ref.get("authors") or []) if str(a).strip()]
    raw = [a for a in raw if a not in _SKIP_AUTHOR]
    if any(_INITIALS.match(a) for a in raw) and not all(_INITIALS.match(a) for a in raw):
        raw = [a for a in raw if not _INITIALS.match(a)]
    if raw and _PLACEHOLDER.match(raw[0]):
        return []
    return raw


_DOMAIN = re.compile(r"\.(?:com|org|net|io|gov|edu|co|kr|ai)\b", re.I)


def _named_in(name: str, ref: dict | None, fields) -> bool:
    """같은 자료의 기관(·단체 지은이 칸) 글이 이 이름으로 시작하는가 — 「Rain Bird」 ↔ 「Rain Bird Corporation」."""
    if not ref:
        return False
    n = name.casefold()
    for f in ("institution", *fields):  # 출처(source) 칸은 사람 이름도 들어 있어 보지 않는다
        v = re.sub(r"\s+", " ", str(ref.get(f) or "")).strip().casefold()
        if v.startswith(n) and (len(v) == len(n) or not v[len(n)].isalnum()):
            return True
    return False


def _surname(name: str, multi: bool, ref: dict | None = None, fields=()) -> str:
    """본문 인용의 지은이 요소. 「성, 이름」이면 성. 쉼표 없는 이름은 **사람 이름 꼴이 확실할 때만**
    (여러 지은이·영문 2~3어·단체 낱말·도메인 꼴 아님·같은 자료의 기관·출처 칸 이름 아님) 끝 낱말로 줄인다.
    그 밖은 이름 전체 — 본문 첫 요소가 참고문헌 항목 첫 요소와 같아야 찾을 수 있다(APA 8.11·9.44, c7 리뷰 3)."""
    if "," in name:
        return name.split(",")[0].strip()
    if _is_ko(name) or not multi:
        return name
    words = name.split()
    if (2 <= len(words) <= 3 and not _ORG.search(name) and not _DOMAIN.search(name)
            and not _named_in(name, ref, fields)
            and re.fullmatch(r"[A-ZÀ-Þ][\w'’.\-]+(?:\s+[A-Za-zÀ-ÿ][\w'’.\-]*)+", name)):  # noqa: RUF001
        return words[-1]  # 「Ji-Hoon Kim」 → Kim
    return name


def _short_title(title: str) -> str:
    """지은이 없는 자료의 본문 인용 — 제목 앞부분(APA 8.14). 참고문헌 항목은 제목 전체."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if _is_ko(t):
        t = re.split(r"\s[—–-]\s|[:：(]", t)[0].strip()  # noqa: RUF001
        t = t if len(t) <= 20 else t[:20].rstrip() + "…"
    else:
        w = re.split(r"\s[—–-]\s|[:(]", t)[0].split()  # noqa: RUF001
        t = " ".join(w[:4]).rstrip(",.;") + ("…" if len(w) > 4 else "")
    return f"“{t}”"


def _format_authors(authors: list[str]) -> str:
    """참고문헌 항목의 지은이 줄 (APA 7: 20명까지 모두, 마지막 앞 `&`)."""
    if not authors:
        return ""
    if len(authors) == 1:
        return authors[0]
    if len(authors) == 2:
        return f"{authors[0]}, & {authors[1]}"
    if len(authors) <= 20:
        return ", ".join(authors[:-1]) + f", & {authors[-1]}"
    return ", ".join(authors[:19]) + f", … {authors[-1]}"


_ELLIPSIS = ("…", "...")


def _entry_authors(ref: dict) -> str:
    """참고문헌 항목의 지은이 줄 — 원자료 목록에 줄임표가 있으면 그 꼴(`19명, … 마지막`)을 지킨다
    (APA 9.8, v1.12-c7 P3). 줄임표를 버리고 `& 마지막`으로 이으면 지은이가 다 적힌 것처럼 보인다."""
    raw = [str(a).strip() for a in (ref.get("authors") or []) if str(a).strip()]
    idx = next((i for i, a in enumerate(raw) if a in _ELLIPSIS), None)
    if idx is None:
        return _format_authors(_persons(ref))
    before = _persons({"authors": raw[:idx]})
    after = _persons({"authors": raw[idx + 1:]})
    if not before:
        return _format_authors(_persons(ref))
    line = ", ".join(before) + f", {raw[idx]}"
    return line + (" " + ", ".join(after) if after else "")


def _shown_key(name: str) -> str:
    """참고문헌 정렬 글자 — 항목에 **보이는** 첫 지은이의 첫 쉼표 앞, 문장 부호를 빼고 대소문자 무시
    (v1.12-c7 P2). 「Kim, C.」 → kim · 단체 「Rain Bird」 → rain bird(끝 낱말 Bird가 아님, APA 9.44) ·
    뒤집히지 않은 원자료 이름 「Jihoon Kim」 → jihoon kim(독자가 보는 글자 순) · 「LI-COR」 → licor."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", name.split(",")[0])).strip().casefold()


def _end(s: str) -> str:
    s = s.strip()
    return s if s.endswith((".", "?", "!")) else s + "."


def _short_candidates(head: str, n: str) -> list[str]:
    """줄여 쓴 목록의 뒤 번호 하나 → 읽을 수 있는 id 후보 (먼저 맞는 것을 쓴다, v1.12-c7 P9).

    ① 적힌 그대로 — 뒤 번호는 `REF-`만 줄인 것(`REF-2160·605` → 605, 3자리 미만은 0 채움). 둘 다 목록에
       있어 모호하면 이것(원문대로)이다 ② 앞 자리 공유(`REF-2160·170` → 2170, ①이 목록에 없을 때)
    ③ 머리 번호 자릿수로 0 채움(옛 규칙 — `REF-0136·144` → 0144). 자릿수가 머리와 같으면 후보는 하나다.
    """
    width = len(head)
    if len(n) >= width:
        return [f"REF-{n}"]
    cands = [f"REF-{int(n):03d}", f"REF-{head[:width - len(n)]}{n}", f"REF-{int(n):0{width}d}"]
    return list(dict.fromkeys(cands))


def _expand_item(text: str, known=None) -> list[str]:
    """`REF-205~208`·`REF-136·144`·`REF-001` → id 목록 (범위는 펼치고 자릿수는 머리 번호에 맞춘다).

    known: 참고문헌 id 모음(`in`을 받는 것). 주면 줄여 쓴 목록의 뒤 번호를 후보(`_short_candidates`) 중
    목록에 있는 첫 것으로 읽는다. 없거나 아무 후보도 목록에 없으면 첫 후보(적힌 그대로) — 그 번호가
    `missing`으로 보고된다.
    """
    m = _ITEM_RE.fullmatch(text.strip())
    if not m:
        return []
    head = m.group(1)
    width = len(head)
    ids = [f"REF-{head}"]
    if m.group(2):
        a, b = int(head), int(m.group(2))
        if a < b <= a + _MAX_RANGE:
            ids += [f"REF-{n:0{width}d}" for n in range(a + 1, b + 1)]
        else:
            ids.append(f"REF-{m.group(2)}")
    elif m.group(3):
        amb = getattr(known, "ambiguous", None)
        for n in m.group(3).split("·")[1:]:
            cands = _short_candidates(head, n)
            hits = [c for c in cands if known is not None and c in known]
            ids.append(hits[0] if hits else cands[0])
            if len(hits) > 1 and amb is not None:  # 모호 — 적힌 그대로를 고르되 알린다(c7 리뷰 I2)
                note = f"{text.strip()} → {hits[0]} (다른 후보 {', '.join(hits[1:])})"
                if note not in amb:
                    amb.append(note)
    return ids


class KnownIds(set):
    """참고문헌 id 모음 + 모호한 줄인 번호 기록(`ambiguous`) — qc처럼 `CiteIndex` 없이 읽을 때."""

    def __init__(self, ids=(), ambiguous: list[str] | None = None) -> None:
        super().__init__(ids)
        self.ambiguous = ambiguous if ambiguous is not None else []


def _ids_in(run: str, known=None) -> list[str]:
    out: list[str] = []
    for m in re.finditer(_ITEM, run):
        out += _expand_item(m.group(0), known)
    return list(dict.fromkeys(out))


def _seps_in(run: str) -> list[str]:
    """여러 건 맨 번호 사이의 원고 구분자 그대로(`REF-1 · REF-2` → [" · "], v1.12-c7 P7)."""
    items = list(re.finditer(_ITEM, run))
    return [run[a.end():b.start()] for a, b in pairwise(items)]


def _paren_open_before(s: str, a: int) -> bool:
    """`a` 앞이 같은 줄의 열린 괄호 안의 독립 항목 자리인가 — 괄호 첫머리 `(REF-1)` 또는 구분자 뒤
    `(…; REF-317, …)`·`(14.1, REF-1)`·`(공통 — REF-1, REF-2)` (v1.12-c7 P8). 괄호 안 인용은 괄호형이다
    (APA 8.11 — 괄호 속에 괄호를 겹치지 않는다). 이름표가 붙은 인용(`(EnKF REF-1·틀 REF-2)`)은 서술형 그대로."""
    head = s[s.rfind("\n", 0, a) + 1:a]
    if not re.search(r"[(;,:—–][ \t]*$", head):  # noqa: RUF001
        return False
    depth = 0
    for ch in reversed(head):
        if ch == ")":
            depth += 1
        elif ch == "(":
            if depth == 0:
                return True
            depth -= 1
    return False


# ── 자리표시 ─────────────────────────────────────────────────────
@dataclass
class CiteToken:
    """원고 인용 한 덩이. kind: paren(대괄호) · inner(괄호 안 맨 번호) · label(번호+출처 설명) · narr(서술형)."""

    kind: str
    ids: list[str]
    raw: str
    par: str = ""
    seps: list[str] = field(default_factory=list)
    particle: str = ""


def _scan(s: str, tokens: list[CiteToken], known=None) -> str:
    out: list[str] = []
    last = 0
    for m in _CITE_RE.finditer(s):
        out.append(s[last:m.start()])
        if m.group("br"):
            tok = CiteToken("paren", _ids_in(m.group("br"), known), m.group(0))
        else:
            run, par = m.group("bare"), m.group("par") or ""
            ids = _ids_in(run, known)
            a, b = m.start(), m.start() + len(run)
            # 괄호 안 맨 번호 — 괄호 첫머리 `(REF-1, …)` 또는 다른 글 뒤 `(…; REF-1, …)`(P8)
            # 뒤 글에 다른 인용이 있으면 출처 설명이 아니다 — `(A, REF-1, 그리고 REF-2의 방법)`(c7 리뷰 M2)
            loc = _LOCATOR.match(s, b)
            if (not par and a > 0 and _paren_open_before(s, a)
                    and (s[b:b + 1] == ")" or (loc and "REF-" not in loc.group(0)))):
                tok = CiteToken("inner", ids, run)
            elif par and len(ids) == 1 and "~" not in run and "∼" not in run:  # noqa: RUF001
                tok = CiteToken("label", ids, run + par, par=par)
            else:
                seps = _seps_in(run) if len(ids) > 1 else []
                tok = CiteToken("narr", ids, run + par, par=par, seps=seps)  # raw = 원고 글자 전부
        last = m.end()
        if tok.kind in ("narr", "label") and not (tok.kind == "narr" and tok.par):
            pm = _PARTICLE.match(s, last)
            if pm:
                tok.particle = pm.group(1)
                tok.raw += pm.group(1)
                last = pm.end()
        tokens.append(tok)
        out.append(_TOKEN.format(len(tokens) - 1))
    out.append(s[last:])
    return "".join(out)


def citation_tokens(text: str, known=None) -> list[CiteToken]:
    """한 덩이 글의 원고 인용을 렌더러와 같은 판정으로 — kind(paren·inner·label·narr)·조사 포함 (qc V87 bare_ref가 쓴다)."""
    tokens: list[CiteToken] = []
    _scan(text or "", tokens, known)
    return tokens


def protect_refs(md: str, known=None) -> tuple[str, list[CiteToken]]:
    """markdown 변환 **전에** 인용을 자리표시(`CITETOK<n>CITEEND`)로 바꾼다 (F80②).

    코드 펜스·인라인 코드 안은 그대로 둔다. 돌려준 토큰을 `restore_refs`에 넘긴다.
    known: 참고문헌 id 모음 — 줄여 쓴 목록(`REF-2160·605`)의 뒤 번호를 목록에 맞춰 읽는다(P9).
    """
    tokens: list[CiteToken] = []
    md = md or ""

    def inline(seg: str) -> str:
        out, last = [], 0
        for c in _INLINE_CODE.finditer(seg):
            out.append(_scan(seg[last:c.start()], tokens, known))
            out.append(c.group(0))
            last = c.end()
        out.append(_scan(seg[last:], tokens, known))
        return "".join(out)

    out, last = [], 0
    for f in _FENCE.finditer(md):
        out.append(inline(md[last:f.start()]))
        out.append(f.group(0))
        last = f.end()
    out.append(inline(md[last:]))
    return "".join(out), tokens


def cited_ids(md: str, known=None) -> list[str]:
    """원고 md에 인용된 REF id (등장 순, 중복 없음 — 범위·줄여 쓴 목록은 펼친다).

    known: 참고문헌 id 모음 — 줄여 쓴 목록의 뒤 번호를 렌더와 같은 규칙으로 읽는다(P9).
    ```chart 명세 글(제목·범례·축·각주·caption)의 인용도 센다 — 렌더가 바꾸어 보이므로(c7 리뷰 I1)."""
    _, tokens = protect_refs(md, known)
    ids = [i for t in tokens for i in t.ids]
    for text in chart_texts(md):
        ids += [i for t in protect_refs(text, known)[1] for i in t.ids]
    return list(dict.fromkeys(ids))


def item_pattern() -> str:
    """인용 항목 하나의 정규식 글(`REF-205`·`REF-205~208`·`REF-136·144`) — 다른 모듈이 같은 문법을 쓰게."""
    return _ITEM


def expand_item(text: str, known=None) -> list[str]:
    """인용 항목 하나 → id 목록(범위·줄여 쓴 목록 펼침) — `_expand_item`의 공개 이름."""
    return _expand_item(text, known)


def strip_code(md: str) -> str:
    """코드 펜스·인라인 코드를 뺀 글 — 렌더가 인용으로 읽지 않는 자리."""
    return _INLINE_CODE.sub(" ", _FENCE.sub(" ", md or ""))


_CHART_FENCE = re.compile(r"^[ \t]*(`{3,})[ \t]*chart[ \t]*\n(.*?)\n[ \t]*\1`*[ \t]*$", re.M | re.S)


def chart_texts(md: str) -> list[str]:
    """```chart 펜스 명세 속 글(값·계열 이름 키) 목록 — 렌더(`charts.render_chart_block`)가 인용을 바꾸는
    글과 같다. JSON이 깨졌으면 펜스 본문 전체를 글 하나로."""
    out: list[str] = []

    def walk(v) -> None:
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(k)
                walk(x)

    for m in _CHART_FENCE.finditer(md or ""):
        try:
            walk(json.loads(m.group(2)))
        except ValueError:
            out.append(m.group(2))
    return out


def scan_text(md: str, known=None, ambiguous: list[str] | None = None
              ) -> tuple[list[str], list[str]]:
    """원고 md의 인용 번호 → (수식 밖, 수식 속) 각각 등장 순·중복 없음 (v1.12-c2, 렌더 앞 게이트).

    렌더가 읽는 규칙 그대로 — 코드 펜스·인라인 코드는 빼고, 수식은 웹북 변환과 같은 규칙
    (`protect_math`: `$$…$$`·`$…$`, 통화 `$5`는 수식 아님)으로 가른다. 범위·줄여 쓴 목록은 펼친다.
    ```chart 명세 속 인용은 수식 밖으로 센다(c7 리뷰 I1). ambiguous: 주면 모호한 줄인 번호를 덧붙인다(I2).
    """
    from techdoc_core.renderers.webbook_md2html import protect_math

    if ambiguous is not None and known is not None and not hasattr(known, "ambiguous"):
        known = KnownIds(known, ambiguous)
    charts = [i for text in chart_texts(md or "") for i in cited_ids(text, known)]
    md = _FENCE.sub(" ", md or "")
    masked, store = protect_math(md)
    outside = list(dict.fromkeys(cited_ids(masked, known) + charts))
    inside = cited_ids("\n".join(store), known)
    return outside, inside


def _legacy_html(raw: str, href: str | None, rid_anchor) -> str:
    """번호 꼴 그대로 — href가 있으면 REF 번호마다 링크(괄호 유무 보존)."""
    text = _esc(raw)
    if href is None:
        return text

    def repl(m: re.Match) -> str:
        rid = f"REF-{m.group(2)}"
        target = rid_anchor(rid)
        if target is None:
            return m.group(0)
        return (f'<a class="ref" data-ref="{rid}" href="{_attr(href)}#{target}">'
                f'{m.group(1) or ""}{rid}{m.group(3) or ""}</a>')

    return _LEGACY_REF.sub(repl, text)


def restore_refs(html: str, tokens: list[CiteToken], cite: CiteIndex | None,
                 href: str | None) -> str:
    """markdown 변환 뒤 자리표시 → 인용. 태그 속성 안의 자리표시는 링크 없는 글로 되살린다.

    cite가 없으면 옛 꼴 — href가 있을 때만 `[REF-xxx]` 번호마다 `href#REF-xxx` 링크(하위 호환).
    href=None이면 링크 없이 글만.
    """
    if not tokens:
        return html

    def plain(i: int) -> str:
        t = tokens[i]
        return cite.render_text(t) if cite is not None else t.raw

    def in_tag(m: re.Match) -> str:
        tag = _TOKEN_RE.sub(lambda t: _attr(plain(int(t.group(1)))), m.group(0))
        # 헤딩 id(toc slug)에 소문자로 들어간 자리표시 → 원고 표기의 slug (변환 전과 같은 id)
        return _TOKEN_SLUG_RE.sub(
            lambda t: _attr(slugify(tokens[int(t.group(1))].raw, "-")), tag)

    html = re.sub(r"<[^<>]*(?i:citetok)\d+(?i:citeend)[^<>]*>", in_tag, html)

    def raw(m: re.Match) -> str:  # 코드 안 — 원고 글자 그대로(4칸 들여쓴 코드 블록 등)
        return _esc(tokens[int(m.group(1))].raw)

    def no_link(m: re.Match) -> str:  # 다른 링크의 글자 안 — 중첩 <a> 없이 표기만
        t = tokens[int(m.group(1))]
        return cite.render_html(t, None) if cite is not None else _esc(t.raw)

    html = _CODE_CTX.sub(lambda c: _TOKEN_RE.sub(raw, c.group(0)), html)
    html = _LINK_CTX.sub(lambda c: _TOKEN_RE.sub(no_link, c.group(0)), html)

    def body(m: re.Match) -> str:
        t = tokens[int(m.group(1))]
        if cite is not None:
            return cite.render_html(t, href)
        return _legacy_html(t.raw, href, lambda rid: rid)

    return _TOKEN_RE.sub(body, html)


def restore_plain(text: str, tokens: list[CiteToken], cite: CiteIndex | None) -> str:
    """평문(목차 이름 등)의 자리표시 → 링크 없는 표기."""
    return _TOKEN_RE.sub(
        lambda m: (cite.render_text(tokens[int(m.group(1))]) if cite is not None
                   else tokens[int(m.group(1))].raw), text)


# ── 인용 색인 ────────────────────────────────────────────────────
class CiteIndex:
    """참고문헌 목록(KeyRef 기반 `reference_list.json`의 refs) → 본문 인용 표기·참고문헌 쪽."""

    def __init__(self, refs: list[dict], style: str = DEFAULT_CITATION, *,
                 group_author_fields=GROUP_AUTHOR_FIELDS) -> None:
        """group_author_fields: `authors`가 비거나 자리표시일 때 단체 지은이로 읽을 칸 — qc V68과 같은
        설정 `extra.citation.group_author_fields`(기본 `institution`, `[]`면 끄고 제목 앞부분)."""
        if style not in CITATION_STYLES:
            raise ValueError(f"render.citation은 {CITATION_STYLES} 중 하나: {style!r}")
        self.style = style
        self.group_author_fields = tuple(str(f) for f in (group_author_fields or ()) if str(f))
        self.parent: CiteIndex | None = None  # subset이면 전체 색인 — 발췌 속 목록 밖 문헌 표기용
        by_id: dict[str, dict] = {}
        for r in refs or []:
            rid = str(r.get("id") or "")
            if rid and rid not in by_id:  # 같은 id 중복 등록은 첫 것(중복 게이트 V13이 따로 잡는다)
                by_id[rid] = dict(r)
        self.by_id = dict(sorted(by_id.items()))
        self.missing: list[str] = []  # 목록에 없는 번호(본문·발췌) — 렌더하며 쌓는다
        self.in_math: list[str] = []  # 수식 속 번호 — 바꾸지 않고 보고만
        self.ambiguous: list[str] = []  # 모호한 줄인 번호 목록(적힌 그대로로 읽음) — 보고만(c7 리뷰 I2)
        self._author: dict[str, str] = {}
        self._narr: dict[str, str] = {}
        self._ko: dict[str, bool] = {}
        self._lead: dict[str, str] = {}
        self._title_used: set[str] = set()
        for rid, r in self.by_id.items():
            self._prepare(rid, r)
        self._disambiguate()
        self._order = self._sorted_ids()
        self._suffix = self._assign_suffix()

    # ── 만들기 ──
    @classmethod
    def from_reference_list(cls, path: Path | str, style: str = DEFAULT_CITATION, *,
                            group_author_fields=GROUP_AUTHOR_FIELDS) -> CiteIndex:
        """`reference_list.json`(`{"refs": [...]}` 또는 `{"references": [...]}` 또는 목록) → 색인."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            refs = data.get("refs") or data.get("references") or []
        elif isinstance(data, list):
            refs = data
        else:
            refs = []
        return cls([r for r in refs if isinstance(r, dict)], style=style,
                   group_author_fields=group_author_fields)

    def subset(self, ids) -> CiteIndex:
        """쓰인 문헌만의 색인 — a·b 꼬리·이름 더 적기는 실제 참고문헌 쪽에 실리는 항목끼리 다시 정한다."""
        keep = set(ids)
        sub = CiteIndex([r for rid, r in self.by_id.items() if rid in keep], style=self.style,
                        group_author_fields=self.group_author_fields)
        sub.parent = self.parent or self
        return sub

    def __contains__(self, rid: str) -> bool:
        return rid in self.by_id

    # ── 지은이·연도 ──
    def _group_author(self, r: dict) -> str:
        for f in self.group_author_fields:
            g = r.get(f)
            if isinstance(g, str) and g.strip() and not _PLACEHOLDER.match(g.strip()):
                return g.strip()
        return ""

    def _prepare(self, rid: str, r: dict) -> None:
        ps = _persons(r)
        inst = "" if ps else self._group_author(r)
        if inst:  # 단체 지은이 (APA 9.11)
            self._author[rid] = self._narr[rid] = inst
            self._ko[rid] = _is_ko(inst)
            self._lead[rid] = inst
            return
        if not ps:  # 지은이 없는 자료 — 제목이 지은이 자리에 (APA 8.14)
            a = _short_title(r.get("title"))
            self._author[rid] = self._narr[rid] = a
            self._ko[rid] = _is_ko(r.get("title") or "")
            self._lead[rid] = str(r.get("title") or "").strip()
            self._title_used.add(rid)
            return
        multi = len(ps) > 1
        sn = [_surname(p, multi, r, self.group_author_fields) for p in ps]
        ko = _is_ko(sn[0])
        self._ko[rid] = ko
        self._lead[rid] = _format_authors(ps)
        if len(sn) == 1:
            a = n = sn[0]
        elif len(sn) == 2:
            if ko and _is_ko(sn[1]):
                a = n = f"{sn[0]}·{sn[1]}"
            else:
                a, n = f"{sn[0]} & {sn[1]}", f"{sn[0]} and {sn[1]}"
        else:
            a = n = f"{sn[0]} 외" if ko else f"{sn[0]} et al."
        self._author[rid], self._narr[rid] = a, n

    def _disambiguate(self) -> None:
        """APA 8.18 — 「et al.」 꼴이 같아지는 서로 다른 지은이 목록(3명 이상)은 갈라질 때까지 이름을
        더 적는다. 지은이 목록이 아주 같으면 a·b 꼬리가 가른다(`_assign_suffix`). id 순 — 결정론."""
        groups: dict[tuple[str, str], list[str]] = {}
        for rid in self.by_id:
            if rid in self._title_used or self._lead[rid] == self._author[rid]:
                continue  # 제목·단체 지은이는 이름 목록이 없다
            groups.setdefault((self._author[rid], self._base_year(rid)), []).append(rid)
        for rids in groups.values():
            plist = {rid: _persons(self.by_id[rid]) for rid in rids}
            if len(rids) < 2 or len({tuple(p.casefold() for p in v) for v in plist.values()}) < 2:
                continue
            if any(len(v) < 3 for v in plist.values()):
                continue
            sns = {rid: [_surname(p, True, self.by_id[rid], self.group_author_fields) for p in ps]
                   for rid, ps in plist.items()}
            for rid, sn in sns.items():
                others = [o for o in sns if o != rid and sns[o] != sn]
                if not others:  # 성까지 모두 같으면 이름으로 못 가른다 — a·b 꼬리에 맡김
                    continue
                k = 1
                while k < len(sn) and any(sns[o][:k] == sn[:k] for o in others):
                    k += 1
                ko = self._ko[rid]
                if k >= len(sn):  # 다 적어야 갈리면 모두 적는다
                    if ko:
                        a = n = "·".join(sn)
                    else:
                        a = ", ".join(sn[:-1]) + f", & {sn[-1]}"
                        n = ", ".join(sn[:-1]) + f", and {sn[-1]}"
                else:
                    a = n = ("·".join(sn[:k]) + " 외") if ko else (", ".join(sn[:k]) + ", et al.")
                self._author[rid], self._narr[rid] = a, n

    def _base_year(self, rid: str) -> str:
        y = self.by_id[rid].get("year")
        y = "" if y is None else str(y).strip()
        if y.casefold() in _NO_YEAR:
            return "연도 미상" if self._ko[rid] else "n.d."
        return y

    def year(self, rid: str) -> str:
        return self._base_year(rid) + self._suffix.get(rid, "")

    def author(self, rid: str) -> str:
        return self._author[rid]

    def _is_ko_entry(self, rid: str) -> bool:
        first = next((c for c in self._lead[rid] if c.isalpha()), "")
        return _is_ko(first)

    def _entry_key(self, rid: str) -> tuple:
        """보이는 첫 지은이 글자 → 본문 표기(같은 표기·같은 해는 한데 모임) → 연도 → 제목 → id.

        같은 표기·같은 해 묶음 안은 제목 순이라 a·b 꼬리 순서와 목록 순서가 같다(APA 9.47).
        """
        lead = self._lead[rid]
        title = str(self.by_id[rid].get("title") or "")
        ps = _persons(self.by_id[rid])
        # 항목에 보이는 첫 지은이 글자 순(c7 P2) — 성으로 줄여 정렬하면 단체 이름·뒤집히지 않은 이름이
        # 끝 낱말 자리(「Rain Bird」가 B)로 가서 독자가 보는 글자 순이 깨진다
        first = _shown_key(ps[0] if ps else lead)
        return (first, self._author[rid].casefold(),
                self._base_year(rid), title.casefold(), rid)

    def _sorted_ids(self) -> list[str]:
        """참고문헌 순서 — 영문 묶음 → 국문 묶음(시리즈 정렬), 묶음 안은 `_entry_key`."""
        en = sorted((r for r in self.by_id if not self._is_ko_entry(r)), key=self._entry_key)
        ko = sorted((r for r in self.by_id if self._is_ko_entry(r)), key=self._entry_key)
        return en + ko

    def _assign_suffix(self) -> dict[str, str]:
        """본문 표기(지은이·연도)가 같으면 참고문헌 정렬 순서(= 제목 순)대로 a·b·c."""
        groups: dict[tuple[str, str], list[str]] = {}
        for rid in self._order:
            groups.setdefault((self._author[rid].casefold(), self._base_year(rid)), []).append(rid)
        out: dict[str, str] = {}
        for rids in groups.values():
            if len(rids) > 1:
                for i, rid in enumerate(rids):
                    out[rid] = _suffix_letters(i)
        return out

    # ── 본문 인용 ──
    def _sort_key(self, rid: str) -> tuple:
        a = self._author[rid]
        return (_is_ko(a[:1]), a.casefold(), self.year(rid), rid)

    def _groups(self, rids: list[str]) -> list[list[str]]:
        rids = sorted(dict.fromkeys(rids), key=self._sort_key)
        groups: list[list[str]] = []
        for rid in rids:
            if groups and self._author[groups[-1][0]] == self._author[rid]:
                groups[-1].append(rid)
            else:
                groups.append([rid])
        return groups

    def label(self, ref_ids: list[str]) -> str:
        """APA 괄호 인용 글 — `(Kim, 2020; Smith, 2022a, 2022b)`. 모르는 id는 뺀다."""
        known = [r for r in ref_ids if r in self.by_id]
        if self.style == "ref_number":
            return "".join(f"[{r}]" for r in dict.fromkeys(known))
        return f"({self._paren_items(known, _TEXT)})"

    def _a(self, rid: str, text: str, href: str | None) -> str:
        """href: 참고문헌 쪽 주소 → 링크 · None → 이스케이프한 글 · `_TEXT` → 평문."""
        if href == _TEXT:
            return text
        if href is None:
            return _esc(text)
        return (f'<a class="ref cite" data-ref="{rid}" href="{_attr(href)}#{anchor(rid)}">'
                f"{_esc(text)}</a>")

    def _paren_items(self, rids: list[str], href: str | None) -> str:
        parts = []
        for g in self._groups(rids):
            first = self._a(g[0], f"{self._author[g[0]]}, {self.year(g[0])}", href)
            parts.append(", ".join([first] + [self._a(r, self.year(r), href) for r in g[1:]]))
        return "; ".join(parts)

    def _narrative(self, rid: str, href: str | None) -> str:
        return self._a(rid, f"{self._narr[rid]}({self.year(rid)})", href)

    def _label_form(self, rid: str, par: str, href: str | None) -> str:
        """번호 바로 뒤 괄호(출처 설명) — 지은이를 되풀이하지 않고 연도를 챙긴다."""
        inner = par[1:-1].strip()
        lead = (self._author[rid].replace(" et al.", "").replace(" 외", "")
                .split(" & ")[0].split("·")[0])
        if lead and inner.startswith(lead):
            seg = inner.split(",")[0]
            if len(seg) <= 25 and "「" not in seg:
                inner = inner[len(seg):].lstrip(" ,·")
            else:
                inner = re.sub(r"^의\s+", "", inner[len(lead):].lstrip(" ,·"))
        y0, y = self._base_year(rid), self.year(rid)
        # 홀로 선 연도만 — 보고서 번호 속 숫자·날짜 속 「2025년」은 발행 연도 자리가 아니다
        y_rx = rf"(?<![A-Za-z\d]){re.escape(y0)}(?![a-z\d\-년])"
        if y0 and re.search(y_rx, inner):
            if y != y0:
                inner = re.sub(y_rx, y, inner, count=1)
        else:
            inner = f"{y}, {inner}" if inner else y
        if href == _TEXT:
            return f"{self._narr[rid]}({inner})"
        return f"{self._a(rid, self._narr[rid], href)}({_esc(inner)})"

    def _known(self, t: CiteToken) -> bool:
        bad = [i for i in t.ids if i not in self.by_id]
        for b in bad:
            if b not in self.missing:
                self.missing.append(b)
        return bool(t.ids) and not bad

    def note_in_math(self, ids) -> None:
        """수식 속 번호 — 수식은 건드리지 않고(수식 보호) 보고만 한다(리뷰 1차)."""
        for i in ids:
            if i not in self.in_math:
                self.in_math.append(i)

    def render_html(self, t: CiteToken, href: str | None) -> str:
        """토큰 하나 → 독자 표기 HTML (href가 None이면 링크 없이).

        목록에 없는 번호는 지어내지 않고 번호도 보이지 않는 「[출처 미확인]」 표지로(`missing`에
        기록 — 렌더 앞 게이트 c2가 잡는다). 아는 번호와 섞이면 아는 것만 인용하고 표지를 붙인다.
        """
        if self.style == "ref_number":  # 번호를 보이기로 한 꼴 — 모르는 번호는 링크 없이 글로
            self._known(t)
            return _legacy_html(t.raw, href, lambda rid: anchor(rid) if rid in self.by_id else None)
        return self._render_checked(t, href)

    def render_text(self, t: CiteToken) -> str:
        """토큰 하나 → 독자 표기 평문 (태그 속성·목차 이름 자리)."""
        if self.style == "ref_number":
            self._known(t)
            return t.raw
        return self._render_checked(t, _TEXT)

    def _render_checked(self, t: CiteToken, href: str | None) -> str:
        if self._known(t):
            return self._render(t, href)
        mark = MISSING_MARK if href == _TEXT else _MISSING_HTML
        esc = (lambda s: s) if href == _TEXT else _esc
        known = [i for i in t.ids if i in self.by_id]
        if not known:
            tail = esc(t.par) if t.kind in ("label", "narr") else ""
            return mark + tail + (t.particle if t.kind in ("label", "narr") else "")
        sub = replace(t, ids=known, seps=[], particle="" if t.kind != "narr" else t.particle)
        out = self._render(sub, href)
        if t.kind == "paren":
            return out + mark
        if t.kind == "inner":
            return out + "; " + mark
        return out + mark

    def _render(self, t: CiteToken, href: str | None) -> str:
        esc = (lambda s: s) if href == _TEXT else _esc
        if t.kind == "paren":
            return f"({self._paren_items(t.ids, href)})"
        if t.kind == "inner":
            return self._paren_items(t.ids, href)
        if t.kind == "label":
            out = self._label_form(t.ids[0], t.par, href)
            return out + (_particle(self._narr[t.ids[0]], t.particle) if t.particle else "")
        # 서술형 — 여러 건은 원고의 구분자(없으면 ·)로 잇는다
        seps = t.seps + ["·"] * (len(t.ids) - 1 - len(t.seps))
        parts = [self._narrative(t.ids[0], href)]
        for sp, rid in zip(seps, t.ids[1:], strict=False):
            parts.append(esc(sp) + self._narrative(rid, href))
        tail = esc(t.par)
        if t.particle:
            tail += _particle(self._narr[t.ids[-1]], t.particle)
        return "".join(parts) + tail

    # ── 참고문헌 ──
    def entry_text(self, rid: str) -> str:
        """참고문헌 한 항목(평문, URL 제외) — `Kim, C. (2020a). 제목. 학술지.` 꼬리표 없음."""
        r = self.by_id[rid]
        author = _entry_authors(r) or self._group_author(r)
        title = re.sub(r"\s+", " ", str(r.get("title") or "")).strip()
        venue = str(r.get("venue") or "").strip() or str(r.get("source") or "").strip()
        parts: list[str] = []
        if author:
            parts += [_end(author), f"({self.year(rid)})."]
            if title:
                parts.append(_end(title))
        else:
            if title:
                parts.append(_end(title))
            parts.append(f"({self.year(rid)}).")
        if venue and venue.casefold() not in {author.casefold(), title.casefold()}:
            parts.append(_end(venue))
        return " ".join(parts)

    def ordered(self, used_ids) -> list[str]:
        used = set(used_ids)
        return [r for r in self._order if r in used]

    def references_html(self, used_ids, *, back: dict[str, str] | None = None) -> str:
        """참고문헌 쪽 본문 — 쓰인 문헌만, APA 순서(영문 → 국문), 앵커 `#ref-<번호>`.

        항목 끝에 REF 번호를 찍지 않는다(ref_number 꼴만 항목 앞에 번호 한 번). 발췌는 접은
        상자 안에 전문을 싣는다 — 화면에서 접힐 뿐 글은 자르지 않는다.
        back: {문헌 id: 첫 인용 자리 주소} — 주면 항목에 「본문으로」 링크(검증 V-79, 인쇄에서는 숨김).
        """
        back = back or {}
        ids = self.ordered(used_ids)
        en = [r for r in ids if not self._is_ko_entry(r)]
        ko = [r for r in ids if self._is_ko_entry(r)]
        out = ['<h1 id="references">참고문헌</h1>']
        for heading, group, hid in (("영문 참고문헌", en, "references-en"),
                                    ("국문 참고문헌", ko, "references-ko")):
            if not group:
                continue
            out.append(f'<h2 id="{hid}">{heading}</h2>')
            out.append('<ul class="references">')
            out += [self._entry_li(r, back.get(r)) for r in group]
            out.append("</ul>")
        return "\n".join(out)

    def _entry_li(self, rid: str, to_body: str | None = None) -> str:
        r = self.by_id[rid]
        tag = f"[{rid}] " if self.style == "ref_number" else ""
        body = f'<span class="ref-text">{_esc(tag + self.entry_text(rid))}</span>'
        url = str(r.get("url") or "").strip()
        if url:
            body += f' <a class="url" href="{_attr(url)}">{_esc(url)}</a>'
        note = verify_note(r)
        if note:
            body += f' <span class="ref-verified">{_esc(note)}</span>'
        if to_body:
            body += f' <a class="cite-back" href="{_attr(to_body)}">본문으로</a>'
        excerpt = str(r.get("excerpt") or "").strip()
        if excerpt:
            body += ('<details class="ref-excerpt"><summary>발췌</summary>'
                     f'<p>{self._excerpt_html(excerpt)}</p></details>')
        return f'<li class="ref-entry" id="{anchor(rid)}">{body}</li>'

    def _excerpt_html(self, text: str) -> str:
        """발췌 글(평문) — 속의 다른 문헌 번호도 독자 표기로. 이 쪽에 실린 문헌은 쪽 안 링크
        (`#ref-<번호>`), 전체 목록에만 있는 문헌은 링크 없이 표기, 어디에도 없으면 「[출처 미확인]」
        표지(`missing`에 기록)."""
        full = self.parent or self
        protected, tokens = protect_refs(text, full)

        def one(m: re.Match) -> str:
            t = tokens[int(m.group(1))]
            if (full is not self and t.ids and not all(i in self.by_id for i in t.ids)
                    and all(i in full.by_id for i in t.ids)):
                return full.render_html(t, None)
            return self.render_html(t, "")

        return _TOKEN_RE.sub(one, _esc(protected))

    def references_md(self, used_ids, *, with_ids: bool = False) -> str:
        """참고문헌 절 markdown — APA 순서. with_ids면 원고 대조용 `[REF-xxx]`를 항목 끝에 한 번."""
        ids = self.ordered(used_ids)
        if not ids:
            return ""
        lines = ["## 참고문헌", ""]
        for rid in ids:
            url = str(self.by_id[rid].get("url") or "").strip()
            line = f"- {self.entry_text(rid)}" + (f" {url}" if url else "")
            lines.append(line + (f" [{rid}]" if with_ids else ""))
            note = verify_note(self.by_id[rid])
            if note:
                lines.append(f"  - {note}")
            lines += self._excerpt_md(rid)
        return "\n".join(lines) + "\n"

    def _excerpt_md(self, rid: str) -> list[str]:
        """항목 아래 「발췌:」 줄 — 웹북·DOCX와 같은 전문(자르지 않음, 검증 V-37). 속의 다른 문헌 번호는
        웹북 발췌와 같이 독자 표기로. 여러 줄이면 이어지는 줄을 들여 써 같은 항목 안에 둔다."""
        excerpt = str(self.by_id[rid].get("excerpt") or "").strip()
        if not excerpt:
            return []
        full = self.parent or self
        masked, tokens = protect_refs(excerpt, full)
        text = restore_plain(masked, tokens, full)
        first, *rest = text.splitlines() or [""]
        return [f"  - 발췌: {first}"] + [f"    {ln}" if ln.strip() else "" for ln in rest]


def verify_note(ref: dict) -> str:
    """참고문헌 항목의 확인 수준 문구 — 웹북·HTML·DOCX(참고문헌 HTML)·MD가 같은 글을 쓴다 (v1.13 k9).

    `확인 수준: 원문 · 기준 시점: 2024-06`. KeyRef에 적힌 칸만 — 두 칸이 없는 옛 KeyRef는 아무것도 덧붙이지 않아
    옛 렌더 그대로다(Review Focus 4)."""
    level = str(ref.get("verified") or "").strip()
    as_of = str(ref.get("as_of") or "").strip()
    parts = ([f"확인 수준: {level}"] if level else []) + ([f"기준 시점: {as_of}"] if as_of else [])
    return " · ".join(parts)


def _suffix_letters(i: int) -> str:
    """0 → a, 25 → z, 26 → aa (결정론)."""
    s = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        s = chr(97 + rem) + s
    return s
