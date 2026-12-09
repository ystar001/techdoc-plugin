"""편집 검토 판정 확인 (v1.14 Task 2) — reviewer 판정 파일의 꼴·훑음·인용을 결정론으로 본다.

사용법:
    python -m scripts.edit_check --doc <out> --round N --review

`<out>/edit/edit_review_r<N>.json`을 읽어 ① 꼴(pydantic) ② 훑음(카드마다 도표·핵심요약 판정이 다 있는지)
③ 인용 확인(지적의 인용이 그 카드 글에 글자 그대로 있는지, fix가 원고에 없는 수치를 더하지 않는지)을 본다.
훑음 대상은 1회차 = 모든 카드, 2회차부터 = 직전 handoff의 지적 대상 카드(없으면 모든 카드).
통과하면 넘길 지적만 `<out>/edit/handoff_r<N>.json`(`{"findings": [...], "dropped": [{id, why}]}`)에 쓴다.

종료 코드: 0 통과 · 1 훑음 빠짐(빠진 `카드 id·도표`를 한 줄씩) · 2 인자 오류 · 4 파일 꼴·읽기 오류.
LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from scripts._cli_utf8 import ensure_utf8_streams


def run_review(doc: Path, round_no: int) -> int:
    from techdoc_core.edit.review_file import (
        EditReview,
        coverage_targets,
        edit_review_path,
        handoff_path,
        missing_coverage,
        split_findings,
    )
    from techdoc_core.qc.adapters import _load_cards

    path = edit_review_path(doc, round_no)
    try:
        review = EditReview.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except OSError as e:
        print(f"[ERR] 판정 파일을 읽지 못함: {e}", file=sys.stderr)
        return 4
    except (json.JSONDecodeError, ValidationError) as e:
        print(f"[ERR] 판정 파일 꼴 오류({path.name}): {e}", file=sys.stderr)
        return 4
    errors: list[str] = []
    cards = _load_cards(Path(doc) / "cards", errors)
    for e in errors:
        print(f"[경고] {e}", file=sys.stderr)
    for inp in review.inputs:
        if inp.card_id not in cards:
            print(f"[ERR] inputs의 카드 {inp.card_id!r}가 cards/에 없음", file=sys.stderr)
            return 4

    missing = missing_coverage(review, cards, coverage_targets(doc, round_no, cards))
    if missing:
        print(f"[훑음 빠짐] {len(missing)}건 — 판정에 없는 카드·도표:")
        for line in missing:
            print(line)
        return 1

    keep, dropped = split_findings(review, cards)
    out = handoff_path(doc, round_no)
    out.write_text(json.dumps({"findings": keep, "dropped": dropped}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"[통과] 지적 {len(keep)}건 넘김 · {len(dropped)}건 뺌 → {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(prog="edit_check", description="편집 검토 판정 확인")
    ap.add_argument("--doc", required=True, help="출력 폴더(cards/·edit/가 있는 곳)")
    ap.add_argument("--round", type=int, required=True, dest="round_no", help="검토 회차")
    ap.add_argument("--review", action="store_true", help="판정 파일 확인(훑음·인용)")
    args = ap.parse_args(argv)
    if not args.review:
        print("[ERR] 동작을 고르세요: --review", file=sys.stderr)
        return 2
    return run_review(Path(args.doc), args.round_no)


if __name__ == "__main__":
    sys.exit(main())
