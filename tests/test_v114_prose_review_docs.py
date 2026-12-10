"""v1.14 Task 4 — 편집 검토 지시문(review_prose.md)과 검토·작성 명령의 갈래.

설계 `docs/superpowers/specs/2026-12-09-v1.14-edit-review-design.md` 4.1~4.4. 지시문·명령 문서의 글을 본다 —
편집 판정 꼴(`EditReview`)과 맞는 산출 예시, 다섯 결함, 분량 지시 없음, `--domain prose` 갈래가 세 물음·관점 규칙을
부르지 않고 `edit_check --review`·`--after`를 부르는지, 작성 명령이 독자 용어 목록을 만드는지.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from techdoc_core.bundles.review import (
    EDIT_PERSPECTIVE,
    EDIT_REVIEW_PROMPT,
    PERSPECTIVE_PROMPTS,
    group_review_rules,
    unassigned_perspectives,
)
from techdoc_core.edit import READER_TERMS_FILE
from techdoc_core.edit.review_file import EDIT_KINDS, FIGURE_VERDICTS, SUMMARY_VERDICTS, EditReview

PLUGIN = Path(__file__).resolve().parent.parent
PROMPT = PLUGIN / "prompts" / "review_prose.md"
REVIEW_CMD = PLUGIN / "commands" / "techdoc-review.md"
WRITE_CMD = PLUGIN / "commands" / "techdoc-write.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _prose_branch(text: str) -> str:
    """검토 명령의 편집 검토 갈래 절(`## 편집 검토 갈래` ~ 다음 `## ` 머리)."""
    m = re.search(r"^## 편집 검토 갈래.*?(?=^## |\Z)", text, re.S | re.M)
    assert m, "검토 명령에 「## 편집 검토 갈래」 절 없음"
    return m.group(0)


def test_edit_perspective_constants():
    assert EDIT_PERSPECTIVE == "prose"
    assert EDIT_REVIEW_PROMPT == "review_prose.md"
    assert (PLUGIN / "prompts" / EDIT_REVIEW_PROMPT).is_file()


def test_prose_prompt_has_five_kinds():
    t = _read(PROMPT)
    for k in EDIT_KINDS:
        assert k in t, k
    for v in (*FIGURE_VERDICTS, *SUMMARY_VERDICTS):
        assert v in t, v


def test_prose_prompt_output_example_matches_model():
    """지시문의 산출 예시(JSON)는 편집 판정 꼴 그대로 읽혀야 한다."""
    t = _read(PROMPT)
    blocks = [b for b in re.findall(r"```json\n(.*?)```", t, re.S) if '"findings"' in b]
    assert blocks, "산출 예시 JSON 없음"
    review = EditReview.model_validate(json.loads(blocks[0]))
    assert {f.kind for f in review.findings} == set(EDIT_KINDS)
    assert review.figures and review.summaries and review.terms and review.inputs


def test_prose_prompt_rules():
    t = _read(PROMPT)
    # 제작 낱말은 부류 물음으로
    assert "독자가 이 문서를 만든 과정이나 파일 구조를 알아야 뜻이 통하는 말인가" in t
    # 도표 기준 그대로·설명 없는 도표는 결함 아님
    assert "QF-007" in t and "QF-008" in t
    assert "설명 없음" in t and "결함이 아니다" in t
    # 장은 제목으로, 제목·표 번호는 세지 않음
    assert "C1.1" in t and "제목" in t
    # 모든 도표·핵심요약 판정, 웹 검색 금지, 전체 낱말 검토자 모드
    assert "모든 도표" in t and "모든 핵심요약" in t
    assert "웹" in t and "검색하지 않는다" in t
    assert "전체 낱말 검토" in t
    # 세 물음은 이 관점에서 판정하지 않는다
    assert "세 물음" in t


def test_prose_prompt_no_length_targets():
    t = _read(PROMPT)
    for bad in ("자 이상", "자 이내", "분량"):
        assert bad not in t, bad


def test_review_cmd_prose_branch_calls_edit_check():
    t = _read(REVIEW_CMD)
    head = t.split("---", 2)[1]
    hint = next(ln for ln in head.splitlines() if ln.startswith("argument-hint"))
    assert "prose" in hint
    branch = _prose_branch(t)
    assert "python -m scripts.edit_check --doc" in branch
    assert "--review" in branch and "--after" in branch
    assert "kept_r" in branch and "handoff_r" in branch
    # 백업·남은 지적 보고는 스크립트로(리뷰 I1·I2) — 인라인 백업·보고 python 없음
    assert "--backup" in branch and "--report" in branch
    assert "shutil" not in branch and "edit_result_r*.json" not in branch
    assert "백업을 만들지 않는다" in branch
    assert "review_prose.md" in branch
    assert "compile_brief --run" in branch and "--perspective prose" in branch
    # 세 물음·관점 규칙을 부르지 않는다(설계 4.2)
    assert "--check-review" not in branch
    assert "review_rules --perspective" not in branch
    for line in branch.splitlines():
        if line.startswith("python -m scripts."):
            assert line.startswith(("python -m scripts.edit_check", "python -m scripts.compile_brief",
                                    "python -m scripts.plan_gate")), line


def test_write_cmd_builds_reader_terms():
    t = _read(WRITE_CMD)
    assert READER_TERMS_FILE in t
    assert "plan|keyref|general" in t
    # 기획서는 바꾸지 않는다
    assert "기획서는 바꾸지 않는다" in t


def test_section_revise_has_edit_rules():
    t = _read(PLUGIN / "prompts" / "section_revise.md")
    assert "kept" in t and "finding_id" in t
    assert "새 사실" in t and "캡션" in t


def test_reviewer_agent_mentions_edit_mode():
    t = _read(PLUGIN / "agents" / "techdoc-reviewer.md")
    assert "review_prose.md" in t and "edit_review_r" in t


def test_prose_rules_still_unassigned():
    """사람 검토 규칙 6건(문장 관점)은 편집 검토에 맡기지 않고 「검토 관점 없음」으로 남는다(설계 4.2)."""
    from techdoc_core.bundles.loader import core_bundle_dir, load_rule_specs

    assert PERSPECTIVE_PROMPTS["prose"] == ()
    un = unassigned_perspectives(group_review_rules(load_rule_specs([("core", core_bundle_dir())])))
    assert un.get("prose")


def test_check_prompts_passes():
    out = subprocess.run([sys.executable, "-m", "scripts.check_prompts"], cwd=PLUGIN,
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stdout + out.stderr


def test_writer_edit_no_backup_everywhere():
    """편집 고침에서는 writer가 백업을 만들지 않는다 — 명령이 회차 백업을 미리 만든다(리뷰 I1)."""
    for p in (PLUGIN / "agents" / "techdoc-writer.md", PLUGIN / "prompts" / "section_revise.md"):
        assert "편집 고침에서는 백업을 만들지 않는다" in _read(p), p.name
    out_sec = _read(PLUGIN / "prompts" / "section_revise.md").split("## 출력 형식", 1)[1]
    assert "편집 고침에서는 백업을 만들지 않는다" in out_sec


def test_variant_fix_scope_whole_card():
    """variant만 고침 범위가 그 카드 안 이형 낱말 전부(리뷰 I3)."""
    for p in (PROMPT, PLUGIN / "prompts" / "section_revise.md"):
        assert "이형 낱말이 나오는 곳 전부" in _read(p), p.name


def test_write_cmd_reader_terms_check_requires_file():
    t = _read(WRITE_CMD)
    assert "is_file()" in t and "독자 용어 목록 없음" in t


# ---------------------------------------------------------------- v1.14 Task 8b — 측정 결함 문구

def _t(rel):
    return (PLUGIN / rel).read_text(encoding="utf-8")


def _branch_8b():
    m = re.search(r"^## 편집 검토 갈래.*?(?=^## |\Z)", _t("commands/techdoc-review.md"), re.S | re.M)
    assert m
    return m.group(0)


def test_cmd_writer_call_terms_and_end_criteria():
    b = _branch_8b()
    w = b.split("[writer-edit]", 1)[1].split("```", 1)[0]
    assert "독자 용어 목록: $OUTPUT_DIR/edit/reader_terms.json (없으면 「없음」)" in w
    assert "prose 갈래는 독자 용어 목록을 만들지 않는다" in b and "/techdoc-write" in b      # 8
    assert "briefs/write.md" in b and "끝 기준" in b                                        # 9
    assert "넘겨받은 지적의 문장만 고침" in b


def test_cmd_rounds_remaining_carry():
    b = _branch_8b()
    assert "지적 자리의 문장이 그대로이고 kept도 아님" in b                                 # 5
    assert "회차와 무관" in b
    assert "carry" in b and "edit_result_r<N-1>.json" in b                                 # 6
    assert "edit_review_r1.json" in b and "untouched" in b                                 # 7
    assert "지우기만" in b                                                                  # 4 한계
    assert '"scope"' in b or "scope" in b                                                  # 3


def test_cmd_gate_and_output_dir():
    t = _t("commands/techdoc-review.md")
    b = _branch_8b()
    assert "0단계 기획 게이트" in b                                                         # 13
    assert "`$OUTPUT_DIR` = `--input`" in t
    assert "PYTHONUTF8=1 python -" in b                                                    # 14


def test_reviewer_agent_input_has_edit_output():
    t = _t("agents/techdoc-reviewer.md")
    args = t.split("## 입력 인자", 1)[1].split("###", 1)[0]
    assert "edit/edit_review_r<N>.json" in args                                            # 11


def test_review_prose_ambiguities():
    t = _t("prompts/review_prose.md")
    assert "다섯 결함 밖의 지적은 내지 않는다" in t                                          # 12
    assert "그림 Cx-y" in t
    assert "도표를 가리키지 않아도" in t
    assert "가리킬 것이 없으면" in t
    assert "읽는 차례" in t and "핵심요약이 본문보다 앞" in t
    assert "카드 제목·절 제목" in t
    assert "이번 자료" in t and "이번에 연" in t and "이번 기에" in t
    assert "1회차와 달리 보는 까닭" in t                                                    # 7
    assert "carry" in t and "다시 판정" in t                                                # 6


# ---------------------------------------------------------------- v1.14 Task 8c — 후보 판정·판정 기준 문구

def _term_sec(t: str) -> str:
    return t.split("### 2. 독자가 모를 용어", 1)[1].split("### 3.", 1)[0]


def test_8c_e1_term_rules():
    from techdoc_core.edit.review_file import TERM_VERDICTS

    sec = _term_sec(_t("prompts/review_prose.md"))
    assert "단위 기호·통계 기호·면적 단위도 용어다" in sec
    assert "표 칸·표 머리에 처음 나온 말은 표 바로 앞 문장이나 캡션에서 풀어야 한다" in sec
    assert "표 뒤 본문" in sec and "늦은 풀이" in sec
    assert "제도·사업 종류 이름" in sec
    assert "「사전 지식 안」으로 넘기지 않는다" in sec
    assert "풀이에 원고에 없는 수치를 넣지 않는다" in sec and "말로 푼다" in sec
    assert "candidates_r<N>.json" in sec and "terms[]" in sec
    assert "한글 전문어" in sec
    for v in TERM_VERDICTS:
        assert v in sec, v


def test_8c_e2_variant_rules():
    from techdoc_core.edit.review_file import VARIANT_VERDICTS

    t = _t("prompts/review_prose.md")
    sec = t.split("### 4. 한 개념을 여러 낱말로 부름", 1)[1].split("### 5.", 1)[0]
    assert "중심 개념" in sec and "variants[]" in sec and "카드를 건너는 변이" in sec
    for v in VARIANT_VERDICTS:
        assert v in sec, v


def test_8c_e3_word_reviewer_always():
    b = _branch_8b()
    assert "묶음 수와 상관없이 늘" in b and "variant" in b
    t = _t("prompts/review_prose.md")
    modes = t.split("## 두 모드", 1)[1].split("## 지적 쓰는 법", 1)[0]
    assert "묶음 수와 상관없이 늘" in modes
    assert "묶음 검토자는 `variant`를 내지 않는다" in modes


def test_8c_e4_figure_examples_and_sentences():
    t = _t("prompts/review_prose.md")
    sec = t.split("### 1. 도표 설명이 도표를 글로 옮김", 1)[1].split("### 2.", 1)[0]
    for w in ("경향 읽기", "읽는 법 안내", "행 짜임 소개", "자리마다", "값 읽기 절만", "figure_sentences[]",
              "figure_overlaps"):
        assert w in sec, w


def test_8c_e5_summary_conditions():
    t = _t("prompts/review_prose.md")
    sec = t.split("### 5. 핵심요약에서 조건이 빠짐", 1)[1].split("## 두 모드", 1)[0]
    assert "출처 종류" in sec and "보도자료" in sec and "나라" in sec


def test_8c_e6_round2_scope_and_backup_path():
    t = _t("prompts/review_prose.md")
    assert "1회차에 고친 모든 자리" in t and "handoff_r1.json" in t
    b = _branch_8b()
    call = b.split("[reviewer-prose-A]", 1)[1].split("```", 1)[0]
    assert "_card_pre_edit_r<N-1>.json" in call


def test_8c_e7_candidates_step_and_call():
    b = _branch_8b()
    assert 'python -m scripts.edit_check --doc "$OUTPUT_DIR" --round "$N" --candidates' in b
    assert b.index("--candidates") < b.index("[reviewer-prose-A]")
    call = b.split("[reviewer-prose-A]", 1)[1].split("```", 1)[0]
    assert "후보 파일: $OUTPUT_DIR/edit/candidates_r<N>.json" in call
    # 합치기는 새 판정 칸도 모은다
    assert '"variants"' in b and '"figure_sentences"' in b


def test_8c_e8_writer_state_untouched():
    b = _branch_8b()
    w = b.split("[writer-edit]", 1)[1].split("```", 1)[0]
    assert "writer_state.json을 바꾸지 않는다" in w


def test_8c_e9_citation_position_on_merge():
    t = _t("prompts/section_revise.md")
    sec = t.split("## 편집 지적 고침", 1)[1].split("## 출력 형식", 1)[0]
    assert "각 주장 문장 끝 마침표 바로 앞에 그대로 둔다" in sec


def test_8c_dropped_carry_documented():
    t = _t("prompts/review_prose.md")
    assert "dropped" in t and "까닭을 피한 꼴로 다시 낼 수 있다" in t
    b = _branch_8b()
    assert "dropped" in b.split("### ④", 1)[1]


def test_8c_output_example_has_new_fields():
    t = _t("prompts/review_prose.md")
    blocks = [x for x in re.findall(r"```json\n(.*?)```", t, re.S) if '"findings"' in x]
    rv = EditReview.model_validate(json.loads(blocks[0]))
    assert rv.variants and rv.figure_sentences
    assert all(j.verdict for j in rv.terms)


def test_8c_r1_dropped_round2_and_candidates_exit_codes():
    b = _branch_8b()
    six = b.split("### ⑥", 1)[1].split("### ⑦", 1)[0]
    assert "dropped" in six and "대상 카드" in six
    zero = b.split("### ⓪", 1)[1].split("### ①", 1)[0]
    assert "**종료 2**" in zero and "**종료 4**" in zero and "glossed_at_first" in zero
    assert "carry`에 넘기지 않은 지적(`dropped`)이 있으면" in b
