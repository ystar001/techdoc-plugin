"""고침·보존 확인 — edit_check --after·--status (v1.14 Task 3)."""
import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import MAX_EDIT_ROUNDS, check_preserve, edit_status, numbers_in

PLUGIN = Path(__file__).resolve().parent.parent


def _c(body, summary=None, cid="1.1"):
    c = {"card_id": cid, "sections": {"sec1": {"title": "개요", "body": body}}}
    if summary:
        c["quick_summary"] = {"one_line": summary}
    return c


def _chk(before, after, **kw):
    kw.setdefault("chart_numbers", set())
    kw.setdefault("chapter_text", "")
    kw.setdefault("summary_restored", False)
    return check_preserve(before, after, **kw)


def test_dup_sentence_removal_ok():
    b = _c("수온은 30%였다. 수온은 30%였다. 센서는 12대다.")
    a = _c("수온은 30%였다. 센서는 12대다.")
    assert _chk(b, a) == []


def test_number_format_variants_ok():
    b = _c("면적은 1,200 ha이고 비율은 30 %다.")
    a = _c("면적은 1200ha이고 비율은 30%다.")
    assert _chk(b, a) == []


def test_unit_change_violates():
    assert len(_chk(_c("비율은 30%다."), _c("비율은 30이다."))) == 1


def test_number_moved_to_chart_ok():
    b = _c("수확량은 1200kg이다.")
    a = _c("수확량은 그림에 있다.")
    assert _chk(b, a) != []
    assert _chk(b, a, chart_numbers={"1200"}) == []


def test_year_and_chapter_numbers_ignored():
    assert numbers_in("2024년 제3장 1.2절 (Kim, 2020)", exclude_years=True) == set()
    assert "2024년" in numbers_in("2024년 기준")


def test_ref_lost_violates():
    b = _c("수온을 잰다 [REF-003].")
    a = _c("수온을 잰다.")
    assert len(_chk(b, a)) == 1


def test_restored_condition_ref_ok():
    b = _c("본문이다.", summary="요약이다.")
    a = _c("본문이다.", summary="요약이다 [REF-007].")
    assert _chk(b, a, summary_restored=True, chapter_text="다른 카드 [REF-007] 근거") == []
    assert len(_chk(b, a, summary_restored=True, chapter_text="근거 없음")) == 1
    assert len(_chk(b, a, summary_restored=False, chapter_text="[REF-007]")) == 1


# ---- CLI ----
Q = "수온은 평균 30%였다."


def _setup(tmp_path, body_before, findings, kept=None, prev=None):
    out = tmp_path / "output"
    (out / "cards" / "_backup").mkdir(parents=True)
    (out / "edit").mkdir()
    card = _c(body_before)
    (out / "cards" / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    (out / "cards" / "_backup" / "1.1_card_pre_edit_r1.json").write_text(
        json.dumps(card, ensure_ascii=False), encoding="utf-8")
    (out / "edit" / "handoff_r1.json").write_text(
        json.dumps({"findings": findings, "dropped": []}, ensure_ascii=False), encoding="utf-8")
    if kept is not None:
        (out / "edit" / "kept_r1.json").write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    return out


def _f(quote=Q):
    return [{"id": "E1", "kind": "term", "target": "1.1", "quote": quote, "why": "w", "fix": "f",
             "severity": "high"}]


def _write_card(out, body):
    (out / "cards" / "1.1_card.json").write_text(json.dumps(_c(body), ensure_ascii=False), encoding="utf-8")


def _backup(out, rnd):
    p = subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", str(rnd),
                        "--backup"], cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stdout + p.stderr


def _run(out, rnd=1):
    p = subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", str(rnd),
                        "--after"], cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    res = out / "edit" / f"edit_result_r{rnd}.json"
    return p, json.loads(res.read_text(encoding="utf-8")) if res.exists() else None


def test_after_fixed_ok(tmp_path):
    out = _setup(tmp_path, Q + " 센서는 12대다.", _f())
    _write_card(out, "수온 안내는 30%다. 센서는 12대다.")
    p, r = _run(out)
    assert p.returncode == 0, p.stdout + p.stderr
    assert r["fixed"] == ["E1"] and r["remaining"] == [] and r["retry"] == []


def test_after_reverts_then_remaining(tmp_path):
    out = _setup(tmp_path, Q + " 센서는 12대다.", _f())
    _write_card(out, "수온 안내다. 센서는 12대다.")  # 30% 사라짐
    p, r = _run(out)
    assert p.returncode == 3
    assert r["retry"] == ["E1"] and r["fixed"] == [] and "1.1" in r["restored"]
    back = json.loads((out / "cards" / "1.1_card.json").read_text(encoding="utf-8"))
    assert Q in back["sections"]["sec1"]["body"]
    # 2회차: 이전 결과에서 되돌려졌던 카드가 또 위반
    (out / "edit" / "handoff_r2.json").write_text(
        json.dumps({"findings": _f(), "dropped": []}, ensure_ascii=False), encoding="utf-8")
    _backup(out, 2)  # 2회차 고치기 전 회차 백업(되돌린 카드)
    _write_card(out, "수온 안내다. 센서는 12대다.")
    p, r = _run(out, 2)
    assert p.returncode == 3
    assert r["remaining"] == ["E1"] and r["retry"] == []
    back = json.loads((out / "cards" / "1.1_card.json").read_text(encoding="utf-8"))
    assert Q in back["sections"]["sec1"]["body"]


def test_unfixed_without_kept_is_remaining(tmp_path):
    out = _setup(tmp_path, Q + " 센서는 12대다.", _f())
    p, r = _run(out)
    assert p.returncode == 3 and r["remaining"] == ["E1"]


def test_unfixed_with_kept(tmp_path):
    out = _setup(tmp_path, Q + " 센서는 12대다.", _f(), kept={"E1": "원문 그대로가 맞다"})
    p, r = _run(out)
    assert p.returncode == 0 and r["kept"] == {"E1": "원문 그대로가 맞다"} and r["remaining"] == []


def test_status_done_after_round2(tmp_path):
    out = tmp_path / "o"
    (out / "edit").mkdir(parents=True)
    assert edit_status(out) == "none"
    (out / "edit" / "edit_result_r1.json").write_text(
        json.dumps({"fixed": [], "kept": {}, "retry": ["E1"], "remaining": [], "restored": {}}), encoding="utf-8")
    assert edit_status(out) == "in_progress"
    (out / "edit" / "edit_result_r2.json").write_text(
        json.dumps({"fixed": [], "kept": {}, "retry": [], "remaining": ["E1"], "restored": {}}), encoding="utf-8")
    assert MAX_EDIT_ROUNDS == 2
    assert edit_status(out) == "done"
    p = subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--status"],
                       cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    assert p.stdout.strip() == "done"


def test_status_done_when_clean_round1(tmp_path):
    out = tmp_path / "o"
    (out / "edit").mkdir(parents=True)
    (out / "edit" / "edit_result_r1.json").write_text(
        json.dumps({"fixed": [], "kept": {}, "retry": [], "remaining": [], "restored": {}}), encoding="utf-8")
    assert edit_status(out) == "done"  # 빈 1회차 — 2회차 없음
    # 고친 것만 있어도 마지막 회차 전이면 2회차가 고친 자리를 다시 본다(명령 ⑥, Task 8b 리뷰)
    (out / "edit" / "edit_result_r1.json").write_text(
        json.dumps({"fixed": ["E1"], "kept": {}, "retry": [], "remaining": [], "restored": {}}), encoding="utf-8")
    assert edit_status(out) == "in_progress"


def test_unit_groups_not_confused():
    assert len(_chk(_c("값은 30만원이다."), _c("값은 30억원이다."))) == 1
    assert len(_chk(_c("기간은 30시간이다."), _c("기간은 30주이다."))) == 1
    assert _chk(_c("값은 1,200원이다."), _c("값은 1200원이다.")) == []
    assert numbers_in("30개의 센서") == {"30개"}


def test_year_change_violates():
    assert _chk(_c("2020년 기준이다."), _c("2021년 기준이다.")) != []


def test_plain_jang_counts_as_number():
    assert _chk(_c("사진 30장을 찍었다."), _c("사진 20장을 찍었다.")) != []
    assert numbers_in("제3장과 1.2절", exclude_years=True) == set()


def test_new_ref_outside_summary_not_allowed():
    b = _c("본문이다.", summary="요약이다.")
    a = _c("본문이다 [REF-007].", summary="요약이다 [REF-007].")
    assert _chk(b, a, summary_restored=True, chapter_text="[REF-007]") != []
    b2 = _c("본문이다 12대.", summary="요약이다.")
    a2 = _c("본문이다 12대 그리고 40명.", summary="요약이다 40명.")
    assert _chk(b2, a2, summary_restored=True, chapter_text="40명") != []


def test_no_backup_is_remaining_unverified(tmp_path):
    out = _setup(tmp_path, Q + " 센서는 12대다.", _f())
    for b in (out / "cards" / "_backup").glob("*.json"):
        b.unlink()
    _write_card(out, "수온 안내는 30%다. 센서는 12대다.")
    p, r = _run(out)
    assert p.returncode == 3
    assert r["fixed"] == [] and r["remaining"] == ["E1"]
    assert "1.1" in r["unverified"] and "백업 없음" in r["unverified"]["1.1"]


def test_last_round_first_violation_is_remaining(tmp_path):
    out = _setup(tmp_path, Q + " 센서는 12대다.", _f())
    (out / "edit" / "handoff_r2.json").write_text(
        json.dumps({"findings": _f(), "dropped": []}, ensure_ascii=False), encoding="utf-8")
    _backup(out, 2)
    _write_card(out, "수온 안내다. 센서는 12대다.")
    p, r = _run(out, 2)
    assert p.returncode == 3
    assert r["retry"] == [] and r["remaining"] == ["E1"] and "1.1" in r["restored"]


def test_review_with_zero_findings_writes_empty_result(tmp_path):
    from tests.test_v114_edit_review import _card, _out, _review
    out = _out(tmp_path, _card(), _review())
    p = subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", "1",
                        "--review"], cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stdout + p.stderr
    r = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert r["fixed"] == [] and r["remaining"] == [] and r["retry"] == []
    assert edit_status(out) == "done"
