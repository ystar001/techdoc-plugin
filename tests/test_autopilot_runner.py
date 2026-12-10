"""Runner 회귀 — v1.14 규약(단계를 run으로 내보내고 다음 wake-up에 산출물로 판정, dispatcher 없음)."""

from __future__ import annotations

import json

import pytest


@pytest.fixture(autouse=True)
def _approved(tmp_path, approved_plan):
    """v1.12-p6: 러너·시작 CLI는 승인된 최신 기획서가 있어야 돈다(결정 E24) — 같은 승인 API로 만든 fixture.
    기획 게이트 거부 자체는 `test_plan_pipeline.py`·`test_plan_enforcement.py`가 본다."""
    approved_plan(tmp_path)


def test_run_iteration_halts_on_manual_stop(tmp_path):
    """autopilot.stop이 있으면 즉시 halt 반환."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    save_state(tmp_path, state)
    (tmp_path / "autopilot.stop").write_text("", encoding="utf-8")

    result = run_iteration(tmp_path)
    assert result["status"] == "halt"
    assert result["reason"] == "manual_stop"


def test_run_iteration_done_when_all_complete(tmp_path):
    """모든 stage completed → done."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    for k in state["stages"]:
        state["stages"][k] = "completed"
    save_state(tmp_path, state)

    result = run_iteration(tmp_path)
    assert result["status"] == "done"


def test_run_iteration_emits_run_for_first_command_stage(tmp_path):
    """outline은 기획서에서 직접 파생하고, 첫 명령 단계(research)를 run으로 내보낸다 — 진행 중·시작 시각 기록."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    save_state(tmp_path, state)

    result = run_iteration(tmp_path)
    assert result["status"] == "run" and result["stage"] == "research" and result["attempt"] == 1
    assert result["command"].startswith("/techdoc-research ")

    saved = json.loads((tmp_path / "autopilot_state.json").read_text(encoding="utf-8"))
    assert saved["stages"]["outline"] == "completed"
    assert saved["stages"]["research"] == "in_progress"
    assert "research" in saved["stage_started"]
    assert saved["wake_ups"][-1]["stage"] == "research" and saved["wake_ups"][-1]["result"] == "run"


# ---------------------------------------------------------------------------
# Task 10: autopilot.py CLI entry
# ---------------------------------------------------------------------------


def test_main_init_creates_state_file(tmp_path, monkeypatch):
    """autopilot main이 state 파일을 생성."""
    import sys

    from scripts import autopilot

    monkeypatch.chdir(tmp_path)
    argv_bak = list(sys.argv)
    try:
        sys.argv = [
            "autopilot", "Test Title",
            "--doc", str(tmp_path),
            "--print-loop-prompt",  # 실제 /loop 진입 안 함
        ]
        rc = autopilot.main()
    finally:
        sys.argv = argv_bak

    assert rc == 0
    state_path = tmp_path / "autopilot_state.json"
    assert state_path.exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["title"] == "Test Title"


def test_main_aborts_if_lock_exists(tmp_path, monkeypatch):
    """autopilot.lock 존재 시 abort."""
    import sys

    from scripts import autopilot

    (tmp_path / "autopilot.lock").write_text("", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    argv_bak = list(sys.argv)
    try:
        sys.argv = ["autopilot", "Test", "--doc", str(tmp_path), "--print-loop-prompt"]
        rc = autopilot.main()
    finally:
        sys.argv = argv_bak

    assert rc != 0  # lock 충돌로 종료


# ---------------------------------------------------------------------------
# Task 11: autopilot_step.py — 단일 step JSON 출력
# ---------------------------------------------------------------------------


def test_autopilot_step_prints_json(tmp_path, monkeypatch, capsys, approved_plan):
    """autopilot_step.main()이 결과를 JSON으로 stdout에 출력."""
    import sys

    from scripts import autopilot_step
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    save_state(tmp_path, state)

    argv_bak = list(sys.argv)
    try:
        sys.argv = ["autopilot_step", "--doc", str(tmp_path)]
        rc = autopilot_step.main()
    finally:
        sys.argv = argv_bak

    out = capsys.readouterr().out.strip()
    parsed = json.loads(out)
    assert parsed["status"] == "run" and parsed["stage"] == "research"
    assert rc == 0


def test_autopilot_step_halt_outputs_reason(tmp_path, monkeypatch, capsys, approved_plan):
    """halt 시 reason 포함."""
    import sys

    from scripts import autopilot_step
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    save_state(tmp_path, state)
    (tmp_path / "autopilot.stop").write_text("", encoding="utf-8")

    argv_bak = list(sys.argv)
    try:
        sys.argv = ["autopilot_step", "--doc", str(tmp_path)]
        autopilot_step.main()
    finally:
        sys.argv = argv_bak

    out = capsys.readouterr().out.strip()
    parsed = json.loads(out)
    assert parsed["status"] == "halt"
    assert parsed["reason"] == "manual_stop"


# ---------------------------------------------------------------------------
# C1: lock cleanup regression tests
# ---------------------------------------------------------------------------


def test_run_iteration_deletes_lock_on_done(tmp_path):
    """모든 stage completed → done 반환 시 autopilot.lock 삭제."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    for k in state["stages"]:
        state["stages"][k] = "completed"
    save_state(tmp_path, state)
    (tmp_path / "autopilot.lock").write_text("", encoding="utf-8")

    result = run_iteration(tmp_path)
    assert result["status"] == "done"
    assert not (tmp_path / "autopilot.lock").exists()


def test_run_iteration_deletes_lock_on_halt(tmp_path):
    """manual_stop halt 시 autopilot.lock 삭제."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    state = init_state(tmp_path, title="T", config={}, num_section_groups=2)
    save_state(tmp_path, state)
    (tmp_path / "autopilot.lock").write_text("", encoding="utf-8")
    (tmp_path / "autopilot.stop").write_text("", encoding="utf-8")

    result = run_iteration(tmp_path)
    assert result["status"] == "halt"
    assert not (tmp_path / "autopilot.lock").exists()


# ---------------------------------------------------------------------------
# I1: NOTION_TOKEN validation regression tests
# ---------------------------------------------------------------------------


def test_main_aborts_when_push_notion_without_token(tmp_path, monkeypatch):
    """--push-notion 인자에 NOTION_TOKEN 미설정 시 abort."""
    import sys

    from scripts.autopilot import main

    monkeypatch.delenv("NOTION_TOKEN", raising=False)
    argv_bak = list(sys.argv)
    try:
        sys.argv = [
            "autopilot", "Test",
            "--doc", str(tmp_path),
            "--push-notion", "abc123",
            "--print-loop-prompt",
        ]
        rc = main()
    finally:
        sys.argv = argv_bak
    assert rc == 1


def test_main_proceeds_when_push_notion_with_token(tmp_path, monkeypatch):
    """--push-notion + NOTION_TOKEN 설정 시 정상 진행."""
    import sys

    from scripts.autopilot import main

    monkeypatch.setenv("NOTION_TOKEN", "test_token")
    argv_bak = list(sys.argv)
    try:
        sys.argv = [
            "autopilot", "Test",
            "--doc", str(tmp_path),
            "--push-notion", "abc123",
            "--print-loop-prompt",
        ]
        rc = main()
    finally:
        sys.argv = argv_bak
    assert rc == 0
