"""편집 판정 파일 꼴·훑음·인용 확인 — edit_check --review (v1.14 Task 2)."""
import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.inventory import card_figures, card_summaries
from techdoc_core.edit.preserve import card_text, numbers_in
from techdoc_core.edit.review_file import edit_review_path

PLUGIN = Path(__file__).resolve().parent.parent

BODY2 = ("**표 1.1-1.** 관측 항목과 주기\n\n| 항목 | 주기 |\n|---|---|\n| 수온 | 10분 |\n\n"
         "표 1.1-1에서 보듯 수온을 잰다.\n\n"
         "**표 1.1-2.** 장비 목록\n\n| 장비 | 수 |\n|---|---|\n| 센서 | 12대 |\n")


def _card(body=BODY2, summary=True):
    c = {"card_id": "1.1", "sections": {"sec1": {"title": "개요", "body": body}}}
    if summary:
        c["quick_summary"] = {"one_line": "수온을 10분마다 잰다."}
    return c


def _out(tmp_path, card, review):
    out = tmp_path / "output"
    (out / "cards").mkdir(parents=True)
    (out / "cards" / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    (out / "edit").mkdir()
    (out / "edit" / "edit_review_r1.json").write_text(
        json.dumps(review, ensure_ascii=False), encoding="utf-8")
    return out


def _review(figures=None, summaries=None, findings=None):
    return {"round": 1, "inputs": [{"card_id": "1.1", "sha256": "0" * 8}],
            "figures": figures if figures is not None else [
                {"card_id": "1.1", "figure": "표 1.1-1", "verdict": "판단 있음", "quote": "x"},
                {"card_id": "1.1", "figure": "표 1.1-2", "verdict": "판단 있음", "quote": "x"}],
            "summaries": summaries if summaries is not None else [
                {"card_id": "1.1", "verdict": "조건 보존", "missing": None, "where": None}],
            "terms": [], "findings": findings or []}


def _finding(**kw):
    f = {"id": "E1", "kind": "figure", "target": "1.1", "quote": "수온을 잰다",
         "why": "표 뒤 설명이 값을 옮긴다", "fix": "조건 한 문장으로 줄인다"}
    f.update(kw)
    return f


def _run(out, rnd=1):
    p = subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out),
                        "--round", str(rnd), "--review"],
                       cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def test_path_by_round(tmp_path):
    assert edit_review_path(tmp_path, 2).name == "edit_review_r2.json"
    assert edit_review_path(tmp_path, 2).parent.name == "edit"


def test_schema_rejects_unknown_kind(tmp_path):
    out = _out(tmp_path, _card(), _review(findings=[_finding(kind="style")]))
    code, _ = _run(out)
    assert code == 4


def test_coverage_missing_figure_exit1(tmp_path):
    rv = _review(figures=[{"card_id": "1.1", "figure": "표 1.1-1", "verdict": "판단 있음", "quote": "x"}])
    code, text = _run(_out(tmp_path, _card(), rv))
    assert code == 1
    assert "표 1.1-2" in text and "1.1" in text


def test_coverage_missing_summary_exit1(tmp_path):
    code, text = _run(_out(tmp_path, _card(), _review(summaries=[])))
    assert code == 1 and "핵심요약" in text


def test_coverage_no_figures_passes(tmp_path):
    card = {"card_id": "1.1", "sections": {"sec1": {"title": "개요", "body": "수온을 잰다."}}}
    out = _out(tmp_path, card, _review(figures=[], summaries=[]))
    code, _ = _run(out)
    assert code == 0


def test_quote_found_goes_to_handoff(tmp_path):
    out = _out(tmp_path, _card(), _review(findings=[_finding()]))
    code, _ = _run(out)
    assert code == 0
    h = json.loads((out / "edit" / "handoff_r1.json").read_text(encoding="utf-8"))
    assert [f["id"] for f in h["findings"]] == ["E1"] and h["dropped"] == []


def test_quote_not_found_dropped(tmp_path):
    out = _out(tmp_path, _card(), _review(findings=[_finding(quote="카드에 없는 문장")]))
    code, _ = _run(out)
    assert code == 0
    h = json.loads((out / "edit" / "handoff_r1.json").read_text(encoding="utf-8"))
    assert h["findings"] == [] and h["dropped"][0]["id"] == "E1" and h["dropped"][0]["why"]


def test_fix_with_new_number_dropped(tmp_path):
    out = _out(tmp_path, _card(), _review(findings=[_finding(fix="효율이 42% 오른다고 쓴다")]))
    _run(out)
    h = json.loads((out / "edit" / "handoff_r1.json").read_text(encoding="utf-8"))
    assert h["findings"] == [] and h["dropped"][0]["id"] == "E1"


def test_fix_with_existing_number_kept(tmp_path):
    out = _out(tmp_path, _card(), _review(findings=[_finding(fix="주기 10분을 조건으로 적는다")]))
    _run(out)
    h = json.loads((out / "edit" / "handoff_r1.json").read_text(encoding="utf-8"))
    assert [f["id"] for f in h["findings"]] == ["E1"]


def test_missing_review_file_exit4(tmp_path):
    out = tmp_path / "output"
    (out / "cards").mkdir(parents=True)
    code, _ = _run(out)
    assert code == 4


def test_card_figures_and_summaries():
    c = _card()
    c["figures"] = [{"path": "a.png", "caption": "그림 1.1-1. 흐름"}]
    c["diagrams"] = [{"mermaid": "graph TD", "caption": "그림 1.1-2. 구조"}]
    assert card_figures(c) == ["표 1.1-1", "표 1.1-2", "figures[0]", "diagrams[0]"]
    assert card_summaries(c) == ["1.1"]
    assert card_summaries(_card(summary=False)) == []


def test_numbers_in_normalizes():
    s = numbers_in("예산 1,200 원, 효율 42 %, 3 kg. 표 1.1-2와 제3장, 2.1절은 뺀다.")
    assert {"1200원", "42%", "3kg"} <= s
    assert not any(x in s for x in ("1.1-2", "3장", "제3장", "2.1", "2.1절", "1.1", "2"))


def test_card_text_collects_card_fields():
    c = _card()
    c["figures"] = [{"path": "a.png", "caption": "그림 1.1-1. 흐름도"}]
    t = card_text(c)
    assert "관측 항목과 주기" in t and "수온을 10분마다 잰다" in t and "흐름도" in t


def test_round1_targets_all_cards_not_inputs(tmp_path):
    """inputs에서 카드를 빼도 1회차 훑음은 그 카드의 도표 판정을 요구한다."""
    out = _out(tmp_path, _card(), _review(figures=[], summaries=[]))
    rv = json.loads((out / "edit" / "edit_review_r1.json").read_text(encoding="utf-8"))
    rv["inputs"] = []
    (out / "edit" / "edit_review_r1.json").write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
    code, text = _run(out)
    assert code == 1 and "표 1.1-1" in text


def test_round2_targets_only_previous_handoff_cards(tmp_path):
    out = _out(tmp_path, _card(), _review(figures=[], summaries=[]))
    (out / "edit" / "edit_review_r2.json").write_text(
        json.dumps(_review(figures=[], summaries=[]) | {"round": 2}, ensure_ascii=False), encoding="utf-8")
    (out / "edit" / "handoff_r1.json").write_text(
        json.dumps({"findings": [], "dropped": []}), encoding="utf-8")
    code, _ = _run(out, 2)
    assert code == 0
    (out / "edit" / "handoff_r1.json").write_text(
        json.dumps({"findings": [_finding()], "dropped": []}, ensure_ascii=False), encoding="utf-8")
    code, _ = _run(out, 2)
    assert code == 1


def test_inputs_unknown_card_exit4(tmp_path):
    rv = _review()
    rv["inputs"].append({"card_id": "9.9", "sha256": "0"})
    code, _ = _run(_out(tmp_path, _card(), rv))
    assert code == 4
