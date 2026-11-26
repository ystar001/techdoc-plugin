"""사후 대조 게이트 V104 기획 이행 대조 (v1.12-p7, 결정 E24, 설계 노트 4절 ⑧).

입력은 기획서(`DocModel.plan`)와 결과물 대조 입력(`DocModel.plan_trace` = `techdoc_core.plan.trace.TraceInputs`
— 책 IR·덱 IR·판 manifest). 대조 자체는 `techdoc_core.plan.trace.trace_plan`이 한다(결정적, 구조로만).

- 기획서 없음(기존 원고 legacy)·결과물 없음 → 대상 없음(no-target). 기존 프로젝트를 막지도 경고하지도 않는다.
- 본체 **경고** — 처음 쓰는 문서가 멈추지 않게(노트 ⑧, E18 ④와 같은 판단).
- 기획 밖 내용은 알림(`advisory`) 「기획 밖 내용 — 기획 개정 또는 별첨」 — 자르라고 하지 않는다(P0-02).
- 장별 계획/실제 시각 수는 측정으로 확인 목록(`records`, 기록만)에 남는다 — 건수·판정 밖.
- 지적은 규칙 id `V104`로 보고에 실리므로 `qc --recurring`(f2-3)이 따로 연결 코드 없이 모은다.
LLM 0회.
"""
from __future__ import annotations

from techdoc_core.plan.trace import GROUPS, TraceInputs, trace_plan
from techdoc_core.qc.gates.plan import _sample as _plan_sample
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import (
    ADVISORY_KIND,
    RECORD_KIND,
    Finding,
    GateOutput,
    Sample,
    gate,
)


def v104_core(model: DocModel) -> GateOutput:
    plan = model.plan
    inputs = model.plan_trace
    if plan is None or inputs is None:
        return GateOutput(0)
    res = trace_plan(plan, inputs)
    findings = [Finding(i.loc, i.msg, ADVISORY_KIND if i.advisory else "") for i in res.issues]
    for c in res.chapters:
        parts = "·".join(f"{k} {c.actual[k]}" for k in GROUPS)
        findings.append(Finding(
            f"기획서:장 구성/{c.plan_id}",
            f"측정 — 장 {c.plan_id} 시각 계획 {c.planned} · 실제 {c.actual_total} ({parts}) · "
            f"IR 장 {', '.join(c.ir_ids)} ({'같은 제목' if c.matched_by == 'title' else '장 id'})",
            RECORD_KIND))
    return GateOutput(res.targets, findings)


# ── 자기검사 표본: 표본 기획서(장 C1, 계획 시각 chart 1) + 작은 IR ──

def _sample(chapters: dict[str, tuple[str, tuple]] | None) -> DocModel:
    from techdoc_core.plan.trace import IRChapterView

    m = _plan_sample()
    if chapters is not None:
        m.plan_trace = TraceInputs(ir=[IRChapterView(cid, cid, "A", "본편", md, figs)
                                       for cid, (md, figs) in chapters.items()])
    return m


V104 = gate("V104", samples=[
    Sample(_sample(None), 0),  # 결과물 없음 — 대상 없음
    Sample(_sample({"C1": ("# C1\n", (("f1", "chart"),))}), 1),  # 계획대로 — 측정 1건만
    Sample(_sample({"C1": ("# C1\n", ())}), 2),  # 시각 모자람 + 측정
    Sample(_sample({"X1": ("# X1\n", ())}), 2),  # 기획 장 없음 + 기획 밖 알림
])(v104_core)
