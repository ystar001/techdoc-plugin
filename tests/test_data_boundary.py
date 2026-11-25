"""R-data: 데이터 외부 반출 금지(P0) 공통 규칙이 조사·작성·검토·내보내기에 걸려 있는지."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RULE = ROOT / "prompts" / "_shared" / "data_boundary.md"
AGENTS = ["techdoc-researcher", "techdoc-writer", "techdoc-reviewer"]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_rdata_rule_file_has_key_sections():
    t = _read(RULE)
    for h in ("반드시 하지 말 것", "로컬 데이터", "외부", "금지 예", "허용", "조사 검색", "애매하면"):
        assert h in t, h
    assert "--push-notion" in t and "/techdoc-export-notion" in t


@pytest.mark.parametrize("name", AGENTS)
def test_rdata_agents_reference_rule(name):
    assert "_shared/data_boundary.md" in _read(ROOT / "agents" / f"{name}.md")


def test_rdata_researcher_query_rule():
    t = _read(ROOT / "agents" / "techdoc-researcher.md")
    assert "검색어" in t and "WebFetch" in t and "원고" in t


@pytest.mark.parametrize("cmd", ["techdoc-export-notion", "techdoc-autopilot"])
def test_rdata_commands_explicit_request_note(cmd):
    t = _read(ROOT / "commands" / f"{cmd}.md")
    assert "데이터 외부 반출" in t and "명시" in t


def test_rdata_autopilot_never_adds_push_notion():
    t = _read(ROOT / "commands" / "techdoc-autopilot.md")
    assert "스스로" in t and "--push-notion" in t


def test_rdata_rule_has_no_boundary_words():
    words_file = ROOT.parent / ".boundary_words.txt"
    if not words_file.exists():
        pytest.skip("boundary words 없음(공개 미러)")
    words = [w.strip() for w in _read(words_file).splitlines()
             if w.strip() and not w.startswith("#")]
    t = _read(RULE)
    assert [w for w in words if w in t] == []
