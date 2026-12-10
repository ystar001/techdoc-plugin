"""Autopilot의 단일 step 실행 — /loop prompt가 매 wake-up마다 호출.

stdout에 러너 결과 JSON을 그대로 출력(꼴 넷 — run·continue·done·halt, `scripts/autopilot/runner.py`).
`run`이면 세션이 `command`의 슬래시 명령을 실제로 실행하고, 완료 여부는 다음 wake-up이 산출물로 판정한다.
종료 0(halt도 0). 기획 게이트가 막을 때만 종료 5.

호출 형식: python -m scripts.autopilot_step --doc <output_dir>.

기획 게이트(v1.12-p4, 결정 E24): 승인된 최신 기획서가 없으면 아무것도 하지 않고(상태·로그 무변경)
`{"status": "halt", "reason": "plan_not_approved"|"plan_stale", "plan_gate", "detail", "next_command"}`를 내고
종료 5. autopilot은 승인을 대신하지 않는다 — 승인은 사용자가 승인 명령을 직접 입력한다. 끄는 인자는 없다.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scripts.autopilot.runner import run_iteration
from techdoc_core.plan.gate import PLAN_REFUSED_EXIT, PlanGateError, require_plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="autopilot_step")
    ap.add_argument("--doc", required=True, help="output 디렉토리")
    args = ap.parse_args(argv)

    try:
        require_plan(Path(args.doc), "autopilot")
    except PlanGateError as e:
        r = e.result
        print(json.dumps({"status": "halt",
                          "reason": "plan_stale" if r.reason == "stale" else "plan_not_approved",
                          "plan_gate": r.reason, "detail": r.detail,
                          "next_command": r.next_command}, ensure_ascii=False))
        return PLAN_REFUSED_EXIT

    # 진입 게이트는 위에서 봤다 — 러너가 같은 판정을 다시 셈하지 않게 넘긴다
    result = run_iteration(Path(args.doc), plan_checked=True)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
