"""편집 검토 확인 게이트 `PLG-edit` (v1.14 Task 5, 설계 4.5).

`/techdoc`의 편집 단계(`/techdoc-review --domain prose`)가 돌았는지, 판정 뒤 카드가 바뀌지 않았는지를 곁 파일
`<출력>/edit/`로 본다. 카드 스키마는 보지 않고 카드 파일의 sha256만 비교한다.

- 카드가 있는데 `edit/edit_review_r*.json`이 없다 → 「편집 검토 없음」 1건(옛 출력도 이 경고만 받는다)
- 있으면 마지막 회차 `inputs`의 해시 또는 그 회차 이상 `edit_result`의 `after_hashes`(편집 고침·되돌림을 마친
  직후 해시)와 다른 카드마다 「편집 검토 뒤 바뀜」 — 고침 뒤 또 바뀐 카드도 잡는다. inputs에 없는 카드는
  「편집 검토 뒤 추가됨」. after_hashes 없는 옛 결과 파일은 `fixed` 대상 카드를 통째로 제외한다(하위 호환).

수준은 본체 「경고」 — 렌더를 막지 않는다. LLM 0회.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import Finding, GateOutput, Sample, gate, sample_model

GATE_ID = "PLG-edit"
# 다시 돌리는 절차 — 앞 회차 파일을 옮긴 뒤 1회차부터(재진입 규약은 /techdoc-review 편집 검토 갈래)
RESTART_HINT = "edit_check --restart 뒤 /techdoc-review --domain prose 1회차"


@dataclass(frozen=True)
class EditGateInputs:
    """편집 곁 파일 읽은 값. review_round None = 판정 파일 없음."""
    review_round: int | None = None
    inputs: dict[str, str] = field(default_factory=dict)   # 카드별 가장 늦은 판정 때의 {카드 id: sha256}
    fixed_cards: frozenset[str] = frozenset()               # (옛 결과 파일) after_hashes 없이 편집 고침이 바꾼 카드 — 통째 제외
    current: dict[str, str] = field(default_factory=dict)   # 지금 {카드 id: sha256}
    after: dict[str, frozenset[str]] = field(default_factory=dict)   # 편집 고침 직후 허용 해시 {카드 id: {sha256}}


def _round_of(p: Path) -> int:
    return int(re.search(r"_r(\d+)\.json$", p.name).group(1))


def _read(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_edit_inputs(out_dir: Path, card_ids, cards_dir: Path | None = None) -> EditGateInputs:
    """`cards_dir`는 qc 설정의 카드 폴더(`cfg.paths.cards`) — 없으면 `<출력>/cards`."""
    out = Path(out_dir)
    cdir = Path(cards_dir) if cards_dir is not None else out / "cards"
    current = {}
    for cid in card_ids:
        f = cdir / f"{cid}_card.json"
        if f.is_file():
            current[str(cid)] = hashlib.sha256(f.read_bytes()).hexdigest()
    d = out / "edit"
    reviews = sorted(d.glob("edit_review_r*.json"), key=_round_of) if d.is_dir() else []
    if not reviews:
        return EditGateInputs(None, {}, frozenset(), current)
    n = _round_of(reviews[-1])
    inputs: dict[str, str] = {}        # 카드별 「그 카드가 든 가장 늦은 판정 회차」의 해시(2회차 판정은 지적 대상 카드만 담는다)
    card_round: dict[str, int] = {}
    for rv in reviews:
        for i in (_read(rv) or {}).get("inputs", []):
            if isinstance(i, dict):
                inputs[str(i.get("card_id"))] = str(i.get("sha256", ""))
                card_round[str(i.get("card_id"))] = _round_of(rv)
    fixed: set[str] = set()
    after: dict[str, frozenset[str]] = {}
    for res in d.glob("edit_result_r*.json"):
        if not re.fullmatch(r"edit_result_r\d+\.json", res.name):   # 재실행 사본(.prev.json)은 보지 않는다
            continue
        r = _round_of(res)
        data = _read(res) or {}
        ah = data.get("after_hashes")
        if isinstance(ah, dict) and (ah or not data.get("fixed")):
            for cid, h in ah.items():
                if r >= card_round.get(str(cid), 0):
                    after[str(cid)] = after.get(str(cid), frozenset()) | {str(h)}
            continue
        ids = set(data.get("fixed") or [])   # 옛 결과 파일(after_hashes 없음) — 고침 대상 카드는 통째로 제외(하위 호환)
        hand = _read(d / f"handoff_r{r}.json") or {}
        fixed |= {str(f.get("target")) for f in hand.get("findings", [])
                  if f.get("id") in ids and r >= card_round.get(str(f.get("target")), 0)}
    return EditGateInputs(n, inputs, frozenset(fixed), current, after)


def _natural(cid: str) -> tuple:
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", cid))


def _sample(expect: int, **kw) -> Sample:
    m = sample_model(cards={"1.1": {"sections": {"s1": {"title": "t", "body": "글."}}}})
    return Sample(replace(m, **kw), expect)


@gate(GATE_ID, samples=[
    _sample(0),
    _sample(1, edit=EditGateInputs(None, {}, frozenset(), {"1.1": "aa"})),
    _sample(0, edit=EditGateInputs(1, {"1.1": "aa"}, frozenset(), {"1.1": "aa"})),
    _sample(1, edit=EditGateInputs(1, {"1.1": "aa"}, frozenset(), {"1.1": "bb"})),
    _sample(0, edit=EditGateInputs(1, {"1.1": "aa"}, frozenset({"1.1"}), {"1.1": "bb"})),
])
def plg_edit(model: DocModel) -> GateOutput:
    e = model.edit
    if e is None or not model.cards:
        return GateOutput(0)
    if e.review_round is None:
        return GateOutput(len(model.cards), [Finding("", "편집 검토 없음 — 출력 폴더 edit/에 판정 파일"
                                                         "(edit_review_r*.json)이 없다(/techdoc-review --domain prose를 돌린다)")])
    findings: list[Finding] = []
    for cid in sorted(set(e.current) - set(e.inputs), key=_natural):
        findings.append(Finding(cid, f"편집 검토 뒤 추가됨 — 카드가 {e.review_round}회차 판정 inputs에 없다"
                                     "(검토 뒤 늘어난 카드) — 편집 검토를 처음부터 다시 돌린다"
                                     f"({RESTART_HINT})"))
    for cid in sorted(e.inputs, key=_natural):
        now = e.current.get(cid)
        if now is None or now == e.inputs[cid] or cid in e.fixed_cards or now in e.after.get(cid, ()):
            continue
        findings.append(Finding(cid, f"편집 검토 뒤 바뀜 — 카드가 {e.review_round}회차 판정 뒤에 고쳐졌다"
                                     "(편집 고침 기록에 없음) — 편집 검토를 처음부터 다시 돌린다"
                                     f"({RESTART_HINT})"))
    return GateOutput(len(e.current), findings)
