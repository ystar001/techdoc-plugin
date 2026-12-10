"""Autopilot 6 safety 트리거 회귀."""

from __future__ import annotations

import json


def test_quality_fail_trigger_returns_reason(tmp_path):
    from scripts.autopilot.triggers import check_quality_fail

    quality_report = {"total_fail": 1, "total_warning": 0}
    reason = check_quality_fail(quality_report, max_warnings=10)
    assert reason == "quality_fail"


def test_quality_fail_trigger_no_match_when_zero(tmp_path):
    from scripts.autopilot.triggers import check_quality_fail

    reason = check_quality_fail({"total_fail": 0, "total_warning": 0}, max_warnings=10)
    assert reason is None


def test_quality_warn_exceeded_trigger(tmp_path):
    from scripts.autopilot.triggers import check_quality_fail

    reason = check_quality_fail({"total_fail": 0, "total_warning": 11}, max_warnings=10)
    assert reason == "quality_warn_exceeded"


def test_quality_warn_within_threshold(tmp_path):
    from scripts.autopilot.triggers import check_quality_fail

    reason = check_quality_fail({"total_fail": 0, "total_warning": 10}, max_warnings=10)
    assert reason is None  # 10 == 10 (초과 아님)


def _ws_with_failed(tmp_path, n: int) -> None:
    import json

    cards = [{"id": f"9.1.{i}", "status": "failed"} for i in range(n)] + [{"id": "9.2.1", "status": "done"}]
    (tmp_path / "writer_state.json").write_text(
        json.dumps({"schema_version": "0.2.0", "section_states": {"9": {"cards": cards}}}), encoding="utf-8")


def test_card_failures_exceeded(tmp_path):
    """v1.14: 값은 writer_state.json의 실패 카드 수."""
    from scripts.autopilot.triggers import check_card_failures

    _ws_with_failed(tmp_path, 6)
    assert check_card_failures(tmp_path, max_failures=5) == "card_failures_exceeded"


def test_card_failures_within_threshold(tmp_path):
    from scripts.autopilot.triggers import check_card_failures

    _ws_with_failed(tmp_path, 5)
    assert check_card_failures(tmp_path, max_failures=5) is None
    assert check_card_failures(tmp_path / "없음", max_failures=0) is None  # writer_state 없음 = 0


def test_wall_clock_exceeded():
    from datetime import datetime, timedelta, timezone

    from scripts.autopilot.triggers import check_wall_clock

    long_ago = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
    state = {"started_at": long_ago, "config": {"max_wall_clock_seconds": 14400}}  # 4h
    reason = check_wall_clock(state)
    assert reason == "wall_clock_exceeded"


def test_wall_clock_within_budget():
    from datetime import datetime, timedelta, timezone

    from scripts.autopilot.triggers import check_wall_clock

    recent = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    state = {"started_at": recent, "config": {"max_wall_clock_seconds": 14400}}
    reason = check_wall_clock(state)
    assert reason is None


def test_state_corruption_when_no_schema_version(tmp_path):
    from scripts.autopilot.triggers import check_state_corruption

    writer_state_path = tmp_path / "writer_state.json"
    writer_state_path.write_text('{"section_states": {}}', encoding="utf-8")  # no schema_version
    reason = check_state_corruption(tmp_path)
    assert reason == "state_corruption"


def test_state_corruption_when_writer_state_parse_fails(tmp_path):
    from scripts.autopilot.triggers import check_state_corruption

    (tmp_path / "writer_state.json").write_text("not valid json", encoding="utf-8")
    reason = check_state_corruption(tmp_path)
    assert reason == "state_corruption"


def test_state_corruption_passes_when_valid(tmp_path):
    from scripts.autopilot.triggers import check_state_corruption

    (tmp_path / "writer_state.json").write_text(
        json.dumps({"schema_version": "0.1.0", "section_states": {}}),
        encoding="utf-8",
    )
    reason = check_state_corruption(tmp_path)
    assert reason is None


def test_state_corruption_skips_when_writer_state_missing(tmp_path):
    """outline 단계 전에는 writer_state.json이 없음 — 정상."""
    from scripts.autopilot.triggers import check_state_corruption

    assert check_state_corruption(tmp_path) is None


def test_manual_stop_detected(tmp_path):
    from scripts.autopilot.triggers import check_manual_stop

    (tmp_path / "autopilot.stop").write_text("", encoding="utf-8")
    reason = check_manual_stop(tmp_path)
    assert reason == "manual_stop"


def test_manual_stop_not_detected(tmp_path):
    from scripts.autopilot.triggers import check_manual_stop

    assert check_manual_stop(tmp_path) is None


def test_evaluate_all_returns_first_trigger_found(tmp_path):
    """모든 트리거를 순회. 첫 번째 위반 반환."""
    from scripts.autopilot.triggers import evaluate_all

    (tmp_path / "autopilot.stop").write_text("", encoding="utf-8")
    state = {
        "started_at": (
            __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            .isoformat()
        ),
        "config": {"max_wall_clock_seconds": 14400, "max_warnings": 10, "max_consecutive_card_failures": 5},
    }
    quality_report = {"total_fail": 0, "total_warning": 0}
    reason = evaluate_all(state, tmp_path, quality_report)
    # manual_stop 또는 다른 위반 — 최소 1개 발견됨
    assert reason is not None


def test_evaluate_all_returns_none_when_clean(tmp_path, approved_plan):
    """모든 트리거 통과."""
    from datetime import datetime, timezone

    from scripts.autopilot.triggers import evaluate_all

    approved_plan(tmp_path)  # v1.12-p6: 7번째 트리거 plan_stale — 승인된 최신 기획서여야 통과(결정 E24)

    state = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "config": {"max_wall_clock_seconds": 14400, "max_warnings": 10, "max_consecutive_card_failures": 5},
    }
    quality_report = {"total_fail": 0, "total_warning": 0}
    reason = evaluate_all(state, tmp_path, quality_report)
    assert reason is None
