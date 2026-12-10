"""v1.14 Task 11b — 자율 모드 실측이 드러낸 판정 결함.

A. 단계 완료 판정이 정본 산출 규약(그 단계를 만드는 명령 문서·역할 정의의 파일 이름·위치)을 본다 — KeyRef는
   `KeyRef/<번호>_<출처 줄임>.md`(frontmatter `id`)이고, 옛 `REF-001.md` 꼴도 계속 받는다.
B. 자율 모드 시작 게이트는 승인된 최신 기획서만 본다 — 파생 목차가 아예 없는 것은 outline 단계 몫.
C. 같은 단계를 다시 낼 때 「지우지 말고 빠진 것만 채운다」 한 줄과 판정 까닭.
D. 조사 지시문 틀의 산출 이름이 `merge_research`가 읽는 이름과 같다.
고정물은 새로 지은 중립 문장·가짜 id만.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from scripts.autopilot import commands, done
from techdoc_core.keyref_normalize import iter_keyrefs

PLUGIN = Path(__file__).resolve().parents[1]


def _j(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _keyref(out: Path, name: str, rid: str, excerpt: str = "예시 자료의 발췌 한 줄.") -> Path:
    p = out / "KeyRef" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\nid: {rid}\ncategory: 학술\nsource: 예시 기관\nreliability: 확인됨\nyear: 2024\n"
                 f"title: 예시 자료\nexcerpt: \"{excerpt}\"\n---\n\n본문 한 줄.\n", encoding="utf-8")
    return p


# ── A. KeyRef 찾기 — 정본 하나 ──

def test_iter_keyrefs_uses_frontmatter_id(tmp_path):
    _keyref(tmp_path, "001_예시.md", "REF-001")
    _keyref(tmp_path, "002_다른_예시.md", "REF-002")
    (tmp_path / "KeyRef" / "메모.md").write_text("머리 없음", encoding="utf-8")
    got = {rid: p.name for rid, p, _fm, _body in iter_keyrefs(tmp_path / "KeyRef")}
    assert got == {"REF-001": "001_예시.md", "REF-002": "002_다른_예시.md"}


def test_iter_keyrefs_legacy_name_only_when_asked(tmp_path):
    (tmp_path / "KeyRef").mkdir()
    (tmp_path / "KeyRef" / "REF-003.md").write_text("x", encoding="utf-8")
    assert not list(iter_keyrefs(tmp_path / "KeyRef"))
    got = [rid for rid, *_ in iter_keyrefs(tmp_path / "KeyRef", legacy_names=True)]
    assert got == ["REF-003"]


def test_iter_keyrefs_no_dir(tmp_path):
    assert list(iter_keyrefs(tmp_path / "없음")) == []


def test_qc_views_still_frontmatter_only(tmp_path):
    """qc 근거 보기는 옛 꼴 머리 없는 파일을 KeyRef로 세지 않는다(동작 그대로)."""
    from techdoc_core.qc.gates.evidence import load_keyref_views

    _keyref(tmp_path, "001_예시.md", "REF-001")
    (tmp_path / "KeyRef" / "REF-009.md").write_text("x", encoding="utf-8")
    views = load_keyref_views(tmp_path / "KeyRef")
    assert set(views) == {"REF-001"} and views["REF-001"].loc == "KeyRef/001_예시.md"


def test_research_done_with_canonical_keyref_names(tmp_path):
    """실측 P1 — 규약 꼴 KeyRef가 다 있으면 조사 완료(파일 이름에 기대지 않음)."""
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}, {"id": "REF-002"}]})
    _keyref(tmp_path, "001_예시.md", "REF-001")
    ok, why = done.stage_done(tmp_path, "research", {})
    assert not ok and "REF-002" in why
    _keyref(tmp_path, "002_다른_예시.md", "REF-002")
    assert done.stage_done(tmp_path, "research", {}) == (True, "")


def test_research_legacy_names_still_done(tmp_path):
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}, {"id": "REF-002"}]})
    (tmp_path / "KeyRef").mkdir()
    (tmp_path / "KeyRef" / "REF-001.md").write_text("x", encoding="utf-8")
    _keyref(tmp_path, "002_예시.md", "REF-002")  # 섞여 있어도
    assert done.stage_done(tmp_path, "research", {})[0]


def test_review_facts_finds_canonical_keyref(tmp_path):
    # F128 재현 — 정본 이름 KeyRef(`001_예시.md`)를 검토 사실 검사가 「파일 없음」으로 막지 않는다
    from techdoc_core.rules import review_facts as rf

    _keyref(tmp_path, "001_예시.md", "REF-001", excerpt="시범 구역의 물 사용량은 37% 줄었다.")
    review = {"card_reviews": [{"target_id": "1.1", "issues": [{
        "adds_fact": True, "checked": "원문", "locator": "REF-001 2쪽",
        "added": "물 사용량이 37% 줄었다"}]}]}
    assert rf.check_review(review, doc=tmp_path) == []
    review["card_reviews"][0]["issues"][0]["added"] = "물 사용량이 45% 줄었다"
    probs = rf.check_review(review, doc=tmp_path)
    assert len(probs) == 1 and "45" in probs[0].message and "파일 없음" not in probs[0].message


def test_review_facts_legacy_and_unpadded(tmp_path):
    from techdoc_core.rules import review_facts as rf

    (tmp_path / "KeyRef").mkdir()
    (tmp_path / "KeyRef" / "REF-007.md").write_text("예시 값 12.5톤.", encoding="utf-8")
    review = {"card_reviews": [{"target_id": "1.1", "issues": [{
        "adds_fact": True, "checked": "원문", "locator": "REF-7 1쪽", "added": "12.5톤"}]}]}
    assert rf.check_review(review, doc=tmp_path) == []
    review["card_reviews"][0]["issues"][0]["locator"] = "REF-008 1쪽"
    probs = rf.check_review(review, doc=tmp_path)
    assert len(probs) == 1 and "KeyRef 파일 없음: REF-008" in probs[0].message


# ── A. 전 단계 감사 — 정본 꼴 산출물이 있으면 각 단계가 완료 ──

def _canon_outline(out: Path) -> None:
    # `scripts.plan_gate.derive_outline` 꼴 — 장 id는 기획서 6절 장 id(C1)
    _j(out / "draft_outline.json", {"title": "예시", "sections": [{"id": "C1", "title": "첫 장"}]})


def test_canonical_outline_done(tmp_path):
    _canon_outline(tmp_path)  # 러너가 `plan_gate outline`으로 쓰는 파일
    assert done.stage_done(tmp_path, "outline", {})[0]


def test_canonical_research_done(tmp_path):
    # commands/techdoc-research.md · agents/techdoc-researcher.md · prompts/keyref_schema.md 「파일명 규칙」
    _keyref(tmp_path, "001_예시.md", "REF-001")
    from scripts.build_reflist import build_reflist

    data = build_reflist(tmp_path / "KeyRef")
    _j(tmp_path / "reference_list.json", data)
    assert [r["id"] for r in data["refs"]] == ["REF-001"]
    assert done.stage_done(tmp_path, "research", {})[0]


def test_canonical_write_done(tmp_path):
    # agents/techdoc-writer.md — 개요 `<섹션 id>_card.json`, 카드 `<섹션 id>.<순번>_card.json`
    _canon_outline(tmp_path)
    _j(tmp_path / "cards" / "C1_card.json", {"card_id": "C1", "type": "overview"})
    _j(tmp_path / "cards" / "C1.1_card.json", {"card_id": "C1.1", "type": "tech"})
    _j(tmp_path / "writer_state.json",
       {"section_states": {"C1": {"cards": [{"id": "C1.1", "status": "completed"}]}}})
    assert done.stage_done(tmp_path, "write", {})[0]


def test_canonical_review_done(tmp_path, monkeypatch):
    # commands/techdoc-review.md — `$OUTPUT_DIR/domain_review_$DOMAIN.json`
    _j(tmp_path / "domain_review_tech.json", {"sections": []})
    seen = {}

    def fake(path, doc, stage):
        seen["name"] = path.name
        return 0

    monkeypatch.setattr("scripts.review_rules.check_review_json", fake)
    assert done.stage_done(tmp_path, "review", {"config": {"domain": "tech"}})[0]
    assert seen["name"] == "domain_review_tech.json"


def test_canonical_deepdive_done(tmp_path):
    # commands/techdoc-deepdive.md — `$OUTPUT_DIR/cards/A.<번호>.L1_card.json`·`…L2_card.json`
    _j(tmp_path / "writer_state.json", {"appendices": [{"id": "A.1", "source_card_id": "C1.1"}]})
    _j(tmp_path / "cards" / "A.1.L1_card.json", {"card_id": "A.1.L1", "parent_id": "A.1"})
    _j(tmp_path / "cards" / "A.1.L2_card.json", {"card_id": "A.1.L2", "parent_id": "A.1"})
    _keyref(tmp_path, "001_예시.md", "REF-001")  # 별첨 뒤 참고문헌이 KeyRef와 맞음(Task 11c)
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    state = {"config": {"deep_dive_auto": 1}, "deepdive_targets": ["C1.1"]}
    assert done.stage_done(tmp_path, "deepdive", state)[0]


def test_canonical_edit_done(tmp_path):
    # commands/techdoc-review.md 편집 갈래 — 빈 결과 `edit/edit_result_r<N>.json`이면 끝
    _j(tmp_path / "edit" / "edit_result_r1.json",
       {"fixed": [], "kept": [], "retry": [], "remaining": [], "carry": []})
    assert done.stage_done(tmp_path, "edit", {})[0]


def test_canonical_quality_done(tmp_path):
    # commands/techdoc-qc.md — 결과 `<카드 폴더의 부모>/qc_report.json`, 막음 0(Task 11c)
    _j(tmp_path / "cards" / "C1.1_card.json", {"card_id": "C1.1"})
    os.utime(tmp_path / "cards" / "C1.1_card.json", (1000, 1000))
    _j(tmp_path / "qc_report.json", {"summary": {"blocking_total": 0}, "results": []})
    assert done.stage_done(tmp_path, "quality", {})[0]


def test_canonical_render_done(tmp_path, monkeypatch):
    # scripts/render.py — 웹북 `<출력>/render/webbook/index.html`, 그 밖은 `<제목>_<YYYYMMDDHHMM>.<형식>`
    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats",
                        lambda out, project=None: ("webbook", "html", "pdf", "docx", "md"))
    wb = tmp_path / "render" / "webbook" / "index.html"
    wb.parent.mkdir(parents=True)
    wb.write_text("x", encoding="utf-8")
    for ext in ("html", "pdf", "docx", "md"):
        (tmp_path / f"예시보고서_202612101200.{ext}").write_text("x", encoding="utf-8")
    for f in [wb, *tmp_path.glob("예시보고서_*")]:
        os.utime(f, (3000, 3000))
    assert done.stage_done(tmp_path, "render", {"stage_started": {"render": 2000.0}})[0]


# ── B. 시작 게이트는 승인만 본다 ──

def _start(out: Path, capsys) -> tuple[int, str, str]:
    from scripts import autopilot

    rc = autopilot.main(["보고서", "--doc", str(out), "--print-loop-prompt"])
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_start_allowed_when_outline_not_derived_yet(tmp_path, capsys, approved_plan):
    """실측 P2 — 승인만 있고 파생 목차가 없음(derived.json에는 목록이 있음) → 시작, outline 단계가 파생."""
    from scripts.autopilot.runner import run_iteration

    out = approved_plan(tmp_path / "out", outline=True)
    (out / "draft_outline.json").unlink()
    stamp = (out / "plan" / "approval.json").read_bytes()
    rc, prompt, err = _start(out, capsys)
    assert rc == 0, err
    assert "autopilot_step" in prompt
    res = run_iteration(out)
    assert res["status"] == "run" and res["stage"] == "research"
    assert (out / "draft_outline.json").is_file()
    st = json.loads((out / "autopilot_state.json").read_text(encoding="utf-8"))
    assert st["stages"]["outline"] == "completed"
    assert (out / "plan" / "approval.json").read_bytes() == stamp  # 승인 파일은 그대로


def test_start_refused_when_derived_outline_is_stale(tmp_path, capsys, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    p = out / "draft_outline.json"
    p.write_text(p.read_text(encoding="utf-8").replace("\n", "\n ", 1), encoding="utf-8")
    rc, _, err = _start(out, capsys)
    assert rc != 0
    assert "halt_reason: plan_stale" in err
    nxt = [ln for ln in err.splitlines() if ln.startswith("다음:")]
    assert nxt and "plan_gate outline" in nxt[0]
    assert "--revise" not in err and "/techdoc-plan-approve" not in err  # 재승인을 권하지 않음
    assert not (out / "autopilot_state.json").exists()


def test_start_refused_when_approval_is_stale(tmp_path, capsys, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    md = out / "plan" / "기획서.md"
    md.write_bytes(md.read_bytes().replace("차분하고 믿음직한".encode(), "차분하고 든든한".encode()))
    rc, _, err = _start(out, capsys)
    assert rc != 0 and "halt_reason: plan_stale" in err
    assert "--revise" in err and "/techdoc-plan-approve" in err


def test_derived_stale_next_line_is_derive_only(tmp_path, approved_plan):
    """다른 단계도 파생 낡음이면 파생 명령만 안내한다."""
    from techdoc_core.plan.gate import check_gate

    out = approved_plan(tmp_path / "out", outline=True)
    p = out / "draft_outline.json"
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    r = check_gate(out, "research")
    assert not r.ok and r.reason == "stale"
    assert "plan_gate outline" in r.next_command and "--revise" not in r.next_command
    # 자율 모드 밖 단계는 파생 목차가 없을 때도 그대로 막는다(목차 없이 조사하지 않음)
    p.unlink()
    assert not check_gate(out, "research").ok


# ── C. 다시 내기 규약 ──

def test_stage_command_first_attempt_has_no_retry_line(tmp_path):
    cmd = commands.stage_command("research", tmp_path, {})
    assert cmd.startswith("/techdoc-research ") and "\n" not in cmd


def test_stage_command_retry_line_carries_reason(tmp_path):
    why = "KeyRef 파일 없음 2건: REF-001, REF-002"
    cmd = commands.stage_command("research", tmp_path, {}, attempt=2, why=why)
    first, *rest = cmd.splitlines()
    assert first == commands.stage_command("research", tmp_path, {})
    assert rest == [commands.RETRY_LINE.format(why=why)]
    assert "지우지 말고" in rest[0] and why in rest[0]
    assert rest[0].startswith("다시 내기:") and "「다시 내기:」" in commands.LOOP_PROMPT  # 반복 지시문이 그 줄을 설명


def test_runner_retry_emits_reason_and_still_counts_failures(tmp_path, approved_plan):
    """다시 낼 때 까닭 줄이 붙어도(까닭이 회차마다 바뀌어도) 실패 수는 쌓이고 3번째 판정에서 멈춘다."""
    from scripts.autopilot.runner import MAX_STAGE_ATTEMPTS, run_iteration
    from scripts.autopilot.state import init_state, save_state

    out = approved_plan(tmp_path / "out", outline=True)
    save_state(out, init_state(out, title="T", config={}))
    res = run_iteration(out)
    assert res["stage"] == "research" and res["attempt"] == 1 and "\n" not in res["command"]
    for n in range(1, MAX_STAGE_ATTEMPTS):
        _keyref(out, f"{n:03d}_예시.md", f"REF-{n:03d}")  # 조금씩 늘지만 reference_list가 없음
        _j(out / "reference_list.json", {"refs": [{"id": f"REF-{i:03d}"} for i in range(1, n + 2)]})
        res = run_iteration(out)
        assert res["status"] == "run" and res["attempt"] == n + 1
        line = res["command"].splitlines()[1]
        assert "지우지 말고" in line and f"REF-{n + 1:03d}" in line
    res = run_iteration(out)
    assert res["status"] == "halt" and res["reason"] == "stage_failures_exceeded"


def test_status_explains_attempt_and_failures(tmp_path):
    from scripts.autopilot import control
    from scripts.autopilot.state import init_state

    st = init_state(tmp_path, title="T", config={})
    st["attempts"] = {"research": 2}
    text = "\n".join(control.status_lines(st, tmp_path))
    assert "failures: research 2" in text
    assert "step의 attempt" in text and "failures + 1" in text  # 두 값의 뜻을 한 줄로 적는다


# ── C·D. 문서 ──

def test_research_command_doc_has_rerun_rule():
    text = (PLUGIN / "commands" / "techdoc-research.md").read_text(encoding="utf-8")
    assert "TODO: 향후 구현" not in text
    assert "지우지 말고" in text


def test_research_brief_names_match_merge_research():
    text = (PLUGIN / "prompts" / "briefs" / "research.md").read_text(encoding="utf-8")
    from scripts import merge_research

    src = Path(merge_research.__file__).read_text(encoding="utf-8")
    assert 'glob("research_round_*.json")' in src
    assert "research_round_{그룹}.json" in text and "research_{그룹}.json" not in text
    assert "KeyRef/REF-*.md" not in text and re.search(r"KeyRef/<번호>_<출처 줄임>\.md", text)


@pytest.mark.parametrize("stage", done.STAGE_ORDER)
def test_every_stage_has_canonical_test(stage):
    assert f"test_canonical_{stage}_done" in globals()


# ── 리뷰 고침 ──

def test_no_legacy_keyref_glob_in_docs():
    """안내문이 KeyRef를 `KeyRef/REF-*` 꼴로 가리키지 않는다 — 정본 이름은 `<번호>_<출처 줄임>.md`, REF 번호는 frontmatter `id`."""
    bad = []
    for sub in ("commands", "prompts", "agents"):
        for p in sorted((PLUGIN / sub).rglob("*.md")):
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"KeyRef/REF-[*0-9x{<]", line):
                    bad.append(f"{p.relative_to(PLUGIN)}:{n}")
    assert bad == []


def test_start_refused_when_outline_deleted_mid_run(tmp_path, capsys, approved_plan):
    """outline이 끝난 뒤 목차가 지워지면 완화하지 않는다 — 다시 파생하라고 막는다."""
    from scripts.autopilot.runner import run_iteration
    from scripts.autopilot.state import init_state, save_state

    out = approved_plan(tmp_path / "out", outline=True)
    (out / "draft_outline.json").unlink()
    save_state(out, init_state(out, title="T", config={}))
    assert run_iteration(out)["stage"] == "research"  # outline 파생됨(completed)
    (out / "draft_outline.json").unlink()
    res = run_iteration(out)
    assert res == {"status": "halt", "reason": "plan_stale"}
    from techdoc_core.plan.gate import check_gate

    r = check_gate(out, "autopilot")
    assert not r.ok and "plan_gate outline" in r.next_command


def test_research_not_done_when_keyref_dropped_from_reflist(tmp_path):
    _keyref(tmp_path, "001_예시.md", "REF-001")
    _keyref(tmp_path, "002_예시.md", "REF-002")
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}],
                                          "_meta": {"skipped": 1, "skipped_files": ["002_예시.md"]}})
    ok, why = done.stage_done(tmp_path, "research", {})
    assert not ok and "1건" in why and "--allow-skip" in why
    # build_reflist --allow-skip으로 일부러 뺀 것은 기록(_meta.allow_skip)과 견주어 받는다
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}],
                                          "_meta": {"skipped": 1, "skipped_files": ["002_예시.md"],
                                                    "allow_skip": True}})
    assert done.stage_done(tmp_path, "research", {})[0]


def test_research_not_done_when_reflist_is_behind_keyref(tmp_path):
    """다시 실행에서 KeyRef를 더했는데 build_reflist를 다시 돌리지 않음 → 미완."""
    _keyref(tmp_path, "001_예시.md", "REF-001")
    _keyref(tmp_path, "002_예시.md", "REF-002")
    _j(tmp_path / "reference_list.json", {"refs": [{"id": "REF-001"}]})
    ok, why = done.stage_done(tmp_path, "research", {})
    assert not ok and "1건" in why


def test_build_reflist_records_allow_skip(tmp_path, monkeypatch):
    from scripts import build_reflist

    _keyref(tmp_path, "001_예시.md", "REF-001")
    (tmp_path / "KeyRef" / "002_깨짐.md").write_text("머리 없음", encoding="utf-8")
    for flag, want in (([], None), (["--allow-skip"], True)):
        monkeypatch.setattr("sys.argv", ["build_reflist", "--keyref", str(tmp_path / "KeyRef"),
                                         "-o", str(tmp_path), *flag])
        build_reflist.main()
        meta = json.loads((tmp_path / "reference_list.json").read_text(encoding="utf-8"))["_meta"]
        assert meta.get("allow_skip") is want and meta["skipped_files"] == ["002_깨짐.md"]


def test_loop_prompt_retry_applies_to_all_lines():
    assert "위 명령 모두" in commands.LOOP_PROMPT
