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
                "묻는다")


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
    assert P0_PLAN_TEXT in _read(PROMPTS / "_shared" / "principles.md")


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
    # 다른 명령 문서에는 모델 호출 금지가 없다(이 명령만 사용자 전용)
    others = [p.name for p in CMD.glob("*.md")
              if p.name != "techdoc-plan-approve.md" and _front(_read(p)).get("disable-model-invocation")]
    assert others == []
