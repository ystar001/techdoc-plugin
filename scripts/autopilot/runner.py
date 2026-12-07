"""단일 wake-up 흐름 (v1.3.0).

run_iteration(output_dir, dispatcher) → dict:
  {"status": "done"} 또는
  {"status": "halt", "reason": "..."} 또는
  {"status": "continue", "next_wake_up_seconds": int}

dispatcher 인터페이스: (chunk_id, output_dir) -> {"result", "duration_s", "quality_fail", "quality_warn"}.
result ∈ {"success", "failure", "partial", "rate_limited"}.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from scripts.autopilot import chunks, notify, triggers
from scripts.autopilot import state as state_module
from techdoc_core.plan.gate import PlanGateError, require_plan

__all__ = ["CHUNK_TO_COMMAND_HINT", "default_dispatcher", "run_iteration"]


def _cleanup_lock(output_dir: Path) -> None:
    """autopilot.lock 제거 (완료 또는 halt 시)."""
    lock_path = Path(output_dir) / "autopilot.lock"
    if lock_path.exists():
        with contextlib.suppress(OSError):
            lock_path.unlink()


def _plan_gate_reason(output_dir: Path) -> str | None:
    """`require_plan(…, "autopilot")` — 통과면 None, 막히면 halt 사유(plan_stale | plan_not_approved)."""
    from techdoc_core.qc.config import ConfigError

    try:
        require_plan(output_dir, "autopilot")
    except PlanGateError as e:
        return "plan_stale" if e.result.reason == "stale" else triggers.PLAN_NOT_APPROVED
    except ConfigError:
        return triggers.PLAN_NOT_APPROVED
    return None


def _halt(output_dir: Path, state: dict, reason: str, phase: str) -> dict:
    state_module.mark_halted(state, reason)
    state_module.save_state(output_dir, state)
    notify.append_log(output_dir, f"HALT {phase}: {reason}")
    _cleanup_lock(output_dir)
    return {"status": "halt", "reason": reason}


def _derive_outline(output_dir: Path, state: dict) -> str | None:
    """outline chunk — 승인된 폴더의 목차는 기획서 6절에서 결정적으로 파생한다(`plan_gate outline`, LLM 0회).
    `/techdoc-outline`로 보내지 않는다(승인된 폴더에서 그 명령은 파생 안내만 하므로 같은 chunk가 되풀이됨,
    p6 리뷰 1차 I1). 반환: halt 사유 또는 None."""
    from scripts.plan_gate import write_outline

    try:
        write_outline(output_dir)
    except PlanGateError as e:
        return "plan_stale" if e.result.reason == "stale" else triggers.PLAN_NOT_APPROVED
    except ValueError as e:  # 장 구성이 없는 기획서(덱 단독) — 책 목차를 만들지 않는다
        state_module.update_stage(state, "outline", "skipped")
        notify.append_log(output_dir, f"outline skipped — {e}")
        return None
    state_module.update_stage(state, "outline", "completed")
    notify.append_log(output_dir, "outline derived from plan (plan_gate outline)")
    return None


def run_iteration(
    output_dir: Path,
    dispatcher: Callable[[str, Path], dict] | None,
    *,
    plan_checked: bool = False,
) -> dict:
    """단일 wake-up 처리. 트리거→다음 chunk 결정→dispatcher 호출→state 갱신.

    `plan_checked=True`는 부르는 쪽(`autopilot_step`)이 이번 wake-up의 진입 게이트를 이미 통과했다는 뜻 —
    같은 판정을 다시 셈하지 않는다(리뷰 1차 M7). chunk 작업 뒤의 낡음 검사는 그대로 한다."""
    output_dir = Path(output_dir)
    state = state_module.load_state(output_dir)

    # Phase 0: 기획 게이트(v1.12-p6, 결정 E24) — 승인된 최신 기획서가 없으면 시작·계속하지 않는다.
    # 낡음 = plan_stale, 그 밖의 막음 = plan_not_approved. 재개(resume)도 매 wake-up 이 검사를 다시 거친다.
    if not plan_checked:
        plan_reason = _plan_gate_reason(output_dir)
        if plan_reason:
            return _halt(output_dir, state, plan_reason, "pre-flight")

    # Phase 1: pre-flight triggers (manual_stop·wall_clock·state_corruption·card_failures) — 기획은 Phase 0이 봄
    pre_trigger = triggers.evaluate_all(state, output_dir, quality_report=None, plan=False)
    if pre_trigger:
        state_module.mark_halted(state, pre_trigger)
        state_module.save_state(output_dir, state)
        notify.append_log(output_dir, f"HALT pre-flight: {pre_trigger}")
        _cleanup_lock(output_dir)
        return {"status": "halt", "reason": pre_trigger}

    # Phase 2: 다음 chunk 선택 — outline은 기획서에서 파생하고 바로 다음 chunk로
    next_chunk = chunks.pick_next_chunk(state)
    if next_chunk == "outline":
        reason = _derive_outline(output_dir, state)
        if reason:
            return _halt(output_dir, state, reason, "outline")
        state_module.save_state(output_dir, state)
        next_chunk = chunks.pick_next_chunk(state)
    if next_chunk is None:
        state_module.mark_completed(state)
        state_module.save_state(output_dir, state)
        notify.append_log(output_dir, "complete")
        _cleanup_lock(output_dir)
        return {"status": "done"}

    # Phase 3: dispatcher 호출
    if dispatcher is None:
        notify.append_log(output_dir, f"NO_DISPATCHER chunk={next_chunk} (test mode)")
        return {"status": "continue", "next_wake_up_seconds": 60}

    state_module.update_stage(state, next_chunk, "in_progress")
    state_module.save_state(output_dir, state)
    notify.append_log(output_dir, f"start chunk={next_chunk}")

    start = time.monotonic()
    try:
        dispatch_result = dispatcher(next_chunk, output_dir)
    except Exception as e:  # broad-catch intentional: dispatcher is user code
        notify.append_log(output_dir, f"DISPATCHER_ERROR chunk={next_chunk} err={e}")
        state_module.update_stage(state, next_chunk, "failed")
        state_module.save_state(output_dir, state)
        return {"status": "continue", "next_wake_up_seconds": 60}

    duration = dispatch_result.get("duration_s", int(time.monotonic() - start))
    result_status = dispatch_result.get("result", "success")
    q_fail = dispatch_result.get("quality_fail", 0)
    q_warn = dispatch_result.get("quality_warn", 0)

    # state 갱신
    if result_status == "success":
        state_module.update_stage(state, next_chunk, "completed")
    elif result_status == "failure":
        state_module.update_stage(state, next_chunk, "failed")
    elif result_status == "partial":
        state_module.update_stage(state, next_chunk, "completed")  # 부분 성공도 진행
    elif result_status == "rate_limited":
        state_module.update_stage(state, next_chunk, "pending")  # 다음 wake-up 재시도

    # C2: consecutive_card_failures 갱신
    if result_status == "failure":
        state["consecutive_card_failures"] = state.get("consecutive_card_failures", 0) + 1
    elif result_status == "success":
        state["consecutive_card_failures"] = 0  # 연속 실패 초기화

    state_module.append_wake_up(state, {
        "ts": datetime.now(timezone.utc).isoformat(),
        "chunk": next_chunk,
        "duration_s": duration,
        "result": result_status,
        "quality_fail": q_fail,
        "quality_warn": q_warn,
    })

    # Phase 4: post-dispatch quality 트리거 (quality_fail·quality_warn_exceeded)
    quality_report = {"total_fail": q_fail, "total_warning": q_warn}
    post_trigger = triggers.check_quality_fail(
        quality_report,
        state.get("config", {}).get("max_warnings", 10),
    )
    state_module.save_state(output_dir, state)
    notify.append_log(
        output_dir,
        f"complete chunk={next_chunk} duration={duration}s result={result_status} "
        f"quality(fail={q_fail},warn={q_warn})",
    )

    # chunk 작업 동안 기획서가 바뀌었으면(7번째 트리거) 다음 chunk로 넘어가지 않는다
    post_trigger = post_trigger or triggers.check_plan_stale(output_dir)
    if post_trigger:
        state_module.mark_halted(state, post_trigger)
        state_module.save_state(output_dir, state)
        notify.append_log(output_dir, f"HALT post-quality: {post_trigger}")
        _cleanup_lock(output_dir)
        return {"status": "halt", "reason": post_trigger}

    # Phase 5: 다음 wake-up 시점
    next_wake = 1200 if result_status == "rate_limited" else 60  # 20분 대기(quota) vs 즉시

    return {"status": "continue", "next_wake_up_seconds": next_wake}


# ---------------------------------------------------------------------------
# Chunk → 슬래시 명령 매핑 (메인 loop prompt가 실행)
# ---------------------------------------------------------------------------

CHUNK_TO_COMMAND_HINT: dict[str, str] = {
    "outline": "python -m scripts.plan_gate outline --doc <out> (러너가 직접 — 승인된 기획서 6절에서 파생)",
    "research_A": "/techdoc-research --group A ...",
    "research_B": "/techdoc-research --group B ...",
    "research_C": "/techdoc-research --group C ...",
    "merge_research": "python -m scripts.merge_research + scripts.build_reflist",
    "write_A": "/techdoc-write --group A ...",
    "write_B": "/techdoc-write --group B ...",
    "write_C": "/techdoc-write --group C ...",
    "review": "/techdoc-review ...",
    "deepdive": "/techdoc-deepdive (importance=high 카드 자동 선정, --deep-dive-auto N)",
    "render": "/techdoc-render ...",
}


def default_dispatcher(chunk_id: str, output_dir: Path) -> dict:
    """기본 dispatcher — MVP에서는 hint 반환만 (실제 LLM 작업은 loop prompt가 처리).

    Future v1.3.x: 메인 loop prompt가 이 hint를 받아 슬래시 명령 invoke + result 기록.
    """
    hint = CHUNK_TO_COMMAND_HINT.get(chunk_id, "")
    out = {
        "result": "success",  # MVP — 실제 실행 결과는 loop prompt에서 갱신
        "duration_s": 0,
        "quality_fail": 0,
        "quality_warn": 0,
        "command_hint": hint,
    }
    # 단계 규칙 묶음(k11) — 같은 실행의 chunk는 같은 brief를 다시 쓴다. compile이 실패해도 chunk는 막지 않는다
    # (영수증이 없으면 qc PLG-brief가 경고만 낸다)
    try:
        brief = chunks.chunk_brief(output_dir, chunk_id)
    except Exception as e:  # 규칙 묶음 오류로 autopilot을 멈추지 않는다
        out["brief_error"] = str(e)
    else:
        if brief is not None:
            out["brief_path"] = str(brief.path)
    return out
