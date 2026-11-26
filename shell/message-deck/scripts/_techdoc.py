"""message-deck 껍데기 공용 — TechDoc 플러그인을 찾아 그 덱 도구를 같은 인자로 부른다 (v1.12-h6, 결정 E23-1).

이 폴더의 래퍼(`build_deck.py`·`numcheck.py`·`render_check.py`·`contact_sheet.py`·`setup_check.py`·
`svg2shapes.py`)는 생성기 코드를 갖지 않는다. 플러그인을 찾아 `scripts.deck_shell.run(<도구>, <인자 그대로>)`를
부른다 — 코드는 플러그인 한 벌.

플러그인 찾는 차례:
1. 환경 변수 `TECHDOC_PLUGIN_DIR` — 플러그인 폴더(개발 작업 트리·호환 회귀용). 주면 이것만 본다.
2. Claude Code 설치 목록(`TECHDOC_INSTALLED_PLUGINS`, 없으면 `~/.claude/plugins/installed_plugins.json`)의
   **첫** `techdoc-plugin@…` 항목 `installPath` — 플러그인 `scripts/update_plugin.py`의 `find_install_entry`와 같은
   규칙(`tests/test_deck_shell.py`가 같은 json에서 같은 차례·같은 선택인지 대조한다).

쓸 수 있는 플러그인 = 덱 도구(`techdoc_core/deck/`·`scripts/deck_shell.py`, v1.12 이상)가 있는 폴더.
못 찾으면 한 줄 안내 + 종료 2 — 옛 생성기로 돌지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PLUGIN_DIR_ENV = "TECHDOC_PLUGIN_DIR"
INSTALLED_JSON_ENV = "TECHDOC_INSTALLED_PLUGINS"
PLUGIN_NAME = "techdoc-plugin"
MISSING_EXIT = 2
SKILL_DIR = Path(__file__).resolve().parents[1]


def installed_plugins_path() -> Path:
    env = os.environ.get(INSTALLED_JSON_ENV, "").strip()
    if env:
        return Path(env)
    return Path.home() / ".claude" / "plugins" / "installed_plugins.json"


def install_paths(json_path: Path) -> list[Path]:
    """설치 목록의 techdoc 항목 installPath(모든 scope, 적힌 차례). 없거나 못 읽으면 빈 목록."""
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    plugins = data.get("plugins", {}) if isinstance(data, dict) else {}
    if not isinstance(plugins, dict):
        return []
    out: list[Path] = []
    for key, entries in plugins.items():
        if str(key).split("@", 1)[0] != PLUGIN_NAME:
            continue
        for ent in entries if isinstance(entries, list) else [entries]:
            if isinstance(ent, dict) and ent.get("installPath"):
                out.append(Path(ent["installPath"]))
    return out


def usable(p: Path) -> bool:
    return (p / "techdoc_core" / "deck" / "__init__.py").is_file() and \
        (p / "scripts" / "deck_shell.py").is_file()


def chosen_install_path(json_path: Path) -> Path | None:
    """설치 목록의 **첫** techdoc 항목 installPath — `update_plugin.find_install_entry`와 같은 규칙."""
    paths = install_paths(json_path)
    return paths[0] if paths else None


def find_plugin() -> tuple[Path | None, str]:
    """(플러그인 폴더 또는 None, 못 찾은 까닭). 첫 항목에 덱 도구가 없으면 다음 항목으로 넘어가지 않는다."""
    env = os.environ.get(PLUGIN_DIR_ENV, "").strip()
    if env:
        p = Path(env)
        return (p, "") if usable(p) else (None, f"{PLUGIN_DIR_ENV}={env}에 덱 도구가 없음")
    js = installed_plugins_path()
    paths = install_paths(js)
    if not paths:
        return None, f"설치 목록({js})에 {PLUGIN_NAME} 항목이 없음"
    if usable(paths[0]):
        return paths[0], ""
    seen = " · ".join(f"{p}({'덱 도구 있음' if usable(p) else '덱 도구 없음'})" for p in paths)
    return None, f"설치 목록 첫 항목에 덱 도구가 없음(v1.12 이상 필요) — 본 항목: {seen}"


def main(tool: str, argv: list[str] | None = None) -> int:
    plugin, why = find_plugin()
    if plugin is None:
        print(f"message-deck: TechDoc 플러그인을 찾지 못함 — {why}. 플러그인을 설치하거나 /techdoc-update 로 "
              f"갱신한 뒤 다시 실행한다(옛 생성기로 돌지 않음)", file=sys.stderr)
        return MISSING_EXIT
    sys.path.insert(0, str(plugin))
    from scripts.deck_shell import run

    return run(tool, list(sys.argv[1:] if argv is None else argv), skill_dir=SKILL_DIR)
