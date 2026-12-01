"""규칙 층 로더 — 옛 꼴 읽기·D.4 덮기 표·예외·오탐 판정·정정 대장 읽기·qc 지적 집합 고정 (v1.12-k4, 결정 E28).

설계 `docs/superpowers/specs/2026-11-26-rule-system-design.md` B.4·B.5·D.4·E·J.2 k4.
"""
from __future__ import annotations

import contextlib
import io
import json
from datetime import date
from pathlib import Path

import pytest
import yaml

from scripts.qc import main as qc_main
from techdoc_core.bundles.loader import core_bundle_dir
from techdoc_core.qc.config import load_config, load_rules
from techdoc_core.rules.loader import RuleLoadError, load_rule_set
from tests.test_rules_schema import rule_dict

FIXTURE = Path(__file__).parent / "fixtures" / "rules" / "qc_pin_k4.json"


def _write_rules(directory: Path, rows: list[dict], name: str = "rules_a.yaml") -> Path:
    d = directory / "rules"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(yaml.safe_dump({"schema": "techdoc-rule/2", "rules": rows},
                                         allow_unicode=True, sort_keys=False), encoding="utf-8")
    return directory


def _m0(**over) -> dict:
    return rule_dict(**{"id": "K-09", "level": "M0", "exceptions": {"deviation": "forbidden"},
                        "statement": "근거 없는 사실을 쓰지 않는다.", **over})


def _exc(**over) -> dict:
    row = {"id": "DV-20261201-001", "rule": "QE-901",
           "scope": {"cards": ["S3-02"], "deliverables": ["원고"]},
           "reason": "원자료 표 머리를 그대로 옮겨야 하는 비교표", "approved_by": "사용자",
           "approved_at": "2026-12-01", "approval_token": "tok-abc12345", "expires": "1.13.0"}
    row.update(over)
    return row


def _write_exceptions(directory: Path, rows: list[dict]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "exceptions.yaml").write_text(yaml.safe_dump(rows, allow_unicode=True),
                                               encoding="utf-8")


def _load(tmp_path: Path, layers: dict[str, list[dict]], **kw):
    dirs = []
    for layer, rows in layers.items():
        d = tmp_path / layer
        _write_rules(d, rows)
        dirs.append((layer, d))
    return load_rule_set(dirs, version=kw.pop("version", "1.12.0"), **kw)


# ── 옛 꼴 읽기 ──

def _legacy_rows() -> list[dict]:
    """옛 꼴 `rules.yaml` 행 — v1.12-k5부터 본체는 새 꼴이라 옛 꼴 보기로 만든다."""
    from techdoc_core.rules.legacy_view import core_rows

    return core_rows()


def test_legacy_rules_yaml_loads_with_warning(tmp_path):
    """옛 꼴 `rules.yaml`(아래 층·옛 프로젝트)은 그대로 읽고 「옛 꼴」 경고를 단다. 본체는 k5부터 새 꼴."""
    rows = _legacy_rows()
    old_core = tmp_path / "old"
    old_core.mkdir()
    (old_core / "rules.yaml").write_text(yaml.safe_dump(rows, allow_unicode=True), encoding="utf-8")
    rs = load_rule_set([("core", old_core)], version="1.12.0")
    assert len(rs.legacy_rules) == len(rows) and rs.records == {}
    assert any("옛 꼴" in w and "rules.yaml" in w for w in rs.warnings)
    real = load_rule_set([("core", core_bundle_dir())], version="1.12.0")
    # 옛 꼴 보기는 옛 id 꼴만 — 새 접두(헌장·QA~QJ·DP, k6)·참고 등급은 규칙 기록에만 있다
    assert real.legacy_rules == {} and {r["id"] for r in rows} <= set(real.records)
    assert real.legacy_principles is not None and real.legacy_principles.items
    old = [w for w in real.warnings if "옛 꼴" in w]
    assert any("principles.yaml" in w for w in old) and not any("rules.yaml" in w for w in old)


def test_legacy_and_new_same_id_rejected(tmp_path):
    core = _write_rules(tmp_path / "core", [rule_dict(id="P-002")])
    (core / "rules.yaml").write_text(yaml.safe_dump(_legacy_rows(), allow_unicode=True), encoding="utf-8")
    with pytest.raises(RuleLoadError, match="P-002"):
        load_rule_set([("core", core)], version="1.12.0")


def test_new_form_layers_and_prefixes(tmp_path):
    rs = _load(tmp_path, {"core": [rule_dict()],
                          "kind": [rule_dict(id="T-methodology-001",
                                             scope={"layer": "kind", "areas": ["B"]})]})
    assert set(rs.records) == {"QE-901", "T-methodology-001"}
    assert rs.layer_of["T-methodology-001"] == "kind"
    with pytest.raises(RuleLoadError, match="머리글자"):
        _load(tmp_path / "b", {"core": [rule_dict()],
                               "kind": [rule_dict(id="QE-902", scope={"layer": "kind"})]})
    with pytest.raises(RuleLoadError, match="override"):
        _load(tmp_path / "c", {"core": [rule_dict()], "kind": [rule_dict(scope={"layer": "kind"})]})


def test_level_i_only_in_guidance(tmp_path):
    i_row = rule_dict(id="QA-120", level="I", exceptions=None, achieve=[], check=[], examples=None)
    with pytest.raises(RuleLoadError, match="guidance"):
        _load(tmp_path, {"core": [i_row]})
    core = tmp_path / "g"
    _write_rules(core, [i_row], name="guidance.yaml")
    assert load_rule_set([("core", core)], version="1.12.0").records["QA-120"].level == "I"


def test_declared_status_ignored_with_warning(tmp_path):
    rs = _load(tmp_path, {"core": [rule_dict(enforcement={"status": "집행"})]})
    assert rs.declared_status == {"QE-901": "집행"}
    assert any("선언" in w and "QE-901" in w for w in rs.warnings)


# ── D.4 덮기 표 ──

def test_m0_override_rejected(tmp_path):
    over = {"id": "K-09", "override": True, "why": "이 종류는 다르다"}
    cases = {
        "action": {**over, "check": [{"means": "gate", "ref": "V94", "action": "경고"}]},
        "statement": {**over, "statement": "근거 없는 사실을 되도록 쓰지 않는다."},
        "level": {**over, "level": "M1", "exceptions": {"deviation": "record"}},
        "scope": {**over, "scope": {"layer": "core", "deliverables": ["원고"], "areas": ["E"],
                                    "stages": ["review"]}},
    }
    for name, row in cases.items():
        with pytest.raises(RuleLoadError, match="M0"):
            _load(tmp_path / name, {"core": [_m0()], "kind": [row]})
    # 더 엄격하게(검사 더하기)는 막지 않는다(D.4 표 — 올리기 자유)
    up = {**over, "check": [*_m0()["check"], {"means": "gate", "ref": "V95", "action": "막음"}]}
    rs = _load(tmp_path / "up", {"core": [_m0()], "kind": [up]})
    assert len(rs.records["K-09"].check) == 2
    # 아래 층은 M0을 새로 만들지 못한다(헌장은 본체뿐)
    with pytest.raises(RuleLoadError, match="M0"):
        _load(tmp_path / "new", {"core": [rule_dict()],
                                 "kind": [_m0(id="T-x-001", scope={"layer": "kind"})]})
    # why 없는 override도 거부
    with pytest.raises(RuleLoadError, match="why"):
        _load(tmp_path / "nowhy", {"core": [rule_dict()],
                                   "kind": [{"id": "QE-901", "override": True, "rationale": "x"}]})


def test_m1_action_downgrade_requires_exception(tmp_path):
    down = {"id": "QE-901", "override": True, "why": "비교표 머리",
            "check": [{"means": "gate", "ref": "V94", "action": "경고"}]}
    with pytest.raises(RuleLoadError, match="예외 기록"):
        _load(tmp_path / "a", {"core": [rule_dict()], "project": [down]})
    # 승인된 예외 기록을 가리키면 받아들이고 「예외 적용」으로 남긴다
    proj = tmp_path / "b" / "project"
    _write_exceptions(proj, [_exc()])
    rs = _load(tmp_path / "b", {"core": [rule_dict()],
                                "project": [{**down, "exception": "DV-20261201-001"}]})
    assert rs.records["QE-901"].check[0].action == "경고"
    assert any(n.kind == "예외 적용" and n.rule_id == "QE-901" for n in rs.notes)
    # 승인 토큰 없는 예외는 근거가 되지 못한다
    proj = tmp_path / "c" / "project"
    _write_exceptions(proj, [_exc(approval_token="")])
    with pytest.raises(RuleLoadError, match="예외 기록"):
        _load(tmp_path / "c", {"core": [rule_dict()],
                               "project": [{**down, "exception": "DV-20261201-001"}]})
    # M1 등급 내리기는 예외로도 불가
    with pytest.raises(RuleLoadError, match="등급"):
        _load(tmp_path / "d", {"core": [rule_dict()],
                               "project": [{"id": "QE-901", "override": True, "why": "x",
                                            "level": "S", "exceptions": {"deviation": "free"}}]})
    # S는 why만으로 낮추고 qc 보고·원장용 기록을 남긴다
    s = rule_dict(id="QE-910", level="S", exceptions={"deviation": "free"})
    rs = _load(tmp_path / "e", {"core": [s],
                                "project": [{"id": "QE-910", "override": True, "why": "이 문서는 초안",
                                             "check": [{"means": "gate", "ref": "V94",
                                                        "action": "기록만"}]}]})
    assert [n.kind for n in rs.notes] == ["낮춘 것"]


_TWO_ACHIEVE = [{"means": "inject", "stage": "write"}, {"means": "inject", "stage": "enrich"}]
_OUTSIDE = {
    "lifecycle": {"lifecycle": {"status": "retired", "since": "1.12.0"}},
    "applies": {"applies": "none"},
    "effective": {"effective": {"since": "9.0.0"}},
    "achieve": {"achieve": [{"means": "inject", "stage": "write"}]},
    "enforcement": {"enforcement": {"decided": {"action": "경고", "by": "사용자", "ref": "설계 C.5 ⑨(E28)"}}},
}


def test_m1_override_outside_allow_list_rejected(tmp_path):
    """k4 리뷰 1차 — M1은 허용 목록(문턱·검사·범위·allowed_when·정보 칸) 밖 칸을 아래 층이 바꾸지 못한다.

    `why`만으로 규칙을 사실상 끄던 길(퇴역·범위 밖·발효 미루기·achieve 빼기·스스로 적은 decided)을 막는다.
    적용 중인 예외 기록이 있어도 마찬가지다(예외는 낮춤의 근거이지 기록 꼴 바꾸기가 아니다).
    """
    core = rule_dict(achieve=_TWO_ACHIEVE)
    for name, change in _OUTSIDE.items():
        base = tmp_path / name
        _write_exceptions(base / "project", [_exc()])
        row = {"id": "QE-901", "override": True, "why": "끄고 싶다",
               "exception": "DV-20261201-001", **change}
        with pytest.raises(RuleLoadError, match="바꿀 수 없는 칸"):
            _load(base, {"core": [core], "project": [row]})
    # 정보 칸(rationale·examples·history)과 achieve 더하기는 된다 — 낮춤 기록 없음
    info = {"id": "QE-901", "override": True, "why": "이 문서 예",
            "rationale": "이 문서에서는 표 머리가 길다.",
            "examples": {"bad": ["다른 합성 나쁜 예"], "good": ["다른 합성 좋은 예"]},
            "achieve": [*_TWO_ACHIEVE, {"means": "inject", "stage": "review"}]}
    rs = _load(tmp_path / "info", {"core": [core], "project": [info]})
    assert [n.kind for n in rs.notes if n.kind != "엄격"] == []


def test_s_override_outside_fields_recorded_as_lowered(tmp_path):
    """S·MAY는 같은 칸을 why로 바꿀 수 있지만 모두 「낮춘 것」으로 남긴다(qc 보고·원장)."""
    s = rule_dict(id="QE-910", level="S", exceptions={"deviation": "free"}, achieve=_TWO_ACHIEVE)
    for name, change in _OUTSIDE.items():
        row = {"id": "QE-910", "override": True, "why": "이 문서는 초안", **change}
        rs = _load(tmp_path / name, {"core": [s], "project": [row]})
        notes = [n for n in rs.notes if n.kind == "낮춘 것"]
        assert len(notes) == 1 and name in notes[0].detail, (name, rs.notes)


# ── 예외·오탐 판정·정정 대장 읽기 ──

def test_legacy_p0_treated_as_m0_for_exceptions_and_dismissals(tmp_path):
    """k4 리뷰 1차 — 옛 꼴 P0(principles.yaml)은 k6 전까지 M0으로 본다: 예외는 로더 오류, 오탐 판정은 사용자 승인."""
    core = tmp_path / "core"
    core.mkdir()
    (core / "principles.yaml").write_text(
        (core_bundle_dir() / "principles.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    _write_exceptions(core, [_exc(rule="P0-01")])
    with pytest.raises(RuleLoadError, match="M0"):
        load_rule_set([("core", core)], version="1.12.0")
    (core / "exceptions.yaml").unlink()
    out = tmp_path / "output"
    (out / ".techdoc").mkdir(parents=True)
    lines = [_dismissal(rule="P0-01", approved_by=""), _dismissal(id="FP-20261201-002", rule="P0-01")]
    (out / ".techdoc" / "qc_dismissals.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n", encoding="utf-8")
    rs = load_rule_set([("core", core)], output_dir=out, version="1.12.0")
    assert [d.id for d in rs.side.dismissals] == ["FP-20261201-002"]
    assert any("FP-20261201-001" in w and "사용자" in w for w in rs.warnings)


def test_exception_needs_user_token_and_expiry(tmp_path):
    core = _write_rules(tmp_path / "core", [rule_dict(), rule_dict(id="QE-910", level="S",
                                                                   exceptions={"deviation": "free"})])
    rows = [_exc(),
            _exc(id="DV-20261201-002", approved_by="에이전트"),
            _exc(id="DV-20261201-003", approval_token=""),
            _exc(id="DV-20261201-004", expires=""),
            _exc(id="DV-20261201-005", expires="1.12.0"),
            _exc(id="DV-20261201-006", expires="2026-11-30"),
            _exc(id="DV-20261201-007", expires="문서 확정"),
            _exc(id="DV-20261201-008", rule="QE-910")]
    _write_exceptions(core, rows)
    rs = load_rule_set([("core", core)], version="1.12.0", today=date(2026, 12, 1))
    state = {e.record.id[-3:]: e.state for e in rs.side.exceptions}
    assert state == {"001": "적용", "002": "무효", "003": "무효", "004": "무효",
                     "005": "만료", "006": "만료", "007": "적용", "008": "무효"}
    assert [d.id for d in rs.side.active_exceptions("QE-901")] == ["DV-20261201-001",
                                                                   "DV-20261201-007"]
    assert any("승인 토큰 없음" in w for w in rs.warnings)
    assert any("만료" in w for w in rs.warnings)
    done = load_rule_set([("core", core)], version="1.12.0", today=date(2026, 12, 1),
                         doc_final=True)
    assert {e.record.id[-3:]: e.state for e in done.side.exceptions}["007"] == "만료"
    # M0 대상 예외는 로더 오류
    core0 = _write_rules(tmp_path / "m0", [_m0()])
    _write_exceptions(core0, [_exc(rule="K-09")])
    with pytest.raises(RuleLoadError, match="M0"):
        load_rule_set([("core", core0)], version="1.12.0")


def _dismissal(**over) -> dict:
    row = {"id": "FP-20261201-001", "gate": "V94", "rule": "K-09",
           "where": {"deliverable": "원고", "card": "1.2", "hash": "a1b2c3d4"},
           "reason": "인용문 안의 낱말", "judged_by": "메인 세션", "approved_by": "사용자",
           "date": "2026-12-01"}
    row.update(over)
    return row


def test_dismissal_not_exception(tmp_path):
    core = _write_rules(tmp_path / "core", [_m0(), rule_dict()])
    out = tmp_path / "output"
    (out / ".techdoc").mkdir(parents=True)
    lines = [_dismissal(),
             _dismissal(id="FP-20261201-002", approved_by=""),          # M0인데 사용자 승인 없음
             _dismissal(id="FP-20261201-003", rule="QE-901", approved_by="")]  # M1은 메인 세션 기록
    (out / ".techdoc" / "qc_dismissals.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n", encoding="utf-8")
    rs = load_rule_set([("core", core)], output_dir=out, version="1.12.0")
    # 오탐 판정은 M0에도 된다(범위가 위치·해시 한정) — 예외 기록이 아니다
    assert [d.id for d in rs.side.dismissals] == ["FP-20261201-001", "FP-20261201-003"]
    assert rs.side.exceptions == [] and rs.side.active_exceptions("K-09") == []
    assert any("FP-20261201-002" in w and "사용자" in w for w in rs.warnings)
    (out / ".techdoc" / "qc_dismissals.jsonl").write_text(
        json.dumps(_dismissal(where={"deliverable": "원고"}), ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RuleLoadError, match="hash"):
        load_rule_set([("core", core)], output_dir=out, version="1.12.0")


def test_corrections_ledger_read(tmp_path):
    out = tmp_path / "output"
    (out / ".techdoc").mkdir(parents=True)
    good = {"ref": "REF-003", "card": "2.1", "reason": "원문 불일치", "basis": "원문 3쪽",
            "decided_by": "검토자", "stage": "review", "date": "2026-12-01"}
    (out / ".techdoc" / "corrections.jsonl").write_text(json.dumps(good, ensure_ascii=False) + "\n",
                                                        encoding="utf-8")
    rs = load_rule_set([], output_dir=out, version="1.12.0")
    assert [c.ref for c in rs.side.corrections] == ["REF-003"]
    (out / ".techdoc" / "corrections.jsonl").write_text(
        json.dumps({**good, "reason": "마음에 안 듦"}, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RuleLoadError, match="corrections"):
        load_rule_set([], output_dir=out, version="1.12.0")


def test_token_class_direction_read(tmp_path):
    core = tmp_path / "core"
    core.mkdir()
    (core / "tokens.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": [
        {"name": "web.size.min", "value": 11, "unit": "px", "class": "readability",
         "direction": "higher_is_stricter", "rule": "QG-101", "why": "하한"},
        {"name": "color.a", "value": "#000000", "unit": "hex", "class": "identity", "why": "색"}]},
        allow_unicode=True), encoding="utf-8")
    rs = load_rule_set([("core", core)], version="1.12.0")
    assert rs.tokens["web.size.min"].direction == "higher_is_stricter"
    assert rs.tokens["web.size.min"].rule == "QG-101"
    assert rs.tokens["color.a"].cls == "identity" and rs.tokens["color.a"].direction is None
    (core / "tokens.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": [
        {"name": "x", "value": 1, "unit": "px", "class": "readability", "direction": "up",
         "why": "w"}]}), encoding="utf-8")
    with pytest.raises(RuleLoadError, match="direction"):
        load_rule_set([("core", core)], version="1.12.0")


def test_threshold_lowering_uses_token_direction(tmp_path):
    tok = {"tok.visual.min_per_1000": "higher_is_stricter"}
    s = rule_dict(id="QF-911", level="S", exceptions={"deviation": "free"},
                  threshold={"tok.visual.min_per_1000": 1.0})
    lower = {"id": "QF-911", "override": True, "why": "도표 없는 문서",
             "threshold": {"tok.visual.min_per_1000": 0.5}}
    rs = _load(tmp_path / "a", {"core": [s], "project": [lower]}, token_directions=tok)
    assert [n.kind for n in rs.notes] == ["낮춘 것"]
    rs = _load(tmp_path / "b", {"core": [s], "project": [{**lower, "threshold": {
        "tok.visual.min_per_1000": 2.0}}]}, token_directions=tok)
    assert [n.kind for n in rs.notes] == ["엄격"]
    m1 = {**s, "id": "QF-912", "level": "M1", "exceptions": {"deviation": "record"}}
    with pytest.raises(RuleLoadError, match="예외 기록"):
        _load(tmp_path / "c", {"core": [m1], "project": [{**lower, "id": "QF-912"}]},
              token_directions=tok)


# ── qc 지적 집합 고정 ──

# ── qc 지적 집합 고정(받아들임: 지적 집합 차분 0) ──
# 합성 문서 하나 — 카드 셋에 근거 누락·참고자료 빈칸·문체 지적이 섞여 있다. 아래 GOLDEN은 k4 구현
# **전** 커밋(ea2650c)에서 잰 (게이트, 판정, 위치, 글) 집합이다. 로더가 게이트 동작을 바꾸면 깨진다.

_GOAL = {"goal": "기록의 요건이 무엇인지 알고, 값 하나를 판단에 쓸 수 있게 적을 수 있다.",
         "questions": ["기록의 요건은 무엇인가?", "여덟 항목은 어떤 차례로 채우나?"]}
_CONC = ["관측은 기록이다.", "기록은 판단의 바탕이다.", "판단은 차례로 묶인다."]
_CARDS = {
    "1.1": "관측값은 기록으로 남긴다[REF-001]. 기록은 판단의 바탕이 된다[REF-002].",
    "1.2": "측정에 있어서 정확성을 가지는 것이 가능하다[REF-001]. 값은 표로 정리되어진다.",
    "2.1": "근거 없는 값 37%가 보고되었다. 또 다른 근거[REF-009].",
}


def _synthetic_project(root: Path) -> Path:
    cards = root / "output" / "cards"
    cards.mkdir(parents=True)
    for cid, body in _CARDS.items():
        (cards / f"{cid}_card.json").write_text(
            json.dumps({"sections": {"s": {"title": "본문", "body": body}},
                        "quick_summary": _GOAL, "conclusion": _CONC}, ensure_ascii=False),
            encoding="utf-8")
    refs = [{"id": "REF-001", "authors": ["Kim, H."], "title": "관측 기록", "year": 2020},
            {"id": "REF-002", "authors": [], "title": "판단", "year": 2021}]
    (root / "output" / "reference_list.json").write_text(
        json.dumps({"refs": refs}, ensure_ascii=False), encoding="utf-8")
    return root


def _qc_finding_set(root: Path) -> set[tuple[str, str, str, str]]:
    out = root / "qc.json"
    with contextlib.redirect_stdout(io.StringIO()):
        qc_main([str(root), "--json", str(out)])
    rep = json.loads(out.read_text(encoding="utf-8"))
    found: set[tuple[str, str, str, str]] = set()
    for r in rep["results"]:
        found.add((r["gate"], r["verdict"], "", ""))
        for it in [*r.get("items", []), *r.get("records", [])]:
            found.add((r["gate"], r["verdict"], it["loc"], it["msg"]))
    return found


def _golden() -> set[tuple[str, str, str, str]]:
    pin = json.loads(FIXTURE.read_text(encoding="utf-8"))
    out = {(g, v, "", "") for g, v in pin["verdicts"].items()}
    out |= {(g, pin["verdicts"][g], loc, msg) for g, loc, msg in pin["findings"]}
    return out


def test_qc_finding_set_unchanged_by_k4(tmp_path):
    assert _qc_finding_set(_synthetic_project(tmp_path)) == _golden()


def test_qc_finding_set_unchanged_with_rule_side_files(tmp_path):
    """새 꼴 규칙·예외·오탐 판정 곁 파일이 있어도 qc 지적 집합은 같다 — 로더는 읽기만 한다."""
    root = _synthetic_project(tmp_path)
    proj = root / ".techdoc"
    _write_rules(proj, [rule_dict(id="X-001", scope={"layer": "project", "areas": ["E"]})])
    _write_exceptions(proj, [_exc(rule="X-001")])
    (root / "output" / ".techdoc").mkdir()
    (root / "output" / ".techdoc" / "qc_dismissals.jsonl").write_text(
        json.dumps(_dismissal(rule="X-001"), ensure_ascii=False) + "\n", encoding="utf-8")
    rs = load_rules(load_config(root), version="1.12.0")
    assert "X-001" in rs.records and rs.layer_of["X-001"] == "project"
    assert [d.id for d in rs.side.active_exceptions("X-001")] == ["DV-20261201-001"]
    # v1.12-k5: 본체 규칙은 옛 꼴이 아니라 새 꼴 기록으로 읽힌다(옛 꼴 0)
    assert len(rs.side.dismissals) == 1 and rs.legacy_rules == {} and rs.layer_of["P-002"] == "core"
    assert _qc_finding_set(root) == _golden()
