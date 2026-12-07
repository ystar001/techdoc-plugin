"""`/techdoc-qc` — 렌더 트리·카드 경로만 받아 게이트를 돌린다 (v1.11 — F85·F86·F104).

결과마다 규칙 번호·층·핵심 규칙·대상 수·판정(pass·fail·no-target·skip)·집행 수준을 단다.
설정은 `<project>/techdoc.project.yaml`(없으면 기본값). LLM 호출 0회.

사용법:
    python -m scripts.qc <project_root> [--config <yaml>] [--json <out.json>]
                         [--gates V8,V13] [--selftest] [--all] [--doc 이름] [--edition 판]
    python -m scripts.qc <root> --recurring [qc_report.json ...] [--json <out.json>]
        반복 실수 후보 보고(v1.12-f2-3, 요구 R1-3) — 보고만, principles.yaml은 사람이 고친다

종료 코드: 0 통과 · 1 막음 수준 실패 · 2 입력 없음(--gates로 남은 게이트 0 포함) · 3 자기검사 실패·게이트 오류
· 4 설정 오류(techdoc.project.yaml — 파일·키·이유 한 줄).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import BundleError, load_gate_specs
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import (
    ConfigError,
    layer_dirs,
    load_config,
    print_size_notices,
    validate_gate_ids,
)
from techdoc_core.qc.engine import exit_code, format_report, run_qc, run_selftests
from techdoc_core.qc.fixers import suggest_fixers
from techdoc_core.qc.registry import REGISTRY

PLAN_REPORT = "qc_report.plan.json"  # 기획 단계 qc 보고 이름(검증 V-86) — 본 qc는 qc_report.json


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="TechDoc 품질 게이트 (/techdoc-qc)")
    ap.add_argument("root", help="프로젝트 루트")
    ap.add_argument("--config", help="techdoc.project.yaml 경로 (기본: <root>/techdoc.project.yaml)")
    ap.add_argument("--json", help="결과 JSON 경로 (기본: 카드 폴더의 부모/qc_report.json)")
    ap.add_argument("--gates", help="이 게이트만 (쉼표 구분)")
    ap.add_argument("--selftest", action="store_true", help="게이트 자기검사만")
    ap.add_argument("--all", action="store_true", help="지적을 게이트마다 전부 출력")
    ap.add_argument("--doc", help="보고에 적을 문서 이름 — --recurring이 문서를 가른다(기본: 루트 끝 이름)")
    ap.add_argument("--edition", help="보고에 적을 판 이름(expert·general·summary·회차) — "
                                      "--recurring이 같은 문서의 판으로 묶는다")
    ap.add_argument("--deck-draft", metavar="DRAFT",
                    help="덱 시안(`<out>/render/deck/draft/deck.json` 또는 그 폴더)을 덱 게이트(V96~V98) 대상으로"
                         " — 정식 덱 대신 시안을 본다(검증 V-78)")
    ap.add_argument("--recurring", nargs="*", metavar="QC_REPORT",
                    help="게이트를 돌리지 않고 qc_report.json 여럿에서 반복 실수 후보를 모은다"
                         "(경로가 없으면 root 아래 qc_report*.json). 보고만 — principles.yaml은 사람이 고친다")
    args = ap.parse_args(argv)
    from techdoc_core.qc.config import plugin_output_problem

    funcs = dict(REGISTRY)
    if args.selftest:  # 자기검사는 파일을 쓰지 않는다 — 플러그인 폴더 거부보다 먼저(F3 재검토 사소 4)
        errors = run_selftests(funcs)
        for e in errors:
            print(f"[SELFTEST] {e}")
        print(f"자기검사 {'실패 ' + str(len(errors)) + '건' if errors else '통과'} — 게이트 {len(funcs)}개")
        return 3 if errors else 0
    problem = plugin_output_problem(args.root)  # 보고를 플러그인 폴더에 쓰지 않는다(검증 F3 리뷰 I-2)
    if problem:
        print(f"[CONFIG ERROR] {problem} — 종료 코드 4", file=sys.stderr)
        return 4
    if args.recurring is not None:
        return _recurring(args)

    errors = run_selftests(funcs)

    root = Path(args.root)
    cfg_file = Path(args.config) if args.config else root / "techdoc.project.yaml"
    try:
        cfg = load_config(root, Path(args.config) if args.config else None)
        specs = load_gate_specs(layer_dirs(cfg))
    except (ConfigError, BundleError) as exc:
        # 오류가 난 실제 파일 — 문서 종류 묶음·묶음 파일은 예외가 알려주고, 아니면 프로젝트 설정 파일
        where = getattr(exc, "file", None) or (None if isinstance(exc, BundleError) else cfg_file)
        head = f"{where}: " if where else ""
        print(f"[CONFIG ERROR] {head}{' '.join(str(exc).split())} — 종료 코드 4")
        return 4
    validate_gate_ids(cfg, specs)
    if args.deck_draft:
        draft = _deck_draft_dir(Path(args.deck_draft))
        if draft is None:
            print(f"[CONFIG ERROR] --deck-draft: 시안 덱 IR이 없음 — {Path(args.deck_draft).resolve()} "
                  "(/techdoc-deck ③ 시안 빌드가 만든 render/deck/draft/deck.json을 준다) — 종료 코드 4")
            return 4
        deck_opt = dict((cfg.extra or {}).get("deck") or {})
        deck_opt["dir"] = str(draft.resolve())  # 덱 게이트가 이 폴더의 deck.json·넘침 보고를 읽는다
        cfg.extra = {**(cfg.extra or {}), "deck": deck_opt}
        cfg.warnings.append(f"덱 대상: 시안 {draft.resolve()} (--deck-draft — 정식 덱 대신)")
    if args.gates:
        wanted = [g.strip() for g in args.gates.split(",") if g.strip()]
        unknown = [g for g in wanted if g not in specs]
        cfg.warnings += [f"모르는 게이트 id: {g}" for g in unknown]
        specs = {g: specs[g] for g in wanted if g in specs}
        if not specs:
            print(f"[WARN] --gates로 남은 게이트가 없음: {', '.join(unknown)} — 종료 코드 2")
            return 2
    report = run_qc(build_model(root, cfg), specs, funcs, cfg)
    report["selftest_errors"] = errors
    # fail 게이트에 맞는 본체 교정기 — 제안만 한다(실행은 사람이 `scripts.qc_fix`로, v1.12-f2-2 D18)
    report["fix_suggestions"] = suggest_fixers(report)
    if args.doc:  # --recurring의 문서·판 가름(v1.12-f2-3) — 적었을 때만 더한다
        report["doc"] = args.doc
    if args.edition:
        report["edition"] = args.edition

    # 기획 단계(원고 없음 — V101~V103만) 보고는 따로 둔다: 뒤의 본 qc가 앞 단계 보고를 덮지 않게(검증 V-86)
    default_name = PLAN_REPORT if report.get("plan_stage") else "qc_report.json"
    out = Path(args.json) if args.json else cfg.paths.cards.parent / default_name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(format_report(report, top=10**9 if args.all else 8))
    for sug in report["fix_suggestions"]:
        print(f"  [교정기 제안] {sug['gate']} → {', '.join(sug['fixers'])} — "
              f"python -m scripts.qc_fix {root} --fixers {','.join(sug['fixers'])} (기본 dry-run)")
    print(f"→ {out}")
    print_size_notices(report["warnings"])  # E35 알림 — (게이트, 값) 쌍마다 표준 오류 한 줄
    return exit_code(report)


def _deck_draft_dir(p: Path) -> Path | None:
    """`--deck-draft` 값(시안 덱 IR 파일 또는 그 폴더) → 덱 IR이 있는 폴더, 없으면 None."""
    from techdoc_core.plan.trace import DECK_IR

    name = Path(DECK_IR).name
    if p.is_file() and p.name == name:
        return p.parent
    if p.is_dir() and (p / name).is_file():
        return p
    return None


def _recurring(args) -> int:
    """반복 실수 후보 보고(요구 R1-3) — 종료 코드 0 보고함 · 2 보고 입력 없음 · 4 설정 오류."""
    from techdoc_core.principles import PrinciplesError, load_principles
    from techdoc_core.qc.recurring import (
        PROMOTION_STEPS,
        aggregate,
        find_reports,
        thresholds_from_config,
        write_report,
    )

    root = Path(args.root)
    try:
        cfg = load_config(root, Path(args.config) if args.config else None)
        principles = load_principles(cfg)
        # 분량 게이트(명세 measure: size) — 층을 겹친 명세에서(아래 층이 더한 분량 게이트도)
        size_gates = {g for g, s in load_gate_specs(layer_dirs(cfg)).items() if s.measure == "size"}
    except (ConfigError, BundleError, PrinciplesError) as exc:
        print(f"[CONFIG ERROR] {' '.join(str(exc).split())} — 종료 코드 4")
        return 4
    paths = [Path(p) for p in args.recurring] or find_reports(root)
    if not paths:
        print(f"[WARN] qc_report.json을 찾지 못함: {root} — 종료 코드 2")
        return 2
    min_docs, min_editions, src = thresholds_from_config(cfg)
    rep = aggregate(paths, min_docs=min_docs, min_editions=min_editions, principles=principles,
                    threshold_from=src, size_gates=size_gates)
    out_dir = Path(args.json).parent if args.json else root
    name = Path(args.json).stem if args.json else "recurring_report"
    js, md = write_report(rep, out_dir, name)
    t = rep.thresholds
    print(f"[qc --recurring] 보고 {len(rep.inputs)}개 · 문서 {t['min_docs']}개 이상 또는 "
          f"판·회차 {t['min_editions']}개 이상 ({t['from']})")
    for w in rep.warnings:
        print(f"  [WARN] {w}")
    for title, rows in (("반복 실수 후보", rep.candidates),
                        ("분량 게이트 — P0 승격 대상 아님", rep.size_rules),
                        ("이미 P0 — 그래도 되풀이됨", rep.already_p0)):
        print(f"{title} {len(rows)}건")
        for r in rows:
            fx = f" · 교정기 {', '.join(r['fixers'])}" if r["fixers"] else ""
            p0 = f" · {', '.join(r['p0_ids'])}" if r["p0_ids"] else ""
            print(f"  {r['rule_id']:<10} 문서 {r['docs']} · 판 {r['editions']} · 건수 {r['hits']}"
                  f"{p0}{fx}  {r['title']}")
    print("승격은 사람이 한다 — principles.yaml을 이 명령은 쓰지 않는다:")
    for s in PROMOTION_STEPS:
        print(f"  {s}")
    print(f"→ {js}\n→ {md}")
    if rep.inputs and not (rep.candidates or rep.size_rules or rep.already_p0):
        print("반복 실수 후보 없음")
    return 2 if not rep.inputs else 0


if __name__ == "__main__":
    sys.exit(main())
