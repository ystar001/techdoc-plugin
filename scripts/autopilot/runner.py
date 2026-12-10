"""단일 wake-up 흐름 (v1.3.0, v1.14에서 「내보내고, 다음에 산출물로 판정」 규약 — 설계 10.2).

run_iteration(output_dir) → dict, 꼴 넷:
  {"status": "run", "stage", "command", "attempt"}  — 세션이 command(슬래시 명령)를 실제로 실행한다
  {"status": "continue", "next_wake_up_seconds": int}
  {"status": "done"}
  {"status": "halt", "reason": ..., ["stage", "detail"]}

차례: 기획 게이트·멈춤 조건 → 진행 중(in_progress) 단계가 있으면 산출물로 판정(`done.stage_done`) — 완료면
completed·실패 수 0, 아니면 실패 수 +1(MAX_STAGE_ATTEMPTS에 닿으면 halt `stage_failures_exceeded`), 아니면 같은
명령을 다시 내보냄 → 다음 단계: outline은 기획서에서 직접 파생, quality는 `run_quality_check` 트리거로 거른 뒤 `/techdoc-qc`를 내보냄, 나머지는
in_progress·시작 시각 기록 뒤 run. 완료는 세션의 「했다」가 아니라 디스크 산출물로만 정한다.
기획 승인은 사용자 전용 — 러너는 승인 명령을 내보내거나 승인 파일을 만들지 않는다.
"""

from __future__ import annotations

import contextlib
import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from scripts.autopilot import chunks, commands, done, notify, triggers
from scripts.autopilot import state as state_module
from techdoc_core.plan.gate import PlanGateError, require_plan

__all__ = ["MAX_STAGE_ATTEMPTS", "record_halt", "run_iteration"]

# 같은 단계를 내보냈는데 산출물이 이만큼 안 나오면 멈춘다
MAX_STAGE_ATTEMPTS = 3
# 별첨 뒤 참고문헌을 러너가 다시 만들었는데 KeyRef가 버려짐(build_reflist 종료 2와 같은 뜻) — 사람이 고칠 것
REFLIST_SKIPPED = "reflist_skipped"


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


def record_halt(output_dir: Path, state: dict, reason: str, phase: str, *,
                stage: str | None = None, detail: str | None = None) -> dict:
    """멈춤 기록 — halt_reason·까닭·멈춘 단계 저장, 로그 한 줄, 잠금 해제. `autopilot_step`의 게이트 막음도 쓴다."""
    state_module.mark_halted(state, reason)
    state["halt_detail"] = detail
    state["halt_stage"] = stage
    state_module.save_state(output_dir, state)
    notify.append_log(output_dir, f"HALT {phase}: {reason}" + (f" — {detail}" if detail else ""))
    _cleanup_lock(output_dir)
    res = {"status": "halt", "reason": reason}
    if stage:
        res["stage"] = stage
    if detail:
        res["detail"] = detail
    return res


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




def _rebuild_reflist(output_dir: Path) -> str | None:
    """deepdive 뒤 참고문헌 다시 만들기 — 러너가 `build_reflist`를 직접(outline의 `plan_gate outline`과 같은 꼴,
    LLM 0회). 문서 유형은 기존 `reference_list.json`의 것. 반환: 버려진 KeyRef가 있으면 halt 까닭, 아니면 None."""
    from scripts.build_reflist import build_reflist

    path = output_dir / "reference_list.json"
    old = done._read_json(path) if path.is_file() else None
    old = old if isinstance(old, dict) else {}
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = build_reflist(output_dir / "KeyRef", str(old.get("document_type") or "기술보고서"))
    except (FileNotFoundError, ValueError) as e:
        return f"build_reflist 실패: {' '.join(str(e).split())}"
    meta = result["_meta"]
    old_meta = old.get("_meta") if isinstance(old.get("_meta"), dict) else {}
    # 사용자가 --allow-skip으로 일부러 뺀 것은 그 파일들 그대로일 때만 이어받는다
    if old_meta.get("allow_skip") and set(meta["skipped_files"]) <= set(old_meta.get("skipped_files") or []):
        meta["allow_skip"] = True
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    notify.append_log(output_dir, f"deepdive: build_reflist 다시 — refs {result['total_refs']}, "
                                  f"skipped {meta['skipped']}")
    if meta["skipped"] and not meta.get("allow_skip"):
        return (f"별첨 뒤 참고문헌에서 KeyRef {meta['skipped']}건이 빠짐(build_reflist 종료 2와 같음): "
                f"{', '.join(meta['skipped_files'][:10])} — KeyRef를 고친 뒤 재개하거나, 일부러 뺀다면 "
                "python -m scripts.build_reflist … --allow-skip 뒤 재개")
    return None


def _wake(state: dict, stage: str, result: str, **extra) -> None:
    state_module.append_wake_up(state, {"ts": datetime.now(timezone.utc).isoformat(), "stage": stage,
                                        "result": result, **extra})


def _command(output_dir: Path, state: dict, stage: str, *, attempt: int = 1, why: str = "") -> str | None:
    """단계 명령 한 줄(또는 여러 줄). deepdive는 처음 내보낼 때 대상을 state에 고정해 그 목록에서 첫 미완 대상.
    `attempt` ≥ 2면 다시 내기 한 줄(`commands.RETRY_LINE`)이 붙는다 — 대상 비교·`last_command`에는 붙지 않은 것을 쓴다."""
    config = state.get("config") or {}
    targets = None
    if stage == "deepdive":
        if state.get("deepdive_targets") is None:
            state["deepdive_targets"] = ([] if config.get("no_deep_dive")
                                         else commands.deepdive_targets(output_dir, config))
        targets = list(state["deepdive_targets"])
    return commands.stage_command(stage, output_dir, config, targets=targets, attempt=attempt, why=why,
                                  title=str(state.get("title") or ""))


def _emit(output_dir: Path, state: dict, stage: str, command: str, why: str = "") -> dict:
    """`attempt` = 이 단계를 이번에 몇 번째로 내보내는가 = 판정 실패 수(`attempts`) + 1."""
    attempt = int((state.get("attempts") or {}).get(stage, 0)) + 1
    state_module.update_stage(state, stage, "in_progress")
    state.setdefault("stage_started", {})[stage] = time.time()
    state.setdefault("last_command", {})[stage] = command  # 다시 내기 줄이 붙기 전 — 대상 바뀜 비교용
    if attempt >= 2:
        command = _command(output_dir, state, stage, attempt=attempt, why=why) or command
    _wake(state, stage, "run", attempt=attempt)
    state_module.save_state(output_dir, state)
    notify.append_log(output_dir, f"run stage={stage} attempt={attempt}: {command.splitlines()[0]}")
    return {"status": "run", "stage": stage, "command": command, "attempt": attempt}


def _skip(output_dir: Path, state: dict, stage: str, why: str) -> None:
    state_module.update_stage(state, stage, "skipped")
    state_module.save_state(output_dir, state)
    notify.append_log(output_dir, f"{stage} skipped — {why}")


def _run_quality(output_dir: Path, state: dict) -> tuple[str | None, str]:
    """quality 단계 앞 측정 — 스크립트가 직접 `run_quality_check`(트리거 `quality_fail`·`quality_warn_exceeded`).
    반환: (halt 사유 또는 None, 까닭 한 줄). 통과해도 완료가 아니다 — 완료는 `/techdoc-qc` 결과(막음 0)로 판정한다."""
    from scripts.check_quality import run_quality_check

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            report = run_quality_check(output_dir)
    except Exception as e:  # broad-catch: 측정이 깨져도 추적 대신 멈춤 사유 한 줄
        return "quality_fail", f"품질 측정 실패: {type(e).__name__}: {e}"
    q_fail = int(report.get("total_fail", 0) or 0)
    q_warn = int(report.get("total_warning", 0) or 0)
    _wake(state, "quality", "measured", quality_fail=q_fail, quality_warn=q_warn)
    notify.append_log(output_dir, f"quality measured fail={q_fail} warn={q_warn}")
    reason = triggers.check_quality_fail(report, (state.get("config") or {}).get("max_warnings", 10))
    state_module.save_state(output_dir, state)
    return reason, f"check_quality FAIL {q_fail}·WARNING {q_warn}"


def _in_progress_stage(state: dict) -> str | None:
    stages = state.get("stages") or {}
    return next((s for s in done.STAGE_ORDER if stages.get(s) == "in_progress"), None)


def run_iteration(output_dir: Path, *, plan_checked: bool = False) -> dict:
    """단일 wake-up 처리 — 게이트·멈춤 조건 → 진행 중 단계 판정 → 다음 단계 내보냄.

    `plan_checked=True`는 부르는 쪽(`autopilot_step`)이 이번 wake-up의 진입 게이트를 이미 통과했다는 뜻 —
    같은 판정을 다시 셈하지 않는다(리뷰 1차 M7). 단계 작업은 wake-up 사이에 세션이 하므로, 한 단계는 내보낸
    wake-up의 진입 게이트와 판정하는 다음 wake-up의 진입 게이트 사이에 놓인다(앞뒤 한 번씩)."""
    output_dir = Path(output_dir)
    # 상태 파일이 없으면 시작 CLI를 거치지 않은 것 — 완료로 보지 않고 멈춘다(아무것도 쓰지 않음)
    if not (output_dir / state_module.STATE_FILENAME).is_file():
        return {"status": "halt", "reason": "state_corruption",
                "detail": f"{state_module.STATE_FILENAME} 없음 — /techdoc-autopilot으로 시작한다"}
    state = state_module.load_state(output_dir)  # 옛 꼴이면 백업 뒤 디스크로 다시 판정
    # 이미 멈춘 상태 — 재개 명령이 halt_reason을 지우기 전에는 아무것도 내보내지 않는다
    if state.get("halt_reason"):
        res = {"status": "halt", "reason": state["halt_reason"]}
        if state.get("halt_detail"):
            res["detail"] = state["halt_detail"]
        return res

    # Phase 0: 기획 게이트(v1.12-p6, 결정 E24) — 승인된 최신 기획서가 없으면 시작·계속하지 않는다.
    # 낡음 = plan_stale, 그 밖의 막음 = plan_not_approved. 재개(resume)도 매 wake-up 이 검사를 다시 거친다.
    if not plan_checked:
        plan_reason = _plan_gate_reason(output_dir)
        if plan_reason:
            return record_halt(output_dir, state, plan_reason, "pre-flight")

    # Phase 1: 멈춤 조건(manual_stop·state_corruption·wall_clock·card_failures) — 기획은 Phase 0이 봄
    pre_trigger = triggers.evaluate_all(state, output_dir, quality_report=None, plan=False)
    if pre_trigger:
        return record_halt(output_dir, state, pre_trigger, "pre-flight")

    attempts = state.setdefault("attempts", {})

    # Phase 2: 진행 중 단계 — 산출물로만 판정
    current = _in_progress_stage(state)
    if current:
        ok, why = done.stage_done(output_dir, current, state)
        if not ok and current == "deepdive" and why.startswith(done.REFLIST_MISMATCH):
            # 별첨 카드는 다 있고 참고문헌만 뒤처짐 — 내보낼 명령이 아니라 러너가 직접 다시 만든다
            detail = _rebuild_reflist(output_dir)
            if detail:
                return record_halt(output_dir, state, REFLIST_SKIPPED, "stage", stage=current, detail=detail)
            ok, why = done.stage_done(output_dir, current, state)
        if ok:
            state_module.update_stage(state, current, "completed")
            attempts[current] = 0
            _wake(state, current, "completed")
            state_module.save_state(output_dir, state)
            notify.append_log(output_dir, f"complete stage={current}" + (f" ({why})" if why else ""))
        else:
            command = _command(output_dir, state, current)
            last = (state.get("last_command") or {}).get(current)
            if command is not None and last is not None and command != last:
                attempts[current] = 0  # 대상이 바뀜(별첨 하나 끝남) — 실패가 아니라 진척
                notify.append_log(output_dir, f"progress stage={current} — 남은 것: {why}")
            else:
                attempts[current] = int(attempts.get(current, 0)) + 1
                _wake(state, current, "not_done", reason=why)
                notify.append_log(output_dir, f"not done stage={current} "
                                              f"({attempts[current]}/{MAX_STAGE_ATTEMPTS}): {why}"
                                  + ("" if command else " — 내보낼 명령도 없음"))
                if attempts[current] >= MAX_STAGE_ATTEMPTS:
                    return record_halt(output_dir, state, triggers.STAGE_FAILURES_EXCEEDED, "stage",
                                       stage=current,
                                       detail=f"{current} 단계를 {MAX_STAGE_ATTEMPTS}번 판정했지만 산출물이 "
                                              f"완료 조건에 못 미침 — {why}")
            if command is None:
                # 진행 중인데 내보낼 명령이 없다(완료 조건과 명령의 판단이 어긋남) — 건너뜀으로 덮지 않고 실패로 셈
                state_module.save_state(output_dir, state)
                return {"status": "continue", "next_wake_up_seconds": 60}
            return _emit(output_dir, state, current, command, why)

    # Phase 3: 다음 단계 — outline은 스크립트가 직접, quality는 측정 트리거 뒤 명령, 나머지는 명령으로 내보냄
    while True:
        nxt = chunks.pick_next_chunk(state)
        if nxt is None:
            state_module.mark_completed(state)
            # 사용자에게 남은 단계(덱 콘티 승인·표지 설계) — status·완료 알림·로그에 한 줄씩(Task 11c)
            state["user_steps"] = commands.user_steps(output_dir)
            state_module.save_state(output_dir, state)
            notify.append_log(output_dir, "complete")
            for line in state["user_steps"]:
                notify.append_log(output_dir, f"user step: {line}")
            _cleanup_lock(output_dir)
            res = {"status": "done"}
            if state["user_steps"]:
                res["user_steps"] = list(state["user_steps"])
            return res
        if nxt == "outline":
            reason = _derive_outline(output_dir, state)
            if reason:
                return record_halt(output_dir, state, reason, "outline")
            state_module.save_state(output_dir, state)
            continue
        if nxt == "quality":
            # check_quality 트리거로 먼저 거르고, 완료 판정은 /techdoc-qc 결과(막음 0)로 — 명령을 내보낸다
            reason, detail = _run_quality(output_dir, state)
            if reason:
                return record_halt(output_dir, state, reason, "quality", stage="quality", detail=detail)
        command = _command(output_dir, state, nxt)
        if command is None:
            _skip(output_dir, state, nxt, "실행할 명령 없음(검토 도메인·별첨 대상 없음)")
            continue
        attempts[nxt] = 0
        return _emit(output_dir, state, nxt, command)
