"""pytest fixtures for update_plugin tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

PLAN_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "plan" / "plan_full.md"


@pytest.fixture
def approved_plan(monkeypatch):
    """승인된 최신 기획서를 가진 출력 폴더를 만드는 함수 (v1.12-p4, 결정 E24).

    도장은 사용자가 승인할 때와 같은 API(`techdoc_core.plan.gate.approve` — 완전성 V101~V103·검토 조건·
    해시 앞 8자·문구를 모두 거침)로 찍는다. 게이트를 끄거나 비켜 가는 길이 아니다(설계 노트 6.2).
    `outline=True`면 승인 뒤 `plan_gate outline`과 같은 파생으로 `draft_outline.json`·`plan/derived.json`도 만든다.
    """
    from techdoc_core.plan import gate as _gate
    from techdoc_core.plan import plan_sha256

    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1764000000")

    def make(out_dir, *, outline: bool = False, text: str | None = None) -> Path:
        out = Path(out_dir)
        (out / "plan").mkdir(parents=True, exist_ok=True)
        md = out / "plan" / "기획서.md"
        md.write_bytes((text if text is not None
                        else PLAN_FIXTURE.read_bytes().decode("utf-8")).encode("utf-8"))
        from tests.plan_reviews import write_reviews

        write_reviews(out)  # 12절과 같은 관점별 검토 파일(게이트가 대조, p5 리뷰 1차 I3)
        _gate.approve(out, typed=plan_sha256(md)[:8], quote="이 기획대로 진행해 주세요")
        if outline:
            from scripts.plan_gate import write_outline

            write_outline(out)
        return out

    return make


@pytest.fixture
def fake_plugin_dir(tmp_path: Path) -> Path:
    """가짜 plugin 디렉토리 (현재 v1.0.0 설치 상태 모사)."""
    plugin_root = tmp_path / "techdoc-plugin"
    (plugin_root / ".claude-plugin").mkdir(parents=True)
    (plugin_root / "commands").mkdir()
    (plugin_root / "scripts").mkdir()

    plugin_json = plugin_root / ".claude-plugin" / "plugin.json"
    plugin_json.write_text(
        json.dumps({"name": "techdoc-plugin", "version": "1.0.0"}),
        encoding="utf-8",
    )

    (plugin_root / "commands" / "existing.md").write_text("# existing", encoding="utf-8")
    (plugin_root / "scripts" / "existing.py").write_text("# existing", encoding="utf-8")

    return plugin_root


@pytest.fixture
def fake_release_zip(tmp_path: Path) -> Path:
    """v1.1.0 릴리스를 모사하는 zip 파일."""
    import zipfile

    src = tmp_path / "release_src" / "techdoc-plugin"
    (src / ".claude-plugin").mkdir(parents=True)
    (src / "commands").mkdir()
    (src / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "techdoc-plugin", "version": "1.1.0"}),
        encoding="utf-8",
    )
    (src / "commands" / "new_command.md").write_text("# new", encoding="utf-8")

    zip_path = tmp_path / "techdoc-plugin-v1.1.0.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for path in src.rglob("*"):
            if path.is_file():
                zf.write(path, arcname=path.relative_to(src))
    return zip_path


@pytest.fixture
def fake_vault_dir(tmp_path: Path) -> Path:
    """비어있는 옵시디언 vault 디렉토리."""
    vault = tmp_path / "vault"
    vault.mkdir()
    return vault


@pytest.fixture
def fake_document_final() -> dict:
    """document_final.json의 in-memory 표현 — 카드·별첨·메타 포함."""
    return {
        "title": "스마트시티 교통 기술 분석",
        "subtitle": "보고서 부제",
        "metadata": {
            "date": "2026-04-29",
            "domain": "tech",
            "techdoc_version": "1.0.0",
        },
        "sections": [
            {
                "section_id": "1.1",
                "title": "관개 자동화",
                "html_content": "<h2>관개 자동화</h2><p>본문...</p>",
                "order": 0,
            },
        ],
        "tech_cards": [
            {
                "id": "1.1.1",
                "name": "점적관개",
                "name_en": "Drip Irrigation",
                "importance": "high",
                "section_id": "1.1",
                "overview": "<p>토양·작물 수분에 따른 정밀 급수.</p>",
                "principle": "<p>알고리즘...</p>",
                "components": "<table>...</table>",
                "performance": "<div>효율 85%</div>",
                "pros_cons": "<ul><li>장점</li></ul>",
                "differentiation": "<p>차별점</p>",
                "references": "<p>[REF-001]</p>",
                "ref_ids": ["REF-001", "REF-002"],
                "length_chars": 3120,
                "blocks_fulfilled": 7,
            },
        ],
        "project_cards": [
            {
                "id": "2.1.1",
                "name": "SMART-IRRI-2024",
                "importance": "high",
                "section_id": "2.1",
                "meta": {
                    "institution": "MIT CSAIL",
                    "pi": "Dr. Park",
                    "period": "2023-2025",
                    "budget": "$3.2M",
                    "sponsor": "NSF",
                },
                "background": "<p>배경</p>",
                "organization": "<p>조직</p>",
                "methodology": "<p>방법론</p>",
                "results": "<p>결과 효율 85%</p>",
                "implications": "<p>시사점</p>",
                "followup": "<p>후속</p>",
                "references": "<p>[REF-003]</p>",
                "ref_ids": ["REF-003"],
            },
        ],
        "product_cards": [
            {
                "id": "3.1.1",
                "name": "AgriLink X2",
                "importance": "medium",
                "section_id": "3.1",
                "meta": {"model": "X2", "maker": "AgroTech", "country": "USA"},
                "background": "<p>배경</p>",
                "features": "<p>기능</p>",
                "specifications": "<p>스펙</p>",
                "deployment": "<p>도입</p>",
                "market": "<p>시장</p>",
                "references": "<p>[REF-004]</p>",
                "ref_ids": ["REF-004"],
            },
        ],
        "tech_appendices": [
            {
                "id": "A.1",
                "source_card_id": "1.1.1",
                "type": "tech",
                "name": "점적관개 — 심층분석",
                "overview": "...",
                "theory": "...",
                "algorithms": "...",
                "architecture": "...",
                "benchmark": "...",
                "implementations": "...",
                "timeline": "...",
                "limitations": "...",
                "future": "...",
                "references": "...",
                "length_chars": 24512,
                "blocks_fulfilled": 10,
            },
        ],
        "project_appendices": [],
        "figures": [
            {"id": "fig_1_1", "path": "figures/fig_1_1.png", "caption": "관개 시스템"},
        ],
    }


@pytest.fixture
def fake_reference_list() -> dict:
    """reference_list.json in-memory."""
    return {
        "schema_version": "0.1.0",
        "references": [
            {
                "id": "REF-001",
                "title": "노지 원예농업의 스마트화",
                "source": "한국농촌경제연구원",
                "year": 2024,
                "url": "https://krei.re.kr/...",
                "category": "학술",
                "reliability": "확인됨",
                "file": "KeyRef/001_노지원예농업.md",
            },
        ],
    }


@pytest.fixture
def fake_keyref_dir(tmp_path: Path) -> Path:
    """KeyRef 디렉토리 + 1개 샘플."""
    kr = tmp_path / "KeyRef"
    kr.mkdir()
    (kr / "001_노지원예농업.md").write_text(
        "---\nid: REF-001\ntitle: 노지 원예농업의 스마트화\n---\n\n원문 요약...",
        encoding="utf-8",
    )
    return kr


@pytest.fixture
def fake_outline_glossary() -> dict[str, str]:
    """outline glossary in-memory."""
    return {
        "스마트시티": "ICT를 활용한 정밀 농업",
        "점적관개": "토양·작물 수분 상태에 따른 정밀 급수 방식",
    }
