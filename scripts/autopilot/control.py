"""autopilot 정지 요청·상태 보기 — `/techdoc-autopilot-stop`·`-status`가 부른다 (F3 재검토 사소 1).

    python -m scripts.autopilot.control stop   --doc 출력폴더
    python -m scripts.autopilot.control status --doc 출력폴더

출력 폴더는 프로젝트 기준 절대 경로로 받는다. 플러그인 설치 폴더 안이면(빈 `CLAUDE_PROJECT_DIR`·상대 경로가
그리로 풀린 것) 아무것도 쓰지 않고 거부한다 — `plugin_output_problem`과 같은 판정, 종료 4.

종료 코드: 0 성공 · 1 상태 파일 없음(status)·출력 폴더 없음(stop) · 4 플러그인 폴더 거부. LLM 0회.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts.autopilot.triggers import STOP_FLAG_FILENAME
from techdoc_core.qc.config import plugin_output_problem

STATE_FILE = "autopilot_state.json"
_MARKS = {"completed": "v", "skipped": "-", "in_progress": "*", "pending": ".", "failed": "x"}


def request_stop(out: Path) -> int:
    if not out.is_dir():
        print(f"출력 폴더가 없음 — {out.resolve()} (경로 오타인지 확인한다)", file=sys.stderr)
        return 1
    flag = out / STOP_FLAG_FILENAME
    flag.touch()
    print(f"autopilot.stop 생성: {flag.resolve()}")
    print("다음 wake-up에 graceful halt됩니다.")
    return 0


def status_lines(state: dict, out: Path) -> list[str]:
    lines = ["techdoc-autopilot status", "=" * 24, f"title:    {state.get('title')}"]
    started = state.get("started_at")
    if started:
        try:
            elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(started)
            lines.append(f"started:  {started} ({int(elapsed.total_seconds() // 60)}m ago)")
        except (TypeError, ValueError):
            lines.append(f"started:  {started}")
    if state.get("completed_at"):
        lines.append(f"completed: {state['completed_at']}")
    elif state.get("halt_reason"):
        lines.append(f"halt:     {state['halt_reason']}")
    else:
        lines.append("state:    in_progress")
    stages = state.get("stages", {}) or {}
    done = sum(1 for v in stages.values() if v in ("completed", "skipped"))
    lines += [f"progress: {done}/{len(stages)}", ""]
    lines += [f"  {k:.<22} [{_MARKS.get(v, '?')}] {v}" for k, v in stages.items()]
    attempts = {k: v for k, v in (state.get("attempts") or {}).items() if v}
    if attempts:
        lines.append("failures: " + ", ".join(f"{k} {v}" for k, v in attempts.items()))
    if state.get("halt_detail"):
        lines.append(f"halt detail: {state['halt_detail']}")
    lines.append("")
    wakes = state.get("wake_ups", []) or []
    if wakes:
        last = wakes[-1]
        lines.append(f"last wake-up: stage={last.get('stage') or last.get('chunk')} "
                     f"result={last.get('result')} at={last.get('ts')}")
    lines.append(f"log: {(out / 'autopilot.log').resolve()}")
    return lines


def show_status(out: Path) -> int:
    path = out / STATE_FILE
    if not path.is_file():
        print(f"{STATE_FILE} 없음 — autopilot이 시작된 적 없거나 다른 폴더({out.resolve()})", file=sys.stderr)
        return 1
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:  # 깨진 상태 파일 — 추적 대신 한 줄(리뷰 Minor 5)
        print(f"{STATE_FILE}을 읽지 못함 — {path.resolve()}: {type(e).__name__} "
              "(autopilot 상태가 깨짐 — /techdoc-autopilot-resume 또는 /techdoc-resume로 이어받는다)",
              file=sys.stderr)
        return 1
    if not isinstance(state, dict):
        print(f"{STATE_FILE}이 상태 표(dict)가 아님 — {path.resolve()}", file=sys.stderr)
        return 1
    for line in status_lines(state, out):
        print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="autopilot.control")
    ap.add_argument("cmd", choices=["stop", "status"])
    ap.add_argument("--doc", required=True, help="출력 폴더(프로젝트 기준 절대 경로)")
    args = ap.parse_args(argv)
    out = Path(args.doc)
    problem = plugin_output_problem(out)
    if problem:
        print(f"[CONFIG ERROR] {problem} — 종료 코드 4", file=sys.stderr)
        return 4
    return request_stop(out) if args.cmd == "stop" else show_status(out)


if __name__ == "__main__":
    sys.exit(main())
