"""단계 규칙 묶음(brief) compile · 전달 영수증 CLI (v1.13 k11, 설계 G.2·G.6).

메인 세션이 서브에이전트(작성·서식 소급·덱 콘티·덱 설계·검토·조사)를 부르기 **전에** 한 번 compile하고, 지시문 틀의
`{brief_path}` 자리에 표준 출력 첫 줄(brief 경로)을 채운다. 같은 규칙 묶음이면 같은 파일이 나온다 — 병렬 호출 셋이
같은 brief를 쓴다. 서브에이전트의 끝 보고에서 `brief_id`를 받으면 `--receipt`로 영수증을 남긴다(qc PLG-brief가 본다).

    python -m scripts.compile_brief --run <출력 폴더> --stage write [--kind K] [--perspective P]
    python -m scripts.compile_brief --receipt --run <출력 폴더> --target <카드 id|검토 대상> --stage write --brief-id <id>

종료 코드: 0 성공 · 1 잘못된 영수증(모르는 brief_id, 또는 기록의 단계와 --stage가 다름) · 2 입력 오류(인자·규칙 묶음 오류) · 4 출력 폴더가 플러그인 폴더 안
(`plan_gate`·`qc`와 같은 값).
LLM 0회.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from techdoc_core.rules.compile import STAGES, UnknownBriefError, compile_brief, record_receipt


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="compile_brief", description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, required=True, help="출력 폴더(절대 경로) — brief는 <출력>/.techdoc/briefs/")
    ap.add_argument("--stage", required=True, choices=STAGES, help="단계")
    ap.add_argument("--kind", help="문서 종류(없으면 techdoc.project.yaml 또는 본체 기본)")
    ap.add_argument("--perspective", help="검토 관점 이름(검토 단계 — 파일 이름에 붙는다)")
    ap.add_argument("--receipt", action="store_true", help="영수증 쓰기 — 끝 보고의 brief_id를 기록")
    ap.add_argument("--target", help="--receipt: 카드 id 또는 검토 대상")
    ap.add_argument("--brief-id", dest="brief_id", help="--receipt: 끝 보고에 적힌 brief_id")
    args = ap.parse_args(argv)

    from techdoc_core.qc.config import ConfigError, plugin_output_problem
    from techdoc_core.rules.exceptions import RuleLoadError

    out = args.run.resolve()
    problem = plugin_output_problem(out)
    if problem:
        print(f"compile_brief: {problem}", file=sys.stderr)
        return 4
    try:
        if args.receipt:
            if not args.target or not args.brief_id:
                print("compile_brief: --receipt에는 --target과 --brief-id가 필요하다", file=sys.stderr)
                return 2
            try:
                row = record_receipt(out, target=args.target, stage=args.stage, brief_id=args.brief_id,
                                     perspective=args.perspective)
            except UnknownBriefError as e:
                print(f"compile_brief: 잘못된 영수증 — {e}", file=sys.stderr)
                return 1
            print(f"영수증: {row['target']} · {row['stage']} · brief_id {row['brief_id']} · 해시 {row['hash']}")
            return 0
        res = compile_brief(out, args.stage, kind=args.kind, perspective=args.perspective)
    except (ValueError, RuleLoadError, ConfigError) as e:
        print(f"compile_brief: {e}", file=sys.stderr)
        return 2
    print(res.path)
    print(f"해시 {res.hash8} · 주입 {len(res.injected)}건 · 점검만 {len(res.check_only)}건"
          + (" · 예산 넘침(자르지 않고 실음)" if res.over_budget else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
