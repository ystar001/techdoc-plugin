"""기획서 형식 techdoc-plan/1 — 결정적 파서·해시·틀 (v1.12-p1, 결정 E24).

설계 노트 `docs/superpowers/notes/2026-11-25-planning-first-design.md` 2.2~2.5절.
"""
import dataclasses
import re
import warnings
from pathlib import Path

import pytest
import yaml

from techdoc_core.bundles.loader import core_bundle_dir
from techdoc_core.constants import SCHEMA_VERSION
from techdoc_core.models import Outline, Section
from techdoc_core.plan import (
    PLAN_SCHEMA,
    PLAN_TEMPLATE,
    PlanDoc,
    PlanParseError,
    PlanParseWarning,
    load_section_specs,
    normalize_plan_text,
    parse_plan_md,
    plan_sha256,
    write_plan_json,
)

PLUGIN = Path(__file__).resolve().parents[1]
FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"
SECTIONS_YAML = core_bundle_dir() / "plan" / "sections.yaml"


def _full() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def _headings(text: str) -> list[str]:
    """`## 1. 목적` → `목적` (번호는 떼고 제목만)."""
    return [re.sub(r"^\d+\.\s*", "", m.group(1).strip())
            for m in re.finditer(r"^##\s+(.+)$", text, flags=re.M)]


def test_r_plan_template_has_all_sections():
    """틀의 절 제목 = sections.yaml(필수 13 + 덱·판 절), 같은 순서."""
    spec = yaml.safe_load(SECTIONS_YAML.read_text(encoding="utf-8"))
    assert spec["schema"] == "techdoc-plan-sections/1"
    assert spec["plan_schema"] == PLAN_SCHEMA == "techdoc-plan/1"
    titles = [s["title"] for s in spec["sections"]]
    assert _headings(PLAN_TEMPLATE.read_text(encoding="utf-8")) == titles
    specs = load_section_specs()
    assert [s.title for s in specs] == titles
    required = [s for s in specs if s.required and s.when is None]
    assert len(required) == 13
    conditional = {s.id: s.when for s in specs if s.when is not None}
    assert set(conditional) == {"deck", "editions"}
    # 틀을 그대로 읽어도 깨지지 않는다(빈 칸은 완전성 검사 몫 — 파서는 막지 않음)
    with warnings.catch_warnings():
        warnings.simplefilter("error", PlanParseWarning)
        plan = parse_plan_md(PLAN_TEMPLATE.read_text(encoding="utf-8"))
    assert plan.messages == [] and plan.chapters == []


def test_r_plan_parse_full_fixture():
    """합성 기획서 → 메시지 4·장 3·시각 계획 5, 모든 절이 모델로 들어감."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", PlanParseWarning)
        plan = parse_plan_md(_full())
    assert isinstance(plan, PlanDoc)
    assert plan.schema_ == "techdoc-plan/1"
    assert plan.title == "사내 문서 검색 시스템 기술보고서"
    assert plan.kind == "book+deck" and plan.revision == 1
    assert plan.purpose.goal.startswith("사내 문서 검색")
    assert len(plan.purpose.reader_can) == 2
    assert [r.level for r in plan.readers] == ["expert", "general"]
    assert plan.formats[1].media == "pdf"
    assert plan.formats[1].distribution == ["original", "release"]
    assert plan.formats[0].levels == ["expert", "general"]
    assert [m.id for m in plan.messages] == ["M1", "M2", "M3", "M4"]
    assert len(plan.scope.in_) == 2 and plan.scope.out[0].why
    assert [c.id for c in plan.chapters] == ["C1", "C2", "C3"]
    assert plan.chapters[1].message_ids == ["M2", "M3"]
    assert plan.chapters[0].evidence[0].source_types == ["학술", "기관"]
    visuals = [v for c in plan.chapters for v in c.visuals]
    assert len(visuals) == 5
    assert all(v.shows and v.reader_understands and v.none_why is None for v in visuals)
    assert [q.id for q in plan.research.questions] == ["Q1", "Q2", "Q3"]
    assert plan.research.prelim[2].feasible == "partial"
    assert plan.research.gaps == ["국내 도입 비용 자료가 적다"]
    assert plan.style.form == "서술형" and plan.style.plain_korean_ack is True
    assert plan.style.terms[0].rejected == ["시맨틱 서치", "벡터 검색"]
    assert plan.design.theme == "light"
    assert plan.quality.p0_ack is True and len(plan.quality.done_when) == 2
    assert plan.questions[0].answer == "20분"
    assert len(plan.reviews) == 5 and all(r.must_open == 0 for r in plan.reviews)
    assert plan.history[0].rev == 1
    assert plan.deck is not None and plan.deck.minutes == 20
    assert plan.deck.audience.after == "도입 여부를 결정한다"
    assert plan.deck.summary_deck is False
    assert [f.message_id for f in plan.deck.flow] == ["M1", "M2", "M3", "M4"]
    assert plan.editions is not None and plan.editions["general"].message_ids[-1] == "M4"
    assert plan.source_sha256 == plan_sha256(FIXTURE)


def test_r_plan_missing_required_section_errors():
    """필수 절 제목이 없으면 그 절 id로 PlanParseError — 덱·판 절은 조건부라 파서가 막지 않음."""
    text = re.sub(r"## 7\. 조사 계획.*?(?=## 8\.)", "", _full(), flags=re.S)
    with pytest.raises(PlanParseError) as e:
        parse_plan_md(text)
    assert e.value.section_id == "research"
    no_deck = _full().split("## 14. 덱 기획")[0]
    plan = parse_plan_md(no_deck)
    assert plan.deck is None and plan.editions is None


def test_r_plan_unknown_section_warns():
    """모르는 절·모르는 줄은 조용히 버리지 않고 PlanParseWarning."""
    text = _full().replace("## 13. 개정 이력", "## 덧붙임\n\n- 메모: 따로 적은 것\n\n## 13. 개정 이력")
    with pytest.warns(PlanParseWarning, match="덧붙임"):
        plan = parse_plan_md(text)
    assert plan.history[0].rev == 1
    text = _full().replace("- 톤: 차분하고 믿음직한", "- 톤: 차분하고 믿음직한\n- 글꼴: 고딕")
    with pytest.warns(PlanParseWarning, match="글꼴"):
        parse_plan_md(text)


def test_r_plan_deck_only_manuscript_and_visual_none():
    """덱 단독(kind: deck)은 「원고 진단」이 장 구성 자리를 채움 · `시각 없음 이유` · 읽지 못한 숫자는 None."""
    head, rest = _full().split("## 6. 장 구성")
    _, tail = rest.split("## 7. 조사 계획")
    text = (head.replace("종류: book+deck", "종류: deck")
            + "## 6. 원고 진단\n\n- 원고 위치: ../원고/\n- 진단:\n  - 장 5, 표 12, 그림 9\n\n"
            + "## 7. 조사 계획" + tail)
    plan = parse_plan_md(text)
    assert plan.kind == "deck" and plan.chapters == []
    assert plan.manuscript is not None and plan.manuscript.facts == ["장 5, 표 12, 그림 9"]
    text = _full().replace("- 주장: 문서 정리가 먼저여야 검색 품질이 오른다.",
                           "- 주장: 문서 정리가 먼저여야 검색 품질이 오른다.\n- 시각 없음 이유: 절차만 다룬다")
    text = text.replace("| 편집자 | 통과 | 0 |", "| 편집자 | 통과 | 없음 |")
    with pytest.warns(PlanParseWarning, match="숫자"):
        plan = parse_plan_md(text)
    assert plan.chapters[2].visuals[-1].kind == "none"
    assert plan.chapters[2].visuals[-1].none_why == "절차만 다룬다"
    assert plan.reviews[2].must_open is None
    with pytest.raises(PlanParseError) as e:
        parse_plan_md(_full().replace("종류: book+deck", "종류: 책"))
    assert e.value.section_id == "header"


def test_r_plan_hash_ignores_crlf_and_trailing_space(tmp_path):
    text = _full()
    a = tmp_path / "a.md"
    b = tmp_path / "b.md"
    a.write_bytes(text.encode("utf-8"))
    b.write_bytes(("﻿" + text.replace("\n", "  \r\n")).encode("utf-8"))
    assert normalize_plan_text(text) == normalize_plan_text(b.read_bytes().decode("utf-8"))
    assert plan_sha256(a) == plan_sha256(b)
    c = tmp_path / "c.md"
    c.write_bytes(text.replace("M4: 도입은", "M4: 도입은 반드시").encode("utf-8"))
    assert plan_sha256(c) != plan_sha256(a)
    assert re.fullmatch(r"[0-9a-f]{64}", plan_sha256(a))


def test_r_plan_json_deterministic(tmp_path):
    md = tmp_path / "기획서.md"
    md.write_text(_full(), encoding="utf-8")
    out1 = tmp_path / "1" / "plan.json"
    out2 = tmp_path / "2" / "plan.json"
    p1 = write_plan_json(md, out1)
    write_plan_json(md, out2)
    raw = out1.read_bytes()
    assert raw == out2.read_bytes()
    assert b"\r\n" not in raw and raw.endswith(b"}\n")
    text = raw.decode("utf-8")
    assert '"schema": "techdoc-plan/1"' in text and '"in": [' in text
    assert p1.source_sha256 == plan_sha256(md)
    assert PlanDoc.model_validate_json(raw) == p1


def test_r_plan_no_card_schema_change():
    """기획서는 새 산출물 — 카드 스키마·draft_outline 모델 필드는 그대로(노트 2.5)."""
    assert SCHEMA_VERSION == "0.2.0"
    assert [f.name for f in dataclasses.fields(Outline)] == [
        "title", "document_type", "target_audience", "sections", "glossary"]
    assert [f.name for f in dataclasses.fields(Section)] == [
        "id", "title", "subtopics", "analysis_tags", "estimated_length", "ref_ids"]


DOMAIN_WORDS = ("농업", "농가", "작물", "재배", "수확", "관수", "관개", "토양", "비료", "축산",
                "온실", "스마트팜", "드론", "로봇", "CAD", "농기계", "병해충", "시설원예")


def test_r_plan_template_no_domain_words():
    """공개 경계 — 틀·절 정의에 분야 낱말·비공개 이름 0."""
    words = list(DOMAIN_WORDS)
    words_file = PLUGIN.parent / ".boundary_words.txt"
    if words_file.is_file():
        words += [w.strip() for w in words_file.read_text(encoding="utf-8").splitlines()
                  if w.strip() and not w.startswith("#")]
    for path in (PLAN_TEMPLATE, SECTIONS_YAML):
        text = path.read_text(encoding="utf-8")
        assert [w for w in words if w in text] == [], path.name
