"""검증 F3 V-16 — INSTALL.md·USAGE.md가 지금 판을 설명한다.

옛 문서는 v1.0.0 그대로였다(「명령 11개」, Release에 없는 wrapped ZIP, 기획 우선 흐름 없음, 덱 의존성 없음,
「21개 모두 OK」라는 이룰 수 없는 조건). 판 번호는 plugin.json과 같아야 한다.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
VERSION = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
N_COMMANDS = len(list((PLUGIN / "commands").glob("*.md")))


@pytest.mark.parametrize("name", ["INSTALL.md", "USAGE.md"])
def test_v16_docs_current_version_and_flow(name):
    t = (PLUGIN / name).read_text(encoding="utf-8")
    head = "\n".join(t.splitlines()[:5])
    assert f"v{VERSION}" in head
    assert "v1.0.0" not in t
    assert f"{N_COMMANDS}" in t and "11개" not in t
    assert "-wrapped.zip" not in t
    assert "/techdoc-plan" in t and "/techdoc-plan-approve" in t and "/techdoc-deck" in t
    assert "$CLAUDE_PROJECT_DIR/output" in t or "프로젝트 폴더의 `output/`" in t


def test_v16_install_deps_and_doctor_condition():
    t = (PLUGIN / "INSTALL.md").read_text(encoding="utf-8")
    assert '".[pdf,docx,deck]"' in t
    assert "FAIL: 0" in t and "모두 `[OK]`" not in t
    assert f"techdoc-plugin-v{VERSION}.zip" in t


def test_v16_usage_approval_lines_are_ready_to_type():
    t = (PLUGIN / "USAGE.md").read_text(encoding="utf-8")
    assert "<승인 토큰>" not in t and "<토큰>" not in t
    assert '/techdoc-plan-approve 1a2b3c4d --doc "' in t
    assert '/techdoc-deck-approve 5c1e09ad --doc "' in t
    # 완성 원고에서 웹북 → 책 PDF → IR → 덱
    i = [t.index(k) for k in ("render/webbook", "--pdf", "--ir", "/techdoc-deck --doc")]
    assert i == sorted(i)
    # 사용자 전용 승인
    assert "사용자 전용" in t
