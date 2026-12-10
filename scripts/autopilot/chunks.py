"""다음 chunk 결정 + 단계 선행 관계 (v1.3.0, v1.14에서 단계 여덟로).

stages = {chunk_id: status}.
status ∈ {pending, in_progress, completed, skipped, failed}.

단계 목록·완료 조건은 `done.py` 한 곳. 선행은 바로 앞 단계이고, 건너뜀(skipped)은 만족으로 본다:
  outline → research → write → review → deepdive → edit → quality → render

단계 규칙 묶음(brief)은 러너가 만들지 않는다 — v1.14부터 러너는 단계의 슬래시 명령을 내보내고, 각 명령이 스스로
`compile_brief`를 부른다(같은 규칙 묶음이면 같은 파일·같은 brief_id). 옛 `chunk_brief`·`brief_stage`는 지웠다.
"""

from __future__ import annotations

from scripts.autopilot import done

STAGE_ORDER = done.STAGE_ORDER


def _is_satisfied(status: str) -> bool:
    return status in ("completed", "skipped")


def _prerequisites(chunk_id: str, all_stages: list[str]) -> list[str]:
    """chunk_id의 선행 — 현재 보고서의 stages 중 바로 앞 단계(없는 단계는 건너뛰고 그 앞)."""
    if chunk_id not in STAGE_ORDER:
        return []
    i = STAGE_ORDER.index(chunk_id)
    for prev in reversed(STAGE_ORDER[:i]):
        if prev in all_stages:
            return [prev]
    return []


def pick_next_chunk(state: dict) -> str | None:
    """다음 실행할 chunk를 stage_order 순서로 탐색.

    Returns chunk_id 또는 None (모든 stage 완료/스킵)."""
    stages = state.get("stages", {})
    all_stage_ids = list(stages.keys())
    for chunk_id in STAGE_ORDER:
        if chunk_id not in stages:
            continue
        status = stages[chunk_id]
        if status in ("completed", "skipped"):
            continue
        # pending or in_progress or failed → prerequisites 점검
        prereqs = _prerequisites(chunk_id, all_stage_ids)
        if all(_is_satisfied(stages.get(p, "pending")) for p in prereqs):
            return chunk_id
    return None


def estimate_remaining_chunks(state: dict) -> int:
    """미완료 chunk 수 (status가 completed·skipped가 아닌 것)."""
    return sum(
        1 for s in state.get("stages", {}).values()
        if s not in ("completed", "skipped")
    )
