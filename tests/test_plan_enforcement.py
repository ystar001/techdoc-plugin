"""하위 단계 차단 — 명령 첫 단계·스크립트 진입점·목차 파생 (v1.12-p4, 결정 E24).

설계 노트 `docs/superpowers/notes/2026-11-25-planning-first-design.md` 3절(S1 목차 파생)·4절 ⑥·6.1~6.5.
- 막는 명령 문서는 첫 실행 블록이 `plan_gate check --stage <단계>`이고, 실패면 다른 단계를 실행하지 않는다.
- 단계를 실제로 하는 스크립트(autopilot_step·merge_research·render)도 같은 게이트로 거부한다(산출 파일 없음).
- 승인 뒤 `draft_outline.json`은 `plan_gate outline`이 기획서 6절에서 만들고 `plan/derived.json`에 해시로 묶는다.
- 승인 명령 글자(`plan_gate approve`)는 승인 명령 문서에만. 게이트를 끄는 플래그·환경 변수는 없다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pytest

from scripts import check_prompts
from scripts import plan_gate as cli
from scripts.parse_toc import assign_analysis_tag
from techdoc_core.plan.gate import (
    PLAN_REFUSED_EXIT,
    PlanGateError,
    check_gate,
    is_techdoc_project,
    require_plan,
)
from tests.plan_reviews import write_reviews

PLUGIN = Path(__file__).resolve().parents[1]

# 막는 명령(노트 6.1) → 게이트 단계. deck·edition 명령은 h5·i3에서 같은 머리 단계를 단다.
GATED = {
    "techdoc": "research",
    "techdoc-research": "research",
    "techdoc-write": "write",
    "techdoc-review": "review",
    "techdoc-deepdive": "deepdive",
    "techdoc-rewrite": "rewrite",
    "techdoc-enrich": "enrich",
    "techdoc-resume": "resume",
    "techdoc-render": "render",
    "techdoc-autopilot": "autopilot",
    "techdoc-autopilot-resume": "autopilot",
    "techdoc-export-wiki": "export_wiki",
    "techdoc-export-notion": "export_notion",
    "techdoc-deck": "deck",  # v1.12-h5
}
STOP_PHRASE = "실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고"
_FENCE = re.compile(r"^```[^\n]*\n(.*?)^```", re.S | re.M)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _run_main(monkeypatch, module, argv: list[str]) -> int:
    monkeypatch.setattr(sys, "argv", [module.__name__.rsplit(".", 1)[-1], *argv])
    return module.main()


# ── 명령 문서: 첫 실행 블록이 게이트 ──

def test_r_plan_gated_command_list_matches_lint():
    assert check_prompts.GATED_COMMANDS == GATED


@pytest.mark.parametrize("cmd,stage", sorted(GATED.items()))
def test_r_plan_gated_commands_check_first(cmd, stage):
    text = (PLUGIN / "commands" / f"{cmd}.md").read_text(encoding="utf-8")
    first = _FENCE.search(text)
    assert first, f"{cmd}: 실행 블록 없음"
    block = first.group(1)
    assert "python -m scripts.plan_gate check --doc" in block, f"{cmd}: 첫 실행 블록이 게이트가 아님"
    assert re.search(rf"--stage {re.escape(stage)}(\s|$)", block), f"{cmd}: 단계 {stage} 아님"
    if stage == "render":
        assert "--formats" in block  # 렌더는 형식이 필수(기획서 3절과 대조)
    assert STOP_PHRASE in text
    assert text.index(STOP_PHRASE) < text.index("```", first.end())  # 멈춤 규칙이 다음 블록보다 앞


def test_r_plan_gate_lint_clean_and_catches_missing(tmp_path):
    assert check_prompts.check_plan_gate(PLUGIN) == []
    (tmp_path / "commands").mkdir()
    (tmp_path / "commands" / "techdoc-write.md").write_text(
        "# 쓰기\n\n```bash\npython -m scripts.parse_toc x\n```\n", encoding="utf-8")
    (tmp_path / "commands" / "techdoc-review.md").write_text(
        "# 검토\n\n```bash\npython -m scripts.plan_gate check --doc \"$OUTPUT_DIR\" --stage write\n```\n"
        f"{STOP_PHRASE}한다.\n", encoding="utf-8")
    problems = check_prompts.check_plan_gate(tmp_path)
    assert any("techdoc-write.md" in p for p in problems)
    assert any("techdoc-review.md" in p and "review" in p for p in problems)


# ── 승인 글자는 승인 명령 문서에만 ──

def test_r_plan_approve_only_in_approve_command(tmp_path):
    assert check_prompts.check_approve_scope(PLUGIN) == []
    for rel in ("commands/techdoc-plan-approve.md", "commands/techdoc-write.md",
                "prompts/write_card.md", "agents/techdoc-writer.md", "scripts/autopilot/runner.py"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("python -m scripts.plan_gate approve --doc x --typed y --quote z\n", encoding="utf-8")
    hits = check_prompts.check_approve_scope(tmp_path)
    assert len(hits) == 4
    assert not any(h.startswith("commands/techdoc-plan-approve.md") for h in hits)
    # check_prompts 기본 검사에 두 규칙이 들어 있다
    assert any("plan_gate approve" in p or "승인" in p for p in check_prompts.check(tmp_path))


# ── 진입점 공용 함수 ──

def test_r_plan_require_plan_raises_and_normalizes_formats(tmp_path, approved_plan):
    bare = tmp_path / "bare"
    (bare / "cards").mkdir(parents=True)
    (bare / "writer_state.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PlanGateError) as e:
        require_plan(bare, "write")
    assert e.value.result.reason == "no_plan" and not e.value.result.ok
    assert "/techdoc-plan" in str(e.value)
    out = approved_plan(tmp_path / "out")
    # 쉼표 글은 형식 목록으로 — 글자 하나하나로 쪼개지 않는다
    assert require_plan(out, "render", formats="webbook, pdf").ok
    assert check_gate(out, "render", formats="webbook").ok
    with pytest.raises(PlanGateError) as e:
        require_plan(out, "render", formats="web_deck")
    assert e.value.result.reason == "stage_requirement"


def test_r_plan_techdoc_project_marker(tmp_path):
    ext = tmp_path / "ext" / "cards"
    ext.mkdir(parents=True)
    assert not is_techdoc_project(ext)
    # 이름만 plan인 폴더(파이썬 패키지·시험 자료 폴더 등)는 TechDoc 기획 폴더가 아니다
    (tmp_path / "ext" / "plan").mkdir()
    (tmp_path / "ext" / "plan" / "notes.txt").write_text("x", encoding="utf-8")
    assert not is_techdoc_project(ext)
    (tmp_path / "ext" / "plan" / "prelim").mkdir()  # 기획 중(예비 조사) 흔적은 프로젝트
    assert is_techdoc_project(ext)
    for marker in ("writer_state.json", "draft_outline.json"):
        d = tmp_path / marker.split(".")[0] / "cards"
        d.mkdir(parents=True)
        (d.parent / marker).write_text("{}", encoding="utf-8")
        assert is_techdoc_project(d)


# ── 스크립트 진입점 거부 ──

def _techdoc_out(tmp_path: Path, *, unapproved_plan: bool = False) -> Path:
    out = tmp_path / "out"
    (out / "cards").mkdir(parents=True)
    (out / "writer_state.json").write_text('{"schema_version": "0.2.0", "cards": {}}', encoding="utf-8")
    (out / "cards" / "1.1_card.json").write_text(
        '{"card_id":"1.1","title":"제목","sections":{"sec1":{"body":"본문."}}}', encoding="utf-8")
    (out / "research_round_A.json").write_text('{"refs_found": ["REF-001"]}', encoding="utf-8")
    (out / "document_final.json").write_text("{}", encoding="utf-8")
    if unapproved_plan:
        (out / "plan").mkdir()
        (out / "plan" / "기획서.md").write_bytes(
            (PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md").read_bytes())
        write_reviews(out)
    return out


# 내용 단계(autopilot·merge)는 기획서 없음·승인 없음 모두 막힌다. 변환 단계(render·export)는 기획서가 있는데
# 승인 안 됨일 때 막힌다(기획서 없는 기존 원고는 legacy로 통과 — 아래 legacy 시험).
_REFUSE_CASES = ([(e, u) for e in ("autopilot_step", "merge_research") for u in (False, True)]
                 + [(e, True) for e in ("render", "export_wiki", "export_notion")])


@pytest.mark.parametrize("entry,unapproved", _REFUSE_CASES)
def test_r_plan_entrypoints_refuse_without_approval(tmp_path, monkeypatch, capsys, entry, unapproved):
    from scripts import autopilot_step, export_notion, export_wiki, merge_research, render
    from scripts.autopilot.state import init_state, save_state

    out = _techdoc_out(tmp_path, unapproved_plan=unapproved)
    save_state(out, init_state(out, title="T", config={}, num_section_groups=2))
    monkeypatch.setenv("NOTION_TOKEN", "secret-test-token")
    before = _snapshot(tmp_path)
    if entry == "autopilot_step":
        rc = autopilot_step.main(["--doc", str(out)])
        res = json.loads(capsys.readouterr().out.strip())
        assert res["status"] == "halt" and res["reason"] == "plan_not_approved"
        assert res["plan_gate"] in ("no_plan", "not_approved")
        assert res.get("next_command")
    elif entry == "merge_research":
        rc = _run_main(monkeypatch, merge_research,
                       ["-i", str(out), "-o", str(out / "merged_research.json")])
    elif entry == "export_wiki":
        rc = export_wiki.main(["--doc", str(out), "--vault", str(tmp_path / "vault"),
                               "--create-vault"])
    elif entry == "export_notion":
        rc = _run_main(monkeypatch, export_notion, ["--doc", str(out), "--parent-page", "p" * 32])
    else:
        rc = _run_main(monkeypatch, render,
                       ["--tree", "--cards-dir", str(out / "cards"), "-o", str(out / "tree")])
        err = capsys.readouterr().err
        assert "기획" in err and "다음:" in err
    assert rc == PLAN_REFUSED_EXIT
    after = _snapshot(tmp_path)
    if entry == "autopilot_step":
        # v1.14 Task 11 리뷰: 실행 중(상태 파일 있음)에 막히면 멈춤만 기록한다(재개 명령이 알아보게) — 산출물은 없음
        rel = out.relative_to(tmp_path).as_posix()
        st = json.loads(after.pop(f"{rel}/autopilot_state.json"))
        before.pop(f"{rel}/autopilot_state.json")
        assert st["halt_reason"] == "plan_not_approved"
        assert after.pop(f"{rel}/autopilot.log", None) is not None
    assert after == before  # 산출 파일이 생기지 않는다(autopilot 밖은 상태도 바뀌지 않는다)


def test_r_plan_entrypoints_pass_with_approved_plan(tmp_path, monkeypatch, capsys, approved_plan):
    from scripts import autopilot_step, merge_research, render
    from scripts.autopilot.state import init_state, save_state

    out = _techdoc_out(tmp_path)
    approved_plan(out, outline=True)
    save_state(out, init_state(out, title="T", config={}, num_section_groups=2))
    rc = autopilot_step.main(["--doc", str(out)])
    res = json.loads(capsys.readouterr().out.strip())
    assert rc == 0 and not str(res.get("reason", "")).startswith("plan_")
    assert _run_main(monkeypatch, merge_research,
                     ["-i", str(out), "-o", str(out / "merged_research.json")]) == 0
    assert (out / "merged_research.json").is_file()
    capsys.readouterr()
    assert _run_main(monkeypatch, render, ["--tree", "--cards-dir", str(out / "cards"),
                                           "-o", str(out / "tree")]) == 0
    assert "plan: approved" in capsys.readouterr().out
    assert (out / "tree" / "INDEX.md").is_file()


def test_r_plan_external_render_not_gated_and_reported(tmp_path, monkeypatch, capsys):
    from scripts import render

    src = tmp_path / "series_src"  # TechDoc 흔적이 전혀 없는 원고(cards/ 아래가 아님)
    src.mkdir(parents=True)
    (src / "1.1_card.json").write_text(
        '{"card_id":"1.1","title":"제목","sections":{"sec1":{"body":"본문."}}}', encoding="utf-8")
    rc = _run_main(monkeypatch, render,
                   ["--tree", "--cards-dir", str(src), "-o", str(tmp_path / "tree")])
    assert rc == 0
    assert "plan: external" in capsys.readouterr().out
    assert (tmp_path / "tree" / "INDEX.md").is_file()


# ── 기존 원고(legacy) — 기획 흔적 없는 TechDoc 원고 (리뷰 1차 I1·I2) ──

def _legacy_out(tmp_path: Path, marker: str) -> Path:
    out = tmp_path / "legacy"
    (out / "cards").mkdir(parents=True)
    (out / "cards" / "1.1_card.json").write_text(
        '{"card_id":"1.1","title":"제목","sections":{"sec1":{"body":"본문."}}}', encoding="utf-8")
    if marker != "cards":
        (out / marker).write_text('{"schema_version": "0.2.0"}', encoding="utf-8")
    return out


@pytest.mark.parametrize("marker", ["writer_state.json", "draft_outline.json", "document_final.json",
                                    "cards"])
def test_r_plan_legacy_render_allowed_and_reported(tmp_path, monkeypatch, capsys, marker):
    from scripts import render

    out = _legacy_out(tmp_path, marker)
    for stage in ("render", "deck", "export_wiki", "export_notion"):
        r = check_gate(out / "cards", stage, formats="md")
        assert (r.ok, r.reason, r.plan) == (True, "legacy", "legacy"), stage
        assert "migrate" in r.detail
    rc = _run_main(monkeypatch, render, ["--tree", "--cards-dir", str(out / "cards"),
                                         "-o", str(tmp_path / "tree")])
    assert rc == 0
    line = next(ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("plan:"))
    assert line.startswith("plan: legacy — 기존 원고, 새 작업 전 migrate 권장")
    assert "plan_gate migrate" in line
    assert (tmp_path / "tree" / "INDEX.md").is_file()


@pytest.mark.parametrize("stage", ["research", "write", "rewrite", "enrich", "deepdive", "review",
                                   "resume", "autopilot"])
def test_r_plan_legacy_content_stages_blocked(tmp_path, stage):
    out = _legacy_out(tmp_path, "writer_state.json")
    r = check_gate(out, stage)
    assert (r.ok, r.reason) == (False, "no_plan")
    assert "migrate" in r.next_command


def test_r_plan_legacy_with_plan_dir_gets_full_gate(tmp_path, monkeypatch, capsys):
    """기획 흔적이 있는 plan/이 생기면(기획 중) 변환 단계도 전체 게이트 — 승인 전 렌더 거부."""
    from scripts import render

    out = _legacy_out(tmp_path, "writer_state.json")
    (out / "plan" / "prelim").mkdir(parents=True)
    assert check_gate(out / "cards", "render", formats="md").reason == "no_plan"
    before = _snapshot(tmp_path)
    rc = _run_main(monkeypatch, render, ["--tree", "--cards-dir", str(out / "cards"),
                                         "-o", str(tmp_path / "tree")])
    assert rc == PLAN_REFUSED_EXIT and _snapshot(tmp_path) == before
    (out / "plan" / "기획서.md").write_bytes(
        (PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md").read_bytes())
    write_reviews(out)
    assert check_gate(out / "cards", "render", formats="md").reason == "not_approved"


def test_r_plan_legacy_exports_pass_gate(tmp_path, monkeypatch, capsys):
    """M1 — 내보내기 진입점은 기존 원고(legacy)를 막지 않는다(게이트 다음 단계로 간다)."""
    from scripts import export_wiki

    out = _legacy_out(tmp_path, "writer_state.json")
    (out / "document_final.json").write_text("{}", encoding="utf-8")
    rc = export_wiki.main(["--doc", str(out), "--vault", str(tmp_path / "vault"), "--create-vault"])
    assert rc != PLAN_REFUSED_EXIT
    assert "plan: legacy" in capsys.readouterr().out


# ── 승인된 프로젝트가 스스로 낡지 않게 (리뷰 1차 I3) ──

def test_r_plan_extract_glossary_does_not_touch_derived_outline(tmp_path, monkeypatch,
                                                                 approved_plan):
    from scripts import extract_glossary
    from techdoc_core.qc.legacy.doc_metrics import load_glossary

    out = approved_plan(tmp_path / "out", outline=True)
    before = (out / "draft_outline.json").read_bytes()
    monkeypatch.setattr(extract_glossary, "build_rich_glossary", lambda d: {})
    monkeypatch.setattr(extract_glossary, "flatten_glossary", lambda rich: {"IoT": "사물인터넷"})
    assert extract_glossary.main(["--output", str(out)]) == 0
    assert (out / "draft_outline.json").read_bytes() == before
    assert check_gate(out, "write").ok
    side = json.loads((out / "outline_glossary.json").read_text(encoding="utf-8"))
    assert side == {"IoT": "사물인터넷"}
    g = load_glossary(out)  # 목차 용어집(기획서 8절) + 곁 파일
    assert g["IoT"] == "사물인터넷" and "의미 검색" in g


@pytest.mark.parametrize("rel", ["prompts/section_write.md", "prompts/review_consistency.md",
                                 "prompts/edit_rules.md"])
def test_r_plan_glossary_rerun_prompts_name_sidecar(rel):
    """다시 돌리기를 권하는 지시문은 파생 목차를 고치지 않고 곁 용어집에 더한다는 것을 알린다."""
    from scripts.extract_glossary import SIDECAR_GLOSSARY

    text = (PLUGIN / rel).read_text(encoding="utf-8")
    assert SIDECAR_GLOSSARY == "outline_glossary.json" and SIDECAR_GLOSSARY in text
    assert "기획서 8절" in text


def test_r_plan_extract_glossary_legacy_still_injects(tmp_path, monkeypatch):
    from scripts import extract_glossary

    out = tmp_path / "out"
    out.mkdir()
    (out / "draft_outline.json").write_text('{"title": "t", "sections": [], "glossary": {}}',
                                            encoding="utf-8")
    monkeypatch.setattr(extract_glossary, "build_rich_glossary", lambda d: {})
    monkeypatch.setattr(extract_glossary, "flatten_glossary", lambda rich: {"IoT": "사물인터넷"})
    assert extract_glossary.main(["--output", str(out)]) == 0
    data = json.loads((out / "draft_outline.json").read_text(encoding="utf-8"))
    assert data["glossary"] == {"IoT": "사물인터넷"}  # 기획서 없는 폴더는 옛 동작 그대로


def test_r_plan_parse_toc_refuses_derived_outline(tmp_path, monkeypatch, capsys, approved_plan):
    from scripts import parse_toc

    out = approved_plan(tmp_path / "out", outline=True)
    before = (out / "draft_outline.json").read_bytes()
    toc = tmp_path / "toc.txt"
    toc.write_text("1. 첫 장\n- 항목\n", encoding="utf-8")
    rc = _run_main(monkeypatch, parse_toc, ["--toc", str(toc), "--title", "t", "-o", str(out)])
    assert rc == 1
    assert "기획서" in capsys.readouterr().err
    assert (out / "draft_outline.json").read_bytes() == before
    assert check_gate(out, "write").ok


def test_r_plan_check_outline_must_be_derived(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    assert check_gate(out, "write", outline=out / "draft_outline.json").ok
    other = out / "final_outline.json"
    other.write_text('{"title": "t", "sections": []}', encoding="utf-8")
    r = check_gate(out, "write", outline=other)
    assert (r.ok, r.reason) == (False, "stage_requirement")
    assert "draft_outline.json" in r.detail
    assert cli.main(["check", "--doc", str(out), "--stage", "write", "--outline", str(other)]) == 1


def test_r_plan_render_format_not_in_plan_refused(tmp_path, monkeypatch, capsys, approved_plan):
    """렌더 형식이 기획서 3절에 없으면 거부 — 덱 기획만 있는 기획서로 책 렌더를 하지 못한다."""
    from scripts import render

    out = _techdoc_out(tmp_path)
    text = (PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md").read_bytes().decode("utf-8")
    text = text.replace("| webbook | expert, general | 원본 |\n", "")
    approved_plan(out, outline=True, text=text)
    before = _snapshot(tmp_path)
    rc = _run_main(monkeypatch, render, ["--webbook", "--cards-dir", str(out / "cards"),
                                         "-o", str(out / "web")])
    assert rc == PLAN_REFUSED_EXIT
    assert "stage_requirement" in capsys.readouterr().err
    assert _snapshot(tmp_path) == before


def _render_ns(**kw) -> argparse.Namespace:
    base = {"formats": None, "ir": False, "webbook": False, "pdf": False, "tree": False,
            "input": None, "cards_dir": None, "from_md": None, "project": None}
    base.update(kw)
    return argparse.Namespace(**base)


def _plan_without(rows: tuple[str, ...]) -> str:
    text = (PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md").read_bytes().decode("utf-8")
    for row in rows:
        assert row in text
        text = text.replace(row, "")
    return text


def test_r_plan_render_default_formats_from_plan_i2(tmp_path, capsys, approved_plan):
    """v1.12 최종 리뷰 I2 — --formats를 주지 않으면 3절 매체에 맞는 형식만(pdf 없는 기획서에서 막히지 않음)."""
    from scripts import render

    out = _techdoc_out(tmp_path)
    approved_plan(out, outline=True, text=_plan_without(("| pdf | expert | 원본, 배포본 |\n",)))
    ns = _render_ns(input=str(out / "document_final.json"))
    assert render._plan_gate(argparse.ArgumentParser(), ns) is None
    # 3절 webbook → 다쪽 웹북도(검증 F3 V-18 — 예전에는 단일 HTML만 만들고 웹북은 조용히 건너뜀)
    assert ns.formats == "webbook,html,docx,md"
    printed = capsys.readouterr().out.splitlines()
    assert printed[0].startswith("plan: approved")  # 보고 첫 줄은 그대로 기획 상태
    assert "렌더 형식(기획서 3절에서): webbook,html,docx,md" in printed
    # 기획서 CLI도 같은 형식으로 판정한다(명령 문서 0단계 — 형식을 비워 둔 경우)
    assert cli.main(["check", "--doc", str(out), "--stage", "render"]) == 0
    assert "렌더 형식(기획서 3절에서): webbook,html,docx,md" in capsys.readouterr().out


def test_r_plan_render_explicit_format_outside_plan_still_refused_i2(tmp_path, capsys,
                                                                     approved_plan):
    """I2 — 직접 준 형식이 3절에 없으면 게이트는 그대로 막는다."""
    from scripts import render

    out = _techdoc_out(tmp_path)
    approved_plan(out, outline=True, text=_plan_without(("| pdf | expert | 원본, 배포본 |\n",)))
    ns = _render_ns(input=str(out / "document_final.json"), formats="html,pdf")
    assert render._plan_gate(argparse.ArgumentParser(), ns) == PLAN_REFUSED_EXIT
    err = capsys.readouterr().err
    assert "stage_requirement" in err and "pdf" in err
    assert cli.main(["check", "--doc", str(out), "--stage", "render", "--formats", "html,pdf"]) == 1


def test_r_plan_render_no_book_media_refused_i2(tmp_path, capsys, approved_plan):
    """I2 — 3절에 책 매체가 없으면(덱만) 정할 형식이 없어 막고, 무엇이 비었는지 알린다."""
    from scripts import render

    out = _techdoc_out(tmp_path)
    text = _plan_without(("| pdf | expert | 원본, 배포본 |\n", "| webbook | expert, general | 원본 |\n"))
    text = text.replace("| pptx | general | 배포본 |", "| pptx | expert, general | 배포본 |")
    approved_plan(out, outline=True, text=text)
    ns = _render_ns(input=str(out / "document_final.json"))
    assert render._plan_gate(argparse.ArgumentParser(), ns) == PLAN_REFUSED_EXIT
    err = capsys.readouterr().err
    assert "렌더 형식(기획서 3절에서): 없음" in err and "렌더 형식이 주어지지 않음" in err


def test_r_plan_render_legacy_keeps_old_default_i2(tmp_path, capsys):
    """I2 — 기획서 없는 기존 원고는 예전 기본값 html,pdf,docx,md 그대로."""
    from scripts import render

    out = _legacy_out(tmp_path, "document_final.json")
    ns = _render_ns(input=str(out / "document_final.json"))
    assert render._plan_gate(argparse.ArgumentParser(), ns) is None
    assert ns.formats == "html,pdf,docx,md"
    printed = capsys.readouterr().out
    assert "plan: legacy" in printed and "기획서 3절" not in printed


# ── 목차 파생 ──

def test_r_plan_outline_derived_from_plan(tmp_path, monkeypatch, approved_plan):
    from techdoc_core.models import Outline
    from techdoc_core.plan import gate as gate_mod

    out = approved_plan(tmp_path / "out")
    # 목차 파생은 승인을 부르지 않는다
    monkeypatch.setattr(gate_mod, "approve", lambda *a, **k: pytest.fail("approve 호출"))
    assert cli.main(["outline", "--doc", str(out)]) == 0
    raw = (out / "draft_outline.json").read_bytes()
    data = json.loads(raw)
    assert list(data) == list(Outline(title="x").to_dict())  # 기존 draft_outline 형식 그대로
    assert data["title"] == "사내 문서 검색 시스템 기술보고서"
    assert [s["id"] for s in data["sections"]] == ["C1", "C2", "C3"]
    assert [s["title"] for s in data["sections"]] == ["지금 검색이 놓치는 것", "의미 검색과 혼합 검색",
                                                      "도입 순서"]
    c1 = data["sections"][0]
    assert c1["subtopics"] == ["키워드 검색은 표현이 다른 문서를 놓친다.", "키워드 검색 재현율 측정"]
    for s in data["sections"]:
        assert s["analysis_tags"] == assign_analysis_tag(s["title"], s["subtopics"])
        assert s["ref_ids"] == []
    assert data["glossary"] == {"의미 검색": "낱말이 아니라 뜻이 비슷한 문서를 찾는 검색"}
    derived = json.loads((out / "plan" / "derived.json").read_text(encoding="utf-8"))
    import hashlib
    assert derived["schema"] == "techdoc-plan-derived/1"
    assert derived["files"] == {"draft_outline.json": hashlib.sha256(raw).hexdigest()}
    assert check_gate(out, "research").ok
    # 결정적 — 다시 만들어도 같은 바이트
    assert cli.main(["outline", "--doc", str(out)]) == 0
    assert (out / "draft_outline.json").read_bytes() == raw


def test_r_plan_outline_refused_before_approval(tmp_path, capsys):
    out = tmp_path / "out"
    (out / "plan").mkdir(parents=True)
    (out / "plan" / "기획서.md").write_bytes(
        (PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md").read_bytes())
    write_reviews(out)
    assert cli.main(["outline", "--doc", str(out)]) == 1
    assert "not_approved" in capsys.readouterr().out
    assert not (out / "draft_outline.json").exists()
    assert cli.main(["outline", "--doc", str(tmp_path / "none")]) == 2


def test_r_plan_outline_hand_edit_is_stale(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out", outline=True)
    assert check_gate(out, "write").ok
    p = out / "draft_outline.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    data["sections"][0]["title"] = "손으로 바꾼 제목"
    hand = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    p.write_bytes(hand)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "stale")
    assert "draft_outline.json" in r.detail and "plan_gate outline" in r.next_command
    # 다시 파생하면 통과하고, 손으로 고친 목차는 지우지 않고 기록 폴더에 남긴다
    assert cli.main(["outline", "--doc", str(out)]) == 0
    assert check_gate(out, "write").ok
    kept = list((out / "plan" / "history").glob("draft_outline-*.json"))
    assert [k.read_bytes() for k in kept] == [hand]


def test_r_plan_existing_outline_kept_on_first_derive(tmp_path, approved_plan):
    """기존 프로젝트의 손 목차는 승인 뒤 첫 파생 때 덮어쓰기 전에 보관된다."""
    out = tmp_path / "out"
    out.mkdir()
    old = b'{"title": "old", "sections": []}'
    (out / "draft_outline.json").write_bytes(old)
    approved_plan(out)
    assert check_gate(out, "research").reason == "stale"
    assert cli.main(["outline", "--doc", str(out)]) == 0
    assert check_gate(out, "research").ok
    kept = list((out / "plan" / "history").glob("draft_outline-*.json"))
    assert [k.read_bytes() for k in kept] == [old]


# ── 우회 장치 없음 ──

class _CapturedError(Exception):
    pass


def _options_of(monkeypatch, fn) -> set[str]:
    seen: list[argparse.ArgumentParser] = []

    def grab(self, *a, **k):
        seen.append(self)
        raise _CapturedError

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", grab)
    with pytest.raises(_CapturedError):
        fn()
    opts: set[str] = set()
    stack = list(seen)
    while stack:
        ap = stack.pop()
        opts |= set(ap._option_string_actions)
        for act in ap._actions:
            if isinstance(act, argparse._SubParsersAction):
                stack += list(act.choices.values())
    return opts


def test_r_plan_no_bypass_flag(monkeypatch):
    from scripts import autopilot_step, merge_research, render

    bad = re.compile(r"(no|skip|bypass|without|ignore|force)[-_]?(plan|gate|approval)|plan[-_]?gate"
                     r"|skip[-_]?plan|allow[-_]?(unapproved|stale)", re.I)
    for name, fn in (("render", render.main), ("autopilot_step", lambda: autopilot_step.main([])),
                     ("merge_research", merge_research.main), ("plan_gate", lambda: cli.main([]))):
        opts = _options_of(monkeypatch, fn)
        assert opts, name
        assert [o for o in opts if bad.search(o)] == [], name
    monkeypatch.undo()
    # 환경 변수로 게이트를 끄지 않는다 — 게이트 코드가 읽는 환경 변수는 SOURCE_DATE_EPOCH(도장 시각)뿐
    env = re.compile(r"(?:environ(?:\.get)?\s*[\[(]\s*|getenv\(\s*)[\"']([A-Z_]+)")
    for rel in ("techdoc_core/plan/gate.py", "scripts/plan_gate.py", "scripts/autopilot_step.py",
                "scripts/merge_research.py"):
        names = set(env.findall((PLUGIN / rel).read_text(encoding="utf-8")))
        assert names <= {"SOURCE_DATE_EPOCH"}, (rel, names)
    render_env = set(env.findall((PLUGIN / "scripts" / "render.py").read_text(encoding="utf-8")))
    assert not [n for n in render_env if "PLAN" in n or "GATE" in n]
