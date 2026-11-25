"""`qc_fix` — 본체 교정기를 돌린다 (v1.12-f2-2, F105 부분 대응 · 설계 D18).

게이트가 찾고 교정기가 고친다. 기본은 **dry-run**(파일을 쓰지 않음)이고 `--apply`일 때만 카드를 고친다.
바꾼 자리(또는 바꿀 자리)는 D9 지적 꼴(`source: fix`)로 낸다. qc(`/techdoc-qc`)는 fail 게이트에 맞는
교정기를 제안만 하고, 실행은 이 명령으로 사람이 한다. LLM 호출 0회.

교정기 입력:
- FX-terms — 용어 대장 `terms.yaml`(층 겹침, `techdoc.project.yaml`의 `terms:`)
- FX-abbr_origin — 약어 원어 사전 `dicts/abbr_origin.json`(층 겹침, `{"items": {약어: 원어}}`) 또는 `--abbr-dict`
- FX-ledger — 치환 대장 `--ledger <json|yaml>`(행 `{id, card, before, after, field?, values_change?, delete?}`)
- FX-figure_call — 입력 없음(카드만)

근거 원칙(P0-01): 문서 자체·확정 대장으로 뒷받침되는 바꿈만 `--apply`가 쓴다. 사전에만 있는 원어처럼
근거 없는 바꿈은 「제안」으로 남고, dry-run 결과의 지적 id를 `--accept FIX-0003,FIX-0007`로 하나하나 승인한
것만 적용한다(지적 id는 내용 주소라 다른 제안을 적용한 뒤에도 같은 제안을 가리키고, 지금 제안에 없는 id는 거부 — 종료 코드 4). 적용은 원자 쓰기, 옛 파일은 `<이름>.bak`.

사용법:
    python -m scripts.qc_fix <project_root> [--config <yaml>] [--fixers FX-terms,FX-figure_call]
                             [--apply [--accept FIX-…]] [--ledger <file>] [--abbr-dict <json>]
                             [--json <out.json>] [--list]

종료 코드: 0 고칠 것 없음·적용함 · 1 dry-run에서 고칠 자리 있음(검사기로 쓸 때 실패, W-077)
· 2 입력 없음 · 4 설정·입력 파일 오류.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

import yaml

from techdoc_core.qc.config import ConfigError, layer_dirs, load_config
from techdoc_core.qc.dicts import load_dict
from techdoc_core.qc.fixers import (
    FIXERS,
    FixContext,
    fix_exit_code,
    load_card_files,
    run_fixers,
)

ABBR_DICT = "abbr_origin.json"


def _abbr_items(data) -> dict:
    if isinstance(data, dict) and isinstance(data.get("items"), dict):
        data = data["items"]
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if not str(k).startswith("_") and v}


def _read_ledger(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    rows = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    if isinstance(rows, dict):
        rows = rows.get("rows") or rows.get("items") or []
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("대장은 행(dict) 목록이어야 한다 — {id, card, before, after}")
    return rows


def _termbook(cfg, warnings: list[str]):
    from techdoc_core.terms import TermsError, load_terms

    try:
        book = load_terms(cfg)
    except TermsError as e:
        warnings.append(f"용어 대장을 읽지 못함 — {e}")
        return None
    return book if (book.terms or book.units) else None


def decision_label(f: dict) -> str:
    """사람이 읽는 결정 — dry-run 「제안」을 근거 있는 「적용 예정(근거)」과 승인이 있어야 쓰는
    「제안(승인 필요)」으로 가른다(보고 JSON의 decision 값은 그대로)."""
    if f["decision"] == "제안":
        return "제안(승인 필요)" if "확인 필요" in f["msg"] else "적용 예정(근거)"
    return f["decision"]


def format_fix_report(rep: dict, top: int = 30) -> str:
    lines = [f"[qc_fix] {rep['cards_dir']} · 카드 {rep['cards']} · {rep['mode']}"]
    lines += [f"  [WARN] {w}" for w in rep.get("warnings", [])]
    lines += [f"  [LOAD] {e}" for e in rep.get("load_errors", [])]
    for fx in rep["fixers"]:
        if fx["status"] == "skip":
            lines.append(f"{fx['id']:<16} 건너뜀 — {fx['reason']}")
            continue
        s = rep["summary"].get(fx["id"], {})
        verb = "적용" if rep["mode"] == "apply" else "제안"
        lines.append(f"{fx['id']:<16} {verb} {s.get('proposed', 0)} · 보류 {s.get('held', 0)}"
                     f"  [{', '.join(fx['rules'])}]")
    for f in rep["findings"][:top]:
        lines.append(f"  {decision_label(f)}  {f['id']}  {f['fixer']}  {f['loc']}  {f['msg']}")
    if len(rep["findings"]) > top:
        lines.append(f"  … 외 {len(rep['findings']) - top}건 (--json으로 전부)")
    if rep["mode"] == "dry-run" and any(f["decision"] == "제안" for f in rep["findings"]):
        lines.append("dry-run — 파일을 고치지 않았다. 적용하려면 --apply "
                     "(「확인 필요」 제안은 --accept FIX-…로 하나하나 승인)")
    unconfirmed = [f["id"] for f in rep["findings"]
                   if f["decision"] == "제안" and "확인 필요" in f["msg"]]
    if rep["mode"] == "apply" and unconfirmed:
        lines.append(f"근거 없는 제안 {len(unconfirmed)}건은 쓰지 않음 — 승인하려면 --accept "
                     f"{','.join(unconfirmed[:5])}{' …' if len(unconfirmed) > 5 else ''}")
    if rep["written"]:
        lines.append(f"고친 카드 {len(rep['written'])}개: {', '.join(rep['written'][:10])}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="TechDoc 본체 교정기 (기본 dry-run)")
    ap.add_argument("root", nargs="?", help="프로젝트 루트")
    ap.add_argument("--config", help="techdoc.project.yaml 경로 (기본: <root>/techdoc.project.yaml)")
    ap.add_argument("--fixers", help="이 교정기만 (쉼표 구분, 기본: 전부)")
    ap.add_argument("--apply", action="store_true", help="카드를 실제로 고친다 (기본은 dry-run)")
    ap.add_argument("--ledger", help="치환 대장 json·yaml (FX-ledger)")
    ap.add_argument("--abbr-dict", help="약어 원어 사전 json {약어: 원어} (FX-abbr_origin, 층 사전 위에 덮음)")
    ap.add_argument("--accept", help="근거 없는 제안 가운데 적용할 지적 id (쉼표 구분, 예 FIX-0003,FIX-0007 — "
                                     "dry-run 결과의 내용 주소 id, 지금 제안에 없으면 거부)")
    ap.add_argument("--json", help="결과 JSON 경로 (주지 않으면 쓰지 않음)")
    ap.add_argument("--list", action="store_true", help="교정기 목록만")
    args = ap.parse_args(argv)

    if args.list:
        for fid, fx in FIXERS.items():
            print(f"{fid:<16} [{', '.join(fx.rules)}] 게이트 {','.join(fx.gates) or '—'} — {fx.title}")
        return 0
    if not args.root:
        ap.error("프로젝트 루트가 필요하다(--list 제외)")
    root = Path(args.root)
    try:
        cfg = load_config(root, Path(args.config) if args.config else None)
    except ConfigError as exc:
        print(f"[CONFIG ERROR] {getattr(exc, 'file', None) or ''} {' '.join(str(exc).split())} — 종료 코드 4")
        return 4
    warnings: list[str] = []
    ids = [f.strip() for f in args.fixers.split(",") if f.strip()] if args.fixers else None
    unknown = [f for f in ids or [] if f not in FIXERS]
    if unknown:
        print(f"[ERROR] 모르는 교정기 id: {', '.join(unknown)} (있는 것: {', '.join(FIXERS)}) — 종료 코드 4")
        return 4
    try:
        abbr = _abbr_items(load_dict(ABBR_DICT, layer_dirs(cfg)))
        if args.abbr_dict:
            abbr.update(_abbr_items(json.loads(Path(args.abbr_dict).read_text(encoding="utf-8"))))
        ledger = _read_ledger(Path(args.ledger)) if args.ledger else None
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"[INPUT ERROR] {type(exc).__name__}: {exc} — 종료 코드 4")
        return 4
    files, _ = load_card_files(cfg.paths.cards)
    if not files:
        print(f"[WARN] 입력 없음 — 카드(*_card.json)를 찾지 못함: {cfg.paths.cards} — 종료 코드 2")
        return 2
    ctx = FixContext(termbook=_termbook(cfg, warnings), abbr=abbr or None, ledger=ledger,
                     render_fields=tuple(cfg.render_fields),
                     abbr_rule_sentence=str(((cfg.extra or {}).get("terms") or {})
                                            .get("abbr_rule_sentence") or ""))
    accept = {a.strip() for a in (args.accept or "").split(",") if a.strip()}
    try:
        rep = run_fixers(cfg.paths.cards, ids, ctx, apply=args.apply, accept=accept)
    except ValueError as exc:  # 지금 제안에 없는 승인 id — 아무것도 쓰지 않음
        print(f"[ACCEPT ERROR] {exc} — 종료 코드 4")
        return 4
    rep["warnings"] = warnings
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(format_fix_report(rep))
    if args.json:
        print(f"→ {args.json}")
    return fix_exit_code(rep)


if __name__ == "__main__":
    sys.exit(main())
