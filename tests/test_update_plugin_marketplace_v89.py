"""update_plugin — 갱신이 마켓 위치(`known_marketplaces.json`의 installLocation)도 새 판으로 (검증 V-89).

`installed_plugins.json`의 installPath만 새 판으로 바꾸고 마켓 기록은 옛 판 폴더(백업으로 옮겨져 사라짐)에
남기던 결함의 재현 시험. 모든 시험은 임시 폴더의 가짜 json만 쓴다 — 실제 `~/.claude`는 건드리지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import update_plugin
from scripts.update_plugin import main, record_marketplaces
from tests.test_update_plugin_install import KEY, _make_zip, _serve, _tree, _write_plugin


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    monkeypatch.setenv("TECHDOC_INSTALLED_PLUGINS", str(tmp_path / "guard" / "none.json"))
    monkeypatch.setattr(update_plugin.Path, "home", classmethod(lambda cls: tmp_path / "guard"))


def _market(loc: Path | str, source: dict | None = None) -> dict:
    return {"source": source or {"source": "github", "repo": "example/market"},
            "installLocation": str(loc), "lastUpdated": "2026-07-13T02:00:20.000Z"}


@pytest.fixture
def home(tmp_path):
    """임시 홈 — 캐시 판 폴더 1.12.0, 마켓 기록 넷(techdoc·작업 폴더·공식·다른 플러그인)."""
    plugins = tmp_path / "home" / ".claude" / "plugins"
    cache = plugins / "cache" / "techdoc-marketplace" / "techdoc-plugin"
    old = _write_plugin(cache / "1.12.0", "1.12.0", {"commands/a.md": "# a"})
    json_path = plugins / "installed_plugins.json"
    json_path.write_text(json.dumps({"version": 2, "plugins": {
        KEY: [{"scope": "user", "installPath": str(old), "version": "1.12.0",
               "lastUpdated": "2026-07-13T04:37:00.000Z"}],
    }}, indent=2), encoding="utf-8")
    dev = tmp_path / "work" / "DevPlanning"
    dev.mkdir(parents=True)
    official = plugins / "marketplaces" / "official"
    official.mkdir(parents=True)
    other = plugins / "marketplaces" / "other"
    other.mkdir(parents=True)
    mp = plugins / "known_marketplaces.json"
    mp.write_text(json.dumps({
        "official": _market(official),
        "techdoc-marketplace": _market(old),
        "dev-marketplace": _market(dev, {"source": "directory", "path": str(dev)}),
        "other": _market(other),
    }, indent=2), encoding="utf-8")
    zbytes = _make_zip(tmp_path / "rel.zip", "1.12.1", {"commands/a.md": "# a v2"})
    return {"cache": cache, "old": old, "json": json_path, "mp": mp, "plugins": plugins,
            "zip": zbytes, "dev": dev}


def _mp(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_v89_marketplace_location_follows_install(home, monkeypatch, capsys):
    """V-89 — 옛 installPath = 마켓 위치였으면 갱신 뒤 마켓 위치도 새 판 폴더, .bak- 파일 1개."""
    _serve(monkeypatch, home["zip"], tag="v1.12.1")
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    new = home["cache"] / "1.12.1"
    data = _mp(home["mp"])
    assert Path(data["techdoc-marketplace"]["installLocation"]) == new
    assert data["techdoc-marketplace"]["lastUpdated"] != "2026-07-13T02:00:20.000Z"
    assert len(list(home["plugins"].glob("known_marketplaces.json.bak-*"))) == 1
    assert not list(home["plugins"].glob("known_marketplaces.json.tmp"))
    assert "마켓 위치도 새 판으로: techdoc-marketplace" in capsys.readouterr().out


def test_v89_other_marketplaces_untouched(home, monkeypatch):
    """V-89 — 다른 마켓 셋(작업 폴더·공식·다른 플러그인)의 기록은 바이트까지 갱신 전후 같다."""
    before = _mp(home["mp"])
    _serve(monkeypatch, home["zip"], tag="v1.12.1")
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    after = _mp(home["mp"])
    for name in ("official", "dev-marketplace", "other"):
        assert json.dumps(after[name]) == json.dumps(before[name]), name
    assert list(after) == list(before)   # 순서도 그대로


def test_v89_unrelated_location_untouched(home, tmp_path):
    """V-89 — techdoc 마켓이 옛 installPath가 아닌 곳(사용자가 등록한 개발 폴더)이면 바꾸지 않고 None."""
    data = _mp(home["mp"])
    data["techdoc-marketplace"] = _market(home["dev"], {"source": "directory", "path": str(home["dev"])})
    home["mp"].write_text(json.dumps(data, indent=2), encoding="utf-8")
    raw = home["mp"].read_bytes()
    moves = {home["old"].resolve(): home["cache"] / "1.12.1"}
    assert record_marketplaces(home["mp"], moves) is None
    assert home["mp"].read_bytes() == raw
    assert not list(home["plugins"].glob("known_marketplaces.json.bak-*"))


def test_v89_dangling_location_in_same_cache_repaired(home):
    """V-89 — 이전 갱신이 남긴 사라진 형제 판 폴더(같은 캐시 `techdoc-plugin/<판>`)를 가리키면 새 판으로 고친다
    (doctor 처방 `/techdoc-update --force`가 실제로 고치게). 있는 폴더·캐시 밖은 그대로."""
    data = _mp(home["mp"])
    data["techdoc-marketplace"]["installLocation"] = str(home["cache"] / "1.11.0")  # 사라진 옛 판
    home["mp"].write_text(json.dumps(data, indent=2), encoding="utf-8")
    new = home["cache"] / "1.12.1"
    bak = record_marketplaces(home["mp"], {home["old"].resolve(): new})
    assert bak is not None and bak.is_file()
    assert Path(_mp(home["mp"])["techdoc-marketplace"]["installLocation"]) == new
    assert Path(_mp(home["mp"])["official"]["installLocation"]).is_dir()


@pytest.mark.parametrize("case", ["existing_sibling", "gone_not_version"])
def test_v89_dangling_repair_is_narrow(home, case):
    """V-89 — 끊긴 기록 복구의 반대쪽: 같은 부모 아래 **있는** 형제 판 폴더, 판 꼴이 아닌 사라진 폴더는
    바꾸지 않고 None(파일 무변경)."""
    if case == "existing_sibling":
        target = _write_plugin(home["cache"] / "1.11.0", "1.11.0")
    else:
        target = home["cache"] / "dev-copy"          # 없는 폴더, 판 꼴 아님
    data = _mp(home["mp"])
    data["techdoc-marketplace"]["installLocation"] = str(target)
    home["mp"].write_text(json.dumps(data, indent=2), encoding="utf-8")
    raw = home["mp"].read_bytes()
    assert record_marketplaces(home["mp"], {home["old"].resolve(): home["cache"] / "1.12.1"}) is None
    assert home["mp"].read_bytes() == raw


def test_v89_rollback_restores_both_jsons(home, monkeypatch, capsys):
    """V-89 — ④단계(두 json 기록) 뒤 예외를 주입하면 두 json이 시작 바이트로 돌아오고 .bak도 남지 않는다."""
    real = update_plugin.record_marketplaces

    def write_then_fail(*a, **k):
        real(*a, **k)
        raise OSError("disk full after marketplace write")

    monkeypatch.setattr("scripts.update_plugin.record_marketplaces", write_then_fail)
    before = _tree(home["plugins"])
    _serve(monkeypatch, home["zip"], tag="v1.12.1")
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    assert _tree(home["plugins"]) == before
    assert "롤백 완료" in capsys.readouterr().err


def test_v89_missing_marketplaces_json_ok(home, monkeypatch):
    """V-89 — known_marketplaces.json이 없으면 건너뛰고 갱신은 성공(파일을 새로 만들지 않음)."""
    home["mp"].unlink()
    _serve(monkeypatch, home["zip"], tag="v1.12.1")
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    assert not home["mp"].exists()
    assert (home["cache"] / "1.12.1" / ".claude-plugin" / "plugin.json").is_file()


def test_v89_marketplaces_json_flag(home, monkeypatch, tmp_path):
    """V-89 — `--marketplaces-json`으로 준 파일을 고친다(시험 주입용)."""
    elsewhere = tmp_path / "mp" / "known.json"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(home["mp"].read_bytes())
    home["mp"].unlink()
    _serve(monkeypatch, home["zip"], tag="v1.12.1")
    assert main(["--yes", "--marketplaces-json", str(elsewhere)],
                plugin_root=home["old"], installed_json=home["json"]) == 0
    assert Path(_mp(elsewhere)["techdoc-marketplace"]["installLocation"]) == home["cache"] / "1.12.1"


def test_v89_marketplaces_path_default(monkeypatch, tmp_path):
    monkeypatch.setattr(update_plugin.Path, "home", classmethod(lambda cls: tmp_path))
    assert update_plugin.marketplaces_path() == (
        tmp_path / ".claude" / "plugins" / "known_marketplaces.json")
