"""autopilot_state.json read/write (v1.3.0, v1.14에서 schema 0.2.0).

0.2.0은 단계 여덟(done.STAGE_ORDER)·단계별 실패 수 `attempts`·시작 시각 `stage_started`를 갖는다. 옛 꼴(0.1.0
또는 research_A 같은 옛 단계 키)의 「완료」는 믿을 수 없어서(v1.13까지 러너는 일을 시키지 않고 완료로 적었다)
`load_state`가 백업한 뒤 디스크 산출물로 단계를 다시 판정한다(설계 10.4).
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from scripts.autopilot import notify
from scripts.autopilot.done import LEGACY_STAGES, STAGE_ORDER, stage_done

STATE_SCHEMA_VERSION = "0.2.0"
LEGACY_SCHEMA_VERSION = "0.1.0"
STATE_FILENAME = "autopilot_state.json"
LEGACY_BACKUP_FILENAME = "autopilot_state.v0.1.bak.json"
CORRUPT_PREFIX = "autopilot_state.corrupt."   # 깨진 상태 파일 사본 `autopilot_state.corrupt.<시각>.json`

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
        "attempts": {},
        "stage_started": {},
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
    state["stages"] = _initial_stages(output_dir, config, resume_from_disk)
    return state


def _initial_stages(output_dir: Path, config: dict, from_disk: bool) -> dict[str, str]:
    stages: dict[str, str] = {s: "pending" for s in STAGE_ORDER}
    # review는 도메인이 있을 때만, deepdive(별첨)는 요청 시만 — 아니면 skipped (F9-i)
    if not config.get("domain"):
        stages["review"] = "skipped"
    wants_deepdive = bool(config.get("deep_dive_auto") or config.get("deep_dive"))
    if not wants_deepdive:
        stages["deepdive"] = "skipped"
    if from_disk:
        for s in scan_completed_stages(output_dir, {"config": config}):
            if stages.get(s) == "pending":
                stages[s] = "completed"
    return stages


def is_legacy(data: dict) -> bool:
    """옛 꼴(schema 0.1.0·schema 없음, 또는 옛 단계 키) — 단계 기록을 믿지 않는다."""
    if data.get("schema_version") in (None, LEGACY_SCHEMA_VERSION):
        return True
    return any(k in LEGACY_STAGES for k in (data.get("stages") or {}))


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _keep_copy(src: Path, dst: Path) -> Path:
    """`src`를 `dst`에 복사 — `dst`가 이미 있으면 덮지 않고 시각 붙인 이름(`<이름>.<시각>.json`)으로 남긴다."""
    if dst.exists():
        dst = dst.with_name(f"{dst.name.removesuffix('.json')}.{_stamp()}.json")
    shutil.copyfile(src, dst)
    return dst


def _keep_corrupt(path: Path) -> None:
    """깨진 상태 파일을 덮기 전에 사본으로 — 같은 바이트의 사본이 이미 있으면 더 만들지 않는다."""
    try:
        raw = path.read_bytes()
    except OSError:
        return
    for old in path.parent.glob(f"{CORRUPT_PREFIX}*.json"):
        try:
            if old.read_bytes() == raw:
                return
        except OSError:
            continue
    dst = path.with_name(f"{CORRUPT_PREFIX}{_stamp()}.json")
    shutil.copyfile(path, dst)
    notify.append_log(path.parent, f"상태 파일을 읽지 못함 — 덮기 전에 {dst.name}로 남김(config 복구용)")


def rejudge_legacy(output_dir: Path, data: dict) -> dict:
    """옛 상태를 `autopilot_state.v0.1.bak.json`으로 백업하고 단계를 디스크 산출물로 다시 만든다(그 이름이 이미
    있으면 덮지 않고 시각 붙인 이름으로).

    config·started_at·title·wake_ups·halt_reason은 보존, 완료 시각은 지운다(다시 판정하므로). 저장·로그 한 줄."""
    out = Path(output_dir)
    src = out / STATE_FILENAME
    bak = out / LEGACY_BACKUP_FILENAME
    if src.is_file():
        bak = _keep_copy(src, bak)
    config = dict(data.get("config") or {})
    state = _empty_state()
    for k in ("started_at", "title", "wake_ups", "halt_reason"):
        if data.get(k) is not None:
            state[k] = data[k]
    state["config"] = config
    state["stages"] = _initial_stages(out, config, True)
    save_state(out, state)
    done_now = [s for s, v in state["stages"].items() if v == "completed"]
    notify.append_log(out, f"옛 상태(schema {data.get('schema_version')}) → {bak.name}로 백업, "
                           f"단계를 산출물로 다시 판정(완료: {', '.join(done_now) or '없음'})")
    return state


def load_state(output_dir: Path) -> dict:
    """state.json 로드. 파일 없으면 빈 state 반환. 옛 꼴이면 백업 뒤 디스크로 다시 판정(`rejudge_legacy`).
    깨졌으면(읽기·JSON·꼴) 빈 state를 돌려주기 전에 `autopilot_state.corrupt.<시각>.json` 사본을 남긴다 — 뒤의
    `save_state`(멈춤 기록 등)가 덮어도 config를 되살릴 수 있게."""
    path = Path(output_dir) / STATE_FILENAME
    if not path.exists():
        return _empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        _keep_corrupt(path)
        return _empty_state()
    if not isinstance(data, dict):
        _keep_corrupt(path)
        return _empty_state()
    if is_legacy(data):
        return rejudge_legacy(output_dir, data)
    data.setdefault("attempts", {})
    data.setdefault("stage_started", {})
    return data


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
