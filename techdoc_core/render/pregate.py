"""렌더 앞 서지 게이트 (v1.12-c2 — F89·F80①).

웹북·단일파일 HTML·PDF·DOCX를 만들기 전에 서지 게이트 V68·V8·V13·V45·V92를 돌린다. 막음 수준 지적이
있으면 렌더하지 않고(종료 1) 지적 표를 낸다. 경고는 표만 내고 진행한다. 게이트 수준은 `/techdoc-qc`와
같은 설정(`techdoc.project.yaml` — 문서 종류·시리즈 층이 올린 값 포함)을 따른다.

독자 산출물에 나오지 않는 것은 막지 않는다 — V8의 「고아 REF(목록에만 있고 안 쓰임)」는 참고문헌
쪽이 쓰인 문헌만 싣기 때문에 렌더에 영향이 없어 이 단계에서 뺀다(`/techdoc-qc`에는 그대로 남는다).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PREGATE_IDS = ("V68", "V8", "V13", "V45", "V92")  # V45는 md 원고(--from-md)의 가짜 링크 — V92와 겹치지 않게 나뉨
_UNUSED_KIND = "orphan"  # V8 「고아 REF」 지적 코드 — 렌더 결과에 영향 없음


@dataclass
class PregateResult:
    blocking: int
    warning: int
    text: str
    skipped: str = ""  # 입력이 없어 못 돌렸을 때 이유


def _refine(report: dict) -> None:
    """렌더에 영향 없는 지적(V8 고아 REF)을 빼고 합계를 다시 낸다."""
    for row in report["results"]:
        if row["gate"] != "V8" or row["verdict"] != "fail":
            continue
        row["items"] = [it for it in row["items"] if it.get("kind") != _UNUSED_KIND]
        row["count"] = len(row["items"])
        if not row["items"]:
            row["verdict"] = "pass"
    s = report["summary"]
    for k in ("pass", "fail", "no-target", "skip", "blocking_total", "warning_total",
              "record_total", "pilot_total"):
        s[k] = 0
    key = {"막음": "blocking_total", "구조": "blocking_total", "경고": "warning_total",
           "기록만": "record_total", "시범": "pilot_total"}
    for row in report["results"]:
        s[row["verdict"]] += 1
        if row["verdict"] == "fail":
            s[key[row["level"]]] += row["count"]


def run_pregate(*, project: Path | None, cards: Path | None, references: Path | None,
                draft_dir: Path | None = None, anchor: Path | None = None,
                ids: tuple[str, ...] = PREGATE_IDS) -> PregateResult:
    """서지 게이트를 돌려 표를 돌려준다.

    project: `techdoc.project.yaml`이 있는 프로젝트 루트(없으면 anchor 기준 본체 기본 + 문서 종류 묶음).
    cards: 카드 폴더(`*_card.json`) 또는 standard 모드 산출물이 든 `<산출물>/cards` 자리.
    references: reference_list.json. draft_dir: md 원고 폴더(`--from-md`).
    """
    import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
    from techdoc_core.bundles.loader import load_gate_specs
    from techdoc_core.qc.adapters import build_model
    from techdoc_core.qc.config import layer_dirs, load_config
    from techdoc_core.qc.engine import format_report, run_qc
    from techdoc_core.qc.model import TreeFile
    from techdoc_core.qc.registry import REGISTRY

    root = Path(project) if project else Path(anchor or ".")
    cfg = load_config(root)
    if cards is not None:
        cfg.paths.cards = Path(cards)
    if references is not None:
        cfg.paths.references = Path(references)
    model = build_model(root, cfg)
    if draft_dir is not None and Path(draft_dir).is_dir():
        d = Path(draft_dir)
        model.draft = [TreeFile(p.relative_to(d).as_posix(), p.read_text(encoding="utf-8", errors="replace"))
                       for p in sorted(d.rglob("*.md"))
                       if not p.name.startswith("_") and "참고문헌" not in p.name]
    specs = {g: s for g, s in load_gate_specs(layer_dirs(cfg)).items() if g in ids}
    report = run_qc(model, specs, dict(REGISTRY), cfg)
    if report["input_empty"]:
        return PregateResult(0, 0, "", skipped="원고 입력이 없어(카드·md 없음) 서지 게이트를 건너뜀")
    _refine(report)
    s = report["summary"]
    return PregateResult(s["blocking_total"], s["warning_total"], format_report(report))
