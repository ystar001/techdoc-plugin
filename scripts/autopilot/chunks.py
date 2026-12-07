"""다음 chunk 결정 + stage dependency graph (v1.3.0).

stages = {chunk_id: status}.
status ∈ {pending, in_progress, completed, skipped, failed}.

dependency graph (chunk → 의존하는 prerequisite chunks):
  outline           ← (없음)
  research_A·B·C    ← outline
  merge_research    ← 모든 research_*
  write_A·B·C       ← merge_research
  review            ← 모든 write_*
  deepdive          ← review  (deepdive 미요청 시 skipped)
  render            ← deepdive

단계 규칙 묶음(v1.13 k11, 설계 G.2): 서브에이전트를 부르는 chunk(조사·작성·검토·별첨)는 `chunk_brief`로 그 단계의
brief를 얻는다. compile은 같은 규칙 묶음이면 같은 파일·같은 brief_id를 돌려주므로 한 실행의 chunk들(write_A·B·C,
wake-up을 건너도)이 같은 brief를 다시 쓴다. 규칙 파일이 실행 중에 바뀌면 새 해시의 brief가 생긴다(qc PLG-brief가
「낡은 규칙으로 씀」으로 가른다).
"""

from __future__ import annotations

from pathlib import Path

# stage 정의 순서 (의존 만족 시 우선순위)
STAGE_ORDER = (
    "outline",
    "research_A", "research_B", "research_C",
    "merge_research",
    "write_A", "write_B", "write_C",
    "review",
    "deepdive",
    "render",
)


def _is_satisfied(status: str) -> bool:
    return status in ("completed", "skipped")


def _prerequisites(chunk_id: str, all_stages: list[str]) -> list[str]:
    """chunk_id의 prerequisite 목록 (현재 보고서의 stages 중에서)."""
    if chunk_id == "outline":
        return []
    if chunk_id.startswith("research_"):
        return ["outline"]
    if chunk_id == "merge_research":
        return [s for s in all_stages if s.startswith("research_")]
    if chunk_id.startswith("write_"):
        return ["merge_research"]
    if chunk_id == "review":
        return [s for s in all_stages if s.startswith("write_")]
    if chunk_id == "deepdive":
        return ["review"]
    if chunk_id == "render":
        # deepdive가 skipped면 _is_satisfied가 True라 흐름 유지 (F9-i)
        return ["deepdive"]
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
    """chunk → 규칙 묶음 단계. 서브에이전트를 부르지 않는 chunk(outline·merge_research·render)는 None."""
    if chunk_id.startswith("research_"):
        return "research"
    if chunk_id.startswith("write_") or chunk_id == "deepdive":  # 별첨도 작성 단계 묶음
        return "write"
    if chunk_id == "review":
        return "review"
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
