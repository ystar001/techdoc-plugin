"""측정에서 드러난 편집 검토 결함 고침 (v1.14 Task 8b). 시험 글은 새로 지은 중립 문장만 쓴다.

- 식별자(`REF-020`·`QF-008`)·줄머리 차례 번호를 수치로 세지 않는다
- 보존 위반이면 칸(글 잎) 단위로 먼저 되돌린다 — `restored[cid] = {scope, paths, why}`
- 「고침」 = 지적 quote를 품은 문장(백업 카드 기준)이 지금 글에 그대로 남지 않음
- `--after` 결과의 `carry`(다음 회차 입력)·2회차 `untouched` 기록
- (명령·지시문 문구 시험은 test_v114_prose_review_docs.py)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import check_preserve, edit_backup_path, numbers_in
from techdoc_core.edit.review_file import EditReview, split_findings

PLUGIN = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- 도우미

def _c(secs: dict, cid="1.1", **extra) -> dict:
    c = {"card_id": cid, "title": f"{cid} 관측 안내",
         "sections": {k: {"title": f"{k} 제목", "body": v} for k, v in secs.items()}}
    c.update(extra)
    return c


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _r(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _f(fid, quote, kind="term", target="1.1", fix="f"):
    return {"id": fid, "kind": kind, "target": target, "quote": quote, "why": "w", "fix": fix,
            "severity": "high"}


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def _setup(tmp_path, card, findings, n=1, kept=None):
    out = tmp_path / "output"
    _w(out / "cards" / f"{card['card_id']}_card.json", card)
    _w(out / "edit" / f"handoff_r{n}.json", {"findings": findings, "dropped": []})
    if kept is not None:
        _w(out / "edit" / f"kept_r{n}.json", kept)
    p = _cli(out, "--round", str(n), "--backup")
    assert p.returncode == 0, p.stdout + p.stderr
    return out


def _after(out, n=1):
    p = _cli(out, "--round", str(n), "--after")
    return p, _r(out / "edit" / f"edit_result_r{n}.json")


def _chk(b, a):
    return check_preserve(b, a, chart_numbers=set(), chapter_text="", summary_restored=False)


def _review(findings, n=1, cid="1.1"):
    return {"round": n, "inputs": [{"card_id": cid, "sha256": "0" * 8}], "figures": [], "summaries": [],
            "terms": [], "findings": findings}


# ---------------------------------------------------------------- A1 식별자

def test_fix_with_rule_and_ref_ids_passes():
    card = _c({"sec1": "수온 표를 보면 값이 높다 [REF-020]."})
    rv = EditReview.model_validate(_review([
        _f("A-01", "수온 표를 보면 값이 높다", kind="figure",
           fix="이 문장을 지우고 REF-020은 캡션으로 옮긴다(QF-008, V87, Q5-002)."),
        _f("A-02", "수온 표를 보면 값이 높다", kind="figure", fix="값이 35%라고 적는다."),
    ]))
    keep, dropped = split_findings(rv, {"1.1": card})
    assert [k["id"] for k in keep] == ["A-01"]
    assert dropped and dropped[0]["id"] == "A-02" and "35%" in dropped[0]["why"]


def test_numbers_in_skips_ids():
    assert numbers_in("규칙 QF-008과 REF-020, Q5-002를 본다.") == set()
    assert numbers_in("값은 35%다. 기준은 QF-008이다.") == {"35%"}


# ---------------------------------------------------------------- A2 줄머리 차례 번호

def test_line_list_ordinals_not_numbers():
    b = _c({"sec1": "흐름은 그림과 같다.\n1. 모으기\n2. 거르기\n3. 보내기\n", "sec2": "센서는 12대다."})
    a = _c({"sec1": "흐름은 그림과 같다.", "sec2": "센서는 12대다."})
    assert _chk(b, a) == []
    assert numbers_in("① 모으기 ② 거르기") == set()


def test_mid_line_numbers_still_count():
    b = _c({"sec1": "센서는 1. 2. 3 단계로 나뉜다."})
    a = _c({"sec1": "센서는 1. 2. 단계로 나뉜다."})
    assert _chk(b, a) != []
    b2 = _c({"sec1": "모으기 다음 3개를 보낸다."})
    a2 = _c({"sec1": "모으기 다음 보낸다."})
    assert _chk(b2, a2) != []


# ---------------------------------------------------------------- A3 칸 단위 되돌림

def test_field_level_restore_keeps_other_fix(tmp_path):
    before = _c({"sec1": "수온은 평균 30%였다. 표를 보면 안다.", "sec2": "SOC가 낮으면 충전한다."})
    out = _setup(tmp_path, before, [_f("A-01", "수온은 평균 30%였다.", kind="figure"),
                                    _f("A-02", "SOC")])
    after = _c({"sec1": "표를 보면 안다.", "sec2": "SOC(남은 전기의 비율)가 낮으면 충전한다."})
    _w(out / "cards" / "1.1_card.json", after)
    p, r = _after(out)
    assert p.returncode == 3, p.stdout + p.stderr
    assert r["restored"]["1.1"]["scope"] == "fields"
    assert r["restored"]["1.1"]["paths"] == ["/sections/sec1/body"]
    assert any("30%" in w for w in r["restored"]["1.1"]["why"])
    assert r["retry"] == ["A-01"] and r["fixed"] == ["A-02"]
    now = _r(out / "cards" / "1.1_card.json")
    assert now["sections"]["sec1"]["body"] == before["sections"]["sec1"]["body"]
    assert "남은 전기의 비율" in now["sections"]["sec2"]["body"]


def test_structural_change_falls_back_to_card(tmp_path):
    before = _c({"sec1": "센서는 12대다."}, tables=["가 칸은 30%다", "나 칸"])
    out = _setup(tmp_path, before, [_f("A-01", "가 칸은 30%다", kind="figure")])
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "센서는 12대다."}, tables=["나 칸"]))
    p, r = _after(out)
    assert p.returncode == 3
    assert r["restored"]["1.1"]["scope"] == "card"
    assert _r(out / "cards" / "1.1_card.json") == before


def test_number_moved_between_leaves_ok(tmp_path):
    before = _c({"sec1": "표를 보면 수온은 30%다.", "sec2": "수온이 높다."})
    out = _setup(tmp_path, before, [_f("A-01", "표를 보면 수온은 30%다.", kind="figure")])
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "표를 본다.", "sec2": "수온이 30%로 높다."}))
    p, r = _after(out)
    assert p.returncode == 0, p.stdout + p.stderr
    assert r["fixed"] == ["A-01"] and r["restored"] == {}


# ---------------------------------------------------------------- A4 고침 판정

def test_appended_gloss_counts_as_fixed(tmp_path):
    before = _c({"sec1": "SOC가 낮으면 충전한다. 센서는 12대다.", "sec2": "전기 버스는 운행비가 낮다."})
    out = _setup(tmp_path, before, [_f("A-01", "SOC"),
                                    _f("A-02", "운행비가 낮다", kind="summary_condition")])
    _w(out / "cards" / "1.1_card.json",
       _c({"sec1": "SOC(남은 전기의 비율)가 낮으면 충전한다. 센서는 12대다.",
           "sec2": "시내 노선에서 전기 버스는 운행비가 낮다."}))
    p, r = _after(out)
    assert p.returncode == 0, p.stdout + p.stderr
    assert sorted(r["fixed"]) == ["A-01", "A-02"] and r["remaining"] == []


def test_untouched_sentence_is_remaining(tmp_path):
    before = _c({"sec1": "SOC가 낮으면 충전한다. 센서는 12대다."})
    out = _setup(tmp_path, before, [_f("A-01", "SOC")])
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "SOC가 낮으면 충전한다. 센서는 열두 대다 12대."}))
    p, r = _after(out)
    assert p.returncode == 3
    assert r["remaining"] == ["A-01"] and r["fixed"] == []


# ---------------------------------------------------------------- A6 carry

def test_carry_lists_kept_and_remaining(tmp_path):
    before = _c({"sec1": "SOC가 낮으면 충전한다. PUE가 높다."})
    out = _setup(tmp_path, before, [_f("A-01", "SOC", fix="풀이를 붙인다"), _f("A-02", "PUE")],
                 kept={"A-01": "뜻 확인 자료 없음"})
    p, r = _after(out)
    assert p.returncode == 3
    carry = {c["id"]: c for c in r["carry"]}
    assert carry["A-01"]["status"] == "kept" and carry["A-01"]["why"] == "뜻 확인 자료 없음"
    assert carry["A-01"]["quote"] == "SOC" and carry["A-01"]["fix"] == "풀이를 붙인다"
    assert carry["A-01"]["target"] == "1.1" and carry["A-01"]["kind"] == "term"
    assert carry["A-02"]["status"] == "remaining" and "문장 그대로" in carry["A-02"]["why"]


def test_carry_retry_has_restore_reason(tmp_path):
    before = _c({"sec1": "수온은 평균 30%였다."})
    out = _setup(tmp_path, before, [_f("A-01", "수온은 평균 30%였다.", kind="figure")])
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "수온 안내다."}))
    _p, r = _after(out)
    c = r["carry"][0]
    assert c["status"] == "retry" and c["why"].startswith("되돌림")


def test_empty_result_has_carry(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "센서는 12대다."}))
    _w(out / "edit" / "edit_review_r1.json", _review([]))
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr
    assert _r(out / "edit" / "edit_result_r1.json")["carry"] == []


# ---------------------------------------------------------------- A7 2회차 untouched

def _round2(tmp_path, carry):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "가 고침이다. 나 문장이다. 다 문장이다."}))
    _w(edit_backup_path(out, "1.1", 1), _c({"sec1": "가 문장이다. 나 문장이다. 다 문장이다."}))
    _w(out / "edit" / "handoff_r1.json", {"findings": [_f("A-01", "가 문장이다.")], "dropped": []})
    _w(out / "edit" / "edit_result_r1.json",
       {"fixed": ["A-01"], "kept": {}, "retry": [], "remaining": [], "restored": {}, "unverified": {},
        "after_hashes": {}, "carry": carry})
    _w(out / "edit" / "edit_review_r2.json", _review(
        [_f("A-01", "가 고침이다."), _f("A-02", "나 문장이다."), _f("A-03", "다 문장이다.")], n=2))
    p = _cli(out, "--round", "2", "--review")
    assert p.returncode == 0, p.stdout + p.stderr
    return out, _r(out / "edit" / "handoff_r2.json")


def test_round2_untouched_recorded(tmp_path):
    carry = [{"id": "A-09", "target": "1.1", "kind": "term", "quote": "다 문장이다.", "fix": "f",
              "status": "kept", "why": "까닭"}]
    out, h = _round2(tmp_path, carry)
    assert h["untouched"] == ["A-02"]
    assert [f["id"] for f in h["findings"]] == ["A-01", "A-02", "A-03"]  # 빼지 않는다
    p = _cli(out, "--report")
    assert p.returncode == 0
    assert re.search(r"r2 .*손대지 않은 글.*1건", p.stdout), p.stdout


def test_round1_handoff_has_empty_untouched(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "가 문장이다."}))
    _w(out / "edit" / "edit_review_r1.json", _review([_f("A-01", "가 문장이다.")]))
    assert _cli(out, "--round", "1", "--review").returncode == 0
    assert _r(out / "edit" / "handoff_r1.json").get("untouched", []) == []


# ---------------------------------------------------------------- PLG-edit·report 호환

def _gate_findings(out, ids):
    from dataclasses import replace

    from techdoc_core.qc.gates.edit import load_edit_inputs
    from techdoc_core.qc.registry import REGISTRY, sample_model
    m = replace(sample_model(cards={i: {} for i in ids}), edit=load_edit_inputs(out, ids))
    return REGISTRY["PLG-edit"](m).findings


def test_plg_edit_reads_new_and_old_restored(tmp_path):
    import hashlib
    for form in ({"1.1": {"scope": "fields", "paths": ["/sections/sec1/body"], "why": ["수치 사라짐: 30%"]}},
                 {"1.1": ["수치 사라짐: 30%"]}):
        out = tmp_path / ("new" if isinstance(form["1.1"], dict) else "old")
        card = out / "cards" / "1.1_card.json"
        _w(card, _c({"sec1": "센서는 12대다."}))
        h0 = "0" * 64
        h1 = hashlib.sha256(card.read_bytes()).hexdigest()
        _w(out / "edit" / "edit_review_r1.json", {"round": 1, "inputs": [{"card_id": "1.1", "sha256": h0}]})
        _w(out / "edit" / "handoff_r1.json", {"findings": [_f("A-01", "x")]})
        _w(out / "edit" / "edit_result_r1.json",
           {"fixed": [], "kept": {}, "retry": ["A-01"], "remaining": [], "restored": form,
            "unverified": {}, "after_hashes": {"1.1": h1}})
        assert _gate_findings(out, ["1.1"]) == []
        p = _cli(out, "--report")
        assert p.returncode == 0, p.stdout + p.stderr


def test_after_reads_prev_restored_new_form(tmp_path):
    """직전 회차가 새 꼴 restored로 되돌린 카드가 또 위반이면 remaining(2회차 = 마지막 회차)."""
    before = _c({"sec1": "수온은 평균 30%였다."})
    out = _setup(tmp_path, before, [_f("A-01", "수온은 평균 30%였다.", kind="figure")], n=2)
    _w(out / "edit" / "edit_result_r1.json",
       {"fixed": [], "kept": {}, "retry": ["A-01"], "remaining": [],
        "restored": {"1.1": {"scope": "fields", "paths": ["/sections/sec1/body"], "why": ["x"]}},
        "unverified": {}, "after_hashes": {}})
    _w(out / "cards" / "1.1_card.json", _c({"sec1": "수온 안내다."}))
    _p, r = _after(out, 2)
    assert r["remaining"] == ["A-01"] and r["retry"] == []


def test_quote_in_section_title_accepted():
    card = _c({"sec1": "센서는 12대다."})
    card["sections"]["sec1"]["title"] = "섹션 요약 정리"
    rv = EditReview.model_validate(_review([_f("A-01", "섹션 요약 정리", kind="production_word")]))
    keep, _ = split_findings(rv, {"1.1": card})
    assert [k["id"] for k in keep] == ["A-01"]


# ---------------------------------------------------------------- 12 figure 라벨 = 독자에게 보이는 캡션 번호

def test_coverage_accepts_caption_number_for_card_figure_field():
    from techdoc_core.edit.review_file import missing_coverage
    card = _c({"sec1": "흐름은 단순하다."}, diagrams=[{"caption": "그림 C1.2-1 모으기 흐름", "mermaid": "a-->b"}])
    rv = EditReview.model_validate({**_review([]), "figures": [
        {"card_id": "1.1", "figure": "그림 C1.2-1", "verdict": "설명 없음", "quote": ""}]})
    assert missing_coverage(rv, {"1.1": card}, ["1.1"]) == []
    rv2 = EditReview.model_validate({**_review([]), "figures": [
        {"card_id": "1.1", "figure": "그림 C1.2-9", "verdict": "설명 없음", "quote": ""}]})
    assert missing_coverage(rv2, {"1.1": card}, ["1.1"]) == ["1.1·diagrams[0]"]


# ---------------------------------------------------------------- 리뷰 1회차 — 식별자 집합·편집 상태·독자 칸

def test_identifier_change_violates():
    assert _chk(_c({"sec1": "규격은 X-30이다."}), _c({"sec1": "규격은 X-50이다."})) != []
    assert _chk(_c({"sec1": "시나리오는 RCP-4.5다."}), _c({"sec1": "시나리오는 RCP-8.5다."})) != []
    assert _chk(_c({"sec1": "방수 등급은 IP-67이다."}), _c({"sec1": "방수 등급은 없다."})) != []


def test_identifier_moved_between_leaves_ok():
    b = _c({"sec1": "규격은 X-30이다.", "sec2": "설치가 쉽다."})
    a = _c({"sec1": "규격이 있다.", "sec2": "X-30 규격은 설치가 쉽다."})
    assert _chk(b, a) == []


def test_identifier_change_field_restore(tmp_path):
    before = _c({"sec1": "규격은 X-30이다.", "sec2": "SOC가 낮으면 충전한다."})
    out = _setup(tmp_path, before, [_f("A-01", "규격은 X-30이다."), _f("A-02", "SOC")])
    _w(out / "cards" / "1.1_card.json",
       _c({"sec1": "규격은 X-50이다.", "sec2": "SOC(남은 전기의 비율)가 낮으면 충전한다."}))
    _p, r = _after(out)
    assert r["restored"]["1.1"]["scope"] == "fields" and r["retry"] == ["A-01"] and r["fixed"] == ["A-02"]
    assert any("X-30" in w for w in r["restored"]["1.1"]["why"])


def test_status_round1_with_findings_in_progress(tmp_path):
    from techdoc_core.edit.preserve import edit_status
    out = tmp_path / "o"
    for data, want in (({"fixed": ["E1"]}, "in_progress"), ({"kept": {"E1": "까닭"}}, "in_progress"),
                       ({"fixed": [], "kept": {}, "retry": [], "remaining": []}, "done")):
        _w(out / "edit" / "edit_result_r1.json", data)
        assert edit_status(out) == want, data


def test_non_reader_field_ignored_in_fix_judgement(tmp_path):
    before = _c({"sec1": "SOC가 낮으면 충전한다."}, writing_note="SOC가 낮으면 충전한다.")
    out = _setup(tmp_path, before, [_f("A-01", "SOC")])
    _w(out / "cards" / "1.1_card.json",
       _c({"sec1": "SOC(남은 전기의 비율)가 낮으면 충전한다."}, writing_note="SOC가 낮으면 충전한다."))
    p, r = _after(out)
    assert p.returncode == 0, p.stdout + p.stderr
    assert r["fixed"] == ["A-01"]


# ---------------------------------------------------------------- 리뷰 2회차 — 요약 되살림 예외·붙은 규격 꼴

def test_identifier_restored_in_summary_allowed():
    b = _c({"sec1": "기온이 오른다."}, quick_summary={"one_line": "기온이 오른다."})
    a = _c({"sec1": "기온이 오른다."}, quick_summary={"one_line": "RCP-8.5 조건에서 기온이 오른다."})
    kw = {"chart_numbers": set(), "chapter_text": "다른 카드: RCP-8.5 조건에서 기온이 오른다."}
    assert check_preserve(b, a, summary_restored=True, **kw) == []
    assert check_preserve(b, a, summary_restored=False, **kw) != []
    a2 = _c({"sec1": "RCP-8.5 조건에서 기온이 오른다."}, quick_summary={"one_line": "RCP-8.5 조건에서 기온이 오른다."})
    assert check_preserve(b, a2, summary_restored=True, **kw) != []   # 본문 칸에도 새로 생김


def test_joined_spec_ids_compared():
    assert _chk(_c({"sec1": "등급은 IP67이다."}), _c({"sec1": "등급은 IP54이다."})) != []
    b = _c({"sec1": "C2장에서 본 것처럼 충전이 기본이다."})
    a = _c({"sec1": "앞의 「충전 방식 비교」 장에서 본 것처럼 충전이 기본이다."})
    assert _chk(b, a) == []
