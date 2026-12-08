"""근거 대조 게이트 — V107 원고 수치 ↔ 인용 REF 발췌 · V108 key_numbers ↔ 발췌 (v1.13 k9+s3, F98 부분 대응).

독자가 참고문헌 쪽에서 되짚을 수 있는 것은 **발췌**(KeyRef `excerpt` 또는 본문 `## 발췌` 절 — 참고문헌의 접은
상자에 실리는 글)뿐이다. `key_numbers`는 조사자 메모라 독자에게 보이지 않는다.

- **V107**: 카드 산문 문장과 표 줄 가운데 인용(렌더러 인용 문법 — `[REF-x]`·범위·줄여 쓴 목록·`(REF-x)`·서술형
  `REF-x은`)이 붙은 것의 수치(`techdoc_core.textnum`으로 정규화, 단위가
  둘 다 있으면 단위도 맞춤)가 그 REF들의 발췌에 없으면 지적한다. 발췌엔 없고 `key_numbers`에만 있으면
  「발췌에 없음(key_numbers에만) — 독자가 되짚을 수 없음」, 둘 다 없으면 「근거에 없는 값」. 문장 하나에 종류마다
  한 건. 서지 칸(제목·연도·기준 시점)의 숫자는 독자에게 보이므로 받는다.
  · 보지 않는 것: 인용 없는 문장·표 줄(기존 게이트 몫) · 부른 REF 가운데 KeyRef가 없는 문장(V8 몫) · 한 자리 수 ·
    REF 번호(범위·줄여 쓴 목록 포함)와 번호 바로 뒤 출처 설명 괄호 「REF-013(학술지 15권, 2025년)」 · 문서 번호(표·그림·식 번호, 절·장·쪽 — 목록·범위 「3.1·3.2절」 포함, 괄호 안에 번호 하나뿐인 「(3.2)」,
    「3.2에서 본·보듯」) · 이름 속 번호(붙임표로 이은 「COVID-19」, 영문 문서·표준 번호 「Table 22」·「ISO 14046」) ·
    코드 펜스·표제. 「5.5에서 6.5로」·「(r=0.85)」·「12.5의」 같은 데이터 값은 대조한다.
  · 값 맞춤: 부호는 떼고 본다(「-12.8%」 ↔ 「12.8% 줄었다」), 만 단위 합성 수는 잇는다(「99만 9,000」 ↔ 「999,000」).
    알려진 미검출: 부호를 떼므로 증감 방향이 반대인 주장(원고 「-12.8%」 ↔ 발췌 「12.8% 늘었다」)도 통과한다 —
    증감 낱말과 부호 대조는 뒤 판 몫.
  · 셈한 값 표지: 정한 꼴 괄호 「(…에서 셈함·계산·환산)」·「(계산: …)」가 있는 문장은 대조하지 않는다 —
    `citation_rules.md`의 유도 표기 「…은 약 7분의 1이다(두 값에서 셈함) [REF-003].」(k11 보강에서 정한 꼴, 새 꼴을
    만들지 않음). 「(계산 방식은 원문 따름)」처럼 낱말만 든 괄호는 표지가 아니다.
  · 고유명사·지명은 **기록만** — 「발췌에 없는 고유명사 후보」 확인 목록(형태 판정이 결정론으로 정확하지 않아
    검토자가 본다). 건수·판정에 들지 않는다.
- **V108**: KeyRef마다 `key_numbers` 항목의 수치가 발췌에 없으면 KeyRef 파일 위치로 지적한다(항목마다 한 건).

입력: 출력 폴더 `KeyRef/`(없으면 `reference_list.json`의 refs). 둘 다 없으면 대상 없음. 수준 둘 다 본체 **경고**
(전역 제약 — 새 검출은 경고로 시작). LLM 0회, 결정적.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from techdoc_core.qc.card_text import card_texts
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.prose import paragraphs
from techdoc_core.qc.registry import RECORD_KIND, Finding, GateOutput, Sample, gate, sample_model
from techdoc_core.renderers.cite import citation_tokens, cited_ids, item_pattern
from techdoc_core.textnum import digits, iter_numbers

__all__ = ["CALC_MARK", "KeyRefView", "load_keyref_views", "views_from_references"]


@dataclass(frozen=True)
class KeyRefView:
    """게이트가 보는 KeyRef 한 건 — 독자에게 보이는 발췌와 조사자 메모(key_numbers)를 가른다."""

    rid: str
    loc: str  # 지적 위치 — 「KeyRef/REF-001.md」 또는 「reference_list.json:REF-001」
    excerpt: str = ""
    key_numbers: tuple[str, ...] = ()
    meta: str = ""  # 독자에게 보이는 서지 칸 글(제목·연도·기준 시점) — 숫자 대조에 함께 받는다
    names: str = ""  # 고유명사 기록 대조용(발췌 + 서지 칸 + 지은이·기관)
    verified: str = "미확인"


def _view(rid: str, loc: str, fm: Mapping, excerpt: str) -> KeyRefView:
    kn = fm.get("key_numbers")
    if isinstance(kn, list):
        kn_t = tuple(str(x) if not isinstance(x, dict) else "; ".join(f"{k}: {v}" for k, v in x.items())
                     for x in kn)
    else:
        kn_t = (str(kn),) if kn else ()
    meta = " ".join(str(fm.get(k) or "") for k in ("title", "year", "as_of"))
    authors = fm.get("authors") if isinstance(fm.get("authors"), list) else [fm.get("authors") or ""]
    names = " ".join([excerpt, meta, *(str(fm.get(k) or "") for k in ("source", "institution", "venue")),
                      *(str(a) for a in authors)])
    ver = "미확인"  # 칸이 없는 옛 KeyRef는 미확인으로 센다(Review Focus 4)
    if fm.get("verified") is not None:
        from techdoc_core.keyref_normalize import normalize_keyref

        ver = str(normalize_keyref({"verified": fm["verified"]})[0]["verified"])
    return KeyRefView(rid, loc, excerpt or "", kn_t, meta, names, ver)


def load_keyref_views(keyref_dir: Path) -> dict[str, KeyRefView] | None:
    """출력 폴더의 `KeyRef/*.md` → {REF id: 보기}. 폴더가 없거나 읽을 KeyRef가 없으면 None(대상 없음)."""
    from techdoc_core.keyref_normalize import keyref_excerpt, split_keyref

    keyref_dir = Path(keyref_dir)
    if not keyref_dir.is_dir():
        return None
    out: dict[str, KeyRefView] = {}
    for p in sorted(keyref_dir.glob("*.md")):
        try:
            fm, body = split_keyref(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if not fm or not fm.get("id"):
            continue
        rid = str(fm["id"])
        out.setdefault(rid, _view(rid, f"KeyRef/{p.name}", fm, keyref_excerpt(fm, body)))
    return out or None


def views_from_references(refs: Iterable[Mapping]) -> dict[str, KeyRefView] | None:
    """`reference_list.json`의 refs(build_reflist가 본문 발췌 절까지 채워 둔 excerpt) → 보기."""
    out: dict[str, KeyRefView] = {}
    for r in refs or []:
        if isinstance(r, Mapping) and r.get("id"):
            rid = str(r["id"])
            out.setdefault(rid, _view(rid, f"reference_list.json:{rid}", r, str(r.get("excerpt") or "")))
    return out or None


# ── 문장·수치 ────────────────────────────────────────────────────────────

# 셈한 값 표지 — 정한 꼴만: 「(두 값에서 셈함)」·「(면적 값에서 환산)」·「(계산: …)」. citation_rules.md 유도 표기와 같은 꼴.
# 「(계산 방식은 원문 따름)」·「(연간 환산 기준)」처럼 낱말만 든 괄호는 표지가 아니다(Fix round 1, 리뷰 Minor 1)
CALC_MARK = re.compile(  # 전각 괄호도 받음
    r"[(（][^()（）]*(?:에서\s*(?:셈함|셈한|셈해|계산함|계산한|계산|환산함|환산한|환산)|계산\s*:)[^()（）]*[)）]")  # noqa: RUF001
# 인용 번호 — 렌더러 인용 문법의 항목 하나(`REF-205`·`REF-205~208`·`REF-136·144`)를 통째로 지운다. 줄여 쓴 목록의
# 뒤 번호(144)·범위 끝 번호를 원고 수치로 읽지 않는다(v1.13 최종 리뷰 I-1)
_REF_ANY = re.compile(item_pattern())
# 문장 끝 — 마침표·물음표·느낌표 뒤 공백(인용은 마침표 앞에 있으므로 인용이 그 문장에 든다)
_SENT_END = re.compile(r"(?<=[.?!])[」』)\]”*]*\s+")
# 문서 번호 — 표·그림·식 번호(「표 3-12」·「그림 2.1」), 절·장·쪽·항 번호(「4.5절」·「제3장」·「12쪽」)
# 절·장 번호는 목록·범위로 써도 통째로(「3.1·3.2절」·「3.1~3.3절」·「2.4·7·8장」 — v1.13 판 끝 대표 회귀에서 앞 번호가 값으로 읽힘).
# 「절·장·쪽」 뒤에 조사가 아닌 한글이 이어지면(「2021~2025 장기」·「20~30 절감」·「30, 40 장비」) 문서 번호가 아니다(리뷰 I-1)
_DOC_NO = re.compile(
    r"(?:표|그림|식|부록|별첨)\s*[A-Z]?\d+(?:[.\-]\d+)*"
    r"|제?\s*\d+(?:\.\d+)*(?:\s*[~∼·,]\s*\d+(?:\.\d+)*)*\s*(?:절|장|쪽)"  # noqa: RUF001
    r"(?=(?:과의|와의|에서의|에서|에의|으로|부터|까지|이다|이며|이고|은|는|이|가|을|를|과|와|에|의|로|도|만)?"
    r"(?![가-힣]))")
# 이름 속 번호 — 대문자 두 자 이상 낱말에 붙임표로 이은 번호(「COVID-19」 — 붙임표를 빼기 부호로 읽지 않는다)와 영문
# 문서·표준 번호(「Table 22」·「Fig. 3」·「Paper 56」·「ISO 14046」, 「·」로 이은 「Table 11·12」까지). 단위·소문자·한 글자 뒤
# 붙임표(「20cm-40cm」·「pH-5.5」·「R-0.85」), 띄운 「pH 5.5」, 쉼표 뒤 값(「Table 22, 22 mm」)은 그대로 대조한다(리뷰 I-1)
_NAMED_NO = re.compile(
    r"\b[A-Z]{2,}[A-Z0-9]*-\d+(?:\.\d+)*(?![\d.])"
    r"|\b(?:Table|Tables|Fig\.?|Figure|Figures|Eq\.?|Paper|Chapter|Section|ISO|IEC)\s*\d+(?:[.\-:]\d+)*(?:\s*·\s*\d+)*")
# 「절」 없이 쓴 절 번호 — 괄호 안에 번호 하나뿐인 꼴(「(3.2)」)과 「3.2에서 본·보듯·다룬·말한」 꼴만(정본 측정 오탐).
# 「5.5에서 6.5로」·「(r=0.85)」·「12.5의」 같은 데이터 값은 대조한다(Fix round 1, 리뷰 Important 1). 「3.2절」은 _DOC_NO
_SECTION_REF = re.compile(
    r"\(\s*\d{1,2}(?:\.\d{1,2}){1,2}\s*\)"
    r"|(?<![\d.,])\d{1,2}(?:\.\d{1,2}){1,2}(?=에서\s*(?:본|보듯|보았듯|다룬|다뤘듯|말한|살펴본|살폈듯))")
# 줄여 쓴 연도 끝 「2023~27」의 27 · 날짜의 날 「5월 10일」의 10 (꼴이 갈리는 값 — 연도·달은 그대로 본다)
_SHORT_YEAR_END = re.compile(r"(?<=\d{4})\s*[~∼]\s*\d{2}(?!\d)")  # noqa: RUF001
_DAY = re.compile(r"(?<=월)\s*\d{1,2}\s*일")
# 따옴표(U+2019 또는 U+0027)를 앞에 붙인 짧은 연도 「'20」·「'20~'22」 — 「20YY」로 읽는다(검증 V-94). 50 이상은 19YY.
# 따옴표 없는 두 자리 수, 낱말·수 바로 뒤의 따옴표(「don't」), 소수·백분율·세 자리 이상 수는 늘리지 않는다.
# 바로 뒤에 글자가 붙으면 「년」과 조사·범위 표지일 때만 연도 — 「'20대」·「'15세」·「'30만 원」·「'20개」·「'20kg」은
# 따옴표로 감싼 수량이다(V-94 리뷰 Minor 1)
_SHORT_YEAR_TICK = re.compile(
    r"(?<![0-9A-Za-z가-힣])[’'](\d{2})"  # noqa: RUF001
    r"(?=$|[^\d%A-Za-z㎏가-힣.,]|[.,](?!\d)|년|부터|까지|에|의|은|는|이|가|도|와|과|로|으로)")
# 만 단위 합성 수 「99만 9,000」 → 999000 (발췌 「999,000」과 맞춘다)
_MAN_COMPOUND = re.compile(r"(?<![\d.,])(\d{1,4})만\s*(\d{1,3}(?:,\d{3})|\d{1,4})(?![\d,]|만)")
# 약어 풀이 괄호 「(IoT, Internet of Things)」 — 약어와 영문 풀이는 용어 풀이라 고유명사 기록에서 뺀다
_GLOSS_PAREN = re.compile(r"\([A-Za-z][A-Za-z0-9/\-]*,\s*[A-Za-z][^()가-힣\n]*\)")
# 고유명사 후보에서 뺄 흔한 낱말(꼬리 「시」·「군」이 붙었으나 지명·기관이 아님)
_KO_COMMON = frozenset({"반드시", "다시", "동시", "표시", "제시", "실시", "지시", "감시", "무시", "역시", "혹시", "당시",
                        "수시", "즉시", "일시", "잠시", "상시", "평시", "도시", "개시", "게시", "명시", "암시", "중시",
                        "경시", "간과시", "필요시", "비상시", "유사시", "장군", "아군", "적군", "대군"})
_CODE = re.compile(r"`[^`\n]*`")
_LINK = re.compile(r"\]\([^)]*\)")
_EQUIV_UNIT = {"℃": "°C", "㎞": "km", "㎏": "kg", "㎡": "m²"}
# 고유명사 후보 — 영문 대문자로 시작하는 낱말, 기관·지명 꼬리가 붙은 한글 낱말(조사 앞)
_EN_NAME = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9&\-]*[A-Za-z0-9](?![A-Za-z0-9])")
_KO_NAME = re.compile(
    r"[가-힣]{2,10}(?:대학교|대학|연구소|연구원|진흥청|진흥원|재단|협회|공사|조합|센터|시|군)"
    r"(?=(?:에서|에|의|은|는|이|가|을|를|과|와|로|으로|도|만)?(?![가-힣]))")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_END.split(text) if s.strip()]


def cited(sentence: str, known=None) -> list[str]:
    """문장이 부른 REF id — 차례대로, 겹침 없이. 렌더러 인용 문법(`cite.cited_ids`) 그대로 읽는다: 대괄호
    `[REF-x]`(여럿·범위 `REF-205~208`·줄여 쓴 목록 `REF-136·144`), 괄호 안 맨 번호 `(REF-001)`, 서술형 `REF-023은`.
    인라인 코드 속 번호는 인용이 아니다. known: KeyRef id 모음 — 줄여 쓴 목록의 뒤 번호를 렌더와 같이 고른다
    (v1.13 최종 리뷰 I-1 — V13·V87·IR·카드 「인용 참고문헌」 줄과 같은 판정)."""
    return cited_ids(sentence or "", known)


def without_source_note(sentence: str, known=None) -> str:
    """번호 바로 뒤 괄호(출처 설명 `REF-013(학술지 15권, 2025년): …`)를 뺀 글 — 렌더러가 인용 표기로 바꾸는 서지 글이라
    원고 수치가 아니다(최종 리뷰 I-1 고침, M3 대표 회귀 표본: 권·논문 번호·arXiv 번호가 값으로 읽힘)."""
    for t in citation_tokens(sentence or "", known):
        if t.par:
            sentence = sentence.replace(t.par, " ", 1)
    return sentence


def _unit(u: str) -> str:
    return _EQUIV_UNIT.get(u, u)


def _man(m: re.Match) -> str:
    return str(int(m.group(1)) * 10000 + int(m.group(2).replace(",", "")))


def _abs(value: str) -> str:
    """부호를 뗀 값 — 「-12.8%」와 발췌 「12.8% 줄었다」처럼 증감을 말로 쓴 값을 같은 값으로 본다."""
    return value.lstrip("-+")


def _full_year(m: re.Match) -> str:
    yy = int(m.group(1))
    return str((2000 if yy < 50 else 1900) + yy)


def _numbers(text: str) -> list[tuple[str, str, str]]:
    """(찾은 글, 부호 뗀 값, 단위) — 짧은 연도 「'22」를 「2022」로 늘리고(V-94), 만 단위 합성 수를 하나로 잇는다."""
    shown: dict[str, str] = {}  # 늘린 연도 → 원고 글자(지적에 「2021('21)」 꼴로 함께 보인다, V-94 리뷰 Minor 2)

    def expand(m: re.Match) -> str:
        full = _full_year(m)
        shown.setdefault(full, m.group(0))
        return full

    text = _SHORT_YEAR_TICK.sub(expand, text or "")
    text = _MAN_COMPOUND.sub(_man, text)
    return [(f"{raw}({shown[raw]})" if raw in shown else raw, _abs(tok.value), _unit(tok.unit))
            for raw, tok in iter_numbers(text)]


def values(text: str) -> list[tuple[str, str, str]]:
    """(찾은 글, 값, 단위) — REF 번호·문서 번호·절 번호·인라인 코드·링크 주소·한 자리 수는 뺀다."""
    text = _REF_ANY.sub(" ", _LINK.sub("]", _CODE.sub(" ", text)))
    for rx in (_NAMED_NO, _DOC_NO, _SECTION_REF, _SHORT_YEAR_END, _DAY):
        text = rx.sub(" ", text)
    return [(raw, value, unit) for raw, value, unit in _numbers(text) if digits(raw) >= 2]


def _pool(texts: Iterable[str]) -> dict[str, set[str]]:
    """값 → 그 값에 붙은 단위 모음(단위 없음은 「」). 발췌·서지 칸 속 인용 번호(「REF-023」)는 값이 아니다(최종 리뷰 I-1)."""
    out: dict[str, set[str]] = {}
    for t in texts:
        for _raw, value, unit in _numbers(_REF_ANY.sub(" ", t or "")):
            out.setdefault(value, set()).add(unit)
    return out


def _has(pool: dict[str, set[str]], value: str, unit: str) -> bool:
    units = pool.get(value)
    if units is None:
        return False
    return not unit or "" in units or unit in units


def _show(raw: str, unit: str) -> str:
    return raw + unit


def _snippet(s: str, n: int = 60) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ── V107 ────────────────────────────────────────────────────────────────

def _check_sentence(sent: str, views: list[KeyRefView]) -> tuple[list[str], list[str], list[str]]:
    """(key_numbers에만 있는 값, 어디에도 없는 값, 발췌에 없는 고유명사 후보)."""
    excerpt_pool = _pool([v.excerpt for v in views] + [v.meta for v in views])
    kn_pool = _pool([k for v in views for k in v.key_numbers])
    kn_only: list[str] = []
    nowhere: list[str] = []
    for raw, value, unit in values(sent):
        shown = _show(raw, unit)
        if _has(excerpt_pool, value, unit):
            continue
        target = kn_only if _has(kn_pool, value, unit) else nowhere
        if shown not in target:
            target.append(shown)
    plain = _GLOSS_PAREN.sub(" ", _REF_ANY.sub(" ", _CODE.sub(" ", sent)))  # 「(IoT, Internet of Things)」 풀이는 뺀다
    hay = " ".join(v.names for v in views)
    names: list[str] = []
    for m in [*_EN_NAME.finditer(plain), *_KO_NAME.finditer(plain)]:
        w = m.group(0)
        if w not in hay and w not in names and w not in _KO_COMMON:
            names.append(w)
    return kn_only, nowhere, names


_FENCE_LINE = re.compile(r"^\s*(```|~~~)")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP = re.compile(r"^\s*\|[\s:|\-]+\|\s*$")


def table_rows(body: str):
    """(줄 번호, 표 줄) — 코드 펜스 밖의 표 본문 줄(구분줄 제외). 머리줄은 인용이 없으면 어차피 빠진다."""
    infence = False
    for i, ln in enumerate(body.split("\n"), 1):
        if _FENCE_LINE.match(ln):
            infence = not infence
            continue
        if not infence and _TABLE_ROW.match(ln) and not _TABLE_SEP.match(ln):
            yield i, ln


def _units(body: str):
    """(줄 번호, 대조 단위 글) — 산문 문장(문단 시작 줄)과 인용이 붙은 표 줄."""
    for ln, para, _head in paragraphs(body):
        for sent in sentences(para):
            yield ln, sent
    yield from table_rows(body)


def v107_core(model: DocModel) -> GateOutput:
    views = model.keyrefs
    if not views or not model.cards:
        return GateOutput(0)
    findings: list[Finding] = []
    targets = 0
    for cid in sorted(model.cards):
        for key, _title, body in card_texts(model.cards[cid]):
            for ln, sent in _units(body):
                ids = cited(sent, views)
                if not ids or any(r not in views for r in ids):
                    continue
                targets += 1
                if CALC_MARK.search(sent):
                    continue
                kn_only, nowhere, names = _check_sentence(without_source_note(sent, views), [views[r] for r in ids])
                loc = f"{cid}/{key}:{ln}"  # 문단 시작 줄·표 줄 — 같은 문장이 두 자리에 있어도 따로 센다(F111)
                refs = ", ".join(ids)
                if kn_only:
                    findings.append(Finding(loc, (
                        f"발췌에 없음(key_numbers에만) — 독자가 되짚을 수 없음: {', '.join(kn_only)} "
                        f"({refs}) 「{_snippet(sent)}」 — 그 값이 든 원문 문장을 KeyRef 발췌에 싣는다")))
                if nowhere:
                    findings.append(Finding(loc, (
                        f"근거에 없는 값: {', '.join(nowhere)} ({refs} 발췌·key_numbers 모두 없음) "
                        f"「{_snippet(sent)}」 — 원문에서 확인해 발췌에 싣거나, 셈한 값이면 「(…에서 셈함)」을 "
                        "적는다")))
                if names:
                    findings.append(Finding(loc, (
                        f"발췌에 없는 고유명사 후보: {', '.join(names)} ({refs}) 「{_snippet(sent)}」 — "
                        "검토자가 원문과 대조"), RECORD_KIND))
    return GateOutput(targets, findings)


# ── V108 ────────────────────────────────────────────────────────────────

def v108_core(model: DocModel) -> GateOutput:
    views = model.keyrefs
    if not views:
        return GateOutput(0)
    findings: list[Finding] = []
    targets = 0
    for rid in sorted(views):
        v = views[rid]
        if not v.key_numbers:
            continue
        targets += 1
        pool = _pool([v.excerpt, v.meta])
        for item in v.key_numbers:
            missing = [_show(raw, unit) for raw, value, unit in values(item) if not _has(pool, value, unit)]
            if missing:
                findings.append(Finding(v.loc, (
                    f"key_numbers 「{_snippet(item, 80)}」의 값 {', '.join(missing)}이 발췌에 없음 — 그 값이 든 "
                    "원문 문장을 발췌에 둔다(독자가 참고문헌에서 되짚게, 발췌 상한 없음)")))
    return GateOutput(targets, findings)


# ── 자기검사 표본 ────────────────────────────────────────────────────────

def _sample(body: str, excerpt: str, key_numbers: tuple[str, ...] = ()) -> DocModel:
    m = sample_model(cards={"1.1": {"sections": {"s1": {"title": "t", "body": body}}}})
    view = KeyRefView("REF-001", "KeyRef/REF-001.md", excerpt, key_numbers, "시험 자료 2022", excerpt)
    return replace(m, keyrefs={"REF-001": view})


V107 = gate("V107", samples=[
    Sample(_sample("관수량은 18.5% 줄었다 [REF-001].", "관수량은 18.5% 적었다."), 0),
    Sample(_sample("관수량은 23% 줄었다 [REF-001].", "관수량은 18.5% 적었다."), 1),
    Sample(_sample("절감 폭은 11.0~26.9%였다 [REF-001].", "관수량은 18.5% 적었다.", ("절감 폭 11.0~26.9%",)), 1),
    Sample(_sample("약 2,100 kg이다(두 해 값에서 셈함) [REF-001].", "수량은 4,200 kg이었다."), 0),
    Sample(_sample("2020~2021년 시범사업이다 [REF-001].", "’20~’21 시범사업."), 0),  # V-94 짧은 연도  # noqa: RUF001
    Sample(_sample("관수량은 23% 줄었다(REF-001).", "관수량은 18.5% 적었다."), 1),  # 괄호 안 맨 번호도 인용(최종 리뷰 I-1)
])(v107_core)

V108 = gate("V108", samples=[
    Sample(_sample("본문", "관수량은 18.5% 적었다.", ("관수량 18.5% 절감",)), 0),
    Sample(_sample("본문", "관수량은 18.5% 적었다.", ("절감 폭 11.0~26.9%",)), 1),
])(v108_core)
