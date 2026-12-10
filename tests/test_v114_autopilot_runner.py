"""v1.14 Task 11 — 러너 규약: 단계를 실제 명령으로 내보내고, 다음 wake-up에 산출물로만 완료를 판정한다(설계 10.2~10.5).

고정물은 중립 문장·가짜 id만 쓴다.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.autopilot import done
from scripts.autopilot.runner import MAX_STAGE_ATTEMPTS, run_iteration
from scripts.autopilot.state import STATE_SCHEMA_VERSION, init_state, load_state, save_state


def _j(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _start(approved_plan, tmp_path: Path, config: dict | None = None) -> Path:
    out = approved_plan(tmp_path / "out")
    save_state(out, init_state(out, title="가짜 보고서", config=config or {}))
    return out


def _chapters(out: Path) -> list[str]:
    data = json.loads((out / "draft_outline.json").read_text(encoding="utf-8"))
    return [str(s["id"]) for s in data["sections"]]


def _make_research(out: Path) -> None:
    _j(out / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    (out / "KeyRef").mkdir(exist_ok=True)
    (out / "KeyRef" / "REF-001.md").write_text("가짜 발췌 한 줄.", encoding="utf-8")


def _make_cards(out: Path, chapters: list[str], *, upto: int | None = None) -> None:
    for ch in chapters[:upto]:
        _j(out / "cards" / f"{ch}.1.1_card.json",
           {"card_id": f"{ch}.1.1", "type": "tech", "importance": "low", "title": "가짜 카드"})
    _j(out / "writer_state.json", {"schema_version": "0.2.0", "section_states": {}, "appendices": []})


def _make_appendix(out: Path, n: int, source: str) -> None:
    ws = json.loads((out / "writer_state.json").read_text(encoding="utf-8"))
    ws["appendices"].append({"id": f"A.{n}", "source_card_id": source, "status": "done"})
    _j(out / "writer_state.json", ws)
    _j(out / "cards" / f"A.{n}.L1_card.json", {"card_id": f"A.{n}.L1", "title": "가짜 별첨"})


def _make_render(out: Path) -> None:
    _j(out / "render" / "webbook" / "index.html", {})
    for ext in ("html", "pdf", "docx", "md"):
        (out / f"가짜_202612100000.{ext}").write_text("가짜", encoding="utf-8")


def test_idle_session_halts_after_three(tmp_path, approved_plan):
    """아무 일도 하지 않는 세션 — 완료가 아니라 같은 단계 3번 실패로 멈춘다(설계 10.5)."""
    out = _start(approved_plan, tmp_path)
    runs = []
    for _ in range(10):
        res = run_iteration(out)
        if res["status"] != "run":
            break
        runs.append(res)
    assert res["status"] == "halt" and res["reason"] == "stage_failures_exceeded"
    assert "research" in res["detail"]
    assert [r["stage"] for r in runs] == ["research"] * MAX_STAGE_ATTEMPTS == ["research"] * 3
    assert [r["attempt"] for r in runs] == [1, 2, 3]
    assert runs[0]["command"].startswith("/techdoc-research ")
    st = load_state(out)
    assert st["halt_reason"] == "stage_failures_exceeded" and st["completed_at"] is None
    assert st["stages"]["research"] != "completed"
    log = (out / "autopilot.log").read_text(encoding="utf-8")
    assert "stage_failures_exceeded" in log and "reference_list.json" in log


def test_completes_when_outputs_appear(tmp_path, approved_plan, monkeypatch):
    """각 run 뒤 그 단계 산출물을 만들어 주면 끝에 done — 단계 차례는 STAGE_ORDER."""
    monkeypatch.setattr("scripts.review_rules.check_review_json", lambda *a, **k: 0)
    out = _start(approved_plan, tmp_path,
                 {"domain": "tech", "deep_dive": "9.1.1", "max_warnings": 10_000})

    def produce(stage: str) -> None:
        if stage == "research":
            _make_research(out)
        elif stage == "write":
            _make_cards(out, _chapters(out))
        elif stage == "review":
            _j(out / "domain_review_tech.json", {"sections": []})
        elif stage == "deepdive":
            _make_appendix(out, 1, "9.1.1")
        elif stage == "edit":
            _j(out / "edit" / "edit_result_r1.json", {})
        elif stage == "quality":  # /techdoc-qc 결과 — 막음 0(카드보다 새로움)
            _j(out / "qc_report.json", {"summary": {"blocking_total": 0}, "results": []})
        elif stage == "render":
            _make_render(out)

    seen = []
    for _ in range(20):
        res = run_iteration(out)
        if res["status"] != "run":
            break
        assert res["attempt"] == 1
        seen.append(res["stage"])
        produce(res["stage"])
    assert res["status"] == "done", res
    # 고정물 기획서 3절에 덱이 있다 — 사용자 단계로 남음(Task 11c)
    assert any("/techdoc-deck" in ln for ln in res.get("user_steps", []))
    assert seen == ["research", "write", "review", "deepdive", "edit", "quality", "render"]
    assert seen == [s for s in done.STAGE_ORDER if s in seen]
    st = load_state(out)
    assert all(v == "completed" for v in st["stages"].values()), st["stages"]
    assert st["completed_at"] and st["schema_version"] == STATE_SCHEMA_VERSION == "0.2.0"


def test_interrupted_in_progress_rechecked(tmp_path, approved_plan):
    """write가 진행 중으로 남고 카드가 절반뿐이면 같은 명령을 다시 내보낸다 — attempt 2."""
    out = approved_plan(tmp_path / "out", outline=True)
    chapters = _chapters(out)
    assert len(chapters) >= 2
    _make_research(out)
    _make_cards(out, chapters, upto=len(chapters) // 2)
    st = init_state(out, title="가짜 보고서", config={})
    st["stages"].update(outline="completed", research="completed", write="in_progress")
    save_state(out, st)
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "write" and res["attempt"] == 2
    assert res["command"].startswith("/techdoc-write ")
    assert load_state(out)["attempts"]["write"] == 1
    # 나머지 카드가 생기면 다음 wake-up에 완료로 보고 다음 단계로
    _make_cards(out, chapters)
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "edit" and res["attempt"] == 1
    st = load_state(out)
    assert st["stages"]["write"] == "completed" and st["attempts"]["write"] == 0


def test_quality_fail_halts(tmp_path, approved_plan):
    """품질 측정이 FAIL을 내면 멈춘다 — 진행 기록만 있고 원고가 없는 폴더(standard 꼴, FAIL 1)."""
    out = approved_plan(tmp_path / "out", outline=True)
    _j(out / "writer_state.json", {"schema_version": "0.2.0", "section_states": {}})
    st = init_state(out, title="가짜 보고서", config={})
    for s in ("outline", "research", "write", "edit"):
        st["stages"][s] = "completed"
    save_state(out, st)
    res = run_iteration(out)
    assert res["status"] == "halt" and res["reason"] == "quality_fail"
    assert load_state(out)["halt_reason"] == "quality_fail"


def test_quality_pass_completes_and_moves_on(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    _make_cards(out, _chapters(out))
    st = init_state(out, title="가짜 보고서", config={"max_warnings": 10_000})
    for s in ("outline", "research", "write", "edit"):
        st["stages"][s] = "completed"
    save_state(out, st)
    res = run_iteration(out)  # 측정 트리거를 지나면 /techdoc-qc를 내보낸다(Task 11c)
    assert res["status"] == "run" and res["stage"] == "quality" and res["command"].startswith("/techdoc-qc ")
    _j(out / "qc_report.json", {"summary": {"blocking_total": 0}, "results": []})
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "render"
    st = load_state(out)
    assert st["stages"]["quality"] == "completed" and "render" in st["stage_started"]


def test_legacy_state_rejudged(tmp_path, approved_plan):
    """옛 꼴 상태(모두 completed, 산출물 없음) — 백업하고 디스크로 다시 판정, 첫 결과는 research run."""
    from datetime import datetime, timezone

    out = approved_plan(tmp_path / "out")
    started = datetime.now(timezone.utc).isoformat()  # 시간 상한에 걸리지 않게 방금 시작한 것으로
    legacy = {
        "schema_version": "0.1.0", "started_at": started, "title": "가짜",
        "config": {"max_warnings": 7, "domain": "tech"},
        "stages": {k: "completed" for k in ("outline", "research_A", "research_B", "merge_research",
                                             "write_A", "write_B", "review", "render")},
        "wake_ups": [], "consecutive_card_failures": 0, "halt_reason": None,
        "completed_at": "2026-01-01T01:00:00+00:00",
    }
    _j(out / "autopilot_state.json", legacy)
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "research", res
    bak = out / "autopilot_state.v0.1.bak.json"
    assert bak.is_file() and json.loads(bak.read_text(encoding="utf-8")) == legacy
    st = load_state(out)
    assert st["schema_version"] == "0.2.0"
    assert st["config"] == legacy["config"] and st["started_at"] == legacy["started_at"]
    assert st["completed_at"] is None
    assert not set(st["stages"]) & set(done.LEGACY_STAGES)
    assert st["stages"]["review"] == "pending"  # 보존한 config의 도메인으로 판정
    assert st["stages"]["outline"] == "completed"  # 이번 wake-up이 기획서에서 파생
    assert "v0.1" in (out / "autopilot.log").read_text(encoding="utf-8")


def test_plan_stale_after_run_halts(tmp_path, approved_plan):
    """run을 내보낸 뒤 기획서가 바뀌면 다음 wake-up이 판정 전에 plan_stale로 멈춘다(7번째 트리거 그대로)."""
    out = _start(approved_plan, tmp_path)
    (out / "autopilot.lock").write_text("", encoding="utf-8")
    assert run_iteration(out)["status"] == "run"
    md = out / "plan" / "기획서.md"
    md.write_bytes(md.read_bytes() + b"\n")
    _make_research(out)  # 산출물이 있어도 낡은 기획서로는 판정·진행하지 않는다
    assert run_iteration(out) == {"status": "halt", "reason": "plan_stale"}
    st = load_state(out)
    assert st["halt_reason"] == "plan_stale" and st["stages"]["research"] == "in_progress"
    assert not (out / "autopilot.lock").exists()


def test_deepdive_targets_fixed_and_one_per_wakeup(tmp_path, approved_plan):
    """별첨 대상은 처음 내보낼 때 고정 — 첫 별첨만으로 완료가 되지 않고, 대상마다 한 wake-up씩."""
    out = approved_plan(tmp_path / "out", outline=True)
    _make_research(out)
    _make_cards(out, _chapters(out))
    st = init_state(out, title="가짜 보고서", config={"deep_dive": "9.1.1,9.1.2"})
    for s in ("outline", "research", "write"):
        st["stages"][s] = "completed"
    save_state(out, st)

    res = run_iteration(out)
    assert res["stage"] == "deepdive" and res["command"].startswith("/techdoc-deepdive 9.1.1 ")
    assert load_state(out)["deepdive_targets"] == ["9.1.1", "9.1.2"]
    _make_appendix(out, 1, "9.1.1")
    res = run_iteration(out)
    assert res["stage"] == "deepdive" and res["command"].startswith("/techdoc-deepdive 9.1.2 ")
    assert res["attempt"] == 1  # 대상이 하나 끝났으면 실패가 아니라 진척
    assert load_state(out)["stages"]["deepdive"] == "in_progress"
    _make_appendix(out, 2, "9.1.2")
    res = run_iteration(out)
    assert res["stage"] == "edit"
    assert load_state(out)["stages"]["deepdive"] == "completed"


def test_stage_without_command_is_skipped(tmp_path, approved_plan):
    """별첨을 요청했지만 고를 카드가 없으면(중요도 high 없음) 되풀이하지 않고 건너뛴다."""
    out = approved_plan(tmp_path / "out", outline=True)
    _make_cards(out, _chapters(out))
    st = init_state(out, title="가짜 보고서", config={"deep_dive_auto": 2})
    for s in ("outline", "research", "write"):
        st["stages"][s] = "completed"
    save_state(out, st)
    res = run_iteration(out)
    assert res["stage"] == "edit"
    assert load_state(out)["stages"]["deepdive"] == "skipped"


def test_card_failures_from_writer_state(tmp_path, approved_plan):
    """card_failures_exceeded 값은 writer_state.json의 실패 카드 수다."""
    out = _start(approved_plan, tmp_path, {"max_consecutive_card_failures": 1})
    cards = [{"id": f"9.1.{i}", "status": "failed"} for i in (1, 2)]
    _j(out / "writer_state.json", {"schema_version": "0.2.0", "section_states": {"9": {"cards": cards}}})
    assert run_iteration(out) == {"status": "halt", "reason": "card_failures_exceeded"}


def test_step_cli_prints_run_and_exits_zero(tmp_path, approved_plan, capsys):
    from scripts import autopilot_step

    out = _start(approved_plan, tmp_path)
    assert autopilot_step.main(["--doc", str(out)]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["status"] == "run" and res["stage"] == "research" and res["attempt"] == 1
    assert set(res) == {"status", "stage", "command", "attempt"}


@pytest.mark.parametrize("n", [8])
def test_triggers_are_eight(n):
    from scripts.autopilot import triggers

    assert len(triggers.TRIGGERS) == n == len(set(triggers.TRIGGERS))
    assert triggers.TRIGGERS[-1] == "stage_failures_exceeded" and "plan_stale" in triggers.TRIGGERS


def test_halt_message_carries_reason_line(tmp_path, approved_plan):
    """같은 단계 3번 실패로 멈추면 알림에 까닭 한 줄이 붙는다."""
    from scripts.autopilot.notify import build_halt_message

    out = _start(approved_plan, tmp_path)
    for _ in range(MAX_STAGE_ATTEMPTS + 1):
        res = run_iteration(out)
    assert res["reason"] == "stage_failures_exceeded"
    msg = build_halt_message(load_state(out), log_path="autopilot.log")
    assert "stage_failures_exceeded" in msg and "까닭:" in msg and "reference_list.json" in msg


# ── 리뷰 1회차 ──

def _step(out: Path, capsys) -> tuple[int, dict]:
    from scripts import autopilot_step

    rc = autopilot_step.main(["--doc", str(out)])
    return rc, json.loads(capsys.readouterr().out)


def test_step_records_plan_stale_and_resume_works(tmp_path, approved_plan, capsys):
    """실행 중 step의 게이트가 막으면(종료 5) 러너와 같은 멈춤 기록·로그·잠금 해제 — 재개 명령이 알아본다."""
    from scripts.autopilot import control

    out = _start(approved_plan, tmp_path)
    (out / "autopilot.lock").write_text("", encoding="utf-8")
    rc, res = _step(out, capsys)
    assert rc == 0 and res["status"] == "run" and res["stage"] == "research"
    md = out / "plan" / "기획서.md"
    original = md.read_bytes()
    md.write_bytes(original + "\n덧붙인 한 줄.\n".encode())
    rc, res = _step(out, capsys)
    assert rc == 5 and res["status"] == "halt" and res["reason"] == "plan_stale"
    st = load_state(out)
    assert st["halt_reason"] == "plan_stale" and "기획 게이트" in st["halt_detail"]
    assert "plan_stale" in (out / "autopilot.log").read_text(encoding="utf-8")
    assert not (out / "autopilot.lock").exists()
    # 기획서가 승인판으로 돌아온 뒤(개정·재승인은 사용자 몫 — 여기서는 되돌림으로 흉내) 재개 → 다음 step이 다시 진행
    md.write_bytes(original)
    assert control.main(["resume", "--doc", str(out)]) == 0
    capsys.readouterr()
    assert load_state(out)["halt_reason"] is None
    rc, res = _step(out, capsys)
    assert rc == 0 and res["status"] == "run" and res["stage"] == "research"


def test_step_gate_before_start_writes_nothing(tmp_path, capsys):
    """시작 전(상태 파일 없음)에 게이트가 막으면 아무것도 쓰지 않는다."""
    out = tmp_path / "out"
    out.mkdir()
    rc, res = _step(out, capsys)
    assert rc == 5 and res["reason"] == "plan_not_approved"
    assert list(out.iterdir()) == []


def test_resume_after_stage_failures_resets_attempts(tmp_path, approved_plan, capsys):
    """같은 단계 3번 실패로 멈춤 → 재개 → 다음 step이 그 단계를 attempt 1로 내보낸다."""
    from scripts.autopilot import control

    out = _start(approved_plan, tmp_path)
    for _ in range(MAX_STAGE_ATTEMPTS + 1):
        res = run_iteration(out)
    assert res["reason"] == "stage_failures_exceeded"
    assert load_state(out)["halt_stage"] == "research"
    assert control.main(["resume", "--doc", str(out)]) == 0
    st = load_state(out)
    assert st["attempts"]["research"] == 0 and st["stages"]["research"] == "pending"
    capsys.readouterr()
    rc, res = _step(out, capsys)
    assert rc == 0 and res["status"] == "run" and res["stage"] == "research" and res["attempt"] == 1


def test_resume_refuses_when_not_halted(tmp_path, approved_plan, capsys):
    from scripts.autopilot import control

    out = _start(approved_plan, tmp_path)
    assert control.main(["resume", "--doc", str(out)]) == 1
    assert control.main(["resume", "--doc", str(tmp_path / "없음")]) == 1


def test_halted_state_is_respected(tmp_path, approved_plan):
    """halt_reason이 남아 있으면 아무것도 내보내지 않고 halt — 재개가 지운 뒤에만 진행."""
    out = _start(approved_plan, tmp_path)
    st = load_state(out)
    st["halt_reason"] = "manual_stop"
    save_state(out, st)
    before = (out / "autopilot_state.json").read_bytes()
    assert run_iteration(out) == {"status": "halt", "reason": "manual_stop"}
    assert (out / "autopilot_state.json").read_bytes() == before


def test_in_progress_without_command_counts_failure(tmp_path, approved_plan, monkeypatch):
    """진행 중 단계인데 내보낼 명령이 없으면 건너뜀으로 덮지 않고 실패로 센다."""
    out = approved_plan(tmp_path / "out", outline=True)
    st = init_state(out, title="가짜 보고서", config={})
    st["stages"].update(outline="completed", research="in_progress")
    save_state(out, st)
    monkeypatch.setattr("scripts.autopilot.commands.stage_command", lambda *a, **k: None)
    res = run_iteration(out)
    assert res["status"] == "continue"
    st = load_state(out)
    assert st["stages"]["research"] == "in_progress" and st["attempts"]["research"] == 1
    run_iteration(out)
    res = run_iteration(out)
    assert res["status"] == "halt" and res["reason"] == "stage_failures_exceeded"


def test_missing_state_file_halts_not_done(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out")
    res = run_iteration(out)
    assert res["status"] == "halt" and res["reason"] == "state_corruption"
    assert not (out / "autopilot_state.json").exists()
