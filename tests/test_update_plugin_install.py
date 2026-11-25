"""update_plugin — 새 판 폴더 설치·모든 scope 갱신·옛 파일 정리 (v1.12 f7, v1.11-c 리뷰).

모든 시험은 임시 폴더만 쓴다 — 실제 `~/.claude/plugins`·`installed_plugins.json`은 건드리지 않는다
(autouse 가드가 환경 변수·홈을 임시 경로로 돌린다).
"""
from __future__ import annotations

import json
import os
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


def test_update_prunes_only_own_old_backups(home, monkeypatch, capsys):
    """다음 갱신 때 정리 — 이 도구가 만들었다고 **기록한**(표지 파일) 백업만 오래된 것부터 지우고 보고한다.

    수정 1차: 표지 없는 폴더는 이름이 백업처럼 보여도 출처를 증명할 수 없으므로 남긴다(C2 출처 원칙).
    이전 시험은 표지 없는 폴더를 지우길 기대했다 — 출처 원칙에 맞게 바꿈.
    """
    root = home["plugins"] / "techdoc-update-backups"
    for stamp in ("20260101-000000Z", "20260102-000000Z", "20260103-000000Z"):
        (root / stamp).mkdir(parents=True)
        (root / stamp / "x.txt").write_text("old", encoding="utf-8")
        (root / stamp / update_plugin.BACKUP_MARKER).write_text("{}", encoding="utf-8")
    stranger = root / "20250101-000000Z"                 # 표지 없음 — 누가 만들었는지 모름
    stranger.mkdir()
    (stranger / "mine.txt").write_text("keep", encoding="utf-8")
    user_data = home["plugins"] / "my-notes"
    user_data.mkdir()
    (user_data / "n.txt").write_text("mine", encoding="utf-8")
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    marked = sorted(p.name for p in root.iterdir() if (p / update_plugin.BACKUP_MARKER).exists())
    assert len(marked) == 2 and "20260101-000000Z" not in marked and "20260102-000000Z" not in marked
    assert (stranger / "mine.txt").read_text(encoding="utf-8") == "keep"
    assert (user_data / "n.txt").read_text(encoding="utf-8") == "mine"
    out = capsys.readouterr().out
    assert "20260101-000000Z" in out and "20260102-000000Z" in out   # 정리 내역 보고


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


# ── 수정 1차 (f7 리뷰 C1·C2·I1·I2·Minor) ─────────────────────────────────────────


def _serve_version(monkeypatch, tmp_path: Path, version: str, tag: str | None = None) -> None:
    zb = _make_zip(tmp_path / f"rel-{version}.zip", version, {"commands/existing.md": f"# v{version}"})
    _serve(monkeypatch, zb, tag=tag or f"v{version}")


def _installed_ok(json_path: Path) -> None:
    """json의 모든 techdoc 항목이 읽을 수 있는 플러그인 폴더를 가리킨다(설치가 깨지지 않음)."""
    for ent in _entries(json_path):
        pj = Path(ent["installPath"]) / ".claude-plugin" / "plugin.json"
        assert json.loads(pj.read_text(encoding="utf-8"))["version"] == ent["version"]


@pytest.mark.skipif(__import__("sys").platform != "win32",
                    reason="열린 파일이 폴더 이름 바꾸기를 막는 것은 Windows 동작")
def test_c1_locked_old_folder_left_intact(home, monkeypatch, tmp_path, capsys):
    """C1 — 옛 폴더 안 파일이 열려 있으면(문서 안내 실행법이 바로 이 경우) 옛 폴더를 복사·삭제하지 않고
    그대로 두며 경고한다. 3번 갱신해도 옛 폴더가 온전하고 설치는 매번 새 판을 가리킨다."""
    before = _tree(home["old"])
    fh = open(home["old"] / "commands" / "existing.md", encoding="utf-8")  # noqa: SIM115 — 잠금 유지
    try:
        for ver in ("1.1.0", "1.2.0", "1.3.0"):
            _serve_version(monkeypatch, tmp_path, ver)
            assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
            _installed_ok(home["json"])
            assert _entries(home["json"])[0]["version"] == ver
            cap = capsys.readouterr()
            assert "옮기지 못" in cap.err and "롤백 완료" not in cap.err
            if ver == "1.1.0":   # 아무것도 못 옮긴 첫 실행 — 빈 백업 위치를 안내하지 않는다
                assert "백업 위치" not in cap.out
            assert _tree(home["old"]) == before
    finally:
        fh.close()
    assert _tree(home["old"]) == before
    # 잠금이 풀린 뒤 다음 갱신이 남겨 둔 옛 폴더를 정리한다 — 지우지 않고 백업으로 옮김(내용 그대로)
    _serve_version(monkeypatch, tmp_path, "1.4.0")
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    assert not home["old"].exists()
    moved = [p for p in (home["plugins"] / "techdoc-update-backups").glob("*/1.0.0")]
    assert len(moved) == 1 and _tree(moved[0]) == before
    assert "옮기지 못" not in capsys.readouterr().err


def test_c2_installpath_outside_cache_never_moved(home, monkeypatch, tmp_path, capsys):
    """C2 — 캐시 밖 installPath(사용자가 관리하는 개발 폴더: .git·메모)는 3번 갱신해도 옮기거나 지우지
    않는다. 그 항목은 건너뛰고 알린다. 갱신할 항목이 하나도 없으면 실패 코드."""
    dev = _write_plugin(tmp_path / "dev" / "techdoc-plugin", "1.0.0",
                        {".git/HEAD": "ref: refs/heads/main", "mynotes.md": "user note"})
    home["json"].write_text(json.dumps({"version": 2, "plugins": {
        KEY: [{"scope": "user", "installPath": str(dev), "version": "1.0.0"}]}}), encoding="utf-8")
    before, jb = _tree(dev), home["json"].read_bytes()
    for ver in ("1.1.0", "1.2.0", "1.3.0"):
        _serve_version(monkeypatch, tmp_path, ver)
        assert main(["--yes"], plugin_root=dev, installed_json=home["json"]) == 1
        assert "캐시 밖" in capsys.readouterr().err
    assert _tree(dev) == before
    assert home["json"].read_bytes() == jb
    assert not (home["plugins"] / "techdoc-update-backups").exists()


def test_c2_install_new_version_refuses_outside_cache(home, tmp_path):
    """C2 — 함수를 직접 불러도 캐시 밖 폴더는 거부(아무것도 옮기지 않음)."""
    dev = _write_plugin(tmp_path / "dev" / "techdoc-plugin", "1.0.0", {"mynotes.md": "x"})
    home["json"].write_text(json.dumps({"version": 2, "plugins": {
        KEY: [{"scope": "user", "installPath": str(dev), "version": "1.0.0"}]}}), encoding="utf-8")
    ents = update_plugin._load_entries(home["json"])
    zp = tmp_path / "r.zip"
    _make_zip(zp, "1.1.0", {})
    before = _tree(tmp_path / "dev")
    with pytest.raises(update_plugin.PluginError, match="캐시 밖"):
        update_plugin.install_new_version(zp, ents, ents, home["json"])
    assert _tree(tmp_path / "dev") == before


def test_c2_mixed_entries_cache_one_updated_outside_one_kept(home, monkeypatch, tmp_path, capsys):
    dev = _write_plugin(tmp_path / "dev" / "techdoc-plugin", "1.0.0", {"mynotes.md": "x"})
    data = json.loads(home["json"].read_text(encoding="utf-8"))
    data["plugins"][KEY][1]["installPath"] = str(dev)
    home["json"].write_text(json.dumps(data), encoding="utf-8")
    before = _tree(dev)
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    user, proj = _entries(home["json"])
    assert user["version"] == "1.1.0" and proj["installPath"] == str(dev)
    assert _tree(dev) == before
    assert "캐시 밖" in capsys.readouterr().err


def test_i1_json_restored_even_after_write(home, monkeypatch, capsys):
    """I1 — json을 다 쓴 뒤에 예외가 나도 시작 때 바이트로 되돌리고, 이번에 만든 .bak도 남기지 않는다."""
    real = update_plugin.record_installs

    def write_then_fail(*a, **k):
        real(*a, **k)
        raise OSError("disk full after write")

    monkeypatch.setattr("scripts.update_plugin.record_installs", write_then_fail)
    before = _tree(home["plugins"])
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    assert _tree(home["plugins"]) == before
    assert "롤백 완료" in capsys.readouterr().err


def test_i2_zip_version_differs_from_tag_refused(home, monkeypatch, tmp_path, capsys):
    """I2 — zip plugin.json 판이 릴리스 태그와 다르면 --force 없이 거부(아무것도 안 바꿈), --force면 설치."""
    before = _tree(home["plugins"])
    _serve_version(monkeypatch, tmp_path, "1.1.0", tag="v1.2.0")
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    assert "--force" in capsys.readouterr().err
    assert _tree(home["plugins"]) == before
    assert main(["--yes", "--force"], plugin_root=home["old"], installed_json=home["json"]) == 0
    assert _entries(home["json"])[0]["version"] == "1.1.0"


def test_i2_zip_older_than_installed_refused(home, monkeypatch, tmp_path, capsys):
    """I2 — zip 판이 설치 판보다 낮으면(태그는 더 높아도) --force 없이 거부."""
    zb = _make_zip(tmp_path / "old.zip", "0.9.0", {})
    _serve(monkeypatch, zb, tag="v2.0.0")
    before = _tree(home["plugins"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    err = capsys.readouterr().err
    assert "낮" in err and "--force" in err
    assert _tree(home["plugins"]) == before


def test_minor_rollback_never_nests_into_leftover(home, monkeypatch, tmp_path, capsys):
    """롤백 중 새 폴더 지우기가 실패하면 옛 폴더를 그 안으로 옮겨 넣지 않고, 「롤백 완료」라고 하지 않는다."""
    new_zip = _make_zip(tmp_path / "same.zip", "1.0.0", {"commands/existing.md": "# fresh"})
    _serve(monkeypatch, new_zip, tag="v1.0.0")

    def boom(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("scripts.update_plugin.record_installs", boom)
    monkeypatch.setattr("scripts.update_plugin._remove_tree",
                        lambda p: (_ for _ in ()).throw(PermissionError("in use")))
    assert main(["--yes", "--force"], plugin_root=home["old"],
                installed_json=home["json"]) == 1
    err = capsys.readouterr().err
    assert "롤백 완료" not in err and "수동" in err
    assert not (home["old"] / "1.0.0").exists()          # 중첩 이동 없음
    saved = list((home["plugins"] / "techdoc-update-backups").rglob("stale_old.md"))
    assert len(saved) == 1                               # 원본은 백업에 온전


def test_minor_backup_and_json_bak_share_utc_stamp(home, monkeypatch):
    """백업 폴더 이름과 json .bak 접미가 같은 UTC 시각 기준."""
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    bak = next(home["plugins"].glob("installed_plugins.json.bak-*")).name.split(".bak-", 1)[1]
    dirs = [p.name for p in (home["plugins"] / "techdoc-update-backups").iterdir()]
    assert dirs == [bak] and bak.endswith("Z")


# ── 수정 2차 (f7 안전 재리뷰: 경로 정규화·커밋 뒤 메시지·json 읽기 실패·위조 기록) ──────────

_WIN = __import__("sys").platform == "win32"


def _junction(target: Path, link: Path) -> None:
    import _winapi

    _winapi.CreateJunction(str(target), str(link))


def _one_entry(json_path: Path, install_path: str) -> None:
    json_path.write_text(json.dumps({"version": 2, "plugins": {
        KEY: [{"scope": "user", "installPath": install_path, "version": "1.0.0"}]}}),
        encoding="utf-8")


@pytest.mark.skipif(not _WIN, reason="Windows 접합점(junction)")
def test_r2_junction_outside_into_cache_refused(home, monkeypatch, tmp_path, capsys):
    """C1(2차) — 캐시 밖 접합점이 캐시 판 폴더를 가리킬 때, 접합점의 부모(사용자 폴더)에 새 판 이름과 같은
    폴더가 있어도 옮기거나 지우지 않는다. 3번 갱신해도 사용자 파일이 제자리에 있다."""
    mywork = tmp_path / "mywork"
    (mywork / "1.1.0").mkdir(parents=True)
    (mywork / "1.1.0" / "thesis.docx").write_text("USER DATA", encoding="utf-8")
    _junction(home["old"], mywork / "tp")
    _one_entry(home["json"], str(mywork / "tp"))
    before, cache_before = _tree(mywork / "1.1.0"), _tree(home["cache"])
    for ver in ("1.1.0", "1.2.0", "1.3.0"):
        _serve_version(monkeypatch, tmp_path, ver)
        assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
        capsys.readouterr()
    assert _tree(mywork / "1.1.0") == before
    assert _tree(home["cache"]) == cache_before
    with pytest.raises(update_plugin.PluginError):
        ents = update_plugin._load_entries(home["json"])
        zp = tmp_path / "direct.zip"
        _make_zip(zp, "1.1.0", {})
        update_plugin.install_new_version(zp, ents, ents, home["json"])
    assert _tree(mywork / "1.1.0") == before


@pytest.mark.skipif(not _WIN, reason="Windows 접합점(junction)")
def test_r2_junction_in_cache_to_dev_refused(home, tmp_path):
    """캐시 안 판 폴더가 접합점으로 개발 폴더를 가리키면 거부(개발 폴더 그대로)."""
    dev = _write_plugin(tmp_path / "dev", "1.0.0", {".git/HEAD": "ref"})
    link = home["cache"] / "0.9.0"
    _junction(dev, link)
    _one_entry(home["json"], str(link))
    ents = update_plugin._load_entries(home["json"])
    zp = tmp_path / "r.zip"
    _make_zip(zp, "1.1.0", {})
    before = _tree(dev)
    with pytest.raises(update_plugin.PluginError):
        update_plugin.install_new_version(zp, ents, ents, home["json"])
    assert _tree(dev) == before


def test_r2_dotdot_installpath_refused(home, monkeypatch, tmp_path):
    """C2(2차) — installPath `…/1.0.0/commands/..`는 부모가 옛 판 안쪽이 되어 새 판을 옛 폴더 안에 깔고
    옮겨 버리던 경로. 거부하고 아무것도 바꾸지 않는다(json이 없는 경로를 가리키지 않음)."""
    _one_entry(home["json"], str(home["old"] / "commands") + os.sep + "..")
    before, jb = _tree(home["plugins"]), home["json"].read_bytes()
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    assert _tree(home["plugins"]) == before and home["json"].read_bytes() == jb


def test_r2_case_and_slash_variants_are_one_folder(home, monkeypatch):
    """대소문자·구분자·끝 구분자만 다른 두 항목은 같은 폴더 — 정상 갱신, json은 정규 경로."""
    data = json.loads(home["json"].read_text(encoding="utf-8"))
    data["plugins"][KEY][0]["installPath"] = str(home["old"]).replace("\\", "/") + "/"
    home["json"].write_text(json.dumps(data), encoding="utf-8")
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    _installed_ok(home["json"])
    assert {Path(e["installPath"]) for e in _entries(home["json"])} == {home["cache"] / "1.1.0"}


def test_r2_post_commit_failure_never_claims_rollback(home, monkeypatch, capsys):
    """I3 — json을 고친 뒤(⑤ 옛 폴더 정리·기록 저장 등)의 실패는 경고만: rc 0, 「롤백 완료」라 하지 않는다."""
    def boom(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("scripts.update_plugin._save_pending", boom)
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    err = capsys.readouterr().err
    assert "롤백 완료" not in err and "No space left" in err
    _installed_ok(home["json"])
    assert _entries(home["json"])[0]["version"] == "1.1.0"


def test_r2_unreadable_json_refuses(tmp_path, monkeypatch, capsys):
    """I4 — json이 있는데 읽지 못하면(깨짐·잠김) 실행 폴더 제자리 갱신으로 넘어가지 않고 멈춘다."""
    dev = _write_plugin(tmp_path / "dev", "1.0.0", {".git/HEAD": "ref", "my.py": "MINE"})
    jp = tmp_path / "plugins" / "installed_plugins.json"
    jp.parent.mkdir()
    jp.write_text("{not json", encoding="utf-8")
    _serve_version(monkeypatch, tmp_path, "1.1.0")
    before = _tree(dev)
    assert main(["--yes"], plugin_root=dev, installed_json=jp) == 1
    assert "installed_plugins.json" in capsys.readouterr().err
    assert _tree(dev) == before


def test_r2_inplace_outside_cache_refused(tmp_path, monkeypatch, capsys):
    """I4 — json에 techdoc 항목이 없을 때 캐시 밖 실행 폴더(개발 체크아웃)는 제자리 갱신하지 않는다."""
    dev = _write_plugin(tmp_path / "dev", "1.0.0", {".git/HEAD": "ref", "my.py": "MINE"})
    jp = tmp_path / "plugins" / "installed_plugins.json"
    jp.parent.mkdir()
    jp.write_text(json.dumps({"version": 2, "plugins": {}}), encoding="utf-8")
    _serve_version(monkeypatch, tmp_path, "1.1.0")
    before = _tree(dev)
    assert main(["--yes"], plugin_root=dev, installed_json=jp) == 1
    assert "캐시 밖" in capsys.readouterr().err
    assert _tree(dev) == before


def test_r2_forged_pending_other_plugin_kept(home, monkeypatch, tmp_path):
    """위조된 pending-cleanup.json이 다른 플러그인의 캐시 폴더를 적어도 옮기거나 지우지 않는다."""
    other = home["plugins"] / "cache" / "om" / "other-plugin" / "2.0.0"
    other.mkdir(parents=True)
    (other / "data.txt").write_text("OTHER", encoding="utf-8")
    bks = home["plugins"] / "techdoc-update-backups"
    bks.mkdir()
    (bks / update_plugin.PENDING_FILE).write_text(
        json.dumps({"paths": [str(other)]}), encoding="utf-8")
    for ver in ("1.1.0", "1.2.0", "1.3.0"):
        _serve_version(monkeypatch, tmp_path, ver)
        assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 0
    assert (other / "data.txt").read_text(encoding="utf-8") == "OTHER"


def test_r2_zip_version_must_be_semver(home, monkeypatch, tmp_path):
    """zip 판을 폴더 이름으로 쓰기 전에 엄격히 검사 — `../../../escaped`는 --force여도 거부, 캐시 밖에 아무것도 안 생김."""
    zb = _make_zip(tmp_path / "evil.zip", "../../../escaped", {})
    _serve(monkeypatch, zb, tag="v1.3.0")
    before = _tree(home["plugins"])
    assert main(["--yes", "--force"], plugin_root=home["old"], installed_json=home["json"]) == 1
    assert _tree(home["plugins"]) == before
    assert not list(tmp_path.rglob("escaped"))


def test_r2_incomplete_rollback_backup_has_no_cleanup_marker(home, monkeypatch, tmp_path):
    """되돌리기가 일부 실패해 원본이 남은 백업 폴더는 표지를 떼어 자동 정리 대상에서 뺀다."""
    new_zip = _make_zip(tmp_path / "same.zip", "1.0.0", {"commands/existing.md": "# fresh"})
    _serve(monkeypatch, new_zip, tag="v1.0.0")

    def boom(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("scripts.update_plugin.record_installs", boom)
    monkeypatch.setattr("scripts.update_plugin._remove_tree",
                        lambda p: (_ for _ in ()).throw(PermissionError("in use")))
    assert main(["--yes", "--force"], plugin_root=home["old"], installed_json=home["json"]) == 1
    kept = [p for p in (home["plugins"] / "techdoc-update-backups").iterdir() if p.is_dir()]
    assert len(kept) == 1 and (kept[0] / "1.0.0").is_dir()
    assert not (kept[0] / update_plugin.BACKUP_MARKER).exists()


# ── 수정 3차 — 거부 이유를 사실대로 알림 ──────────────────────────────────────────


def _short_name(p: Path) -> str:
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    return buf.value if n else str(p)


@pytest.mark.skipif(not _WIN, reason="Windows 접합점(junction)")
def test_r3_ancestor_junction_message_is_accurate(tmp_path, monkeypatch, capsys):
    """홈(조상)이 접합점이면 거부하되 「캐시 밖」이 아니라 그 상위 폴더가 링크·접합점이라고 알린다."""
    real = tmp_path / "realhome"
    plug = _write_plugin(real / "plugins" / "cache" / "mk" / "techdoc-plugin" / "1.0.0", "1.0.0")
    link = tmp_path / "homelink"
    _junction(real, link)
    jp = link / "plugins" / "installed_plugins.json"
    _one_entry(jp, str(link / "plugins" / "cache" / "mk" / "techdoc-plugin" / "1.0.0"))
    _serve_version(monkeypatch, tmp_path, "1.1.0")
    before = _tree(real / "plugins" / "cache")
    assert main(["--yes"], plugin_root=plug, installed_json=jp) == 1
    err = capsys.readouterr().err
    assert "링크·접합점" in err and str(link) in err
    assert "캐시 밖" not in err and "git pull" not in err
    assert _tree(real / "plugins" / "cache") == before


@pytest.mark.skipif(not _WIN, reason="Windows 짧은 이름(8.3)")
def test_r3_short_name_message_is_accurate(home, monkeypatch, capsys):
    short = _short_name(home["old"])
    if "~" not in short:
        pytest.skip("이 볼륨은 8.3 짧은 이름을 만들지 않음")
    _one_entry(home["json"], short)
    _serve(monkeypatch, home["zip"])
    assert main(["--yes"], plugin_root=home["old"], installed_json=home["json"]) == 1
    err = capsys.readouterr().err
    assert "짧은 이름" in err and "캐시 밖" not in err


def test_r3_outside_and_shape_reasons(home, tmp_path):
    """이유 코드: 캐시 밖·`..`·캐시 안 다른 꼴(다른 플러그인)·없음을 가른다."""
    st = update_plugin.install_path_status
    dev = _write_plugin(tmp_path / "dev", "1.0.0")
    assert st(home["old"], home["json"])[1] == "ok"
    assert st(dev, home["json"])[1] == "outside"
    assert st(str(home["old"] / "commands") + os.sep + "..", home["json"])[1] == "dotdot"
    other = home["plugins"] / "cache" / "om" / "other-plugin" / "2.0.0"
    other.mkdir(parents=True)
    assert st(other, home["json"])[1] == "shape"
    assert st(home["cache"] / "9.9.9", home["json"])[1] == "missing"
