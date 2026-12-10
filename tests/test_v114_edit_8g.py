"""도표 부름 보존 (v1.14 Task 8g). 시험 글은 새로 지은 중립 문장만 쓴다.

편집 전에 본문이 부르던 도표가 편집 뒤 한 번도 불리지 않으면 보존 위반 「도표 부름 사라짐」 — 부름 판정은
qc V6의 `uncalled_captions`를 그대로 쓴다. 위반이면 그 칸을 되돌린다.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import check_preserve

PLUGIN = Path(__file__).resolve().parent.parent
TABLE = "**표 1.1-1.** 밭별 물 양\n\n| 밭 | 물 |\n|---|---|\n| 북쪽 | 30 mm |"
CALL = "표 1.1-1은 두 밭의 물 양을 보인다."
JUDGE = "물을 적게 주어도 수확은 줄지 않았다."


def _c(sec1: str, sec2: str = TABLE) -> dict:
    return {"card_id": "1.1", "title": "밭 시험",
            "sections": {"sec1": {"title": "", "body": sec1}, "sec2": {"title": "", "body": sec2}}}


def _pres(before: dict, after: dict) -> list[str]:
    return check_preserve(before, after, chart_numbers=set(), chapter_text="", summary_restored=False)


def test_v114_8g_call_removed_is_violation():
    out = _pres(_c(f"{CALL} {JUDGE}"), _c(JUDGE))
    assert out == ["도표 부름 사라짐: 표 1.1-1"]


def test_v114_8g_call_moved_to_judgement_passes():
    assert _pres(_c(f"{CALL} {JUDGE}"), _c("물을 적게 주어도 수확은 줄지 않았다(표 1.1-1).")) == []


def test_v114_8g_never_called_figure_ignored():
    assert _pres(_c(JUDGE), _c("물을 적게 주어도 수확은 거의 줄지 않았다.")) == []


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_v114_8g_after_reverts_call_field(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(f"{CALL} {JUDGE}"))
    f = {"id": "A-01", "kind": "figure", "target": "1.1", "quote": CALL, "why": "w", "fix": "지운다",
         "severity": "high"}
    _w(out / "edit" / "handoff_r1.json", {"findings": [f], "dropped": []})
    assert subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", "1",
                           "--backup"], cwd=PLUGIN, capture_output=True).returncode == 0
    _w(out / "cards" / "1.1_card.json", _c(JUDGE))
    p = subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", "1", "--after"],
                       cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    res = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert res["restored"]["1.1"]["scope"] == "fields", p.stdout + p.stderr
    assert res["restored"]["1.1"]["paths"] == ["/sections/sec1/body"]
    assert "도표 부름 사라짐: 표 1.1-1" in res["restored"]["1.1"]["why"]
    card = json.loads((out / "cards" / "1.1_card.json").read_text(encoding="utf-8"))
    assert CALL in card["sections"]["sec1"]["body"]
