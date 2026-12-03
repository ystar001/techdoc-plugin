"""TechDoc Plugin 온라인 업데이트.

GitHub Releases (ystar001/techdoc-plugin)에서 최신 zip을 받아 plugin 디렉토리를 갱신.

갱신 대상은 Claude Code가 실제로 읽는 폴더 — `~/.claude/plugins/installed_plugins.json`의
techdoc 항목 `installPath`다(findings F108). v1.12부터 **새 판 폴더**
`<캐시>/<이름>/<판>/`에 임시 폴더로 풀어 검증한 뒤 옮겨 깨끗이 설치하고(옛 파일이 남지 않고 폴더 이름
= 판), json의 techdoc 항목 **전부**(모든 scope)의 installPath·version·lastUpdated를 새 폴더로
고친다(`--scope`로 좁힘, 고치기 전 json 백업 `installed_plugins.json.bak-<UTC 시각>`). 옛 판 폴더는
지우지 않고 `~/.claude/plugins/techdoc-update-backups/<UTC 시각>/`으로 **이름 바꾸기로만** 옮기며
(롤백용), 쓰는 프로세스가 있어 옮기지 못하면 그대로 두고 경고한 뒤 다음 실행 때 다시 시도한다. 오래된
백업은 이 도구가 표지(`.techdoc-update-backup.json`)를 남긴 것만 최근 둘을 남기고 정리하고 알린다.
캐시(`~/.claude/plugins/cache/`) 밖 installPath(사용자가 관리하는 개발 폴더 등)는 옮기거나 지우지 않고
건너뛴다. zip의 plugin.json 판이 릴리스 태그와 다르거나 설치 판보다 낮으면 `--force` 없이는 거부한다.
설치 중 어떤 예외에서도 폴더·json을 시작 때로 되돌리고, 되돌리기가 일부 실패하면 그렇다고 알린다.
설치 항목이 없으면(옛 방식) 실행 폴더를 제자리 갱신하되 이전 설치가 기록한 파일 중 새 판에 없는
것만 지운다(출처 기록 `.techdoc-installed-files.json`).

사용법:
    python -m scripts.update_plugin            # 적용 (사용자 [y/N] 확인 후)
    python -m scripts.update_plugin --check    # 체크만
    python -m scripts.update_plugin --force    # 동일 판 재설치·판 불일치/내림 허용
    python -m scripts.update_plugin --yes      # 확인 없이 적용 (비대화식)
    python -m scripts.update_plugin --installed-json <path>   # json 위치 지정
    python -m scripts.update_plugin --scope user               # 그 scope 항목만 (user|project|local)
    python -m scripts.update_plugin --marketplaces-json <path> # 마켓 기록 json 위치 지정

옛 installPath를 가리키던 마켓 위치(`known_marketplaces.json`의 installLocation)도 같은 json 기록 단계에서
새 판 폴더로 고친다(검증 V-89 — 다른 마켓·사용자 개발 폴더 등록은 건드리지 않음, 실패하면 함께 되돌림).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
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


def check_zip_version(zip_path: Path, release_version: str, currents: list[str]) -> list[str]:
    """zip의 plugin.json 판이 릴리스 태그와 같고 지금 설치 판들보다 낮지 않은지 본다(수정 1차 I2).

    문제를 문장 목록으로 돌려준다(빈 목록 = 문제 없음). zip·plugin.json을 읽지 못하면 여기서는 판단하지
    않는다 — 적용 단계가 같은 이유로 실패하고 되돌린다.
    """
    try:
        with zipfile.ZipFile(zip_path) as zf:
            name = next(n for n in zf.namelist() if n == ".claude-plugin/plugin.json"
                        or n.endswith("/.claude-plugin/plugin.json"))
            ver = str(json.loads(zf.read(name).decode("utf-8"))["version"])
    except (OSError, ValueError, KeyError, StopIteration, zipfile.BadZipFile, TypeError):
        return []
    problems: list[str] = []
    tag = release_version.lstrip("v")
    if ver != tag:
        problems.append(f"zip의 판(v{ver})이 릴리스 태그(v{tag})와 다릅니다")
    try:
        higher = sorted({c for c in currents if _parse_version(ver) < _parse_version(c)},
                        key=_parse_version)
    except ValueError:
        higher = []
    if higher:
        problems.append(f"zip의 판(v{ver})이 지금 설치 판(v{', v'.join(higher)})보다 낮습니다(판 내림)")
    return problems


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


# 이전 판이 실었다가 없앤 플러그인 소유 파일 — 설치 기록(`.techdoc-installed-files.json`)이 없는 옛 설치본에서도
# 제자리 갱신 때 치운다(v1.12 최종 리뷰 M3: k5에서 본체 규칙 정본이 rules/로 옮겨 옛 rules.yaml과 id가 겹친다)
RETIRED_FILES = ("bundles/core/rules.yaml",)


def _remove_retired(plugin_root: Path, new_names: set[str]) -> list[str]:
    """새 판에 없는 RETIRED_FILES를 지운다 → 지운 상대 경로 목록."""
    removed = []
    for rel in RETIRED_FILES:
        target = plugin_root / rel
        if rel not in new_names and target.is_file():
            target.unlink()
            removed.append(rel)
    return removed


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
    _remove_retired(plugin_root, set(files))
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
    """재로드 힌트 + 의존성 안내 출력 (v1.12 최종 리뷰 M4 — 새 판의 기본 렌더는 `markdown`이 필요하다)."""
    print("완료. /reload-plugins 실행을 권장합니다.")
    print("새 판의 의존성을 확인하세요 — 새 판 폴더에서 `pip install -e \".[pdf,docx,deck]\"` 또는 "
          "`/techdoc-doctor`(v1.12부터 기본 렌더에 `markdown`, 책 PDF에 `pypdf`가 필요).")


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
BACKUP_MARKER = ".techdoc-update-backup.json"   # 이 도구가 만든 백업 폴더의 표지 — 표지 없는 폴더는 지우지 않음
CACHE_DIR = "cache"                             # Claude Code가 관리하는 설치 캐시(json 옆)


def _utc_stamp(now=None) -> str:
    """백업 폴더 이름·json .bak 접미에 함께 쓰는 UTC 시각 `YYYYmmdd-HHMMSSZ`."""
    from datetime import datetime, timezone

    return (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%SZ")


# 폴더 이름으로 쓰는 판 문자열 — 점·구분자 장난(`../..`, 끝 점)을 막는 엄격한 꼴(수정 2차)
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?$")


def _is_link(p: Path) -> bool:
    """심볼릭 링크·접합점(junction) 등 재분석 지점인가 — 따라가지 않고 그 자체를 본다."""
    try:
        st = os.lstat(p)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def managed_install_path(path: Path | str, json_path: Path) -> Path | None:
    """installPath를 정규 경로로 — 이 도구가 다뤄도 되는 Claude Code 캐시 판 폴더일 때만, 아니면 None.

    판단과 작업이 같은 경로여야 한다(수정 2차 C1·C2). 그래서:
    - 경로 조각에 `..`·`.`이 있으면 거부(부모가 엉뚱한 곳이 됨).
    - 경로 자신이나 어느 조상이든 링크·접합점이면 거부(겉 경로의 부모와 실제 부모가 다름).
    - 실제 경로가 정확히 `<json 폴더>/cache/<마켓>/techdoc-plugin/<판>`(판은 `VERSION_RE`)일 때만.
    돌려준 정규 경로(대소문자·구분자 정리)를 기준으로만 부모·새 판 폴더를 만든다.
    거부 이유는 `install_path_status`가 알려 준다.
    """
    return install_path_status(path, json_path)[0]


def install_path_status(path: Path | str, json_path: Path) -> tuple[Path | None, str, str]:
    """`managed_install_path`의 판단과 이유 → (정규 경로 또는 None, 이유 코드, 자세히).

    이유 코드: ok · dotdot(`..`·`.` 조각) · link(자세히 = 링크·접합점인 폴더) · missing(폴더 없음)
    · short(8.3 짧은 이름) · alias(겉 경로와 실제 경로가 다름) · outside(캐시 밖)
    · shape(캐시 안이지만 `<마켓>/techdoc-plugin/<판>` 꼴이 아님).
    """
    raw = str(path)
    if any(part in ("..", ".") for part in re.split(r"[\\/]+", raw)):
        return None, "dotdot", raw
    absp = Path(os.path.abspath(raw))
    for p in (absp, *absp.parents):
        if _is_link(p):
            return None, "link", str(p)
    try:
        real = absp.resolve(strict=True)
    except (OSError, RuntimeError):
        return None, "missing", str(absp)
    if os.path.normcase(str(real)) != os.path.normcase(str(absp)):
        short = any("~" in part for part in absp.parts)
        return None, ("short" if short else "alias"), str(real)
    try:
        rel = real.relative_to((json_path.parent / CACHE_DIR).resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        return None, "outside", str(json_path.parent / CACHE_DIR)
    if len(rel.parts) != 3 or rel.parts[1] != PLUGIN_NAME or not VERSION_RE.match(rel.parts[2]):
        return None, "shape", str(real)
    return real, "ok", ""


def refusal_message(path: Path | str, code: str, detail: str) -> str:
    """거부 이유 코드를 사람이 읽을 문장으로 — 이유마다 사실대로, 할 일을 함께."""
    via_plugin = "— Claude Code의 /plugin 업데이트(또는 다시 설치)를 쓰세요"
    return {
        "dotdot": f"installPath에 `..`·`.` 조각이 있어 이 도구로는 갱신하지 않습니다: {path} "
                  "— installed_plugins.json의 경로를 정리하거나 /plugin으로 다시 설치하세요",
        "link": f"경로의 상위 폴더 {detail}가 링크·접합점이라 이 도구로는 갱신하지 않습니다"
                f"(installPath: {path}) {via_plugin}",
        "missing": f"installPath 폴더가 없습니다: {path} — /plugin으로 다시 설치하세요",
        "short": f"짧은 이름(8.3) 경로라 이 도구로는 갱신하지 않습니다: {path} (실제 경로 {detail}) "
                 f"{via_plugin}",
        "alias": f"겉 경로와 실제 경로가 달라 이 도구로는 갱신하지 않습니다: {path} (실제 {detail}) "
                 f"{via_plugin}",
        "outside": f"캐시 밖 설치는 건드리지 않습니다(사용자 관리 폴더): {path} "
                   "— git pull 등으로 직접 갱신하거나 /plugin으로 다시 설치하세요",
        "shape": f"캐시 안이지만 techdoc-plugin 판 폴더 꼴(<마켓>/techdoc-plugin/<판>)이 아니라 이 도구로는 "
                 f"갱신하지 않습니다: {path} {via_plugin}",
    }.get(code, f"이 도구로는 갱신하지 않습니다: {path}")


def in_managed_cache(path: Path, json_path: Path) -> bool:
    """installPath가 이 도구가 다뤄도 되는 캐시 판 폴더인가 — `managed_install_path` 참고.

    캐시 밖(사용자가 직접 관리하는 개발 폴더 등)·링크·다른 플러그인 폴더는 이 도구가 만들었다고 증명할 수
    없으므로 옮기거나 지우지 않는다(수정 1차 C2, 2차에서 정규화·플러그인 이름까지 좁힘).
    """
    return managed_install_path(path, json_path) is not None


def _remove_tree(path: Path) -> None:
    """이 도구가 만든 폴더만 지운다(호출하는 쪽이 출처를 보장). 실패는 그대로 올린다."""
    shutil.rmtree(path)


class RollbackIncompleteError(PluginError):
    """갱신이 실패했고 되돌리기도 일부 실패 — 「롤백 완료」라고 말하면 안 되는 경우."""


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
    entries, _err = _read_entries(json_path)
    return entries


def _read_entries(json_path: Path) -> tuple[list[InstallEntry], str | None]:
    """json의 techdoc 항목과 읽기 오류. 파일이 없으면 ([], None), 있는데 못 읽으면 ([], 오류)."""
    if not json_path.exists():
        return [], None
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [], f"installed_plugins.json을 읽지 못했습니다({json_path}): {e}"
    return find_install_entries(data, PLUGIN_NAME, json_path), None


def json_backup_path(json_path: Path, now) -> Path:
    return json_path.with_name(f"{json_path.name}.bak-{_utc_stamp(now)}")


def record_installs(json_path: Path,
                    updates: list[tuple[InstallEntry, str, Path]], now=None) -> Path:
    """json을 백업한 뒤 여러 항목의 version·installPath·lastUpdated를 한 번에 갱신. 백업 경로 반환.

    updates = [(항목, 새 판, 새 installPath)]. 다른 플러그인 항목은 건드리지 않는다. 임시 파일에 쓴 뒤
    교체(반쯤 쓴 json 방지). `now`(UTC)를 주면 백업 폴더와 같은 시각 접미를 쓴다.
    """
    from datetime import datetime, timezone

    now = now or datetime.now(timezone.utc)
    backup = json_backup_path(json_path, now)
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


MARKETPLACES_JSON = "known_marketplaces.json"


def marketplaces_path() -> Path:
    """Claude Code 마켓 기록 json 경로 — 홈 아래 기본값(호출 시점에 계산, 검증 V-89)."""
    return Path.home() / ".claude" / "plugins" / MARKETPLACES_JSON


def _canon(p: Path | str) -> str:
    """비교용 정규 경로 문자열 — 절대 경로·대소문자·구분자 정리(있으면 실제 경로)."""
    try:
        q = Path(os.path.abspath(str(p))).resolve()
    except (OSError, RuntimeError):
        q = Path(os.path.abspath(str(p)))
    return os.path.normcase(str(q))


def _marketplace_target(loc: str, moves: dict[Path, Path]) -> Path | None:
    """마켓 installLocation → 바꿀 새 경로(없으면 None).

    ① 옛 installPath(`moves`의 키)와 같은 정규 경로면 그 새 경로. ② 사라진 폴더이고 키와 같은 부모
    (`<캐시>/<마켓>/techdoc-plugin/`) 아래 판 폴더 꼴이면 — 이전 갱신이 남긴 끊긴 기록(V-89 그 자체) — 그
    키의 새 경로. 있는 폴더·다른 부모(사용자가 등록한 개발 폴더·다른 마켓)는 건드리지 않는다."""
    c = _canon(loc)
    for old, new in moves.items():
        if c == _canon(old):
            return new
    p = Path(os.path.abspath(loc))
    if p.exists() or not VERSION_RE.match(p.name):
        return None
    for old, new in moves.items():
        if _canon(p.parent) == _canon(Path(old).parent):
            return new
    return None


def record_marketplaces(mp_json: Path, moves: dict[Path, Path], now=None,
                        changed: list[str] | None = None) -> Path | None:
    """마켓 기록의 installLocation을 새 판 폴더로 (검증 V-89).

    바꾸는 항목은 둘뿐: ① 옛 installPath(`moves`의 키)를 가리키던 항목 ② 끊긴 기록 — 가리키는 폴더가
    **존재하지 않고**, 이름이 판 꼴(`VERSION_RE`)이며, 부모가 옮기는 키의 부모(`<캐시>/<마켓>/techdoc-plugin/`)와
    같은 항목(이전 갱신이 남긴 V-89 상태; 인터페이스 확장). 있는 폴더·판 꼴이 아닌 이름·다른 부모는 그대로.

    `moves` = {옛 installPath(정규 경로): 새 installPath}. 바꾼 항목의 `installLocation`·`lastUpdated`만
    고치고(다른 칸·다른 마켓·순서는 그대로) 백업 `known_marketplaces.json.bak-<UTC 시각>` 경로를 돌려준다.
    바꿀 항목이 없거나 파일이 없거나 읽지 못하면 None(파일 무변경). 임시 파일에 쓴 뒤 `os.replace`.
    `changed`를 주면 바꾼 마켓 이름을 덧붙인다(출력용).
    """
    from datetime import datetime, timezone

    if not mp_json.is_file():
        return None
    try:
        data = json.loads(mp_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    now = now or datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    names = []
    for name, ent in data.items():
        loc = ent.get("installLocation") if isinstance(ent, dict) else None
        if not isinstance(loc, str) or not loc:
            continue
        new = _marketplace_target(loc, moves)
        if new is None or _canon(new) == _canon(loc):
            continue
        ent["installLocation"] = str(new)
        ent["lastUpdated"] = stamp
        names.append(str(name))
    if not names:
        return None
    backup = json_backup_path(mp_json, now)
    shutil.copy2(mp_json, backup)
    tmp = mp_json.with_name(mp_json.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, mp_json)
    if changed is not None:
        changed.extend(names)
    return backup


def record_install(entry: InstallEntry, version: str) -> Path:
    """항목 하나의 version·lastUpdated 갱신(installPath 유지) — `record_installs`의 얇은 래퍼."""
    return record_installs(entry.json_path, [(entry, version, entry.install_path)])


def resolve_targets(
    plugin_root: Path | None, installed_json: Path | None, scope: str | None = None
) -> tuple[Path, list[InstallEntry], list[InstallEntry], str | None]:
    """갱신 대상 → (실행 폴더, 선택된 항목, 전체 항목, 오류).

    plugin_root만 주입되고 json이 없으면(기존 테스트) 실제 홈을 읽지 않고 항목 없이 그 폴더만 쓴다.
    json에 techdoc 항목이 없으면 실행 폴더가 캐시 판 폴더일 때만 경고 후 그 폴더를 제자리 갱신하고, 캐시 밖
    (개발 체크아웃 등)이면 오류. json이 있는데 읽지 못하면(깨짐·잠김) 제자리 갱신으로 넘어가지 않고 오류
    (수정 2차 I4). `scope`를 주면 그 scope 항목만 고른다. 선택된 항목의 installPath에 플러그인이 없으면
    엉뚱한 폴더를 고치지 않고 오류.
    """
    run_dir = plugin_root or PLUGIN_ROOT_DEFAULT
    if plugin_root is not None and installed_json is None:
        return run_dir, [], [], None
    json_path = installed_json or installed_plugins_path()
    all_entries, read_err = _read_entries(json_path)
    if read_err:
        return run_dir, [], [], f"{read_err} — 고치거나 잠근 프로그램을 닫은 뒤 다시 실행하세요"
    if not all_entries:
        _c, code, detail = install_path_status(run_dir, json_path)
        if code != "ok":
            return run_dir, [], [], (
                f"installed_plugins.json에서 techdoc 설치를 찾지 못해({json_path}) 실행 폴더를 제자리 "
                f"갱신하려 했으나 거부합니다 — {refusal_message(run_dir, code, detail)}")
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


@dataclass
class InstallOutcome:
    """`install_new_version` 결과. 앞 셋은 (판, [(항목, 새 installPath)], 백업 폴더)로 풀어 쓸 수 있다."""

    version: str
    results: list[tuple[InstallEntry, Path]]
    backup_dir: Path | None                       # 이번에 무엇도 옮기지 않았으면 None
    left_in_place: list[tuple[Path, str]]         # 옮기지 못하고 그대로 둔 폴더와 이유
    pruned: list[Path]                            # 정리한 오래된 백업
    prune_failed: list[tuple[Path, str]]          # 정리하려다 실패한 백업과 이유(일부 남았을 수 있음)
    warnings: list[str]                           # 커밋 뒤 정리 중 문제(설치는 끝남)
    marketplaces: list[str] = field(default_factory=list)   # 위치를 새 판으로 고친 마켓 이름(V-89)

    def __iter__(self):
        return iter((self.version, self.results, self.backup_dir))


def install_new_version(
    zip_path: Path,
    todo: list[InstallEntry],
    all_entries: list[InstallEntry],
    json_path: Path,
    mp_json: Path | None = None,
) -> InstallOutcome:
    """새 판을 **새 폴더** `<캐시>/<이름>/<판>/`에 깨끗이 설치하고 항목의 installPath를 그리로 옮긴다.

    `mp_json`(기본: json 옆 `known_marketplaces.json`) — ④에서 옛 installPath를 가리키던 마켓 위치도 새 판
    폴더로 고친다(검증 V-89, 파일이 없으면 건너뜀). 되돌릴 때는 이 파일도 시작 때 바이트로.

    출처 원칙(수정 1차): 이 도구는 자기가 만들었거나 Claude Code 캐시 안에 있다고 증명할 수 있는 것만
    옮기고, 지우는 것은 이 실행이 만든 것과 표지(`BACKUP_MARKER`)가 있는 자기 백업뿐이다.
    - 캐시 밖 installPath(사용자가 관리하는 개발 폴더 등)는 거부한다(PluginError, 아무것도 안 바꿈).
    - 폴더 이동은 같은 볼륨의 이름 바꾸기(`os.rename`)만 — 복사 뒤 삭제로 대신하지 않는다.

    순서: ① 임시 폴더에 풀고 plugin.json 검증 ② 같은 이름 폴더가 있으면 백업으로 옮김 ③ 임시 폴더를 새
    판 폴더로 이동 ④ json 기록(installed_plugins 한 번 + 마켓 위치) ⑤ 더는 아무 항목도 안 쓰는 옛 폴더를 백업으로 옮김 — 쓰는
    프로세스가 있어 옮기지 못하면 **그대로 두고** 경고하며 다음 실행 때 다시 시도한다(설치는 이미 새 판).
    ①~④의 어떤 예외에서도 되돌린다(만든 폴더 제거·옮긴 폴더 복귀·json을 시작 때 바이트로) — 실패하면
    PluginError, 되돌리기도 일부 실패하면 `RollbackIncompleteError`(남은 것을 메시지에 적음).
    성공한 뒤 표지 있는 오래된 백업만 최근 KEEP_UPDATE_BACKUPS개를 남기고 정리해 `pruned`로 알린다.
    """
    from datetime import datetime, timezone

    # 판단과 작업을 같은 정규 경로로(수정 2차) — 이후 모든 부모·새 판·옛 폴더는 canon 기준
    statuses = [(e, install_path_status(e.install_path, json_path)) for e in todo]
    refused = [refusal_message(e.install_path, code, detail)
               for e, (c, code, detail) in statuses if c is None]
    if refused:
        raise PluginError(" / ".join(refused))
    canon = [(e, c) for e, (c, _code, _d) in statuses]
    now = datetime.now(timezone.utc)
    stamp = _utc_stamp(now)
    backups = json_path.parent / UPDATE_BACKUPS_DIR
    journal: list[tuple] = []        # ("created", 폴더) · ("backupdir", 폴더) · ("moved", 원래, 백업)
    holder: dict[str, Path] = {}
    mp_json = mp_json or json_path.with_name(MARKETPLACES_JSON)
    # 되돌리기 일지 — json 둘의 시작 바이트(없던 파일은 None: 되돌릴 때 만들지 않는다)
    starts = {p: (p.read_bytes() if p.is_file() else None) for p in (json_path, mp_json)}
    bak_path = json_backup_path(json_path, now)
    ours = [bak_path, json_path.with_name(json_path.name + ".tmp"),
            json_backup_path(mp_json, now), mp_json.with_name(mp_json.name + ".tmp")]
    ours_absent = {p: not p.exists() for p in ours}
    mp_changed: list[str] = []

    def _backup_dir() -> Path:
        if "dir" not in holder:
            backups.mkdir(parents=True, exist_ok=True)
            d, n = backups / stamp, 1
            while d.exists():
                d, n = backups / f"{stamp}-{n}", n + 1
            d.mkdir()
            journal.append(("backupdir", d))
            (d / BACKUP_MARKER).write_text(json.dumps(
                {"tool": "techdoc-plugin update_plugin", "created_utc": stamp}), encoding="utf-8")
            holder["dir"] = d
        return holder["dir"]

    def _move_to_backup(src: Path) -> None:
        d = _backup_dir()
        dst, n = d / src.name, 1
        while dst.exists():          # 같은 이름이 이미 백업에 있으면 번호를 붙여 덮어쓰지 않는다
            dst, n = d / f"{src.name}-{n}", n + 1
        os.rename(src, dst)          # 이름 바꾸기만 — 잠겨 있으면 실패하고 아무것도 지우지 않는다(C1)
        journal.append(("moved", src, dst))

    keep = [e.install_path for e in all_entries if e not in todo]
    try:
        if not zipfile.is_zipfile(zip_path):
            raise PluginError(f"zip 파일이 아닙니다: {zip_path}")
        # ① 부모(캐시 폴더)마다 임시 폴더에 풀고 검증 — 이름은 새로 만든 것만(기존 폴더를 지우지 않음)
        staged: dict[Path, tuple[Path, str]] = {}   # 부모 → (임시 폴더, 판)
        version = ""
        for parent in dict.fromkeys(c.parent for _, c in canon):
            tmp = Path(tempfile.mkdtemp(prefix=f".techdoc-update-{stamp}-", dir=parent))
            journal.append(("created", tmp))
            with zipfile.ZipFile(zip_path) as zf:
                _check_zip(zf)
                zf.extractall(tmp)
            ver = read_current_version(tmp)
            if not VERSION_RE.match(ver):   # 폴더 이름으로 쓰기 전에 — `../..` 같은 판은 --force여도 거부
                raise PluginError(f"zip의 판 문자열이 올바르지 않습니다(X.Y.Z 꼴만): {ver!r}")
            if version and ver != version:
                raise PluginError(f"zip의 판이 일관되지 않습니다: {ver} / {version}")
            version = ver
            staged[parent] = (tmp, ver)
        # ②③ 새 판 폴더로
        new_paths: dict[Path, Path] = {}
        for parent, (tmp, ver) in staged.items():
            dest = parent / ver
            if _is_link(dest):
                raise PluginError(f"새 판 폴더 자리가 링크·접합점입니다 — 건드리지 않습니다: {dest}")
            if dest.exists():
                if any(_same(dest, k) for k in keep):
                    raise PluginError(
                        f"새 판 폴더가 이미 있고 갱신하지 않는 다른 설치 항목이 쓰고 있습니다: {dest} "
                        "— --scope 없이 모든 항목을 함께 갱신하세요")
                try:
                    _move_to_backup(dest)
                except OSError as e:
                    raise PluginError(
                        f"같은 이름의 판 폴더를 쓰는 프로세스가 있어 바꾸지 못했습니다: {dest} ({e}) "
                        "— 그 폴더를 쓰는 프로그램(작업 폴더로 연 터미널 등)을 닫고 다시 실행하세요") from e
            os.rename(tmp, dest)
            journal[:] = [j for j in journal if j[:2] != ("created", tmp)]
            journal.append(("created", dest))
            new_paths[parent] = dest
        # ④ json
        results = [(e, new_paths[c.parent]) for e, c in canon]
        record_installs(json_path, [(e, version, p) for e, p in results], now=now)
        record_marketplaces(mp_json, {c: new_paths[c.parent] for _e, c in canon}, now=now,
                            changed=mp_changed)
    except BaseException as exc:
        failures = _undo(journal)
        for p, before in starts.items():   # I1·V-89 — json 둘은 시작 때 바이트로(어디서 실패했든)
            try:
                if before is not None and (not p.is_file() or p.read_bytes() != before):
                    restore = p.with_name(p.name + ".restore")
                    restore.write_bytes(before)
                    os.replace(restore, p)
            except OSError as e:
                failures.append(f"{p.name} 복원 실패: {e} — 백업: {json_backup_path(p, now)}")
        try:   # 이번에 만든 .bak·.tmp는 지운다
            for p, absent in ours_absent.items():
                if absent and p.exists():
                    p.unlink()
        except OSError as e:
            failures.append(f"갱신 중 만든 백업·임시 파일 정리 실패: {e}")
        detail = str(exc) if isinstance(exc, PluginError) else f"{type(exc).__name__}: {exc}"
        if failures:
            raise RollbackIncompleteError(
                f"{detail}\n되돌리기 일부 실패 — 수동 복원이 필요합니다:\n  "
                + "\n  ".join(failures)) from exc
        if isinstance(exc, PluginError | KeyboardInterrupt | SystemExit):
            raise
        raise PluginError(detail) from exc
    # ⑤ 커밋 뒤 — 설치는 이미 새 판. 여기서의 어떤 실패도 되돌리지 않고 경고만(수정 2차 I3)
    out = InstallOutcome(version, results, None, [], [], [], [], mp_changed)
    try:
        _after_commit(out, json_path, backups, holder, keep, new_paths, canon, _move_to_backup)
    except Exception as e:  # 커밋 뒤 정리 실패는 설치를 깨지 않으므로 알리기만
        out.warnings.append(f"설치는 끝났지만 옛 판 정리 중 문제가 있었습니다: {type(e).__name__}: {e}")
    out.backup_dir = holder.get("dir")
    return out


def _after_commit(out: InstallOutcome, json_path: Path, backups: Path, holder: dict,
                  keep: list[Path], new_paths: dict, canon: list, move) -> None:
    """옛 판 폴더를 백업으로 옮기고(못 옮기면 그대로 두고 다음에 다시), 오래된 자기 백업을 정리한다."""
    still_used = keep + list(new_paths.values())
    olds = _load_pending(backups) + [c for _, c in canon]
    for old in dict.fromkeys(olds):
        real = managed_install_path(old, json_path)   # 위조된 기록·다른 플러그인 폴더는 여기서 걸러짐
        if real is None or any(_same(real, u) for u in still_used):
            continue
        try:
            move(real)
        except OSError as e:
            out.left_in_place.append((real, str(e)))
    _save_pending(backups, [p for p, _ in out.left_in_place])
    d = holder.get("dir")   # 이번에 만든 백업 폴더가 표지만 남았으면(아무것도 못 옮김) 지우고 알리지 않는다
    if d is not None and not [p for p in d.iterdir() if p.name != BACKUP_MARKER]:
        _remove_tree(d)
        holder.pop("dir")
    # 표지 있는(이 도구가 만든) 오래된 백업만 정리, 최근 KEEP_UPDATE_BACKUPS개 유지
    if backups.is_dir():
        marked = sorted(p for p in backups.iterdir()
                        if p.is_dir() and not _is_link(p) and (p / BACKUP_MARKER).is_file())
        for p in marked[: max(0, len(marked) - KEEP_UPDATE_BACKUPS)]:
            if holder.get("dir") is not None and _same(p, holder["dir"]):
                continue
            try:
                _remove_tree(p)
                out.pruned.append(p)
            except OSError as e:
                out.prune_failed.append((p, str(e)))


PENDING_FILE = "pending-cleanup.json"   # 옮기지 못한 옛 판 폴더 — 다음 실행 때 다시 시도


def _load_pending(backups: Path) -> list[Path]:
    try:
        data = json.loads((backups / PENDING_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Path(p) for p in data.get("paths", [])] if isinstance(data, dict) else []


def _save_pending(backups: Path, paths: list[Path]) -> None:
    f = backups / PENDING_FILE
    if paths:
        backups.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"paths": [str(p) for p in paths]}, ensure_ascii=False, indent=2),
                     encoding="utf-8")
    elif f.is_file():
        f.unlink()


def _undo(journal: list[tuple]) -> list[str]:
    """기록을 거꾸로 되돌린다. 되돌리지 못한 것을 사람이 읽을 문장으로 돌려준다(빈 목록 = 완전 복원).

    옮긴 폴더를 돌려놓을 자리에 무언가 남아 있으면(지우기 실패) 그 안으로 옮겨 넣지 않고 알린다.
    백업 폴더는 되돌리지 못한 것이 남아 있으면 지우지 않는다(원본이 거기 있다).
    """
    failures: list[str] = []
    for op in reversed(journal):
        try:
            if op[0] == "created":
                if op[1].exists():
                    _remove_tree(op[1])
            elif op[0] == "backupdir":
                rest = [p for p in op[1].iterdir() if p.name != BACKUP_MARKER] \
                    if op[1].exists() else []
                if not rest:
                    _remove_tree(op[1])
                else:   # 되돌리지 못한 원본이 있다 — 표지를 떼어 자동 정리에서 영구히 뺀다
                    (op[1] / BACKUP_MARKER).unlink(missing_ok=True)
                    failures.append(f"원본이 남은 백업 폴더(자동 정리 안 함): {op[1]}")
            else:
                src, dst = op[1], op[2]
                if src.exists():
                    failures.append(f"{src} 자리에 지우지 못한 폴더가 남아 원본을 되돌리지 못함 "
                                    f"— 원본은 {dst}")
                    continue
                os.rename(dst, src)
        except OSError as e:
            failures.append(f"{op[1]} 되돌리기 실패: {e}")
    return failures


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
    parser.add_argument("--force", action="store_true",
                        help="동일 버전이어도 강제 재설치 (zip 판이 태그와 다르거나 설치 판보다 낮아도 진행)")
    parser.add_argument("-y", "--yes", action="store_true", help="확인 없이 적용 (비대화식)")
    parser.add_argument("--installed-json",
                        help="installed_plugins.json 경로 (기본: ~/.claude/plugins/…)")
    parser.add_argument("--scope", choices=SCOPES,
                        help="이 scope의 설치 항목만 갱신 (기본: techdoc의 모든 scope·항목)")
    parser.add_argument("--marketplaces-json",
                        help="known_marketplaces.json 경로 (기본: installed_plugins.json 옆, 검증 V-89)")
    args = parser.parse_args(argv)
    _ensure_utf8_stdout()

    if installed_json is None and args.installed_json:
        installed_json = Path(args.installed_json)
    run_dir, entries, all_entries, err = resolve_targets(plugin_root, installed_json, args.scope)
    if err:
        print(f"오류: {err}", file=sys.stderr)
        return 1
    root = run_dir  # 항목이 없을 때(제자리 갱신) 대상 폴더

    if entries:   # 정규 캐시 판 폴더가 아닌 installPath는 옮기거나 지우지 않고 건너뛴다(이유를 사실대로)
        json_path = installed_json or installed_plugins_path()
        refused = []
        for e in entries:
            _c, code, detail = install_path_status(e.install_path, json_path)
            if code != "ok":
                refused.append(e)
                print(f"경고: [{e.scope or '?'}] {refusal_message(e.install_path, code, detail)}",
                      file=sys.stderr)
        entries = [e for e in entries if e not in refused]
        if not entries:
            print("오류: 이 도구로 갱신할 수 있는 설치 항목이 없습니다(위 경고의 이유).", file=sys.stderr)
            return 1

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

        # I2 — zip 판이 릴리스 태그와 다르거나 지금 설치 판보다 낮으면 --force 없이 거부
        currents = [cur_by_path[e.install_path] for e in todo] if entries else [current]
        problems = check_zip_version(zip_path, latest.version, currents)
        if problems:
            if not args.force:
                for p in problems:
                    print(f"오류: {p}", file=sys.stderr)
                print("아무것도 바꾸지 않았습니다. 의도한 것이면 --force로 다시 실행하세요.",
                      file=sys.stderr)
                return 1
            for p in problems:
                print(f"경고 (--force로 진행): {p}", file=sys.stderr)

        if entries:
            # v1.12: 새 판 폴더에 깨끗이 설치하고 모든 항목의 installPath를 옮긴다(롤백은 함수 안)
            try:
                mp_json = Path(args.marketplaces_json) if args.marketplaces_json else None
                out = install_new_version(zip_path, todo, all_entries, json_path, mp_json)
            except RollbackIncompleteError as e:
                print(f"치명적 (apply): {e}", file=sys.stderr)
                return 1
            except Exception as e:  # PluginError 밖의 예외도 되돌린 뒤 여기로 온다
                print(f"오류 (apply): {e}", file=sys.stderr)
                print("롤백 완료. 이전 상태로 복원됨.", file=sys.stderr)
                return 1
            installed = out.version
            for e, new_path in out.results:
                print(f"  [{e.scope or '?'}] v{cur_by_path[e.install_path]} -> v{installed}: "
                      f"{e.install_path} -> {new_path}")
            print(f"installed_plugins.json 갱신 ({len(out.results)}개 항목, 백업: "
                  f"{json_path.name}.bak-*)")
            for name in out.marketplaces:
                print(f"마켓 위치도 새 판으로: {name}")
            print(f"설치 판(installPath 기준): v{installed}")
            print_reload_hint()
            for path, why in out.left_in_place:
                print(f"경고: 옛 판 폴더를 쓰는 프로세스가 있어 옮기지 못했습니다 — 그대로 둠: {path} "
                      f"({why}). Claude Code는 이제 새 판을 읽으며, 다음 실행 때 다시 정리합니다.",
                      file=sys.stderr)
            for p in out.pruned:
                print(f"오래된 갱신 백업 정리: {p}")
            for p, why in out.prune_failed:
                print(f"경고: 오래된 갱신 백업을 다 지우지 못했습니다: {p} ({why})", file=sys.stderr)
            for w in out.warnings:   # 커밋 뒤 문제 — 되돌리지 않았고 설치는 새 판이다
                print(f"경고: {w}", file=sys.stderr)
            if out.backup_dir is not None:
                print(f"이전 판 폴더 백업 위치: {out.backup_dir} (필요 시 수동 롤백 가능)")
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
