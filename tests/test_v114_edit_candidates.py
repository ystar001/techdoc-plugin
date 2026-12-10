"""편집 검토가 놓치는 결함 찾게 하기 (v1.14 Task 8c). 시험 글은 새로 지은 중립 문장만 쓴다.

- A 후보 추출 `candidates.py` · `edit_check --candidates` — 용어·여러 낱말·도표 겹침 후보(결정론)
- B 후보마다 전수 판정 — 빠지거나 판정과 지적이 따로 놀면 `--review` 종료 1, 후보 파일이 없으면 옛 흐름
- C 보존 대조 — 연도·범위 꼴, 표 칸에 남은 값, 근거 귀속 바뀜
- D carry에 넘기지 않은(dropped) 지적
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.candidates import (
    build_candidates,
    candidates_path,
    figure_overlaps,
    term_candidates,
    variant_candidates,
)
from techdoc_core.edit.preserve import check_preserve
from techdoc_core.edit.review_file import EditReview, missing_coverage

PLUGIN = Path(__file__).resolve().parent.parent

TABLE = ("**표 1.1-1.** 지점별 측정값\n\n| 지점 | 위조점 | 수분 |\n|---|---|---|\n"
         "| 북쪽 밭 | 12 | 25 |\n| 남쪽 밭 | 15 | 31 |\n\n")


def _card(cid="1.1", summary="흙의 물기가 30 kPa를 넘으면 물을 준다.", sec1=None, sec2=None):
    c = {"card_id": cid, "title": "물 주기 안내",
         "sections": {
             "sec1": {"title": "개요", "body": sec1 if sec1 is not None else (
                 "SOC(토양유기탄소)가 높은 밭은 물을 오래 붙든다. SOC는 해마다 잰다. "
                 "자동관수를 쓰면 일손이 준다. 자동 관수 장치는 값이 싸다.")},
             "sec2": {"title": "측정", "body": sec2 if sec2 is not None else (
                 TABLE + "위조점(식물이 시드는 물기 상태)에 가까운 지점은 물을 더 준다. "
                 "북쪽 밭은 12, 남쪽 밭은 15로 잰다.\n")}}}
    if summary:
        c["quick_summary"] = {"one_line": summary}
    return c


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _r(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def _terms(card, cid="1.1"):
    return {t["term"]: t for t in term_candidates(cid, card)}


# ---------------------------------------------------------------- A 후보 — 용어

def test_unit_not_glossed_at_first():
    t = _terms(_card())
    assert "kPa" in t
    assert t["kPa"]["glossed_at_first"] is False
    assert "핵심요약" in t["kPa"]["first_where"]          # 핵심요약이 본문보다 앞


def test_abbr_with_paren_gloss_is_glossed():
    t = _terms(_card())
    assert t["SOC"]["glossed_at_first"] is True and t["SOC"]["card_id"] == "1.1"


def test_full_name_then_abbr_in_paren_is_glossed():
    t = _terms(_card(sec1="토양유기탄소(SOC)가 높은 밭은 물을 오래 붙든다. SOC는 해마다 잰다."))
    assert t["SOC"]["glossed_at_first"] is True


def test_late_gloss_of_abbr_is_not_glossed_at_first():
    t = _terms(_card(sec1="SOC가 높은 밭은 물을 오래 붙든다. SOC(토양유기탄소)는 해마다 잰다."))
    assert t["SOC"]["glossed_at_first"] is False


def test_table_head_word_first_in_table_is_candidate():
    t = _terms(_card())
    assert "위조점" in t
    assert "표" in t["위조점"]["first_where"]
    assert t["위조점"]["glossed_at_first"] is False      # 풀이는 표 뒤 본문 — 늦은 풀이 후보


def test_table_head_word_seen_before_table_not_from_table_rule():
    body = "위조점(식물이 시드는 물기 상태)을 먼저 본다.\n\n" + TABLE
    t = _terms(_card(sec2=body))
    assert t["위조점"]["glossed_at_first"] is True and "표" not in t["위조점"]["first_where"]


def test_stat_and_area_units_are_candidates():
    t = _terms(_card(sec1="두 값의 R²는 0.8이고 p 값은 0.01보다 작다. 10a마다 3 m3의 물을 준다."))
    assert {"R²", "p 값", "10a", "m3"} <= set(t)


def test_term_once_per_card_in_reading_order():
    cands = term_candidates("1.1", _card())
    names = [c["term"] for c in cands]
    assert len(names) == len(set(names))
    assert names.index("kPa") < names.index("SOC")      # 핵심요약 → 본문 차례


def test_ids_and_refs_not_term_candidates():
    t = _terms(_card(sec1="표 1.1-1과 같이 잰다 [REF-001]. QF-008을 따른다."))
    assert not {"REF", "QF"} & set(t)


# ---------------------------------------------------------------- A 후보 — 여러 낱말

def test_spacing_variant_group():
    groups = variant_candidates({"1.1": _card()})
    assert any(set(g["group"]) == {"자동관수", "자동 관수"} and g["why"] for g in groups)


def test_same_gloss_different_word_group():
    other = _card(cid="1.2", summary="", sec1="OC(토양유기탄소)는 해마다 잰다.", sec2="")
    groups = variant_candidates({"1.1": _card(), "1.2": other})
    assert any({"SOC", "OC"} <= set(g["group"]) for g in groups)


def test_standard_word_hyphen_variant_group():
    c = _card(sec1="물 주기-일정을 짠다.", sec2="")
    groups = variant_candidates({"1.1": c}, standards=["물주기 일정"])
    assert any("물주기 일정" in g["group"] and "물 주기-일정" in g["group"] for g in groups)


# ---------------------------------------------------------------- A 후보 — 도표 겹침

def test_figure_overlap_sentence():
    ov = figure_overlaps("1.1", _card())
    assert len(ov) == 1
    assert ov[0]["figure"] == "표 1.1-1" and "북쪽 밭은 12" in ov[0]["sentence"]


def test_figure_overlap_each_sentence():
    body = TABLE + "북쪽 밭은 12로 잰다. 남쪽 밭은 15로 잰다. 북쪽 밭과 남쪽 밭은 25와 31이다.\n"
    ov = figure_overlaps("1.1", _card(sec2=body))
    assert len(ov) == 3


# ---------------------------------------------------------------- A CLI·결정론

def _out(tmp_path, cards):
    out = tmp_path / "output"
    for cid, c in cards.items():
        _w(out / "cards" / f"{cid}_card.json", c)
    return out


def test_cli_candidates_deterministic(tmp_path):
    out = _out(tmp_path, {"1.1": _card(), "1.2": _card(cid="1.2", summary="", sec1="OC(토양유기탄소)는 잰다.")})
    p = _cli(out, "--round", "1", "--candidates")
    assert p.returncode == 0, p.stdout + p.stderr
    path = candidates_path(out, 1)
    first = path.read_bytes()
    p = _cli(out, "--round", "1", "--candidates")
    assert p.returncode == 0 and path.read_bytes() == first
    data = _r(path)
    assert {"terms", "variants", "figure_overlaps"} <= set(data)
    assert data["terms"] and data["variants"] and data["figure_overlaps"]


def test_round2_candidates_only_handoff_targets(tmp_path):
    out = _out(tmp_path, {"1.1": _card(), "1.2": _card(cid="1.2")})
    _w(out / "edit" / "handoff_r1.json", {"findings": [{"id": "A-01", "target": "1.2"}], "dropped": []})
    data = build_candidates(out, 2, {"1.1": _card(), "1.2": _card(cid="1.2")})
    assert {t["card_id"] for t in data["terms"]} == {"1.2"}
    assert {o["card_id"] for o in data["figure_overlaps"]} == {"1.2"}


# ---------------------------------------------------------------- B 전수 판정·훑음

def _full_review(card, **over):
    """후보를 모두 판정한 판정 파일 — 시험마다 한 칸씩 망가뜨린다."""
    cands = {"terms": term_candidates("1.1", card), "variants": variant_candidates({"1.1": card}),
             "figure_overlaps": figure_overlaps("1.1", card)}
    rv = {"round": 1, "inputs": [{"card_id": "1.1", "sha256": "0" * 8}],
          "figures": [{"card_id": "1.1", "figure": "표 1.1-1", "verdict": "판단 있음", "quote": "x"}],
          "summaries": [{"card_id": "1.1", "verdict": "조건 보존"}] if card.get("quick_summary") else [],
          "terms": [{"card_id": "1.1", "term": t["term"], "verdict": "사전 지식 안"} for t in cands["terms"]],
          "variants": [{"group": g["group"], "verdict": "다른 개념"} for g in cands["variants"]],
          "figure_sentences": [{"card_id": "1.1", "figure": o["figure"], "sentence": o["sentence"],
                                "verdict": "판단 있음"} for o in cands["figure_overlaps"]],
          "findings": []}
    rv.update(over)
    return rv, cands


def _review_out(tmp_path, card, rv, cands=None):
    out = _out(tmp_path, {"1.1": card})
    _w(out / "edit" / "edit_review_r1.json", rv)
    if cands is not None:
        _w(candidates_path(out, 1), {"round": 1, **cands})
    return out


def test_all_candidates_judged_passes(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_term_candidate_without_judgement_exit1(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    rv["terms"] = [t for t in rv["terms"] if t["term"] != "kPa"]
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 1 and "kPa" in p.stdout


def test_term_judgement_without_verdict_counts_missing(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    for t in rv["terms"]:
        if t["term"] == "kPa":
            del t["verdict"]
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 1 and "kPa" in p.stdout


def test_term_not_glossed_without_finding_exit1(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    for t in rv["terms"]:
        if t["term"] == "kPa":
            t["verdict"] = "풀이 없음"
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 1 and "kPa" in p.stdout and "지적" in p.stdout


def test_term_not_glossed_with_finding_passes(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    for t in rv["terms"]:
        if t["term"] == "kPa":
            t["verdict"] = "풀이 없음"
    rv["findings"] = [{"id": "A-01", "kind": "term", "target": "1.1",
                       "quote": "흙의 물기가 30 kPa를 넘으면 물을 준다.", "why": "w",
                       "fix": "흙의 물기가 30 kPa(흙이 물을 붙드는 힘의 단위)를 넘으면 물을 준다."}]
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_variant_and_figure_sentence_must_be_judged(tmp_path):
    card = _card()
    rv, cands = _full_review(card, variants=[], figure_sentences=[])
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 1
    assert "자동관수" in p.stdout and "표 1.1-1" in p.stdout


def test_same_concept_without_variant_finding_exit1(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    for v in rv["variants"]:
        v["verdict"], v["standard"] = "같은 개념", "자동관수"
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 1 and "자동" in p.stdout


def test_value_copy_sentence_without_figure_finding_exit1(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    for s in rv["figure_sentences"]:
        s["verdict"] = "값 옮김"
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 1
    rv["findings"] = [{"id": "A-01", "kind": "figure", "target": "1.1", "quote": "북쪽 밭은 12, 남쪽 밭은 15로 잰다.",
                       "why": "w", "fix": "이 문장을 지운다."}]
    p = _cli(_review_out(tmp_path / "b", card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_no_candidates_file_old_flow(tmp_path):
    card = _card()
    rv, _c = _full_review(card, terms=[], variants=[], figure_sentences=[])
    p = _cli(_review_out(tmp_path, card, rv, None), "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_old_review_file_without_new_fields_reads():
    rv = EditReview.model_validate({"round": 1, "terms": [{"card_id": "1.1", "term": "SOC"}]})
    assert rv.terms[0].verdict is None and rv.variants == [] and rv.figure_sentences == []
    assert missing_coverage(rv, {"1.1": {"card_id": "1.1"}}, ["1.1"]) == []


# ---------------------------------------------------------------- C 보존 대조

def _c(body: str) -> dict:
    return {"card_id": "1.1", "sections": {"sec1": {"title": "t", "body": body}}}


def _chk(b, a):
    return check_preserve(_c(b), _c(a), chart_numbers=set(), chapter_text="", summary_restored=False)


TBL_YEAR = "\n\n| 구간 | 기간 |\n|---|---|\n| 관측 | 2020~2022 |\n"


def test_year_left_in_table_range_not_lost():
    assert _chk("관측은 2020년에 시작했다." + TBL_YEAR, "관측 기간은 표와 같다." + TBL_YEAR) == []


def test_year_to_bare_or_range_not_violation():
    assert _chk("관측은 2020년에 시작했다.", "관측은 2020~ 이어졌다.") == []
    assert _chk("관측은 2020년에 시작했다.", "관측 시작: 2020") == []
    # 범위 꼴에 새로 든 다른 해는 여전히 새 수치다
    assert any("2022" in m for m in _chk("관측은 2020년에 시작했다.", "관측은 2020\u20132022 동안 이었다."))  # 줄표(en) 범위


def test_percent_to_bare_still_violation():
    bad = _chk("효율은 30%다.", "효율은 30이다.")
    assert bad and any("30%" in m for m in bad)


def test_value_left_in_same_card_table_not_lost():
    tbl = "\n\n| 지점 | 수분 |\n|---|---|\n| 북쪽 밭 | 25 |\n"
    assert _chk("북쪽 밭은 25로 잰다." + tbl, "물은 아침에 준다." + tbl) == []


def test_ref_attribution_changed_violation():
    b = "가 밭은 12시간 물을 준다 [REF-001]. 나 밭은 비싸다 [REF-002]. 다 밭도 있다 [REF-001]."
    a = "나 밭은 비싸고 가 밭은 12시간 물을 준다 [REF-002]. 다 밭도 있다 [REF-001]."
    bad = _chk(b, a)
    assert any(m.startswith("근거 귀속 바뀜") and "12시간" in m and "REF-002" in m for m in bad), bad


def test_ref_attribution_same_ref_merge_passes():
    b = "가 밭은 12시간 물을 준다 [REF-001]. 나 밭은 3곳이다 [REF-001]."
    a = "가 밭은 12시간 물을 주고 나 밭은 3곳이다 [REF-001]."
    assert _chk(b, a) == []


def test_ref_attribution_any_overlap_passes():
    b = "가 밭은 12시간 물을 준다 [REF-001]. 나 밭도 12시간이다 [REF-002]."
    a = "가 밭과 나 밭은 12시간 물을 준다 [REF-002]. 근거는 둘이다 [REF-001]."
    assert not any(m.startswith("근거 귀속 바뀜") for m in _chk(b, a))


def test_ref_attribution_culprit_reverts_field(tmp_path):
    from techdoc_core.edit.preserve import check_preserve_detail
    b = _c("가 밭은 12시간 물을 준다 [REF-001]. 나 밭은 비싸다 [REF-002]. 다 밭도 있다 [REF-001].")
    a = _c("나 밭은 비싸고 가 밭은 12시간 물을 준다 [REF-002]. 다 밭도 있다 [REF-001].")
    det = check_preserve_detail(b, a, chart_numbers=set(), chapter_text="", summary_restored=False)
    assert any("12시간" in toks for m, toks in det if m.startswith("근거 귀속 바뀜"))


# ---------------------------------------------------------------- D carry에 dropped

def test_dropped_in_carry_after(tmp_path):
    card = _c("센서는 12대다. 물은 아침에 준다.")
    out = _out(tmp_path, {"1.1": card})
    rv = {"round": 1, "inputs": [{"card_id": "1.1", "sha256": "0"}],
          "findings": [{"id": "A-01", "kind": "term", "target": "1.1", "quote": "센서는 12대다.", "why": "w",
                        "fix": "센서(물기를 재는 장치)는 12대다."},
                       {"id": "A-02", "kind": "term", "target": "1.1", "quote": "물은 아침에 준다.", "why": "w",
                        "fix": "물은 아침 6시에 준다."}]}
    _w(out / "edit" / "edit_review_r1.json", rv)
    assert _cli(out, "--round", "1", "--review").returncode == 0
    h = _r(out / "edit" / "handoff_r1.json")
    d = h["dropped"][0]
    assert d["id"] == "A-02" and d["kind"] == "term" and d["quote"] and d["fix"] and d["why"]
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    card["sections"]["sec1"]["body"] = "센서(물기를 재는 장치)는 12대다. 물은 아침에 준다."
    _w(out / "cards" / "1.1_card.json", card)
    _cli(out, "--round", "1", "--after")
    carry = _r(out / "edit" / "edit_result_r1.json")["carry"]
    dc = [c for c in carry if c["status"] == "dropped"]
    assert len(dc) == 1 and dc[0]["id"] == "A-02" and dc[0]["target"] == "1.1"
    assert dc[0]["kind"] == "term" and dc[0]["fix"] and "수치" in dc[0]["why"]


def test_dropped_in_carry_when_nothing_handed_off(tmp_path):
    out = _out(tmp_path, {"1.1": _c("센서는 12대다.")})
    rv = {"round": 1, "inputs": [{"card_id": "1.1", "sha256": ""}],
          "findings": [{"id": "A-01", "kind": "term", "target": "1.1", "quote": "없는 문장이다.",
                                    "why": "w", "fix": "f"}]}
    _w(out / "edit" / "edit_review_r1.json", rv)
    assert _cli(out, "--round", "1", "--review").returncode == 0
    carry = _r(out / "edit" / "edit_result_r1.json")["carry"]
    assert [c["status"] for c in carry] == ["dropped"] and carry[0]["id"] == "A-01"


def test_after_reads_old_dropped_form(tmp_path):
    """옛 handoff의 dropped `{id, why}`도 읽는다."""
    card = _c("센서는 12대다.")
    out = _out(tmp_path, {"1.1": card})
    _w(out / "edit" / "handoff_r1.json",
       {"findings": [{"id": "A-01", "kind": "term", "target": "1.1", "quote": "센서는 12대다.", "why": "w",
                      "fix": "f"}], "dropped": [{"id": "A-09", "why": "인용 없음"}]})
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    p = _cli(out, "--round", "1", "--after")
    assert p.returncode in (0, 3), p.stdout + p.stderr
    carry = _r(out / "edit" / "edit_result_r1.json")["carry"]
    assert any(c["id"] == "A-09" and c["status"] == "dropped" for c in carry)


# ---------------------------------------------------------------- Task 8c 리뷰 1회차 — 후보 잡음 좁힘

def test_r1_latin_inside_gloss_paren_not_candidates():
    t = _terms(_card(summary="", sec1="시간영역 반사법(time domain reflectometry)으로 물기를 잰다.", sec2=""))
    assert not {"time", "domain", "reflectometry"} & set(t)
    assert t["반사법"]["glossed_at_first"] is True and t["반사법"]["source"] == "paren"


def test_r1_common_units_excluded_rare_kept():
    t = _terms(_card(summary="", sec1="비가 3 mm 오면 5 kg을 덜 주고 20 ℃ 아래면 멈춘다. 2 dS/m에서 30 kPa로 맞춘다.",
                     sec2=""))
    assert not {"mm", "kg"} & set(t)
    assert t["dS/m"]["source"] == "unit" and t["kPa"]["source"] == "unit"
    assert "dS" not in t


def test_r1_table_row_word_only_if_in_body():
    body = TABLE.replace("| 남쪽 밭 | 15 | 31 |", "| 남쪽 밭 | 15 | 31 |\n| 동쪽 밭 | 17 | 33 |") + \
        "북쪽 밭은 물을 더 준다.\n"
    t = _terms(_card(summary="", sec1="", sec2=body))
    assert t["북쪽 밭"]["source"] == "table_row"
    assert "동쪽 밭" not in t and "남쪽 밭" not in t


def test_r1_table_head_general_word_excluded():
    body = "**표 1.1-1.** 밭 목록\n\n| 연도 | 면적 | 위조점 | EC |\n|---|---|---|---|\n| 2020 | 3 | 12 | 1 |\n"
    t = _terms(_card(summary="", sec1="", sec2=body))
    assert "연도" not in t and "면적" not in t
    assert t["위조점"]["source"] == "table_head" and "EC" in t


def test_r1_paren_list_or_name_not_gloss():
    c = _card(summary="", sec1="시험 지역(서울, 부산, 대구)에서 잰다. 담당(홍길동)이 맡는다.", sec2="")
    t = _terms(c)
    assert "지역" not in t and "담당" not in t
    c2 = _card(cid="1.2", summary="", sec1="시험 지역(광주, 대전)에서도 잰다.", sec2="")
    assert not any("지역" in g["group"] for g in variant_candidates({"1.1": c, "1.2": c2}))


def test_r1_spacing_predicate_and_bound_noun_excluded():
    c = _card(summary="", sec1="그것은 큰 일이다. 이 일이 다 끝났다. 물을 줄 수 있다. 물을 줄수 있다.", sec2="")
    groups = variant_candidates({"1.1": c})
    assert not any("일이다" in "".join(g["group"]).replace(" ", "") for g in groups)
    assert not any("줄수" in "".join(g["group"]).replace(" ", "") for g in groups)


def test_r1_source_field_and_cli_counts(tmp_path):
    cands = term_candidates("1.1", _card())
    assert all(c["source"] in ("latin", "unit", "stat", "table_head", "table_row", "paren") for c in cands)
    out = _out(tmp_path, {"1.1": _card()})
    p = _cli(out, "--round", "1", "--candidates")
    assert p.returncode == 0 and "출처별" in p.stdout and "unit" in p.stdout


def test_r1_coverage_only_unglossed(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    assert any(c["glossed_at_first"] for c in cands["terms"])
    glossed = {c["term"] for c in cands["terms"] if c["glossed_at_first"]}
    rv["terms"] = [t for t in rv["terms"] if t["term"] not in glossed]
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_r1_note_when_unglossed_judged_glossed(tmp_path):
    card = _card()
    rv, cands = _full_review(card)
    for t in rv["terms"]:
        if t["term"] == "kPa":
            t["verdict"] = "풀림"
    p = _cli(_review_out(tmp_path, card, rv, cands), "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "[참고]" in p.stdout and "「풀림」 판정 1건" in p.stdout


def test_r1_year_exception_only_for_year_values():
    assert any("30" in m for m in _chk("값은 30이다.", "값은 30년이다."))


def test_r1_dropped_keeps_status_in_progress_and_round2_target(tmp_path):
    from techdoc_core.edit.preserve import edit_status
    from techdoc_core.edit.review_file import coverage_targets

    out = _out(tmp_path, {"1.1": _c("센서는 12대다."), "1.2": _c("물은 아침에 준다.")})
    rv = {"round": 1, "inputs": [{"card_id": "1.1", "sha256": ""}, {"card_id": "1.2", "sha256": ""}],
          "findings": [{"id": "A-01", "kind": "term", "target": "1.2", "quote": "없는 문장이다.",
                                    "why": "w", "fix": "f"}]}
    _w(out / "edit" / "edit_review_r1.json", rv)
    assert _cli(out, "--round", "1", "--review").returncode == 0
    assert edit_status(out) == "in_progress"
    cards = {"1.1": _c("센서는 12대다."), "1.2": _c("물은 아침에 준다.")}
    assert coverage_targets(out, 2, cards) == ["1.2"]


def test_r1_caption_units_follow_renderer_placement():
    from techdoc_core.edit.candidates import reading_units

    c = {"card_id": "1.1", "title": "t", "quick_summary": "요약이다.", "meta": {"period": "2020"},
         "sections": {"sec1": {"title": "", "body": "그림 1.1-1에서 보듯 흙이 젖었다."},
                      "sec2": {"title": "", "body": "물은 아침에 준다."}},
         "figures": [{"path": "a.png", "caption": "그림 1.1-1. 흙 지도"},
                     {"path": "b.png", "caption": "그림 1.1-2. 밭 사진"}]}
    where = [w for w, _k, _t in reading_units(c)]
    assert where.index("핵심요약") < where.index("meta") < where.index("sec1")
    assert where.index("sec1") < where.index("figures[0] 캡션") < where.index("sec2")
    assert where.index("sec2") < where.index("figures[1] 캡션")   # 언급 없는 도표는 절 뒤
