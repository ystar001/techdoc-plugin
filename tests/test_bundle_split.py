"""bundle_split — 규칙 대장을 층별 묶음으로 (v1.11-a, 설계 D2). 합성 표본만 쓴다."""
import pytest

from scripts.bundle_split import (
    PublicMapError,
    apply_public_map,
    convention_hits,
    domain_word_hits,
    gate_rule_index,
    gate_rules_not_public,
    public_rule,
    split_report,
    split_rules,
    wording_hash,
)


def _r(rid, layer, status="적용됨", gates=(), rule="본문", title="제목"):
    return {"id": rid, "title": title, "rule": rule, "core": ["품질"], "area": rid[:2],
            "layer": layer, "status": status,
            "enforce": [{"gate": g, "level": "막음"} for g in gates]}


RULES = [
    _r("Q1-001", "본체", gates=("V1",)),
    _r("Q1-002", "본체", gates=("V76~V78",)),
    _r("Q6-001", "문서종류"),
    _r("Q3-001", "시리즈"),
    _r("Q3-002", "분야"),
    _r("Q1-003", "본체", status="대체됨", gates=("V9",)),
]


def test_split_by_layer_and_drop_superseded():
    out = split_rules(RULES)
    assert [r["id"] for r in out["core"]] == ["Q1-001", "Q1-002"]
    assert [r["id"] for r in out["kind"]] == ["Q6-001"]
    assert [r["id"] for r in out["domain"]] == ["Q3-002"]
    assert [r["id"] for r in out["series"]] == ["Q3-001"]
    assert out["superseded"] == ["Q1-003"]


def test_gate_rule_index_expands_range_and_skips_superseded():
    idx = gate_rule_index(RULES)
    assert idx["V1"] == ["Q1-001"]
    assert idx["V76"] == idx["V77"] == idx["V78"] == ["Q1-002"]
    assert "V9" not in idx


def test_report_lists_unreferenced_gates_and_no_enforce():
    rep = split_report(RULES, {"V1", "V2", "V76", "V77", "V78"})
    assert rep["unreferenced_gates"] == ["V2"]
    assert rep["no_enforce"] == ["Q3-001", "Q3-002", "Q6-001"]
    assert rep["counts"] == {"core": 2, "kind": 1, "domain": 1, "series": 1, "superseded": 1}


def test_report_blocking_rule_without_gate():
    rules = [{**_r("Q8-001", "본체"), "enforce": [{"review": "디자인", "level": "막음"}]}]
    assert split_report(rules, set())["blocking_rules_without_gate"] == ["Q8-001"]


def test_domain_word_hits_only_core_layer():
    rules = [_r("Q1-001", "본체", rule="가상분야낱말을 쓴다"), _r("Q3-001", "시리즈", rule="가상분야낱말")]
    assert domain_word_hits(rules, ["가상분야낱말"]) == [("Q1-001", "가상분야낱말")]


def test_domain_word_regex_entry():
    """`re:` 낱말은 정규식 — 낱말 머리가 같은 다른 낱말(가상어치)은 빼고 잡는다."""
    rules = [_r("Q1-001", "본체", rule="가상어 사이클"), _r("Q1-002", "본체", rule="가상어치 보강")]
    assert domain_word_hits(rules, ["re:가상어(?!치)"]) == [("Q1-001", "re:가상어(?!치)")]


# ── 수치·관례가 든 본체 규칙 (v1.11-c, E18 9) ─────────────────────────────────────

def test_convention_hits_number_unit_range_marker():
    rules = [
        _r("Q5-001", "본체", title="헤드라인 36자 안팎", rule="최대 40자로 쓴다."),
        _r("Q6-001", "본체", rule="핵심 질문은 2~4로 둔다."),
        _r("Q6-002", "본체", rule="상자는 일곱 가지만 쓴다."),
        _r("Q7-001", "본체", rule="캡션은 값: tok.caption_max_chars 이하, 설정은 limits.json"),
        _r("Q7-002", "본체", rule="원리만 말하는 규칙."),
        _r("Q7-003", "시리즈", rule="표지는 15편 모두 같은 띠."),  # 본체가 아니면 보지 않음
    ]
    hits = {h["id"]: h for h in convention_hits(rules)}
    assert set(hits) == {"Q5-001", "Q6-001", "Q6-002", "Q7-001"}
    assert hits["Q5-001"]["kinds"] == ["num_unit", "range"]
    assert "36자" in hits["Q5-001"]["matches"] and "40자" in hits["Q5-001"]["matches"]
    assert hits["Q6-001"]["kinds"] == ["range"]
    assert hits["Q6-002"]["kinds"] == ["num_word"]
    assert hits["Q7-001"]["matches"] == ["tok.caption_max_chars", "limits.json"]


def test_convention_hits_ignore_ids_and_title_rule_join():
    """규칙·게이트·단계 id 속 숫자는 수치가 아님, 제목 끝 숫자와 본문 첫 낱말을 잇지 않음."""
    rules = [_r("Q4-001", "본체", title="Q4-026 과 V71 을 따름 — 700·500",
                rule="편 색은 S2 단계에서 R² 값과 함께 본다.")]
    assert convention_hits(rules) == []


# ── 본체 규칙 공개판 (v1.11-c, E15) ───────────────────────────────────────────────

def _ledger_row(rid, rule="원리 문장", **extra):
    return {**_r(rid, "본체", rule=rule, gates=("V1",)), "alias": ["옛 번호"], "source": "출처",
            "note": "내부 메모", "exceptions": "예외", "rel": {"refines": ["옛"]}, **extra}


def _map(**entries):
    return {"schema": "techdoc-core-public-map/1", "rules": entries}


def test_public_rule_keeps_only_public_fields():
    row = public_rule({**_ledger_row("Q1-001", status="보류(내부 사정)"),
                       "enforce": [{"gate": "V1", "level": "막음"}, {"tool": "x.py", "level": "구조"}]})
    assert set(row) == {"id", "title", "rule", "core", "area", "layer", "status", "enforce"}
    assert row["status"] == "보류"
    # 도구 집행은 종류만(세부 도구 이름은 비공개) — v1.12-f2-2 F104 ④
    assert row["enforce"] == [{"gate": "V1", "level": "막음"}, {"tool": "검사기", "level": "구조"}]


def test_f104_reword_enforce_override_keeps_tool_and_fixer_links():
    """F104 ④ — reword가 게이트 연결을 바꿔도 도구 종류·본체 교정기 연결은 남는다."""
    row = {**_ledger_row("Q7-006"),
           "enforce": [{"gate": "V6", "level": "막음"}, {"tool": "fix_x.py", "level": "기록만"}]}
    mapping = _map(**{"Q7-006": {"action": "reword", "reason": "문구", "rule": "새 문구",
                                 "enforce": [{"gate": "V6", "level": "경고"}],
                                 "hash": wording_hash(row)}})
    pub = apply_public_map([row], mapping, must_judge=set())["public"][0]
    assert pub["enforce"] == [{"gate": "V6", "level": "경고"}, {"tool": "교정기", "level": "기록만"},
                              {"fixer": "FX-figure_call"}]


def test_apply_public_map_keep_reword_move():
    core = [_ledger_row("Q1-001"), _ledger_row("Q1-002", rule="가상분야낱말 규칙"),
            _ledger_row("Q5-001", rule="헤드라인 36자"), _ledger_row("Q1-003")]
    h = {r["id"]: wording_hash(r) for r in core}
    mapping = _map(**{
        "Q1-001": {"action": "keep", "reason": "원리", "hash": h["Q1-001"]},
        "Q1-002": {"action": "reword", "reason": "분야 낱말", "rule": "중립 규칙",
                   "hash": h["Q1-002"]},
        "Q5-001": {"action": "kind", "to": "deck", "reason": "발표자료 관례",
                   "hash": h["Q5-001"]}})
    out = apply_public_map(core, mapping, must_judge={"Q1-001", "Q1-002", "Q5-001"})
    assert [r["id"] for r in out["public"]] == ["Q1-001", "Q1-002", "Q1-003"]
    pub = {r["id"]: r for r in out["public"]}
    assert pub["Q1-002"]["rule"] == "중립 규칙" and pub["Q1-002"]["edition"] == "플러그인 판 문구"
    assert core[1]["rule"] == "가상분야낱말 규칙"  # 대장 원문은 그대로
    assert out["reworded"] == ["Q1-002"] and out["kept"] == ["Q1-001"]
    moved = out["moved"]["kind"][0]
    assert (moved["id"], moved["layer"], moved["moved_kind"]) == ("Q5-001", "문서종류", "deck")


def test_apply_public_map_requires_judgment_and_current_hash():
    core = [_ledger_row("Q1-001"), _ledger_row("Q1-002")]
    stale = _map(**{"Q1-001": {"action": "keep", "reason": "원리", "hash": "0" * 16}})
    with pytest.raises(PublicMapError) as e:
        apply_public_map(core, stale, must_judge={"Q1-001", "Q1-002"})
    assert "Q1-001: 원문이 바뀜" in str(e.value) and "Q1-002: 판정 없음" in str(e.value)


def test_apply_public_map_rejects_reword_without_rule_and_unknown_action():
    core = [_ledger_row("Q1-001"), _ledger_row("Q1-002")]
    h = {r["id"]: wording_hash(r) for r in core}
    bad = _map(**{"Q1-001": {"action": "reword", "reason": "x", "hash": h["Q1-001"]},
                  "Q1-002": {"action": "drop", "reason": "x", "hash": h["Q1-002"]}})
    with pytest.raises(PublicMapError, match="rule"):
        apply_public_map(core, bad, must_judge=set())


def test_f91_reword_can_set_plugin_enforce():
    """reword가 플러그인 판 집행(enforce)도 정할 수 있다 — 시리즈 게이트·수준과 플러그인 동작이 다를 때
    (Q8-064: 시리즈는 경고, 플러그인은 렌더 실패). 빈 목록이면 게이트 연결을 걷는다. 대장 원문은 그대로."""
    core = [_ledger_row("Q1-001"), _ledger_row("Q1-002")]
    core[0]["enforce"] = [{"gate": "AT-x", "level": "경고"}]
    h = {r["id"]: wording_hash(r) for r in core}
    mapping = _map(**{
        "Q1-001": {"action": "reword", "reason": "동작", "rule": "새 문구", "enforce": [],
                   "hash": h["Q1-001"]},
        "Q1-002": {"action": "reword", "reason": "동작", "rule": "새 문구 2",
                   "enforce": [{"gate": "PLG-y", "level": "막음"}], "hash": h["Q1-002"]}})
    pub = {r["id"]: r for r in apply_public_map(core, mapping, must_judge=set())["public"]}
    assert pub["Q1-001"]["enforce"] == [] and pub["Q1-002"]["enforce"] == [
        {"gate": "PLG-y", "level": "막음"}]
    assert core[0]["enforce"] == [{"gate": "AT-x", "level": "경고"}]
    bad = _map(**{"Q1-001": {"action": "reword", "reason": "x", "rule": "r", "enforce": "막음",
                             "hash": h["Q1-001"]}})
    with pytest.raises(PublicMapError, match="enforce"):
        apply_public_map(core, bad, must_judge=set())


def test_gate_rules_not_public():
    gates = [{"id": "V1", "rules": ["Q1-001", "Q6-009"]}, {"id": "V2", "rules": ["Q1-001"]}]
    assert gate_rules_not_public(gates, {"Q1-001"}) == {"V1": ["Q6-009"]}


# ── Q8·Q9 출력·디자인 규칙 층 재점검 (v1.12-a1, E18 7·8) ────────────────────────────

def test_design_report_classifies_q8_q9():
    """가독성·정체성·책 조판·기능 합성 규칙 4건이 각 class·proposed_layer로 나온다."""
    from scripts.bundle_split import design_report

    def row(rid, rule):
        return {**_r(rid, "본체", rule=rule), "area": rid[:2]}

    rules = [
        row("Q8-901", "본문 글자 크기와 줄 간격(행간)을 정해 읽기 쉽게 한다."),
        row("Q9-901", "편 색과 로고는 시리즈의 정체성 값으로 둔다."),
        row("Q8-902", "장은 홀수 쪽에서 시작하고 장 사이에 간지를 둔다."),
        row("Q8-903", "전문 검색 색인과 「이 페이지」 경로를 함께 만든다."),
        row("Q1-901", "무관한 영역 규칙", ),
        {**row("Q8-904", "본문 글자 크기"), "status": "대체됨"},
    ]
    out = {r["rule_id"]: r for r in design_report(rules)}
    assert set(out) == {"Q8-901", "Q9-901", "Q8-902", "Q8-903"}
    assert (out["Q8-901"]["class"], out["Q8-901"]["proposed_layer"]) == ("readability", "core")
    assert (out["Q9-901"]["class"], out["Q9-901"]["proposed_layer"]) == ("identity", "series")
    assert (out["Q8-902"]["class"], out["Q8-902"]["proposed_layer"]) == ("kind_layout", "kind:methodology")
    assert (out["Q8-903"]["class"], out["Q8-903"]["proposed_layer"]) == ("function", "core")
    assert out["Q8-901"]["area"] == "Q8" and out["Q9-901"]["area"] == "Q9"
    assert out["Q8-901"]["current_layer"] == "본체"
    assert all(r["why"] for r in out.values())


def test_design_report_override_wins():
    from scripts.bundle_split import design_report
    rules = [{**_r("Q8-910", "본체", rule="본문 글자 크기"), "area": "Q8"}]
    out = design_report(rules, overrides={"Q8-910": {"class": "kind_layout", "why": "절 끝 묶음"}})
    assert out[0]["class"] == "kind_layout" and out[0]["why"] == "절 끝 묶음"


def test_annotate_design_requires_judgment_for_every_public_q8_q9_rule():
    """a1 수정 1: 표식 없음 기본값으로 통과 금지 — 공개 Q8·Q9 규칙은 모두 사람 판정이 있어야 한다."""
    from scripts.bundle_split import annotate_design
    rows = [{"id": "Q8-901", "area": "Q8"}, {"id": "Q1-901", "area": "Q1"}]
    out = annotate_design(rows, {"Q8-901": {"class": "readability", "why": "글자 크기 근거"}})
    assert out[0]["design_class"] == "readability" and out[0]["basis"] == "글자 크기 근거"
    assert "design_class" not in out[1]
    with pytest.raises(PublicMapError, match=r"Q8-901.*판정 없음"):
        annotate_design(rows, {})
    with pytest.raises(PublicMapError, match=r"Q8-901.*근거"):
        annotate_design(rows, {"Q8-901": {"class": "readability"}})
    with pytest.raises(PublicMapError, match=r"Q8-901.*identity"):
        annotate_design(rows, {"Q8-901": {"class": "identity", "why": "편 색"}})
