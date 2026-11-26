"""`install_deck_shell` — 사용자 발표 스킬을 플러그인 껍데기로 바꾸고 되돌린다 (v1.12-h6, 결정 E23-1).

사용법:
    python -m scripts.install_deck_shell [--skill-dir DIR] [--apply] [--date YYYY-MM-DD]
    python -m scripts.install_deck_shell [--skill-dir DIR] --restore YYYY-MM-DD [--apply]

- 기본은 **dry-run** — 바꿀 파일·백업 이름만 보인다. `--apply`에서만 쓴다(되돌리기도 같다).
- 스킬 폴더 기본값 `~/.claude/skills/message-deck`. 껍데기 원본은 플러그인 `shell/message-deck/`
  (`SKILL.md` 틀 + 얇은 래퍼 — 코드는 플러그인 한 벌, `scripts/deck_shell.py`).
- 바꿈: 껍데기 파일과 다른 `SKILL.md`·`scripts/<래퍼>.py` → `<파일>.bak_<날짜>`(원래 관례)로 옮긴 뒤 껍데기를 쓴다.
  치움: 껍데기에 없는 옛 `scripts/*.py`(측정기·도형 그리기 등) → 같은 이름 꼴로 백업만(생성기 코드 한 벌).
- 남김: `themes/`·`templates/`·기존 `*.bak_*` 은 손대지 않는다. 원래 SKILL.md에서 **껍데기 틀에 없는 `## ` 절**
  (이 컴퓨터만의 관례·테마 설명·참고 구현)은 `SKILL.local.md`로 옮겨 남긴다 — 틀이 그 파일을 먼저 읽으라고 한다
  (결정: 사적 절은 공개 틀에 넣지 않고 별도 파일로 — 낱말을 코드에 두지 않으려고 절 이름이 아니라 「틀에 없는 절」로 가른다).
  원래 생성기의 기본 테마(`CFG.get("theme", "<이름>")`)는 `local.yaml`의 `default_theme`으로 남긴다.
- 기록: `--apply`는 스킬 폴더에 `.techdoc-shell-<날짜>.json`(옮긴 파일·새로 쓴 파일과 해시)을 남긴다.
  `--restore <날짜>`는 그 기록대로 백업을 제자리로 되돌리고(원래 바이트 그대로) 새로 쓴 파일을 지운다
  (설치 뒤 손댄 파일은 지우지 않고 알린다).
- 막음(종료 1, 아무것도 바꾸지 않음): 같은 날짜 백업이 다른 내용으로 이미 있음 · 같은 날짜 기록이 이미 있음 ·
  래퍼가 부를 플러그인(덱 도구 있는 v1.12 이상)을 찾지 못함 — 껍데기와 같은 찾기
  (`TECHDOC_PLUGIN_DIR` > 설치 목록 installPath). 스킬 폴더 없음은 종료 2.

LLM 0회.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from scripts._cli_utf8 import ensure_utf8_streams

__all__ = ["SHELL_DIR", "carried_sections", "main", "plan_install"]

SHELL_DIR = Path(__file__).resolve().parents[1] / "shell" / "message-deck"
MARKER = "techdoc:message-deck-shell"
LOCAL_MD = "SKILL.local.md"
LOCAL_YAML = "local.yaml"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULT_THEME_RE = re.compile(r"""\.get\(\s*["']theme["']\s*,\s*["']([\w.-]+)["']\s*\)""")


def _manifest(skill: Path, day: str) -> Path:
    return skill / f".techdoc-shell-{day}.json"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _shell_files() -> dict[str, bytes]:
    return {p.relative_to(SHELL_DIR).as_posix(): p.read_bytes() for p in sorted(SHELL_DIR.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


# ── SKILL.md 절 ──

def _sections(md: str) -> list[tuple[str | None, str]]:
    """`## ` 제목으로 나눈 (제목, 글). 코드 울타리 안 줄은 제목으로 보지 않는다. 첫 조각은 제목 None."""
    out: list[tuple[str | None, list[str]]] = [(None, [])]
    fence = False
    for ln in md.splitlines():
        if ln.lstrip().startswith("```"):
            fence = not fence
        if not fence and ln.startswith("## "):
            out.append((ln[3:].strip(), []))
        out[-1][1].append(ln)
    return [(h, "\n".join(lines).rstrip()) for h, lines in out]


def _key(heading: str) -> str:
    return re.sub(r"\s*\(.*\)\s*$", "", heading).strip()


def carried_sections(original: str, template: str) -> list[tuple[str, str]]:
    """원래 SKILL.md에서 껍데기 틀에 없는 `## ` 절(제목 괄호 꼬리는 빼고 비교) — 스킬 쪽에 남길 절."""
    keys = {_key(h) for h, _t in _sections(template) if h}
    return [(h, t) for h, t in _sections(original) if h and _key(h) not in keys]


# ── 계획 ──

@dataclass
class Step:
    action: str  # replace · create · same · retire
    rel: str
    data: bytes | None = None
    backup: str | None = None
    preexisting: bool = False  # 같은 내용의 같은 이름 백업이 이미 있음(그대로 둔다)
    conflict: bool = False  # 같은 이름 백업이 다른 내용으로 있음
    note: str = ""


def _backup_step(skill: Path, action: str, rel: str, day: str, data: bytes | None = None) -> Step:
    backup = f"{rel}.bak_{day}"
    bp = skill / backup
    st = Step(action, rel, data, backup)
    if bp.exists():
        if bp.read_bytes() == (skill / rel).read_bytes():
            st.preexisting = True
        else:
            st.conflict = True
    return st


def plan_install(skill: Path, day: str) -> list[Step]:
    shell = _shell_files()
    steps: list[Step] = []
    for rel, data in shell.items():
        p = skill / rel
        if not p.exists():
            steps.append(Step("create", rel, data))
        elif p.read_bytes() == data:
            steps.append(Step("same", rel))
        else:
            steps.append(_backup_step(skill, "replace", rel, day, data))
    sdir = skill / "scripts"
    for p in sorted(sdir.glob("*.py")) if sdir.is_dir() else []:
        rel = p.relative_to(skill).as_posix()
        if rel not in shell:
            steps.append(_backup_step(skill, "retire", rel, day))
    skill_md = skill / "SKILL.md"
    original = skill_md.read_text(encoding="utf-8") if skill_md.is_file() else ""
    if original and MARKER not in original and not (skill / LOCAL_MD).exists():
        carried = carried_sections(original, shell["SKILL.md"].decode("utf-8"))
        if carried:
            body = "\n\n".join(t for _h, t in carried)
            text = ("# message-deck — 이 컴퓨터만의 관례·테마·참고 구현\n\n"
                    f"> `install_deck_shell`이 {day}에 원래 SKILL.md(백업 `SKILL.md.bak_{day}`)에서 옮겨 온 절 — "
                    "껍데기 틀(SKILL.md)에 없는 절이다. 공개 플러그인으로 가지 않는다. 고칠 때는 여기를 고친다.\n\n"
                    f"{body}\n")
            steps.append(Step("create", LOCAL_MD, text.encode("utf-8"),
                              note=f"원래 SKILL.md에서 옮길 절 {len(carried)}개: "
                                   + " · ".join(h for h, _t in carried)))
    gen = skill / "scripts" / "build_deck.py"
    if not (skill / LOCAL_YAML).exists() and gen.is_file() and gen.read_bytes() != shell.get(
            "scripts/build_deck.py"):
        m = DEFAULT_THEME_RE.search(gen.read_text(encoding="utf-8", errors="replace"))
        if m:
            text = (f"# message-deck 껍데기 — 이 컴퓨터 설정 (install_deck_shell {day}: 원래 생성기의 기본 테마)\n"
                    f"default_theme: {m.group(1)}\n")
            steps.append(Step("create", LOCAL_YAML, text.encode("utf-8"),
                              note=f"default_theme: {m.group(1)}"))
    return steps


_LABEL = {"replace": "바꿈", "create": "새로", "same": "같음", "retire": "치움"}


def _print_plan(steps: list[Step]) -> None:
    for s in steps:
        line = f"  {_LABEL[s.action]}  {s.rel}"
        if s.backup:
            line += f"  ← 백업 {s.backup}" + (" (같은 내용이 이미 있음 — 그대로 둠)" if s.preexisting else "")
            if s.conflict:
                line += "  ✗ 같은 이름 백업이 다른 내용으로 있음"
        if s.note:
            line += f"  ({s.note})"
        print(line)
    print("  둠    themes/ · templates/ · 기존 *.bak_* (손대지 않음)")


def _locator():
    spec = importlib.util.spec_from_file_location("_techdoc_shell_locator", SHELL_DIR / "scripts" / "_techdoc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _install(skill: Path, day: str, apply: bool) -> int:
    steps = plan_install(skill, day)
    todo = [s for s in steps if s.action != "same"]
    print(f"install_deck_shell — 스킬 {skill}" + ("" if apply else " (dry-run — 바꾸지 않음, --apply로 적용)"))
    _print_plan(steps)
    plugin, why = _locator().find_plugin()
    print(f"  플러그인: {plugin} (덱 도구 있음)" if plugin else f"  플러그인: 찾지 못함 — {why}")
    if not apply:
        return 0
    conflicts = [s for s in steps if s.conflict]
    if conflicts:
        print("적용하지 않음: 같은 날짜 백업이 다른 내용으로 있다 — "
              + ", ".join(s.backup or "" for s in conflicts) + " (--date로 다른 날짜를 준다)")
        return 1
    if plugin is None:
        print(f"적용하지 않음: 래퍼가 부를 플러그인을 찾지 못함 — {why}. 덱 도구가 있는 판(v1.12 이상)을 설치하거나 "
              "/techdoc-update로 갱신한 뒤 다시 실행한다(지금 바꾸면 래퍼가 종료 2로 멈춘다)")
        return 1
    if not todo:
        print("바꿀 것 없음 — 이미 껍데기")
        return 0
    man = _manifest(skill, day)
    if man.exists():
        print(f"적용하지 않음: 같은 날짜 기록이 이미 있다 — {man.name} (먼저 --restore {day} 또는 --date)")
        return 1
    moved: list[dict] = []
    created: list[dict] = []
    for s in todo:
        p = skill / s.rel
        if s.backup:
            if s.preexisting:
                p.unlink()
            else:
                os.replace(p, skill / s.backup)
            moved.append({"path": s.rel, "backup": s.backup, "preexisting": s.preexisting})
        if s.data is not None:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(s.data)
            created.append({"path": s.rel, "sha256": _sha(s.data)})
    man.write_text(json.dumps({"tool": "install_deck_shell", "date": day, "moved": moved, "created": created},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"적용함: 옮긴 파일 {len(moved)} · 쓴 파일 {len(created)} · 기록 {man.name} "
          f"(되돌리기: --restore {day} --apply)")
    return 0


def _restore(skill: Path, day: str, apply: bool) -> int:
    man = _manifest(skill, day)
    print(f"install_deck_shell --restore {day} — 스킬 {skill}"
          + ("" if apply else " (dry-run — 바꾸지 않음, --apply로 적용)"))
    if not man.is_file():
        print(f"되돌릴 기록이 없음: {man.name}")
        return 1
    rec = json.loads(man.read_text(encoding="utf-8"))
    moved = {m["path"]: m for m in rec.get("moved", [])}
    missing = [m["backup"] for m in moved.values() if not (skill / m["backup"]).is_file()]
    if missing:
        print("되돌리지 않음: 백업이 없다 — " + ", ".join(missing))
        return 1
    removes: list[Path] = []
    for c in rec.get("created", []):
        if c["path"] in moved:
            continue  # 백업이 제자리로 덮는다
        p = skill / c["path"]
        if not p.exists():
            continue
        if _sha(p.read_bytes()) == c["sha256"]:
            removes.append(p)
            print(f"  지움  {c['path']}")
        else:
            print(f"  둠    {c['path']} (설치 뒤 손댐 — 지우지 않음)")
    for m in moved.values():
        print(f"  되돌림 {m['path']}  ← {m['backup']}" + (" (백업은 남김)" if m["preexisting"] else ""))
    if not apply:
        return 0
    for p in removes:
        p.unlink()
    for m in moved.values():
        src, dst = skill / m["backup"], skill / m["path"]
        if m["preexisting"]:
            shutil.copy2(src, dst)
        else:
            os.replace(src, dst)
    man.unlink()
    print(f"되돌림: 파일 {len(moved)} 제자리 · 지운 파일 {len(removes)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="발표 스킬을 플러그인 껍데기로 바꾸기·되돌리기 (기본 dry-run)")
    ap.add_argument("--skill-dir", default=str(Path.home() / ".claude" / "skills" / "message-deck"))
    ap.add_argument("--apply", action="store_true", help="실제로 바꾼다(없으면 dry-run)")
    ap.add_argument("--restore", metavar="YYYY-MM-DD", help="그 날짜 설치를 되돌린다")
    ap.add_argument("--date", help="백업 접미 날짜(기본 오늘)")
    a = ap.parse_args(argv)
    skill = Path(a.skill_dir)
    if not skill.is_dir():
        print(f"오류: 스킬 폴더가 없음 — {skill}", file=sys.stderr)
        return 2
    day = a.restore or a.date or date.today().isoformat()
    if not DATE_RE.match(day):
        print(f"오류: 날짜는 YYYY-MM-DD — {day!r}", file=sys.stderr)
        return 2
    if a.restore:
        return _restore(skill, day, a.apply)
    return _install(skill, day, a.apply)


if __name__ == "__main__":
    sys.exit(main())
