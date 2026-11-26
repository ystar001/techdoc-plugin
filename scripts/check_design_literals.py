"""디자인 값 리터럴 lint — 렌더러는 디자인 값을 토큰에서만 읽는다 (v1.12-a3, F92).

검사 꼴:
  · 색: `#[0-9a-fA-F]{3,8}`·`rgb(`·`rgba(`         (파이썬 파일은 문자열 안만)
  · 길이: `<수>px`·`<수>pt`·`<수>mm`                 (파이썬 파일은 문자열 안만 — CSS 글)
  · python-docx: `Pt(<수>`·`RGBColor(`               (파이썬 코드)
허용:
  · 토큰 정본 `bundles/**/tokens*.yaml`·테마 `themes/`·테스트(`tests/`, `test_*.py`)
  · 줄에 `design-literal-ok: <이유>` (파이썬 주석 또는 CSS 주석) — 이유가 비면 허용 안 함
  · 레이아웃 구조값(`0`·`100%`·`1fr`·`rem`·`vw`)은 검사 대상이 아니다

사용:
    python -m scripts.check_design_literals [경로 ...]   # 없으면 techdoc_core/renderers/ 전체
발행 앞단 점검(`build_release` preflight)도 이 검사를 돌려 hit가 있으면 발행하지 않는다.
종료 코드: 0 = 리터럴 없음, 1 = 있음. LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
RENDERERS_DIR = "techdoc_core/renderers"
# 토큰화를 처음 맞춘 다섯 파일 (v1.12-a3). 기본 검사 대상은 이것을 포함한 렌더러 폴더 전체다.
DEFAULT_TARGETS: tuple[str, ...] = (
    "techdoc_core/renderers/webbook.py",
    "techdoc_core/renderers/webbook_cover.py",
    "techdoc_core/renderers/html_renderer.py",
    "techdoc_core/renderers/docx_export.py",
    "techdoc_core/renderers/pdf_export.py",
)
# 렌더러 폴더 밖이거나 파이썬이 아닌 렌더 파일 — 웹 덱 렌더러와 그 자산(v1.12-h3). 값은 토큰 변수만.
EXTRA_TARGETS: tuple[str, ...] = (
    "techdoc_core/deck/html_deck.py",
    "techdoc_core/renderers/assets/deck.css",
    "techdoc_core/renderers/assets/deck.js",
)


def default_targets(root: Path = PLUGIN_ROOT) -> list[Path]:
    """기본 검사 대상 — `techdoc_core/renderers/` 아래 파이썬 파일 전체 + `EXTRA_TARGETS`(이름순, 결정론)."""
    extra = [root / p for p in EXTRA_TARGETS if (root / p).is_file()]
    return sorted([*(root / RENDERERS_DIR).glob("*.py"), *extra])

_STR_PATTERNS = (
    re.compile(r"#[0-9a-fA-F]{3,8}\b"),
    re.compile(r"\brgba?\("),
    re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:px|pt|mm)\b"),
)
_ALLOW = re.compile(r"design-literal-ok:\s*\S")


@dataclass(frozen=True)
class Hit:
    file: str
    line: int
    literal: str


def _allowed_path(path: Path) -> bool:
    parts = path.as_posix().split("/")
    name = parts[-1]
    if "tests" in parts or name.startswith("test_"):
        return True
    if "themes" in parts:
        return True
    return "bundles" in parts and name.startswith("tokens") and name.endswith((".yaml", ".yml"))


def _scan_text(file: str, text: str, first_line: int, lines: list[str]) -> list[Hit]:
    hits = []
    for pat in _STR_PATTERNS:
        for m in pat.finditer(text):
            line = first_line + text.count("\n", 0, m.start())
            if _ALLOW.search(lines[line - 1] if 0 < line <= len(lines) else ""):
                continue
            hits.append(Hit(file, line, m.group(0).lstrip("-")))
    return hits


def _scan_python(file: str, src: str) -> list[Hit]:
    lines = src.splitlines()
    hits: list[Hit] = []
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    for i, tok in enumerate(toks):
        if tok.type == tokenize.STRING:
            hits += _scan_text(file, tok.string, tok.start[0], lines)
        elif tok.type == tokenize.NAME and tok.string in ("Pt", "RGBColor"):
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            if nxt is None or nxt.string != "(":
                continue
            if tok.string == "Pt":
                arg = toks[i + 2] if i + 2 < len(toks) else None
                if arg is None or arg.type != tokenize.NUMBER:
                    continue
                literal = f"Pt({arg.string[0]}"
            else:
                literal = "RGBColor("
            if not _ALLOW.search(lines[tok.start[0] - 1]):
                hits.append(Hit(file, tok.start[0], literal))
    return hits


def scan(paths) -> list[Hit]:
    """경로들 → 디자인 값 리터럴 목록(파일·줄·글). 허용 경로는 건너뛴다."""
    hits: list[Hit] = []
    for p in paths:
        path = Path(p)
        if _allowed_path(path):
            continue
        src = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            hits += _scan_python(str(path), src)
        else:
            hits += _scan_text(str(path), src, 1, src.splitlines())
    return sorted(set(hits), key=lambda h: (h.file, h.line, h.literal))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="렌더러 디자인 값 리터럴 lint (F92)")
    ap.add_argument("paths", nargs="*", help="검사할 파일 (없으면 techdoc_core/renderers/ 전체)")
    args = ap.parse_args(argv)
    paths = args.paths or default_targets()
    hits = scan(paths)
    for h in hits:
        print(f"{h.file}:{h.line}: {h.literal}")
    if hits:
        print(f"디자인 값 리터럴 {len(hits)}건 — 토큰(bundles/core/tokens*.yaml)으로 옮기거나 "
              f"`design-literal-ok: <이유>`를 다세요")
        return 1
    print("OK: 디자인 값 리터럴 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
