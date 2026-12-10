"""다음 chunk 결정 + 단계 선행 관계 (v1.3.0, v1.14에서 단계 여덟로).

stages = {chunk_id: status}.
status ∈ {pending, in_progress, completed, skipped, failed}.

단계 목록·완료 조건은 `done.py` 한 곳. 선행은 바로 앞 단계이고, 건너뜀(skipped)은 만족으로 본다:
  outline → research → write → review → deepdive → edit → quality → render

단계 규칙 묶음(v1.13 k11, 설계 G.2): 서브에이전트를 부르는 chunk(조사·작성·검토·별첨)는 `chunk_brief`로 그 단계의
brief를 얻는다. compile은 같은 규칙 묶음이면 같은 파일·같은 brief_id를 돌려주므로 한 실행의 chunk들(여러 wake-up의 chunk가
같은 brief를 다시 쓴다. (여기서 wake-up을 건너도)같은 brief를 다시 쓴다. 규칙 파일이 실행 중에 바뀌면 새 해시의 brief가 생긴다(qc PLG-brief가
「낡은 규칙으로 씀」으로 가른다).
"""

from __future__ import annotations

from pathlib import Path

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


def brief_stage(chunk_id: str) -> str | None:
    """chunk → 규칙 묶음 단계. 서브에이전트를 부르지 않는 chunk(outline·quality·render)는 None."""
    if chunk_id in ("research", "review"):
        return chunk_id
    if chunk_id in ("write", "deepdive"):  # 별첨도 작성 단계 묶음
        return "write"
    return None


def chunk_brief(output_dir: Path, chunk_id: str):
    """그 chunk의 단계 brief(`techdoc_core.rules.compile.BriefResult`) — 같은 실행이면 같은 파일. 해당 없으면 None."""
    stage = brief_stage(chunk_id)
    if stage is None:
        return None
    from techdoc_core.rules.compile import compile_brief

    return compile_brief(Path(output_dir), stage)


def estimate_remaining_chunks(state: dict) -> int:
    """미완료 chunk 수 (status가 completed·skipped가 아닌 것)."""
    return sum(
        1 for s in state.get("stages", {}).values()
        if s not in ("completed", "skipped")
    )
