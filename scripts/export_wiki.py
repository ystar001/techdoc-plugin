"""TechDoc Plugin Obsidian Wiki Exporter.

document_final.json + KeyRef + figures + outline glossary → 옵시디언 vault 변환·누적.

사용법:
    python -m scripts.export_wiki --doc ./output --vault ~/Obsidian/주제 [--create-vault] [--lint]
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
from datetime import date as _date
from pathlib import Path

from scripts.wiki.assets import copy_figures
from scripts.wiki.builders.appendix import (
    appendix_filename,
    build_project_appendix_page,
    build_tech_appendix_page,
)
from scripts.wiki.builders.concept import build_concept_page
from scripts.wiki.builders.entity import (
    build_product_page,
    build_project_page,
    build_tech_page,
    entity_filename,
)
from scripts.wiki.builders.index import build_index
from scripts.wiki.builders.log import append_log
from scripts.wiki.builders.report import build_report_moc
from scripts.wiki.builders.source import build_source_page, source_filename
from scripts.wiki.conflict import detect_conflicts, extract_facts, format_conflict_callout
from scripts.wiki.filename import sanitize_name
from scripts.wiki.markers import extract_ai_region, replace_ai_region
from scripts.wiki.postprocess import enhance_markdown


def _enhance_card_page(page: str, enhance: bool) -> str:
    """카드 .md의 AI 마커 영역만 후처리(F18). 마커 밖 사용자 메모는 보존.

    enhance=False면 무변경. AI 영역이 없으면(마커 부재) 그대로 반환.
    """
    if not enhance:
        return page
    ai = extract_ai_region(page)
    if ai is None:
        return page
    return replace_ai_region(page, enhance_markdown(ai, guide=True))


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_existing(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _build_card_page_with_conflict(
    builder_fn,
    card: dict,
    report_title: str,
    existing_page: str | None,
    has_appendix: bool = False,
    stats: dict | None = None,
) -> str:
    """카드 빌드 + 기존 페이지 AI 영역과 충돌 감지.

    existing_page가 있으면 새 AI 콘텐츠 vs 기존 AI 콘텐츠를 비교해 충돌 callout을 추가한다.
    """
    sig = inspect.signature(builder_fn)
    if "has_appendix" in sig.parameters:
        new_page = builder_fn(card, report_title=report_title, existing_page=None, has_appendix=has_appendix)
    else:
        new_page = builder_fn(card, report_title=report_title, existing_page=None)

    if existing_page is None:
        return new_page

    # 충돌 감지: 기존 AI 영역 vs 새 AI 영역
    old_ai = extract_ai_region(existing_page) or ""
    new_ai = extract_ai_region(new_page) or ""

    if old_ai and new_ai:
        facts_old = extract_facts(old_ai)
        facts_new = extract_facts(new_ai)
        conflicts = detect_conflicts(facts_old, facts_new)
        if conflicts:
            if stats is not None:
                stats["conflicts"] = stats.get("conflicts", 0) + len(conflicts)
            callout = format_conflict_callout(conflicts)
            # 충돌 callout을 새 AI 영역 앞에 추가
            new_ai_with_callout = callout + "\n" + new_ai
            if "has_appendix" in sig.parameters:
                merged_page = builder_fn(card, report_title=report_title, existing_page=existing_page, has_appendix=has_appendix)
            else:
                merged_page = builder_fn(card, report_title=report_title, existing_page=existing_page)
            # callout을 AI 영역 앞에 삽입
            return replace_ai_region(merged_page, new_ai_with_callout)

    # 충돌 없음: 기존 방식대로 갱신 (사용자 메모 보존)
    if "has_appendix" in sig.parameters:
        return builder_fn(card, report_title=report_title, existing_page=existing_page, has_appendix=has_appendix)
    return builder_fn(card, report_title=report_title, existing_page=existing_page)


def _cards_dir(doc_dir: Path) -> Path:
    """카드 폴더 — `--doc`이 출력 폴더면 그 아래 `cards/`, 카드 폴더 자체면 그대로."""
    return doc_dir if any(doc_dir.glob("*_card.json")) else doc_dir / "cards"


def _has_cards(doc_dir: Path) -> bool:
    d = _cards_dir(doc_dir)
    return d.is_dir() and any(d.glob("*_card.json"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="export_wiki")
    parser.add_argument("--doc", required=False, default=".", help="document_final.json 디렉토리")
    parser.add_argument("--vault", required=True, help="옵시디언 vault 경로")
    parser.add_argument("--create-vault", action="store_true", help="vault 없으면 신규 생성")
    parser.add_argument("--lint", action="store_true", help="lint만 수행, export 안 함")
    parser.add_argument("--mkdocs", action="store_true",
                        help="vault에 mkdocs.yml 작성 (D 하이브리드 정적 사이트 옵션)")
    parser.add_argument(
        "--enhance",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="카드 .md 후처리(학술 수식어 정리·메타 제거·긴 문단 분리·문서 안내, "
             "REF·수치 보존). --no-enhance로 비활성 (F18)",
    )
    args = parser.parse_args(argv)

    doc_dir = Path(args.doc)
    vault = Path(args.vault)

    if not args.lint:  # 기획 게이트(v1.12-p4, 결정 E24) — vault를 만들거나 쓰기 전에. lint는 vault만 읽는다
        if not (doc_dir / "document_final.json").exists():  # 입력 없음은 옛 계약 그대로 종료 1
            if _has_cards(doc_dir):  # 카드 꼴 원고(작성 산출 정본, 검증 V-62) — 아직 변환하지 않는다
                print(f"오류: 카드 꼴 원고(cards/*_card.json)는 wiki export를 아직 지원하지 않습니다 "
                      f"— 웹북을 쓰세요: /techdoc-render --webbook --cards-dir "
                      f"\"{_cards_dir(doc_dir)}\" ({doc_dir})", file=sys.stderr)
                return 1
            print(f"오류: document_final.json을 찾을 수 없습니다: {doc_dir / 'document_final.json'}",
                  file=sys.stderr)
            return 1
        from techdoc_core.plan.gate import (
            PLAN_REFUSED_EXIT,
            PlanGateError,
            plan_report_line,
            require_plan,
        )
        try:
            print(plan_report_line(require_plan(doc_dir, "export_wiki")))
        except PlanGateError as e:
            print(f"오류: {e}", file=sys.stderr)
            return PLAN_REFUSED_EXIT

    if not vault.exists():
        if not args.create_vault:
            print(
                f"오류: vault 디렉토리가 없습니다: {vault}\n  --create-vault 옵션으로 신규 생성 가능",
                file=sys.stderr,
            )
            return 1
        vault.mkdir(parents=True)

    if args.lint:
        from scripts.wiki.lint import lint_vault
        lint_vault(vault)
        return 0

    doc_path = doc_dir / "document_final.json"
    refs_path = doc_dir / "reference_list.json"
    outline_path = doc_dir / "final_outline.json"
    keyref_dir = doc_dir / "KeyRef"
    figures_dir = doc_dir / "figures"

    if not doc_path.exists():
        print(f"오류: document_final.json을 찾을 수 없습니다: {doc_path}", file=sys.stderr)
        return 1

    document = _read_json(doc_path)
    refs = _read_json(refs_path) if refs_path.exists() else {"references": []}
    outline = _read_json(outline_path) if outline_path.exists() else {}
    glossary = dict(outline.get("glossary", {}))
    from techdoc_core.qc.legacy.doc_metrics import SIDECAR_GLOSSARY

    side = doc_dir / SIDECAR_GLOSSARY  # 곁 용어집(v1.12-p4, 기획서 파생 목차 대신) — final_outline 쪽이 앞선다
    extra = _read_json(side) if side.exists() else {}
    for k, v in (extra if isinstance(extra, dict) else {}).items():
        glossary.setdefault(k, v)

    title = document.get("title", "untitled")
    report_slug = sanitize_name(title)

    stats: dict = {"new_pages": 0, "updated_pages": 0, "conflicts": 0}

    def _bump(p: Path) -> None:
        if p.exists():
            stats["updated_pages"] += 1
        else:
            stats["new_pages"] += 1

    # 1. 자산 복사 (spec §10 step 2 — 입력 검증 직후)
    if figures_dir.exists():
        copy_figures(figures_dir, vault, report_slug)

    # 2. Sources
    for ref in refs.get("references", []):
        fname = source_filename(ref)
        target = vault / "Sources" / fname
        _bump(target)
        page = build_source_page(ref, keyref_dir=keyref_dir, existing_page=_read_existing(target))
        _write(target, page)

    # 2. 별첨이 있는 카드 ID 집합 (entity 빌드 시 has_appendix 결정용)
    tech_appendix_parents = {a["source_card_id"] for a in document.get("tech_appendices", [])}
    project_appendix_parents = {a["source_card_id"] for a in document.get("project_appendices", [])}

    # 3. Tech / Projects / Products 본문 카드 (충돌 감지 포함)
    for c in document.get("tech_cards", []):
        target = vault / "Tech" / entity_filename(c)
        _bump(target)
        page = _build_card_page_with_conflict(
            build_tech_page,
            c,
            report_title=title,
            existing_page=_read_existing(target),
            has_appendix=c.get("id") in tech_appendix_parents,
            stats=stats,
        )
        _write(target, _enhance_card_page(page, args.enhance))

    for c in document.get("project_cards", []):
        target = vault / "Projects" / entity_filename(c)
        _bump(target)
        page = _build_card_page_with_conflict(
            build_project_page,
            c,
            report_title=title,
            existing_page=_read_existing(target),
            has_appendix=c.get("id") in project_appendix_parents,
            stats=stats,
        )
        _write(target, _enhance_card_page(page, args.enhance))

    for c in document.get("product_cards", []):
        target = vault / "Products" / entity_filename(c)
        _bump(target)
        page = _build_card_page_with_conflict(
            build_product_page,
            c,
            report_title=title,
            existing_page=_read_existing(target),
            stats=stats,
        )
        _write(target, _enhance_card_page(page, args.enhance))

    # 4. 별첨 — source_card_id → parent name 매핑
    name_by_id = {c["id"]: c.get("name", "") for c in document.get("tech_cards", [])}
    name_by_id.update({c["id"]: c.get("name", "") for c in document.get("project_cards", [])})

    for a in document.get("tech_appendices", []):
        parent_name = name_by_id.get(a.get("source_card_id"), a.get("name", "unknown"))
        target = vault / "Tech" / appendix_filename(a, parent_name)
        _bump(target)
        page = build_tech_appendix_page(
            a, parent_name=parent_name, report_title=title, existing_page=_read_existing(target)
        )
        _write(target, _enhance_card_page(page, args.enhance))

    for a in document.get("project_appendices", []):
        parent_name = name_by_id.get(a.get("source_card_id"), a.get("name", "unknown"))
        target = vault / "Projects" / appendix_filename(a, parent_name)
        _bump(target)
        page = build_project_appendix_page(
            a, parent_name=parent_name, report_title=title, existing_page=_read_existing(target)
        )
        _write(target, _enhance_card_page(page, args.enhance))

    # 5. Concepts (glossary)
    for term, definition in glossary.items():
        target = vault / "Concepts" / f"{sanitize_name(term)}.md"
        _bump(target)
        page = build_concept_page(term=term, definition=definition, existing_page=_read_existing(target))
        _write(target, page)

    # 6. Report MOC
    report_target = vault / "Reports" / f"{report_slug}.md"
    _bump(report_target)
    moc = build_report_moc(document, existing_page=_read_existing(report_target))
    _write(report_target, moc)

    # 7. Index 재생성
    index_target = vault / "index.md"
    index = build_index(vault, existing_index=_read_existing(index_target))
    _write(index_target, index)

    # 8. Log append
    log_target = vault / "log.md"
    today = document.get("metadata", {}).get("date") or _date.today().isoformat()
    log = append_log(
        existing_log=_read_existing(log_target),
        date=today,
        report_title=title,
        stats=stats,
    )
    _write(log_target, log)

    # 9. 보고서 출력 (wiki_export_report.json)
    report_json = doc_dir / "wiki_export_report.json"
    report_json.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.mkdocs:
        from scripts.wiki.mkdocs_setup import write_mkdocs_yml
        target = write_mkdocs_yml(vault)
        print(f"mkdocs.yml 작성: {target}")
        print("정적 사이트 빌드: pip install mkdocs-material && cd <vault> && mkdocs build")

    print(f"vault 갱신 완료: {vault}")
    print(f"  신규: {stats['new_pages']} / 갱신: {stats['updated_pages']} / 충돌: {stats['conflicts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
