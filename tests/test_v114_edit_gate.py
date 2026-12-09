"""PLG-edit 게이트·/techdoc 편집 단계·resume --from edit (v1.14 Task 5). 시험 글은 새로 지은 중립 문장."""
import hashlib
import json
from pathlib import Path

from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.engine import run_selftests
from techdoc_core.qc.gates.edit import load_edit_inputs
from techdoc_core.qc.registry import REGISTRY

ROOT = Path(__file__).resolve().parent.parent


def _mk(tmp_path, with_review=True, changed=(), fixed=()):
    cards = tmp_path / "cards"
    cards.mkdir()
    inputs = []
    for cid in ("1.1", "1.2"):
        f = cards / f"{cid}_card.json"
        f.write_text(json.dumps({"id": cid, "sections": {"s1": {"title": "t", "body": "글 하나."}}}), encoding="utf-8")
        inputs.append({"card_id": cid, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()})
    if with_review:
        e = tmp_path / "edit"
        e.mkdir()
        (e / "edit_review_r1.json").write_text(json.dumps({"round": 1, "inputs": inputs}), encoding="utf-8")
        if fixed:
            (e / "handoff_r1.json").write_text(json.dumps({"findings": [{"id": "E1", "target": fixed[0]}]}), encoding="utf-8")
            (e / "edit_result_r1.json").write_text(json.dumps({"fixed": ["E1"]}), encoding="utf-8")
    for cid in changed:
        (cards / f"{cid}_card.json").write_text(json.dumps({"id": cid, "x": "바뀜"}), encoding="utf-8")
    return tmp_path


def _findings(tmp_path):
    inp = load_edit_inputs(tmp_path, ["1.1", "1.2"])
    from dataclasses import replace

    from techdoc_core.qc.registry import sample_model
    m = replace(sample_model(cards={"1.1": {}, "1.2": {}}), edit=inp)
    return REGISTRY["PLG-edit"](m).findings


def test_old_output_only_warns(tmp_path):
    _mk(tmp_path, with_review=False)
    f = _findings(tmp_path)
    assert len(f) == 1 and "편집 검토 없음" in f[0].msg


def test_changed_after_review_warns(tmp_path):
    _mk(tmp_path, changed=("1.2",))
    f = _findings(tmp_path)
    assert len(f) == 1 and f[0].loc == "1.2" and "바뀜" in f[0].msg


def test_fixed_cards_not_flagged(tmp_path):
    _mk(tmp_path, changed=("1.2",), fixed=("1.2",))
    assert _findings(tmp_path) == []


def test_unchanged_clean(tmp_path):
    _mk(tmp_path)
    assert _findings(tmp_path) == []


def test_gate_registered_warning():
    specs = load_gate_specs([("core", core_bundle_dir())])
    assert specs["PLG-edit"].level == "경고"
    assert len(specs) == 113
    assert run_selftests({"PLG-edit": REGISTRY["PLG-edit"]}) == []


def test_techdoc_cmd_order():
    t = (ROOT / "commands/techdoc.md").read_text(encoding="utf-8")
    assert t.index("### Phase 6: 별첨") < t.index("### Phase 6.5: 편집 검토") < t.index("### Phase 7: 최종 품질 검증")
    r = (ROOT / "commands/techdoc-resume.md").read_text(encoding="utf-8")
    assert "review|edit|render" in r.split("\n")[3]


def _write_result(tmp_path, card_id, **extra):
    e = tmp_path / "edit"
    f = tmp_path / "cards" / f"{card_id}_card.json"
    res = {"fixed": ["E1"], "after_hashes": {card_id: hashlib.sha256(f.read_bytes()).hexdigest()}}
    res.update(extra)
    (e / "edit_result_r1.json").write_text(json.dumps(res), encoding="utf-8")


def test_i1_fixed_then_changed_again_warns(tmp_path):
    _mk(tmp_path, changed=("1.2",), fixed=("1.2",))
    _write_result(tmp_path, "1.2")
    assert _findings(tmp_path) == []   # 고침 직후 그대로 -> 0
    (tmp_path / "cards" / "1.2_card.json").write_text(json.dumps({"id": "1.2", "y": "또 바뀜"}), encoding="utf-8")
    f = _findings(tmp_path)
    assert len(f) == 1 and f[0].loc == "1.2" and "바뀜" in f[0].msg


def test_i1_after_writes_after_hashes(tmp_path):
    from scripts import edit_check
    _mk(tmp_path, changed=("1.2",), fixed=("1.2",))
    (tmp_path / "edit" / "edit_result_r1.json").unlink()
    (tmp_path / "edit" / "handoff_r1.json").write_text(json.dumps({"findings": [
        {"id": "E1", "kind": "term", "target": "1.2", "quote": "없는 문장"}]}), encoding="utf-8")
    edit_check.run_backup(tmp_path, 1)
    edit_check.run_after(tmp_path, 1)
    res = json.loads((tmp_path / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    f = tmp_path / "cards" / "1.2_card.json"
    assert res["after_hashes"] == {"1.2": hashlib.sha256(f.read_bytes()).hexdigest()}


def test_m1_added_card_after_review_warns(tmp_path):
    _mk(tmp_path)
    (tmp_path / "cards" / "A.1.L1_card.json").write_text(json.dumps({"id": "A.1.L1"}), encoding="utf-8")
    inp = load_edit_inputs(tmp_path, ["1.1", "1.2", "A.1.L1"])
    from dataclasses import replace

    from techdoc_core.qc.registry import sample_model
    m = replace(sample_model(cards={"1.1": {}, "1.2": {}, "A.1.L1": {}}), edit=inp)
    f = REGISTRY["PLG-edit"](m).findings
    assert len(f) == 1 and f[0].loc == "A.1.L1" and "추가됨" in f[0].msg


def _two_round(tmp_path):
    """카드 A(1.1)·B(1.2): r1 inputs {A,B}·r1 after {A}, r2 inputs {A}만·r2 after {A} — 정상 2회차 출력."""
    _mk(tmp_path)
    e = tmp_path / "edit"
    h = lambda c: hashlib.sha256((tmp_path / "cards" / f"{c}_card.json").read_bytes()).hexdigest()  # noqa: E731
    (e / "edit_result_r1.json").write_text(json.dumps({"fixed": [], "after_hashes": {"1.1": h("1.1")}}), encoding="utf-8")
    (e / "edit_review_r2.json").write_text(json.dumps(
        {"round": 2, "inputs": [{"card_id": "1.1", "sha256": h("1.1")}]}), encoding="utf-8")
    (e / "edit_result_r2.json").write_text(json.dumps({"fixed": [], "after_hashes": {"1.1": h("1.1")}}), encoding="utf-8")


def test_i1r2_two_rounds_clean(tmp_path):
    _two_round(tmp_path)
    assert _findings(tmp_path) == []


def test_i1r2_two_rounds_other_card_changed_warns(tmp_path):
    _two_round(tmp_path)
    (tmp_path / "cards" / "1.2_card.json").write_text(json.dumps({"id": "1.2", "z": "바뀜"}), encoding="utf-8")
    f = _findings(tmp_path)
    assert len(f) == 1 and f[0].loc == "1.2" and "바뀜" in f[0].msg


def test_i1r2_two_rounds_new_card_added_warns(tmp_path):
    _two_round(tmp_path)
    (tmp_path / "cards" / "A.1.L1_card.json").write_text(json.dumps({"id": "A.1.L1"}), encoding="utf-8")
    inp = load_edit_inputs(tmp_path, ["1.1", "1.2", "A.1.L1"])
    from dataclasses import replace

    from techdoc_core.qc.registry import sample_model
    f = REGISTRY["PLG-edit"](replace(sample_model(cards={"1.1": {}, "1.2": {}, "A.1.L1": {}}), edit=inp)).findings
    assert len(f) == 1 and f[0].loc == "A.1.L1" and "추가됨" in f[0].msg
