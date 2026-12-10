"""v1.14 Task 11c — 자율 모드 두 번째 실측에서 나온 고침.

1. quality 단계 완료 = qc 결과(`qc_report.json`)가 있고 막음 0이며 마지막 카드 변경보다 새로움. 명령은 `/techdoc-qc`.
2. render 명령에 `--title`(승인된 기획서 제목, 없으면 상태 제목).
3. deepdive 완료에 「reference_list가 KeyRef와 맞음」(research 판정과 같은 대조).
4. 조사·검토 지시문 틀의 산출 이름이 완료 판정이 찾는 이름과 같다.
5. 기획서 3절에 덱·웹북이 있으면 done에 「사용자 단계로 남음」 줄.
6. autopilot.log 시각에 UTC 표지.
고정물은 새로 지은 중립 문장·가짜 id만.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from scripts.autopilot import commands, done
from scripts.autopilot.runner import MAX_STAGE_ATTEMPTS, run_iteration
from scripts.autopilot.state import STATE_FILENAME, init_state, load_state, save_state

PLUGIN = Path(__file__).resolve().parents[1]


def _j(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _keyref(out: Path, name: str, rid: str) -> None:
    p = out / "KeyRef" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\nid: {rid}\ncategory: 학술\nsource: 예시 기관\nreliability: 확인됨\nyear: 2024\n"
                 "title: 예시 자료\nexcerpt: \"예시 발췌 한 줄.\"\n---\n\n본문 한 줄.\n", encoding="utf-8")


def _card(out: Path, cid: str = "C1.1", mtime: float = 1000) -> Path:
    p = out / "cards" / f"{cid}_card.json"
    _j(p, {"card_id": cid, "type": "tech", "title": "예시 카드"})
    os.utime(p, (mtime, mtime))
    return p


def _qc_report(out: Path, blocking: dict[str, int], mtime: float | None = None) -> Path:
    """mtime None = 러너가 적은 quality 시작 시각 + 2초(기록이 없으면 지금).

    방금 쓴 파일의 mtime은 파일 시스템 시계 해상도 때문에 직전 time.time()보다 조금 앞설 수 있어,
    부하가 걸린 전체 시험에서 「시작보다 옛 보고」로 흔들렸다 — 시각을 분명히 뒤로 고정한다."""
    results = [{"gate": g, "level": "막음", "verdict": "fail", "count": n} for g, n in blocking.items()]
    results.append({"gate": "V1", "level": "경고", "verdict": "fail", "count": 3})
    p = out / "qc_report.json"
    _j(p, {"summary": {"blocking_total": sum(blocking.values()), "warning_total": 3}, "results": results})
    if mtime is None and (out / STATE_FILENAME).is_file():
        started = load_state(out).get("stage_started", {}).get("quality")
        if started is not None:
            mtime = float(started) + 2
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


# ── 1. quality = qc 막음 0 ──

def test_quality_not_done_without_qc_report(tmp_path):
    _card(tmp_path)
    ok, why = done.stage_done(tmp_path, "quality", {})
    assert not ok and "qc_report.json" in why


def test_quality_not_done_with_blocking(tmp_path):
    _card(tmp_path)
    _qc_report(tmp_path, {"V6": 16, "V8": 2})
    ok, why = done.stage_done(tmp_path, "quality", {})
    assert not ok and "막음 18건" in why and "V6 16건" in why and "V8 2건" in why and "V1" not in why


def test_quality_not_done_when_cards_newer(tmp_path):
    _card(tmp_path, mtime=3000)
    _qc_report(tmp_path, {}, mtime=2000)
    ok, why = done.stage_done(tmp_path, "quality", {})
    assert not ok and "카드" in why


def test_quality_done_when_fresh_and_zero(tmp_path):
    _card(tmp_path)
    _qc_report(tmp_path, {})
    assert done.stage_done(tmp_path, "quality", {}) == (True, "")


def test_quality_ignores_card_backups(tmp_path):
    _card(tmp_path)
    _qc_report(tmp_path, {})
    b = tmp_path / "cards" / "_backup" / "C1.1_card_pre_edit_r1.json"
    _j(b, {})
    os.utime(b, (5000, 5000))
    assert done.stage_done(tmp_path, "quality", {})[0]


def test_quality_reads_report_where_qc_writes_it(tmp_path, approved_plan):
    """`python -m scripts.qc <출력>`(= /techdoc-qc)이 쓴 보고를 판정이 읽는다 — 위치가 같다."""
    from scripts import qc

    out = approved_plan(tmp_path / "out", outline=True)
    _card(out, mtime=1000)
    qc.main([str(out)])
    assert (out / "qc_report.json").is_file()
    ok, why = done.stage_done(out, "quality", {})
    assert "qc_report.json 없음" not in why
    data = json.loads((out / "qc_report.json").read_text(encoding="utf-8"))
    assert ok == (data["summary"]["blocking_total"] == 0)


def test_quality_stage_command_is_qc(tmp_path):
    assert commands.stage_command("quality", tmp_path, {}) == f'/techdoc-qc "{tmp_path}"'


def _to_quality(out: Path) -> None:
    st = init_state(out, title="예시 보고서", config={"max_warnings": 10_000})
    for s in ("outline", "research", "write", "edit"):
        st["stages"][s] = "completed"
    save_state(out, st)


def test_runner_quality_emits_qc_and_retries_with_reason(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    chapters = [s["id"] for s in json.loads((out / "draft_outline.json").read_text(encoding="utf-8"))["sections"]]
    for ch in chapters:
        _card(out, f"{ch}.1", mtime=1000)
    _to_quality(out)
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "quality" and res["command"] == f'/techdoc-qc "{out}"'
    for n in range(2, MAX_STAGE_ATTEMPTS + 1):
        _qc_report(out, {"V6": 16})
        res = run_iteration(out)
        assert res["status"] == "run" and res["attempt"] == n
        assert "V6 16건" in res["command"].splitlines()[1]
    res = run_iteration(out)
    assert res["status"] == "halt" and res["reason"] == "stage_failures_exceeded"


def test_runner_quality_completes_on_clean_qc(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    chapters = [s["id"] for s in json.loads((out / "draft_outline.json").read_text(encoding="utf-8"))["sections"]]
    for ch in chapters:
        _card(out, f"{ch}.1", mtime=1000)
    _to_quality(out)
    assert run_iteration(out)["stage"] == "quality"
    _qc_report(out, {})
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "render"
    assert load_state(out)["stages"]["quality"] == "completed"


# ── 2. render 제목 ──

def test_render_command_title_from_plan(tmp_path, approved_plan):
    from techdoc_core.plan.gate import plan_title

    out = approved_plan(tmp_path / "out")
    t = plan_title(out)
    assert t
    cmd = commands.stage_command("render", out, {}, title="상태 제목")
    assert f'--title "{t}"' in cmd.splitlines()[0]


def test_render_command_title_falls_back_to_state(tmp_path):
    cmd = commands.stage_command("render", tmp_path, {}, title="상태 제목")
    assert '--title "상태 제목"' in cmd.splitlines()[0]
    assert "--title" not in commands.stage_command("render", tmp_path, {})


def test_runner_render_passes_state_title(tmp_path, approved_plan, monkeypatch):
    out = approved_plan(tmp_path / "out", outline=True)
    monkeypatch.setattr("techdoc_core.plan.gate.plan_title", lambda out_dir, project=None: None)
    st = init_state(out, title="예시 보고서", config={})
    for s in ("outline", "research", "write", "edit", "quality"):
        st["stages"][s] = "completed"
    save_state(out, st)
    res = run_iteration(out)
    assert res["stage"] == "render" and '--title "예시 보고서"' in res["command"]


# ── 3. 별첨 뒤 참고문헌 ──

def test_deepdive_not_done_when_reflist_behind_keyref(tmp_path):
    _j(tmp_path / "writer_state.json", {"appendices": [{"id": "A.1", "source_card_id": "C1.1"}]})
    _j(tmp_path / "cards" / "A.1.L1_card.json", {"card_id": "A.1.L1"})
    _keyref(tmp_path, "001_예시.md", "REF-001")
    _keyref(tmp_path, "002_예시.md", "REF-002")  # 별첨 조사가 더함
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    state = {"config": {"deep_dive_auto": 1}, "deepdive_targets": ["C1.1"]}
    ok, why = done.stage_done(tmp_path, "deepdive", state)
    assert not ok and "참고문헌" in why and "002_예시.md" in why
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}, {"id": "REF-002"}]})
    assert done.stage_done(tmp_path, "deepdive", state)[0]


def test_deepdive_doc_rebuilds_reflist():
    text = (PLUGIN / "commands" / "techdoc-deepdive.md").read_text(encoding="utf-8")
    assert "build_reflist" in text


# ── 4. 지시문 틀 산출 이름 ──

def test_review_brief_names_domain_review():
    text = (PLUGIN / "prompts" / "briefs" / "review.md").read_text(encoding="utf-8")
    from techdoc_core.review_paths import domain_review_path

    assert domain_review_path("{output}", "{도메인}").name == "domain_review_{도메인}.json"
    assert "{output}/domain_review_{도메인}.json" in text
    assert "{관점}_review.json" not in text


# ── 5. 사용자 단계로 남음 ──

def test_user_steps_deck_and_cover(tmp_path, monkeypatch):
    def fake(out, project=None, candidates=()):
        return tuple(c for c in candidates if c in ("webbook", "web_deck", "pptx"))

    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats", fake)
    lines = commands.user_steps(tmp_path)
    assert any("/techdoc-deck" in ln and "사용자 단계" in ln for ln in lines)
    assert any("cover.json" in ln for ln in lines)
    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats", lambda *a, **k: ())
    assert commands.user_steps(tmp_path) == []


def test_done_reports_user_steps(tmp_path, approved_plan, monkeypatch):
    from scripts.autopilot import control
    from scripts.autopilot.notify import build_complete_message

    out = approved_plan(tmp_path / "out", outline=True)
    monkeypatch.setattr(commands, "user_steps", lambda out_dir: ["덱은 사용자 단계로 남음: /techdoc-deck"])
    st = init_state(out, title="예시 보고서", config={})
    for s in st["stages"]:
        st["stages"][s] = "completed"
    save_state(out, st)
    res = run_iteration(out)
    assert res["status"] == "done" and res["user_steps"] == ["덱은 사용자 단계로 남음: /techdoc-deck"]
    st = load_state(out)
    assert "/techdoc-deck" in "\n".join(control.status_lines(st, out))
    assert "/techdoc-deck" in build_complete_message(st)
    assert "/techdoc-deck" in (out / "autopilot.log").read_text(encoding="utf-8")


# ── 6. 로그 시각 UTC ──

def test_log_timestamp_has_utc_mark(tmp_path):
    from scripts.autopilot.notify import append_log

    append_log(tmp_path, "예시 한 줄")
    line = (tmp_path / "autopilot.log").read_text(encoding="utf-8")
    assert re.match(r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}Z\] 예시 한 줄$", line.strip())


# ── 리뷰 고침 ──

def _project(tmp_path: Path, yaml_text: str) -> Path:
    """`/techdoc-new` 꼴 — 설정은 프로젝트 루트(출력 폴더의 부모)에."""
    root = tmp_path / "proj"
    out = root / "output"
    out.mkdir(parents=True)
    (root / "techdoc.project.yaml").write_text(yaml_text, encoding="utf-8")
    return out


def test_quality_uses_parent_project_config(tmp_path):
    from techdoc_core.plan.gate import config_root

    out = _project(tmp_path, "schema: techdoc-project/1\npaths:\n  cards: output/cards\n")
    assert config_root(out) == out.parent
    assert commands.stage_command("quality", out, {}) == f'/techdoc-qc "{out.parent}"'
    _card(out)
    _qc_report(out, {})  # 설정 paths.cards의 부모 = <루트>/output
    assert done.stage_done(out, "quality", {})[0]


def test_quality_parent_config_other_output_not_done(tmp_path):
    """부모 설정이 카드 폴더를 다른 출력 폴더에 두면 qc는 그 폴더를 본다 — 그 보고로 완료를 정하지 않는다
    (최종 리뷰 S7). 예전에는 다른 폴더의 막음 0 보고로 완료가 되었다."""
    out = _project(tmp_path, "schema: techdoc-project/1\npaths:\n  cards: elsewhere/cards\n")
    _card(out)
    _qc_report(out, {})
    alt = out.parent / "elsewhere"
    _card(alt)
    _qc_report(alt, {})
    ok, why = done.stage_done(out, "quality", {})
    assert not ok and "qc가 다른 출력 폴더를 봄" in why and "elsewhere" in why


def test_quality_real_qc_follows_parent_config(tmp_path, approved_plan):
    """부모 설정이 끈 게이트·올린 수준을 판정이 따른다 — 실제 scripts.qc로 보고를 쓴다."""
    from scripts import qc

    root = tmp_path / "proj"
    out = approved_plan(root / "output", outline=True)
    _card(out, mtime=1000)
    qc.main([str(out.parent)])
    data = json.loads((out / "qc_report.json").read_text(encoding="utf-8"))
    blocking = [r["gate"] for r in data["results"] if r["verdict"] == "fail" and r["level"] in ("막음", "구조")]
    warned = [r["gate"] for r in data["results"] if r["verdict"] == "fail" and r["level"] == "경고"]
    off = blocking[:]
    up = warned[:1]
    lines = ["schema: techdoc-project/1", "gates:", f"  off: [{', '.join(off)}]"]
    if up:
        lines.append(f"  level: {{{up[0]}: 막음}}")
    (root / "techdoc.project.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    qc.main([str(out.parent)])
    data = json.loads((out / "qc_report.json").read_text(encoding="utf-8"))
    ok, why = done.stage_done(out, "quality", {})
    assert ok == (data["summary"]["blocking_total"] == 0)
    if up:
        assert not ok and up[0] in why
    for g in off:
        assert f"{g} " not in why.split("—")[0]


def test_quality_report_older_than_stage_start_not_done(tmp_path):
    _card(tmp_path, mtime=1000)
    _qc_report(tmp_path, {}, mtime=2000)
    ok, why = done.stage_done(tmp_path, "quality", {"stage_started": {"quality": 2500.0}})
    assert not ok and "시작" in why
    assert done.stage_done(tmp_path, "quality", {"stage_started": {"quality": 1500.0}})[0]


def test_quality_zero_count_gate_says_no_target(tmp_path):
    _card(tmp_path)
    _qc_report(tmp_path, {"V6": 2, "V57": 0})
    ok, why = done.stage_done(tmp_path, "quality", {})
    assert not ok and "V57 대상 없음" in why and "V57 0건" not in why


def test_quality_retry_guides_rewrite_and_fixers(tmp_path):
    _card(tmp_path)
    p = _qc_report(tmp_path, {"V6": 2})
    data = json.loads(p.read_text(encoding="utf-8"))
    data["results"][0]["items"] = [{"loc": "C1.2 도표: 부르지 않음", "msg": "표 1-2를 본문이 부르지 않음"},
                                   {"loc": "A.1.L1 도표: 부르지 않음", "msg": "표 A.1-3을 본문이 부르지 않음"}]
    data["fix_suggestions"] = [{"gate": "V6", "fixers": ["FX-figure_call"]}, {"gate": "V1", "fixers": ["FX-x"]}]
    _j(p, data)
    os.utime(p, (2000, 2000))
    ok, why = done.stage_done(tmp_path, "quality", {})
    assert not ok
    assert "C1.2" in why and "A.1.L1" in why
    assert '/techdoc-rewrite C1.2 --instruction "V6: 표 1-2를 본문이 부르지 않음"' in why
    assert 'cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.qc_fix' in why   # 최종 리뷰 S8
    assert "FX-figure_call" in why and "FX-x" not in why
    assert "적용은 사용자 몫" in why
    cmd = commands.stage_command("quality", tmp_path, {}, attempt=2, why=why)
    retry = cmd.splitlines()[1]
    assert retry.startswith("다시 내기:") and "/techdoc-rewrite" in retry and "지우지 말고" not in retry


def test_quality_halt_detail_has_guidance(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    for ch in [s["id"] for s in json.loads((out / "draft_outline.json").read_text(encoding="utf-8"))["sections"]]:
        _card(out, f"{ch}.1", mtime=1000)
    _to_quality(out)
    run_iteration(out)
    for _ in range(MAX_STAGE_ATTEMPTS):
        p = _qc_report(out, {"V6": 1})
        data = json.loads(p.read_text(encoding="utf-8"))
        data["results"][0]["items"] = [{"loc": "C1.1 도표: 부르지 않음", "msg": "표를 부르지 않음"}]
        _j(p, data)
        later = float(load_state(out)["stage_started"]["quality"]) + 2  # _qc_report와 같은 시각 고정
        os.utime(p, (later, later))
        res = run_iteration(out)
    assert res["status"] == "halt" and "/techdoc-rewrite C1.1" in res["detail"]


def test_deepdive_runner_rebuilds_reflist(tmp_path, approved_plan, monkeypatch):
    """별첨 카드는 다 있는데 참고문헌이 KeyRef보다 뒤처짐 → 러너가 build_reflist를 직접 돌려 같은 wake-up에 완료."""
    out = approved_plan(tmp_path / "out", outline=True)
    st = init_state(out, title="예시 보고서", config={"deep_dive_auto": 1})
    for s in ("outline", "research", "write", "review"):
        st["stages"][s] = "completed"
    st["stages"]["deepdive"] = "in_progress"
    st["deepdive_targets"] = ["C1.1"]
    st["last_command"] = {"deepdive": "x"}
    save_state(out, st)
    _j(out / "writer_state.json", {"schema_version": "0.2.0", "appendices": [{"id": "A.1", "source_card_id": "C1.1"}]})
    _j(out / "cards" / "A.1.L1_card.json", {"card_id": "A.1.L1"})
    _keyref(out, "001_예시.md", "REF-001")
    _keyref(out, "002_예시.md", "REF-002")
    _j(out / "reference_list.json", {"document_type": "기술보고서", "refs": [{"id": "REF-001"}]})
    res = run_iteration(out)
    assert load_state(out)["stages"]["deepdive"] == "completed", res
    refs = json.loads((out / "reference_list.json").read_text(encoding="utf-8"))["refs"]
    assert [r["id"] for r in refs] == ["REF-001", "REF-002"]
    assert "build_reflist" in (out / "autopilot.log").read_text(encoding="utf-8")


def test_deepdive_runner_halts_on_dropped_keyref(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    st = init_state(out, title="예시 보고서", config={"deep_dive_auto": 1})
    for s in ("outline", "research", "write", "review"):
        st["stages"][s] = "completed"
    st["stages"]["deepdive"] = "in_progress"
    st["deepdive_targets"] = ["C1.1"]
    save_state(out, st)
    _j(out / "writer_state.json", {"schema_version": "0.2.0", "appendices": [{"id": "A.1", "source_card_id": "C1.1"}]})
    _j(out / "cards" / "A.1.L1_card.json", {"card_id": "A.1.L1"})
    _keyref(out, "001_예시.md", "REF-001")
    _keyref(out, "003_예시.md", "REF-003")  # 별첨 조사가 더함 — 참고문헌이 뒤처져 다시 만든다
    (out / "KeyRef" / "002_깨짐.md").write_text("머리 없음", encoding="utf-8")
    _j(out / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    res = run_iteration(out)
    assert res["status"] == "halt" and res["reason"] == "reflist_skipped"
    assert "002_깨짐.md" in res["detail"] and "--allow-skip" in res["detail"]


def test_render_doc_hint_has_title():
    text = (PLUGIN / "commands" / "techdoc-render.md").read_text(encoding="utf-8")
    hint = next(ln for ln in text.splitlines() if ln.startswith("argument-hint:"))
    assert "[--title TEXT]" in hint.split("--tree")[0]  # 기본 갈래(카드·md 입력)
