"""v1.14 Task 9 — 단계 여덟과 산출물로 본 완료 조건(done.py). 고정물은 중립 문장·가짜 id만."""
from __future__ import annotations

import json
import os
from pathlib import Path

from scripts.autopilot import done
from scripts.autopilot.chunks import STAGE_ORDER, pick_next_chunk
from scripts.autopilot.state import init_state, scan_completed_stages


def _j(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _outline(out: Path, ids=("1", "2")) -> None:
    _j(out / "draft_outline.json", {"title": "가짜", "sections": [{"id": i, "title": f"장{i}"} for i in ids]})


def test_stage_order_is_eight():
    assert STAGE_ORDER == ("outline", "research", "write", "review", "deepdive", "edit", "quality", "render")
    assert done.STAGE_ORDER == STAGE_ORDER


def test_legacy_stage_map():
    assert done.LEGACY_STAGES["research_A"] == "research"
    assert done.LEGACY_STAGES["merge_research"] == "research"
    assert done.LEGACY_STAGES["write_C"] == "write"


def test_research_missing_keyref_not_done(tmp_path):
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}, {"id": "REF-002"}]})
    (tmp_path / "KeyRef").mkdir()
    (tmp_path / "KeyRef" / "REF-001.md").write_text("x", encoding="utf-8")
    ok, why = done.stage_done(tmp_path, "research", {})
    assert not ok and "REF-002" in why
    (tmp_path / "KeyRef" / "REF-002.md").write_text("x", encoding="utf-8")
    assert done.stage_done(tmp_path, "research", {})[0]


def test_research_empty_refs_not_done(tmp_path):
    _j(tmp_path / "reference_list.json", {"refs": []})
    assert not done.stage_done(tmp_path, "research", {})[0]


def test_partial_cards_not_done(tmp_path):
    _outline(tmp_path)
    _j(tmp_path / "cards" / "1.1.1_card.json", {"id": "1.1.1"})
    ok, why = done.stage_done(tmp_path, "write", {})
    assert not ok and "2" in why and "1.1.1" not in why
    _j(tmp_path / "cards" / "2.1.1_card.json", {"id": "2.1.1"})
    assert done.stage_done(tmp_path, "write", {})[0]


def test_chapter_prefix_does_not_match_ten(tmp_path):
    _outline(tmp_path, ("1",))
    _j(tmp_path / "cards" / "10.1.1_card.json", {})
    assert not done.stage_done(tmp_path, "write", {})[0]


def test_unreadable_card_not_done(tmp_path):
    _outline(tmp_path, ("1",))
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards" / "1.1.1_card.json").write_text("{깨짐", encoding="utf-8")
    ok, why = done.stage_done(tmp_path, "write", {})
    assert not ok and "1.1.1" in why


def test_writer_in_progress_not_done(tmp_path):
    _outline(tmp_path, ("1",))
    _j(tmp_path / "cards" / "1.1.1_card.json", {})
    _j(tmp_path / "writer_state.json",
       {"section_states": {"1": {"cards": [{"id": "1.1.1", "status": "writing"}]}}})
    ok, why = done.stage_done(tmp_path, "write", {})
    assert not ok and "1.1.1" in why


def test_review_skipped_without_domain(tmp_path):
    state = init_state(tmp_path, "T", {})
    assert state["stages"]["review"] == "skipped"
    ok, _ = done.stage_done(tmp_path, "review", state)
    assert ok  # 건너뜀은 완료로 본다


def test_review_requires_file_when_domain(tmp_path):
    state = {"config": {"domain": "tech"}}
    ok, why = done.stage_done(tmp_path, "review", state)
    assert not ok and "tech" in why


def test_review_legacy_filename_done(tmp_path, monkeypatch):
    state = {"config": {"domain": "tech"}}
    _j(tmp_path / "domain_review.json", {"sections": []})
    called = {}

    def fake(path, doc, stage):
        called["args"] = (path.name, doc, stage)
        return 0

    monkeypatch.setattr("scripts.review_rules.check_review_json", fake)
    assert done.stage_done(tmp_path, "review", state)[0]
    assert called["args"] == ("domain_review.json", tmp_path, "review")


def test_review_shape_fail_not_done(tmp_path, monkeypatch):
    _j(tmp_path / "domain_review_tech.json", {})
    monkeypatch.setattr("scripts.review_rules.check_review_json", lambda *a, **k: 1)
    ok, why = done.stage_done(tmp_path, "review", {"config": {"domain": "tech"}})
    assert not ok and "꼴 검사" in why


def test_deepdive_skipped_without_request(tmp_path):
    assert done.stage_done(tmp_path, "deepdive", {"config": {}})[0]


def _refs_ok(out: Path) -> None:
    """별첨 완료는 참고문헌이 KeyRef와 맞아야 한다(Task 11c) — 맞는 한 쌍."""
    _j(out / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    (out / "KeyRef").mkdir(exist_ok=True)
    (out / "KeyRef" / "REF-001.md").write_text("x", encoding="utf-8")


def test_deepdive_needs_card_per_target(tmp_path):
    _refs_ok(tmp_path)
    state = {"config": {"deep_dive_auto": 2}, "deepdive_targets": ["A.1", "A.2"]}
    _j(tmp_path / "cards" / "A.1.L1_card.json", {})
    ok, why = done.stage_done(tmp_path, "deepdive", state)
    assert not ok and "A.2" in why
    _j(tmp_path / "cards" / "A.2.L1_card.json", {})
    assert done.stage_done(tmp_path, "deepdive", state)[0]


def test_deepdive_targets_from_writer_state(tmp_path):
    _refs_ok(tmp_path)
    _j(tmp_path / "writer_state.json", {"appendices": [{"id": "A.1", "source_card_id": "1.1.1"}]})
    state = {"config": {"deep_dive": True}}
    assert not done.stage_done(tmp_path, "deepdive", state)[0]
    _j(tmp_path / "cards" / "A.1.L1_card.json", {})
    assert done.stage_done(tmp_path, "deepdive", state)[0]


def test_edit_uses_edit_status(tmp_path, monkeypatch):
    monkeypatch.setattr("techdoc_core.edit.preserve.edit_status", lambda out: "in_progress")
    assert not done.stage_done(tmp_path, "edit", {})[0]
    monkeypatch.setattr("techdoc_core.edit.preserve.edit_status", lambda out: "done")
    assert done.stage_done(tmp_path, "edit", {})[0]


def test_quality_by_qc_report_and_outline_by_state(tmp_path):
    # quality는 상태가 아니라 qc 결과로 판정한다(Task 11c) — 상태 completed만으로는 완료가 아님
    assert not done.stage_done(tmp_path, "quality", {"stages": {"quality": "completed"}})[0]
    _j(tmp_path / "cards" / "1.1_card.json", {})  # 카드가 있어야 qc가 이 폴더를 출력 폴더로 고른다
    os.utime(tmp_path / "cards" / "1.1_card.json", (1000, 1000))
    _j(tmp_path / "qc_report.json", {"summary": {"blocking_total": 0}, "results": []})
    assert done.stage_done(tmp_path, "quality", {"stages": {"quality": "pending"}})[0]
    assert done.stage_done(tmp_path, "outline", {"stages": {"outline": "completed"}})[0]


def _fake_formats(monkeypatch, formats):
    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats", lambda out, project=None: formats)


def test_render_old_files_not_done(tmp_path, monkeypatch):
    _fake_formats(monkeypatch, ("webbook", "md"))
    wb = tmp_path / "render" / "webbook" / "index.html"
    wb.parent.mkdir(parents=True)
    wb.write_text("x", encoding="utf-8")
    md = tmp_path / "보고서_202601010000.md"
    md.write_text("x", encoding="utf-8")
    for f in (wb, md):
        os.utime(f, (1000, 1000))
    state = {"stage_started": {"render": 2000.0}}
    ok, why = done.stage_done(tmp_path, "render", state)
    assert not ok and "webbook" in why
    os.utime(wb, (3000, 3000))
    ok, why = done.stage_done(tmp_path, "render", state)
    assert not ok and "md" in why
    os.utime(md, (3000, 3000))
    assert done.stage_done(tmp_path, "render", state)[0]


def test_render_without_start_record_not_done(tmp_path, monkeypatch):
    _fake_formats(monkeypatch, ("md",))
    (tmp_path / "a.md").write_text("x", encoding="utf-8")
    assert not done.stage_done(tmp_path, "render", {})[0]


def test_scan_uses_stage_done(tmp_path, monkeypatch):
    _outline(tmp_path, ("1",))
    _j(tmp_path / "cards" / "1.1.1_card.json", {})
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    (tmp_path / "KeyRef").mkdir()
    (tmp_path / "KeyRef" / "REF-001.md").write_text("x", encoding="utf-8")
    got = scan_completed_stages(tmp_path)
    assert {"outline", "research", "write"} <= got
    for s in ("research", "write"):
        assert done.stage_done(tmp_path, s, {})[0]
    # 옛 판정 삭제 — reviews/*.md만으로는 검토 완료가 아니다
    (tmp_path / "reviews").mkdir()
    (tmp_path / "reviews" / "tech.md").write_text("x", encoding="utf-8")
    assert "review" not in scan_completed_stages(tmp_path)
    assert "review" not in scan_completed_stages(tmp_path, {"config": {"domain": "tech"}})  # 검토 JSON 없음


def test_init_state_eight_stages_and_resume(tmp_path):
    _outline(tmp_path, ("1",))
    state = init_state(tmp_path, "T", {"domain": "tech"}, resume_from_disk=True)
    assert tuple(state["stages"]) == STAGE_ORDER
    assert state["stages"]["outline"] == "completed"
    assert state["stages"]["review"] == "pending"
    assert state["stages"]["deepdive"] == "skipped"


def test_pick_next_chunk_linear():
    st = {"stages": {s: "pending" for s in STAGE_ORDER}}
    assert pick_next_chunk(st) == "outline"
    st["stages"]["outline"] = "completed"
    assert pick_next_chunk(st) == "research"
    st["stages"].update(research="completed", write="completed", review="skipped", deepdive="skipped")
    assert pick_next_chunk(st) == "edit"


def test_scan_review_with_domain_and_valid_json(tmp_path, monkeypatch):
    _j(tmp_path / "domain_review_tech.json", {"sections": []})
    monkeypatch.setattr("scripts.review_rules.check_review_json", lambda *a, **k: 0)
    assert "review" in scan_completed_stages(tmp_path, {"config": {"domain": "tech"}})
    assert "review" not in scan_completed_stages(tmp_path)  # state 없으면 건너뜀 — 완료로 세지 않음


def test_init_state_resume_marks_review_and_deepdive(tmp_path, monkeypatch):
    _refs_ok(tmp_path)
    _j(tmp_path / "domain_review_tech.json", {})
    _j(tmp_path / "cards" / "A.1.L1_card.json", {})
    _j(tmp_path / "writer_state.json", {"appendices": [{"id": "A.1", "source_card_id": "1.1.1"}]})
    monkeypatch.setattr("scripts.review_rules.check_review_json", lambda *a, **k: 0)
    st = init_state(tmp_path, "T", {"domain": "tech", "deep_dive_auto": 1}, resume_from_disk=True)
    assert st["stages"]["review"] == "completed"
    assert st["stages"]["deepdive"] == "completed"


def test_unreadable_chapter_overview_card_not_done(tmp_path):
    _outline(tmp_path, ("1",))
    _j(tmp_path / "cards" / "1.1.1_card.json", {})
    (tmp_path / "cards" / "1_card.json").write_text("{깨짐", encoding="utf-8")
    ok, why = done.stage_done(tmp_path, "write", {})
    assert not ok and "1" in why


def test_render_name_pattern_ignores_other_files(tmp_path, monkeypatch):
    _fake_formats(monkeypatch, ("md",))
    (tmp_path / "README.md").write_text("x", encoding="utf-8")
    state = {"stage_started": {"render": 0.0}}
    assert not done.stage_done(tmp_path, "render", state)[0]
    (tmp_path / "보고서_202601010000.md").write_text("x", encoding="utf-8")
    assert done.stage_done(tmp_path, "render", state)[0]


def test_legacy_stage_name_routes_to_new_stage(tmp_path):
    _j(tmp_path / "reference_list.json", {"refs": []})
    ok, why = done.stage_done(tmp_path, "research_A", {})
    assert not ok and "REF" in why
