"""`/techdoc-plan`·`/techdoc-plan-approve` 명령과 기획 지시문 (v1.12-p5, 결정 E24).

설계 노트 `docs/superpowers/notes/2026-11-25-planning-first-design.md` 3절(S0)·4절 ①②③⑤·6.3.
- `/techdoc-plan`은 일곱 단계(틀 → 인터뷰 → 예비 조사 → 초안 → 다관점 검토 → 완전성 검사 → 승인 안내)를
  거치고, 마지막에 승인 안내를 보인 뒤 **멈춘다**(다음 명령·승인을 자동으로 실행하지 않음).
- 인터뷰는 추정으로 채우지 않는다 — 못 정한 것은 11절 「물을 질문」으로.
- 예비 조사는 공개 주제어만 검색어로 쓰고(`_shared/data_boundary.md`) `plan/prelim/`에만 쓴다(KeyRef 없음).
- 다관점 기획 검토 = 독자·분야 전문가·편집자·디자이너(+덱이면 청중), 지적은 D9 `finding` 꼴.
- 승인 명령은 사용자만 부른다(`disable-model-invocation: true`, P0-14). 에이전트는 셋 그대로.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from scripts import check_prompts as cp
from techdoc_core.plan.gate import AUDIENCE_PERSPECTIVE, REQUIRED_PERSPECTIVES

PLUGIN = Path(__file__).resolve().parent.parent
CMD = PLUGIN / "commands"
PROMPTS = PLUGIN / "prompts"
AGENTS = PLUGIN / "agents"
PLAN_PROMPTS = ("plan_interview.md", "plan_draft.md", "plan_review.md", "research_prelim.md")
STEPS = ("①", "②", "③", "④", "⑤", "⑥", "⑦")
P0_PLAN_TEXT = ("승인된 최신 기획서 없이 조사·작성·렌더·덱·판을 시작하지 않는다 — 모르는 것은 추정하지 말고 "
                "묻는다. 기획 단계의 예비 조사(plan/prelim/)는 예외다.")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def _front(text: str) -> dict:
    assert text.startswith("---\n"), "앞머리 없음"
    return yaml.safe_load(text[4:text.index("\n---\n", 4)])


def test_r_plan_command_steps_and_stop():
    t = _read(CMD / "techdoc-plan.md")
    fm = _front(t)
    assert "argument-hint" in fm and "--kind" in fm["argument-hint"]
    for opt in ("--kind", "--formats", "--levels", "--toc", "--from-existing", "--revise", "--why", "-o"):
        assert opt in t, opt
    # 일곱 단계가 이 순서로 제목에 있다
    heads = [m.group(1) for m in re.finditer(r"^### ([①-⑦])", t, re.M)]
    assert heads == list(STEPS)
    body = {s: t.split(f"### {s}", 1)[1].split("\n### ", 1)[0] for s in STEPS}
    assert "plan_template.md" in body["①"]
    assert "plan_interview.md" in body["②"]
    assert "research_prelim.md" in body["③"] and "plan/prelim/" in body["③"]
    assert "plan_draft.md" in body["④"]
    assert "plan_review.md" in body["⑤"] and "plan/reviews/" in body["⑤"]
    assert "V101" in body["⑥"] and "V103" in body["⑥"] and "②" in body["⑥"]  # 막음이면 인터뷰로 돌아감
    assert "plan_gate status" in body["⑦"] and "/techdoc-plan-approve" in body["⑦"]
    # 멈춤 — 다음 명령·승인을 자동으로 실행하지 않는다
    assert "여기서 멈춘다" in body["⑦"]
    assert "다음 명령을 자동으로 실행하지 않는다" in body["⑦"]
    assert not cp.APPROVE_RE.search(t)  # 승인 하위 명령 글자 없음(P0-14)
    # 덱 기획은 message-deck 기획 틀 질문(목적 셋·청중·시간)을 인터뷰에 흡수
    assert "--kind deck" in t
    for word in ("검토용", "보고용", "장별 파일", "청중", "시간"):
        assert word in t, word


def test_r_plan_interview_prompt_forbids_guessing():
    t = _read(PROMPTS / "plan_interview.md")
    assert "추정" in t and "채우지 않는다" in t
    assert "물을 질문" in t  # 못 정한 것은 11절로
    assert "사용자 답(" in t  # 답은 「사용자 답(날짜)」로 기록
    assert "권장안" in t and "선택지" in t and "한 번에" in t
    for need in ("expert", "general", "summary", "webbook", "pdf", "web_deck", "pptx", "원본", "배포본"):
        assert need in t, need  # 요구 R2·R3·R7을 첫 질문 묶음에서 정함
    # 덱 기획 질문(message-deck 진단·기획 틀)
    for word in ("검토용", "보고용", "장별 파일", "청중", "시간"):
        assert word in t, word


def test_r_plan_prelim_uses_public_terms_only():
    t = _read(PROMPTS / "research_prelim.md")
    assert "_shared/data_boundary.md" in t
    assert "원고 문장 검색어 금지" in t
    assert "공개 주제어" in t
    agent = _read(AGENTS / "techdoc-researcher.md")
    sec = agent.split("## Prelim 모드", 1)[1].split("\n## ", 1)[0]
    assert "research_prelim.md" in sec and "공개 주제어" in sec


def test_r_plan_prelim_writes_no_keyref():
    t = _read(PROMPTS / "research_prelim.md")
    assert "plan/prelim/" in t
    assert "KeyRef를 쓰지 않는다" in t
    assert "1라운드" in t and "2~3건" in t
    for feas in ("yes", "partial", "no"):
        assert feas in t
    sec = _read(AGENTS / "techdoc-researcher.md").split("## Prelim 모드", 1)[1].split("\n## ", 1)[0]
    assert "plan/prelim/" in sec and "KeyRef를 쓰지 않는다" in sec


def test_r_plan_review_prompt_perspectives():
    t = _read(PROMPTS / "plan_review.md")
    for name in (*REQUIRED_PERSPECTIVES, AUDIENCE_PERSPECTIVE):
        assert f"### {name}" in t, name
    assert set(REQUIRED_PERSPECTIVES) == {"독자", "분야 전문가", "편집자", "디자이너"}
    assert "plan/reviews/" in t and "finding" in t
    for sev in ("반드시", "권장", "선택"):
        assert sev in t
    assert "반드시 미해결" in t  # 12절 검토 기록과 연결
    sec = _read(AGENTS / "techdoc-reviewer.md").split("## 기획 모드", 1)[1].split("\n## ", 1)[0]
    assert "plan_review.md" in sec
    for name in (*REQUIRED_PERSPECTIVES, AUDIENCE_PERSPECTIVE):
        assert name in sec, name


def test_r_plan_prompts_have_principles_include():
    files = [PROMPTS / n for n in PLAN_PROMPTS] + [
        PROMPTS / "briefs" / "plan.md", CMD / "techdoc-plan.md", CMD / "techdoc-plan-approve.md"]
    for p in files:
        assert p.is_file(), p
        assert cp.has_include(_read(p)), p
    assert cp.check(PLUGIN) == []
    # 서브에이전트를 부르는 /techdoc-plan은 기획 지시문 틀로 브리프를 조립한다
    assert cp.ASSEMBLY_COMMANDS.get("techdoc-plan") == ("plan",)


def test_r_plan_p0_item_present_and_synced():
    data = yaml.safe_load(_read(PLUGIN / "bundles" / "core" / "principles.yaml"))
    hits = [i for i in data["items"] if i["text"] == P0_PLAN_TEXT]
    assert len(hits) == 1
    item = hits[0]
    assert item["kind"] == "must_not" and item["area"] == "process"
    assert item["source"] == ["결정 E24"]
    assert cp.p0_in_sync(PLUGIN)
    # v1.13 k11: principles.md에는 P0 블록이 없다 — 이 P0의 새 자리 PR-02(진행 헌장)가 진행 블록에 실린다
    md = _read(PROMPTS / "_shared" / "principles.md")
    assert "**PR-02** 승인된 최신 기획서가 없으면" in md


def test_r_plan_agent_count_unchanged():
    assert sorted(p.name for p in AGENTS.glob("*.md")) == [
        "techdoc-researcher.md", "techdoc-reviewer.md", "techdoc-writer.md"]


def test_r_plan_approve_command_user_only_wording():
    t = _read(CMD / "techdoc-plan-approve.md")
    fm = _front(t)
    assert fm.get("disable-model-invocation") is True
    assert "이 명령은 사용자가 직접 입력했을 때만 실행한다. 다른 명령·autopilot·에이전트가 대신 부르지 않는다" in t
    assert "--quote" in t and "--typed" in t
    assert "plan_gate show-token" in t  # 토큰은 사람이 보는 요약에서 사용자가 읽고 직접 친다
    assert "plan_gate outline" in t  # 성공 뒤 목차 파생
    assert cp.APPROVE_RE.search(t)  # 승인 하위 명령은 이 문서에만
    # 다른 명령 문서에는 모델 호출 금지가 없다(승인 명령만 사용자 전용 — 기획 승인, v1.12-h5부터 콘티 승인도)
    others = [p.name for p in CMD.glob("*.md")
              if p.name not in ("techdoc-plan-approve.md", "techdoc-deck-approve.md")
              and _front(_read(p)).get("disable-model-invocation")]
    assert others == []


# ── p5 리뷰 1차 ──

FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"
QUOTE = "좋아요, 이대로 진행 — $(rm -rf ~) `id` $HOME \"따옴표\" '홑' \\n 끝"


def _plan_out(tmp_path: Path, *, reviews: bool = True) -> Path:
    from tests.plan_reviews import write_reviews

    out = tmp_path / "out"
    (out / "plan").mkdir(parents=True)
    (out / "plan" / "기획서.md").write_bytes(FIXTURE.read_bytes())
    if reviews:
        write_reviews(out)
    return out


def _token(out: Path) -> str:
    from techdoc_core.plan import plan_sha256

    return plan_sha256(out / "plan" / "기획서.md")[:8]


def _review_file(out: Path, name: str) -> Path:
    return out / "plan" / "reviews" / f"{name}.json"


def _patch_review(out: Path, name: str, **kw) -> None:
    import json

    p = _review_file(out, name)
    data = json.loads(p.read_text(encoding="utf-8"))
    data.update(kw)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _blocked(out: Path) -> str:
    import pytest

    from techdoc_core.plan.gate import PlanApprovalError, approve, check_gate

    r = check_gate(out, "research")
    assert not r.ok and r.reason == "incomplete", r
    with pytest.raises(PlanApprovalError) as e:
        approve(out, typed=_token(out), quote="이대로")
    assert e.value.reason == "reviews"
    return r.detail


def test_r_plan_review_files_required(tmp_path):
    """I3 — 12절 표만으로는 검토가 끝난 것이 아니다: 관점마다 검토 파일이 있어야 한다."""
    out = _plan_out(tmp_path, reviews=False)
    assert "plan/reviews/" in _blocked(out)
    from techdoc_core.plan.gate import approve, check_gate
    from tests.plan_reviews import write_reviews

    write_reviews(out)
    approve(out, typed=_token(out), quote="이대로")
    assert check_gate(out, "research").ok


def test_r_plan_review_file_must_match_table(tmp_path):
    """I3 — 검토 파일의 「반드시」 미해결 수·판정이 12절 표와 어긋나면 막음."""
    must = {"id": "PR-1", "source": "review", "severity": "반드시", "nature": "디자인",
            "loc": "기획서:장 구성/C1", "msg": "x", "suggestion": "y", "decision": None}
    out = _plan_out(tmp_path)
    _patch_review(out, "디자이너", findings=[must], must_open=1, verdict="막음")
    assert "디자이너" in _blocked(out)  # 표는 0·통과인데 파일은 1·막음
    out2 = _plan_out(tmp_path / "b")
    _patch_review(out2, "편집자", verdict="보완")
    assert "편집자" in _blocked(out2)


def test_r_plan_review_stale_revision_blocks(tmp_path):
    """I3 — 검토 판이 지금 기획서 판과 다르면 그 관점을 다시 검토해야 한다(stale review)."""
    out = _plan_out(tmp_path)
    _patch_review(out, "독자", plan_revision=0)
    assert "독자" in _blocked(out) and "다시 검토" in _blocked(out)


def test_r_plan_must_rejection_needs_user_answer(tmp_path):
    """I3 — 「반드시」 거절은 사용자 답(날짜·인용)이 있을 때만 닫힌다. 메인 세션 단독 거절은 미해결."""
    base = {"id": "PR-1", "source": "review", "severity": "반드시", "nature": "답",
            "loc": "기획서:범위", "msg": "x", "suggestion": "y"}
    out = _plan_out(tmp_path)
    _patch_review(out, "분야 전문가", findings=[{**base, "decision": "거절 — 범위 밖이라 판단"}])
    assert "분야 전문가" in _blocked(out)
    out2 = _plan_out(tmp_path / "b")
    _patch_review(out2, "분야 전문가", findings=[
        {**base, "decision": "거절 — 사용자 답(2026-11-26): 「그건 이번 문서에서 다루지 않아요」"}])
    from techdoc_core.plan.gate import approve

    approve(out2, typed=_token(out2), quote="이대로")


def test_r_plan_must_fix_needs_rereview(tmp_path):
    """I3 — 「반드시」를 고쳤으면 그 관점이 다시 검토해 확인(`rechecked: true`)해야 닫힌다."""
    base = {"id": "PR-1", "source": "review", "severity": "반드시", "nature": "디자인",
            "loc": "기획서:장 구성/C1", "msg": "x", "suggestion": "y", "decision": "고침"}
    out = _plan_out(tmp_path)
    _patch_review(out, "디자이너", findings=[base])
    assert "디자이너" in _blocked(out)
    out2 = _plan_out(tmp_path / "b")
    _patch_review(out2, "디자이너", findings=[{**base, "rechecked": True}])
    from techdoc_core.plan.gate import approve

    approve(out2, typed=_token(out2), quote="이대로")
    t = _read(PROMPTS / "plan_review.md")
    assert "rechecked" in t and "사용자 답(" in t and "메인 세션이 혼자 거절하지 않는다" in t
    assert "그 관점을 다시 검토" in _read(CMD / "techdoc-plan.md")


def test_r_plan_approve_quote_stdin_keeps_special_chars(tmp_path, monkeypatch, capsys):
    """I4 — 승인 문구는 표준 입력으로 받아 셸 펼침 없이 그대로 기록한다."""
    import io
    import json
    import sys

    from scripts import plan_gate as cli

    out = _plan_out(tmp_path)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO((QUOTE + "\n").encode("utf-8")),
                                                       encoding="utf-8"))
    assert cli.main(["approve", "--doc", str(out), "--typed", _token(out), "--quote-stdin"]) == 0
    stamp = json.loads((out / "plan" / "approval.json").read_text(encoding="utf-8"))
    assert stamp["quote"] == QUOTE
    # 문구는 둘 중 하나만, 하나는 반드시
    out2 = _plan_out(tmp_path / "b")
    assert cli.main(["approve", "--doc", str(out2), "--typed", _token(out2)]) == 4
    assert cli.main(["approve", "--doc", str(out2), "--typed", _token(out2), "--quote", "a",
                     "--quote-stdin"]) == 4


def test_r_plan_approve_token_format_checked_first(tmp_path, capsys):
    """I4 — 토큰은 `^[0-9a-f]{8}$`인지 먼저 본다(형식이 틀리면 아무것도 쓰지 않음)."""
    from scripts import plan_gate as cli

    out = _plan_out(tmp_path)
    for bad in ("$(id)xx", "ABCDEFGH", "1234567", "12345678 "):
        assert cli.main(["approve", "--doc", str(out), "--typed", bad, "--quote", "a"]) == 1
        assert "형식" in capsys.readouterr().err
    assert not (out / "plan" / "approval.json").exists()


def test_r_plan_approve_command_quote_is_arguments_via_heredoc():
    """I4·I5 — 명령 문서는 따옴표 heredoc으로 `$ARGUMENTS` 원문을 넘기고, 토큰 형식을 먼저 본다."""
    t = _read(CMD / "techdoc-plan-approve.md")
    fm = _front(t)
    assert "[승인 문구" in fm["argument-hint"]
    assert "--quote-stdin <<'TECHDOC_QUOTE'" in t and "\nTECHDOC_QUOTE\n" in t
    assert "$ARGUMENTS" in t.split("<<'TECHDOC_QUOTE'", 1)[1].split("TECHDOC_QUOTE", 1)[0]
    assert '--quote "' not in t
    assert "^[0-9a-f]{8}$" in t
    # 토큰은 「토큰이 없을 때」 분기에서만 보인다
    assert t.count("plan_gate show-token") >= 1
    no_token = t.split("## 토큰이 없을 때", 1)[1].split("\n## ", 1)[0]
    assert "plan_gate show-token" in no_token


def test_r_plan_step7_shows_no_token():
    """Minor — ⑦은 status·요약만, 승인 토큰은 승인 명령의 「토큰이 없을 때」 분기에서만."""
    t = _read(CMD / "techdoc-plan.md")
    s7 = t.split("### ⑦", 1)[1].split("\n## ", 1)[0]
    assert "show-token" not in s7 and "<승인 토큰" not in s7
    assert "/techdoc-plan-approve" in s7


def test_r_plan_step3_drafts_questions_before_prelim():
    """I1 — 예비 조사 전에 메인 세션이 장·근거에서 7절 조사 질문 초안을 짜 사용자에게 확인받는다."""
    t = _read(CMD / "techdoc-plan.md")
    s3 = t.split("### ③", 1)[1].split("\n### ", 1)[0]
    i_q, i_p = s3.index("조사 질문 초안"), s3.index("prelim 모드")
    assert i_q < i_p
    assert "메인 세션이" in s3 and "사용자에게 보이고" in s3
    assert "제목에서 공개 낱말만" in s3 and "애매하면 묻는다" in s3


def test_r_plan_p0_15_prelim_exception_everywhere():
    """I2 — P0-15가 기획 단계의 예비 조사를 막지 않음을 P0·지시문·에이전트에 함께 적는다."""
    assert "P0-15" in _read(PROMPTS / "research_prelim.md")
    assert "예외" in _read(PROMPTS / "research_prelim.md")
    sec = _read(AGENTS / "techdoc-researcher.md").split("## Prelim 모드", 1)[1].split("\n## ", 1)[0]
    assert "P0-15" in sec and "예외" in sec


def test_r_plan_interview_groups_by_chapter():
    """I6 — 장 단위로 묶어 한 질문에 표 하나, 장별로 나눠 묻기 허용(묶음 수 상한 없음)."""
    t = _read(PROMPTS / "plan_interview.md")
    assert "장 단위로 묶어" in t and "표 하나" in t and "장별로 나눠 묻" in t
    assert "최대 두" not in t
