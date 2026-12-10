"""통합 명령·autopilot 기획 멈춤·데모 승인 fixture·기존 프로젝트 이전 (v1.12-p6, 결정 E24).

설계 노트 `docs/superpowers/notes/2026-11-25-planning-first-design.md` 6.2(데모 = 승인된 기획서 fixture)·
6.3(autopilot — 승인 없으면 시작 거부, 실행 중 낡음이면 7번째 트리거 `plan_stale`, 승인을 대신하지 않음,
`/techdoc` Phase 2 = 기획에서 항상 멈춤)·6.4(기존 프로젝트 이전 경로 `plan_gate migrate` — 판단 칸은 비움).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

from scripts import plan_gate as cli
from techdoc_core.plan import plan_sha256
from techdoc_core.plan.gate import (
    PLAN_REFUSED_EXIT,
    PlanGateError,
    check_gate,
    completeness_blocking,
    require_plan,
)

PLUGIN = Path(__file__).resolve().parents[1]
DEMO = PLUGIN / "tests" / "fixtures" / "demo"


def _tree_hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _parse(out: Path):
    import warnings

    from techdoc_core.plan import PlanParseWarning, parse_plan_md

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md((out / "plan" / "기획서.md").read_bytes().decode("utf-8"))


# ── autopilot ──

def _start(out: Path, capsys) -> tuple[int, str, str]:
    from scripts import autopilot

    rc = autopilot.main(["보고서", "--doc", str(out), "--print-loop-prompt"])
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_r_plan_autopilot_refuses_and_halts_on_stale(tmp_path, capsys, approved_plan):
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    # ① 승인된 기획서가 없으면 시작하지 않는다 — 상태·잠금 파일도 만들지 않음
    bare = tmp_path / "bare"
    bare.mkdir()
    rc, _, err = _start(bare, capsys)
    assert rc == PLAN_REFUSED_EXIT
    assert "halt_reason: plan_not_approved" in err and "/techdoc-plan" in err
    assert not (bare / "autopilot_state.json").exists() and not (bare / "autopilot.lock").exists()

    # ② 러너도 시작 전에 게이트를 본다(상태가 이미 있어도) — halt_reason: plan_not_approved
    save_state(bare, init_state(bare, title="T", config={}, num_section_groups=2))
    res = run_iteration(bare)
    assert res == {"status": "halt", "reason": "plan_not_approved"}
    assert json.loads((bare / "autopilot_state.json").read_text(encoding="utf-8"))[
        "halt_reason"] == "plan_not_approved"

    # ③ 승인된 기획서면 시작한다
    out = approved_plan(tmp_path / "out")
    rc, prompt, _ = _start(out, capsys)
    assert rc == 0 and "autopilot_step" in prompt
    (out / "autopilot.lock").unlink()

    # ④ 실행 중(단계를 내보낸 뒤 세션이 일하는 동안) 기획서가 바뀌면 다음 wake-up이 판정 전에 plan_stale halt
    #    + 알림(로그) + 잠금 해제 (v1.14: 단계 작업은 wake-up 사이에 세션이 한다)
    md = out / "plan" / "기획서.md"
    (out / "autopilot.lock").write_text("", encoding="utf-8")
    assert run_iteration(out)["status"] == "run"
    md.write_bytes(md.read_bytes().replace("차분하고 믿음직한".encode(), "차분하고 든든한".encode()))
    res = run_iteration(out)
    assert res == {"status": "halt", "reason": "plan_stale"}
    st = json.loads((out / "autopilot_state.json").read_text(encoding="utf-8"))
    assert st["halt_reason"] == "plan_stale"
    assert "plan_stale" in (out / "autopilot.log").read_text(encoding="utf-8")
    assert not (out / "autopilot.lock").exists()
    # 다음 wake-up(재개 포함)도 게이트를 다시 본다 — 낡은 채로 이어가지 않음
    st["halt_reason"] = None
    (out / "autopilot_state.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    assert run_iteration(out) == {"status": "halt", "reason": "plan_stale"}

    # ⑤ autopilot 코드는 승인을 부르지 않는다(import·호출·명령 글자 모두 없음)
    pat = re.compile(r"\bapprove\b")
    for p in [*sorted((PLUGIN / "scripts" / "autopilot").glob("*.py")),
              PLUGIN / "scripts" / "autopilot_step.py"]:
        assert not pat.search(p.read_text(encoding="utf-8")), p.name


def test_r_plan_autopilot_trigger_count_8(tmp_path, approved_plan):
    """트리거 여덟 — 7번째 plan_stale 그대로, v1.14에서 8번째 stage_failures_exceeded가 뒤에 붙음."""
    from scripts.autopilot import triggers
    from scripts.autopilot.state import init_state

    assert len(triggers.TRIGGERS) == 8 and len(set(triggers.TRIGGERS)) == 8
    assert triggers.TRIGGERS[6] == "plan_stale"
    out = approved_plan(tmp_path / "out")
    state = init_state(out, title="T", config={}, num_section_groups=2)
    assert triggers.evaluate_all(state, out, {"total_fail": 0, "total_warning": 0}) is None
    md = out / "plan" / "기획서.md"
    md.write_bytes(md.read_bytes() + b"\n")
    assert triggers.check_plan_stale(out) == "plan_stale"
    assert triggers.evaluate_all(state, out, None) == "plan_stale"
    # 문서도 여덟 — 명령 문서 표·설명
    doc = (PLUGIN / "commands" / "techdoc-autopilot.md").read_text(encoding="utf-8")
    # 표에는 트리거 여덟 + 러너 멈춤 하나(reflist_skipped) — 제목이 그 수를 그대로 말한다
    assert "## 자동 정지 트리거 (8 + 러너 멈춤 1)" in doc and "| `plan_stale` |" in doc
    assert "| `stage_failures_exceeded` |" in doc
    assert "8 safety 트리거" in doc.split("---", 2)[1]
    assert "plan_not_approved" in doc
    resume = (PLUGIN / "commands" / "techdoc-autopilot-resume.md").read_text(encoding="utf-8")
    assert "plan_stale" in resume


# ── 통합 명령 ──

def _section(text: str, head: str) -> str:
    start = text.index(head)
    nxt = re.search(r"^#{2,3} ", text[start + len(head):], re.M)
    return text[start: start + len(head) + nxt.start()] if nxt else text[start:]


def test_r_plan_integrated_auto_still_stops_at_approval():
    from scripts import check_prompts

    text = (PLUGIN / "commands" / "techdoc.md").read_text(encoding="utf-8")
    assert not [p for p in check_prompts.check_plan_gate(PLUGIN) if p.startswith("commands/techdoc.md")]
    phase2 = _section(text, "### Phase 2: 기획")
    assert "/techdoc-plan" in phase2 and "/techdoc-plan-approve" in phase2
    assert "승인에서 항상 멈춘다" in phase2
    assert "`--auto`·`a`(모두 자동)도 이 멈춤을 건너뛰지 못한다" in phase2
    assert "plan_gate outline" in phase2  # 승인 뒤 목차는 기획서에서 파생
    assert "계속 진행? [Y/n]" not in text  # 기본 통과 확인(옛 Phase 2)은 없다
    confirm = _section(text, "## 단계 간 사용자 확인")
    assert "기획 승인" in confirm and "건너뛰지 못한다" in confirm
    # 다시 부르면 승인된 기획서에서 이어 간다 — 승인은 사용자만
    assert "P0-14" in text


# ── 데모 fixture ──

def test_r_plan_demo_fixture_is_approved_and_complete(tmp_path, monkeypatch, capsys):
    from techdoc_core.plan.gate import _review_problems

    out = tmp_path / "demo_output"
    shutil.copytree(DEMO, out)
    plan = _parse(out)
    assert completeness_blocking(out, plan) == []  # V101~V103 막음 0
    assert _review_problems(plan, out) == []  # 12절 ↔ plan/reviews/*.json
    stamp = json.loads((out / "plan" / "approval.json").read_text(encoding="utf-8"))
    assert stamp["plan_sha256"] == plan_sha256(out / "plan" / "기획서.md")
    assert stamp["typed"] == stamp["plan_sha256"][:8] and stamp["quote"].strip()
    # 데모의 내용 단계는 외부·legacy 통로가 아니라 전체 게이트로 돈다
    for stage, fmts in (("render", ("html", "md")), ("research", ()), ("write", ())):
        r = check_gate(out, stage, formats=fmts)
        assert (r.ok, r.plan) == (True, "approved"), (stage, r.reason, r.detail)
    assert check_gate(out, "render", formats=("html",), outline=out / "draft_outline.json").ok
    # fixture는 진짜 승인 API(표준 입력 문구)로 만든 것 — 다시 만들면 같은 바이트
    from tests.demo_fixture import FIXTURE_FILES, build

    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    again = build(tmp_path / "rebuilt")
    for rel in FIXTURE_FILES:
        assert (again / rel).read_bytes() == (DEMO / rel).read_bytes(), rel
    # 데모 명령이 실제로 하는 렌더 — 승인된 기획서로 통과(plan: approved)
    from scripts import render

    monkeypatch.setattr(sys, "argv", ["render", "-i", str(out / "document_final.json"),
                                      "--refs", str(out / "reference_list.json"),
                                      "-o", str(out), "--formats", "html,md"])
    assert render.main() == 0
    assert "plan: approved rev1" in capsys.readouterr().out
    assert list(out.glob("*.html")) and list(out.glob("*.md"))
    demo_cmd = (PLUGIN / "commands" / "techdoc-demo.md").read_text(encoding="utf-8")
    assert "tests/fixtures/demo" in demo_cmd
    assert "plan_gate check --doc \"$OUTPUT_DIR\" --stage render --formats html,md" in demo_cmd


# ── 기존 프로젝트 이전(migrate) ──

def _legacy(tmp_path: Path) -> Path:
    out = tmp_path / "legacy"
    (out / "cards").mkdir(parents=True)
    (out / "KeyRef").mkdir()
    outline = {"title": "관개 자동화 기술보고서", "document_type": "기술보고서",
               "target_audience": "관련 분야 전문가 및 실무자",
               "sections": [{"id": "1", "title": "관개 제어", "subtopics": ["점적 관개", "토양 수분 센서"],
                             "analysis_tags": [], "estimated_length": "medium", "ref_ids": []},
                            {"id": "2", "title": "운영 사례", "subtopics": ["국내 사례"],
                             "analysis_tags": [], "estimated_length": "short", "ref_ids": []}],
               "glossary": {}}
    (out / "draft_outline.json").write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")
    refs = {"metadata": {}, "references": [
        {"id": "REF-001", "title": "a", "source": "s", "year": 2024, "category": "학술"},
        {"id": "REF-002", "title": "b", "source": "s", "year": 2023, "category": "학술"},
        {"id": "REF-003", "title": "c", "source": "s", "year": 2022, "category": "정부공공"}],
        "section_coverage": [], "data_conflicts": []}
    (out / "reference_list.json").write_text(json.dumps(refs, ensure_ascii=False), encoding="utf-8")
    ws = {"schema_version": "0.2.0", "section_states": {"1": {"cards": [{"card_id": "1.1"}]},
                                                         "2": {"cards": []}}, "appendices": []}
    (out / "writer_state.json").write_text(json.dumps(ws, ensure_ascii=False), encoding="utf-8")
    (out / "cards" / "1.1_card.json").write_text(
        '{"card_id":"1.1","title":"점적 관개","sections":{"sec1":{"body":"본문."}}}', encoding="utf-8")
    (out / "KeyRef" / "REF-001.md").write_text("---\nid: REF-001\n---\n발췌\n", encoding="utf-8")
    (out / "보고서_202601010000.html").write_text("<html></html>", encoding="utf-8")
    return out


def test_r_plan_migrate_leaves_judgement_fields_empty(tmp_path, capsys):
    from techdoc_core.plan.migrate import migrate

    out = _legacy(tmp_path)
    md = migrate(out)
    assert md == out / "plan" / "기획서.md" and md.is_file()
    text = md.read_text(encoding="utf-8")
    plan = _parse(out)
    # 사실 칸 — 제목·장·장 메모·조사 현황·기존 형식
    assert plan.title == "관개 자동화 기술보고서" and plan.kind == "book"
    assert [(c.id, c.title) for c in plan.chapters] == [("C1", "관개 제어"), ("C2", "운영 사례")]
    assert "점적 관개" in text and "토양 수분 센서" in text and "국내 사례" in text
    assert "REF 3건" in text and "학술 2" in text and "정부공공 1" in text
    assert [f.media for f in plan.formats] == ["webbook"]
    # 판단 칸 — 모두 비움(추정 금지, P0-01)
    assert plan.purpose.goal == "" and plan.purpose.reader_can == []
    assert all(not r.who and not r.level for r in plan.readers)
    assert all(not f.levels and not f.distribution for f in plan.formats)
    assert plan.messages == []
    for c in plan.chapters:
        assert (c.message_ids, c.claim, c.evidence, c.visuals) == ([], "", [], [])
    d = plan.design
    assert (d.cover_concept, d.tone, d.theme, d.density, d.figure_style) == ("", "", "", "", "")
    assert "관련 분야 전문가 및 실무자" not in text  # 옛 목차의 기본 독자 문구를 독자로 옮기지 않는다
    # 완전성 검사가 막는다 → /techdoc-plan --from-existing 인터뷰가 채운다
    blocking = completeness_blocking(out, plan)
    assert any(b.startswith("V101") for b in blocking)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "incomplete")
    # 같은 입력 → 같은 바이트(결정적)
    shutil.rmtree(out / "plan")
    assert migrate(out).read_bytes() == text.encode("utf-8")
    # CLI
    shutil.rmtree(out / "plan")
    assert cli.main(["migrate", "--doc", str(out), "--yes"]) == 0
    printed = capsys.readouterr().out
    assert "/techdoc-plan --from-existing" in printed
    assert re.search(r"\b[0-9a-f]{8}\b", printed) is None  # 승인 토큰 같은 해시 글자를 싣지 않음


def test_r_plan_migrate_refuses_existing_plan(tmp_path, capsys, approved_plan):
    from techdoc_core.plan.migrate import MigrateError, migrate

    out = _legacy(tmp_path)
    approved_plan(out)
    before = _tree_hashes(out / "plan")
    with pytest.raises(MigrateError):
        migrate(out)
    assert cli.main(["migrate", "--doc", str(out)]) == 1
    assert "덮어쓰지 않음" in capsys.readouterr().err
    assert _tree_hashes(out / "plan") == before
    # 기획 흔적 없는 빈 plan/이라도 덮어쓰지 않는다(사용자 폴더일 수 있음)
    other = _legacy(tmp_path / "b")
    (other / "plan").mkdir()
    (other / "plan" / "메모.txt").write_text("사용자 메모", encoding="utf-8")
    with pytest.raises(MigrateError):
        migrate(other)
    assert not (other / "plan" / "기획서.md").exists()
    # 원고 흔적 없는 폴더는 이전할 것이 없다
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(MigrateError):
        migrate(empty)
    assert cli.main(["migrate", "--doc", str(empty)]) == 2


def test_r_plan_migrate_cards_untouched(tmp_path):
    from techdoc_core.plan.migrate import migrate

    out = _legacy(tmp_path)
    before = _tree_hashes(out)
    migrate(out)
    after = _tree_hashes(out)
    assert {k: v for k, v in after.items() if not k.startswith("plan/")} == before
    assert sorted(k for k in after if k.startswith("plan/")) == ["plan/기획서.md"]


def test_r_plan_legacy_project_gets_migration_hint(tmp_path):
    out = _legacy(tmp_path)
    for stage in ("research", "write", "autopilot"):
        r = check_gate(out, stage)
        assert (r.ok, r.reason) == (False, "no_plan")
        assert r.next_command == (f"python -m scripts.plan_gate migrate --doc {out.resolve()} 뒤 "
                                  "/techdoc-plan --from-existing")
    with pytest.raises(PlanGateError) as e:
        require_plan(out, "write")
    msg = str(e.value)
    assert "기획서 없음" in msg and "plan_gate migrate --doc" in msg and "--from-existing" in msg
    # 변환은 legacy로 통과하되 보고에 같은 안내
    r = check_gate(out, "render", formats="html")
    assert (r.ok, r.plan) == (True, "legacy") and "plan_gate migrate --doc" in r.detail
    assert MIGRATE_WARNING in r.detail  # 이전하면 변환도 막힌다는 것을 미리 알린다(리뷰 1차 I2)


# ── 리뷰 1차 ──

MIGRATE_WARNING = "이전하면 승인 전까지 렌더·내보내기도 막힌다 — 되돌리려면 plan/ 삭제"


def test_r_plan_autopilot_outline_chunk_derives_from_plan(tmp_path, approved_plan):
    """I1: 승인된 폴더의 outline chunk는 기획서에서 파생(plan_gate outline)하고 다음 chunk로 넘어간다."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    out = approved_plan(tmp_path / "out")
    save_state(out, init_state(out, title="T", config={}, num_section_groups=2))

    res = run_iteration(out)
    # outline은 명령(옛 /techdoc-outline)으로 내보내지 않는다 — 첫 run은 research
    assert res["status"] == "run" and res["stage"] == "research"
    st = json.loads((out / "autopilot_state.json").read_text(encoding="utf-8"))
    assert st["stages"]["outline"] == "completed"
    assert check_gate(out, "research", outline=out / "draft_outline.json").ok
    doc = (PLUGIN / "commands" / "techdoc-autopilot.md").read_text(encoding="utf-8")
    assert "TOC 파일 경로 (`/techdoc`과 동일)" not in doc and "기획서 6절" in doc


def test_r_plan_autopilot_gate_once_per_side(tmp_path, monkeypatch, capsys, approved_plan):
    """M7: 한 단계는 앞(내보내는 wake-up의 진입) 한 번 + 뒤(판정하는 다음 wake-up의 진입) 한 번 게이트 사이에 놓인다
    — 한 wake-up 안에서 같은 판정을 겹쳐 셈하지 않는다(v1.14: run → 다음 wake-up 판정)."""
    from scripts import autopilot_step
    from scripts.autopilot.state import init_state, save_state
    from techdoc_core.plan import gate

    out = approved_plan(tmp_path / "out", outline=True)
    st = init_state(out, title="T", config={}, num_section_groups=2)
    st["stages"]["outline"] = "completed"
    save_state(out, st)
    n = {"c": 0}
    real = gate._check

    def counting(*a, **k):
        n["c"] += 1
        return real(*a, **k)

    monkeypatch.setattr(gate, "_check", counting)
    # 앞: 진입 게이트 한 번 → research를 내보냄
    assert autopilot_step.main(["--doc", str(out)]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["status"] == "run" and res["stage"] == "research"
    assert n["c"] == 1
    # 세션이 단계를 함(가짜 산출물)
    (out / "KeyRef").mkdir()
    (out / "KeyRef" / "REF-001.md").write_text("가짜 발췌.", encoding="utf-8")
    (out / "reference_list.json").write_text(json.dumps({"refs": [{"id": "REF-001"}]}), encoding="utf-8")
    # 뒤: 다음 wake-up의 진입 게이트 한 번 → research 완료 판정 → write를 내보냄
    assert autopilot_step.main(["--doc", str(out)]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["status"] == "run" and res["stage"] == "write"
    assert n["c"] == 2


def test_r_plan_migrate_cli_requires_yes(tmp_path, capsys):
    """I2: 이전은 변환까지 막으니 알림 + --yes 없이는 아무것도 쓰지 않는다."""
    out = _legacy(tmp_path)
    assert cli.main(["migrate", "--doc", str(out)]) == 1
    err = capsys.readouterr().err
    assert MIGRATE_WARNING in err and "--yes" in err
    assert not (out / "plan").exists()
    assert cli.main(["migrate", "--doc", str(out), "--yes"]) == 0
    assert MIGRATE_WARNING in capsys.readouterr().out
    # M4: 이전한 골격 폴더의 다음 명령은 --from-existing
    r = check_gate(out, "write")
    assert r.reason == "incomplete" and r.next_command.startswith("/techdoc-plan --from-existing")
    plan_doc = (PLUGIN / "commands" / "techdoc-plan.md").read_text(encoding="utf-8")
    assert "--yes" in plan_doc and MIGRATE_WARNING in plan_doc


def test_r_plan_review1_docs_and_demo_ids():
    """M3·M5·M6·M8."""
    text = (PLUGIN / "commands" / "techdoc.md").read_text(encoding="utf-8")
    assert "멈춤 규칙의 유일한 예외" in text and "`next_command`에 `plan_gate migrate`" in text
    stamp = json.loads((DEMO / "plan" / "approval.json").read_text(encoding="utf-8"))
    assert stamp["by"] == "user" and stamp["origin"] == "tests/demo_fixture.py"
    demo = (PLUGIN / "commands" / "techdoc-demo.md").read_text(encoding="utf-8")
    assert "승인된 폴더" in demo and "render가 종료 5" in demo
    final = json.loads((DEMO / "document_final.json").read_text(encoding="utf-8"))
    outline = json.loads((DEMO / "draft_outline.json").read_text(encoding="utf-8"))
    assert [s["section_id"] for s in final["sections"]] == [s["id"] for s in outline["sections"]]
    for c in final["tech_cards"]:
        assert c["id"].split(".")[0] in {s["id"] for s in outline["sections"]}
