"""3차 측정이 드러낸 편집 검토 결함 고침 (v1.14 Task 8d). 시험 글은 새로 지은 중립 문장만 쓴다.

- A 여러 낱말 표준은 용어 대장(기획서 8절 용어표 — V93과 같은 정본)을 따른다 · 대장 용어 건수 줄면 알림 ·
  절 제목 틀에만 나온 꼴은 띄어쓰기 묶음에서 뺀다
- B term 고침 판정 — 첫 자리 앞에 풀이가 생겼으면 고침, 뒤 회차 「풀림」 판정은 검토자 해소
- C 늦은 풀이 후보(`source: late_gloss`) · 「사전 지식 안」 why 빈 판정 알림
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.candidates import term_candidates, term_glossed_at_first, variant_candidates

PLUGIN = Path(__file__).resolve().parent.parent
PLAN_FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"   # 8절: 의미 검색 | … | 시맨틱 서치, 벡터 검색


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _r(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def _c(secs: dict, cid="1.1", titles: dict | None = None) -> dict:
    return {"card_id": cid, "title": "검색 안내",
            "sections": {k: {"title": (titles or {}).get(k, ""), "body": v} for k, v in secs.items()}}


def _out(tmp_path, cards: dict, plan=True):
    out = tmp_path / "proj" / "output"
    for cid, c in cards.items():
        _w(out / "cards" / f"{cid}_card.json", c)
    if plan:
        (out / "plan").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PLAN_FIXTURE, out / "plan" / "기획서.md")
    return out


def _f(fid, quote, kind="variant", target="1.1", fix="f"):
    return {"id": fid, "kind": kind, "target": target, "quote": quote, "why": "w", "fix": fix, "severity": "high"}


def _review(out, variants=(), findings=(), terms=(), n=1):
    _w(out / "edit" / f"edit_review_r{n}.json",
       {"round": n, "inputs": [], "figures": [], "summaries": [], "terms": list(terms),
        "variants": list(variants), "figure_sentences": [], "findings": list(findings)})


BODY = "의미 검색은 뜻이 비슷한 문서를 찾는다. 뜻 검색을 쓰면 질문을 바꿔도 찾는다."


# ---------------------------------------------------------------- A1 표준은 대장 용어

def test_v114_8d_variant_standard_must_be_ledger_term(tmp_path):
    out = _out(tmp_path, {"1.1": _c({"sec1": BODY})})
    _review(out, variants=[{"group": ["의미 검색", "뜻 검색"], "verdict": "같은 개념", "standard": "뜻 검색"}],
            findings=[_f("W-01", "의미 검색은 뜻이 비슷한 문서를 찾는다.")])
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "용어 대장" in p.stdout and "의미 검색" in p.stdout


def test_v114_8d_variant_standard_ledger_term_passes(tmp_path):
    out = _out(tmp_path, {"1.1": _c({"sec1": BODY})})
    _review(out, variants=[{"group": ["의미 검색", "뜻 검색"], "verdict": "같은 개념", "standard": "의미 검색"}],
            findings=[_f("W-01", "뜻 검색을 쓰면 질문을 바꿔도 찾는다.")])
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr


def test_v114_8d_variant_standard_rejected_word_refused(tmp_path):
    body = "시맨틱 서치는 뜻으로 찾는다. 뜻 찾기는 빠르다."
    out = _out(tmp_path, {"1.1": _c({"sec1": body})})
    _review(out, variants=[{"group": ["시맨틱 서치", "뜻 찾기"], "verdict": "같은 개념", "standard": "시맨틱 서치"}],
            findings=[_f("W-01", "뜻 찾기는 빠르다.")])
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 1 and "버린" in p.stdout, p.stdout + p.stderr


def test_v114_8d_variant_without_plan_old_flow(tmp_path):
    out = _out(tmp_path, {"1.1": _c({"sec1": BODY})}, plan=False)
    _review(out, variants=[{"group": ["의미 검색", "뜻 검색"], "verdict": "같은 개념", "standard": "뜻 검색"}],
            findings=[_f("W-01", "의미 검색은 뜻이 비슷한 문서를 찾는다.")])
    assert _cli(out, "--round", "1", "--review").returncode == 0


# ---------------------------------------------------------------- A2 대장 용어 건수 줄면 알림

def test_v114_8d_after_warns_ledger_term_drop(tmp_path):
    card = _c({"sec1": BODY})
    out = _out(tmp_path, {"1.1": card})
    _w(out / "edit" / "handoff_r1.json",
       {"findings": [_f("A-01", "의미 검색은 뜻이 비슷한 문서를 찾는다.")], "dropped": []})
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    card["sections"]["sec1"]["body"] = "뜻 검색은 뜻이 비슷한 문서를 찾는다. 뜻 검색을 쓰면 질문을 바꿔도 찾는다."
    _w(out / "cards" / "1.1_card.json", card)
    p = _cli(out, "--round", "1", "--after")
    assert "[알림]" in p.stdout and "의미 검색" in p.stdout, p.stdout + p.stderr


# ---------------------------------------------------------------- A3 틀 제목에만 나온 꼴

def test_v114_8d_spacing_variant_only_in_section_title_dropped():
    c = _c({"sec1": "자동 관수 장치는 값이 싸다."}, titles={"sec1": "자동관수 방법"})
    assert not any({"자동관수", "자동 관수"} <= set(g["group"]) for g in variant_candidates({"1.1": c}))
    c2 = _c({"sec1": "자동 관수 장치는 값이 싸다. 자동관수를 쓴다."}, titles={"sec1": "자동관수 방법"})
    assert any({"자동관수", "자동 관수"} <= set(g["group"]) for g in variant_candidates({"1.1": c2}))


# ---------------------------------------------------------------- B term 첫 자리 앞 풀이

TABLE = "**표 1.1-1.** 지점별 값\n\n| 지점 | 위조점 |\n|---|---|\n| 북쪽 밭 | 12 |\n"


def test_v114_8d_glossed_definition_sentence_shared():
    c = _c({"sec1": "위조점은 식물이 시들기 시작하는 물기 상태이다.\n\n" + TABLE})
    assert term_glossed_at_first(c, "위조점") is True
    assert term_glossed_at_first(_c({"sec1": TABLE + "\n위조점은 식물이 시드는 상태이다."}), "위조점") is False


def _term_round(tmp_path, new_body):
    card = _c({"sec1": TABLE})
    out = _out(tmp_path, {"1.1": card}, plan=False)
    f = _f("A-01", "위조점", kind="term", fix="표 앞에서 위조점을 푼다.")
    _review(out, terms=[{"card_id": "1.1", "term": "위조점", "verdict": "늦은 풀이"}], findings=[f])
    _w(out / "edit" / "handoff_r1.json", {"findings": [f], "dropped": []})
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    card["sections"]["sec1"]["body"] = new_body
    _w(out / "cards" / "1.1_card.json", card)
    _cli(out, "--round", "1", "--after")
    return out, _r(out / "edit" / "edit_result_r1.json")


def test_v114_8d_term_gloss_before_first_is_fixed(tmp_path):
    _out_dir, res = _term_round(tmp_path, "위조점은 식물이 시들기 시작하는 물기 상태를 말한다.\n\n" + TABLE)
    assert res["fixed"] == ["A-01"], res


def test_v114_8d_term_no_gloss_still_remaining(tmp_path):
    _out_dir, res = _term_round(tmp_path, "물은 아침에 준다.\n\n" + TABLE)
    assert res["remaining"] == ["A-01"], res


def test_v114_8d_report_reviewer_resolved(tmp_path):
    out = _out(tmp_path, {"1.1": _c({"sec1": TABLE})}, plan=False)
    f = _f("A-01", "위조점", kind="term")
    _review(out, terms=[{"card_id": "1.1", "term": "위조점", "verdict": "늦은 풀이"}], findings=[f])
    _w(out / "edit" / "handoff_r1.json", {"findings": [f], "dropped": []})
    _w(out / "edit" / "edit_result_r1.json", {"fixed": [], "kept": {}, "retry": [], "remaining": ["A-01"],
                                              "restored": {}, "unverified": {}, "carry": []})
    _review(out, n=2, terms=[{"card_id": "1.1", "term": "위조점", "verdict": "풀림"}])
    _w(out / "edit" / "handoff_r2.json", {"findings": [], "dropped": []})
    _w(out / "edit" / "edit_result_r2.json", {"fixed": [], "kept": {}, "retry": [], "remaining": [],
                                              "restored": {}, "unverified": {}, "carry": []})
    p = _cli(out, "--report")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "r1 남음 A-01" not in p.stdout
    assert "검토자 해소" in p.stdout and "A-01" in p.stdout


# ---------------------------------------------------------------- C 늦은 풀이 후보·사전 지식 근거

def _t(card):
    return {t["term"]: t for t in term_candidates("1.1", card)}


def test_v114_8d_late_gloss_definition_candidate():
    t = _t(_c({"sec1": "토성이 고우면 물이 오래 머문다. 토성은 흙 알갱이의 굵기 짜임을 말한다."}))
    assert t["토성"]["source"] == "late_gloss" and t["토성"]["glossed_at_first"] is False


def test_v114_8d_late_gloss_paren_candidate():
    t = _t(_c({"sec1": "관비를 늘린다. 관비(물에 비료를 섞어 주는 방법)는 일손을 던다."}))
    assert t["관비"]["source"] == "late_gloss" and t["관비"]["glossed_at_first"] is False


def test_v114_8d_definition_first_not_late():
    t = _t(_c({"sec1": "토성은 흙 알갱이의 굵기 짜임을 말한다. 토성이 고우면 물이 오래 머문다."}))
    assert t.get("토성", {}).get("source") != "late_gloss"


def test_v114_8d_review_notes_prior_knowledge_without_why(tmp_path):
    out = _out(tmp_path, {"1.1": _c({"sec1": BODY})}, plan=False)
    _review(out, terms=[{"card_id": "1.1", "term": "kPa", "verdict": "사전 지식 안", "why": ""},
                        {"card_id": "1.1", "term": "psi", "verdict": "사전 지식 안", "why": "기획서 2절: 관개 실무자"}])
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "[참고]" in p.stdout and "사전 지식 안" in p.stdout and "1건" in p.stdout
