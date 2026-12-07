"""헌장·모순 판정 (v1.12-k6, 설계 B.2·C.1~C.7·D.5·D.7·부록 1·J.2 k6, 결정 E28).

- 헌장 `bundles/core/rules/charter.yaml`(산출물 K 8 · 진행 PR 4 · 운영 G 5)과 참고 `guidance.yaml`(등급 I)
- B.2 정의 문단·효력 순서 — 규칙 파일 머리와 헌장 블록에 그대로
- P0 16 → 새 자리(부록 1) — P0 id는 새 규칙의 `alias`
- C.5 ①~⑩ — 도표 설명(QF-007~009, 금지 쪽 극성) · 30% 조항 삭제 · reviewer 사실 추가 꼴(`adds_fact`·`checked`·
  `locator`) · 덱 본체 규칙·`deck.headline_form` · E24와 층 승인 문 기록 · 첫 풀이 단위 토큰 · 결정된 경고 · 디자인 확정 위임 W-312
- 공개 파일에는 비공개 결정 번호를 쓰지 않는다 — 결정 연결은 비공개 provenance(regression/bundles/charter_provenance.yaml)
- D.5 이름 규칙(기존 id 우선). 설계의 W-201~214는 자리표시 — 아래 층이 W-200~211을 이미 써서 W-301~314로 둔다
- D.5 이름 규칙(기존 id 우선)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from scripts import check_prompts as cp
from techdoc_core.bundles.loader import core_bundle_dir
from techdoc_core.principles import merge_layers
from techdoc_core.rules import charter as ch
from techdoc_core.rules import review_facts as rf
from techdoc_core.rules.legacy_view import read_records
from techdoc_core.rules.loader import load_rule_set
from techdoc_core.rules.schema import computed_polarity
from techdoc_core.rules.wording import lint_info, lint_statement

PLUGIN = Path(__file__).resolve().parents[1]
CORE = core_bundle_dir()
RULES = CORE / "rules"
PROMPTS = PLUGIN / "prompts"


@pytest.fixture(scope="module")
def records():
    return {r.id: r for r in read_records(CORE)}


@pytest.fixture(scope="module")
def charter():
    return ch.charter_records(CORE)


# ── 헌장 크기·문구 ──

def test_charter_size_limits(charter):
    """C.1 — K ≤ 8 · PR ≤ 5 · G ≤ 6(이번 안 8 + 4 + 5 = 17조), 헌장 블록 ≤ 1,500자, 참고 블록 ≤ 800자(G.5)."""
    parts = {"K": [], "PR": [], "G": []}
    for r in charter:
        parts[ch.part_of(r.id)].append(r.id)
    assert [len(parts[k]) for k in ("K", "PR", "G")] == [8, 4, 5]
    assert len(parts["K"]) <= ch.PART_LIMITS["K"] and len(parts["PR"]) <= ch.PART_LIMITS["PR"]
    assert len(parts["G"]) <= ch.PART_LIMITS["G"]
    assert {r.level for r in charter} <= {"M0", "M1"}
    # 품질 헌장 넷은 M1(물음 Q3), 나머지는 M0
    assert {r.id for r in charter if r.level == "M1"} == {"K-07", "K-08", "PR-03", "PR-04"}
    block = ch.render_charter_block(charter)
    assert len(block) <= ch.CHARTER_BLOCK_MAX, len(block)
    guide = ch.render_guidance_block(ch.guidance_records(CORE))
    assert len(guide) <= ch.GUIDANCE_BLOCK_MAX, len(guide)
    for r in charter:
        if ch.part_of(r.id) == "K":
            assert r.statement in block, r.id


def test_charter_passes_L10_L11_L12(charter):  # noqa: N802 — 이름은 설계 J.2 k6 대표 시험 그대로
    """B.8 W5~W7 — 헌장 17조 statement에 힘 낱말 없음(L10)·rationale·examples에 규범어 없음(L11)·
    길이 40~120자·종결 두 꼴·한 의무(L12, 헌장은 실패)."""
    problems = {r.id: lint_statement(r) + lint_info(r) for r in charter}
    assert {k: v for k, v in problems.items() if v} == {}
    # lint가 실제로 잡는지 — 나쁜 예 하나씩
    bad = charter[0].model_copy(update={"statement": "반드시 근거를 단다."})
    assert any("L10" in p for p in lint_statement(bad))
    assert any("L12" in p for p in lint_statement(bad))           # 40자 미만
    bad2 = charter[0].model_copy(update={"rationale": "근거 없는 값은 금지다."})
    assert any("L11" in p for p in lint_info(bad2))
    bad3 = charter[0].model_copy(update={"statement": "산출물에는 확인한 자료에 없는 수치를 사실로 쓰지 않는다 — "
                                                      "모르면 빈자리로 보고하고 추론으로 메우지 않는다."})
    assert any("한 의무" in p for p in lint_statement(bad3))
    bad4 = charter[0].model_copy(update={"statement": "산출물에는 원문 또는 초록으로 확인한 자료에 없는 수치를 "
                                                      "사실로 쓰는 일이 없어야 바람직하다."})
    assert any("종결" in p for p in lint_statement(bad4))


def test_charter_statement_covers_scope_stages(charter):
    """B.2 — statement만 규범이다. 길이(L12)를 맞추려고 범위를 좁히지 않는다: 범위에 렌더 단계가 있는 조항은
    statement에도 렌더가 든다(k6 리뷰 1차 — K-03이 「원고를 고칠 때」로 렌더를 빠뜨렸던 결함)."""
    with_render = [r for r in charter if "render" in r.scope.stages]
    assert {r.id for r in with_render} >= {"K-02", "K-03", "K-08", "PR-02"}
    for r in with_render:
        assert "렌더" in r.statement, r.id
    k03 = next(r for r in charter if r.id == "K-03")
    assert "원고" in k03.statement and "렌더 출력" in k03.statement


def test_charter_records_complete(charter):
    """E절 — M0·M1 필수 칸(예 bad·good·exceptions·review_by·tests·achieve·check 또는 plan), M0은 forbidden."""
    for r in charter:
        assert r.examples and r.examples.bad and r.examples.good, r.id
        want = "forbidden" if r.level == "M0" else "record"
        assert r.exceptions and r.exceptions.deviation == want, r.id
        assert r.review_by and r.tests and r.history, r.id
        assert (r.achieve and r.check) or r.enforcement.plan is not None, r.id
        assert r.scope.layer == "core" and r.lifecycle.status == "active", r.id
        for t in r.tests:
            assert (PLUGIN / t.split("::")[0]).is_file(), (r.id, t)
    m0 = [r.id for r in read_records(CORE) if r.level == "M0"]
    assert sorted(m0) == sorted(r.id for r in charter if r.level == "M0")   # M0은 헌장뿐
    # PR-02 — E24가 앞선 층 승인 결정을 기획 승인에 한해 대체(설계 C.5 ⑤)
    pr02 = next(r for r in charter if r.id == "PR-02")
    assert any("E24" in h.change and "C.5 ⑤" in h.change for h in pr02.history)


def test_definition_paragraph_in_rule_files():
    """B.2 — 정의 문단과 효력 순서는 규칙 파일 머리·헌장 블록 머리에 그대로."""
    for p in sorted(RULES.glob("*.yaml")):
        head = ch.leading_comment(p.read_text(encoding="utf-8"))
        assert ch.DEFINITION in head and ch.EFFECT_ORDER in head, p.name
    block = ch.render_charter_block(ch.charter_records(CORE))
    assert ch.DEFINITION in block and ch.EFFECT_ORDER in block
    md = (PROMPTS / "_shared" / "principles.md").read_text(encoding="utf-8")
    assert ch.EFFECT_ORDER in md and "## 4. 판단 우선순위" not in md   # C.5 ③ 옛 판단 순서 두 줄 없앰


def test_charter_blocks_in_sync(tmp_path):
    """G.3 — principles.md 헌장·진행·참고 블록은 생성 블록: 어긋나면 check_prompts 실패, --sync-charter로 다시 씀."""
    assert cp.p0_in_sync(PLUGIN)
    root = tmp_path / "plugin"
    (root / "bundles" / "core" / "rules").mkdir(parents=True)
    (root / "prompts" / "_shared").mkdir(parents=True)
    (root / "bundles" / "core" / "principles.yaml").write_bytes((CORE / "principles.yaml").read_bytes())
    for name in ("charter.yaml", "guidance.yaml"):
        (root / "bundles" / "core" / "rules" / name).write_bytes((RULES / name).read_bytes())
    md = (PROMPTS / "_shared" / "principles.md").read_text(encoding="utf-8")
    hand = md.replace("K-01", "K-01 손으로 고침", 1)
    (root / "prompts" / "_shared" / "principles.md").write_text(hand, encoding="utf-8")
    assert not cp.p0_in_sync(root)
    assert cp.main(["--root", str(root), "--sync-charter"]) == 0
    assert cp.p0_in_sync(root)


# ── P0 16 → 새 자리 (부록 1) ──

APPENDIX_1 = {
    "P0-01": {"K-01", "K-06", "QC-107"}, "P0-02": {"K-03"}, "P0-03": {"QE-110"}, "P0-04": {"QF-007"},
    "P0-05": {"QD-108"}, "P0-06": {"QE-104"}, "P0-07": {"QD-109"}, "P0-08": {"K-05"}, "P0-09": {"K-07"},
    "P0-10": {"QF-011", "QF-012", "QF-013"}, "P0-11": {"QF-007", "QF-008", "QF-009"},
    "P0-12": {"G-01", "K-03"}, "P0-13": {"QA-103", "QE-103"}, "P0-14": {"PR-01"}, "P0-15": {"PR-02"},
    "P0-16": {"K-02", "DP-03", "DP-20", "DP-21", "DP-22", "DP-23"},
}


def test_every_p0_mapped(records):
    """부록 1 — 본체 P0 16건 모두 새 규칙의 alias로 남는다(--recurring·findings 참조가 끊기지 않게)."""
    p0 = {i.id for i in merge_layers([("core", CORE / "principles.yaml")]).items}
    assert p0 == set(APPENDIX_1)
    places = ch.p0_places(records.values())
    assert {k: set(v) for k, v in places.items()} == APPENDIX_1
    for rid in {x for v in APPENDIX_1.values() for x in v}:
        assert rid in records, rid
    # P0 줄에 새 자리가 실린다 — v1.13 k11부터 principles.md에는 P0 블록이 없고(단계 규칙 묶음으로), 같은 렌더가
    # 아래 층 P0을 --print 끝 절로 낼 때 쓰인다
    md = (PROMPTS / "_shared" / "principles.md").read_text(encoding="utf-8")
    assert "<!-- techdoc:p0-start -->" not in md
    line = merge_layers([("core", CORE / "principles.yaml")]).items
    from techdoc_core.principles import render_p0_block

    assert re.search(r"\*\*P0-11\*\*.*새 자리 QF-007·QF-008·QF-009", render_p0_block(line, places))


def test_legacy_p0_level_from_alias(tmp_path):
    """k4의 「옛 P0은 M0」 → k6: alias가 가리키는 기록 중 가장 엄한 등급. 대응이 없는 P0은 그대로 M0(안전)."""
    rs = load_rule_set([("core", CORE)], version="1.12.0")
    lv = ch.p0_levels(rs.records.values())
    assert lv["P0-01"] == "M0" and lv["P0-12"] == "M0" and lv["P0-16"] == "M0"
    assert lv["P0-11"] == "M1" and lv["P0-03"] == "S"
    core = tmp_path / "core"
    (core / "rules").mkdir(parents=True)
    (core / "principles.yaml").write_bytes((CORE / "principles.yaml").read_bytes())
    for name in ("charter.yaml", "F.yaml"):
        (core / "rules" / name).write_bytes((RULES / name).read_bytes())
    (core / "exceptions.yaml").write_text(yaml.safe_dump([{
        "id": "DV-20261201-001", "rule": "P0-11", "scope": {"cards": ["1.1"]}, "reason": "시험",
        "approved_by": "사용자", "approval_token": "tok-abcd1234", "approved_at": "2026-12-01",
        "expires": "1.13.0"}], allow_unicode=True), encoding="utf-8")
    rs2 = load_rule_set([("core", core)], version="1.12.0")
    assert [e.record.rule for e in rs2.side.exceptions] == ["P0-11"]       # M1 — 예외 기록으로 벗어남
    (core / "exceptions.yaml").write_text((core / "exceptions.yaml").read_text(encoding="utf-8")
                                          .replace("P0-11", "P0-08"), encoding="utf-8")
    from techdoc_core.rules.exceptions import RuleLoadError
    with pytest.raises(RuleLoadError, match="M0"):
        load_rule_set([("core", core)], version="1.12.0")                    # K-05 M0


# ── C.5 ① 도표 설명 — 금지 쪽 극성 ──

def test_qf007_must_not_no_explain_required(records):
    """C.5 ① — QF-007 M1 must_not · QF-008 MAY · QF-009 S(문구 그대로), 순서가 아니라 내용 규정, 「설명 없음」 점검 없음."""
    q7, q8, q9 = records["QF-007"], records["QF-008"], records["QF-009"]
    assert q7.statement == "도표를 설명하는 글은 도표의 짜임·읽는 법·값을 글로 옮기지 않는다."
    assert q8.statement == "도표에 없는 판단이 없으면 도표 설명 글을 쓰지 않아도 된다."
    assert q9.statement == "잘못 읽힐 위험(값의 조건·척도의 성질)이 있는 도표에는 조건 한 문장을 단다."
    assert (q7.level, computed_polarity(q7)) == ("M1", "must_not")
    assert (q8.level, computed_polarity(q8)) == ("MAY", "may")
    assert q9.level == "S"
    assert "순서 규정이 아니라 내용 규정" in q7.rationale
    assert len(q7.examples.bad) >= 2 and q7.examples.good
    assert {"P0-04", "P0-11"} <= set(q7.alias)
    assert any("C.5 ①" in h.change for h in q7.history)
    assert "P0-11" in q7.rel.supersedes and "Q7-030b" in q7.rel.supersedes
    # V95는 QF-007의 점검 쪽(경고) — 판정 동작 그대로
    assert any(m.means == "gate" and m.ref == "V95" and m.action == "경고" for m in q7.check)
    gates = yaml.safe_load((CORE / "gates.yaml").read_text(encoding="utf-8"))
    v95 = next(g for g in gates if g["id"] == "V95")
    assert v95["rules"] == ["QF-007"] and v95["level"] == "경고" and "옮" in v95["title"]
    # 옛 차례 규칙은 물러남(replaced_by QF-007)
    old = records["Q7-030b"]
    assert old.lifecycle.status == "deprecated" and old.lifecycle.replaced_by == "QF-007"
    # P0-11은 셋을 가리키는 꼴, 금지 쪽
    p0 = {i.id: i for i in merge_layers([("core", CORE / "principles.yaml")]).items}
    assert p0["P0-11"].kind == "must_not" and "QF-007" in p0["P0-11"].text


# 「설명 필수」로 읽히는 꼴 — 도표 앞뒤 설명·해석을 요구하는 문장
_EXPLAIN_REQUIRED = re.compile(
    r"앞뒤에\s*(?:분석적\s*)?(?:설명|해석)|(?:설명|해석)\s*필수|결론과 읽는 법|말하는 결론과|해석을 쓴다")


def test_no_prompt_requires_figure_explanation():
    """C.5 ①·L15 — 지시문·에이전트·명령 어디에도 도표 설명·해석을 요구하는 문장이 없다(「설명 없음」은 위반이 아님)."""
    files = [*PROMPTS.glob("*.md"), *(PROMPTS / "briefs").glob("*.md"), *(PROMPTS / "_shared").glob("*.md"),
             *(PLUGIN / "agents").glob("*.md"), *(PLUGIN / "commands").glob("*.md")]
    hits = [(p.name, m.group(0)) for p in files
            for m in _EXPLAIN_REQUIRED.finditer(p.read_text(encoding="utf-8"))]
    assert hits == []
    # 지시문 복사 문단은 같은 뜻의 문구(QF-007 id를 단다)
    for name in ("tech_card", "product_card", "project_card", "appendix_tech", "appendix_project", "enrich_card",
                 "plan_draft", "plan_review", "design_review"):
        assert "QF-007" in (PROMPTS / f"{name}.md").read_text(encoding="utf-8"), name
    for name in ("write", "deck"):
        assert "QF-007" in (PROMPTS / "briefs" / f"{name}.md").read_text(encoding="utf-8"), name


# ── C.5 ② 30% 조항 ──

def test_c4_no_ratio_allowance():
    """C.5 ② — 「AI 추정 표현은 총 인용 수의 30% 이하」 같은 허용치가 지시문에 없다. 근거 없는 추정 표현은 0."""
    ratio = re.compile(r"추정[^\n]{0,40}30\s*%|30\s*%[^\n]{0,20}이하")
    files = [*PROMPTS.glob("*.md"), *(PROMPTS / "_shared").glob("*.md"), *(PLUGIN / "agents").glob("*.md")]
    assert [(p.name, m.group(0)) for p in files for m in ratio.finditer(p.read_text(encoding="utf-8"))] == []
    cite = (PROMPTS / "_shared" / "citation_rules.md").read_text(encoding="utf-8")
    assert "근거 REF·가정 표지·유도 표기 없는 추정 표현은 쓰지 않는다" in cite and "P0-01" in cite
    # 새 계수(시범): 근거·가정·유도 표기 없는 추정 표현 수 — 막음 동작은 바꾸지 않는다
    from techdoc_core.qc.legacy.doc_metrics import count_unsupported_estimates
    assert count_unsupported_estimates("<p>효과가 큰 것으로 알려졌다.</p>") == 1
    assert count_unsupported_estimates("<p>효과가 큰 것으로 알려졌다 [REF-001].</p>") == 0
    assert count_unsupported_estimates("<p>작업 가정: 손실이 클 것으로 추정된다.</p>") == 0
    assert count_unsupported_estimates("<p>REF-002 값에서 환산하면 2배로 추정된다.</p>") == 0


# ── C.5 ⑥ reviewer 사실 추가 ──

def _review(issue: dict, **target) -> dict:
    return {"card_reviews": [{"target_id": "1.1.1", "status": "보완 필요", "issues": [issue], **target}]}


def _keyref(tmp_path: Path, excerpt: str = "처리 지연은 12 ms, 정확도는 94.3%였다.") -> Path:
    out = tmp_path / "out"
    (out / "KeyRef").mkdir(parents=True)
    (out / "KeyRef" / "REF-023.md").write_text(
        f"---\nid: REF-023\ntitle: 시험 자료\nexcerpt: '{excerpt}'\n---\n\n본문\n", encoding="utf-8")
    return out


def _fact(**kw) -> dict:
    base = {"severity": "high", "block": "performance", "problem": "지연 값 없음",
            "suggestion": "performance 블록에 처리 지연 12 ms를 더한다 [REF-023].",
            "adds_fact": True, "checked": "원문", "locator": "REF-023 4절 표 2"}
    return {**base, **kw}


def test_checked_only_original_or_abstract(tmp_path):
    """C.5 ⑥ — checked는 원문·초록 두 값만(KeyRef 발췌만 본 추가는 막음)."""
    out = _keyref(tmp_path)
    assert rf.check_review(_review(_fact()), doc=out) == []
    assert rf.check_review(_review(_fact(checked="초록")), doc=out) == []
    probs = rf.check_review(_review(_fact(checked="KeyRef")), doc=out)
    assert len(probs) == 1 and "checked" in probs[0].message
    assert rf.CHECKED_VALUES == ("원문", "초록")


def test_adds_fact_needs_locator(tmp_path):
    """C.5 ⑥ — adds_fact 지적에 checked·locator가 없으면 막음."""
    out = _keyref(tmp_path)
    assert any("locator" in p.message for p in rf.check_review(_review(_fact(locator="")), doc=out))
    assert any("checked" in p.message for p in rf.check_review(_review(_fact(checked=None)), doc=out))
    # 사실 추가가 아닌 지적은 칸이 없어도 된다
    plain = {"severity": "low", "block": "intro", "problem": "문장이 길다", "suggestion": "두 문장으로 나눈다."}
    assert rf.check_review(_review(plain), doc=out) == []


def test_adds_fact_number_in_ref_excerpt(tmp_path):
    """C.5 ⑥ — 추가 수치가 인용 REF 발췌에 없으면 막음(REF verified.level 대조는 k9)."""
    out = _keyref(tmp_path)
    assert rf.check_review(_review(_fact()), doc=out) == []
    probs = rf.check_review(_review(_fact(suggestion="performance 블록에 처리 지연 15 ms를 더한다 [REF-023].")),
                            doc=out)
    assert len(probs) == 1 and "15" in probs[0].message and "REF-023" in probs[0].message
    # 지시 수(블록 400자·3단계)는 사실 수치가 아니다
    ok = _fact(suggestion="performance 블록 400자 안에서 3단계로 처리 지연 12 ms를 더한다 [REF-023].")
    assert rf.check_review(_review(ok), doc=out) == []
    # 명시한 added 칸이 있으면 그것을 본다
    assert rf.check_review(_review(_fact(added=["정확도 94.3%"])), doc=out) == []
    assert rf.check_review(_review(_fact(added=["정확도 97.1%"])), doc=out)
    # REF가 없으면 막음 · KeyRef 파일이 없으면 막음
    assert rf.check_review(_review(_fact(suggestion="지연 12 ms를 더한다.", locator="4절 표 2")), doc=out)
    assert rf.check_review(_review(_fact(locator="REF-099 1쪽", suggestion="지연 12 ms [REF-099].")), doc=out)


def test_derived_reviews_no_fact_addition(tmp_path):
    """C.5 ⑥ — enrich·edition·deck 검토는 사실 추가를 지시하지 않는다(K-02). 지시문에도 그 문장이 있다."""
    out = _keyref(tmp_path)
    for stage in ("enrich", "edition", "deck", "design"):   # design — 디자인 검토(design_review.md, k6 리뷰 1차)
        probs = rf.check_review(_review(_fact()), doc=out, stage=stage)
        assert probs and "K-02" in probs[0].message, stage
    assert rf.check_review(_review(_fact()), doc=out, stage="review") == []
    with pytest.raises(ValueError):
        rf.check_review(_review(_fact()), doc=out, stage="모름")
    for path in (PROMPTS / "design_review.md", PROMPTS / "enrich_card.md", PROMPTS / "briefs" / "edition.md",
                 PROMPTS / "briefs" / "deck.md"):
        assert rf.NO_FACT_SENTENCE in path.read_text(encoding="utf-8"), path.name
    agent = (PLUGIN / "agents" / "techdoc-reviewer.md").read_text(encoding="utf-8")
    assert '"adds_fact": true' in agent and '"checked": "원문"' in agent and '"locator"' in agent
    assert "QD-107" in agent


def test_review_rules_check_facts_cli(tmp_path):
    """검토 지적 검사는 review_rules --check-facts로 돈다 — 막으면 종료 1."""
    from scripts import review_rules

    out = _keyref(tmp_path)
    good = out / "domain_review.json"
    good.write_text(json.dumps(_review(_fact()), ensure_ascii=False), encoding="utf-8")
    assert review_rules.main(["--check-facts", str(good), "--doc", str(out)]) == 0
    bad = out / "bad.json"
    bad.write_text(json.dumps(_review(_fact(locator="")), ensure_ascii=False), encoding="utf-8")
    assert review_rules.main(["--check-facts", str(bad), "--doc", str(out)]) == 1
    assert review_rules.main(["--check-facts", str(good), "--doc", str(out), "--stage", "deck"]) == 1


# ── C.5 ④ 덱 · D.7 ──

def test_deck_rules_core_scoped(records):
    """D.7·C.5 ④ — 덱 규칙은 본체 층 영역 규칙(scope.deliverables PPTX·웹 덱), DP-02는 S + deck.headline_form,
    P0-16의 덱 규칙 다섯은 M1(한 장 한 메시지 DP-03 포함)."""
    deck = {rid: r for rid, r in records.items() if rid.startswith("DP-")}
    principles = yaml.safe_load((CORE / "deck" / "principles.yaml").read_text(encoding="utf-8"))["principles"]
    assert {p["id"] for p in principles} <= set(deck)
    for r in deck.values():
        assert r.scope.layer == "core" and set(r.scope.deliverables) == {"PPTX", "웹 덱"}, r.id
    assert deck["DP-02"].level == "S" and deck["DP-02"].threshold.get("form") == "tok.deck.headline_form"
    five = {"DP-03", "DP-20", "DP-21", "DP-22", "DP-23"}
    assert {rid for rid, r in deck.items() if r.level == "M1"} == five
    assert all("P0-16" in deck[i].alias for i in five)
    assert "QG-101" in deck["DP-20"].rel.refines
    tok = yaml.safe_load((CORE / "tokens_rules.yaml").read_text(encoding="utf-8"))["tokens"]
    form = next(t for t in tok if t["name"] == "deck.headline_form")
    assert form["value"] == "결론형" and form["rule"] == "DP-02"


# ── C.5 ⑧ 첫 풀이 단위 · ⑨ 결정된 경고 · ⑩ 디자인 확정 위임 · D.5 ──

def test_d_first_tokens_and_abbreviation_rules(records):
    """C.5 ⑧ — 첫 풀이 단위는 토큰 tok.terms.first_gloss_unit(본체 장), 정착 약어 목록은 tok.terms.no_gloss_list."""
    tok = {t["name"]: t for t in yaml.safe_load((CORE / "tokens_rules.yaml").read_text(encoding="utf-8"))["tokens"]}
    assert tok["terms.first_gloss_unit"]["value"] == "장"
    assert "NDVI" in tok["terms.no_gloss_list"]["value"]
    text = (PROMPTS / "abbreviation_rules.md").read_text(encoding="utf-8")
    assert "tok.terms.first_gloss_unit" in text and "tok.terms.no_gloss_list" in text
    assert "카드 내 **첫 등장 1회**" not in text
    assert records["QE-103"].threshold.get("unit") == "tok.terms.first_gloss_unit"


def test_d3_design_rules_are_decided_warnings(records):
    """C.5 ⑨ — 디자인·조판·덱 렌더 실측 M1은 결정된 경고(사용자 결정), Q8-064의 아래 층 덮기는 S 규칙이라 예외 불필요."""
    for rid in ("QG-101", "QG-103", "QG-104", "QG-105", "QG-106", "QG-107", "QG-108", "QG-109", "DP-20"):
        d = records[rid].enforcement.decided
        assert records[rid].level == "M1" and d is not None and d.action == "경고" and "C.5 ⑨" in d.ref, rid
    assert records["Q8-064"].level == "S"


def test_f3_w212_and_procedure_rules(records):
    """C.5 ⑩ — 디자인 확정 위임은 W-312(설계 W-212, 등급 M1) 그대로: 인쇄본·표지는 메인 세션, 덱은 사용자가 확정.
    ⑤ W-313(설계 W-213, 등급 S) 절 설계 기록."""
    w212 = records["W-312"]
    assert w212.level == "M1" and "메인 세션" in w212.statement and "사용자" in w212.statement
    assert records["W-313"].level == "S"


D5 = {
    "QD-101": "M1", "Q1-025": "M1", "QD-103": "M1", "QD-104": "M1", "Q1-033": "M1", "QD-106": "M1",
    "QD-107": "M1", "QD-108": "M1", "QD-109": "M1",
    "QC-101": "M1", "QC-102": "M1", "QC-103": "M1", "QC-104": "S", "QC-105": "M1", "QC-106": "S", "QC-107": "M1",
    "QA-101": "M1", "Q2-016": "M1", "QA-103": "M1", "QA-110": "S", "QB-101": "M1", "QB-102": "M1",
    "Q5-055": "M1", "Q5-004": "M1", "QE-103": "M1", "QE-104": "M1",
    # QE-118(문단 길이) 자리는 이미 M1인 Q5-004(문장·문단 길이)가 맡아 S 중복 규칙을 두지 않는다
    **{f"QE-{n}": "S" for n in range(110, 120) if n != 118},
    "QF-007": "M1", "QF-008": "MAY", "QF-009": "S", "QF-010": "M1", "QF-011": "M1", "QF-012": "M1", "QF-013": "M1",
    "QG-101": "M1", "QG-102": "S", **{f"QG-{n}": "M1" for n in range(103, 110)},
    "W-301": "M1", "W-302": "M1", "W-303": "M1", "W-304": "M1", "W-310": "M1", "W-311": "M1", "W-312": "M1",
    "W-313": "S", "W-314": "S",
}


def test_d5_named_rules_registered(records):
    """D.5 — 헌장을 받치는 이름 규칙(기존 id 우선: QD-102=Q1-025 · QD-105=Q1-033 · QA-102=Q2-016 ·
    QE-101=Q5-055 · QE-102=Q5-004). 설계가 이름을 댄 M1은 active(D.6 ①), 본체 M1 상한 60(헌장 밖)."""
    assert {k: records[k].level for k in D5 if k in records} == D5
    assert "QE-118" not in records
    for rid, lv in D5.items():
        r = records[rid]
        if lv == "M1" and rid != "QC-105":
            assert r.lifecycle.status == "active", rid
            assert any(h.decided_by == "사용자" and "E28" in h.origin for h in r.history), rid
    assert records["QC-105"].lifecycle.status == "trial"
    m1 = [r for r in records.values() if r.level == "M1" and ch.part_of(r.id) is None]
    assert len(m1) <= 60, len(m1)
    for r in records.values():
        for a in r.alias:
            assert re.fullmatch(r"P0-\d{2}", a), (r.id, a)   # 공개 alias는 옛 P0 번호만
