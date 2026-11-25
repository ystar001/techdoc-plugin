"""update_plugin — 새 판 폴더 설치·모든 scope 갱신·옛 파일 정리 (v1.12 f7, v1.11-c 리뷰).

모든 시험은 임시 폴더만 쓴다 — 실제 `~/.claude/plugins`·`installed_plugins.json`은 건드리지 않는다
(autouse 가드가 환경 변수·홈을 임시 경로로 돌린다).
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import httpx
import pytest

from scripts import update_plugin
from scripts.update_plugin import apply_zip, find_install_entries, main

KEY = "techdoc-plugin@techdoc-marketplace"


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    monkeypatch.setenv("TECHDOC_INSTALLED_PLUGINS", str(tmp_path / "guard" / "none.json"))
    monkeypatch.setattr(update_plugin.Path, "home", classmethod(lambda cls: tmp_path / "guard"))


def _write_plugin(root: Path, version: str, files: dict[str, str] | None = None) -> Path:
    (root / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (root / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "techdoc-plugin", "version": version}), encoding="utf-8")
    for rel, text in (files or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def _make_zip(path: Path, version: str, files: dict[str, str]) -> bytes:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(".claude-plugin/plugin.json",
                    json.dumps({"name": "techdoc-plugin", "version": version}))
        for rel, text in files.items():
            zf.writestr(rel, text)
    return path.read_bytes()


def _serve(monkeypatch, zip_bytes: bytes, tag: str = "v1.1.0") -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/releases/latest" in str(request.url):
            return httpx.Response(200, json={
                "tag_name": tag, "name": tag, "body": "", "published_at": "2026-11-25T00:00:00Z",
                "assets": [{"name": "x.zip", "browser_download_url": "https://example.invalid/x.zip"}],
            })
        return httpx.Response(200, content=zip_bytes)

    monkeypatch.setattr("scripts.update_plugin._http_transport",
                        lambda: httpx.MockTransport(handler))
    monkeypatch.setattr("scripts.update_plugin.confirm_with_user", lambda *a, **k: True)


@pytest.fixture
def home(tmp_path):
    """임시 홈 — 캐시에 1.0.0 한 폴더(옛 파일 stale_old.md 포함), user·project 두 scope가 같은 폴더를 가리킴."""
    plugins = tmp_path / "home" / ".claude" / "plugins"
    cache = plugins / "cache" / "mk" / "techdoc-plugin"
    old = _write_plugin(cache / "1.0.0", "1.0.0", {
        "commands/existing.md": "# existing", "commands/stale_old.md": "# removed in 1.1.0"})
    json_path = plugins / "installed_plugins.json"
    json_path.write_text(json.dumps({"version": 2, "plugins": {
        "other@mk": [{"scope": "user", "installPath": str(tmp_path / "x"), "version": "9"}],
        KEY: [
            {"scope": "user", "installPath": str(old), "version": "1.0.0",
             "lastUpdated": "2026-07-13T04:37:00.000Z"},
            {"scope": "project", "projectPath": str(tmp_path / "proj"), "installPath": str(old),
             "version": "1.0.0", "lastUpdated": "2026-07-13T04:37:00.000Z"},
        ],
    }}, indent=2), encoding="utf-8")
    zbytes = _make_zip(tmp_path / "rel.zip", "1.1.0", {"commands/existing.md": "# existing v2"})
    return {"cache": cache, "old": old, "json": json_path, "plugins": plugins, "zip": zbytes}


def _entries(json_path: Path) -> list[dict]:
    return json.loads(json_path.read_text(encoding="utf-8"))["plugins"][KEY]


def test_find_install_entries_all_scopes(home):
    data = json.loads(home["json"].read_text(encoding="utf-8"))
    found = find_install_entries(data, "techdoc-plugin")
    assert [e.scope for e in found] == ["user", "project"]
    assert all(e.install_path == home["old"] for e in found)
    assert find_install_entries({"plugins": {}}, "techdoc-plugin") == []


def test_update_removes_stale_files(home, monkeypatch):
    """새 판 폴더에 깨끗이 설치 — 새 판에 없는 옛 파일이 새 installPath에 남지 않는다(옛 폴더는 백업으로)."""
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    new = Path(_entries(home["json"])[0]["installPath"])
    assert (new / "commands" / "existing.md").read_text(encoding="utf-8") == "# existing v2"
    assert not (new / "commands" / "stale_old.md").exists()
    assert not home["old"].exists()                       # 옛 폴더는 캐시에서 빠짐
    saved = list((home["plugins"] / "techdoc-update-backups").rglob("stale_old.md"))
    assert len(saved) == 1                                # 지우지 않고 백업으로 옮김(롤백 가능)


def test_update_folder_name_matches_version(home, monkeypatch):
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    for ent in _entries(home["json"]):
        new = Path(ent["installPath"])
        pj = json.loads((new / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert new.name == pj["version"] == ent["version"] == "1.1.0"
        assert new.parent == home["cache"]


def test_update_all_scopes(home, monkeypatch):
    """json의 techdoc 항목 전부(user·project) 갱신, 다른 플러그인 항목은 그대로, json 백업 1개."""
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    ents = _entries(home["json"])
    assert [e["version"] for e in ents] == ["1.1.0", "1.1.0"]
    assert len({e["installPath"] for e in ents}) == 1
    assert all(e["lastUpdated"] != "2026-07-13T04:37:00.000Z" for e in ents)
    data = json.loads(home["json"].read_text(encoding="utf-8"))
    assert data["plugins"]["other@mk"][0]["version"] == "9"
    assert len(list(home["plugins"].glob("installed_plugins.json.bak-*"))) == 1


def test_update_scope_filter(home, monkeypatch):
    """--scope user — user 항목만 새 폴더로. project 항목이 아직 쓰는 옛 폴더는 그대로 둔다."""
    _serve(monkeypatch, home["zip"])
    assert main(["--yes", "--scope", "user"], plugin_root=home["old"],
                installed_json=home["json"]) == 0
    user, proj = _entries(home["json"])
    assert user["version"] == "1.1.0" and Path(user["installPath"]).name == "1.1.0"
    assert proj["version"] == "1.0.0" and Path(proj["installPath"]) == home["old"]
    assert (home["old"] / "commands" / "stale_old.md").exists()


def test_update_scope_filter_no_match_stops(home, monkeypatch, capsys):
    _serve(monkeypatch, home["zip"])
    assert main(["--yes", "--scope", "local"], plugin_root=home["old"],
                installed_json=home["json"]) == 1
    assert "local" in capsys.readouterr().err
    assert _entries(home["json"])[0]["version"] == "1.0.0"


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file()}


def test_update_rollback_on_bad_zip(home, monkeypatch, tmp_path, capsys):
    """깨진 zip — 어느 단계에서 실패해도 json·옛 폴더·캐시가 시작 때와 같고 임시 폴더가 남지 않는다."""
    marker = b"BROKEN-PAYLOAD-0123456789"
    zp = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr(".claude-plugin/plugin.json",
                    json.dumps({"name": "techdoc-plugin", "version": "1.1.0"}))
        zf.writestr("commands/existing.md", marker)
    raw = zp.read_bytes().replace(marker, b"X" * len(marker))
    before = _tree(home["plugins"])
    _serve(monkeypatch, raw)
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) != 0
    assert _tree(home["plugins"]) == before
    assert not [p for p in home["cache"].iterdir() if p.name != "1.0.0"]
    assert "오류" in capsys.readouterr().err


def test_update_rollback_when_json_record_fails(home, monkeypatch, capsys):
    """폴더를 바꾼 뒤 json 기록이 실패하면 폴더도 되돌린다(installPath가 사라진 폴더를 가리키면 안 됨)."""
    def boom(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("scripts.update_plugin.record_installs", boom)
    before = _tree(home["plugins"])
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    assert _tree(home["plugins"]) == before
    assert "롤백 완료" in capsys.readouterr().err


def test_update_force_same_version_replaces_clean(home, monkeypatch, tmp_path):
    """--force 같은 판 — 같은 이름의 새 폴더로 교체, 옛 파일은 백업으로."""
    new_zip = _make_zip(tmp_path / "same.zip", "1.0.0", {"commands/existing.md": "# fresh"})
    _serve(monkeypatch, new_zip, tag="v1.0.0")
    assert main(["--yes", "--force"], plugin_root=home["old"], installed_json=home["json"]) == 0
    assert (home["old"] / "commands" / "existing.md").read_text(encoding="utf-8") == "# fresh"
    assert not (home["old"] / "commands" / "stale_old.md").exists()


def test_update_prunes_only_own_old_backups(home, monkeypatch):
    """다음 갱신 때 정리 — 플러그인이 만든 백업 폴더만 오래된 것부터, 그 밖(사용자 폴더)은 건드리지 않는다."""
    root = home["plugins"] / "techdoc-update-backups"
    for stamp in ("20260101-000000", "20260102-000000", "20260103-000000"):
        (root / stamp).mkdir(parents=True)
        (root / stamp / "x.txt").write_text("old", encoding="utf-8")
    user_data = home["plugins"] / "my-notes"
    user_data.mkdir()
    (user_data / "n.txt").write_text("mine", encoding="utf-8")
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    left = sorted(p.name for p in root.iterdir())
    assert len(left) == 2 and "20260101-000000" not in left
    assert (user_data / "n.txt").read_text(encoding="utf-8") == "mine"


def test_apply_zip_in_place_removes_only_manifest_files(tmp_path):
    """폴더 위치를 못 바꾸는 경우(apply_zip 제자리) — 이전 설치가 기록한 파일 중 새 판에 없는 것만 지운다."""
    root = _write_plugin(tmp_path / "plugin", "1.0.0")
    z1 = tmp_path / "z1.zip"
    _make_zip(z1, "1.0.0", {"a.md": "a", "b.md": "b"})
    apply_zip(z1, root)
    (root / "notes.txt").write_text("user note", encoding="utf-8")   # 사용자 파일(기록에 없음)
    z2 = tmp_path / "z2.zip"
    _make_zip(z2, "1.1.0", {"a.md": "a2"})
    apply_zip(z2, root)
    assert (root / "a.md").read_text(encoding="utf-8") == "a2"
    assert not (root / "b.md").exists()
    assert (root / "notes.txt").exists()
