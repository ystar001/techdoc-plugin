"""기획서 `techdoc-plan/1` — 형식·결정적 파서·해시 (v1.12-p1, 결정 E24 「기획 우선」).

정본 `plan/기획서.md`(사람이 고침) → `parse_plan_md` → `PlanDoc` → `plan/plan.json`(파생).
틀 `bundles/core/plan/plan_template.md`, 절 정의 `bundles/core/plan/sections.yaml`.
완전성 검사(V101~V103)·승인 도장·단계 게이트는 이 모듈을 읽기만 한다. LLM 0회.
"""
from techdoc_core.plan.hashing import normalize_plan_text, plan_sha256, text_sha256
from techdoc_core.plan.model import (
    DECK_MEDIA,
    DISTRIBUTIONS,
    FEASIBLE,
    KINDS,
    LEVELS,
    MEDIA,
    PLAN_SCHEMA,
    STYLE_FORMS,
    VISUAL_KINDS,
    ParseNote,
    PlanDoc,
)
from techdoc_core.plan.parse import (
    PLAN_TEMPLATE,
    SECTIONS_FILE,
    PlanParseError,
    PlanParseWarning,
    SectionSpec,
    load_deck_usages,
    load_section_specs,
    parse_plan_md,
    plan_json_bytes,
    write_plan_json,
)

__all__ = [
    "DECK_MEDIA",
    "DISTRIBUTIONS",
    "FEASIBLE",
    "KINDS",
    "LEVELS",
    "MEDIA",
    "PLAN_SCHEMA",
    "PLAN_TEMPLATE",
    "SECTIONS_FILE",
    "STYLE_FORMS",
    "VISUAL_KINDS",
    "ParseNote",
    "PlanDoc",
    "PlanParseError",
    "PlanParseWarning",
    "SectionSpec",
    "load_deck_usages",
    "load_section_specs",
    "normalize_plan_text",
    "parse_plan_md",
    "plan_json_bytes",
    "plan_sha256",
    "text_sha256",
    "write_plan_json",
]
