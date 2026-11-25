"""`plan_gate` — 기획서 파싱·상태·단계 게이트·승인 도장·개정 (v1.12-p3, 결정 E24).

사용법:
    python -m scripts.plan_gate parse   --doc <out>                 기획서.md → plan/plan.json
    python -m scripts.plan_gate status  --doc <out>                 판·해시·승인 상태
    python -m scripts.plan_gate check   --doc <out> --stage <단계> [--formats webbook,pdf] [--level general]
    python -m scripts.plan_gate approve --doc <out> --typed <해시 앞 8자> --quote "<사용자가 쓴 말>"
    python -m scripts.plan_gate revise  --doc <out> --why "<개정 사유>"

`approve`는 사용자가 직접 부르는 승인 명령(`/techdoc-plan-approve`) 경로에서만 쓴다 — 에이전트·autopilot·
다른 명령은 부르지 않는다. 게이트를 끄는 플래그·환경 변수는 없다(설계 노트 6.2).

종료 코드: 0 통과 · 1 막음(승인 없음·낡음·불완전·단계 요건·승인 거부) · 2 기획서 없음
· 4 설정 오류(인자·단계 이름·techdoc.project.yaml — `/techdoc-qc`와 같은 표). LLM 0회.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

from techdoc_core.plan import plan_sha256
from techdoc_core.plan.gate import (
    STAGES,
    PlanApprovalError,
    approve,
    check_gate,
    gate_exit_code,
    parse_to_json,
    revise,
)
from techdoc_core.qc.config import ConfigError


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # argparse 기본(종료 2)은 「기획서 없음」과 겹친다 → 설정 오류 4
        raise _UsageError(message)


def _build() -> argparse.ArgumentParser:
    ap = _Parser(description="TechDoc 기획 게이트 (결정 E24)")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_Parser)
    for name in ("parse", "status", "check", "approve", "revise"):
        sp = sub.add_parser(name)
        sp.add_argument("--doc", required=True, help="문서 출력 폴더(<out>)")
        sp.add_argument("--json", action="store_true", help="결과를 JSON 한 덩이로")
        if name == "check":
            sp.add_argument("--stage", required=True, help=" · ".join(STAGES))
            sp.add_argument("--formats", default="", help="렌더 형식(쉼표 구분)")
            sp.add_argument("--level", default=None, help="판 수준(edition 단계)")
        elif name == "approve":
            sp.add_argument("--typed", required=True, help="사용자가 입력한 해시 앞 8자")
            sp.add_argument("--quote", required=True, help="사용자가 쓴 승인 문구 그대로")
            sp.add_argument("--mode", default="직접", help="승인 방식 — 「직접」만 받는다")
        elif name == "revise":
            sp.add_argument("--why", required=True, help="개정 사유")
    return ap


def _emit(args, data: dict, lines: list[str]) -> None:
    if args.json:
        print(json.dumps(data, ensure_ascii=False, sort_keys=True))
    else:
        for ln in lines:
            print(ln)


def _check_lines(r) -> list[str]:
    head = f"plan_gate {r.stage}: {r.reason}" + (f" — {r.detail}" if r.detail else "")
    return [head] + ([f"다음: {r.next_command}"] if not r.ok and r.next_command else [])


def _run(args) -> int:
    out = Path(args.doc)
    if args.cmd == "parse":
        try:
            plan = parse_to_json(out)
        except FileNotFoundError as e:
            print(f"기획서 없음 — {e}", file=sys.stderr)
            return 2
        except ValueError as e:
            print(f"기획서를 읽지 못함 — {' '.join(str(e).split())}", file=sys.stderr)
            return 1
        sha = plan_sha256(out / "plan" / "기획서.md")
        _emit(args, {"revision": plan.revision, "plan_sha256": sha,
                     "parse_warnings": len(plan.parse_warnings)},
              [f"plan.json 갱신 — rev{plan.revision} 해시 {sha[:8]} (파서 알림 {len(plan.parse_warnings)}건)"])
        return 0
    if args.cmd in ("check", "status"):
        if args.cmd == "check":
            formats = tuple(x.strip() for x in args.formats.split(",") if x.strip())
            r = check_gate(out, args.stage, formats=formats, level=args.level)
            _emit(args, r.to_dict(), _check_lines(r))
        else:
            r = check_gate(out, "research")
            lines = [f"기획서: {'없음' if r.reason == 'no_plan' else f'rev{r.revision} 해시 {r.plan_sha256[:8]}'}",
                     f"상태: {r.reason}" + (f" — {r.detail}" if r.detail else "")]
            if not r.ok and r.next_command:
                lines.append(f"다음: {r.next_command}")
            _emit(args, r.to_dict(), lines)
        return gate_exit_code(r)
    try:
        if args.cmd == "approve":
            stamp = approve(out, typed=args.typed, quote=args.quote, mode=args.mode)
            _emit(args, stamp.to_dict(),
                  [f"승인 — 기획서 rev{stamp.revision} 해시 {stamp.plan_sha256[:8]} ({stamp.at})"])
        else:
            imp = revise(out, why=args.why)
            _emit(args, imp.to_dict(),
                  [f"개정 rev{imp.from_revision} → rev{imp.to_revision} — 다시 쓸 장: "
                   f"{', '.join(imp.chapters_to_rewrite) or '없음'}",
                   f"영향 보고: {out / 'plan' / 'history' / f'rev{imp.from_revision}' / 'impact.json'}",
                   f"다음: /techdoc-plan-approve {plan_sha256(out / 'plan' / '기획서.md')[:8]}"])
    except PlanApprovalError as e:
        print(f"거부 {e}", file=sys.stderr)
        return 2 if e.reason == "no_plan" else 1
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        args = _build().parse_args(argv)
        return _run(args)
    except _UsageError as e:
        print(f"[CONFIG ERROR] 인자 — {e} — 종료 코드 4", file=sys.stderr)
        return 4
    except ConfigError as e:
        print(f"[CONFIG ERROR] {' '.join(str(e).split())} — 종료 코드 4", file=sys.stderr)
        return 4
    except ValueError as e:  # 모르는 단계 이름
        print(f"[CONFIG ERROR] {e} — 종료 코드 4", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
