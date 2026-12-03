"""환경 진단 — 설치 직후 첫 실행 권장.

검증 항목:
  - Python 버전 (>=3.10)
  - 필수 의존성 (pydantic, rapidfuzz, matplotlib, jinja2, rich)
  - 한글 폰트 가용성 (matplotlib)
  - 본문·그림 글꼴(토큰 font.body 첫 글꼴) 설치 — 없으면 대체 글꼴 이름과 함께 경고 (F91)
  - 선택 의존성 (playwright, python-docx) — 없으면 PDF/DOCX 비활성
  - techdoc_core 디자인 템플릿 5종 존재
  - 공통 CSS (_shared) 존재
  - 발표자료(덱): python-pptx·Pillow·덱 글꼴, PowerPoint는 선택 (v1.12-h5 — 21번째 항목, 없으면 경고)

사용법:
    python -m scripts.doctor
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path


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
            detail = c["detail"][:30] if c["detail"] else ""
            print(f"{c['name']:<35}{mark:<10}{detail}")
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


def check_body_font(r: DoctorResult, available: set[str] | None = None) -> None:
    """본문·그림 글꼴(토큰 `font.body` 첫 글꼴)이 설치돼 있는가 (v1.12-d3, F91).

    그림 글자도 본문 글꼴 토큰으로 찍는다 — 첫 글꼴이 없으면 브라우저가 목록의 다음 글꼴로 바꿔 찍으므로
    실제로 쓰일 글꼴 이름을 알리고 경고한다(실패 아님).
    """
    try:
        from techdoc_core.design.tokens import load_tokens

        families = [f for f in load_tokens().get("font.body")
                    if f not in ("sans-serif", "serif", "monospace")]
    except Exception as e:  # 토큰을 못 읽으면 다른 점검이 잡는다
        r.add("body font (token)", "WARN", detail=f"토큰을 읽지 못함 — {str(e)[:40]}")
        return
    if available is None:
        try:
            import matplotlib
            matplotlib.use("Agg")
            from matplotlib import font_manager
            available = {f.name for f in font_manager.fontManager.ttflist}
        except ImportError:
            r.add("body font (token)", "WARN", detail="matplotlib 없음 — 글꼴 설치 여부를 못 잼")
            return
    if not families or families[0] in available:
        r.add("body font (token)", "OK", detail=families[0] if families else "-")
        return
    used = next((f for f in families[1:] if f in available), "시스템 기본 글꼴")
    r.add("body font (token)", "WARN",
          detail=f"{families[0]} 미설치 — 본문·그림이 {used}(으)로 대체되어 찍힘",
          fix=f"{families[0]} 글꼴 설치(PDF·웹북 본문·그림 글꼴, 토큰 font.body 첫 글꼴)")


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
    output_dir = args.output or default_output_dir()
    if check_output_location(r, output_dir):
        check_output_dir(r, output_dir)

    r.print_summary()
    return 0 if r.fatal == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
