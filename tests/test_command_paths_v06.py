"""검증 F3 V-06·V-14 — 명령 문서의 경로 규약.

스크립트는 플러그인 폴더에서 돌리고(`cd "${CLAUDE_PLUGIN_ROOT}"` 뒤 `python -m scripts.*`), 사용자 경로는
프로젝트 폴더(`$CLAUDE_PROJECT_DIR`) 기준 절대 경로로 넘긴다. 금지 꼴:
- 플러그인 폴더로 `cd`한 뒤 상대 경로 `./output`(플러그인 폴더 안을 보게 됨 — V-06)
- 프로젝트 폴더로 `cd`한 뒤 `python -m scripts.*`(No module named scripts — V-14)
- `python -m scripts.*`가 든 bash 블록에 플러그인 폴더 `cd`가 없음(V-14)
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

CMD = Path(__file__).resolve().parents[1] / "commands"
DOCS = sorted(CMD.glob("*.md"))
CD_PLUGIN = re.compile(r'cd\s+"?\$\{CLAUDE_PLUGIN_ROOT\}"?')
CD_PROJECT = re.compile(r'cd\s+"?\$\{?CLAUDE_PROJECT_DIR\}?"?')
RUN = re.compile(r"^\s*(?:[A-Z_]+=\S+\s+)*python3?\s+-m\s+scripts\.", re.M)
FENCE = re.compile(r"```(\w*)\n(.*?)```", re.S)
PATHS_MARK = "<!-- techdoc:paths -->"


def test_v06_all_24_commands_scanned():
    assert len(DOCS) == 24


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_v06_no_relative_output_default(doc):
    t = doc.read_text(encoding="utf-8")
    assert "./output" not in t and "./demo_output" not in t, "상대 출력 경로 — $CLAUDE_PROJECT_DIR 기준 절대 경로로"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_v14_no_cd_project_then_scripts(doc):
    t = doc.read_text(encoding="utf-8")
    assert not CD_PROJECT.search(t), "프로젝트 폴더로 cd한 뒤 python -m scripts.* 는 모듈을 못 찾는다"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_v14_every_scripts_block_cds_to_plugin_root(doc):
    t = doc.read_text(encoding="utf-8")
    bad = []
    for lang, body in FENCE.findall(t):
        if lang not in ("bash", "sh", ""):
            continue
        m = RUN.search(body)
        if not m:
            continue
        cd = CD_PLUGIN.search(body)
        # 갱신은 옛 판 폴더를 작업 폴더로 잡지 않게 PYTHONPATH로 플러그인 폴더를 준다(cd 대신)
        via_path = 'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}"' in body[m.start():m.end()]
        if not via_path and (cd is None or cd.start() > m.start()):
            bad.append(body.strip().splitlines()[0])
    assert not bad, f"플러그인 폴더 cd 없이 python -m scripts.*: {bad}"


def test_v06_doctor_default_output_is_project(monkeypatch, tmp_path):
    """doctor 기본 점검 폴더는 사용자 프로젝트의 output — 플러그인 폴더 안에 output/을 만들지 않는다."""
    from scripts.doctor import default_output_dir

    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    assert Path(default_output_dir()) == tmp_path / "output"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_v06_paths_convention_marker(doc):
    t = doc.read_text(encoding="utf-8")
    if "python -m scripts." in t or "python3 -m scripts." in t:
        assert PATHS_MARK in t, "경로 규약 표지(<!-- techdoc:paths -->)가 없음"
        after = t.split(PATHS_MARK, 1)[1][:800]
        assert "$CLAUDE_PROJECT_DIR/output" in after and "CLAUDE_PLUGIN_ROOT" in after
