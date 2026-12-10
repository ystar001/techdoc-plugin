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
