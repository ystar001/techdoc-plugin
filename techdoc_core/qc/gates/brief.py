"""단계 규칙 전달 확인 게이트 `PLG-brief` (v1.13 k11, 설계 G.6, 결정 E31).

작성자가 그 단계의 규칙 묶음(brief, `techdoc_core.rules.compile`)을 받았는지를 곁 파일로 본다 — 출력 폴더
`.techdoc/compile_log.jsonl`(메인 세션이 compile한 기록)과 `.techdoc/brief_receipts.jsonl`(끝 보고의 brief_id를 받은
영수증). 카드 스키마·`writer_state.json`은 보지 않는다.

카드마다(마지막 영수증 기준):
- 영수증 없음 → 「규칙 미전달」
- 영수증의 brief_id가 compile 기록에 없음 → 「잘못된 영수증」
- 그 brief의 해시가 지금 규칙으로 다시 compile한 해시와 다름 → 「낡은 규칙으로 씀」

compile 기록·영수증이 하나도 없으면(옛 프로젝트) 대상 없음. 수준은 본체 「경고」 — 영수증이 없다고 작성을 막지
않는다(설계 3절 6, `test_k11_missing_receipt_warns_not_blocks`). 이 판정이 원장 원인 「미전달」 대 「주입됐으나 무시」를
가르는 근거다(설계 H.3). LLM 0회.
"""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import Finding, GateOutput, Sample, gate, sample_model

GATE_ID = "PLG-brief"


def _natural(cid: str) -> tuple:
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", cid))


def _sample_inputs():
    from techdoc_core.rules.compile import BriefInputs

    return BriefInputs(Path("."), [{"brief_id": "abcd1234", "stage": "write", "hash": "00000000"}], [])


def _sample(expect: int, **kw) -> Sample:
    m = sample_model(cards={"1.1": {"sections": {"s1": {"title": "t", "body": "글 [REF-001]."}}}})
    return Sample(replace(m, **kw), expect)


@gate(GATE_ID, samples=[_sample(0), _sample(1, briefs=_sample_inputs())])
def plg_brief(model: DocModel) -> GateOutput:
    inputs = model.briefs
    if inputs is None or not model.cards:
        return GateOutput(0)
    from techdoc_core.bundles.loader import core_bundle_dir
    from techdoc_core.rules.compile import build_brief
    from techdoc_core.rules.exceptions import RuleLoadError

    log = {str(r.get("brief_id")): r for r in inputs.log if r.get("brief_id")}
    by_target: dict[str, list[dict]] = {}
    for r in inputs.receipts:
        by_target.setdefault(str(r.get("target")), []).append(r)
    layers = list(model.layers) or [("core", core_bundle_dir())]
    current: dict[tuple, str] = {}
    findings: list[Finding] = []
    for cid in sorted(model.cards, key=_natural):
        recs = by_target.get(cid)
        if not recs:
            findings.append(Finding(cid, "규칙 미전달 — 이 카드를 쓴 작성자에게 단계 규칙 묶음(brief)을 넘긴 영수증이 "
                                         "없다(메인 세션이 compile_brief 뒤 끝 보고의 brief_id로 --receipt를 남긴다)"))
            continue
        last = recs[-1]
        bid = str(last.get("brief_id"))
        entry = log.get(bid)
        if entry is None:
            findings.append(Finding(cid, f"잘못된 영수증 — brief_id {bid}가 compile 기록에 없다(작성자가 brief 파일을 "
                                         "읽지 않았거나 다른 실행의 값)"))
            continue
        key = (entry.get("stage"), entry.get("perspective"), entry.get("kind"))
        if key not in current:
            try:
                current[key] = build_brief(str(key[0]), layers=layers, kind=key[2], perspective=key[1]).hash8
            except (RuleLoadError, ValueError) as e:
                current[key] = f"오류: {e}"
        if current[key] != entry.get("hash"):
            findings.append(Finding(cid, f"낡은 규칙으로 씀 — brief {bid}(해시 {entry.get('hash')})가 지금 규칙으로 다시 "
                                         f"compile한 결과({current[key]})와 다르다 — 규칙 묶음이 바뀐 뒤 다시 쓰거나 "
                                         "확인한다"))
    return GateOutput(len(model.cards), findings)
