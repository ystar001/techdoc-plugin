"""지운 문장의 근거를 옮겨 붙이지 않기 · 근거 새로 붙음 알림 (v1.14 Task 8f). 시험 글은 새로 지은 중립 문장만.

`--after`는 편집 전에 그 REF가 없던 문장에 편집 뒤 그 REF가 붙으면 `[알림] 근거 새로 붙음`을 낸다(막지 않음).
같은 문장을 다듬은 것과 REF가 사라지기만 한 것은 이 알림이 아니다.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import refs_newly_attached

PLUGIN = Path(__file__).resolve().parent.parent
VALUE = "표의 두 밭은 물을 30 mm씩 받았다 [REF-001]."
JUDGE = "물을 적게 주어도 수확이 줄지 않는다는 뜻이다."
BEFORE = f"{VALUE} {JUDGE}"


def _c(body: str) -> dict:
    return {"card_id": "1.1", "title": "밭 시험", "sections": {"sec1": {"title": "", "body": body}}}


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def test_v114_8f_ref_moved_to_judgement_sentence():
    after = "표의 두 밭은 30 mm씩 받았다. 물을 적게 주어도 수확이 줄지 않는다는 뜻이다 [REF-001]."
    hits = refs_newly_attached(_c(BEFORE), _c(after))
    assert [r for r, _s in hits] == ["REF-001"]
    assert hits[0][1].startswith("물을 적게 주어도")


def test_v114_8f_polished_same_sentence_no_note():
    after = f"표에서 두 밭은 모두 물을 30 mm씩 받았다 [REF-001]. {JUDGE}"
    assert refs_newly_attached(_c(BEFORE), _c(after)) == []


def test_v114_8f_ref_only_removed_no_note():
    assert refs_newly_attached(_c(BEFORE), _c(JUDGE)) == []


def test_v114_8f_after_prints_note_and_report_counts(tmp_path):
    out = tmp_path / "out"
    _w(out / "cards" / "1.1_card.json", _c(BEFORE))
    f = {"id": "A-01", "kind": "figure", "target": "1.1", "quote": VALUE, "why": "w", "fix": "지운다",
         "severity": "high"}
    _w(out / "edit" / "handoff_r1.json", {"findings": [f], "dropped": []})
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    _w(out / "cards" / "1.1_card.json", _c(f"{JUDGE[:-1]} [REF-001]. 표의 두 밭은 30 mm씩 받았다."))
    p = _cli(out, "--round", "1", "--after")
    assert "[알림] 근거 새로 붙음: 1.1 REF-001 — 물을 적게 주어도" in p.stdout, p.stdout + p.stderr
    r = _cli(out, "--report")
    assert "근거 새로 붙음 1건" in r.stdout, r.stdout


def test_v114_8f_ref_moved_to_caption_no_note():
    card = _c(f"{VALUE} {JUDGE}\n\n**표 1.1-1.** 밭별 물 양\n\n| 밭 | 물 |\n|---|---|\n| 북쪽 | 30 mm |")
    after = _c(f"{JUDGE}\n\n**표 1.1-1.** 밭별 물 양 [REF-001]\n\n| 밭 | 물 |\n|---|---|\n| 북쪽 | 30 mm |")
    assert refs_newly_attached(card, after) == []
    after_cell = _c(f"{JUDGE}\n\n**표 1.1-1.** 밭별 물 양\n\n| 밭 | 물 |\n|---|---|\n| 북쪽 | 30 mm [REF-001] |")
    assert [r for r, _s in refs_newly_attached(card, after_cell)] == ["REF-001"]
