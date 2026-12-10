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
from techdoc_core.edit.preserve import bare_value, bare_values, card_text, numbers_in

EDIT_KINDS = ("figure", "term", "production_word", "variant", "summary_condition")
FIGURE_VERDICTS = ("판단 있음", "짜임 옮김", "값 옮김", "설명 없음")
SUMMARY_VERDICTS = ("조건 보존", "조건 빠짐")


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
    quote: str = ""
    why: str = ""
    gloss: str = ""


class EditFinding(BaseModel):
    id: str
    kind: Literal[EDIT_KINDS]
    target: str  # 카드 id
    quote: str
    why: str
    fix: str
    severity: Literal["high", "medium", "low"] = "high"


class EditReview(BaseModel):
    round: int
    inputs: list[EditInput] = []
    figures: list[FigureJudgement] = []
    summaries: list[SummaryJudgement] = []
    terms: list[TermJudgement] = []
    findings: list[EditFinding] = []


def edit_review_path(out_dir: Path, round_no: int) -> Path:
    return Path(out_dir) / EDIT_DIR / f"edit_review_r{round_no}.json"


def handoff_path(out_dir: Path, round_no: int) -> Path:
    return Path(out_dir) / EDIT_DIR / f"handoff_r{round_no}.json"


def coverage_targets(out_dir: Path, round_no: int, cards: dict[str, dict]) -> list[str]:
    """훑음 대상 카드 — reviewer가 쓴 inputs와 무관하게 정한다.

    1회차는 cards/의 모든 카드. 2회차부터는 직전 회차 handoff의 지적 대상 카드(작성자가 고친 카드),
    직전 handoff가 없거나 못 읽으면 모든 카드.
    """
    if round_no >= 2:
        prev = handoff_path(out_dir, round_no - 1)
        try:
            data = json.loads(prev.read_text(encoding="utf-8"))
            tg = {str(f["target"]) for f in data["findings"]}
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


def missing_coverage(review: EditReview, cards: dict[str, dict], targets: list[str]) -> list[str]:
    """훑음에서 빠진 `카드 id·도표` 줄 목록 — 대상 `targets`는 디스크 카드에서 정한다(coverage_targets)."""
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
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def split_findings(review: EditReview, cards: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """(넘길 지적, 넘기지 않는 지적 `{id, why}`) — 인용이 카드 글에 없거나 fix가 원고에 없는 수치를 더하면 뺀다."""
    keep: list[dict] = []
    dropped: list[dict] = []
    for f in review.findings:
        card = cards.get(f.target)
        if card is None:
            dropped.append({"id": f.id, "why": f"대상 카드 {f.target!r}가 없음"})
            continue
        text = card_text(card)
        if not f.quote.strip() or _squash(f.quote) not in _squash(text):
            dropped.append({"id": f.id, "why": "인용이 대상 카드의 글에 글자 그대로 없음"})
            continue
        have = bare_values(text, exclude_years=True)
        new = sorted(n for n in numbers_in(f.fix, exclude_years=True) - numbers_in(text, exclude_years=True) if bare_value(n) not in have)
        if new:
            dropped.append({"id": f.id, "why": "fix에 원고에 없는 수치가 있음: " + ", ".join(new)})
            continue
        keep.append(f.model_dump())
    return keep, dropped
