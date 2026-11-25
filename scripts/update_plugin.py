"""TechDoc Plugin 온라인 업데이트.

GitHub Releases (ystar001/techdoc-plugin)에서 최신 zip을 받아 plugin 디렉토리를 갱신.

갱신 대상은 Claude Code가 실제로 읽는 폴더 — `~/.claude/plugins/installed_plugins.json`의
techdoc 항목 `installPath`다(findings F108). v1.12부터 **새 판 폴더**
`<캐시>/<이름>/<판>/`에 임시 폴더로 풀어 검증한 뒤 옮겨 깨끗이 설치하고(옛 파일이 남지 않고 폴더 이름
= 판), json의 techdoc 항목 **전부**(모든 scope)의 installPath·version·lastUpdated를 새 폴더로
고친다(`--scope`로 좁힘, 고치기 전 json 백업 `installed_plugins.json.bak-<시각>`). 옛 판 폴더는 지우지
않고 `~/.claude/plugins/techdoc-update-backups/<시각>/`으로 옮기며(롤백용), 오래된 백업은 다음 갱신 때
플러그인이 만든 것만 최근 둘을 남기고 정리한다. 어떤 예외에서도 폴더·json을 시작 때로 되돌린다.
설치 항목이 없으면(옛 방식) 실행 폴더를 제자리 갱신하되 이전 설치가 기록한 파일 중 새 판에 없는
것만 지운다(출처 기록 `.techdoc-installed-files.json`).

사용법:
    python -m scripts.update_plugin            # 적용 (사용자 [y/N] 확인 후)
    python -m scripts.update_plugin --check    # 체크만
    python -m scripts.update_plugin --force    # 동일 버전이어도 강제 재설치
    python -m scripts.update_plugin --yes      # 확인 없이 적용 (비대화식)
    python -m scripts.update_plugin --installed-json <path>   # json 위치 지정
    python -m scripts.update_plugin --scope user               # 그 scope 항목만 (user|project|local)
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx


def _ensure_utf8_stdout() -> None:
    """stdout/stderr을 UTF-8로 재바인딩 (F53).

    이 모듈은 한글·em-dash를 다수 print하나, cp949 등 비-UTF-8 콘솔에서는
    UnicodeEncodeError로 업데이트 중 크래시한다. 다른 스크립트(build_webbook 등)와
    동일하게 진입부에서 UTF-8로 재바인딩해 방어한다.
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        enc = getattr(stream, "encoding", None)
        if enc and enc.lower() != "utf-8" and hasattr(stream, "buffer"):
            setattr(sys, name, io.TextIOWrapper(stream.buffer, encoding="utf-8", errors="replace"))


class PluginError(Exception):
    """plugin 상태가 비정상일 때 발생."""


# ── SHA-256 무결성 검증 (F7) ──────────────────────────────────────────────────


def compute_sha256(file_path: Path) -> str:
    """파일 SHA-256 해시를 hex 문자열로 반환."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(64 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sha256(file_path: Path, expected: str) -> bool:
    """파일 해시가 expected와 일치하는지 확인.

    expected는 64자 hex 또는 `<hash>  <filename>` 형식의 sha256 체크섬 파일 내용 둘 다 허용.
    """
    expected_norm = expected.strip().split()[0].lower()
    actual = compute_sha256(file_path).lower()
    return actual == expected_norm


def read_current_version(plugin_root: Path) -> str:
    """plugin_root/.claude-plugin/plugin.json에서 version 읽기."""
    plugin_json = plugin_root / ".claude-plugin" / "plugin.json"
    if not plugin_json.exists():
        raise PluginError(f"plugin.json을 찾을 수 없습니다: {plugin_json}")
    try:
        data = json.loads(plugin_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PluginError(f"plugin.json 파싱 실패: {e}") from e
    version = data.get("version")
    if not version:
        raise PluginError("plugin.json에 version 필드가 없습니다")
    return str(version)


def _parse_version(v: str) -> tuple[int, int, int]:
    """semver 문자열을 (major, minor, patch) 정수 튜플로 파싱.

    'v1.1.0', '1.1.0' 모두 처리. pre-release suffix는 무시.
    """
    s = v.strip().lstrip("v")
    s = re.split(r"[-+]", s, maxsplit=1)[0]
    parts = s.split(".")
    if len(parts) != 3:
        raise ValueError(f"invalid semver: {v!r}")
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def is_newer(latest: str, current: str) -> bool:
    """latest 가 current 보다 더 새 버전이면 True."""
    return _parse_version(latest) > _parse_version(current)


# ── GitHub Releases 조회 ──────────────────────────────────────────────────────

GITHUB_API_LATEST = "https://api.github.com/repos/ystar001/techdoc-plugin/releases/latest"


@dataclass
class Release:
    version: str
    tag_name: str
    name: str
    body: str
    published_at: str
    zip_url: str
    sha256_url: str = ""  # F7: .sha256 자산 URL (없으면 빈 문자열, 역호환)


def fetch_latest_release(transport: httpx.BaseTransport | None = None) -> Release:
    """GitHub Releases API로 최신 릴리스 메타 조회.

    transport: 테스트용 MockTransport를 주입할 때만 사용.
    """
    try:
        with httpx.Client(transport=transport, timeout=15.0) as client:
            resp = client.get(GITHUB_API_LATEST)
    except httpx.HTTPError as e:
        raise PluginError(f"GitHub API 호출 실패 (네트워크): {e}") from e

    if resp.status_code != 200:
        raise PluginError(
            f"GitHub API 응답 오류 status={resp.status_code} body={resp.text[:200]}"
        )

    payload = resp.json()
    tag = payload.get("tag_name", "")
    version = tag.lstrip("v")

    zip_url = ""
    sha256_url = ""
    for asset in payload.get("assets", []):
        name = asset.get("name", "")
        if name.endswith(".zip") and not zip_url:
            zip_url = asset.get("browser_download_url", "")
        elif name.endswith(".zip.sha256") and not sha256_url:
            sha256_url = asset.get("browser_download_url", "")
    if not zip_url:
        raise PluginError("릴리스에 zip 자산이 없습니다")

    return Release(
        version=version,
        tag_name=tag,
        name=payload.get("name", ""),
        body=payload.get("body", ""),
        published_at=payload.get("published_at", ""),
        zip_url=zip_url,
        sha256_url=sha256_url,
    )


# ── zip 다운로드·적용 ────────────────────────────────────────────────────────


def fetch_sha256_for_release(
    release: Release,
    transport: httpx.BaseTransport | None = None,
) -> str | None:
    """release.sha256_url에서 체크섬 텍스트를 가져온다.

    URL이 없으면 None 반환 (역호환). 다운로드 실패 시 PluginError.
    """
    if not release.sha256_url:
        return None
    try:
        with httpx.Client(transport=transport, timeout=30.0, follow_redirects=True) as client:
            resp = client.get(release.sha256_url)
    except httpx.HTTPError as e:
        raise PluginError(f"sha256 다운로드 네트워크 오류: {e}") from e
    if resp.status_code != 200:
        raise PluginError(f"sha256 다운로드 실패 status={resp.status_code}")
    return resp.text


def download_zip(
    url: str,
    dest_dir: Path,
    transport: httpx.BaseTransport | None = None,
) -> Path:
    """zip URL에서 파일을 받아 dest_dir에 저장. 저장 경로 반환."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = url.rstrip("/").rsplit("/", 1)[-1] or "techdoc-plugin.zip"
    dest = dest_dir / filename

    try:
        with (
            httpx.Client(transport=transport, timeout=120.0, follow_redirects=True) as client,
            client.stream("GET", url) as resp,
        ):
            if resp.status_code != 200:
                raise PluginError(f"zip 다운로드 실패 status={resp.status_code}")
            with open(dest, "wb") as f:
                for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                    f.write(chunk)
    except httpx.HTTPError as e:
        raise PluginError(f"zip 다운로드 네트워크 오류: {e}") from e

    return dest


INSTALLED_FILES = ".techdoc-installed-files.json"  # 플러그인이 설치한 파일 목록(출처 기록)


def _check_zip(zf: zipfile.ZipFile) -> list[str]:
    """plugin 형식(.claude-plugin/plugin.json 포함)인지 검증하고 파일 이름 목록을 돌려준다."""
    names = zf.namelist()
    has_manifest = any(
        n.endswith(".claude-plugin/plugin.json") or n == ".claude-plugin/plugin.json"
        for n in names
    )
    if not has_manifest:
        raise PluginError("zip 형식이 잘못되었습니다 (.claude-plugin/plugin.json 없음)")
    return names


def _remove_stale(plugin_root: Path, new_names: set[str]) -> None:
    """이전 설치가 기록한 파일 중 새 판에 없는 것만 지운다(출처 기록 — 사용자 파일은 건드리지 않음)."""
    rec = plugin_root / INSTALLED_FILES
    try:
        old = json.loads(rec.read_text(encoding="utf-8")).get("files", [])
    except (OSError, ValueError, AttributeError):
        return
    root = plugin_root.resolve()
    for rel in old:
        if not isinstance(rel, str) or rel in new_names or rel.endswith("/"):
            continue
        target = (plugin_root / rel).resolve()
        if root not in target.parents or not target.is_file():  # 폴더 밖·파일 아님은 건너뜀
            continue
        target.unlink()
        parent = target.parent
        while parent != root and not any(parent.iterdir()):  # 비게 된 빈 폴더만 정리
            parent.rmdir()
            parent = parent.parent


def apply_zip(zip_path: Path, plugin_root: Path) -> None:
    """zip 파일을 plugin_root에 제자리 압축 해제 — 새 판 폴더를 못 만드는 경우(설치 항목 없음)의 길.

    zip이 plugin 형식인지 먼저 검증. 기존 파일은 덮어쓰고, 이전 설치가 `.techdoc-installed-files.json`에
    기록한 파일 중 새 판에 없는 것만 지운다(옛 파일 잔존 방지, 기록에 없는 사용자 파일은 보존).
    설치 항목이 있으면 `install_new_version`이 새 판 폴더에 깨끗이 설치한다(v1.12).
    """
    if not zipfile.is_zipfile(zip_path):
        raise PluginError(f"zip 파일이 아닙니다: {zip_path}")

    with zipfile.ZipFile(zip_path) as zf:
        names = _check_zip(zf)
        zf.extractall(plugin_root)
    files = sorted(n for n in names if not n.endswith("/"))
    _remove_stale(plugin_root, set(files))
    (plugin_root / INSTALLED_FILES).write_text(
        json.dumps({"files": files}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ── 백업·롤백 (F7) ───────────────────────────────────────────────────────────

BACKUPS_DIR = "backups"


def backup_plugin(plugin_root: Path) -> Path:
    """plugin_root 전체를 backups/<YYYY-MM-DD-HHMMSS>/에 복사. 백업 경로 반환.

    `backups/` 디렉토리 자체는 복사 대상에서 제외 (재귀 방지).
    """
    from datetime import datetime

    timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    backup_root = plugin_root / BACKUPS_DIR / timestamp
    backup_root.mkdir(parents=True, exist_ok=False)

    for item in plugin_root.iterdir():
        if item.name == BACKUPS_DIR:
            continue
        target = backup_root / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)

    return backup_root


def rollback_plugin(plugin_root: Path, backup_dir: Path) -> None:
    """plugin_root를 backup_dir의 내용으로 복원.

    `backups/` 디렉토리는 보존 (이전 백업들도 유지).
    """
    if not backup_dir.exists():
        raise PluginError(f"백업 디렉토리를 찾을 수 없습니다: {backup_dir}")

    for item in plugin_root.iterdir():
        if item.name == BACKUPS_DIR:
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()

    for item in backup_dir.iterdir():
        target = plugin_root / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)


# ── 사용자 출력·프롬프트 ──────────────────────────────────────────────────────


def print_up_to_date(current: str) -> None:
    """현재 버전이 최신임을 알림."""
    print(f"TechDoc Plugin v{current} — 최신 버전 사용 중입니다.")


def print_release_summary(current: str, latest: Release) -> None:
    """새 릴리스 요약 + CHANGELOG 미리보기 표시."""
    print("TechDoc Plugin 신규 버전 발견")
    print(f"  현재: v{current}")
    print(f"  최신: v{latest.version}  ({latest.published_at[:10] if latest.published_at else '?'} 릴리스)")
    print()
    if latest.body.strip():
        print(f"CHANGELOG (v{latest.version}):")
        for line in latest.body.splitlines()[:20]:
            print(f"  {line}")
        print()


def confirm_with_user(prompt: str = "업데이트하시겠습니까? [y/N]: ") -> bool:
    """[y/N] 사용자 확인. y만 진행, 그 외(엔터·n·취소)는 중단."""
    try:
        ans = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return ans == "y"


def print_force_reinstall(current: str) -> None:
    """동일 버전을 --force로 재설치할 때 안내."""
    print(f"TechDoc Plugin v{current}을(를) 강제 재설치합니다 (--force).")


def print_reload_hint() -> None:
    """재로드 힌트 출력."""
    print("완료. /reload-plugins 실행을 권장합니다.")


# ── 설치 경로 (installed_plugins.json, F108) ─────────────────────────────────

INSTALLED_JSON_ENV = "TECHDOC_INSTALLED_PLUGINS"
PLUGIN_NAME = "techdoc-plugin"


def installed_plugins_path() -> Path:
    """Claude Code 설치 목록 json 경로 — 환경 변수 > 홈 아래 기본값(호출 시점에 계산)."""
    env = os.environ.get(INSTALLED_JSON_ENV, "").strip()
    if env:
        return Path(env)
    return Path.home() / ".claude" / "plugins" / "installed_plugins.json"


@dataclass
class InstallEntry:
    json_path: Path
    key: str
    index: int
    install_path: Path
    scope: str = ""
    version: str = ""


SCOPES = ("user", "project", "local")
UPDATE_BACKUPS_DIR = "techdoc-update-backups"  # json 옆(`~/.claude/plugins/`) — 캐시 폴더 목록을 어지럽히지 않음
KEEP_UPDATE_BACKUPS = 2                         # 이번 것 + 직전 것(롤백용), 더 오래된 것은 다음 갱신 때 정리


def find_install_entries(data, name: str = PLUGIN_NAME, json_path: Path | None = None
                         ) -> list[InstallEntry]:
    """json 내용에서 techdoc 항목(키 `<name>@…`)을 **모든 scope·항목** 모아 돌려준다.

    installPath가 없는 항목은 뺀다. `data`가 dict가 아니거나 `plugins`가 없으면 빈 목록.
    """
    plugins = data.get("plugins", {}) if isinstance(data, dict) else {}
    if not isinstance(plugins, dict):
        return []
    found: list[InstallEntry] = []
    for key, entries in plugins.items():
        if str(key).split("@", 1)[0] != name:
            continue
        for i, ent in enumerate(entries if isinstance(entries, list) else [entries]):
            if isinstance(ent, dict) and ent.get("installPath"):
                found.append(InstallEntry(
                    json_path or Path(), key, i, Path(ent["installPath"]),
                    str(ent.get("scope", "")), str(ent.get("version", ""))))
    return found


def find_install_entry(json_path: Path) -> InstallEntry | None:
    """json에서 techdoc 첫 항목의 installPath를 찾는다(옛 이름 유지). 없으면 None."""
    entries = _load_entries(json_path)
    return entries[0] if entries else None


def _load_entries(json_path: Path) -> list[InstallEntry]:
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return find_install_entries(data, PLUGIN_NAME, json_path)


def record_installs(json_path: Path,
                    updates: list[tuple[InstallEntry, str, Path]]) -> Path:
    """json을 백업한 뒤 여러 항목의 version·installPath·lastUpdated를 한 번에 갱신. 백업 경로 반환.

    updates = [(항목, 새 판, 새 installPath)]. 다른 플러그인 항목은 건드리지 않는다. 임시 파일에 쓴 뒤
    교체(반쯤 쓴 json 방지).
    """
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    backup = json_path.with_name(f"{json_path.name}.bak-{now.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(json_path, backup)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    for entry, version, new_path in updates:
        entries = data["plugins"][entry.key]
        ent = entries[entry.index] if isinstance(entries, list) else entries
        ent["version"] = version
        ent["installPath"] = str(new_path)
        ent["lastUpdated"] = stamp
    tmp = json_path.with_name(json_path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, json_path)
    return backup


def record_install(entry: InstallEntry, version: str) -> Path:
    """항목 하나의 version·lastUpdated 갱신(installPath 유지) — `record_installs`의 얇은 래퍼."""
    return record_installs(entry.json_path, [(entry, version, entry.install_path)])


def resolve_targets(
    plugin_root: Path | None, installed_json: Path | None, scope: str | None = None
) -> tuple[Path, list[InstallEntry], list[InstallEntry], str | None]:
    """갱신 대상 → (실행 폴더, 선택된 항목, 전체 항목, 오류).

    plugin_root만 주입되고 json이 없으면(기존 테스트) 실제 홈을 읽지 않고 항목 없이 그 폴더만 쓴다.
    json에 techdoc 항목이 없으면 경고 후 실행 폴더만 쓴다. `scope`를 주면 그 scope 항목만 고른다.
    선택된 항목의 installPath에 플러그인이 없으면 엉뚱한 폴더를 고치지 않고 오류.
    """
    run_dir = plugin_root or PLUGIN_ROOT_DEFAULT
    if plugin_root is not None and installed_json is None:
        return run_dir, [], [], None
    json_path = installed_json or installed_plugins_path()
    all_entries = _load_entries(json_path)
    if not all_entries:
        print(
            f"경고: installed_plugins.json에서 techdoc 설치를 찾지 못함({json_path}) "
            f"— 실행 폴더를 갱신한다: {run_dir}",
            file=sys.stderr,
        )
        return run_dir, [], [], None
    selected = [e for e in all_entries if scope in (None, e.scope)]
    if not selected:
        have = ", ".join(sorted({e.scope or "?" for e in all_entries}))
        return run_dir, [], all_entries, f"scope `{scope}` 항목이 없습니다 (있는 scope: {have})"
    for e in selected:
        if not (e.install_path / ".claude-plugin" / "plugin.json").is_file():
            return run_dir, selected, all_entries, (
                f"installPath 폴더에 플러그인이 없습니다: {e.install_path} "
                "— /plugin으로 다시 설치하거나 installed_plugins.json을 확인하세요"
            )
    return run_dir, selected, all_entries, None


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return a == b


def install_new_version(
    zip_path: Path,
    todo: list[InstallEntry],
    all_entries: list[InstallEntry],
    json_path: Path,
) -> tuple[str, list[tuple[InstallEntry, Path]], Path]:
    """새 판을 **새 폴더** `<캐시>/<이름>/<판>/`에 깨끗이 설치하고 항목의 installPath를 그리로 옮긴다.

    순서: ① 임시 폴더에 풀고 plugin.json 검증 ② 같은 이름 폴더가 있으면 백업으로 옮김 ③ 임시 폴더를 새
    판 폴더로 이동 ④ 더는 아무 항목도 안 쓰는 옛 폴더를 백업으로 옮김(지우지 않음) ⑤ json 기록(한 번).
    어떤 예외에서도 되돌린다(만든 폴더 제거·옮긴 폴더 복귀·json 복구) — 실패하면 PluginError.
    반환: (새 판, [(항목, 새 installPath)], 백업 폴더). 옛 백업은 성공한 뒤 최근 둘만 남기고 정리한다.
    """
    from datetime import datetime

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backups = json_path.parent / UPDATE_BACKUPS_DIR
    backup_dir = backups / stamp
    journal: list[tuple] = []        # ("created", path) · ("moved", 원래 경로, 백업 경로)
    json_backup: Path | None = None

    def _move_to_backup(src: Path) -> None:
        backup_dir.mkdir(parents=True, exist_ok=True)
        dst = backup_dir / src.name
        n = 1
        while dst.exists():          # 같은 이름이 이미 백업에 있으면 번호를 붙여 덮어쓰지 않는다
            dst = backup_dir / f"{src.name}-{n}"
            n += 1
        shutil.move(str(src), str(dst))
        journal.append(("moved", src, dst))

    try:
        if not zipfile.is_zipfile(zip_path):
            raise PluginError(f"zip 파일이 아닙니다: {zip_path}")
        # ① 부모(캐시 폴더)마다 임시 폴더에 풀고 검증
        staged: dict[Path, tuple[Path, str]] = {}   # 부모 → (임시 폴더, 판)
        version = ""
        for parent in dict.fromkeys(e.install_path.parent for e in todo):
            tmp = parent / f".techdoc-update-{stamp}"
            if tmp.exists():
                shutil.rmtree(tmp)       # 이 이름은 플러그인이 만드는 임시 폴더뿐
            tmp.mkdir(parents=True)
            journal.append(("created", tmp))
            with zipfile.ZipFile(zip_path) as zf:
                _check_zip(zf)
                zf.extractall(tmp)
            ver = read_current_version(tmp)
            if version and ver != version:
                raise PluginError(f"zip의 판이 일관되지 않습니다: {ver} / {version}")
            version = ver
            staged[parent] = (tmp, ver)
        # ②③ 새 판 폴더로
        new_paths: dict[Path, Path] = {}
        for parent, (tmp, ver) in staged.items():
            dest = parent / ver
            if dest.exists():
                _move_to_backup(dest)
            tmp.rename(dest)
            journal[:] = [j for j in journal if j[:2] != ("created", tmp)]
            journal.append(("created", dest))
            new_paths[parent] = dest
        # ④ 옛 폴더 — 남는(선택되지 않은) 항목이 쓰지 않을 때만
        keep = [e.install_path for e in all_entries if e not in todo]
        for old in dict.fromkeys(e.install_path for e in todo):
            if old.exists() and not any(_same(old, d) for d in new_paths.values()) \
                    and not any(_same(old, k) for k in keep):
                _move_to_backup(old)
        # ⑤ json
        results = [(e, new_paths[e.install_path.parent]) for e in todo]
        json_backup = record_installs(json_path, [(e, version, p) for e, p in results])
    except BaseException as exc:
        for op in reversed(journal):
            try:
                if op[0] == "created":
                    shutil.rmtree(op[1], ignore_errors=True)
                else:
                    shutil.move(str(op[2]), str(op[1]))
            except OSError as undo_err:
                print(f"치명적: 되돌리기 실패 {op}: {undo_err} — 백업: {backup_dir}", file=sys.stderr)
        if json_backup is not None:
            shutil.copy2(json_backup, json_path)
        if backup_dir.exists() and not any(backup_dir.iterdir()):
            backup_dir.rmdir()
        if isinstance(exc, PluginError):
            raise
        if isinstance(exc, KeyboardInterrupt | SystemExit):
            raise
        raise PluginError(f"{type(exc).__name__}: {exc}") from exc
    # 성공 — 플러그인이 만든 오래된 백업만 정리(최근 KEEP_UPDATE_BACKUPS개 유지)
    if backups.is_dir():
        olds = sorted(p for p in backups.iterdir() if p.is_dir())
        for p in olds[: max(0, len(olds) - KEEP_UPDATE_BACKUPS)]:
            shutil.rmtree(p, ignore_errors=True)
    return version, results, backup_dir


# ── 진입점 ────────────────────────────────────────────────────────────────────


def _http_transport() -> httpx.BaseTransport | None:
    """기본 transport는 None (실제 네트워크). 테스트에서 monkeypatch로 교체."""
    return None


PLUGIN_ROOT_DEFAULT = Path(__file__).resolve().parent.parent


def main(
    argv: list[str] | None = None,
    plugin_root: Path | None = None,
    installed_json: Path | None = None,
) -> int:
    """진입점.

    argv: 인자 리스트 (None이면 sys.argv[1:])
    plugin_root: 테스트에서 가짜 plugin 디렉토리 주입 (None이면 자동 탐지)
    installed_json: 테스트에서 installed_plugins.json 경로 주입 (F108)
    """
    parser = argparse.ArgumentParser(prog="update_plugin")
    parser.add_argument("--check", action="store_true", help="체크만, 적용 안 함")
    parser.add_argument("--force", action="store_true", help="동일 버전이어도 강제 재설치")
    parser.add_argument("-y", "--yes", action="store_true", help="확인 없이 적용 (비대화식)")
    parser.add_argument("--installed-json",
                        help="installed_plugins.json 경로 (기본: ~/.claude/plugins/…)")
    parser.add_argument("--scope", choices=SCOPES,
                        help="이 scope의 설치 항목만 갱신 (기본: techdoc의 모든 scope·항목)")
    args = parser.parse_args(argv)
    _ensure_utf8_stdout()

    if installed_json is None and args.installed_json:
        installed_json = Path(args.installed_json)
    run_dir, entries, all_entries, err = resolve_targets(plugin_root, installed_json, args.scope)
    if err:
        print(f"오류: {err}", file=sys.stderr)
        return 1
    root = run_dir  # 항목이 없을 때(제자리 갱신) 대상 폴더

    try:
        cur_by_path = {e.install_path: read_current_version(e.install_path) for e in entries}
        current = (min(cur_by_path.values(), key=_parse_version)
                   if cur_by_path else read_current_version(root))
    except PluginError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1

    transport = _http_transport()

    try:
        latest = fetch_latest_release(transport=transport)
    except PluginError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1

    # 항목별로 새 판이 필요한지 본다 — 이미 최신인 항목은 --force가 아니면 건드리지 않는다
    todo = [e for e in entries
            if args.force or is_newer(latest.version, cur_by_path[e.install_path])]
    is_new = bool(todo) if entries else is_newer(latest.version, current)

    if not is_new and not args.force:
        print_up_to_date(current)
        return 0

    if not is_new and args.force:
        print_force_reinstall(current)
    else:
        print_release_summary(current=current, latest=latest)

    for e in entries:
        mark = "갱신 대상" if e in todo else "최신"
        print(f"  [{e.scope or '?'}] v{cur_by_path[e.install_path]} — {e.install_path} ({mark})")

    if args.check:
        return 0

    if not args.yes and not confirm_with_user():
        print("취소되었습니다.")
        return 0

    with tempfile.TemporaryDirectory(prefix="techdoc-plugin-update-") as tmp:
        tmp_dir = Path(tmp)
        try:
            zip_path = download_zip(latest.zip_url, tmp_dir, transport=transport)
        except PluginError as e:
            print(f"오류: {e}", file=sys.stderr)
            return 1

        # F7: SHA-256 검증 (asset이 있을 때만)
        try:
            expected_sha = fetch_sha256_for_release(latest, transport=transport)
        except PluginError as e:
            print(f"오류 (sha256 fetch): {e}", file=sys.stderr)
            return 1

        if expected_sha is None:
            print(
                "경고: release에 .sha256 자산이 없어 무결성 검증을 건너뜁니다.",
                file=sys.stderr,
            )
        else:
            if not verify_sha256(zip_path, expected_sha):
                print(
                    "오류: SHA-256 검증 실패. zip 파일이 손상되었거나 변조되었습니다.",
                    file=sys.stderr,
                )
                return 2

        if entries:
            # v1.12: 새 판 폴더에 깨끗이 설치하고 모든 항목의 installPath를 옮긴다(롤백은 함수 안)
            json_path = installed_json or installed_plugins_path()
            try:
                installed, results, backup_dir = install_new_version(
                    zip_path, todo, all_entries, json_path)
            except Exception as e:  # PluginError 밖의 예외도 되돌린 뒤 여기로 온다
                print(f"오류 (apply): {e}", file=sys.stderr)
                print("롤백 완료. 이전 상태로 복원됨.", file=sys.stderr)
                return 1
            if installed != latest.version.lstrip("v"):
                print(f"경고: zip의 판(v{installed})이 릴리스 판(v{latest.version})과 다릅니다 "
                      "— 폴더 이름은 plugin.json 판을 따른다", file=sys.stderr)
            for e, new_path in results:
                print(f"  [{e.scope or '?'}] v{cur_by_path[e.install_path]} -> v{installed}: "
                      f"{e.install_path} -> {new_path}")
            print(f"installed_plugins.json 갱신 ({len(results)}개 항목, 백업: "
                  f"{json_path.name}.bak-*)")
            print(f"설치 판(installPath 기준): v{installed}")
            print_reload_hint()
            print(f"이전 판 폴더 백업 위치: {backup_dir} (필요 시 수동 롤백 가능)")
            return 0

        # F7: 적용 전 백업
        try:
            backup_dir = backup_plugin(root)
            print(f"백업 생성: {backup_dir}")
        except OSError as e:
            print(f"오류 (백업 생성 실패): {e}", file=sys.stderr)
            return 1

        # F7: 적용 + 실패 시 자동 롤백 — 손상 ZIP(BadZipFile)·디스크(OSError) 등 어떤 예외든
        # 일부만 풀린 채 남으면 설치가 깨지므로 PluginError에 한정하지 않는다
        try:
            apply_zip(zip_path, root)
        except Exception as e:  # 반쯤 풀린 설치를 남기지 않는다
            kind = "" if isinstance(e, PluginError) else f"{type(e).__name__}: "
            print(f"오류 (apply): {kind}{e}", file=sys.stderr)
            print("롤백을 시도합니다...", file=sys.stderr)
            try:
                rollback_plugin(root, backup_dir)
                print("롤백 완료. 이전 상태로 복원됨.", file=sys.stderr)
            except (PluginError, OSError) as rollback_err:
                print(
                    f"치명적: 롤백도 실패. 수동 복원 필요: {backup_dir}\n원인: {rollback_err}",
                    file=sys.stderr,
                )
            return 1

    # 항목이 없는 제자리 갱신 — 갱신한 폴더에서 판을 읽어 보고한다(F108)
    try:
        installed = read_current_version(root)
    except PluginError as e:
        print(f"오류 (적용 뒤 판 확인): {e}", file=sys.stderr)
        return 1
    print(f"설치 판: v{installed} — {root}")

    print_reload_hint()
    print(f"이전 버전 백업 위치: {backup_dir} (필요 시 수동 롤백 가능)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
