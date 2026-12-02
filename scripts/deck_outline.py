"""`deck_outline` — 책 IR에서 결정적 덱 뼈대 `deck_outline.json` (v1.12-h1, 결정 E23-1).

사용법:
    python -m scripts.deck_outline --doc <out> [--edition <수준>] [--out <경로>]

첫 줄에서 기획 게이트 `require_plan(<out>, "deck")`를 본다 — 승인된 최신 기획서에 덱 기획 절이 없으면
아무것도 쓰지 않고 종료 5. 승인된 기획서의 덱 흐름(`deck.how.flow` — 헤드라인 후보·메시지 id·주장 id·장 id)을
뼈대의 `plan_flow`에 싣는다. 기획서 없는 기존 원고(legacy)·외부 원고(external)는 게이트가 통과시키고
`plan_flow`는 빈 목록이다.

입력 `<out>/render/ir/`(`/techdoc-render --ir`), 출력 기본 `<out>/render/deck/deck_outline.json`.
판단(어느 절을 몇 장으로, 표를 본편에 가공할지)은 하지 않는다 — 콘티(LLM)가 이 뼈대를 읽고 정한다.

종료 코드: 0 성공 · 2 입력 없음(IR·판 폴더) · 4 설정 오류 · 5 기획 게이트 거부. LLM 0회.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts._cli_utf8 import ensure_utf8_streams
from techdoc_core.deck.outline import build_outline, write_outline


def _plan_status(r) -> str:
    if r.plan == "approved":
        return f"approved rev{r.revision}"
    return r.plan or r.reason


def _plan_flow(r) -> list[dict]:
    """승인된 기획서 덱 흐름 → [{headline, message_id, claim_id, chapter_id}] (기획서 차례 그대로)."""
    if r.plan != "approved":
        return []
    from techdoc_core.qc.adapters_plan import build_plan_model

    plan = build_plan_model(r.doc)
    if plan is None or plan.deck is None:
        return []
    return [{"headline": f.headline, "message_id": f.message_id, "claim_id": f.claim_id,
             "chapter_id": f.chapter_id} for f in plan.deck.how.flow]


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="책 IR → 덱 뼈대 deck_outline.json (결정적, LLM 0회)")
    ap.add_argument("--doc", required=True, help="TechDoc 출력 폴더(<out>, render/ir/가 있는 곳)")
    ap.add_argument("--edition", help="판 수준(editions/<수준>/md의 장 md를 읽는다) — 수준별 판을 만드는 "
                                      "명령은 다음 판에서 제공 예정, v1.12는 생략(원본)")
    ap.add_argument("--out", help="출력 경로(기본 <out>/render/deck/deck_outline.json)")
    args = ap.parse_args(argv)

    from techdoc_core.plan.gate import (
        PLAN_REFUSED_EXIT,
        PlanGateError,
        plan_report_line,
        require_plan,
    )
    from techdoc_core.qc.config import ConfigError

    doc = Path(args.doc)
    try:
        r = require_plan(doc, "deck")
    except PlanGateError as e:
        print(f"오류: {e}", file=sys.stderr)
        return PLAN_REFUSED_EXIT
    except ConfigError as e:
        print(f"오류: 설정을 읽지 못함 — {' '.join(str(e).split())}", file=sys.stderr)
        return 4
    print(plan_report_line(r))
    try:
        outline = build_outline(doc, edition=args.edition, plan_flow=_plan_flow(r),
                                plan=_plan_status(r))
    except FileNotFoundError as e:
        print(f"오류: {e}", file=sys.stderr)
        if args.edition:
            print("  수준별 판(일반용·요약본)은 다음 판에서 제공 예정이다 — 지금은 --edition 없이 원본에서 "
                  "덱을 만든다", file=sys.stderr)
        return 2
    path = write_outline(doc, outline, args.out)
    print(f"덱 뼈대: {path} (간지 후보 {len(outline['divs'])} · 본문 후보 "
          f"{len(outline['body_candidates'])} · 표 {len(outline['tables'])} · "
          f"그림 {len(outline['figures'])} · 기획 흐름 {len(outline['plan_flow'])})")
    for w in outline["warnings"]:
        print(f"  ! {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
