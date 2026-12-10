"""autopilot_state.json read/write (v1.3.0)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from scripts.autopilot.done import STAGE_ORDER, stage_done

STATE_SCHEMA_VERSION = "0.1.0"
STATE_FILENAME = "autopilot_state.json"

# 단계 여덟(v1.14, 설계 10.3) — 목록·완료 조건은 done.py 한 곳
ALL_STAGE_IDS = STAGE_ORDER


def _empty_state() -> dict:
    return {
        "schema_version": STATE_SCHEMA_VERSION,
        "started_at": None,
        "title": None,
        "config": {},
        "stages": {},
        "wake_ups": [],
        "consecutive_card_failures": 0,
        "halt_reason": None,
        "completed_at": None,
    }


def scan_completed_stages(output_dir: Path, state: dict | None = None) -> set[str]:
    """output_dir의 산출물로 완료된 단계 집합 (F9-ii) — 단계마다 `done.stage_done`(런타임 판정과 같은 함수).

    건너뜀(검토 도메인 없음·별첨 요청 없음)은 완료로 세지 않는다. 검토·별첨 판정은 `state["config"]`의
    도메인·별첨 요청이 필요하다(없으면 건너뜀으로 봄). render는 시작 기록이 없어 디스크만으로는 완료로 보지 않는다."""
    out = Path(output_dir)
    done: set[str] = set()
    for stage in STAGE_ORDER:
        ok, why = stage_done(out, stage, state or {})
        if ok and not why.startswith("건너뜀"):
            done.add(stage)
    return done


def init_state(
    output_dir: Path,
    title: str,
    config: dict,
    num_section_groups: int = 3,  # 옛 호출 호환 — v1.14부터 단계는 하나씩이라 쓰지 않음
    resume_from_disk: bool = False,
) -> dict:
    """신규 autopilot_state 생성 — 단계 여덟.

    resume_from_disk=True면 디스크 산출물을 스캔해 완료 stage를 completed로 마킹(F9-ii).
    """
    state = _empty_state()
    state["started_at"] = datetime.now(timezone.utc).isoformat()
    state["title"] = title
    state["config"] = dict(config)
    stages: dict[str, str] = {s: "pending" for s in STAGE_ORDER}
    # review는 도메인이 있을 때만, deepdive(별첨)는 요청 시만 — 아니면 skipped (F9-i)
    if not config.get("domain"):
        stages["review"] = "skipped"
    wants_deepdive = bool(config.get("deep_dive_auto") or config.get("deep_dive"))
    if not wants_deepdive:
        stages["deepdive"] = "skipped"
    if resume_from_disk:
        for s in scan_completed_stages(output_dir, {"config": config}):
            if stages.get(s) == "pending":
                stages[s] = "completed"
    state["stages"] = stages
    return state


def load_state(output_dir: Path) -> dict:
    """state.json 로드. 파일 없으면 빈 state 반환."""
    path = Path(output_dir) / STATE_FILENAME
    if not path.exists():
        return _empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # schema_version 누락 보정
        if "schema_version" not in data:
            data["schema_version"] = STATE_SCHEMA_VERSION
        return data
    except (OSError, json.JSONDecodeError):
        return _empty_state()


def save_state(output_dir: Path, state: dict) -> None:
    path = Path(output_dir) / STATE_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def update_stage(state: dict, chunk_id: str, status: str) -> None:
    """stages[chunk_id] = status. 정의되지 않은 chunk는 무시."""
    if chunk_id in state.get("stages", {}):
        state["stages"][chunk_id] = status


def append_wake_up(state: dict, entry: dict) -> None:
    """wake_ups 배열에 1개 추가."""
    state.setdefault("wake_ups", []).append(entry)


def mark_completed(state: dict) -> None:
    state["completed_at"] = datetime.now(timezone.utc).isoformat()


def mark_halted(state: dict, reason: str) -> None:
    state["halt_reason"] = reason
