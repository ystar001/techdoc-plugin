"""편집 판정 파일 꼴과 넘길 지적 가르기 (v1.14 Task 2).

reviewer가 `<out>/edit/edit_review_r<N>.json`에 쓴 판정을 결정론으로 확인한다 — 꼴(pydantic)·훑음 빠짐·
인용 확인. LLM 호출 0회.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.edit import EDIT_DIR
from techdoc_core.edit.inventory import card_figures, card_summaries
from techdoc_core.edit.preserve import bare_value, bare_values, card_text, list_ordinals, numbers_in

EDIT_KINDS = ("figure", "term", "production_word", "variant", "summary_condition")
FIGURE_VERDICTS = ("판단 있음", "짜임 옮김", "값 옮김", "설명 없음")
SUMMARY_VERDICTS = ("조건 보존", "조건 빠짐")
TERM_VERDICTS = ("풀림", "늦은 풀이", "풀이 없음", "사전 지식 안")
VARIANT_VERDICTS = ("같은 개념", "다른 개념")
# 판정이 이것이면 같은 자리의 지적이 있어야 한다(판정과 지적이 따로 놀지 않게, Task 8c)
TERM_FAULTS = ("늦은 풀이", "풀이 없음")
FIGURE_FAULTS = ("짜임 옮김", "값 옮김")


class EditInput(BaseModel):
    card_id: str
    sha256: str


class FigureJudgement(BaseModel):
    card_id: str
    figure: str
    verdict: Literal[FIGURE_VERDICTS]
    quote: str = ""


class SummaryJudgement(BaseModel):
    card_id: str
    verdict: Literal[SUMMARY_VERDICTS]
    missing: str | None = None
    where: str | None = None


class TermJudgement(BaseModel):
    card_id: str
    term: str
    # 옛 판정 파일 호환으로 Optional — 후보 훑음에서는 verdict 없는 항목을 판정 안 된 것으로 센다(Task 8c)
    verdict: Literal[TERM_VERDICTS] | None = None
    quote: str = ""
    why: str = ""
    gloss: str = ""


class VariantJudgement(BaseModel):
    group: list[str]
    verdict: Literal[VARIANT_VERDICTS]
    standard: str = ""


class FigureSentenceJudgement(BaseModel):
    card_id: str
    figure: str
    sentence: str
    verdict: Literal[FIGURE_VERDICTS]


class EditFinding(BaseModel):
    id: str
    kind: Literal[EDIT_KINDS]
    target: str  # 카드 id
    quote: str
    why: str
    fix: str
    severity: Literal["high", "medium", "low"] = "high"
    reraise_of: str = ""  # 앞 회차 dropped 지적을 다시 낸 것이면 그 id(Task 8e) — 비면 handoff에 싣지 않는다


class EditReview(BaseModel):
    round: int
    inputs: list[EditInput] = []
    figures: list[FigureJudgement] = []
    summaries: list[SummaryJudgement] = []
    terms: list[TermJudgement] = []
    variants: list[VariantJudgement] = []
    figure_sentences: list[FigureSentenceJudgement] = []
    findings: list[EditFinding] = []


def edit_review_path(out_dir: Path, round_no: int) -> Path:
    return Path(out_dir) / EDIT_DIR / f"edit_review_r{round_no}.json"


def handoff_path(out_dir: Path, round_no: int) -> Path:
    return Path(out_dir) / EDIT_DIR / f"handoff_r{round_no}.json"


def coverage_targets(out_dir: Path, round_no: int, cards: dict[str, dict]) -> list[str]:
    """훑음 대상 카드 — reviewer가 쓴 inputs와 무관하게 정한다.

    1회차는 cards/의 모든 카드. 2회차부터는 직전 회차 handoff의 지적 대상 카드(작성자가 고친 카드)와 넘기지 않은
    지적(dropped)의 대상 카드,
    직전 handoff가 없거나 못 읽으면 모든 카드.
    """
    if round_no >= 2:
        prev = handoff_path(out_dir, round_no - 1)
        try:
            data = json.loads(prev.read_text(encoding="utf-8"))
            tg = {str(f["target"]) for f in data["findings"]}
            # 넘기지 않은 지적(dropped)의 대상 카드도 — 2회차가 까닭을 피한 꼴로 다시 낼 수 있게(Task 8c 리뷰)
            tg |= {str(d["target"]) for d in data.get("dropped") or [] if isinstance(d, dict) and d.get("target")}
            return [cid for cid in cards if cid in tg]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return list(cards)


_CAPTION_NO = re.compile(rf"{CAPTION_KINDS}\s*[\dA-Za-z][0-9A-Za-z.\-]*")


def _caption_judged(card: dict, name: str, labels: set[str]) -> bool:
    """카드 `figures[i]`·`diagrams[i]` 칸 도표를 독자에게 보이는 캡션 번호(「그림 C1.2-1」)로 판정했는가 —
    판정 라벨이 캡션 번호 꼴이고 그 칸의 캡션에 글자 그대로 있으면 덮은 것으로 본다(Task 8b)."""
    m = re.fullmatch(r"(figures|diagrams)\[(\d+)\]", name)
    if not m:
        return False
    items = card.get(m.group(1)) or []
    i = int(m.group(2))
    cap = _squash(str(items[i].get("caption") or "")) if i < len(items) and isinstance(items[i], dict) else ""
    return any(_CAPTION_NO.fullmatch(_squash(lb)) and re.search(
        rf"(?<![0-9A-Za-z.\-]){re.escape(_squash(lb))}(?![0-9A-Za-z\-]|\.\d)", cap) for lb in labels if cap)


def missing_coverage(review: EditReview, cards: dict[str, dict], targets: list[str],
                     candidates: dict | None = None) -> list[str]:
    """훑음에서 빠진 `카드 id·도표` 줄 목록 — 대상 `targets`는 디스크 카드에서 정한다(coverage_targets).

    후보 파일(`candidates_r<N>.json`, Task 8c)이 있으면 후보마다 판정이 있어야 한다 — 용어(카드+낱말, verdict 있음)·
    여러 낱말(묶음 낱말이 겹치는 판정)·도표 겹침(카드+도표+문장 포함 관계). 없으면 옛 흐름(도표·핵심요약만).
    판정이 결함(늦은 풀이·풀이 없음·같은 개념·짜임 옮김·값 옮김)인데 같은 자리 지적이 없어도 빠짐으로 센다."""
    ids = targets
    figs = {(j.card_id, j.figure) for j in review.figures}
    sums = {j.card_id for j in review.summaries}
    out: list[str] = []
    for cid in ids:
        card = cards.get(cid)
        if card is None:
            continue
        for name in card_figures(card):
            if (cid, name) not in figs and not _caption_judged(card, name, {lb for c, lb in figs if c == cid}):
                out.append(f"{cid}·{name}")
        for _s in card_summaries({**card, "card_id": cid}):
            if cid not in sums:
                out.append(f"{cid}·핵심요약")
    if candidates:
        out += _missing_candidates(review, cards, set(ids), candidates)
    out += _unmatched_verdicts(review, candidates)
    return out


def _tkey(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def _short(s: str, n: int = 40) -> str:
    s = _squash(s)
    return s if len(s) <= n else s[:n] + "…"


def _same_figure(cards: dict[str, dict], cid: str, cand: str, judged: str) -> bool:
    if _squash(cand) == _squash(judged):
        return True
    card = cards.get(cid)
    return bool(card) and (_caption_judged(card, cand, {judged}) or _caption_judged(card, judged, {cand}))


def _contains_either(a: str, b: str) -> bool:
    a, b = _squash(a), _squash(b)
    return bool(a) and bool(b) and (a in b or b in a)


def _missing_candidates(review: EditReview, cards: dict[str, dict], ids: set[str], cands: dict) -> list[str]:
    out: list[str] = []
    judged_terms = {(j.card_id, _tkey(j.term)) for j in review.terms if j.verdict is not None}
    for c in cands.get("terms") or []:
        if c.get("glossed_at_first"):   # 처음 자리에서 풀린 후보는 판정을 강제하지 않는다(파일엔 남김, Task 8c 리뷰)
            continue
        cid, term = str(c.get("card_id", "")), str(c.get("term", ""))
        if cid in ids and (cid, _tkey(term)) not in judged_terms:
            out.append(f"{cid}·용어 {term}")
    for c in cands.get("variants") or []:
        group = {str(w) for w in c.get("group") or []}
        if group and not any(group & set(j.group) for j in review.variants):
            out.append("여러 낱말·" + "/".join(str(w) for w in c.get("group") or []))
    for c in cands.get("figure_overlaps") or []:
        cid, fig, sent = str(c.get("card_id", "")), str(c.get("figure", "")), str(c.get("sentence", ""))
        if cid in ids and not any(j.card_id == cid and _same_figure(cards, cid, fig, j.figure)
                                  and _contains_either(j.sentence, sent) for j in review.figure_sentences):
            out.append(f"{cid}·{fig} 문장 「{_short(sent)}」")
    return out


def glossed_disagreements(review: EditReview, cands: dict | None) -> int:
    """스크립트가 첫 자리 미풀림으로 본 후보를 검토자가 「풀림」으로 판정한 수 — 막지 않고 알리기만 한다."""
    if not cands:
        return 0
    unglossed = {(str(c.get("card_id", "")), _tkey(str(c.get("term", ""))))
                 for c in cands.get("terms") or [] if not c.get("glossed_at_first")}
    return sum(1 for j in review.terms if j.verdict == "풀림" and (j.card_id, _tkey(j.term)) in unglossed)


def ledger_violations(review: EditReview, book, skip: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """여러 낱말 「같은 개념」 판정의 표준 낱말이 용어 대장을 어긴 줄(Task 8d) — 묶음에 대장 표준 용어가 있는데
    `standard`가 그 용어가 아님, 또는 `standard`가 대장이 버린 꼴(뜻 한정 없는 버릴 동의어). 대장이 없으면 빈 목록.
    낱말은 띄어쓰기를 접어 견준다(「의미검색」도 대장 용어 「의미 검색」의 자리). `skip`은 V93과 같게 버린 말에서
    빼는 낱말(standard 모드 외래어 변형 — `ledger_skip_words`)."""
    if book is None:
        return []
    terms = {_tkey(t): t for t in book.terms}
    rejected = {_tkey(r.word): t.term for t in book.terms.values() for r in t.rejected
                if not r.only_in_sense and r.word not in skip}
    out: list[str] = []
    for j in review.variants:
        if j.verdict != "같은 개념":
            continue
        words = "/".join(w for w in dict.fromkeys(j.group) if w)
        led = list(dict.fromkeys(terms[_tkey(w)] for w in j.group if _tkey(w) in terms))
        std = _tkey(j.standard)
        if led and std not in {_tkey(t) for t in led}:
            out.append(f"여러 낱말·{words} — 묶음에 용어 대장 표준 용어 「{'」·「'.join(led)}」가 있는데 "
                       f"standard가 「{j.standard}」(대장 용어를 표준으로)")
        elif not led and std in rejected:
            out.append(f"여러 낱말·{words} — standard 「{j.standard}」는 용어 대장이 버린 꼴"
                       f"(표준 「{rejected[std]}」)")
    return out


def ledger_skip_words(standard_mode: bool) -> set[str]:
    """V93이 버린 말 대조에서 빼는 낱말 — V93의 `_ledger_skip_words`를 그대로 부른다(standard 모드만 외래어 변형)."""
    from types import SimpleNamespace

    from techdoc_core.qc.gates.terms import _ledger_skip_words

    return _ledger_skip_words(SimpleNamespace(standard=object() if standard_mode else None))


def prior_knowledge_without_why(review: EditReview) -> int:
    """「사전 지식 안」 판정 가운데 `why`(기획서 2절 독자 사전 지식 근거)가 빈 수 — 막지 않고 알리기만(Task 8d)."""
    return sum(1 for j in review.terms if j.verdict == "사전 지식 안" and not j.why.strip())


def term_words_of(finding: dict, review: EditReview | None) -> list[str]:
    """term 지적이 가리키는 용어 — 같은 판정 파일에서 같은 카드의 결함 판정(늦은 풀이·풀이 없음) 용어 가운데 quote가
    품은 것. 없으면 quote가 낱말 하나 꼴(문장 아님)일 때 그 낱말(Task 8d)."""
    q = _tkey(str(finding.get("quote", "")))
    words = []
    if review is not None:
        words = [j.term for j in review.terms if j.card_id == str(finding.get("target"))
                 and j.verdict in TERM_FAULTS and _tkey(j.term) and _tkey(j.term) in q]
    if not words:
        raw = _squash(str(finding.get("quote", "")))
        sentence = bool(re.search(r"[.!?]$", raw)) or (len(raw.split()) >= 2 and raw.endswith("다"))
        if raw and len(raw) <= 20 and not sentence:
            words = [raw]
    return list(dict.fromkeys(words))


def _surfaces_of(candidates: dict | None) -> dict[tuple[str, str], list[str]]:
    """(카드, 후보 용어 _tkey) → 원고 글자 `surface` 목록(Task 8e). 옛 후보 파일(surface 없음)은 빈 표."""
    out: dict[tuple[str, str], list[str]] = {}
    for c in (candidates or {}).get("terms") or []:
        if isinstance(c, dict) and c.get("surface"):
            out[(str(c.get("card_id", "")), _tkey(str(c.get("term", ""))))] = [str(x) for x in c["surface"] if x]
    return out


def _unmatched_verdicts(review: EditReview, candidates: dict | None = None) -> list[str]:
    """결함 판정에 같은 자리 지적이 없는 줄 — 같은 카드·같은 kind·quote가 그 낱말/문장을 품는지로 맞춘다.
    용어는 판정 용어 글자 또는 그 후보가 원고에 나온 글자(`surface`, 「p 값」 후보의 `p=`) 가운데 하나가 quote에
    있으면 짝이다(Task 8e — 후보 이름이 원고 글자와 다른 통계·단위·기호)."""
    surf = _surfaces_of(candidates)
    out: list[str] = []
    by_kind: dict[str, list[EditFinding]] = {}
    for f in review.findings:
        by_kind.setdefault(f.kind, []).append(f)
    for j in review.terms:
        keys = [_tkey(j.term), *(_tkey(x) for x in surf.get((j.card_id, _tkey(j.term)), []))]
        if j.verdict in TERM_FAULTS and not any(
                f.target == j.card_id and any(k and k in _tkey(f.quote) for k in keys)
                for f in by_kind.get("term", [])):
            out.append(f"{j.card_id}·용어 {j.term} — 「{j.verdict}」 판정에 term 지적 없음")
    for j in review.variants:
        words = [w for w in dict.fromkeys(j.group) if w]
        if j.verdict != "같은 개념" or len(words) < 2:
            continue
        odd = [w for w in words if w != j.standard] if j.standard in words else words
        if not any(_tkey(w) in _tkey(f.quote) for f in by_kind.get("variant", []) for w in odd):
            out.append("여러 낱말·" + "/".join(words) + " — 「같은 개념」 판정에 variant 지적 없음")
    for j in review.figure_sentences:
        if j.verdict in FIGURE_FAULTS and not any(
                f.target == j.card_id and _contains_either(f.quote, j.sentence) for f in by_kind.get("figure", [])):
            out.append(f"{j.card_id}·{j.figure} 문장 「{_short(j.sentence)}」 — 「{j.verdict}」 판정에 figure 지적 없음")
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _dropped(f: EditFinding, why: str) -> dict:
    return {"id": f.id, "target": f.target, "kind": f.kind, "quote": f.quote, "fix": f.fix, "why": why}


def split_findings(review: EditReview, cards: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """(넘길 지적, 넘기지 않는 지적 `{id, target, kind, quote, fix, why}`) — 인용이 카드 글에 없거나 fix가 원고에
    없는 수치를 더하면 뺀다. 뺀 지적도 전문을 남겨 다음 회차 검토자가 까닭을 피한 꼴로 다시 낼 수 있게 한다(Task 8c)."""
    keep: list[dict] = []
    dropped: list[dict] = []
    for f in review.findings:
        card = cards.get(f.target)
        if card is None:
            dropped.append(_dropped(f, f"대상 카드 {f.target!r}가 없음"))
            continue
        text = card_text(card)
        if not f.quote.strip() or _squash(f.quote) not in _squash(text):
            dropped.append(_dropped(f, "인용이 대상 카드의 글에 글자 그대로 없음"))
            continue
        have = bare_values(text, exclude_years=True)
        ords = list_ordinals(f.fix)   # 목록·차례 번호(「번호 목록(1~3)」)는 수치가 아니다(Task 8e)
        new = sorted(n for n in numbers_in(f.fix, exclude_years=True) - numbers_in(text, exclude_years=True)
                     if bare_value(n) not in have and bare_value(n) not in ords)
        if new:
            dropped.append(_dropped(f, "fix에 원고에 없는 수치가 있음: " + ", ".join(new)))
            continue
        keep.append(f.model_dump(exclude=None if f.reraise_of else {"reraise_of"}))
    return keep, dropped
