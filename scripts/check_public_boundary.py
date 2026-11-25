"""공개 경계 검사 — public 미러(techdoc-plugin/)에 비공개 낱말이 새지 않게 (v1.11-a, E12).

낱말 목록(편 이름·기관 이름 등)은 private 쪽 파일에 두고 경로로 받는다. 지금 이미 있는
검출은 baseline 파일로 묶어 두고 새 검출만 막는다. 낱말 목록이 없으면 검사를 못 한 것이므로
종료 코드 2(조용한 통과 금지). subtree push 전에 돌린다.

사용법:
    python -m scripts.check_public_boundary --words ../.boundary_words.txt \
        [--root .] [--baseline ../.boundary_baseline.txt] [--write-baseline]
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import sys
from pathlib import Path

TEXT_SUFFIXES = {".py", ".md", ".yaml", ".yml", ".json", ".css", ".js", ".html", ".txt", ".toml"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", "dist", "node_modules"}
# 동봉한 제3자 라이브러리(받은 바이트 그대로) — 우리가 쓴 글이 아니고 고칠 수도 없다. 압축된 코드 속
# 우연한 글자 조각(괄호 친 짧은 영숫자 등)이 낱말에 걸리므로, 커밋된 무결성 목록(MANIFEST.sha256)의
# 경로·sha256이 **둘 다 맞는** 파일만 건너뛴다. 목록 밖·해시 다름·목록에만 있음은 검출(v1.12-b6 리뷰 1차).
VENDOR_DIR = "techdoc_core/renderers/assets/vendor"
VENDOR_MANIFEST = "MANIFEST.sha256"
# 우리가 쓴 글이라 목록 없이 늘 검사하는 파일
_VENDOR_OWN = {VENDOR_MANIFEST, "README.md"}
VENDOR_TAG = "[동봉본]"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vendor_integrity(root: Path) -> tuple[set[str], list[str]]:
    """동봉본을 무결성 목록과 대조 → (건너뛸 root 기준 경로, 문제 목록). 동봉 폴더가 없으면 둘 다 빈 것."""
    vdir = Path(root) / VENDOR_DIR
    if not vdir.is_dir():
        return set(), []
    listed: dict[str, str] = {}
    problems: list[str] = []
    mf = vdir / VENDOR_MANIFEST
    if mf.is_file():
        for ln in mf.read_text(encoding="utf-8").splitlines():
            parts = ln.strip().split(None, 1)
            if len(parts) == 2:
                listed[parts[1].strip().lstrip("*")] = parts[0].lower()
    files = sorted((p for p in vdir.rglob("*") if p.is_file()),
                   key=lambda p: p.relative_to(vdir).as_posix())
    verified: set[str] = set()
    for p in files:
        rel_v = p.relative_to(vdir).as_posix()
        rel = f"{VENDOR_DIR}/{rel_v}"
        if rel_v in _VENDOR_OWN or any(part in SKIP_DIRS for part in p.relative_to(vdir).parts):
            continue
        if rel_v not in listed:
            problems.append(f"{rel}: {VENDOR_TAG} 무결성 목록({VENDOR_MANIFEST})에 없는 파일")
        elif _sha256(p) != listed[rel_v]:
            problems.append(f"{rel}: {VENDOR_TAG} 해시가 무결성 목록과 다름 — 받은 바이트가 바뀜")
        else:
            verified.add(rel)
    on_disk = {p.relative_to(vdir).as_posix() for p in files}
    problems += [f"{VENDOR_DIR}/{r}: {VENDOR_TAG} 무결성 목록에만 있고 파일이 없음"
                 for r in sorted(set(listed) - on_disk)]
    return verified, problems


def hit_key(rel: str, word: str, line: str) -> str:
    """baseline 키 — 줄 번호가 아니라 줄 내용으로(문서에 줄이 끼어도 그대로 맞게)."""
    return f"{rel}: {word}: {line.strip()[:80]}"


def scan(root: Path, words: list[str], baseline: set[str]) -> list[tuple[str, int]]:
    """root 아래 텍스트 파일에서 낱말이 든 줄 → [(키, 줄 번호)] (baseline 키 제외).

    동봉본 무결성 문제(`VENDOR_TAG`)도 (키, 0)으로 함께 낸다 — 목록과 맞는 동봉 파일만 건너뛴다.
    """
    verified, problems = vendor_integrity(root)
    hits: list[tuple[str, int]] = [(k, 0) for k in problems if k not in baseline]
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        rel = p.relative_to(root).as_posix()
        if rel in verified:
            continue
        for i, line in enumerate(lines, 1):
            for w in words:
                key = hit_key(rel, w, line)
                if w in line and key not in baseline:
                    hits.append((key, i))
    return hits


def _read_lines(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="공개 레포 비공개 낱말 검사")
    ap.add_argument("--root", default=".")
    ap.add_argument("--words", required=True)
    ap.add_argument("--baseline")
    ap.add_argument("--write-baseline", action="store_true")
    args = ap.parse_args()

    words_path = Path(args.words)
    if not words_path.is_file():
        print(f"낱말 목록 없음 — 검사 못 함: {words_path}", file=sys.stderr)
        return 2
    words = _read_lines(words_path)
    base_path = Path(args.baseline) if args.baseline else None
    baseline = set(_read_lines(base_path)) if base_path and base_path.is_file() else set()
    hits = scan(Path(args.root), words, baseline)
    if args.write_baseline and base_path:
        keys = baseline | {k for k, _ in hits}
        base_path.write_text("\n".join(sorted(keys)) + "\n", encoding="utf-8")
        print(f"baseline 기록: {len(hits)}건 추가 → {base_path}")
        return 0
    for key, line_no in hits:
        print(f"[BOUNDARY] {key}  (줄 {line_no})")
    print(f"새 검출 {len(hits)}건 (baseline {len(baseline)}건 제외)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
