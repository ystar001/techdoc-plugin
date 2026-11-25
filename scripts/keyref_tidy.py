"""KeyRef 정리 — 긴 발췌를 본문 `## 발췌` 절로 옮긴다, 자르지 않는다 (v1.12-f10, F106).

frontmatter `excerpt`가 2,000자(`LONG_EXCERPT_CHARS`)를 넘는 KeyRef는 발췌를 본문 맨 앞 `## 발췌` 절로
**글자 그대로** 옮기고 frontmatter `excerpt`는 빈 문자열로 둔다(스키마 그대로). 읽는 쪽(`build_reflist` →
참고문헌 쪽·`dedupe_keyref` 병합·wiki)은 `keyref_excerpt`로 같은 전문을 본다.

- 기본은 dry-run — 옮길 후보만 보고하고 파일을 바꾸지 않는다. `--apply`로 옮긴다.
- 원본은 `<KeyRef의 부모>/KeyRef_backup_tidy/`에 둔다(이미 있으면 덮지 않음 — 처음 원본을 지킨다).
- 옮긴 파일마다 stderr에 `[NORM]` 한 줄.
- 멱등 — 두 번째 실행은 아무것도 바꾸지 않는다.
- 본문에 이미 `## 발췌` 절이 있거나 frontmatter를 그대로 다시 쓸 수 없으면 건드리지 않고 보고.

사용법:
    python -m scripts.keyref_tidy ./output/KeyRef            # 후보 보고(dry-run)
    python -m scripts.keyref_tidy ./output/KeyRef --apply    # 옮김

종료 코드: 0 · 1 입력 없음 · 3 옮기지 못한 파일 있음(본문 절 겹침·frontmatter·UTF-8로 읽지 못함 — 그 파일만 보류하고 나머지는 계속). LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from scripts._cli_utf8 import ensure_utf8_streams
from techdoc_core.keyref_normalize import (
    EXCERPT_HEADING,
    LONG_EXCERPT_CHARS,
    plan_excerpt_move,
    split_keyref,
)

BACKUP_DIR = "KeyRef_backup_tidy"
_HELD = {"has_section": f"본문에 이미 「{EXCERPT_HEADING}」 절이 있음 — 두 곳의 발췌를 사람이 맞춰야 함",
         "unsafe": "frontmatter를 그대로 다시 쓸 수 없음 — 손으로 옮길 것"}


def tidy(keyref_dir: Path, apply: bool = False) -> dict:
    """KeyRef 폴더 → 보고 {"candidates", "moved", "held": {파일: 까닭}}. apply면 옮기고 백업."""
    report: dict = {"candidates": [], "moved": [], "held": {}, "bom": []}
    backup = keyref_dir.parent / BACKUP_DIR
    for path in sorted(keyref_dir.glob("*.md")):
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            # 파일 하나의 인코딩 때문에 실행 전체가 멈추지 않는다 — 보류하고 다음 파일로(리뷰 1차)
            report["held"][path.name] = (f"UTF-8로 읽지 못함({e.reason}, {e.start}바이트) — "
                                         "UTF-8로 저장한 뒤 다시 실행")
            continue
        if text.startswith("﻿"):
            report["bom"].append(path.name)  # BOM은 그대로 지켜 쓴다 — 알리기만
        new, status = plan_excerpt_move(text)
        if status in _HELD:
            report["held"][path.name] = _HELD[status]
            continue
        if status != "moved":
            continue
        fm, _body = split_keyref(text)
        report["candidates"].append((path.name, len((fm or {}).get("excerpt") or "")))
        if not apply:
            continue
        backup.mkdir(exist_ok=True)
        if not (backup / path.name).exists():
            shutil.copy2(path, backup / path.name)
        path.write_bytes(new.encode("utf-8"))
        report["moved"].append(path.name)
    return report


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="긴 KeyRef 발췌를 본문 「## 발췌」 절로 (자르지 않음)")
    ap.add_argument("keyref", help="KeyRef 폴더")
    ap.add_argument("--apply", action="store_true", help="옮긴다(기본은 dry-run — 보고만)")
    args = ap.parse_args(argv)
    kr = Path(args.keyref)
    if not kr.is_dir():
        print(f"[ERR] KeyRef 폴더 없음: {kr}", file=sys.stderr)
        return 1
    rep = tidy(kr, apply=args.apply)
    mode = "적용" if args.apply else "dry-run — 파일을 바꾸지 않음, --apply로 옮김"
    print(f"keyref_tidy ({mode}) — 발췌 {LONG_EXCERPT_CHARS:,}자 초과 옮길 후보 "
          f"{len(rep['candidates'])}건")
    for name, n in rep["candidates"]:
        print(f"  {name}: excerpt {n:,}자")
    for name in rep["moved"]:
        n = dict(rep["candidates"])[name]
        print(f"  [NORM] {name}: excerpt {n:,}자 → 본문 「{EXCERPT_HEADING}」 절로 옮김(글자 그대로)",
              file=sys.stderr)
    if args.apply:
        print(f"  옮긴 파일 {len(rep['moved'])}건"
              + (f" · 원본 {kr.parent / BACKUP_DIR}" if rep["moved"] else ""))
    for name in rep["bom"]:
        print(f"  [NOTE] {name}: UTF-8 BOM 파일 — BOM을 떼고 읽고 쓸 때 그대로 둠")
    for name, why in rep["held"].items():
        print(f"  [WARN] {name}: {why}", file=sys.stderr)
    return 3 if rep["held"] else 0


if __name__ == "__main__":
    sys.exit(main())
