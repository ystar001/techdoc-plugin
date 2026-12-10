"""TechDoc Autopilot (v1.3.0) — self-paced 보고서 자동 생성.

CLI entry:
    python -m scripts.autopilot "<title>" --doc <output_dir> [옵션...]
        → state 초기화 + /loop prompt를 stdout에 출력

옵션:
    --max-wall-clock 4h | --max-warnings 10 | --notify anomalies_only|each-wake-up
    --push-notion <parent_page_id> | --export-wiki <vault>
    --toc FILE | --domain tech|market|policy | --style 서술형|개조식 | --depth quick|standard|deep
    --ref (여러 번) | --no-deep-dive   (모두 config에 저장 — 단계 명령의 재료)

승인된 최신 기획서가 없으면 시작하지 않고 `halt_reason: plan_not_approved`(낡았으면 `plan_stale`)를 stderr에
내고 종료 5(아무 파일도 쓰지 않음, v1.12-p6 결정 E24).

출력 폴더에 이미 상태 파일이나 산출물(KeyRef·카드)이 있는데 `--resume-from-disk` 없이 시작하면 상태를 새로 쓰지
않고 거부한다(종료 1) — 모든 단계를 pending으로 되돌려 산출물을 다시 만들게 하지 않으려는 것이다. 승인된
기획서만 있는 폴더(새 시작)는 그대로 시작한다.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from scripts.autopilot import commands as commands_module
from scripts.autopilot import state as state_module
from techdoc_core.plan.gate import PLAN_REFUSED_EXIT, PlanGateError, require_plan
from techdoc_core.qc.config import ConfigError

LOCK_FILENAME = "autopilot.lock"


def _parse_duration_to_seconds(s: str) -> int:
    """'4h'·'30m'·'90' (초) 모두 허용."""
    s = s.strip().lower()
    m = re.match(r"^(\d+)(h|m|s)?$", s)
    if not m:
        raise ValueError(f"invalid duration: {s}")
    n = int(m.group(1))
    unit = m.group(2) or "s"
    return n * {"h": 3600, "m": 60, "s": 1}[unit]


def existing_work(output_dir: Path) -> list[str]:
    """시작을 막는 기존 흔적 — 상태 파일·KeyRef 자료·카드 파일. 기획서(`plan/`)·목차는 흔적으로 보지 않는다."""
    out = Path(output_dir)
    found: list[str] = []
    if (out / state_module.STATE_FILENAME).is_file():
        found.append(state_module.STATE_FILENAME)
    keyref = out / "KeyRef"
    if keyref.is_dir() and any(keyref.glob("*.md")):
        found.append("KeyRef/")
    cards = out / "cards"
    if cards.is_dir() and any(cards.rglob("*_card.json")):
        found.append("cards/")
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="autopilot")
    ap.add_argument("title", nargs="?", default=None, help="보고서 제목")
    ap.add_argument("--doc", default="./output", help="output 디렉토리")
    ap.add_argument("--max-wall-clock", default="4h", help="최대 wall-clock (4h·240m·14400)")
    ap.add_argument("--max-warnings", type=int, default=10)
    ap.add_argument("--notify", choices=["anomalies_only", "each-wake-up"], default="anomalies_only")
    ap.add_argument("--push-notion", default=None, help="Notion parent page ID")
    ap.add_argument("--export-wiki", default=None, help="Wiki vault 디렉토리")
    ap.add_argument("--num-section-groups", type=int, default=3, choices=[1, 2, 3])
    ap.add_argument(
        "--deep-dive-auto",
        type=int,
        default=0,
        help="importance=high 카드 N개를 별첨(deepdive)으로 자동 선정 (0이면 deepdive skip)",
    )
    ap.add_argument(
        "--deep-dive",
        default=None,
        help="별첨 카드 ID 직접 지정 (쉼표 구분). 지정 시 deepdive stage 활성화",
    )
    ap.add_argument("--toc", default=None, help="목차 파일(기획 단계 재료 — 장 구성은 승인된 기획서 6절)")
    ap.add_argument("--domain", choices=["tech", "market", "policy"], default=None, help="검토 도메인")
    ap.add_argument("--style", choices=["서술형", "개조식"], default=None, help="문체")
    ap.add_argument("--depth", choices=["quick", "standard", "deep"], default=None, help="조사 깊이")
    ap.add_argument("--ref", action="append", default=None, help="사용자 참고자료(file:|url:|site:, 여러 번)")
    ap.add_argument("--no-deep-dive", action="store_true", help="별첨 단계를 건너뜀")
    ap.add_argument(
        "--resume-from-disk",
        action="store_true",
        help="기존 디스크 산출물을 스캔해 완료 stage를 자동 마킹 (중반 재개, F9-ii)",
    )
    ap.add_argument(
        "--loop-prompt",
        action="store_true",
        help="상태를 건드리지 않고 반복 지시문만 출력(재개 명령용) — --doc 필요",
    )
    ap.add_argument(
        "--print-loop-prompt",
        action="store_true",
        help="state 초기화 + /loop prompt 출력 후 종료 (실제 loop 진입 안 함)",
    )
    args = ap.parse_args(argv)

    if args.loop_prompt:
        print(commands_module.LOOP_PROMPT.format(output_dir=Path(args.doc).resolve()))
        return 0
    if not args.title:
        ap.error("보고서 제목이 필요합니다")

    if args.push_notion and not os.environ.get("NOTION_TOKEN", "").strip():
        print(
            "오류: --push-notion 사용 시 NOTION_TOKEN 환경 변수가 필수입니다.",
            file=sys.stderr,
        )
        print(
            "Notion integration 생성: https://www.notion.so/my-integrations",
            file=sys.stderr,
        )
        return 1

    output_dir = Path(args.doc)

    # 기획 게이트(v1.12-p6, 결정 E24) — 승인된 최신 기획서가 없으면 시작하지 않는다(상태·잠금 파일도 안 만듦).
    # autopilot은 인터뷰·승인을 할 수 없다 — 기획은 /techdoc-plan, 승인은 사용자가 승인 명령을 직접 입력한다.
    try:
        require_plan(output_dir, "autopilot")
    except PlanGateError as e:
        r = e.result
        why = "plan_stale" if r.reason == "stale" else "plan_not_approved"
        print(f"halt_reason: {why} — 기획 게이트 {r.reason}: {r.detail}", file=sys.stderr)
        print(f"다음: {r.next_command or '/techdoc-plan'}", file=sys.stderr)
        return PLAN_REFUSED_EXIT
    except ConfigError as e:
        print(f"halt_reason: plan_not_approved — 설정을 읽지 못함: {' '.join(str(e).split())}",
              file=sys.stderr)
        return PLAN_REFUSED_EXIT

    # 시작 보호 — 기존 상태·산출물 위에 새 상태(모두 pending)를 백업 없이 쓰지 않는다
    if not args.resume_from_disk:
        found = existing_work(output_dir)
        if found:
            print(f"오류: 출력 폴더에 이미 진행 흔적이 있습니다 ({', '.join(found)}) — {output_dir}",
                  file=sys.stderr)
            print("이어 하려면 같은 명령에 --resume-from-disk를 붙여 다시 시작하세요(산출물로 완료 단계를 판정). "
                  "멈춘 자율 모드는 /techdoc-autopilot-resume, 새로 하려면 다른 출력 폴더를 쓰세요.",
                  file=sys.stderr)
            return 1

    output_dir.mkdir(parents=True, exist_ok=True)

    # Lock 점검
    lock_path = output_dir / LOCK_FILENAME
    if lock_path.exists():
        print(
            f"오류: autopilot이 이미 실행 중입니다 (lock: {lock_path}).",
            file=sys.stderr,
        )
        print(
            "다른 세션에서 실행 중이거나 비정상 종료된 흔적입니다. "
            f"문제 없으면 {lock_path}을 삭제 후 재실행하세요.",
            file=sys.stderr,
        )
        return 1

    # State 초기화
    config = {
        "max_wall_clock_seconds": _parse_duration_to_seconds(args.max_wall_clock),
        "max_warnings": args.max_warnings,
        "max_consecutive_card_failures": 5,
        "notify": args.notify,
        "push_notion_parent_page": args.push_notion,
        "export_wiki_vault": args.export_wiki,
        "deep_dive_auto": 0 if args.no_deep_dive else args.deep_dive_auto,
        "deep_dive": None if args.no_deep_dive else args.deep_dive,
        "no_deep_dive": args.no_deep_dive,
        "toc": args.toc,
        "domain": args.domain,
        "style": args.style,
        "depth": args.depth,
        "ref": args.ref or [],
    }
    state = state_module.init_state(
        output_dir,
        title=args.title,
        config=config,
        num_section_groups=args.num_section_groups,
        resume_from_disk=args.resume_from_disk,
    )
    state_module.save_state(output_dir, state)

    # Lock 생성
    lock_path.write_text("", encoding="utf-8")

    # /loop prompt 출력 (호출자가 loop 스킬에 전달)
    prompt = commands_module.LOOP_PROMPT.format(output_dir=output_dir.resolve())
    print(prompt)

    if args.print_loop_prompt:
        return 0

    # 실제 /loop 진입은 슬래시 명령(commands/techdoc-autopilot.md)이 처리
    return 0


if __name__ == "__main__":
    sys.exit(main())
