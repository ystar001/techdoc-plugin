"""7 safety 트리거 평가 (v1.3.0, 7번째 `plan_stale`은 v1.12-p6 — 결정 E24).

quality_fail · quality_warn_exceeded · card_failures_exceeded
· wall_clock_exceeded · state_corruption · manual_stop · plan_stale

각 함수는 위반 시 reason 문자열을 반환, 아니면 None.
evaluate_all(state, output_dir, quality_report) → reason or None (전체 평가).

`check_plan_stale`은 기획 게이트(`techdoc_core.plan.gate.check_gate`, 단계 autopilot)를 읽기만 한다 —
승인된 기획서가 낡았으면 `plan_stale`, 승인 자체가 없거나 막히면 `plan_not_approved`(시작 거부 사유).
autopilot은 승인을 대신하지 않는다(승인 도장은 사용자의 승인 명령만 찍는다, P0-14).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from techdoc_core.plan.gate import check_gate

STOP_FLAG_FILENAME = "autopilot.stop"
# 자동 정지 트리거 이름(평가 순서와 별개 — 문서 표와 같은 순서). 7번째 = 기획서 낡음.
TRIGGERS = ("quality_fail", "quality_warn_exceeded", "card_failures_exceeded", "wall_clock_exceeded",
            "state_corruption", "manual_stop", "plan_stale")
# 시작 거부 사유(트리거가 아니라 진입 조건) — 승인된 최신 기획서가 없다
PLAN_NOT_APPROVED = "plan_not_approved"


def check_plan_stale(output_dir: Path) -> str | None:
    """기획 게이트 — 통과면 None, 낡음이면 `plan_stale`, 그 밖의 막음(기획서 없음·승인 없음·불완전·설정
    오류)이면 `plan_not_approved`. 우회 인자는 없다."""
    from techdoc_core.qc.config import ConfigError

    try:
        r = check_gate(Path(output_dir), "autopilot")
    except ConfigError:
        return PLAN_NOT_APPROVED
    if r.ok:
        return None
    return "plan_stale" if r.reason == "stale" else PLAN_NOT_APPROVED


def check_quality_fail(quality_report: dict, max_warnings: int) -> str | None:
    """check_quality 결과로 quality_fail / quality_warn_exceeded 평가."""
    if quality_report.get("total_fail", 0) > 0:
        return "quality_fail"
    if quality_report.get("total_warning", 0) > max_warnings:
        return "quality_warn_exceeded"
    return None


def check_card_failures(state: dict, max_failures: int) -> str | None:
    """누적 카드 실패가 max_failures 초과 시 halt."""
    if state.get("consecutive_card_failures", 0) > max_failures:
        return "card_failures_exceeded"
    return None


def check_wall_clock(state: dict) -> str | None:
    """started_at + max_wall_clock_seconds 초과 시 halt."""
    started_at = state.get("started_at")
    config = state.get("config", {})
    max_seconds = config.get("max_wall_clock_seconds", 14400)
    if not started_at:
        return None
    start = datetime.fromisoformat(started_at)
    elapsed = (datetime.now(timezone.utc) - start).total_seconds()
    if elapsed > max_seconds:
        return "wall_clock_exceeded"
    return None


def check_state_corruption(output_dir: Path) -> str | None:
    """writer_state.json·autopilot_state.json parse 또는 schema_version 점검."""
    output_dir = Path(output_dir)

    # writer_state.json (존재 시만)
    ws_path = output_dir / "writer_state.json"
    if ws_path.exists():
        try:
            ws = json.loads(ws_path.read_text(encoding="utf-8"))
            if "schema_version" not in ws:
                return "state_corruption"
        except (OSError, json.JSONDecodeError):
            return "state_corruption"

    # autopilot_state.json (존재 시만)
    as_path = output_dir / "autopilot_state.json"
    if as_path.exists():
        try:
            ap = json.loads(as_path.read_text(encoding="utf-8"))
            if ap.get("schema_version") != "0.1.0":
                return "state_corruption"
        except (OSError, json.JSONDecodeError):
            return "state_corruption"

    return None


def check_manual_stop(output_dir: Path) -> str | None:
    """output/autopilot.stop 파일 존재 시 graceful halt."""
    if (Path(output_dir) / STOP_FLAG_FILENAME).exists():
        return "manual_stop"
    return None


def evaluate_all(state: dict, output_dir: Path, quality_report: dict | None, *,
                 plan: bool = True) -> str | None:
    """7 트리거를 순차 평가. 첫 위반 reason 반환, 아니면 None.

    Priority order: manual_stop → state_corruption → plan_stale(기획 게이트) → wall_clock
                    → card_failures → quality_fail → quality_warn_exceeded.
    `plan=False`는 부르는 쪽이 같은 wake-up에서 기획 게이트를 이미 본 경우(러너 Phase 0 — 겹쳐 셈하지 않음).
    """
    config = state.get("config", {})
    max_warnings = config.get("max_warnings", 10)
    max_card_failures = config.get("max_consecutive_card_failures", 5)

    for check in (
        lambda: check_manual_stop(output_dir),
        lambda: check_state_corruption(output_dir),
        lambda: check_plan_stale(output_dir) if plan else None,
        lambda: check_wall_clock(state),
        lambda: check_card_failures(state, max_card_failures),
    ):
        reason = check()
        if reason:
            return reason

    if quality_report is not None:
        return check_quality_fail(quality_report, max_warnings)

    return None
