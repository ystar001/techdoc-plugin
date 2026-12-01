"""본체 규칙 묶음 공개판 (v1.11-c, E15·E18 9 — v1.12-k5부터 손 정본 `bundles/core/rules/<영역>.yaml`).

v1.11-c~v1.12-k4에는 시리즈 대장에서 `scripts.bundle_split --public-map`으로 만든 생성물
`bundles/core/rules.yaml`이었고, k5에서 그 문구를 규칙 기록 꼴 정본으로 옮겼다(결정 E28). 여기서는 옛 꼴 보기
(`load_rule_specs`·`legacy_view.core_rows`)로 읽은 공개 본체가 지켜야 할 계약을 본다 — 스키마, 게이트 참조,
분야 낱말 없음, 비공개 필드 없음.
"""
import re

import pytest

from techdoc_core.bundles.loader import (
    BundleError,
    core_bundle_dir,
    load_gate_specs,
    load_rule_specs,
)
from techdoc_core.rules.legacy_view import core_rows

# 공개판에 나오면 안 되는 분야(농업) 낱말 — 시험 안에 둔 작은 표본(비공개 낱말 목록은 쓰지 않음).
# 정규식: 「저작물」·「재배치」처럼 겉모양만 같은 낱말은 뺀다
DOMAIN_SAMPLE = re.compile(r"노지|관수|(?<!저)작물|필지|재배(?!치)|농업|농가|생육|병해충|시설원예|트랙터|영농")
# 대장 내부 기록 필드 — 공개판에서 뺀다
PRIVATE_FIELDS = {"alias", "source", "decided", "date", "note", "exceptions", "rel", "branch",
                  "target", "stage", "merged_from", "bundle"}


@pytest.fixture(scope="module")
def rules():
    return load_rule_specs([("core", core_bundle_dir())])


def test_public_core_rules_load_and_validate(rules):
    assert len(rules) > 200
    assert {r.layer for r in rules.values()} == {"본체"}


def test_every_core_gate_rule_is_public_and_lower_rules_are_not(rules):
    """gates.yaml `rules:` id는 모두 공개판에 있고, 아래 층으로 옮긴 규칙은 `lower_rules:`에만.
    새 접두 id(v1.12-k6 QF-007 따위)는 옛 꼴 보기에 자리가 없어 본체 규칙 기록에서 찾는다."""
    from techdoc_core.rules.legacy_view import read_records

    specs = load_gate_specs([("core", core_bundle_dir())])
    known = set(rules) | {r.id for r in read_records(core_bundle_dir())}
    missing = {g: [r for r in s.rules if r not in known] for g, s in specs.items()}
    assert {g: v for g, v in missing.items() if v} == {}
    claimed = {g: [r for r in s.lower_rules if r in rules] for g, s in specs.items()}
    assert {g: v for g, v in claimed.items() if v} == {}
    assert any(s.lower_rules for s in specs.values())


def test_public_core_rules_have_no_domain_words(rules):
    hits = [(r.id, m.group(0)) for r in rules.values()
            for m in DOMAIN_SAMPLE.finditer(f"{r.title}\n{r.rule}")]
    assert hits == []


# 시리즈·책·발표자료 관례 낱말 — 공개 본체에 다시 들어오면 안 된다(Task 6 2차 재판정).
# 「편·권」은 낱말 머리일 때만(편의·편집·권장·권한은 뺌). 「표지」 홀로는 「표식」 뜻이 있어 앞·뒷표지만
SERIES_WORDS = re.compile(
    r"(?<![가-힣])(?:편|권)(?=[\s·,.)」]|마다|별|을|이|은|에|과|도|만|째|$)"
    r"|덱|포털|시리즈|총서|슬라이드|판권|간지|인쇄본|발표자료|발표자|앞표지|뒷표지|PowerPoint|PPTX")
# 층 이름 자체를 설명하는 규칙만 허용
# v1.12-k6(설계 D.7·D.5): 덱은 본체 산출물이라 덱·인쇄본 확정·덜어 낸 목록 절차 규칙(W-312 = 시리즈 결정 F-3,
# W-314)은 그 낱말을 문구에 가진다 — 시리즈 관례가 아니라 본체 산출물 이름이다
SERIES_WORDS_ALLOWED = {"P-019", "P-020", "W-312", "W-314"}


def test_public_core_rules_have_no_series_book_deck_words(rules):
    hits = {r.id: sorted(set(SERIES_WORDS.findall(f"{r.title}\n{r.rule}")))
            for r in rules.values() if r.id not in SERIES_WORDS_ALLOWED}
    assert {k: v for k, v in hits.items() if v} == {}


def test_kind_or_series_conventions_not_in_public_core(rules):
    """최종 리뷰 — 문서 자체 제안 금지(정책·사업 보고서와 충돌)·제사(책)·시리즈 인쇄 도구·옛 판 동결은
    공개 본체가 아니다."""
    assert {"Q1-078", "Q1-051", "Q1-074b", "W-003"} & set(rules) == set()
    assert not [r.id for r in rules.values() if "build_pdf" in r.rule]


def test_series_word_pattern_skips_lookalikes():
    assert not SERIES_WORDS.search("계통오차(편의)는 줄지 않는다. 편집·권장·권한·표지 없이")
    assert SERIES_WORDS.search("다른 편 안내") and SERIES_WORDS.search("덱 한 장")


def test_public_core_rules_have_no_private_fields():
    rows = core_rows()
    leaked = {r["id"]: sorted(PRIVATE_FIELDS & set(r)) for r in rows}
    assert {k: v for k, v in leaked.items() if v} == {}
    # enforce는 게이트 연결·사람 검토 연결(관점, v1.12-f8 F104 ③)·도구 종류와 본체 교정기 연결
    # (v1.12-f2-2 F104 ④)만 — 세부 도구·검토자 이름은 비공개
    assert all(set(e) <= {"gate", "level"} or set(e) == {"review", "level", "perspective"}
               or set(e) in ({"tool", "level"}, {"tool", "level", "pending"}) or set(e) == {"fixer"}
               for r in rows for e in r["enforce"])
    assert {e["tool"] for r in rows for e in r["enforce"] if "tool" in e} <= {"교정기", "검사기", "생성기"}


def test_reworded_marker_moved_to_private_provenance(rules):
    """v1.12-k5: 「플러그인 판 문구」(edition) 표시는 공개판에서 걷어 비공개 provenance(의미 대조)로 옮겼다."""
    assert not [r.id for r in rules.values() if r.model_dump().get("edition")]


def test_rule_specs_layer_duplicate_is_error(tmp_path):
    """규칙은 덮어쓰지 않는다 — 같은 id가 아래 층에도 있으면 오류(옮긴 규칙은 한 곳에만)."""
    (tmp_path / "rules.yaml").write_text(
        "- {id: P-002, title: x, rule: y, core: [품질], area: P, layer: 문서종류, status: 적용됨}\n",
        encoding="utf-8")
    with pytest.raises(BundleError, match="P-002"):
        load_rule_specs([("core", core_bundle_dir()), ("kind", tmp_path)])


def test_rule_specs_lower_layer_adds_and_missing_dir_skipped(tmp_path):
    (tmp_path / "rules.yaml").write_text(
        "- {id: Q6-999, title: x, rule: y, core: [품질], area: Q6, layer: 문서종류, status: 적용됨}\n",
        encoding="utf-8")
    specs = load_rule_specs([("core", core_bundle_dir()), ("kind", tmp_path), ("domain", None)])
    assert specs["Q6-999"].layer == "문서종류" and "P-002" in specs


def test_public_q8_q9_rules_are_each_judged_readability_or_function(rules):
    """v1.12-a1(E18 7·8): 공개 본체의 출력·디자인(Q8·Q9) 규칙은 하나하나 사람 판정(design_class)과
    근거 한 줄(basis)을 갖고, 판정은 가독성·기능뿐이다 — 정체성은 시리즈 층, 책 조판 관례는 문서 종류로 옮겼다.
    (표식 없음 기본값으로 통과하지 않는다.)"""
    q89 = [r for r in rules.values() if r.area in ("Q8", "Q9")]
    assert len(q89) > 30
    bad = [r.id for r in q89
           if getattr(r, "design_class", None) not in ("readability", "function")
           or not str(getattr(r, "basis", "")).strip()]
    assert bad == []
    assert "Q8-061" not in rules
