"""측정 3 편집 고침 — 병렬 writer의 --after 금지, 지적 문장과 함께 지운 수치 허용, --status --json.

시험 글은 새로 지은 중립 문장만 쓴다.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import check_preserve, numbers_with_findings

PLUGIN = Path(__file__).resolve().parent.parent
TABLE = "**표 1.1-1.** 밭별 센서 수\n\n| 밭 | 센서(종) |\n|---|---|\n| 북쪽 | 0 |\n| 남쪽 | 4 |"
FRAME = "이 절은 20년 흐름을 개관한다."
KEEP = "물을 적게 주어도 수확은 줄지 않았다(표 1.1-1)."


def _c(sec1: str, sec2: str = TABLE) -> dict:
    return {"card_id": "1.1", "title": "밭 시험",
            "sections": {"sec1": {"title": "", "body": sec1}, "sec2": {"title": "", "body": sec2}}}


def _f(kind: str, quote: str, fid: str = "A-01") -> dict:
    return {"id": fid, "kind": kind, "target": "1.1", "quote": quote, "why": "w", "fix": "지운다", "severity": "high"}


def _pres(before, after, excused=frozenset()):
    return check_preserve(before, after, chart_numbers=set(), chapter_text="", summary_restored=False,
                          excused_numbers=excused)


def test_m3_docs_forbid_writer_after():
    for rel in ("commands/techdoc-review.md", "prompts/section_revise.md"):
        text = (PLUGIN / rel).read_text(encoding="utf-8")
        assert "`edit_check`의 `--after`·`--backup`·`--restart`는 돌리지 않는다 — 메인 세션만 돌린다" in text, rel


def test_m3_production_word_number_excused():
    before, after = _c(f"{FRAME} {KEEP}"), _c(KEEP)
    ex = numbers_with_findings(before, after, [_f("production_word", FRAME)])
    assert ex == {"20년": "A-01"}
    assert _pres(before, after, set(ex)) == []


def test_m3_number_outside_finding_still_violation():
    other = "남쪽 밭은 15일 늦게 심었다."
    before, after = _c(f"{FRAME} {other} {KEEP}"), _c(KEEP)
    ex = numbers_with_findings(before, after, [_f("production_word", FRAME)])
    assert "15일" not in ex
    assert _pres(before, after, set(ex)) == ["수치 사라짐: 15일"]


def test_m3_short_quote_not_excused():
    before, after = _c(f"{FRAME} {KEEP}"), _c(KEEP)
    assert numbers_with_findings(before, after, [_f("production_word", "20년")]) == {}


def test_m3_figure_value_kept_in_table_excused():
    moved = "북쪽 밭은 센서가 0종이다."
    before, after = _c(f"{moved} {KEEP}"), _c(KEEP)
    ex = numbers_with_findings(before, after, [_f("figure", moved)])
    assert ex == {"0종": "A-01"}
    assert _pres(before, after, set(ex)) == []


def test_m3_figure_value_absent_from_table_reverted():
    moved = "북쪽 밭은 센서가 7종이다."
    before, after = _c(f"{moved} {KEEP}"), _c(KEEP)
    ex = numbers_with_findings(before, after, [_f("figure", moved)])
    assert ex == {}
    assert _pres(before, after, set(ex)) == ["수치 사라짐: 7종"]


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _run(out: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def test_m3_after_no_revert_and_notice(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(f"{FRAME} {KEEP}"))
    _w(out / "edit" / "handoff_r1.json", {"findings": [_f("production_word", FRAME)], "dropped": []})
    assert _run(out, "--round", "1", "--backup").returncode == 0
    _w(out / "cards" / "1.1_card.json", _c(KEEP))
    p = _run(out, "--round", "1", "--after")
    res = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert res["restored"] == {}, p.stdout
    assert res["fixed"] == ["A-01"]
    assert res["numbers_with_findings"] == {"1.1": {"20년": "A-01"}}
    assert "[알림] 지적 문장과 함께 지운 수치: 1.1 20년(A-01)" in p.stdout


def test_m3_status_json_remaining_total(tmp_path):
    out = tmp_path / "out"
    _w(out / "edit" / "edit_result_r2.json", {"fixed": [], "kept": {}, "retry": [], "remaining": ["A-01", "A-02"]})
    p = _run(out, "--status", "--json")
    assert json.loads(p.stdout) == {"status": "done", "round": 2, "remaining_total": 2}
    assert _run(out, "--status").stdout.strip() == "done"


# ---------------------------------------------------------------- 측정 3 리뷰 — 허용 범위 좁힘


def test_m3_review_same_number_in_fact_sentence_not_excused():
    """리뷰 1: 제작 낱말 문장과 사실 문장에 같은 「20년」이 있고 둘 다 지우면 허용하지 않는다."""
    fact = "관측 기간은 20년이었다."
    before, after = _c(f"{FRAME} {fact} {KEEP}"), _c(KEEP)
    ex = numbers_with_findings(before, after, [_f("production_word", FRAME)])
    assert ex == {}
    assert _pres(before, after, set(ex)) == ["수치 사라짐: 20년"]


def test_m3_review_figure_same_number_elsewhere_not_excused():
    """리뷰 1(figure): 값 옮김 문장과 다른 사실 문장에 같은 「4톤」 — 표에 남아도 허용하지 않는다."""
    table = "**표 1.1-1.** 밭별 수확\n\n| 밭 | 수확(톤) |\n|---|---|\n| 북쪽 | 4 |"
    moved = "북쪽 밭은 수확이 4톤이다."
    fact = "창고는 한 번에 4톤을 받는다."
    before, after = _c(f"{moved} {fact} {KEEP}", table), _c(KEEP, table)
    assert numbers_with_findings(before, after, [_f("figure", moved)]) == {}


def test_m3_review_quote_not_in_card_not_excused():
    """리뷰 2: quote가 회차 백업 카드에 없으면 허용하지 않는다."""
    before, after = _c(f"{FRAME} {KEEP}"), _c(KEEP)
    assert numbers_with_findings(before, after, [_f("production_word", "이 절은 20년 역사를 개관한다.")]) == {}


def test_m3_review_figure_narrowed_to_called_table():
    """리뷰 3: 값 옮김 문장이 「표 1.1-2」를 부르면 그 표의 칸만 본다 — 다른 표의 0은 근거가 아니다."""
    t1 = "**표 1.1-1.** 밭별 센서 수\n\n| 밭 | 센서(종) |\n|---|---|\n| 북쪽 | 0 |"
    t2 = "**표 1.1-2.** 밭별 물 양\n\n| 밭 | 물(mm) |\n|---|---|\n| 북쪽 | 30 |"
    moved = "표 1.1-2에서 북쪽 밭은 센서가 0종이다."
    before = _c(f"{moved} {KEEP}", f"{t1}\n\n{t2}")
    after = _c(KEEP, f"{t1}\n\n{t2}")
    assert numbers_with_findings(before, after, [_f("figure", moved)]) == {}
    moved1 = "표 1.1-1에서 북쪽 밭은 센서가 0종이다."
    before1 = _c(f"{moved1} {KEEP}", f"{t1}\n\n{t2}")
    assert numbers_with_findings(before1, after, [_f("figure", moved1)]) == {"0종": "A-01"}


def test_m3_review_reverted_card_has_no_notice(tmp_path):
    """리뷰 4: 다른 위반으로 칸을 되돌리면 그 칸의 수치는 「함께 지운 수치」 알림에서 빠진다."""
    out = tmp_path / "out"
    other = "남쪽 밭은 15일 늦게 심었다."
    _w(out / "cards" / "1.1_card.json", _c(f"{FRAME} {other} {KEEP}"))
    _w(out / "edit" / "handoff_r1.json", {"findings": [_f("production_word", FRAME)], "dropped": []})
    assert _run(out, "--round", "1", "--backup").returncode == 0
    _w(out / "cards" / "1.1_card.json", _c(KEEP))
    p = _run(out, "--round", "1", "--after")
    res = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert "1.1" in res["restored"], p.stdout
    assert res["numbers_with_findings"] == {}
    assert "지적 문장과 함께 지운 수치" not in p.stdout


# ---------------------------------------------------------------- 측정 3 재리뷰 — 표·캡션 수치


def test_m3_rereview_x4_table_cell_removed_with_frame_not_excused():
    """X4: 제작 낱말 문장과 같은 「20년」 표 칸 행을 함께 지우면 허용하지 않는다(표 데이터가 조용히 사라짐)."""
    t = "**표 1.1-1.** 밭별 기간\n\n| 밭 | 기간 |\n|---|---|\n| 북쪽 | 20년 |\n| 남쪽 | 5년 |"
    t_after = "**표 1.1-1.** 밭별 기간\n\n| 밭 | 기간 |\n|---|---|\n| 남쪽 | 5년 |"
    before, after = _c(f"{FRAME} {KEEP}", t), _c(KEEP, t_after)
    ex = numbers_with_findings(before, after, [_f("production_word", FRAME)])
    assert ex == {}
    assert "수치 사라짐: 20년" in _pres(before, after, set(ex))


def test_m3_rereview_x5_caption_removed_with_frame_not_excused():
    """X5: 같은 「20년」이 든 캡션을 함께 고쳐 지우면 허용하지 않는다."""
    t = "**표 1.1-1.** 20년 동안의 밭별 물 양\n\n| 밭 | 물(mm) |\n|---|---|\n| 북쪽 | 30 |"
    t_after = "**표 1.1-1.** 밭별 물 양\n\n| 밭 | 물(mm) |\n|---|---|\n| 북쪽 | 30 |"
    before, after = _c(f"{FRAME} {KEEP}", t), _c(KEEP, t_after)
    assert numbers_with_findings(before, after, [_f("production_word", FRAME)]) == {}


def test_m3_rereview_p4_frame_only_excused():
    """P4: 제작 낱말 문장만 지우고 표·캡션은 그대로면 허용한다."""
    before, after = _c(f"{FRAME} {KEEP}"), _c(KEEP)
    assert numbers_with_findings(before, after, [_f("production_word", FRAME)]) == {"20년": "A-01"}


def test_m3_rereview_x6_quote_matching_two_sentences_takes_first_only():
    """X6: quote가 두 문장에 다 맞으면 첫 자리만 지적 문장 — 둘째 사실 문장의 「20년」은 지적 밖이다."""
    q = "20년 흐름을 개관한다"
    s1 = f"이 절은 {q}."
    s2 = f"관측 자료는 {q}고 기록했다."
    before, after = _c(f"{s1} {s2} {KEEP}"), _c(KEEP)
    assert numbers_with_findings(before, after, [_f("production_word", q)]) == {}
