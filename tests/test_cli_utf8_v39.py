"""V-39 — Windows cp949 표준 출력(리다이렉트·파이프)에서 한글·상자 글자를 찍는 CLI가 죽지 않는다.

모든 `python -m scripts.*` 진입점은 `scripts` 패키지를 먼저 읽는다 — `scripts/__init__.py` 한 곳에서
표준 출력·오류를 UTF-8(errors=replace)로 바꾼다. 아래는 표준 출력을 cp949로 강제한 하위 프로세스로 확인한다.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]


def _run_cp949(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="cp949", PYTHONUTF8="0")
    return subprocess.run([sys.executable, *args], cwd=PLUGIN, env=env, capture_output=True,
                          timeout=120)


def test_v39_select_design_css_cp949_does_not_crash():
    """V-39 재현: select_design --css는 CSS 머리 주석의 「═」(U+2550)을 찍는다 — cp949에 없는 글자."""
    r = _run_cp949("-m", "scripts.select_design", "--type", "business_plan", "--css")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    out = r.stdout.decode("utf-8")
    assert "═" in out


@pytest.mark.parametrize("module", ["scripts.parse_toc", "scripts.migrate", "scripts.monitor",
                                    "scripts.check_quality", "scripts.build_reflist"])
def test_v39_cli_help_cp949_utf8(module):
    """도움말(한글)도 UTF-8로 나온다 — 패키지 한 곳에서 바꾸므로 개별 CLI가 잊어도 된다.
    (argparse CLI만 — preflight는 --help를 출력 폴더로 받아 폴더를 만들었다, 리뷰 Minor 1)"""
    r = _run_cp949("-m", module, "--help")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    out = r.stdout.decode("utf-8")  # UTF-8로 풀려야 한다
    assert any("가" <= ch <= "힣" for ch in out), "한글 도움말이 있는 CLI여야 이 시험이 뜻이 있다"


def test_v39_package_init_reconfigures_streams():
    code = ("import sys, scripts; "
            "print(sys.stdout.encoding.lower().replace('-', ''), sys.stderr.encoding.lower().replace('-', ''))")
    r = _run_cp949("-c", code)
    assert r.returncode == 0, r.stderr
    assert r.stdout.decode().split() == ["utf8", "utf8"]
