"""Chunk 결정 + 단계 선행 관계 회귀 (v1.14: 단계 여덟, 선행은 바로 앞 단계)."""

from __future__ import annotations

from scripts.autopilot.chunks import STAGE_ORDER, _prerequisites, pick_next_chunk


def _state(**over: str) -> dict:
    stages = {s: "pending" for s in STAGE_ORDER}
    stages.update(over)
    return {"stages": stages}


def test_pick_next_chunk_outline_first():
    assert pick_next_chunk(_state()) == "outline"


def test_pick_next_chunk_research_after_outline():
    assert pick_next_chunk(_state(outline="completed")) == "research"


def test_pick_next_chunk_write_after_research():
    assert pick_next_chunk(_state(outline="completed", research="completed")) == "write"


def test_pick_next_chunk_review_after_write():
    st = _state(outline="completed", research="completed", write="completed")
    assert pick_next_chunk(st) == "review"


def test_pick_next_chunk_deepdive_after_review():
    st = _state(outline="completed", research="completed", write="completed", review="completed")
    assert pick_next_chunk(st) == "deepdive"


def test_skipped_counts_as_satisfied():
    """review·deepdive가 skipped면 edit로 넘어간다."""
    st = _state(outline="completed", research="completed", write="completed",
                review="skipped", deepdive="skipped")
    assert pick_next_chunk(st) == "edit"


def test_render_last():
    st = _state(**{s: "completed" for s in STAGE_ORDER if s != "render"})
    assert pick_next_chunk(st) == "render"


def test_pick_next_chunk_none_when_all_done():
    assert pick_next_chunk(_state(**{s: "completed" for s in STAGE_ORDER})) is None


def test_failed_stage_is_retried_before_later_ones():
    st = _state(outline="completed", research="failed")
    assert pick_next_chunk(st) == "research"


def test_prerequisite_is_previous_stage():
    all_ids = list(STAGE_ORDER)
    assert _prerequisites("outline", all_ids) == []
    assert _prerequisites("deepdive", all_ids) == ["review"]
    assert _prerequisites("render", all_ids) == ["quality"]


def test_prerequisite_skips_missing_stage():
    assert _prerequisites("edit", ["outline", "research", "write", "edit"]) == ["write"]


def test_stage_order_has_deepdive_between_review_and_render():
    assert STAGE_ORDER.index("review") < STAGE_ORDER.index("deepdive") < STAGE_ORDER.index("render")
