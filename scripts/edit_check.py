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
    if not keep:  # 고칠 것이 없으면 --after를 거치지 않으니 빈 결과를 함께 써 --status가 done이 되게 한다
        (Path(doc) / "edit" / f"edit_result_r{round_no}.json").write_text(
            json.dumps({"fixed": [], "kept": {}, "retry": [], "remaining": [], "restored": {},
                        "unverified": {}}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[통과] 지적 {len(keep)}건 넘김 · {len(dropped)}건 뺌 → {out}")
    return 0


def _squash(s: str) -> str:
    return " ".join(s.split())


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def run_after(doc: Path, round_no: int) -> int:
    """넘긴 지적마다 고침·kept·남음을 가르고, 카드마다 보존 대조 — 위반이면 백업으로 되돌린다."""
    from techdoc_core.edit import EDIT_DIR
    from techdoc_core.edit.preserve import (
        MAX_EDIT_ROUNDS,
        card_text,
        chapter_text_of,
        chart_numbers_of,
        check_preserve,
        latest_backup,
        restore_backup,
    )
    from techdoc_core.edit.review_file import handoff_path
    from techdoc_core.qc.adapters import _load_cards

    handoff = _read_json(handoff_path(doc, round_no), None)
    if not isinstance(handoff, dict) or not isinstance(handoff.get("findings"), list):
        print(f"[ERR] handoff_r{round_no}.json을 읽지 못함", file=sys.stderr)
        return 4
    findings = handoff["findings"]
    kept_in = _read_json(doc / EDIT_DIR / f"kept_r{round_no}.json", {})
    prev = _read_json(doc / EDIT_DIR / f"edit_result_r{round_no - 1}.json", {}) if round_no > 1 else {}
    prev_restored = set((prev.get("restored") or {}) if isinstance(prev, dict) else {})

    errors: list[str] = []
    cards = _load_cards(Path(doc) / "cards", errors)
    fixed: list[str] = []
    kept: dict[str, str] = {}
    unfixed: dict[str, list[str]] = {}  # 카드 id -> 아직 안 고친 지적 id (kept 아님)
    by_card: dict[str, list[dict]] = {}
    for f in findings:
        fid, target = str(f["id"]), str(f["target"])
        by_card.setdefault(target, []).append(f)
        card = cards.get(target)
        text = card_text(card) if card else ""
        if card is None or _squash(str(f["quote"])) not in _squash(text):
            fixed.append(fid)
        elif fid in kept_in:
            kept[fid] = str(kept_in[fid])
        else:
            unfixed.setdefault(target, []).append(fid)

    retry: list[str] = []
    remaining: list[str] = [i for ids in unfixed.values() for i in ids]
    restored: dict[str, list[str]] = {}
    unverified: dict[str, str] = {}
    for cid, fs in by_card.items():
        card = cards.get(cid)
        if card is None:
            continue
        backup = latest_backup(doc, cid)
        before = _read_json(backup, None) if backup else None
        if not isinstance(before, dict):
            # 보존을 확인하지 못한 카드는 고침으로 치지 않는다
            unverified[cid] = "백업 없음 — 보존을 확인하지 못함"
            for f in fs:
                i = str(f["id"])
                if i in fixed:
                    fixed.remove(i)
                kept.pop(i, None)
                if i not in remaining:
                    remaining.append(i)
            continue
        restored_flag = any(f["kind"] == "summary_condition" and str(f["id"]) in fixed for f in fs)
        bad = check_preserve(before, card, chart_numbers=chart_numbers_of(doc, cid),
                             chapter_text=chapter_text_of(cards, cid), summary_restored=restored_flag)
        if not bad:
            continue
        restore_backup(doc, cid)
        restored[cid] = bad
        ids = [str(f["id"]) for f in fs]
        for i in ids:
            if i in fixed:
                fixed.remove(i)
            kept.pop(i, None)
        if cid in prev_restored or round_no >= MAX_EDIT_ROUNDS:
            remaining += [i for i in ids if i not in remaining]
        else:
            retry += ids
            remaining = [i for i in remaining if i not in ids]
    result = {"fixed": fixed, "kept": kept, "retry": retry, "remaining": remaining, "restored": restored,
              "unverified": unverified}
    out = doc / EDIT_DIR / f"edit_result_r{round_no}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[고침 확인] 고침 {len(fixed)} · kept {len(kept)} · 재시도 {len(retry)} · 남음 {len(remaining)}"
          f" · 되돌림 {len(restored)} → {out}")
    for cid, bad in restored.items():
        print(f"  되돌림 {cid}: " + "; ".join(bad))
    return 3 if (retry or remaining) else 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(prog="edit_check", description="편집 검토 판정 확인")
    ap.add_argument("--doc", required=True, help="출력 폴더(cards/·edit/가 있는 곳)")
    ap.add_argument("--round", type=int, default=None, dest="round_no", help="검토 회차")
    ap.add_argument("--review", action="store_true", help="판정 파일 확인(훑음·인용)")
    ap.add_argument("--after", action="store_true", help="고침·보존 확인(되돌림)")
    ap.add_argument("--status", action="store_true", help="편집 순환 상태 한 줄(none|in_progress|done)")
    args = ap.parse_args(argv)
    if args.status:
        from techdoc_core.edit.preserve import edit_status
        print(edit_status(Path(args.doc)))
        return 0
    if not (args.review or args.after):
        print("[ERR] 동작을 고르세요: --review · --after · --status", file=sys.stderr)
        return 2
    if args.round_no is None:
        print("[ERR] --round N이 필요합니다", file=sys.stderr)
        return 2
    if args.after:
        return run_after(Path(args.doc), args.round_no)
    return run_review(Path(args.doc), args.round_no)


if __name__ == "__main__":
    sys.exit(main())
