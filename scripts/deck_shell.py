"""`deck_shell` — 발표 스킬 껍데기의 진입점: 래퍼가 원래 인자 그대로 넘긴 것을 플러그인 덱 도구로 (v1.12-h6, 결정 E23-1).

사용자 전역 발표 스킬(`shell/message-deck/`을 `install_deck_shell`로 설치)의 래퍼 `scripts/<도구>.py`는 생성기
코드를 갖지 않고 `run(<도구>, <인자 그대로>, skill_dir=<스킬 폴더>)`를 부른다 — 코드는 플러그인 한 벌.

| 도구 | 원래 인자 | 플러그인 |
|---|---|---|
| `build_deck` | `[--config deck.yaml] [spec …] [--out] [--date] [--word-wrap on/off]` | `scripts.deck_build.main` |
| `numcheck` | `--config deck.yaml <spec> [원고키 …]` | `techdoc_core.deck.checks.check_numbers`(qc V96과 같은 대조) |
| `render_check` | `<deck.pptx> [--png] [--limit 6.9]` | `scripts.deck_render_check.main` |
| `contact_sheet` | `<png폴더> [장수=12]` | `scripts.deck_render_check.contact_sheet` |
| `setup_check` | `[테마 이름]` | 패키지·덱 글꼴(`measure.resolve_fonts`)·PowerPoint |
| `svg2shapes` | `[--hybrid] a.svg …` | `techdoc_core.deck.shapes.svg_to_shapes` |

스킬 테마: 설정 `theme:`이 스킬 `themes/<이름>.yaml`이면(없으면 스킬 `local.yaml`의 `default_theme` — 원래 생성기의
기본값) `--theme light --theme-file <그 파일>`을 붙인다. 플러그인 테마 이름·테마 파일 경로·직접 준 `--theme-file`은
그대로 둔다. 테마 파일은 스킬에 남는다(사용자 것 — 플러그인으로 옮기지 않음).

`build_deck`은 `deck_build.main(…, shell=True)` — 외부 deck.yaml → PPTX 변환만(`--doc`·`--draft`·web은 종료 4)이고
기획·콘티 게이트 밖(결정 대기 D-4: 스킬로 만든 덱 폴더의 옛 `storyboard_*.md`는 승인 도장 없는 메모). TechDoc 덱
폴더(`deck_build.is_techdoc_deck_dir`)면 껍데기로 불러도 관문을 거친다.

종료 코드는 각 도구의 것, 모르는 도구는 2. LLM 0회.
"""
from __future__ import annotations

import argparse
import glob
import importlib
import sys
import warnings
from collections.abc import Callable
from pathlib import Path

import yaml

from scripts._cli_utf8 import ensure_utf8_streams

__all__ = ["TOOLS", "build_deck_args", "default_theme", "run"]

LOCAL_FILE = "local.yaml"  # 스킬 쪽 설정 — default_theme
THEMES_DIR = "themes"


def default_theme(skill_dir: Path | None) -> str | None:
    """스킬 `local.yaml`의 `default_theme`(없으면 None)."""
    if skill_dir is None:
        return None
    p = skill_dir / LOCAL_FILE
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return None
    v = data.get("default_theme") if isinstance(data, dict) else None
    return str(v) if v else None


def _skill_theme(name: str | None, skill_dir: Path | None) -> Path | None:
    if not name or skill_dir is None or name.endswith((".yaml", ".yml")):
        return None
    p = skill_dir / THEMES_DIR / f"{name}.yaml"
    return p if p.is_file() else None


def _opt(argv: list[str], name: str) -> str | None:
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def build_deck_args(argv: list[str], skill_dir: Path | None) -> list[str]:
    """원래 생성기 인자 → 플러그인 `deck_build` 인자. 스킬 테마 이름이면 테마 파일을 붙인다(그 밖은 그대로)."""
    if any(a in ("--theme", "--theme-file") or a.startswith(("--theme=", "--theme-file=")) for a in argv):
        return list(argv)
    cfg = Path(_opt(argv, "--config") or "deck.yaml")
    try:
        raw = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return list(argv)  # 설정 오류는 deck_build가 알린다
    theme = raw.get("theme") if isinstance(raw, dict) else None
    path = _skill_theme(str(theme) if theme else default_theme(skill_dir), skill_dir)
    if path is None:
        return list(argv)
    return [*argv, "--theme", "light", "--theme-file", str(path)]


def _tokens(theme: str | None, skill_dir: Path | None):
    from techdoc_core.deck.spec import load_legacy_theme
    from techdoc_core.design.tokens import TokenLayerError, load_tokens

    p = _skill_theme(theme, skill_dir)
    if p is None and theme and theme.endswith((".yaml", ".yml")) and Path(theme).is_file():
        p = Path(theme)
    if p is not None:
        return load_legacy_theme(p)
    try:
        return load_tokens(media="deck", theme=theme or None)
    except TokenLayerError:
        return load_tokens(media="deck")


# ── 도구 ──

def _build_deck(argv: list[str], skill_dir: Path | None) -> int:
    from scripts.deck_build import main

    return main(build_deck_args(argv, skill_dir), shell=True)


def _numcheck(argv: list[str], skill_dir: Path | None) -> int:
    """원래 numcheck 그대로 — 설정 sources(키 고르기)의 원고를 이어 붙여 장마다 없는 숫자를 보인다."""
    from techdoc_core.deck.checks import check_numbers
    from techdoc_core.deck.ir import build_deck_ir
    from techdoc_core.deck.spec import USER_TYPE_ANY, DeckSpecError, load_deck_config, load_spec

    ap = argparse.ArgumentParser(prog="numcheck.py", description="설계 파일 숫자 ↔ 원고 대조")
    ap.add_argument("spec")
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--config", default="deck.yaml")
    a = ap.parse_args(argv)
    cfgp = Path(a.config)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            config = load_deck_config(cfgp)
            # 사용자 장 유형(slide_types)은 모듈을 실행하지 않고 원본 필드 그대로 대조(원래 numcheck와 같음)
            slides = build_deck_ir(config, load_spec(a.spec, USER_TYPE_ANY if config.slide_types else None)).slides
    except (DeckSpecError, OSError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 4
    md = ""
    for key, pats in config.sources.items():
        if a.keys and str(key) not in a.keys:
            continue
        for g in pats:
            for f in sorted(glob.glob(str(cfgp.parent / g), recursive=True)):
                md += Path(f).read_text(encoding="utf-8")
    misses = check_numbers(slides, md, config.numcheck_skip_types)
    for m in misses:
        print(f"[{m.slide_id}] 원고에 없는 숫자: {', '.join(m.numbers)}")
    print(f"슬라이드 {len(slides)}장 중 확인 필요 {len(misses)}장")
    return 0


def _render_check(argv: list[str], skill_dir: Path | None) -> int:
    from scripts.deck_render_check import main

    return main(argv)


def _contact_sheet(argv: list[str], skill_dir: Path | None) -> int:
    from scripts.deck_render_check import contact_sheet

    if not argv:
        print("사용법: contact_sheet.py <png폴더> [장수=12]", file=sys.stderr)
        return 2
    for p in contact_sheet(argv[0], int(argv[1]) if len(argv) > 1 else 12):
        print(p)
    return 0


def _setup_check(argv: list[str], skill_dir: Path | None) -> int:
    from techdoc_core.deck.measure import FontMissingError, resolve_fonts

    ok = True
    for mod, pip in [("pptx", "python-pptx"), ("yaml", "PyYAML"), ("PIL", "Pillow"),
                     ("win32com.client", "pywin32")]:
        try:
            importlib.import_module(mod)
            print(f"  ✔ {pip}")
        except Exception:
            ok = False
            print(f"  ✗ {pip} — pip install {pip}")
    theme = argv[0] if argv else default_theme(skill_dir)
    try:
        fonts = resolve_fonts(_tokens(theme, skill_dir))
        print(f"  ✔ 글꼴 {fonts.family} ({Path(fonts.regular).name}, {Path(fonts.bold).name})")
    except FontMissingError as e:
        ok = False
        print(f"  ✗ 글꼴 — {e}")
    try:
        import win32com.client as w

        w.Dispatch("PowerPoint.Application")
        print("  ✔ PowerPoint (렌더 점검 가능)")
    except Exception:
        print("  △ PowerPoint 없음 — 생성은 되지만 render_check.py는 쓸 수 없다")
    print("준비 완료" if ok else "빠진 항목을 설치한다")
    return 0


def _svg2shapes(argv: list[str], skill_dir: Path | None) -> int:
    from techdoc_core.deck.measure import FontMissingError, resolve_fonts
    from techdoc_core.deck.shapes import svg_to_shapes

    hybrid = "--hybrid" in argv
    try:
        fonts = resolve_fonts(_tokens(default_theme(skill_dir), skill_dir))
    except FontMissingError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 6
    for f in [a for a in argv if not a.startswith("--")]:
        _out, n, nt = svg_to_shapes(f, fonts, hybrid)
        print(f"{'혼합' if hybrid else '도형'}  {Path(f).name}: 동작 {n}개(글자 {nt})")
    return 0


TOOLS: dict[str, Callable[[list[str], Path | None], int]] = {
    "build_deck": _build_deck, "numcheck": _numcheck, "render_check": _render_check,
    "contact_sheet": _contact_sheet, "setup_check": _setup_check, "svg2shapes": _svg2shapes,
}


def run(tool: str, argv: list[str], *, skill_dir: str | Path | None = None) -> int:
    """래퍼 진입점 — `tool`을 원래 인자 `argv` 그대로 부른다. 모르는 도구는 2."""
    ensure_utf8_streams()
    fn = TOOLS.get(tool)
    if fn is None:
        print(f"오류: 모르는 도구 {tool!r} — {', '.join(TOOLS)}", file=sys.stderr)
        return 2
    return fn(list(argv), Path(skill_dir) if skill_dir else None)
