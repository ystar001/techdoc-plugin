"""4차 측정이 드러낸 편집 검토 스크립트 결함 고침 (v1.14 Task 8e). 시험 글은 새로 지은 중립 문장만 쓴다.

- A 후보 원문 글자(`surface`)로 결함 판정 짝 맞춤 · 보충 파일 합치기는 같은 판정을 바꿈(더하지 않음)
- B 숫자와 단위 사이 풀이·단위 한글 이름은 같은 수치 · 값·단위가 바뀌면 여전히 위반
- C fix 문구의 목록 번호는 원고에 없는 수치로 세지 않음
- D 뒤 회차에서 고친 dropped는 「넘기지 않음」에서 빼고 「뒤 회차 해소」로
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.candidates import term_candidates
from techdoc_core.edit.preserve import check_preserve
from techdoc_core.edit.review_file import EditReview, split_findings

PLUGIN = Path(__file__).resolve().parent.parent


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def _c(body: str, cid="1.1") -> dict:
    return {"card_id": cid, "title": "밭 시험", "sections": {"sec1": {"title": "", "body": body}}}


def _f(fid, quote, kind="term", target="1.1", fix="f", **kw):
    return {"id": fid, "kind": kind, "target": target, "quote": quote, "why": "w", "fix": fix,
            "severity": "high", **kw}


# ---------------------------------------------------------------- A 원문 글자 짝 맞춤

STAT = "두 처리의 차이는 p=0.03으로 작았다."


def test_v114_8e_stat_candidate_records_surface():
    t = {x["term"]: x for x in term_candidates("1.1", _c(STAT))}
    assert t["p 값"]["surface"] == ["p="]
    r2 = {x["term"]: x for x in term_candidates("1.1", _c("두 값의 R^2는 컸다."))}
    assert r2["R²"]["surface"] == ["R^2"]


def test_v114_8e_review_pairs_by_surface(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(STAT))
    assert _cli(out, "--round", "1", "--candidates").returncode == 0
    _w(out / "edit" / "edit_review_r1.json",
       {"round": 1, "inputs": [{"card_id": "1.1", "sha256": ""}],
        "terms": [{"card_id": "1.1", "term": "p 값", "verdict": "풀이 없음", "why": "w"}],
        "findings": [_f("A-01", STAT, fix="p 값을 첫 자리에서 푼다")]})
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_v114_8e_old_candidates_without_surface_unchanged(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(STAT))
    _w(out / "edit" / "candidates_r1.json",
       {"round": 1, "targets": ["1.1"], "variants": [], "figure_overlaps": [],
        "terms": [{"card_id": "1.1", "term": "p 값", "source": "stat", "first_where": "sec1",
                   "glossed_at_first": False}]})
    _w(out / "edit" / "edit_review_r1.json",
       {"round": 1, "terms": [{"card_id": "1.1", "term": "p 값", "verdict": "풀이 없음", "why": "w"}],
        "findings": [_f("A-01", STAT)]})
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 1 and "term 지적 없음" in p.stdout


def _merge_script() -> str:
    doc = (PLUGIN / "commands" / "techdoc-review.md").read_text(encoding="utf-8")
    m = re.search(r"PYTHONUTF8=1 python - \"\$OUTPUT_DIR\" \"\$N\" <<'PY'\n(.*?)\nPY\n", doc, re.S)
    assert m, "합치기 스크립트를 명령 문서에서 못 찾음"
    return m.group(1)


def test_v114_8e_merge_supplement_replaces_same_judgement(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(STAT))
    base = {"inputs": [{"card_id": "1.1", "sha256": ""}], "figures": [], "summaries": [], "variants": [],
            "figure_sentences": [], "findings": []}
    _w(out / "edit" / "parts" / "r1_A.json",
       {**base, "terms": [{"card_id": "1.1", "term": "p 값", "verdict": "사전 지식 안"},
                          {"card_id": "1.1", "term": "처리", "verdict": "풀림"}]})
    _w(out / "edit" / "parts" / "r1_A2.json",
       {**base, "terms": [{"card_id": "1.1", "term": "p값", "verdict": "풀이 없음"}]})
    script = tmp_path / "merge.py"
    script.write_text(_merge_script(), encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), str(out), "1"], capture_output=True, text=True,
                       encoding="utf-8")
    assert p.returncode == 0, p.stderr
    terms = json.loads((out / "edit" / "edit_review_r1.json").read_text(encoding="utf-8"))["terms"]
    assert [(t["term"], t["verdict"]) for t in terms] == [("p값", "풀이 없음"), ("처리", "풀림")]


# ---------------------------------------------------------------- B 단위 풀이 수치 같음

def _pres(before: str, after: str) -> list[str]:
    return check_preserve(_c(before), _c(after), chart_numbers=set(), chapter_text="", summary_restored=False)


def test_v114_8e_unit_gloss_keeps_number():
    b = "흙이 물을 붙잡는 힘은 30 kPa이다."
    assert _pres(b, "흙이 물을 붙잡는 힘은 30 kPa(킬로파스칼)이다.") == []
    assert _pres(b, "흙이 물을 붙잡는 힘은 30킬로파스칼(kPa)이다.") == []
    assert _pres(b, "흙이 물을 붙잡는 힘은 30(흙이 물을 당기는 세기) kPa이다.") == []


def test_v114_8e_unit_or_value_change_still_violation():
    b = "흙이 물을 붙잡는 힘은 30 kPa이다."
    assert _pres(b, "흙이 물을 붙잡는 힘은 40 kPa이다.")
    assert _pres(b, "흙이 물을 붙잡는 힘은 30 MPa이다.")
    assert _pres(b, "흙이 물을 붙잡는 힘은 30메가파스칼(MPa)이다.")


# ---------------------------------------------------------------- C 목록 번호

def test_v114_8e_fix_list_numbers_not_new_values():
    card = _c("물을 준다. 흙을 덮는다. 잎을 본다.")
    rv = EditReview(round=1, findings=[
        _f("A-01", "물을 준다.", kind="figure", fix="번호 목록(1~3)을 지운다"),
        _f("A-02", "흙을 덮는다.", kind="figure", fix="2번 항목과 3단계를 합친다"),
        _f("A-03", "잎을 본다.", kind="figure", fix="값을 7로 바꾼다")])
    keep, dropped = split_findings(rv, {"1.1": card})
    assert [k["id"] for k in keep] == ["A-01", "A-02"]
    assert [d["id"] for d in dropped] == ["A-03"]


# ---------------------------------------------------------------- D 뒤 회차에서 해소된 dropped

def _report_case(tmp_path, r2_finding):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c("표를 다시 읽는다. 판단을 말한다."))
    d = {**_f("A-50", "표를 다시 읽는다.", kind="figure", fix="7로"), "why": "fix에 원고에 없는 수치가 있음: 7"}
    _w(out / "edit" / "handoff_r1.json", {"findings": [], "dropped": [d]})
    _w(out / "edit" / "edit_result_r1.json", {"fixed": [], "kept": {}, "retry": [], "remaining": [],
                                              "restored": {}, "unverified": {}, "carry": []})
    _w(out / "edit" / "handoff_r2.json", {"findings": [r2_finding], "dropped": []})
    _w(out / "edit" / "edit_result_r2.json", {"fixed": [r2_finding["id"]], "kept": {}, "retry": [],
                                              "remaining": [], "restored": {}, "unverified": {}, "carry": []})
    return _cli(out, "--report")


def test_v114_8e_report_dropped_resolved_later(tmp_path):
    p = _report_case(tmp_path, _f("A-06", "표를 다시 읽는다.", kind="figure"))
    assert p.returncode == 0, p.stderr
    assert "넘기지 않음 A-50" not in p.stdout
    assert "뒤 회차 해소" in p.stdout and "A-50" in p.stdout


def test_v114_8e_report_dropped_resolved_by_reraise_of(tmp_path):
    p = _report_case(tmp_path, _f("A-06", "판단을 말한다.", kind="figure", reraise_of="A-50"))
    assert "넘기지 않음 A-50" not in p.stdout and "뒤 회차 해소" in p.stdout


def test_v114_8e_report_dropped_other_spot_stays(tmp_path):
    p = _report_case(tmp_path, _f("A-06", "판단을 말한다.", kind="figure"))
    assert "넘기지 않음 A-50" in p.stdout


# ---------------------------------------------------------------- 리뷰 1회차 — 목록 번호 예외 좁힘

def test_v114_8e_r1_ordinal_exception_narrow():
    card = _c("물을 준다.")
    fixes = ["성장 25%로 바꾼다", "주행 40 km로 바꾼다", "가열 15분으로 한다", "계절 12도로 맞춘다",
             "시행 12회로 늘린다", "사진 30장을 넣는다", "기준을 20~25로 바꾼다"]
    ok = ["번호 목록(1~3)을 지운다", "3번 항목을 지운다", "②를 지운다", "항목 3을 지운다", "1~4를 한 문장으로 합친다"]
    rv = EditReview(round=1, findings=[_f(f"D-{i}", "물을 준다.", kind="figure", fix=x) for i, x in enumerate(fixes)]
                    + [_f(f"K-{i}", "물을 준다.", kind="figure", fix=x) for i, x in enumerate(ok)])
    keep, dropped = split_findings(rv, {"1.1": card})
    assert sorted(d["id"] for d in dropped) == sorted(f"D-{i}" for i in range(len(fixes)))
    assert sorted(k["id"] for k in keep) == sorted(f"K-{i}" for i in range(len(ok)))


# ---------------------------------------------------------------- 리뷰 1회차 — 섭씨 단위

def test_v114_8e_r1_celsius_unit():
    assert _pres("온도는 30°C이다.", "온도는 30섭씨도(°C)이다.") == []
    assert _pres("온도는 30℃이다.", "온도는 30°C(섭씨)이다.") == []
    assert _pres("온도는 30°C이다.", "온도는 31°C이다.")


# ---------------------------------------------------------------- 리뷰 1회차 — 해소 짝

def test_v114_8e_r1_short_quote_not_paired(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c("표를 다시 읽는다. 판단을 말한다."))
    d = {**_f("A-50", "표", kind="figure"), "why": "인용이 대상 카드의 글에 글자 그대로 없음"}
    _w(out / "edit" / "handoff_r1.json", {"findings": [], "dropped": [d]})
    _w(out / "edit" / "edit_result_r1.json", {"fixed": [], "kept": {}, "retry": [], "remaining": [],
                                              "restored": {}, "unverified": {}, "carry": []})
    f2 = _f("A-06", "표를 다시 읽는다.", kind="figure")
    _w(out / "edit" / "handoff_r2.json", {"findings": [f2], "dropped": []})
    _w(out / "edit" / "edit_result_r2.json", {"fixed": ["A-06"], "kept": {}, "retry": [], "remaining": [],
                                              "restored": {}, "unverified": {}, "carry": []})
    assert "넘기지 않음 A-50" in _cli(out, "--report").stdout


def test_v114_8e_r1_resolution_one_to_one(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c("표를 다시 읽는다. 판단을 말한다."))
    ds = [{**_f(i, "표를 다시 읽는다.", kind="figure"), "why": "w"} for i in ("A-50", "A-51")]
    _w(out / "edit" / "handoff_r1.json", {"findings": [], "dropped": ds})
    _w(out / "edit" / "edit_result_r1.json", {"fixed": [], "kept": {}, "retry": [], "remaining": [],
                                              "restored": {}, "unverified": {}, "carry": []})
    f2 = _f("A-06", "표를 다시 읽는다.", kind="figure")
    _w(out / "edit" / "handoff_r2.json", {"findings": [f2], "dropped": []})
    _w(out / "edit" / "edit_result_r2.json", {"fixed": ["A-06"], "kept": {}, "retry": [], "remaining": [],
                                              "restored": {}, "unverified": {}, "carry": []})
    p = _cli(out, "--report").stdout
    assert "[뒤 회차 해소] 1건" in p and "넘기지 않음 A-51" in p


# ---------------------------------------------------------------- 리뷰 1회차 — 한 파일 안 엇갈린 판정

def test_v114_8e_r1_merge_conflict_in_one_file(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(STAT))
    _w(out / "edit" / "parts" / "r1_A.json",
       {"inputs": [{"card_id": "1.1", "sha256": ""}], "figures": [], "summaries": [], "variants": [],
        "figure_sentences": [], "findings": [],
        "terms": [{"card_id": "1.1", "term": "p 값", "verdict": "풀림"},
                  {"card_id": "1.1", "term": "p값", "verdict": "풀이 없음"}]})
    script = tmp_path / "merge.py"
    script.write_text(_merge_script(), encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), str(out), "1"], capture_output=True, text=True,
                       encoding="utf-8")
    assert p.returncode == 1 and "[ERR]" in p.stderr


# ---------------------------------------------------------------- 리뷰 1회차 — --after가 surface로 첫 자리 앞 풀이

def test_v114_8e_r1_after_term_gloss_by_surface(tmp_path):
    out = tmp_path / "out"
    card = _c(STAT)
    _w(out / "cards" / "1.1_card.json", card)
    assert _cli(out, "--round", "1", "--candidates").returncode == 0
    f = _f("A-01", "p=0.03", fix="p 값을 푼다")
    _w(out / "edit" / "edit_review_r1.json",
       {"round": 1, "terms": [{"card_id": "1.1", "term": "p 값", "verdict": "풀이 없음", "why": "w"}],
        "findings": [f]})
    _w(out / "edit" / "handoff_r1.json", {"findings": [f], "dropped": []})
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    card["sections"]["sec1"]["body"] = "우연히 나올 확률을 유의확률(p 값)이라 한다. " + STAT
    _w(out / "cards" / "1.1_card.json", card)
    _cli(out, "--round", "1", "--after")
    res = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert res["fixed"] == ["A-01"], res
