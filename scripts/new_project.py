"""`/techdoc-new` — 플러그인 규약대로 새 문서 프로젝트 폴더를 만든다 (v1.12.1, 사용자 요청 2026-12-03·결정 E40).

    python -m scripts.new_project <프로젝트 폴더 절대 경로> [--kind tech_report|methodology|…] [--title 제목]
                                  [--dry-run]

만드는 것(이미 있는 폴더·파일은 덮어쓰지 않는다 — 폴더가 있으면 무엇이 있는지 알리고 멈춤):
- `<프로젝트>/CLAUDE.md` — 제목·문서 종류·「프로젝트 고유 사항」 자리 + 끝에 상위 공통 규율 참조 한 줄
  (가장 가까운 상위 폴더의 `CLAUDE.md` 상대 경로, 없으면 줄 생략). 틀 `bundles/core/project/CLAUDE.md.tmpl`
- `<프로젝트>/techdoc.project.yaml` — `kind`·`paths`(qc `find_output_dir`가 바로 찾는 꼴). 틀 `….yaml.tmpl`
- `<프로젝트>/output/plan/기획서.md` — 기획서 틀(`bundles/core/plan/plan_template.md`) 복사, 머리 제목을 채움
  (`/techdoc-plan`이 이어서 채운다)
일일로그·findings는 건드리지 않는다(그 폴더에서 여는 세션의 몫) — 끝 안내만.

문서 종류는 `bundles/kinds/<kind>/kind.yaml`이 있는 것만(설명 `description`을 CLAUDE.md에 싣는다).
경로는 절대 경로만 받는다 — 이 스크립트는 플러그인 폴더에서 돌므로 상대 경로는 플러그인 안으로 풀린다.
플러그인 설치 폴더 안이나 그 아래는 거부(`plugin_output_problem`).

종료 코드: 0 만듦(또는 --dry-run 미리보기) · 1 이미 있음(아무것도 쓰지 않음) · 4 인자·경로 오류(아무것도 쓰지 않음).
LLM 0회.
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from string import Template

import yaml

from techdoc_core.qc.config import PLUGIN_ROOT, plugin_output_problem

PROJECT_TEMPLATES = PLUGIN_ROOT / "bundles" / "core" / "project"
PLAN_TEMPLATE = PLUGIN_ROOT / "bundles" / "core" / "plan" / "plan_template.md"
KINDS_DIR = PLUGIN_ROOT / "bundles" / "kinds"
PLAN_REL = Path("output") / "plan" / "기획서.md"
PARENT_REF = "> 공통 plugin 운영 규율은 `{rel}` 참조 (Claude Code가 native로 자동 로드)."
SHOW_EXISTING = 10


class NewProjectError(ValueError):
    """인자·경로 오류 — 종료 4."""


@dataclass
class Result:
    root: Path
    files: dict[str, str] = field(default_factory=dict)  # 프로젝트 기준 상대 경로 → 내용
    created: bool = False
    existing: list[str] = field(default_factory=list)
    next_lines: list[str] = field(default_factory=list)


def known_kinds() -> list[str]:
    return sorted(p.parent.name for p in KINDS_DIR.glob("*/kind.yaml"))


def kind_description(kind: str) -> str:
    data = yaml.safe_load((KINDS_DIR / kind / "kind.yaml").read_text(encoding="utf-8")) or {}
    return " ".join(str(data.get("description") or kind).split())


def _nearest_up(start: Path, name: str, stop_at: Path | None) -> Path | None:
    """`start`부터 위로 가며 처음 만나는 `name` 파일(`stop_at`에서 멈춤 — 그 폴더도 본다)."""
    stop = stop_at.resolve() if stop_at is not None else None
    for d in (start, *start.parents):
        if (d / name).is_file():
            return d / name
        if stop is not None and d == stop:
            return None
    return None


def _render_plan(title: str) -> str:
    text = PLAN_TEMPLATE.read_bytes().decode("utf-8")
    first, _, rest = text.partition("\n")
    return f"# {title}\n{rest}" if first.startswith("# ") else f"# {title}\n\n{text}"


def plan_files(root: Path, *, title: str, kind: str, stop_at: Path | None = None) -> Result:
    """만들 파일 내용(쓰지 않음). 인자가 틀리면 `NewProjectError`."""
    if not root.is_absolute():
        raise NewProjectError(f"절대 경로가 아님 — {root} (프로젝트 폴더를 절대 경로로 준다: "
                              "이 스크립트는 플러그인 폴더에서 돌아 상대 경로가 플러그인 안으로 풀린다)")
    problem = plugin_output_problem(root)
    if problem:
        raise NewProjectError(problem)
    if '"' in title:  # 끝 안내의 `/techdoc-plan "제목"` 줄이 그대로 칠 수 있는 줄이 아니게 된다(리뷰 Minor 3)
        raise NewProjectError(f"제목에 큰따옴표(\")가 있음 — {title} (「」나 작은따옴표로 바꿔 다시 준다)")
    kinds = known_kinds()
    if kind not in kinds:
        raise NewProjectError(f"모르는 문서 종류 {kind!r} — 플러그인 문서 종류: {', '.join(kinds)}")
    root = root.resolve()
    parent_claude = _nearest_up(root.parent, "CLAUDE.md", stop_at)
    ref = ""
    if parent_claude is not None:
        rel = Path(os.path.relpath(parent_claude, root)).as_posix()
        ref = "\n" + PARENT_REF.format(rel=rel) + "\n"
    claude = Template((PROJECT_TEMPLATES / "CLAUDE.md.tmpl").read_text(encoding="utf-8")).substitute(
        title=title, kind=kind, kind_desc=kind_description(kind), parent_ref=ref)
    conf = Template((PROJECT_TEMPLATES / "techdoc.project.yaml.tmpl").read_text(encoding="utf-8")).substitute(
        kind=kind)
    res = Result(root, {"CLAUDE.md": claude.rstrip("\n") + "\n", "techdoc.project.yaml": conf,
                        PLAN_REL.as_posix(): _render_plan(title)})
    out = root / "output"
    res.next_lines = [
        f"다음: 이 폴더({root})에서 새 Claude Code 세션을 열고 기획부터 —",
        f'  /techdoc-plan "{title}" -o "{out}"',
        "  (기획서 승인은 사용자가 /techdoc-plan-approve를 직접 입력한다. 일일로그·findings 기록은 그 세션에서)",
    ]
    findings = _nearest_up(root.parent, "plugin_findings.md", stop_at)
    if findings is not None:
        res.next_lines.append(f"플러그인 피드백은 {findings.resolve()}에 카드로 남긴다.")
    return res


def make_project(root: Path, *, title: str, kind: str = "tech_report", dry_run: bool = False,
                 stop_at: Path | None = None) -> Result:
    """새 프로젝트 폴더를 만든다. 폴더가 이미 있으면 아무것도 쓰지 않고 `existing`에 담아 돌려준다."""
    root = Path(root)
    res = plan_files(root, title=title, kind=kind, stop_at=stop_at)
    if res.root.is_file():
        res.existing = ["(같은 이름의 파일이 있음)"]
        return res
    if res.root.exists():
        entries = sorted(p.relative_to(res.root).as_posix() for p in res.root.rglob("*"))
        res.existing = entries or ["(빈 폴더)"]
        return res
    if dry_run:
        return res
    for rel, text in res.files.items():
        path = res.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as f:  # 덮어쓰지 않는다
            f.write(text)
    res.created = True
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="new_project", description="플러그인 규약대로 새 문서 프로젝트 만들기")
    ap.add_argument("project", help="새 프로젝트 폴더(절대 경로)")
    ap.add_argument("--kind", default="tech_report", help="문서 종류(bundles/kinds — 기본 tech_report)")
    ap.add_argument("--title", help="문서 제목(기본: 폴더 이름)")
    ap.add_argument("--dry-run", action="store_true", help="만들 파일만 보이고 쓰지 않는다")
    args = ap.parse_args(argv)
    root = Path(args.project)
    title = (args.title or root.name).strip() or root.name
    try:
        res = make_project(root, title=title, kind=args.kind, dry_run=args.dry_run)
    except NewProjectError as e:
        print(f"[거부] {e} — 아무것도 쓰지 않음 (종료 4)", file=sys.stderr)
        return 4
    if res.root.is_file():
        print(f"[멈춤] 같은 이름의 파일이 있음 — {res.root}. 아무것도 쓰지 않음(다른 이름을 준다)", file=sys.stderr)
        return 1
    if res.existing:
        shown = res.existing[:SHOW_EXISTING]
        more = f" 외 {len(res.existing) - SHOW_EXISTING}개" if len(res.existing) > SHOW_EXISTING else ""
        print(f"[멈춤] 폴더가 이미 있음 — {res.root}: {', '.join(shown)}{more}. 아무것도 쓰지 않음 "
              "(다른 이름을 주거나, 이 폴더에서 바로 /techdoc-plan을 쓴다)", file=sys.stderr)
        return 1
    head = "만들 파일(--dry-run — 쓰지 않음)" if args.dry_run else "새 프로젝트를 만듦"
    print(f"{head}: {res.root}")
    for rel in res.files:
        print(f"  {rel}")
    print(f"문서 종류: {args.kind} · 제목: {title}")
    for line in res.next_lines:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
