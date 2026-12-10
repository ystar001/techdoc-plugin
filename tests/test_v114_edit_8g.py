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


def _after_one(tmp_path, before: dict, after: dict, quote: str) -> dict:
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", before)
    f = {"id": "A-01", "kind": "figure", "target": "1.1", "quote": quote, "why": "w", "fix": "지운다",
         "severity": "high"}
    _w(out / "edit" / "handoff_r1.json", {"findings": [f], "dropped": []})
    subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", "1", "--backup"],
                   cwd=PLUGIN, capture_output=True, check=True)
    _w(out / "cards" / "1.1_card.json", after)
    subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), "--round", "1", "--after"],
                   cwd=PLUGIN, capture_output=True)
    return json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))["restored"]["1.1"]


def test_v114_8g_review_single_char_numbers_revert_field_only(tmp_path):
    """리뷰 1: 한 글자 번호 「표 3」·「그림 A」 부름도 V6 꼴로 잡아 그 칸만 되돌린다."""
    tab3 = "**표 3.** 밭별 물 양\n\n| 밭 | 물 |\n|---|---|\n| 북쪽 | 30 mm |"
    figa = "**그림 A.** 밭 배치\n\n![배치](a.png)"
    for cap, call, name in ((tab3, "표 3은 두 밭의 물 양을 보인다.", "표 3"),
                            (figa, "그림 A는 밭 배치를 보인다.", "그림 A")):
        before = {"card_id": "1.1", "title": "t", "sections": {
            "sec1": {"title": "", "body": f"{call} {JUDGE}"}, "sec2": {"title": "", "body": cap},
            "sec3": {"title": "", "body": "남쪽 밭은 그늘이 졌다."}}}
        after = json.loads(json.dumps(before, ensure_ascii=False))
        after["sections"]["sec1"]["body"] = JUDGE
        after["sections"]["sec3"]["body"] = "남쪽 밭은 그늘이 많이 졌다."
        r = _after_one(tmp_path / name.replace(" ", ""), before, after, call)
        assert r["scope"] == "fields" and r["paths"] == ["/sections/sec1/body"], r
        assert f"도표 부름 사라짐: {name}" in r["why"]


def test_v114_8g_review_new_caption_not_counted():
    """리뷰 3: 편집 뒤 새로 생긴 캡션은 「부름 사라짐」으로 보지 않는다(편집 전 캡션만)."""
    before = _c(JUDGE, "")
    after = _c(JUDGE, TABLE)
    assert "도표 부름 사라짐: 표 1.1-1" not in _pres(before, after)
