"""v1.14 Task 10 — 시작 인자 저장·단계 명령 맞춤·반복 지시문 한 곳. 고정물은 중립 문장·가짜 값."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts import autopilot as ap_cli
from scripts.autopilot import commands

PLUGIN = Path(__file__).resolve().parent.parent
CMD_DIR = PLUGIN / "commands"
# argparse에만 있고 명령 문서 argument-hint에서 뺀 공통·내부 옵션(문서는 -o로 쓴다)
CLI_ONLY = {"--doc", "--num-section-groups", "--print-loop-prompt", "--loop-prompt", "--help"}
DOC_ONLY = set()


def _hint(name: str) -> str:
    text = (CMD_DIR / f"{name}.md").read_text(encoding="utf-8")
    m = re.search(r"^argument-hint:\s*(.+)$", text, re.M)
    assert m, name
    return m.group(1)


def _flags(text: str) -> set[str]:
    return set(re.findall(r"--[a-z][a-z0-9-]*", text))


def test_cli_flags_match_command_doc():
    parser_flags = set()
    import argparse

    orig = argparse.ArgumentParser.add_argument

    def spy(self, *a, **k):
        parser_flags.update(x for x in a if x.startswith("--"))
        return orig(self, *a, **k)

    argparse.ArgumentParser.add_argument = spy
    try:
        with pytest.raises(SystemExit):
            ap_cli.main(["--help"])
    finally:
        argparse.ArgumentParser.add_argument = orig
    assert (parser_flags - CLI_ONLY) == (_flags(_hint("techdoc-autopilot")) - DOC_ONLY)


CFG = {"domain": "market", "style": "개조식", "depth": "deep", "ref": ["url:https://example.org/a?x=1&y=2"],
       "deep_dive": "T1.1", "push_notion_parent_page": "pg123", "export_wiki_vault": "/v/ault"}


@pytest.mark.parametrize("stage", ["research", "write", "review", "deepdive", "edit", "render"])
def test_stage_command_flags_exist(stage, tmp_path):
    cmd = commands.stage_command(stage, tmp_path, CFG)
    assert cmd
    for line in cmd.splitlines():
        name = line.split()[0].lstrip("/")
        assert (CMD_DIR / f"{name}.md").is_file(), name
        hint = _hint(name)
        assert _flags(line) <= _flags(hint), (name, _flags(line) - _flags(hint))
        assert "--group" not in line
        assert "-o " in line or "--doc" in line


def test_script_stages_have_no_command(tmp_path):
    assert commands.stage_command("outline", tmp_path, CFG) is None
    # v1.14 Task 11c — quality는 qc 엔진 전체(/techdoc-qc)를 내보낸다
    assert commands.stage_command("quality", tmp_path, CFG) == f'/techdoc-qc "{tmp_path}"'


def test_stage_command_shapes(tmp_path):
    out = tmp_path / "o"
    assert commands.stage_command("research", out, CFG).startswith("/techdoc-research --outline ")
    assert "--depth deep" in commands.stage_command("research", out, CFG)
    assert '--ref "url:https://example.org/a?x=1&y=2"' in commands.stage_command("research", out, CFG)
    assert "--style 개조식" in commands.stage_command("write", out, CFG)
    assert "--domain market" in commands.stage_command("review", out, CFG)
    assert "--domain prose" in commands.stage_command("edit", out, CFG)
    assert commands.stage_command("review", out, {}) is None
    # 별첨은 대상 하나만 — 한 줄에 ;로 잇지 않는다
    dd = commands.stage_command("deepdive", out, {"deep_dive": "T1.1,T1.2"})
    assert dd.startswith("/techdoc-deepdive T1.1 ") and ";" not in dd


def test_deepdive_next_target_and_no_deep_dive(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    (tmp_path / "writer_state.json").write_text(json.dumps(
        {"appendices": [{"id": "A.1", "source_card_id": "T1.1"}]}), encoding="utf-8")
    (cards / "A.1.L1_card.json").write_text("{}", encoding="utf-8")
    cfg = {"deep_dive": "T1.1,T1.2"}
    assert commands.stage_command("deepdive", tmp_path, cfg).startswith("/techdoc-deepdive T1.2 ")
    assert commands.stage_command("deepdive", tmp_path, {**cfg, "no_deep_dive": True}) is None
    assert commands.stage_command("deepdive", tmp_path, {"deep_dive": "T1.1"}) is None  # 다 끝남


def _card(cards, cid, **kw):
    (cards / f"{cid}_card.json").write_text(
        json.dumps({"card_id": cid, "importance": "high", **kw}), encoding="utf-8")


def test_deepdive_auto_card_shape(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "T1.1", type="tech", importance="low")        # 중요도 낮음
    _card(cards, "T1.2", type="tech")                          # 대상
    _card(cards, "T1.3", type="product")                       # 제품 — 거부됨
    _card(cards, "C1", type="")                                # 장 개요
    _card(cards, "A.1.L1", type="tech")                        # 별첨
    _card(cards, "T1.4.L1", type="project", parent_id="T1.4")  # 분할 카드
    _card(cards, "T1.4.L2", type="project", parent_id="T1.4")
    _card(cards, "T1.5", type="tech")
    assert commands.deepdive_targets(tmp_path, {"deep_dive_auto": 5}) == ["T1.2", "T1.4", "T1.5"]
    assert commands.deepdive_targets(tmp_path, {"deep_dive_auto": 2}) == ["T1.2", "T1.4"]


def test_config_saves_start_args(tmp_path, approved_plan, capsys):
    out = approved_plan(tmp_path / "out")
    rc = ap_cli.main(["제목", "--doc", str(out), "--domain", "market", "--style", "개조식",
                      "--depth", "quick", "--ref", "url:https://example.org/a", "--ref", "site:example.org",
                      "--toc", "t.txt", "--no-deep-dive"])
    assert rc == 0
    cfg = json.loads((out / "autopilot_state.json").read_text(encoding="utf-8"))["config"]
    assert cfg["domain"] == "market" and cfg["style"] == "개조식" and cfg["depth"] == "quick"
    assert cfg["ref"] == ["url:https://example.org/a", "site:example.org"] and cfg["toc"] == "t.txt"
    assert cfg["no_deep_dive"] is True and not cfg["deep_dive_auto"]
    st = json.loads((out / "autopilot_state.json").read_text(encoding="utf-8"))["stages"]
    assert st["review"] == "pending" and st["deepdive"] == "skipped"


def test_exports_only_when_given(tmp_path):
    plain = commands.stage_command("render", tmp_path, {})
    assert "notion" not in plain and "wiki" not in plain and "\n" not in plain
    both = commands.stage_command("render", tmp_path, CFG).splitlines()
    assert len(both) == 3 and "export-notion" in both[1] and "export-wiki" in both[2]


def test_loop_prompt_single_source(tmp_path, capsys):
    resume = (CMD_DIR / "techdoc-autopilot-resume.md").read_text(encoding="utf-8")
    assert "ScheduleWakeup" not in resume and "autopilot_step" not in resume
    assert "--loop-prompt" in resume
    assert ap_cli.main(["--loop-prompt", "--doc", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert printed.strip() == commands.LOOP_PROMPT.format(output_dir=tmp_path.resolve()).strip()
    assert "여러 줄이면 줄마다" in printed and "CLAUDE_PLUGIN_ROOT" in printed
    assert "autopilot_step" in printed and '"run"' in printed and "ScheduleWakeup" in printed
    assert "approve" not in commands.LOOP_PROMPT  # 승인 명령을 부르는 글자 없음(승인은 사용자 전용)
    assert not (tmp_path / "autopilot_state.json").exists()
