"""환경 진단 — 설치 직후 첫 실행 권장.

검증 항목:
  - Python 버전 (>=3.10)
  - 필수 의존성 (pydantic, rapidfuzz, matplotlib, jinja2, rich)
  - 한글 폰트 가용성 (matplotlib)
  - 본문·그림 글꼴(토큰 font.body 첫 글꼴) — 동봉 파일 → 시스템·사용자별 글꼴 차례, 없으면 대체 글꼴
    이름과 함께 경고 (F91, 검증 V-20·V-90)
  - 선택 의존성 (playwright, python-docx) — 없으면 PDF/DOCX 비활성
  - techdoc_core 디자인 템플릿 5종 존재
  - 공통 CSS (_shared) 존재
  - 발표자료(덱): python-pptx·Pillow·덱 글꼴, PowerPoint는 선택 (v1.12-h5 — 21번째 항목, 없으면 경고)
  - 마켓 위치: techdoc 마켓 기록의 installLocation이 있는 폴더인가 (검증 V-89 — 22번째 항목)

사용법:
    python -m scripts.doctor
"""

from __future__ import annotations

import argparse
import importlib
import sys
import unicodedata
from pathlib import Path

DETAIL_WIDTH = 48   # 상세 칸 한 줄 표시 폭(칸, 한글 등 전각은 2칸) — 넘으면 다음 줄에 같은 들여쓰기로 이어 찍는다


def _cols(s: str) -> int:
    """화면 표시 폭 — 전각·넓은 글자(한글 등)는 2칸."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def wrap_columns(text: str, width: int) -> list[str]:
    """표시 폭 기준 줄바꿈(검증 V-20·리뷰 M4) — 띄어쓰기에서 나누고, 한 낱말이 폭을 넘으면 글자 단위로.
    글자를 버리지 않는다(이은 줄의 띄어쓰기만 줄 끝에서 빠진다)."""
    lines: list[str] = []
    cur = ""
    for word in text.split():
        cand = f"{cur} {word}" if cur else word
        if _cols(cand) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = ""
        for ch in word:
            if _cols(cur + ch) > width:
                lines.append(cur)
                cur = ""
            cur += ch
    if cur:
        lines.append(cur)
    return lines


class DoctorResult:
    def __init__(self):
        self.checks: list[dict] = []
        self.fatal = 0
        self.warnings = 0
        self.ok_count = 0

    def add(self, name: str, status: str, detail: str = "", fix: str = ""):
        self.checks.append({"name": name, "status": status, "detail": detail, "fix": fix})
        if status == "FAIL":
            self.fatal += 1
        elif status == "WARN":
            self.warnings += 1
        elif status == "OK":
            self.ok_count += 1

    def print_summary(self):
        print("=" * 70)
        print(f"{'Check':<35}{'Status':<10}{'Detail'}")
        print("-" * 70)
        for c in self.checks:
            mark = {"OK": "[OK]", "WARN": "[WARN]", "FAIL": "[FAIL]"}.get(c["status"], c["status"])
            # 상세는 자르지 않고 다음 줄로 이어 찍는다(검증 V-20 — 처방에 필요한 이름이 잘리던 문제)
            lines = wrap_columns(c["detail"] or "", DETAIL_WIDTH) or [""]
            print(f"{c['name']:<35}{mark:<10}{lines[0]}")
            for more in lines[1:]:
                print(" " * 45 + more)
        print("-" * 70)
        print(f"  OK: {self.ok_count}, WARN: {self.warnings}, FAIL: {self.fatal}")
        print("=" * 70)

        # 수정 제안
        suggestions = [c for c in self.checks if c["fix"]]
        if suggestions:
            print("\n수정 제안:")
            for c in suggestions:
                print(f"  [{c['name']}] {c['fix']}")


def check_python_version(r: DoctorResult) -> None:
    major, minor = sys.version_info[:2]
    if major < 3 or (major == 3 and minor < 10):
        r.add("Python version", "FAIL",
              detail=f"{major}.{minor} (need >=3.10)",
              fix="Python 3.10 이상 설치")
    else:
        r.add("Python version", "OK", detail=f"{major}.{minor}.{sys.version_info.micro}")


def check_import(r: DoctorResult, module: str, required: bool, fix_hint: str = "") -> None:
    try:
        importlib.import_module(module)
        r.add(f"import {module}", "OK")
    except ImportError:
        status = "FAIL" if required else "WARN"
        r.add(f"import {module}", status,
              detail="not installed",
              fix=fix_hint or f"pip install {module}")


def check_korean_font(r: DoctorResult) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import font_manager
    except ImportError:
        r.add("Korean font", "FAIL", detail="matplotlib not available",
              fix="pip install matplotlib")
        return

    candidates = ["Pretendard", "Malgun Gothic", "AppleGothic", "NanumGothic"]
    available = {f.name for f in font_manager.fontManager.ttflist}
    found = [n for n in candidates if n in available]

    if found:
        r.add("Korean font", "OK", detail=found[0])
    else:
        r.add("Korean font", "WARN",
              detail="no Korean font",
              fix="Pretendard 또는 NanumGothic 설치 (matplotlib 한글 표시용)")


_FONT_EXT = (".ttf", ".otf", ".ttc", ".otc")


def user_font_dirs(platform: str | None = None, home: Path | None = None) -> list[Path]:
    """사용자별 글꼴 폴더(검증 V-90) — Windows는 사용자 설치 글꼴이 시스템 폴더가 아니라 여기 있다.

    win32: `%LOCALAPPDATA%\\Microsoft\\Windows\\Fonts` · darwin: `~/Library/Fonts` ·
    그 밖: `$XDG_DATA_HOME/fonts`(없으면 `~/.local/share/fonts`)·`~/.fonts`."""
    import os

    plat = platform or sys.platform
    home = home or Path.home()
    if plat == "win32":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else home / "AppData" / "Local"
        return [base / "Microsoft" / "Windows" / "Fonts"]
    if plat == "darwin":
        return [home / "Library" / "Fonts"]
    xdg = os.environ.get("XDG_DATA_HOME")
    return list(dict.fromkeys([(Path(xdg) if xdg else home / ".local" / "share") / "fonts",
                               home / ".local" / "share" / "fonts", home / ".fonts"]))


def _registry_user_fonts() -> list[Path]:
    """Windows 사용자 글꼴 등록(HKCU …\\Fonts)의 절대 경로 — 사용자 폴더 밖에 등록된 글꼴까지."""
    if sys.platform != "win32":
        return []
    try:
        import winreg

        out = []
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows NT\CurrentVersion\Fonts") as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                _name, value, _t = winreg.EnumValue(k, i)
                if isinstance(value, str) and Path(value).is_absolute():
                    out.append(Path(value))
        return out
    except OSError:
        return []


def font_files(dirs: list[Path]) -> list[Path]:
    """폴더들(하위 폴더 포함) 안의 글꼴 파일."""
    out = []
    for d in dirs:
        if d.is_dir():
            out += sorted(p for p in d.rglob("*") if p.suffix.lower() in _FONT_EXT and p.is_file())
    return out


def font_families_in(paths) -> set[str]:
    """글꼴 파일의 가족 이름(이름표 1·16번) — 못 읽는 파일은 건너뛴다(fontTools, matplotlib 의존)."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return set()
    names: set[str] = set()
    for p in paths:
        try:
            font = TTFont(p, lazy=True, fontNumber=0)
            for nid in (1, 16):
                n = font["name"].getDebugName(nid)
                if n:
                    names.add(n)
            font.close()
        except Exception:  # 깨진·지원하지 않는 글꼴 파일
            continue
    return names


def installed_font_families() -> set[str]:
    """설치된 글꼴 가족 이름 — matplotlib 캐시 + 시스템 글꼴 파일(`findSystemFonts`) + 사용자별 글꼴 폴더·
    등록(V-20·V-90: 캐시만 보면 사용자 설치 Pretendard를 「미설치」로 잘못 알린다)."""
    names: set[str] = set()
    paths: list[Path] = []
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import font_manager

        names |= {f.name for f in font_manager.fontManager.ttflist}
        paths += [Path(p) for p in font_manager.findSystemFonts()]
    except ImportError:
        pass
    paths += font_files(user_font_dirs()) + _registry_user_fonts()
    return names | font_families_in(dict.fromkeys(paths))


def check_body_font(r: DoctorResult, available: set[str] | None = None,
                    bundled: list | None = None) -> None:
    """본문·그림 글꼴(토큰 `font.body` 첫 글꼴)을 쓸 수 있는가 (v1.12-d3 F91, 검증 V-20·V-90).

    동봉 글꼴(`techdoc_core.design.fonts`) → 시스템 글꼴(시스템·사용자별 폴더) 차례로 본다. 동봉 파일이
    있으면 책 PDF·웹북 본문은 그것으로 찍히므로 OK. 둘 다 없으면 브라우저가 목록의 다음 글꼴로 바꿔
    찍으므로 실제로 쓰일 글꼴 이름을 알리고 경고한다(실패 아님).
    """
    name = "body font (token)"
    try:
        from techdoc_core.design.tokens import load_tokens

        families = [f for f in load_tokens().get("font.body")
                    if f not in ("sans-serif", "serif", "monospace")]
    except Exception as e:  # 토큰을 못 읽으면 다른 점검이 잡는다
        r.add(name, "WARN", detail=f"토큰을 읽지 못함 — {str(e)[:40]}")
        return
    if not families:
        r.add(name, "OK", detail="-")
        return
    first = families[0]
    if bundled is None:
        from techdoc_core.design.fonts import bundled_body_fonts

        bundled = bundled_body_fonts()
    bundled = [f for f in bundled if getattr(f, "family", "").lower() == first.lower()]
    if bundled:   # 판정이 이미 OK — 시스템 글꼴 파일을 모두 여는 탐색(수 초)은 하지 않는다(리뷰 M3)
        weights = "·".join(str(f.weight) for f in bundled)
        r.add(name, "OK", detail=f"{first} — 동봉 글꼴 사용(PDF·웹북 본문, 굵기 {weights})")
        return
    if available is None:
        available = installed_font_families()
    if first in available:
        r.add(name, "OK", detail=f"{first} — 시스템 글꼴")
        return
    used = next((f for f in families[1:] if f in available), "시스템 기본 글꼴")
    r.add(name, "WARN",
          detail=f"{first} 미설치·동봉 파일 없음 — 본문·그림이 {used}(으)로 대체되어 찍힘",
          fix=f"플러그인 재설치(동봉 글꼴 vendor/pretendard) 또는 {first} 글꼴 설치"
              "(PDF·웹북 본문·그림 글꼴, 토큰 font.body 첫 글꼴)")


def check_marketplace_location(r: DoctorResult, mp_json: Path | None = None) -> None:
    """techdoc 마켓 기록의 설치 위치가 있는 폴더인가 (검증 V-89).

    `installed_plugins.json`(마켓 기록 옆)의 `techdoc-plugin@<마켓>` 키로 마켓 이름을 찾고, 그 마켓의
    `installLocation`이 사라진 폴더(갱신이 옛 판 폴더를 백업으로 옮긴 뒤 등)면 경고한다. 다른 마켓은 보지 않는다.
    """
    import json

    name = "marketplace location"
    mp_json = mp_json or Path.home() / ".claude" / "plugins" / "known_marketplaces.json"
    if not mp_json.is_file():
        r.add(name, "OK", detail="마켓 기록 없음 — 건너뜀")
        return
    try:
        data = json.loads(mp_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        r.add(name, "WARN", detail=f"마켓 기록을 읽지 못함 — {str(e)[:40]}",
              fix="`/plugin`으로 마켓을 다시 추가")
        return
    try:
        installed = json.loads(mp_json.with_name("installed_plugins.json").read_text(encoding="utf-8"))
        keys = [str(k) for k in (installed.get("plugins") or {})]
    except (OSError, ValueError, AttributeError):
        keys = []
    markets = [k.split("@", 1)[1] for k in keys if k.split("@", 1)[0] == "techdoc-plugin" and "@" in k]
    markets = [m for m in dict.fromkeys(markets) if isinstance(data, dict) and m in data]
    if not markets:
        r.add(name, "OK", detail="techdoc 마켓 기록 없음 — 건너뜀")
        return
    gone = []
    for m in markets:
        loc = (data[m] or {}).get("installLocation") if isinstance(data[m], dict) else None
        if loc and not Path(loc).is_dir():
            gone.append(f"{m}: {loc}")
    if gone:
        r.add(name, "WARN", detail="마켓 위치가 없는 폴더 — " + " · ".join(gone),
              fix="`/techdoc-update --force` 또는 `/plugin`으로 마켓을 다시 추가")
    else:
        r.add(name, "OK", detail=", ".join(markets))


def _powerpoint_installed() -> bool:
    """PowerPoint(COM) 등록 여부 — 띄우지 않고 레지스트리만 본다. Windows가 아니면 False."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "PowerPoint.Application"):
            return True
    except OSError:
        return False


def check_deck(r: DoctorResult) -> None:
    """발표자료(덱) — python-pptx·Pillow·덱 글꼴(토큰 deck.font.body), PowerPoint는 선택 (v1.12-h5).

    덱은 선택 기능이라 실패로 세지 않는다(없으면 경고). PowerPoint가 없으면 렌더 실측(`deck_render_check`)만
    건너뛴다 — 상태를 바꾸지 않고 상세에 적는다.
    """
    name = "deck (pptx·Pillow·fonts)"
    ppt = "PowerPoint 있음(렌더 실측 가능)" if _powerpoint_installed() else \
        "PowerPoint 없음(선택 — 렌더 실측 건너뜀)"
    missing = []
    for mod, label in (("pptx", "python-pptx"), ("PIL", "Pillow")):
        try:
            __import__(mod)
        except ImportError:
            missing.append(label)
    if missing:
        r.add(name, "WARN", detail=f"{'·'.join(missing)} 없음 · {ppt}",
              fix="pip install techdoc-plugin[deck] — /techdoc-deck PPTX 생성 시")
        return
    try:
        from techdoc_core.deck.measure import FontMissingError, resolve_fonts
        from techdoc_core.design.tokens import load_tokens

        fonts = resolve_fonts(load_tokens(media="deck"))
    except FontMissingError as e:
        r.add(name, "WARN", detail=f"덱 글꼴 없음 · {ppt}",
              fix=f"덱 글꼴 설치(토큰 deck.font.body) — {str(e)[:80]}")
        return
    except Exception as e:  # 토큰을 못 읽으면 다른 점검이 잡는다
        r.add(name, "WARN", detail=f"덱 토큰을 읽지 못함 — {str(e)[:40]} · {ppt}")
        return
    r.add(name, "OK", detail=f"{fonts.family} · {ppt}")


def check_techdoc_core(r: DoctorResult) -> None:
    try:
        import techdoc_core
        r.add("techdoc_core", "OK", detail=f"v{techdoc_core.__version__}")
    except ImportError:
        r.add("techdoc_core", "FAIL",
              detail="not installed",
              fix="cd techdoc-plugin && pip install -e .")


def check_design_templates(r: DoctorResult) -> None:
    try:
        from techdoc_core.constants import DESIGN_TEMPLATE_DIR
    except ImportError:
        r.add("design templates", "FAIL",
              detail="techdoc_core not importable",
              fix="pip install -e . 먼저 실행")
        return

    expected = ["tech_report", "business_plan", "policy_report",
                "research_report", "education_material"]
    missing = []
    for name in expected:
        p = DESIGN_TEMPLATE_DIR / name / "config.json"
        if not p.exists():
            missing.append(name)

    if missing:
        r.add("design templates (5종)", "FAIL",
              detail=f"missing: {','.join(missing)}",
              fix="plugin 재설치")
    else:
        r.add("design templates (5종)", "OK", detail="all present")

    shared = DESIGN_TEMPLATE_DIR / "_shared"
    for fname in ("cards.css", "appendix.css"):
        if not (shared / fname).exists():
            r.add(f"_shared/{fname}", "FAIL", detail="missing", fix="plugin 재설치")


def check_playwright_chromium(r: DoctorResult) -> None:
    try:
        import playwright  # noqa: F401
    except ImportError:
        r.add("playwright (PDF)", "WARN",
              detail="not installed",
              fix="pip install techdoc-plugin[pdf] — HTML/MD만 생성 가능")
        return

    # Chromium 바이너리 확인 시도
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser_path = p.chromium.executable_path
            if browser_path and Path(browser_path).exists():
                # 책 조판 PDF(v1.12-d1)의 머리글·쪽번호는 CSS @page 여백 상자 — Chromium 131+ 필요
                from techdoc_core.renderers.pdf_book import MIN_CHROMIUM
                browser = p.chromium.launch()
                version = browser.version
                browser.close()
                major = int(version.split(".")[0]) if version.split(".")[0].isdigit() else 0
                if major >= MIN_CHROMIUM:
                    r.add("playwright chromium", "OK", detail=f"{version} (책 PDF 가능)")
                else:
                    r.add("playwright chromium", "WARN", detail=f"{version} < {MIN_CHROMIUM}",
                          fix=f"playwright install chromium — 책 조판 PDF(--pdf)는 Chromium "
                              f"{MIN_CHROMIUM}+ 필요(@page 여백 상자 머리글·쪽번호)")
            else:
                r.add("playwright chromium", "WARN",
                      detail="browser missing",
                      fix="playwright install chromium")
    except Exception as e:
        r.add("playwright chromium", "WARN",
              detail=str(e)[:30],
              fix="playwright install chromium")


def check_pdf_release(r: DoctorResult) -> None:
    """원본·배포본 PDF 후처리 — pypdf(+암호화 백엔드)와 권한 암호 환경 변수 **설정 여부만** (v1.12-d5).

    암호 값은 물론 길이도 출력하지 않는다. 12자 미만이면 「요건 미달」이라고만 알린다.
    """
    import os

    try:
        importlib.import_module("pypdf")
        try:
            importlib.import_module("cryptography")
            r.add("import pypdf", "OK", detail="AES-256 가능")
        except ImportError:
            r.add("import pypdf", "WARN", detail="cryptography 없음",
                  fix="pip install \"pypdf[crypto]\" — 배포본 권한 암호(AES-256)용")
    except ImportError:
        r.add("import pypdf", "WARN", detail="not installed",
              fix="pip install techdoc-plugin[pdf] — 책 PDF 책갈피·배포본 암호용")

    from techdoc_core.renderers.pdf_release import ENV, MIN_PW_LEN

    value = os.environ.get(ENV)
    if not value:
        r.add(ENV, "WARN", detail="없음",
              fix=f"배포본 PDF를 만들 때만 필요 — 환경 변수 {ENV}에 {MIN_PW_LEN}자 이상 암호 설정")
    elif len(value) < MIN_PW_LEN:
        r.add(ENV, "WARN", detail="설정됨(요건 미달)",
              fix=f"{MIN_PW_LEN}자 이상으로 다시 설정")
    else:
        r.add(ENV, "OK", detail="설정됨")


def check_vendor_assets(r: DoctorResult, plugin_root: Path | None = None) -> None:
    """동봉 mermaid·MathJax가 `MANIFEST.sha256`과 같은가 (b6)."""
    root = plugin_root or Path(__file__).resolve().parent.parent
    try:
        from scripts.check_public_boundary import vendor_integrity

        _skip, problems = vendor_integrity(root)
    except Exception as e:  # 점검 자체 실패는 경고(진단 중단 금지)
        r.add("vendor assets", "WARN", detail=f"점검 실패 — {str(e)[:30]}")
        return
    if problems:
        r.add("vendor assets", "WARN", detail=f"무결성 {len(problems)}건 불일치",
              fix="plugin 재설치 (동봉 mermaid·MathJax가 MANIFEST.sha256과 다름)")
    else:
        r.add("vendor assets", "OK", detail="무결성 일치")


def check_output_dir(r: DoctorResult, output_dir: str = "./output") -> None:
    """output 디렉토리 Write 권한 사전 점검 (F6 방어)."""
    from scripts.preflight import check_write_permission

    p = Path(output_dir)
    if p.exists() and not p.is_dir():
        r.add(f"output dir ({output_dir})", "FAIL",
              detail="not a directory",
              fix=f"rm {output_dir}")
        return

    ok, reason = check_write_permission(p)
    if ok:
        r.add(f"output dir ({output_dir})", "OK", detail="Write preflight 통과")
    else:
        r.add(f"output dir ({output_dir})", "FAIL",
              detail=reason,
              fix=f"권한 확인 후 재시도 (POSIX: chmod +w {output_dir})")


def default_output_dir() -> str:
    """점검할 출력 폴더 기본값 — 사용자 프로젝트(`CLAUDE_PROJECT_DIR`)의 output. 없으면 지금 폴더의 output.

    명령은 플러그인 폴더에서 돌므로 `./output`이면 플러그인 폴더 안에 폴더를 만든다(검증 F3 V-06)."""
    import os

    project = os.environ.get("CLAUDE_PROJECT_DIR")
    return str(Path(project) / "output") if project else str(Path.cwd() / "output")


def check_output_location(r: DoctorResult, output_dir: str) -> bool:
    """출력 점검 폴더가 플러그인 폴더 안이면 WARN만 남기고 만들지 않는다(리뷰 I-2). 점검해도 되면 True."""
    from techdoc_core.qc.config import plugin_output_problem

    problem = plugin_output_problem(output_dir)
    if problem:
        r.add(f"output dir ({output_dir})", "WARN", detail="플러그인 폴더 안 — 점검하지 않고 만들지 않음",
              fix="--output \"<프로젝트 폴더>/output\"으로 다시 (CLAUDE_PROJECT_DIR이 비어 지금 폴더가 쓰였음)")
        return False
    return True


def main() -> int:
    from scripts._cli_utf8 import ensure_utf8_streams

    ensure_utf8_streams()  # cp949 콘솔에서 상세의 「—」·한글로 진단 전체가 멈추지 않게 (G14)
    ap = argparse.ArgumentParser(description="TechDoc environment doctor")
    ap.add_argument("--output", default=None,
                    help="output 디렉토리 (확인용, 기본: $CLAUDE_PROJECT_DIR/output — 없으면 지금 폴더의 output)")
    args = ap.parse_args()

    r = DoctorResult()

    check_python_version(r)
    check_import(r, "pydantic", required=True)
    check_import(r, "rapidfuzz", required=True)
    check_import(r, "matplotlib", required=True)
    check_import(r, "yaml", required=True, fix_hint="pip install pyyaml")
    check_import(r, "jinja2", required=True)
    check_import(r, "rich", required=True)
    check_import(r, "httpx", required=True)
    check_import(r, "markdown", required=True, fix_hint="pip install markdown — 기본 렌더(IR·HTML·DOCX·MD)와 웹북 "
                                                         "본문 변환에 필요(v1.12부터)")
    check_import(r, "fitz", required=False,
                 fix_hint="pip install pymupdf — 사용자 제공 PDF 참고 자료 처리용")
    check_techdoc_core(r)
    check_design_templates(r)
    check_korean_font(r)
    check_body_font(r)
    check_playwright_chromium(r)
    check_pdf_release(r)
    check_vendor_assets(r)
    check_import(r, "docx", required=False,
                 fix_hint="pip install techdoc-plugin[docx] — DOCX 생성 시")
    check_deck(r)
    check_marketplace_location(r)
    output_dir = args.output or default_output_dir()
    if check_output_location(r, output_dir):
        check_output_dir(r, output_dir)

    r.print_summary()
    return 0 if r.fatal == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
