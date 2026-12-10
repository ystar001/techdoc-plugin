"""검토 지적의 사실 추가 검사 — QD-107·K-02 (v1.12-k6, 설계 C.5 ⑥·D.5, 사용자 결정).

reviewer는 **내용 보완 단계**(`/techdoc-review`)에서만 사실 추가를 지시하고, 그 지적에
`adds_fact: true` + `checked ∈ {원문, 초록}` + `locator`(REF와 쪽·절·표 위치)를 단다. 파생 단계 검토
(enrich·edition·deck·design)는 사실 추가를 지시하지 않는다(K-02).

검사(막음 — 하나라도 있으면 그 지적을 writer에 넘기지 않는다):
- 파생 단계 검토에 `adds_fact` 지적이 있음
- `adds_fact` 지적에 `checked`가 원문·초록이 아님(「KeyRef」처럼 발췌만 본 확인은 받지 않는다) · `locator` 없음
- 인용 REF가 없음 · 그 REF의 KeyRef 파일이 없음
- 더하는 수치(`added` 칸, 없으면 `suggestion`)가 인용 REF 발췌에 없음 — 숫자는 덱 수치 대조(V96)·판 사실 보존과
  같은 함수(`techdoc_core.textnum`)로 값을 맞춘다. 한 자리 수와 지시 수(「400자」「3단계」 같은 분량·차례)는 보지 않는다.

- (v1.13 k9) 인용 REF의 KeyRef 확인 수준(`verified`, 원문 > 초록 > 발췌만 > 미확인)이 지적의 `checked`보다 낮음 →
  「확인 수준 어긋남」(검토자가 원문을 읽었다면 KeyRef 확인 수준도 원문으로 올리고 위치를 적는다). 확인 수준 칸이
  **없는** 옛 KeyRef는 경과 1판으로 대조하지 않는다(막지 않음) — 칸을 적은 KeyRef만 본다.

(v1.13 q4, E35 ③) 검토 JSON 꼴 `check_review_shape` — 기존 칸은 그대로, 칸을 더한다:
`sections: [{target, perspective, questions: [{id, answer: 예|부분|아니오, where, why}], issues: [...]}]`.
절마다 세 물음(품질 물음 맨 앞 셋) 셋이 다 있고 「부분」·「아니오」에 `where`가 있으며 관점이 일곱
(`REVIEW_PERSPECTIVES`) 가운데 하나인지 보고, 절 지적(`sections[].issues`)도 위 사실 추가 검사를 받는다.
LLM 0회, 결정적.
"""
from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from techdoc_core.bundles.review import PERSPECTIVE_ALIASES, PERSPECTIVES, READER_PERSPECTIVE
from techdoc_core.keyref_normalize import iter_keyrefs, keyref_excerpt, normalize_keyref
from techdoc_core.schemas import VERIFIED_RANK
from techdoc_core.textnum import digits, iter_numbers

__all__ = ["ANSWERS", "CHECKED_VALUES", "DERIVED_STAGES", "NO_FACT_SENTENCE", "NO_NEW_FACT_SENTENCE",
           "REVIEW_PERSPECTIVES", "STAGES", "FactProblem", "check_review", "check_review_shape",
           "three_question_ids", "unjudged_sections"]

CHECKED_VALUES = ("원문", "초록")
DERIVED_STAGES = ("enrich", "edition", "deck", "design")   # design — 디자인 검토(design_review.md)
STAGES = ("review", *DERIVED_STAGES)
# 파생 단계 검토 지시문에 그대로 싣는 문장(시험이 본다)
NO_FACT_SENTENCE = "이 단계의 검토는 사실·수치 추가를 지시하지 않는다(K-02·QD-107)"
# 내용 보완 검토 지시문·에이전트에 그대로 싣는 문장(v1.13 q4 — 시험이 본다)
NO_NEW_FACT_SENTENCE = "검토자는 새 사실을 더하지 않는다 — 더해야 하면 `adds_fact` + 원문 locator"
# 검토 관점 일곱(v1.13 q4) — 설계 D9 여섯 + 독자. 부를 때 고른 관점만 판정한다
REVIEW_PERSPECTIVES = (*PERSPECTIVES.values(), READER_PERSPECTIVE)   # 정본 bundles.review에서 파생
_PERSPECTIVE_KEYS = frozenset(PERSPECTIVE_ALIASES)   # 영문 키·별칭(tech·market·reader …)
ANSWERS = ("예", "부분", "아니오")
REVIEW_LISTS = ("section_reviews", "card_reviews", "appendix_reviews", "sections")
_REF = re.compile(r"REF-\d+")
# 지시 수 — 분량·차례·개수(사실이 아니다). 숫자 바로 뒤에 오면 대조하지 않는다
_INSTRUCTION = re.compile(r"\d[\d,]*\s*(?:자|개|단계|지표|블록|건|줄|문장|항목|곳|회|쪽|절|장|번|행|열)")


@dataclass
class FactProblem:
    target: str
    index: int
    message: str


def _issues(review: Mapping) -> Iterator[tuple[str, int, Mapping]]:
    """검토 JSON → (대상 id, 지적 번호, 지적). domain_review_<도메인>.json(옛 domain_review.json) 꼴과 대상 하나 꼴(`issues`) 모두 받는다."""
    units: list[Mapping] = []
    for key in REVIEW_LISTS:
        units += [u for u in review.get(key) or [] if isinstance(u, Mapping)]
    if "issues" in review:
        units.append(review)
    for u in units:
        tid = str(u.get("target_id") or u.get("target") or "?")
        for i, issue in enumerate(u.get("issues") or []):
            if isinstance(issue, Mapping):
                yield tid, i, issue


def _keyref_index(doc: Path) -> dict[str, tuple[dict | None, str]]:
    """{REF id: (frontmatter, 본문)} — 정본 찾기(`iter_keyrefs`, frontmatter `id`·옛 `REF-001.md` 이름)."""
    return {rid: (fm, body) for rid, _p, fm, body in iter_keyrefs(doc / "KeyRef", legacy_names=True)}


def _keyref(index: Mapping[str, tuple[dict | None, str]], ref: str) -> tuple[str, str | None] | None:
    """(발췌 — 없으면 본문, 적힌 확인 수준 또는 None) — KeyRef가 없으면 None. 「REF-7」은 「REF-007」로도 찾는다."""
    hit = index.get(ref)
    if hit is None:
        num = ref.split("-", 1)[1]
        hit = index.get(f"REF-{int(num):03d}")
    if hit is None:
        return None
    fm, body = hit
    level = None
    if fm and fm.get("verified") is not None:
        norm, _notes = normalize_keyref({"verified": fm["verified"]})
        level = str(norm["verified"])
    return keyref_excerpt(fm, body) or body, level


def _values(text: str) -> list[tuple[str, str]]:
    """(찾은 글, 값) — REF 번호·지시 수·한 자리 수는 뺀다."""
    text = _INSTRUCTION.sub(" ", _REF.sub(" ", text))
    return [(raw, tok.value) for raw, tok in iter_numbers(text) if digits(raw) >= 2]


def _added_text(issue: Mapping) -> str:
    added = issue.get("added")
    if isinstance(added, str):
        return added
    if isinstance(added, list):
        return " ".join(str(x) for x in added)
    return str(issue.get("suggestion") or "")


def check_review(review: Mapping, *, doc: Path, stage: str = "review") -> list[FactProblem]:
    """검토 JSON 하나의 사실 추가 지적을 본다. `doc`는 KeyRef 폴더가 있는 출력 폴더."""
    if stage not in STAGES:
        raise ValueError(f"모르는 검토 단계 {stage!r} — {STAGES}")
    doc = Path(doc)
    out: list[FactProblem] = []
    index: dict[str, tuple[dict | None, str]] | None = None  # KeyRef는 사실 추가 지적이 있을 때 한 번만 읽는다
    for tid, i, issue in _issues(review):
        if issue.get("adds_fact") is not True:
            continue

        def bad(msg: str, tid=tid, i=i) -> None:
            out.append(FactProblem(tid, i, f"{tid} 지적 {i + 1}: {msg}"))

        if stage in DERIVED_STAGES:
            bad(f"{stage} 단계 검토는 사실·수치 추가를 지시하지 않는다(K-02) — 내용 보완은 /techdoc-review에서")
            continue
        if issue.get("checked") not in CHECKED_VALUES:
            bad(f"adds_fact 지적의 checked는 {'·'.join(CHECKED_VALUES)} 가운데 하나여야 함"
                f"(받은 값 {issue.get('checked')!r}, QD-107)")
        locator = str(issue.get("locator") or "").strip()
        if not locator:
            bad("adds_fact 지적에 locator(REF와 쪽·절·표 위치) 없음(QD-107)")
        refs = sorted(set(_REF.findall(" ".join([locator, str(issue.get("suggestion") or ""),
                                                  " ".join(map(str, issue.get("refs") or []))]))))
        if not refs:
            bad("adds_fact 지적에 인용 REF 없음 — 더하는 사실의 REF를 locator에 적는다")
            continue
        if index is None:
            index = _keyref_index(doc)
        found = {r: _keyref(index, r) for r in refs}
        missing = [r for r, e in found.items() if e is None]
        if missing:
            bad(f"인용 REF의 KeyRef 파일 없음: {', '.join(missing)}")
            continue
        checked = issue.get("checked")
        if checked in CHECKED_VALUES:
            low = [f"{r}({lv})" for r, (_e, lv) in found.items()
                   if lv is not None and VERIFIED_RANK.get(lv, 0) < VERIFIED_RANK[checked]]
            if low:
                bad(f"확인 수준 어긋남 — 지적은 {checked}에서 확인했다는데 KeyRef 확인 수준이 더 낮음: "
                    f"{', '.join(low)} — 원문을 읽었다면 KeyRef verified·locator를 고친 뒤 넘긴다(QD-101·QD-107)")
        have = {tok.value for e, _lv in found.values() for _raw, tok in iter_numbers(e or "")}
        absent = [raw for raw, val in _values(_added_text(issue)) if val not in have]
        if absent:
            bad(f"더하는 수치 {', '.join(absent)}가 인용 REF({', '.join(refs)}) 발췌에 없음 — 원문에서 확인한 "
                "값을 KeyRef 발췌에 먼저 싣는다")
    return out


# ── 검토 JSON 꼴 — 절마다 세 물음·관점 (v1.13 q4, E35 ③) ──

def three_question_ids(kind: str | None = None) -> tuple[str, ...]:
    """세 물음 id — 품질 물음 정본(`bundles/core/quality_questions.yaml`) 맨 앞 셋."""
    from types import SimpleNamespace

    from techdoc_core.qc.config import load_quality_questions

    qs = load_quality_questions(SimpleNamespace(kind=kind) if kind else None)
    return tuple(str(q["id"]) for q in qs[:3])


def _perspective_ok(name: object) -> bool:
    s = str(name or "").strip()
    return s in REVIEW_PERSPECTIVES or s in _PERSPECTIVE_KEYS


def unjudged_sections(review: Mapping, *, doc: Path) -> list[str]:
    """원고(`<doc>/cards/*_card.json`)의 절 가운데 `sections[].target`에 없는 것 — 「카드 id|절 키」 목록.
    검토 범위가 부분일 수 있어 막지 않고 정보로만 쓴다(리뷰 Minor 3). 카드 폴더가 없으면 빈 목록."""
    import json

    from techdoc_core.qc.card_text import sections_of

    cards = Path(doc) / "cards"
    if not cards.is_dir():
        return []
    judged = {str(s.get("target") or s.get("target_id") or "").strip()
              for s in review.get("sections") or [] if isinstance(s, Mapping)}
    out: list[str] = []
    for path in sorted(cards.glob("*_card.json")):
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(card, dict):
            continue
        cid = str(card.get("card_id") or path.name[: -len("_card.json")])
        out += [f"{cid}|{key}" for key, _t, _b in sections_of(card) if f"{cid}|{key}" not in judged]
    return out


def check_review_shape(review: Mapping, *, doc: Path, stage: str = "review",
                       kind: str | None = None) -> list[FactProblem]:
    """검토 JSON 꼴 검사 — 절마다(`sections[]`) 세 물음 판정이 다 있고, 「부분」·「아니오」에 `where`가 있으며,
    관점이 일곱 가운데 하나인지 본 뒤 사실 추가 규칙(`check_review`)을 더한다. 기존 칸(`card_reviews` 등)은
    그대로 두고 칸을 더한 꼴이라 옛 칸만 있는 검토 JSON은 「sections 없음」으로 막는다(절 판정이 이 단계의 산출)."""
    need = three_question_ids(kind)
    out: list[FactProblem] = []
    secs = review.get("sections")
    if not isinstance(secs, list) or not secs:
        out.append(FactProblem("?", -1, "sections 없음 — 절마다 세 물음 판정(sections[].questions)을 싣는다"))
        return out + check_review(review, doc=doc, stage=stage)
    for k, sec in enumerate(secs):
        if not isinstance(sec, Mapping):
            out.append(FactProblem("?", k, f"sections[{k}]: 표(dict)여야 함"))
            continue
        tid = str(sec.get("target") or sec.get("target_id") or "").strip()
        head = f"절 {tid or f'sections[{k}]'}"

        def bad(msg: str, tid=tid, k=k, head=head) -> None:
            out.append(FactProblem(tid or "?", k, f"{head}: {msg}"))

        if not tid:
            bad("target 없음 — 판정한 절(카드 id|절 키)을 적는다")
        if not _perspective_ok(sec.get("perspective")):
            bad(f"perspective {sec.get('perspective')!r} — 관점은 {'·'.join(REVIEW_PERSPECTIVES)} 가운데 "
                "부를 때 고른 것")
        qs = sec.get("questions")
        qs = [q for q in qs if isinstance(q, Mapping)] if isinstance(qs, list) else []
        seen = {str(q.get("id") or "") for q in qs}
        missing = [q for q in need if q not in seen]
        if missing:
            bad(f"세 물음 빠짐: {', '.join(missing)} — 절마다 {'·'.join(need)} 셋을 판정한다")
        for q in qs:
            qid = str(q.get("id") or "?")
            ans = str(q.get("answer") or "").strip()
            if ans not in ANSWERS:
                bad(f"{qid} 답 {ans!r} — 답은 {'·'.join(ANSWERS)} 가운데 하나")
            elif ans != "예" and not str(q.get("where") or "").strip():
                bad(f"{qid} 답 「{ans}」에 where(원고 위치) 없음 — 어디가 모자란지 적는다")
    return out + check_review(review, doc=doc, stage=stage)
