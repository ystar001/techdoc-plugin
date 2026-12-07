"""v1.13 Task 4(q4 축소, E35 ③) — 검토자가 절마다 세 물음을 판정하고 관점별로 지적하며 새 사실은 더하지 않는다.

검토 JSON 꼴(기존 칸 유지, 칸 추가): `sections: [{target, perspective, questions: [{id, answer, where, why}],
issues: [...]}]`. `review_rules --check-review <검토 JSON> --doc <out>`이 절마다 세 물음 셋이 다 있는지,
「부분」·「아니오」에 `where`가 있는지, `adds_fact` 규칙(QD-107·K-02 — 기존)을 본다. 어기면 종료 1과 줄마다 까닭.
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

from scripts import review_rules
from techdoc_core.rules import review_facts as rf

PLUGIN = Path(__file__).resolve().parents[1]
PROMPTS = PLUGIN / "prompts"


def _keyref(tmp_path: Path) -> Path:
    out = tmp_path / "out"
    (out / "KeyRef").mkdir(parents=True, exist_ok=True)
    (out / "KeyRef" / "REF-023.md").write_text(
        "---\nid: REF-023\ntitle: 시험 자료\nexcerpt: '처리 지연은 12 ms였다.'\n---\n\n본문\n", encoding="utf-8")
    return out


def _q(qid: str, answer: str = "예", where: str = "", why: str = "근거가 절 안에 있다") -> dict:
    return {"id": qid, "answer": answer, "where": where, "why": why}


def _section(questions: list[dict] | None = None, issues: list[dict] | None = None, **kw) -> dict:
    qs = questions if questions is not None else [_q("Q-S1"), _q("Q-E1"), _q("Q-A1")]
    return {"target": "1.1|sec1", "perspective": "분야", "questions": qs, "issues": issues or [], **kw}


def _review(*sections: dict) -> dict:
    return {"schema_version": "0.1.0", "domain": "tech", "card_reviews": [], "sections": list(sections)}


def _check(tmp_path: Path, review: dict) -> tuple[int, str]:
    out = _keyref(tmp_path)
    path = out / "domain_review.json"
    path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = review_rules.main(["--check-review", str(path), "--doc", str(out)])
    return code, buf.getvalue()


def test_q4_review_json_requires_three_questions_per_section(tmp_path):
    """한 절에 세 물음 가운데 하나가 빠지면 종료 1 — 빠진 물음 id를 줄에 적는다."""
    code, text = _check(tmp_path, _review(_section()))
    assert code == 0, text
    code, text = _check(tmp_path, _review(_section([_q("Q-S1"), _q("Q-A1")])))
    assert code == 1
    assert "Q-E1" in text and "1.1|sec1" in text
    # 절 판정이 아예 없는 옛 검토 JSON도 막는다 — 절마다 판정이 이 단계의 산출이다
    code, text = _check(tmp_path, {"card_reviews": []})
    assert code == 1 and "sections" in text


def test_q4_partial_answer_needs_where(tmp_path):
    """「부분」·「아니오」 답에는 where(원고 위치)가 있어야 한다. 답 값은 예·부분·아니오 셋."""
    qs = [_q("Q-S1"), _q("Q-E1", "부분"), _q("Q-A1")]
    code, text = _check(tmp_path, _review(_section(qs)))
    assert code == 1 and "Q-E1" in text and "where" in text
    qs = [_q("Q-S1"), _q("Q-E1", "부분", where="1.1|sec1 둘째 문단"), _q("Q-A1", "아니오", where="표 1-1 앞")]
    assert _check(tmp_path, _review(_section(qs)))[0] == 0
    code, text = _check(tmp_path, _review(_section([_q("Q-S1", "그럭저럭"), _q("Q-E1"), _q("Q-A1")])))
    assert code == 1 and "그럭저럭" in text


def test_q4_new_fact_without_locator_rejected(tmp_path):
    """기존 규칙 회귀 — 절 지적에 adds_fact가 있으면 checked·locator가 있어야 한다(QD-107)."""
    fact = {"severity": "high", "problem": "지연 값 없음", "suggestion": "처리 지연 12 ms를 더한다 [REF-023].",
            "adds_fact": True, "checked": "원문", "locator": "REF-023 4절 표 2"}
    assert _check(tmp_path, _review(_section(issues=[fact])))[0] == 0
    code, text = _check(tmp_path, _review(_section(issues=[{**fact, "locator": ""}])))
    assert code == 1 and "locator" in text
    # 라이브러리 쪽도 절 지적을 본다
    out = _keyref(tmp_path / "lib")
    probs = rf.check_review(_review(_section(issues=[{**fact, "locator": ""}])), doc=out)
    assert probs and "locator" in probs[0].message


def test_q4_perspective_must_be_known(tmp_path):
    """관점은 일곱(분야·현장·정책·문장·디자인·일관성·독자) 가운데 하나 — 없거나 모르는 이름이면 막는다."""
    assert rf.REVIEW_PERSPECTIVES == ("분야", "현장", "정책", "문장", "디자인", "일관성", "독자")
    assert _check(tmp_path, _review(_section(perspective="독자")))[0] == 0
    code, text = _check(tmp_path, _review(_section(perspective="미학")))
    assert code == 1 and "미학" in text


def test_q4_reader_perspective_single_source():
    """리뷰 Minor 1 — 「독자」·reader로 부를 수 있고, 관점 일곱은 bundles.review 한 정본에서 파생한다."""
    from techdoc_core.bundles.review import PERSPECTIVES, resolve_perspective

    assert resolve_perspective("독자") == resolve_perspective("reader")
    assert rf.REVIEW_PERSPECTIVES[:-1] == tuple(PERSPECTIVES.values())


def test_q4_check_review_reports_unjudged_sections(tmp_path):
    """리뷰 Minor 3 — 원고(cards/)의 절 가운데 판정이 실리지 않은 절 수를 정보 줄로 낸다(막지 않음)."""
    out = _keyref(tmp_path)
    (out / "cards").mkdir()
    (out / "cards" / "1.1_card.json").write_text(json.dumps(
        {"sections": {"sec1": {"body": "가"}, "sec2": {"body": "나"}}}), encoding="utf-8")
    code, text = _check(tmp_path, _review(_section()))
    assert code == 0 and "[정보]" in text and "1.1|sec2" in text


def test_q4_reviewer_prompt_has_questions_and_perspectives():
    """검토 지시문·에이전트에 세 물음·관점 일곱·새 사실 금지 문구가 있다."""
    files = [PLUGIN / "agents" / "techdoc-reviewer.md", PROMPTS / "briefs" / "review.md",
             *(PROMPTS / f"review_{d}.md" for d in ("tech", "market", "policy", "consistency"))]
    for path in files:
        text = path.read_text(encoding="utf-8")
        for qid in ("Q-S1", "Q-E1", "Q-A1"):
            assert qid in text, (path.name, qid)
        assert rf.NO_NEW_FACT_SENTENCE in text, path.name
        assert "--check-review" in text or path.name.startswith("review_"), path.name
    for path in (PLUGIN / "agents" / "techdoc-reviewer.md", PROMPTS / "briefs" / "review.md"):
        text = path.read_text(encoding="utf-8")
        assert "·".join(rf.REVIEW_PERSPECTIVES) in text, path.name
        assert "부를 때 고른 관점만" in text, path.name
    cmd = (PLUGIN / "commands" / "techdoc-review.md").read_text(encoding="utf-8")
    assert "--check-review" in cmd
