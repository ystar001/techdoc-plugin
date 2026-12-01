"""규칙 기록 꼴 `techdoc-rule/2`·id 접두 레지스트리·계산 집행 상태·등급별 허용·경과 (v1.12-k4, 결정 E28).

설계 `docs/superpowers/specs/2026-11-26-rule-system-design.md` B.1·B.3·B.5·E·F.2. 예는 모두 합성이다.
"""
from __future__ import annotations

import copy

import pytest

from techdoc_core.rules.schema import (
    RuleRecord,
    RuleSchemaError,
    check_rule_id,
    computed_polarity,
    id_family,
)
from techdoc_core.rules.status import (
    StatusContext,
    allowed_without_plan,
    compute_status,
    is_transitional,
    status_problems,
)


def rule_dict(**over) -> dict:
    """완전한 M1 규칙 기록(합성). 덮을 칸만 넘긴다."""
    base = {
        "id": "QE-901",
        "title": "합성 규칙",
        "level": "M1",
        "statement": "산출물의 문장은 한 문서 안에서 한 꼴로 쓴다.",
        "rationale": "꼴이 섞이면 읽는 사람이 멈춘다.",
        "examples": {"bad": ["합성 나쁜 예"], "good": ["합성 좋은 예"]},
        "scope": {"deliverables": ["원고"], "areas": ["E"], "stages": ["write"], "layer": "core"},
        "core": ["쉬운 말"],
        "exceptions": {"deviation": "record", "allowed_when": "인용문"},
        "achieve": [{"means": "inject", "stage": "write"}],
        "check": [{"means": "gate", "ref": "V94", "action": "막음", "when": "write"}],
        "effective": {"since": "1.12.0", "grace_until": None},
        "lifecycle": {"status": "active", "since": "1.12.0"},
        "review_by": {"release": "1.13.0"},
        "history": [{"date": "2026-12-01", "change": "합성", "decided_by": "사용자"}],
        "tests": ["test_synthetic"],
    }
    out = copy.deepcopy(base)
    out.update(over)
    return out


def rec(**over) -> RuleRecord:
    return RuleRecord(**rule_dict(**over))


# ── id 접두 레지스트리 ──

def test_prefix_registry_rejects_unknown():
    known = {"K-01": "charter", "PR-03": "charter", "G-05": "charter", "P-002": "legacy",
             "W-201": "legacy", "Q1-030": "legacy", "Q5-055b": "legacy", "QA-101": "area",
             "QJ-001": "area", "DP-07": "deck", "P0-11": "p0", "P0-K01": "p0",
             "T-methodology-001": "kind", "D-001": "domain", "S-001": "series", "X-001": "project"}
    for rid, fam in known.items():
        assert id_family(rid) == fam, rid
        assert check_rule_id(rid) == fam
    for bad in ("Z-001", "QK-001", "K-1", "K-001", "Q0-001", "PR-1", "DP-001", "T-001x", "qa-101", ""):
        assert id_family(bad) is None, bad
        with pytest.raises(RuleSchemaError, match="접두"):
            check_rule_id(bad)
    with pytest.raises(ValueError, match="접두"):
        rec(id="ZZ-001")


def test_bundle_rulespec_uses_registry_legacy_pattern():
    # 옛 꼴 RuleSpec의 id 꼴은 레지스트리의 옛 꼴 갈래와 같다(접두 레지스트리 연결 — 받는 id는 그대로)
    from techdoc_core.bundles.schema import RuleSpec
    from techdoc_core.rules.schema import LEGACY_RULE_ID_PATTERN

    assert RuleSpec.model_fields["id"].metadata[0].pattern == LEGACY_RULE_ID_PATTERN


# ── 기록 꼴 ──

def test_record_minimal_m1_valid_and_polarity_computed():
    r = rec()
    assert r.level == "M1" and r.polarity is None
    assert computed_polarity(r) == "must"
    assert computed_polarity(rec(statement="도표 설명은 값을 글로 옮기지 않는다.")) == "must_not"
    assert computed_polarity(rec(level="MAY", exceptions={"deviation": "free"},
                                 statement="표 대신 그림을 쓴다.")) == "may"
    with pytest.raises(ValueError, match="polarity"):
        rec(polarity="must_not")  # 선언이 종결과 다르면 거부(종결이 정한다)


@pytest.mark.parametrize("drop", ["rationale", "examples", "exceptions", "tests", "review_by"])
def test_m1_required_fields(drop):
    d = rule_dict()
    del d[drop]
    with pytest.raises(ValueError):
        RuleRecord(**d)


def test_m1_needs_achieve_and_check_or_plan():
    with pytest.raises(ValueError, match="plan"):
        rec(check=[])
    r = rec(check=[], enforcement={"plan": {"task": "k10", "due": "1.13.0"}})
    assert r.enforcement.plan.task == "k10"


def test_deviation_kind_matches_level():
    with pytest.raises(ValueError, match="deviation"):
        rec(level="M0", id="K-09", exceptions={"deviation": "record"})
    with pytest.raises(ValueError, match="deviation"):
        rec(level="S", exceptions={"deviation": "record"})


def test_level_i_forbids_check_achieve_bad():
    with pytest.raises(ValueError, match="I"):
        rec(level="I", exceptions=None)
    r = rec(level="I", exceptions=None, achieve=[], check=[], examples=None)
    assert r.level == "I"


def test_promote_when_only_trial():
    pw = {"sample_n": 30, "precision_min": "tok.rules.precision_min", "recall_cases": "all"}
    with pytest.raises(ValueError, match="promote_when"):
        rec(lifecycle={"status": "active", "since": "1.12.0", "promote_when": pw})
    assert rec(lifecycle={"status": "trial", "since": "1.12.0",
                          "promote_when": pw}).lifecycle.promote_when.sample_n == 30


def test_decided_by_user_only():
    d = {"action": "경고", "by": "사용자", "ref": "설계 C.5 ⑨(E28)", "report": "배포 보고 경고 목록"}
    assert rec(enforcement={"decided": d}).enforcement.decided.by == "사용자"
    with pytest.raises(ValueError):
        rec(enforcement={"decided": {**d, "by": "에이전트"}})


def test_unknown_field_rejected():
    with pytest.raises(ValueError):
        rec(statment="오타 칸")


# ── 계산 집행 상태(F.2) ──

def _ctx(**kw) -> StatusContext:
    base = {"gate_levels": {"V94": "막음", "V95": "경고"}, "known_refs": {"plan_gate"},
            "review_has_rule": lambda ref, rid: True,
            "example_blocks": lambda r, c: True, "token_defined": lambda t: True}
    base.update(kw)
    return StatusContext(**base)


def test_status_computed_not_declared():
    # 선언 칸(enforcement.status)은 믿지 않는다 — 실재 게이트 수준(경고)으로 계산
    r = rec(check=[{"means": "gate", "ref": "V95", "action": "막음"}],
            enforcement={"status": "집행"})
    assert compute_status(r, _ctx()) == "경고만"
    # 게이트 레지스트리에 없는 ref는 매달린 참조 — 없는 것으로 센다
    r2 = rec(check=[{"means": "gate", "ref": "V999", "action": "막음"}], enforcement={"status": "집행"})
    assert compute_status(r2, _ctx()) == "부분"  # achieve만 남음
    r3 = rec(achieve=[], check=[{"means": "gate", "ref": "V999", "action": "막음"}],
             enforcement={"status": "집행", "plan": {"task": "k7", "due": "1.13.0"}})
    assert compute_status(r3, _ctx()) == "미집행"
    # 막음 게이트라도 bad 예가 실제로 막히지 않으면(L18) 집행이 아니다
    assert compute_status(rec(), _ctx(example_blocks=lambda r, c: False)) == "부분"
    assert compute_status(rec(), _ctx(example_blocks=lambda r, c: None)) == "부분"  # 미측정
    assert compute_status(rec(), _ctx()) == "집행"


def test_status_kinds():
    rv = {"means": "review", "ref": "perspective:문장", "kind": "checklist"}
    assert compute_status(rec(check=[{**rv, "blocking": True}]), _ctx()) == "사람(막음 판정)"
    assert compute_status(rec(check=[{**rv, "kind": "rubric", "threshold": "tok.design.min"}]),
                          _ctx()) == "사람(채점·문턱)"
    # 문턱 토큰을 확인하지 못하면(기본값) 채점·문턱으로 세지 않는다 — 확인 못 한 것은 낮게
    rubric = rec(check=[{**rv, "kind": "rubric", "threshold": "tok.design.min"}])
    assert compute_status(rubric, StatusContext(review_has_rule=lambda ref, rid: True)) == "사람(권고)"
    assert compute_status(rubric, _ctx(token_defined=lambda t: False)) == "사람(권고)"
    assert compute_status(rec(check=[rv]), _ctx()) == "사람(권고)"
    # 관점 지시문에 규칙 id가 없으면(L15) 그 검토는 없는 것
    assert compute_status(rec(check=[{**rv, "blocking": True}]),
                          _ctx(review_has_rule=lambda ref, rid: False)) == "부분"
    d = {"action": "경고", "by": "사용자", "ref": "설계 C.5 ⑨(E28)", "report": "목록"}
    assert compute_status(rec(check=[{"means": "gate", "ref": "V95"}],
                              enforcement={"decided": d}), _ctx()) == "결정된 경고"
    assert compute_status(rec(check=[{"means": "procedure", "ref": "plan_gate"}]), _ctx()) == "집행"
    assert compute_status(rec(check=[{"means": "procedure", "ref": "no_such"}]), _ctx()) == "부분"


def test_allowed_states_per_level():
    assert allowed_without_plan("M0") == {"집행", "사람(막음 판정)"}
    assert allowed_without_plan("M1") == {"집행", "사람(막음 판정)", "사람(채점·문턱)", "결정된 경고"}
    assert "미집행" in allowed_without_plan("S")
    m1 = rec(check=[{"means": "gate", "ref": "V95"}])
    assert status_problems(m1, "경고만", "1.12.0")  # M1 경고만은 plan 없이 허용 안 됨
    assert status_problems(m1, "결정된 경고", "1.12.0") == []
    planned = rec(enforcement={"plan": {"task": "k10", "due": "1.13.0"}})
    assert status_problems(planned, "경고만", "1.12.0") == []
    late = status_problems(planned, "경고만", "1.13.0")  # due ≤ 현재 판이면 실패
    assert late and "due" in late[0]
    m0 = rec(id="K-09", level="M0", exceptions={"deviation": "forbidden"})
    assert status_problems(m0, "사람(채점·문턱)", "1.12.0")
    s = rec(level="S", exceptions={"deviation": "free"})
    assert status_problems(s, "미집행", "1.12.0") == []


def test_grace_marks_transitional():
    r = rec(effective={"since": "1.12.0", "grace_until": "1.13.0"})
    assert is_transitional(r, "1.12.0") is True
    assert is_transitional(r, "1.12.5") is True
    assert is_transitional(r, "1.13.0") is False
    assert is_transitional(rec(), "1.12.0") is False  # 유예 없음
    s = rec(level="S", exceptions={"deviation": "free"},
            effective={"since": "1.12.0", "grace_until": "1.13.0"})
    assert is_transitional(s, "1.12.0") is False  # 경과는 M0·M1 산출물 위반만
    with pytest.raises(ValueError, match="한 판"):
        rec(effective={"since": "1.12.0", "grace_until": "1.14.0"})  # 유예는 한 판을 넘지 않는다
    with pytest.raises(ValueError, match="grace_until"):
        rec(effective={"since": "1.12.0", "grace_until": "1.12.0"})
