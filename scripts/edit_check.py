"""편집 검토 판정 확인 (v1.14 Task 2) — reviewer 판정 파일의 꼴·훑음·인용을 결정론으로 본다.

사용법:
    python -m scripts.edit_check --doc <out> --round N --review
    python -m scripts.edit_check --doc <out> --round N --backup   # 고치기 전 회차 백업
    python -m scripts.edit_check --doc <out> --round N --after    # 고침·보존 확인(회차 백업과 대조)
    python -m scripts.edit_check --doc <out> --report             # 모든 회차의 남은 지적

`<out>/edit/edit_review_r<N>.json`을 읽어 ① 꼴(pydantic) ② 훑음(카드마다 도표·핵심요약 판정이 다 있는지)
③ 인용 확인(지적의 인용이 그 카드 글에 글자 그대로 있는지, fix가 원고에 없는 수치를 더하지 않는지)을 본다.
훑음 대상은 1회차 = 모든 카드, 2회차부터 = 직전 handoff의 지적 대상 카드(없으면 모든 카드).
통과하면 넘길 지적만 `<out>/edit/handoff_r<N>.json`(`{"findings": [...], "dropped": [{id, why}]}`)에 쓴다.

종료 코드: 0 통과 · 1 훑음 빠짐(빠진 `카드 id·도표`를 한 줄씩) · 2 인자 오류 · 4 파일 꼴·읽기 오류.
LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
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
                        "unverified": {}, "after_hashes": {}}, ensure_ascii=False, indent=2), encoding="utf-8")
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
        edit_backup_path,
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
        backup = edit_backup_path(doc, cid, round_no)  # 회차 백업만 — 작성자가 더 만든 백업은 기준이 아니다
        before = _read_json(backup, None) if backup.is_file() else None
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
        shutil.copyfile(backup, Path(doc) / "cards" / f"{cid}_card.json")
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
    # 고침·되돌림을 마친 직후 대상 카드 해시 — qc PLG-edit이 그 뒤 또 바뀐 카드를 잡는 기준(병합 단계와 같은 방식)
    after_hashes = {}
    for cid in by_card:
        cf = Path(doc) / "cards" / f"{cid}_card.json"
        if cf.is_file():
            after_hashes[cid] = hashlib.sha256(cf.read_bytes()).hexdigest()
    result = {"fixed": fixed, "kept": kept, "retry": retry, "remaining": remaining, "restored": restored,
              "unverified": unverified, "after_hashes": after_hashes}
    out = doc / EDIT_DIR / f"edit_result_r{round_no}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[고침 확인] 고침 {len(fixed)} · kept {len(kept)} · 재시도 {len(retry)} · 남음 {len(remaining)}"
          f" · 되돌림 {len(restored)} → {out}")
    for cid, bad in restored.items():
        print(f"  되돌림 {cid}: " + "; ".join(bad))
    return 3 if (retry or remaining) else 0


def run_backup(doc: Path, round_no: int) -> int:
    """넘길 지적의 대상 카드마다 회차 백업 `cards/_backup/<id>_card_pre_edit_r<N>.json` — 이미 있으면 그대로 둔다."""
    from techdoc_core.edit.preserve import make_edit_backups
    from techdoc_core.edit.review_file import handoff_path

    handoff = _read_json(handoff_path(doc, round_no), None)
    if not isinstance(handoff, dict) or not isinstance(handoff.get("findings"), list):
        print(f"[ERR] handoff_r{round_no}.json을 읽지 못함 — 먼저 --review", file=sys.stderr)
        return 4
    targets = sorted({str(f["target"]) for f in handoff["findings"] if isinstance(f, dict) and "target" in f})
    try:
        made, had = make_edit_backups(doc, round_no, targets)
    except OSError as e:
        print(f"[ERR] 백업 실패: {e}", file=sys.stderr)
        return 4
    print(f"[백업] {round_no}회차 — 새로 {len(made)} · 이미 있음 {len(had)}"
          + (": " + ", ".join(made) if made else ""))
    return 0


def _round_of(path: Path) -> int:
    return int(re.search(r"_r(\d+)\.json$", path.name).group(1))


def run_report(doc: Path) -> int:
    """모든 회차를 합친 남은 지적 — 줄마다 회차(r1/r2) 표시.

    마지막 회차의 remaining + 앞 회차의 kept·unverified·remaining 가운데 뒤 회차에서 같은 자리(대상 카드·인용)가
    fixed되지 않은 것 + 회차마다 넘기지 않은 지적(dropped). 지적 id는 회차마다 새로 매기므로 자리로 견준다.
    """
    d = Path(doc) / "edit"
    results = sorted(d.glob("edit_result_r*.json"), key=_round_of) if d.is_dir() else []
    if not results:
        print("[ERR] 편집 결과(edit_result_r*.json)가 없음", file=sys.stderr)
        return 4
    rounds = [_round_of(p) for p in results]
    res = {n: (_read_json(p, {}) or {}) for n, p in zip(rounds, results, strict=True)}
    hand = {n: (_read_json(d / f"handoff_r{n}.json", {}) or {}) for n in rounds}
    found = {n: {str(f["id"]): f for f in hand[n].get("findings", []) if isinstance(f, dict)} for n in rounds}

    def spot(f: dict) -> tuple[str, str]:
        return str(f.get("target", "")), _squash(str(f.get("quote", "")))

    fixed_spots = {n: {spot(found[n][i]) for i in res[n].get("fixed", []) if i in found[n]} for n in rounds}
    fixed_cards = {n: {s[0] for s in fixed_spots[n]} for n in rounds}

    def resolved_later(n: int, f: dict) -> bool:
        return any(spot(f) in fixed_spots[m] for m in rounds if m > n)

    last = rounds[-1]
    lines: list[str] = []
    for n in rounds:
        r, fs = res[n], found[n]
        for x in hand[n].get("dropped", []):
            lines.append(f"r{n} 넘기지 않음 {x.get('id', '')}: {x.get('why', '')}")
        for i in r.get("remaining", []):
            f = fs.get(i, {})
            if n != last and resolved_later(n, f):
                continue
            lines.append(f"r{n} 남음 {i} [{f.get('kind', '')}] {f.get('target', '')}: {f.get('quote', '')}")
        for i, why in (r.get("kept") or {}).items():
            f = fs.get(i, {})
            if n != last and resolved_later(n, f):
                continue
            lines.append(f"r{n} 작성자가 고치지 않음 {i} [{f.get('kind', '')}] {f.get('target', '')}: {why}")
        for cid, why in (r.get("unverified") or {}).items():
            later_ok = any(cid in fixed_cards[m] and cid not in (res[m].get("unverified") or {})
                           for m in rounds if m > n)
            if not later_ok:
                lines.append(f"r{n} 보존 확인 못 함 {cid}: {why}")
    if not lines:
        print(f"[편집 보고] 남은 지적 없음 (회차 {last})")
        return 0
    print(f"[편집 보고] 회차 {last}까지 남은 것 {len(lines)}줄")
    for ln in lines:
        print(ln)
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(prog="edit_check", description="편집 검토 판정 확인")
    ap.add_argument("--doc", required=True, help="출력 폴더(cards/·edit/가 있는 곳)")
    ap.add_argument("--round", type=int, default=None, dest="round_no", help="검토 회차")
    ap.add_argument("--review", action="store_true", help="판정 파일 확인(훑음·인용)")
    ap.add_argument("--after", action="store_true", help="고침·보존 확인(되돌림)")
    ap.add_argument("--status", action="store_true", help="편집 순환 상태 한 줄(none|in_progress|done)")
    ap.add_argument("--backup", action="store_true", help="고치기 전 회차 백업(넘길 지적의 대상 카드)")
    ap.add_argument("--report", action="store_true", help="모든 회차를 합친 남은 지적 목록")
    args = ap.parse_args(argv)
    if args.status:
        from techdoc_core.edit.preserve import edit_status
        print(edit_status(Path(args.doc)))
        return 0
    if args.report:
        return run_report(Path(args.doc))
    if not (args.review or args.after or args.backup):
        print("[ERR] 동작을 고르세요: --review · --backup · --after · --report · --status", file=sys.stderr)
        return 2
    if args.round_no is None:
        print("[ERR] --round N이 필요합니다", file=sys.stderr)
        return 2
    if args.backup:
        return run_backup(Path(args.doc), args.round_no)
    if args.after:
        return run_after(Path(args.doc), args.round_no)
    return run_review(Path(args.doc), args.round_no)


if __name__ == "__main__":
    sys.exit(main())
