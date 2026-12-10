"""KeyRef/*.md → reference_list.json (카테고리 분류·비율 계산).

researcher subagent가 KeyRef/001_출처.md 형태로 저장한 YAML frontmatter를
수집하여 reference_list.json 생성. schema 검증은 pydantic KeyRefSchema 사용.

사용법:
    python -m scripts.build_reflist --keyref ./output/KeyRef/ -o ./output/
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml
from pydantic import ValidationError

from techdoc_core.constants import get_ref_targets
from techdoc_core.keyref_normalize import (
    LONG_EXCERPT_CHARS,
    body_excerpt,
    normalize_keyref,
    split_keyref,
)
from techdoc_core.schemas import KEYREF_K9_FIELDS, KeyRefSchema, format_error


def extract_frontmatter(md_path: Path) -> dict | None:
    """마크다운 파일에서 YAML frontmatter 추출. UTF-8 BOM은 떼고 읽고(F106 리뷰), UTF-8이 아니면 None."""
    try:
        text = md_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return None
    m = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return None
    try:
        return yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None


def validate_ref(data: dict, md_path: Path) -> KeyRefSchema | None:
    """KeyRef 스키마 검증. 실패 시 None 반환 + 경고."""
    try:
        return KeyRefSchema(**data)
    except ValidationError as e:
        print(f"  [WARN] {md_path.name}: schema validation failed — {e.error_count()} errors",
              file=sys.stderr)
        return None


def dump_ref(ref: KeyRefSchema) -> dict:
    """reference_list.json 한 항목 — k9 선택 칸(확인 수준·위치·자료 종류·기준 시점)은 KeyRef에 적힌 것만 싣는다.

    칸이 없는 옛 KeyRef의 결과가 고치기 전과 같게(전역 제약 Review Focus 4) — 읽는 쪽은 없으면 기본값으로 본다."""
    out = ref.model_dump(mode="json")
    for key in KEYREF_K9_FIELDS:
        if key not in ref.model_fields_set:
            out.pop(key, None)
    return out


def detect_english(ref: KeyRefSchema) -> bool:
    """영문 레퍼런스 판별 (제목·저자·URL 기반)."""
    sample = f"{ref.title} {' '.join(ref.authors)}"
    ascii_ratio = sum(1 for c in sample if c.isascii()) / max(1, len(sample))
    return ascii_ratio > 0.7


def is_international_org(ref: KeyRefSchema) -> bool:
    """국제기구 자료 여부."""
    intl_orgs = ("FAO", "OECD", "World Bank", "WHO", "UNESCO", "IMF", "EU Commission",
                 "UN ", "IPCC", "ILO", "ITU")
    haystack = f"{ref.source} {ref.institution} {ref.venue}".upper()
    return any(org.upper() in haystack for org in intl_orgs)


def is_academic(ref: KeyRefSchema) -> bool:
    """학술 자료 여부 (카테고리 + venue)."""
    if ref.category == "학술":
        return True
    academic_venues = ("IEEE", "ACM", "Springer", "Elsevier", "Nature", "Science",
                       "arXiv", "RISS", "DBpia", "KISS")
    return any(v in ref.venue for v in academic_venues)


def build_reflist(keyref_dir: Path, document_type: str = "기술보고서") -> dict:
    """KeyRef 디렉토리 전체 파싱 → reference_list dict."""
    if not keyref_dir.exists():
        raise FileNotFoundError(format_error("TECHDOC-E022", f"KeyRef dir not found: {keyref_dir}"))

    md_files = sorted(keyref_dir.glob("*.md"))
    if not md_files:
        raise ValueError(format_error("TECHDOC-E020", "No KeyRef files found"))

    refs: list[KeyRefSchema] = []
    skipped_files: list[str] = []
    normalize_notes: list[str] = []
    normalized = 0
    long_candidates: list[str] = []
    for mp in md_files:
        fm = extract_frontmatter(mp)
        if not isinstance(fm, dict):
            print(f"  [WARN] {mp.name}: frontmatter 없음·깨짐 — skip", file=sys.stderr)
            skipped_files.append(mp.name)
            continue
        exc = fm.get("excerpt")
        if isinstance(exc, str) and len(exc) > LONG_EXCERPT_CHARS:
            long_candidates.append(mp.name)  # F106: keyref_tidy로 본문에 옮길 후보
        # F61·F78: 버리기 전에 정규화(key_numbers dict·reliability 별칭/강등)
        fm, notes = normalize_keyref(fm)
        if not (isinstance(fm.get("excerpt"), str) and fm["excerpt"].strip()):
            # F106: 긴 발췌를 본문 `## 발췌` 절로 옮긴 KeyRef — 참고문헌에는 같은 전문을 싣는다
            _fm, body = split_keyref(mp.read_text(encoding="utf-8"))
            moved = body_excerpt(body)
            if moved:
                fm["excerpt"] = moved
        if notes:
            normalized += 1
            for n in notes:
                normalize_notes.append(f"{mp.name}: {n}")
                print(f"  [NORM] {mp.name}: {n}", file=sys.stderr)
        ref = validate_ref(fm, mp)
        if ref is None:
            skipped_files.append(mp.name)
            continue
        refs.append(ref)
    skipped = len(skipped_files)

    if not refs:
        raise ValueError(format_error("TECHDOC-E022", "No valid KeyRef entries after validation"))

    # 카테고리 분포
    cat_count: dict[str, int] = defaultdict(int)
    for r in refs:
        cat_count[r.category] += 1

    targets = get_ref_targets(document_type)
    cat_targets = targets.get("category_targets", {})

    # 비율 계산
    total = len(refs)
    usable = sum(1 for r in refs if r.reliability in ("확인됨", "단일출처"))
    en_count = sum(1 for r in refs if detect_english(r))
    intl_count = sum(1 for r in refs if is_international_org(r))
    academic_count = sum(1 for r in refs if is_academic(r))

    # 섹션별 커버리지
    section_coverage: dict[str, int] = defaultdict(int)
    for r in refs:
        for sid in r.related_sections:
            section_coverage[sid] += 1

    # 카테고리별 coverage
    category_coverage = []
    for cat, count in sorted(cat_count.items()):
        category_coverage.append({
            "category": cat,
            "count": count,
            "target": cat_targets.get(cat, 0),
            "ratio": round(count / total, 3),
        })

    return {
        "schema_version": "0.1.0",
        "document_type": document_type,
        "total_refs": total,
        "usable_refs": usable,
        "en_ratio": round(en_count / total, 3),
        "intl_org_count": intl_count,
        "academic_count": academic_count,
        "category_coverage": category_coverage,
        "section_coverage": dict(section_coverage),
        "refs": [dump_ref(r) for r in refs],
        "_meta": {
            "source_files": len(md_files),
            "skipped": skipped,
            "skipped_files": skipped_files,
            "normalized": normalized,
            "normalize_notes": normalize_notes,
            # F106: frontmatter 발췌가 길어 본문으로 옮길 후보(keyref_tidy) — 데이터는 그대로 실림
            "long_excerpt_candidates": long_candidates,
            "targets": {
                "min_total": targets.get("min_total"),
                "per_section": targets.get("per_section"),
                "min_en_ratio": targets.get("min_en_ratio"),
                "min_intl_org": targets.get("min_intl_org"),
                "min_academic": targets.get("min_academic"),
            },
        },
    }


def main() -> int:
    """종료 코드: 0 · 1 입력 없음 · 2 KeyRef가 빠짐(F78, --allow-skip이면 0)."""
    for stream in (sys.stdout, sys.stderr):  # F53 계열: 경고(stderr)도 cp949 콘솔에서 안전하게
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Build reference_list.json from KeyRef/")
    ap.add_argument("--keyref", default="./output/KeyRef", help="KeyRef 디렉토리")
    ap.add_argument("--type", dest="document_type", default="기술보고서", help="문서 유형")
    ap.add_argument("-o", "--output", default="./output", help="출력 디렉토리")
    ap.add_argument("--allow-skip", action="store_true",
                    help="검증 실패로 빠진 KeyRef가 있어도 종료 코드 0 (기본은 2)")
    args = ap.parse_args()

    try:
        result = build_reflist(Path(args.keyref), args.document_type)
    except (FileNotFoundError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1

    if args.allow_skip:  # 일부러 뺀 것을 기록 — 자율 모드 조사 완료 판정이 이것과 견준다(v1.14)
        result["_meta"]["allow_skip"] = True
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "reference_list.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK: {out_path}")
    print(f"  refs: {result['total_refs']} (usable={result['usable_refs']}, skipped={result['_meta']['skipped']})")
    print(f"  en_ratio: {result['en_ratio']}, intl={result['intl_org_count']}, academic={result['academic_count']}")
    meta = result["_meta"]
    if meta["normalized"]:
        print(f"  normalized: {meta['normalized']}건 (내용은 stderr [NORM])")
    if meta["long_excerpt_candidates"]:
        print(f"  긴 발췌 옮길 후보 {len(meta['long_excerpt_candidates'])}건 — "
              f"python -m scripts.keyref_tidy {args.keyref} --apply (본문 「## 발췌」 절로, 자르지 않음)")
    if meta["skipped"] and not args.allow_skip:
        print(f"  [FAIL] KeyRef {meta['skipped']}건이 참고문헌에서 빠짐: "
              f"{', '.join(meta['skipped_files'][:10])} → 종료 코드 2 (--allow-skip로 무시 가능)",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
