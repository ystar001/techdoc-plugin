"""게이트 등록 — 게이트 하나 = 함수 하나 (v1.11, 설계 D3.1).

함수 서명은 `(model: DocModel) -> GateOutput`. 읽은 대상 수와 지적 목록만 돌려주고,
판정(pass·fail·no-target·skip)과 집행 수준은 엔진이 정한다.
"""
from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from techdoc_core.qc.model import DocModel, TreeFile


@dataclass(frozen=True)
class Finding:
    loc: str
    msg: str
    kind: str = ""  # 지적 종류 코드 — 소비자(렌더 앞 게이트)가 글 앞머리 대신 이것으로 가른다


ADVISORY_KIND = "advisory"  # 알림 지적 — 이것만 있는 게이트 행은 경고로 낮춘다(엔진, c7 리뷰 I2)
# 기록만 지적 — 게이트 수준과 무관하게 건수·판정에 들지 않고 행의 `records`(확인 목록)에만 실린다
# (v1.12-e3, PD-06: 용어 대장의 뜻 한정 버린 말 `only_in_sense`는 사람이 뜻을 보고 가른다)
RECORD_KIND = "record"
# 시범 지적 — 같은 확인 목록에 「시범」으로 실린다(규칙 하나가 게이트보다 낮은 수준일 때, 예: V94 NC-02 본체 시범).
# 합계는 summary의 record_items·pilot_items — 기록만·시범 수준 게이트의 fail 건수(record_total·pilot_total)와 따로
PILOT_KIND = "pilot"
SIDE_LEVELS = {RECORD_KIND: "기록만", PILOT_KIND: "시범"}


@dataclass(frozen=True)
class GateOutput:
    targets_read: int
    findings: list[Finding] = field(default_factory=list)
    # 같은 자리 같은 결손이 되풀이돼 등록 단계가 「(같은 자리 n번째)」를 단 지적 수(F111, 건수에는 듦)
    renumbered: int = 0


@dataclass(frozen=True)
class Sample:
    model: DocModel
    expect: int


def unique_findings(findings: list[Finding]) -> list[Finding]:
    """같은 (위치, 글) 지적이 되풀이되면 두 번째부터 글 끝에 「같은 자리 n번째」를 단다 (F111).

    같은 결손이 한 자리에 여러 번 있으면(같은 꼴의 표 두 개 등) 원본처럼 결손 수만큼 세되, 지적마다
    대상이 달라 (위치, 글)이 고유하다. 첫 지적과 순서·종류(kind)는 그대로 — 건수는 줄지 않는다."""
    seen: set[tuple[str, str]] = set()
    nth: dict[tuple[str, str], int] = {}
    out: list[Finding] = []
    for f in findings:
        key = (f.loc, f.msg)
        if key in seen:
            n = nth.get(key, 1)
            while True:
                n += 1
                msg = f"{f.msg} (같은 자리 {n}번째)"
                if (f.loc, msg) not in seen:
                    break
            nth[key] = n
            f = Finding(f.loc, msg, f.kind)
            key = (f.loc, msg)
        seen.add(key)
        out.append(f)
    return out


GateFunc = Callable[[DocModel], GateOutput]
REGISTRY: dict[str, GateFunc] = {}


def gate(gate_id: str, samples: list[Sample] | None = None):
    """게이트 함수 등록 데코레이터. 같은 id를 두 번 등록하면 ValueError."""

    def deco(fn: GateFunc) -> GateFunc:
        if gate_id in REGISTRY:
            raise ValueError(f"게이트 {gate_id} 중복 등록")

        @functools.wraps(fn)
        def run(model: DocModel) -> GateOutput:
            # 모든 게이트 지적을 (위치, 글) 고유로(F111) — 건수는 그대로, 되풀이에 순번
            out = fn(model)
            keys = {(f.loc, f.msg) for f in out.findings}
            if len(keys) == len(out.findings):
                return out
            return GateOutput(out.targets_read, unique_findings(out.findings),
                              len(out.findings) - len(keys))

        run.gate_id = gate_id  # type: ignore[attr-defined]
        run.samples = list(samples or [])  # type: ignore[attr-defined]
        REGISTRY[gate_id] = run
        return run

    return deco


def sample_model(*, root: Path | None = None, kind: str = "tech_report",
                 cards: dict[str, dict] | None = None, tree: dict[str, str] | None = None,
                 references: list[dict] | None = None, reference_md: dict[str, str] | None = None,
                 exempt: dict[str, dict] | None = None, extra: dict | None = None,
                 draft: dict[str, str] | None = None, outline: dict | None = None,
                 numbering: dict | None = None, image_license: str | None = None,
                 standard: dict | None = None, load_errors: list[str] | None = None,
                 output=None) -> DocModel:
    """자기검사·테스트용 작은 모델."""
    return DocModel(
        root=root or Path("."),
        kind=kind,
        cards=dict(cards or {}),
        tree=[TreeFile(k, v) for k, v in (tree or {}).items()],
        draft=[TreeFile(k, v) for k, v in (draft or {}).items()],
        references=list(references or []),
        reference_md=[TreeFile(k, v) for k, v in (reference_md or {}).items()],
        outline=dict(outline or {}),
        numbering=dict(numbering or {}),
        exempt=dict(exempt or {}),
        extra=dict(extra or {}),
        image_license=image_license,
        standard=standard,
        load_errors=list(load_errors or []),
        output=output,
    )
