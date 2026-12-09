"""qc 엔진 — 판정 4값과 집행 수준 5종, 대상 0 판정, 결과 JSON (v1.11 — F85·F86·F104).

- 판정: 끔·구현 없음 → skip / 대상 0 → no-target(문서 종류가 「있어야 함」이면 fail) /
  지적 있음 → fail / 없음 → pass.
- 수준: 막음(fail이면 종료 코드 1) · 경고 · 기록만 · 시범(합계 밖) · 구조.
- 입력이 비면 게이트를 돌리지 않고 종료 코드 2 — 「대상 없음은 통과가 아니다」.
- 분량 게이트(결정 E35, `config.size_record_gates`)는 어느 층 설정이든 기록만 — 지적은 확인 목록에만.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from techdoc_core import __version__
from techdoc_core.bundles.schema import GateSpec
from techdoc_core.qc.config import (
    SIZE_LEVEL,
    ProjectConfig,
    add_notice,
    size_level_notice,
    size_record_gates,
)
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import ADVISORY_KIND, RECORD_KIND, SIDE_LEVELS

_TOTAL_KEY = {"막음": "blocking_total", "구조": "blocking_total", "경고": "warning_total",
              "기록만": "record_total", "시범": "pilot_total"}
_MARK = {"pass": "✓ 통과", "no-target": "— 대상 없음", "skip": "끔"}
_FAIL_MARK = {"막음": "✗ 막음", "구조": "✗ 막음", "경고": "! 경고", "기록만": "○ 기록만",
              "시범": "△ 시범"}


def _natural(gid: str) -> tuple:
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", gid))


def run_selftests(funcs: dict[str, Callable]) -> list[str]:
    """게이트마다 표본의 지적 수가 기대와 같은지. 어긋난 것을 문장으로."""
    errs: list[str] = []
    for gid in sorted(funcs, key=_natural):
        for i, s in enumerate(getattr(funcs[gid], "samples", []), 1):
            got = len(funcs[gid](s.model).findings)
            if got != s.expect:
                errs.append(f"{gid}: 표본 {i} 기대 {s.expect} 실제 {got}")
    return errs


def _config_hash(cfg: ProjectConfig) -> str:
    payload_d = {"kind": cfg.kind, "numbering": cfg.numbering, "off": cfg.gates_off,
                 "exempt": cfg.exempt, "level": cfg.level_overrides, "extra": cfg.extra,
                 "expects": cfg.expects}
    if getattr(cfg, "render_fields", None):  # 판정을 바꾸는 설정(F117) — 없으면 이전 지문 그대로
        payload_d["render_fields"] = list(cfg.render_fields)
    payload = json.dumps(payload_d,
                         ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _expected(spec: GateSpec, kind: str, cfg_expects: dict[str, str] | None = None) -> bool:
    """「있어야 함」 — 설정(문서 종류 묶음·프로젝트 `expects`)이 게이트 명세의 kind별 값보다 앞선다."""
    want = (cfg_expects or {}).get(spec.id, spec.expects.get(kind, ""))
    return str(want).replace(" ", "") == ">=1"


def _exempted(gid: str, loc: str, exempt: dict[str, dict]) -> bool:
    """원본 면제: 키 "cid|sec"는 그 섹션 지적만, 키 "cid"는 그 카드의 지적 전부."""
    for key, ent in exempt.items():
        if gid not in ent.get("gates", []):
            continue
        if "|" in key:
            if loc.startswith(f"{key}:"):
                return True
        elif loc.startswith(f"{key}:") or loc.startswith(f"{key}|"):
            return True
    return False


PLAN_STAGE_REASON = "기획 단계 — 원고 없음"
# 기획(S0) 다음 단계의 산출물 — 하나라도 있으면 기획 단계가 아니다(원고를 못 찾은 것은 경로 문제)
_DOWNSTREAM_FILES = ("writer_state.json", "plan/approval.json")


def downstream_artifacts(out_dir, cards_dir) -> list[str]:
    """문서 폴더에 있는 기획 다음 단계 산출물(writer_state·승인 도장·document_*.json·카드 폴더)."""
    out_dir = Path(out_dir)
    found = [n for n in _DOWNSTREAM_FILES if (out_dir / n).is_file()]
    if out_dir.is_dir():
        found += sorted(p.name for p in out_dir.glob("document_*.json") if p.is_file())
    if Path(cards_dir).is_dir():
        found.append(str(cards_dir))
    return found


def run_qc(model: DocModel, specs: dict[str, GateSpec], funcs: dict[str, Callable],
           cfg: ProjectConfig) -> dict:
    summary = {"pass": 0, "fail": 0, "no-target": 0, "skip": 0, "blocking_total": 0,
               "warning_total": 0, "record_total": 0, "pilot_total": 0,
               "record_items": 0, "pilot_items": 0}
    report = {"schema": "techdoc-qc/1", "plugin": __version__, "root": str(model.root),
              "kind": model.kind, "config_hash": _config_hash(cfg),
              "warnings": list(cfg.warnings) + list(model.load_errors) + list(model.terms_notes),
              "selftest_errors": [], "gate_errors": [], "exempted": {}, "duplicates": {},
              "input_empty": False,
              "summary": summary, "results": []}
    out_dir = cfg.paths.cards.parent
    # S0 기획 단계 — 원고 없이 기획서만 있고, 기획 다음 단계의 산출물도 없을 때만(v1.12-p2 리뷰 1차 I1).
    # 다음 단계 산출물이 있는데 원고를 못 찾으면 경로 문제이므로 예전처럼 입력 없음(종료 2)
    plan_stage = (not model.has_manuscript()
                  and (model.plan is not None or bool(model.plan_error))
                  and not downstream_artifacts(out_dir, cfg.paths.cards))
    if model.is_empty() or (not model.has_manuscript() and not plan_stage):
        report["input_empty"] = True
        searched = ""
        if cfg.output_searched:  # 설정 paths 없이 찾아본 곳(검증 F3 V-19)
            searched = (" (찾아본 출력 폴더: " + " · ".join(str(d) for d in cfg.output_searched)
                        + " — 출력 폴더나 그 부모를 주거나 techdoc.project.yaml의 paths:로 정한다)")
        report["warnings"].insert(0, "입력 없음 — 카드·렌더 트리를 찾지 못함: "
                                     f"{cfg.paths.cards} · {out_dir / 'document_draft.json'} · "
                                     f"{cfg.paths.render_tree}{searched}")
        if (out_dir / "writer_state.json").exists():
            report["warnings"].insert(1, "standard 모드 산출물(writer_state.json)이지만 카드가 "
                                         "없다 — document_draft.json·document_final.json·"
                                         "sections/section_*.json 중 카드가 든 파일이 없음")
        return report

    if plan_stage:
        report["plan_stage"] = True
        report["warnings"].append(
            "기획 단계로 판정 — 원고 없음(찾은 경로: "
            f"{cfg.paths.cards} · {out_dir / 'document_draft.json'} · {cfg.paths.render_tree} · "
            f"{cfg.paths.draft}; 기획서 {out_dir / 'plan' / '기획서.md'}) — 원고 게이트는 끄고 "
            "V101~V103만 판정")
    size_gates = size_record_gates()
    for gid in sorted(specs, key=_natural):
        spec = specs[gid]
        level = cfg.level_overrides.get(gid, spec.level)
        size_pinned = gid in size_gates
        if size_pinned:
            # E35 — 분량 게이트는 기록만. 아래 층 명세(시리즈 등)가 수준을 바꿨으면 무시하고 알린다
            if spec.level != SIZE_LEVEL:  # 표준 오류 출력은 CLI 한 곳(print_size_notices)
                add_notice(report["warnings"], size_level_notice(gid, spec.level))
            level = SIZE_LEVEL
        # 보고의 rules는 이 게이트가 집행하는 규칙 전부 — 공개 본체 규칙 + 아래 층 규칙(lower_rules)
        row = {"gate": gid, "title": spec.title, "rules": [*spec.rules, *spec.lower_rules],
               "layer": spec.layer,
               "core": list(spec.core), "level": level, "verdict": "", "reason": "",
               "targets_read": 0, "count": 0, "items": []}
        fn = funcs.get(gid)
        if gid in cfg.gates_off:
            row.update(verdict="skip", reason="설정으로 끔")
        elif spec.kinds and model.kind not in spec.kinds:
            row.update(verdict="skip", reason=f"문서 종류 밖({model.kind})")
        elif plan_stage and "plan" not in spec.inputs:
            # 원고 없이 기획서만 있는 S0 기획 단계(v1.12-p2) — 원고 게이트는 판정하지 않는다
            # (「있어야 함」 게이트가 원고 없음을 실패로 세지 않게). 기획 게이트(V101~V103)만 돈다
            row.update(verdict="skip", reason=PLAN_STAGE_REASON)
        elif fn is None:
            row.update(verdict="skip", reason="구현 없음")
        else:
            try:
                out = fn(model)
            except Exception as e:  # 게이트 하나의 결함이 실행 전체를 죽이지 않게
                msg = f"{gid}: {type(e).__name__}: {e}"
                report["gate_errors"].append(msg)
                row.update(verdict="skip", reason=f"게이트 오류 — {type(e).__name__}")
                summary["skip"] += 1
                report["results"].append(row)
                continue
            if spec.exemptable and model.exempt:
                items = [f for f in out.findings if not _exempted(gid, f.loc, model.exempt)]
                if len(items) < len(out.findings):
                    report["exempted"][gid] = len(out.findings) - len(items)
            else:
                items = list(out.findings)
            if size_pinned:  # E35 — 분량 지적은 모두 확인 목록(기록만)으로, 판정·건수 밖
                items = [f if f.kind in SIDE_LEVELS else replace(f, kind=RECORD_KIND) for f in items]
            records = [f for f in items if f.kind in SIDE_LEVELS]
            if records:  # 확인 목록(기록만·시범 항목) — 건수·판정 밖, 합계는 record_items·pilot_items(PD-06)
                items = [f for f in items if f.kind not in SIDE_LEVELS]
                row["records"] = [{"loc": f.loc, "msg": f.msg, "level": SIDE_LEVELS[f.kind]}
                                  for f in records]
                for f in records:
                    summary["record_items" if f.kind == RECORD_KIND else "pilot_items"] += 1
            row["targets_read"] = out.targets_read
            if getattr(out, "renumbered", 0):  # 순번을 단 되풀이 지적 수 — 있을 때만 행에(F111)
                row["renumbered"] = out.renumbered
            row["count"] = len(items)
            # 같은 (위치, 글) 지적 — 안전망(F111). 등록 게이트는 데코레이터가 되풀이에 순번을 달아
            # 늘 고유하다(건수 = 고유 지적 수). 등록 밖 함수가 내면 건수는 두고 따로 알린다
            dups = len(items) - len({(f.loc, f.msg) for f in items})
            if dups:
                row["duplicates"] = dups
                report["duplicates"][gid] = dups
            row["items"] = [{"loc": f.loc, "msg": f.msg, **({"kind": f.kind} if f.kind else {})}
                            for f in items]
            if out.targets_read == 0 and not items:
                if _expected(spec, model.kind, cfg.expects):
                    row.update(verdict="fail", count=1,
                               reason=f"있어야 할 대상이 없음({model.kind})")
                else:
                    row["verdict"] = "no-target"
            else:
                row["verdict"] = "fail" if items else "pass"
                # 알림 지적(kind=advisory)만 있으면 막지 않고 경고로 — 렌더는 바르게 읽었지만 원고 확인이
                # 필요한 것(c7 리뷰 I2: 모호한 줄인 번호). 다른 지적과 섞이면 게이트 수준 그대로
                if items and level in ("막음", "구조") and all(f.kind == ADVISORY_KIND for f in items):
                    level = "경고"
                    row.update(level=level, reason="알림 지적만 — 경고로 낮춤")
        summary[row["verdict"]] += 1
        if row["verdict"] == "fail":
            summary[_TOTAL_KEY[level]] += row["count"]
        report["results"].append(row)
    return report


def exit_code(report: dict) -> int:
    """0 통과 · 1 막음 수준 fail · 2 입력 없음 · 3 자기검사 실패·게이트 오류 (4 설정 오류는 CLI가 report 전에 낸다)."""
    if report.get("selftest_errors") or report.get("gate_errors"):
        return 3
    if report.get("input_empty"):
        return 2
    return 1 if report["summary"]["blocking_total"] > 0 else 0


def format_report(report: dict, top: int = 8) -> str:
    """사람이 읽는 표 — 시리즈 check_v2와 같은 열(ID·검사·대상·건수·상태)."""
    lines = [f"[qc] {report['root']} · kind={report['kind']} · plugin {report['plugin']}"]
    lines += [f"  [WARN] {w}" for w in report["warnings"]]
    lines += [f"  [SELFTEST] {e}" for e in report.get("selftest_errors", [])]
    lines += [f"  [GATE ERROR] {e}" for e in report.get("gate_errors", [])]
    lines += [f"  [면제] {g} {n}건" for g, n in sorted(report.get("exempted", {}).items())]
    lines += [f"  [중복] {g} {n}건 — 같은 위치·같은 글(건수에는 그대로 듦)"
              for g, n in sorted(report.get("duplicates", {}).items(), key=lambda x: _natural(x[0]))]
    lines += [f"  [순번] {r['gate']} {r['renumbered']}건 — 같은 자리 같은 결손 되풀이(건수에 듦)"
              for r in report["results"] if r.get("renumbered")]
    # ID 칸 폭 = 가장 긴 게이트 id + 2(긴 id가 검사 이름과 붙지 않게, 검증 V-24) — 짧으면 옛 폭 8
    w = max([8] + [len(r["gate"]) + 2 for r in report["results"]])
    lines.append(f"{'ID':<{w}}{'검사':<34}{'대상':>6}{'건수':>7}  상태")
    # 기획 단계면 원고 게이트 「끔」 행 100여 개를 한 줄로 접는다(리뷰 1차 M3) — JSON 결과는 그대로
    folded = [r for r in report["results"]
              if r["verdict"] == "skip" and r["reason"] == PLAN_STAGE_REASON]
    if folded:
        lines.append(f"  (원고 게이트 {len(folded)}종 끔 — {PLAN_STAGE_REASON})")
    for r in report["results"]:
        if any(r is f for f in folded):
            continue
        mark = _FAIL_MARK[r["level"]] if r["verdict"] == "fail" else _MARK[r["verdict"]]
        if r["reason"]:
            mark += f" ({r['reason']})"
        lines.append(f"{r['gate']:<{w}}{r['title'][:32]:<34}{r['targets_read']:>6}"
                     f"{r['count']:>7}  {mark}")
    s = report["summary"]
    lines.append(f"막음 {s['blocking_total']} · 경고 {s['warning_total']} · "
                 f"기록만 {s['record_total']} · 시범 {s['pilot_total']} "
                 f"(pass {s['pass']} / fail {s['fail']} / 대상 없음 {s['no-target']} / "
                 f"skip {s['skip']})"
                 + (f" · 확인 목록 기록만 {s.get('record_items', 0)}·시범 {s.get('pilot_items', 0)}"
                    if s.get("record_items") or s.get("pilot_items") else ""))
    for r in report["results"]:
        if r["verdict"] == "fail":
            lines += [f"  {r['gate']}  {it['loc']}  {it['msg']}" for it in r["items"][:top]]
    for r in report["results"]:
        lines += [f"  {r['gate']}  {it['loc']}  [{it.get('level', '기록만')}] {it['msg']}"
                  for it in r.get("records", [])[:top]]
    return "\n".join(lines)
