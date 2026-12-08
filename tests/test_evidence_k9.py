"""근거 대조 (v1.13 k9+s3) — KeyRef 확인 수준·기준 시점·연도 미상, 원고 수치 ↔ 발췌 V107, key_numbers ↔ 발췌 V108.

고정물은 모두 새로 지은 합성 글이다(시리즈 원고·트랙 산출물 아님). 옛 KeyRef 묶음(`fixtures/k9_old_keyref`)의
기대 결과는 고치기 전 코드(4315b9a)로 뜬 스냅숏이다 — 새 칸이 없는 KeyRef의 참고문헌·인용 렌더가 바뀌지 않는다
(전역 제약 Review Focus 4).
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from scripts.build_reflist import build_reflist
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.keyref_normalize import normalize_keyref, split_keyref
from techdoc_core.qc.engine import run_selftests
from techdoc_core.qc.registry import RECORD_KIND, REGISTRY, sample_model
from techdoc_core.renderers.cite import CiteIndex
from techdoc_core.rules import review_facts as rf
from techdoc_core.schemas import KeyRefSchema

FIX = Path(__file__).parent / "fixtures" / "k9_old_keyref"


def _write_ref(d: Path, rid: str, *, excerpt: str, key_numbers: list[str] | None = None, extra: str = "",
               year: str = "2022", institution: str = "가상 연구소") -> None:
    d.mkdir(parents=True, exist_ok=True)
    kn = json.dumps(key_numbers or [], ensure_ascii=False)
    (d / f"{rid}.md").write_text(
        f"---\nid: {rid}\ncategory: 학술\nsource: 가상 출처\ninstitution: {institution}\nauthors: []\n"
        f"year: {year}\ntitle: 시험 자료 {rid}\nexcerpt: {json.dumps(excerpt, ensure_ascii=False)}\n"
        f"key_numbers: {kn}\nreliability: 확인됨\n{extra}---\n\n메모\n", encoding="utf-8")


def _model(tmp_path: Path, body: str):
    from techdoc_core.qc.gates.evidence import load_keyref_views

    m = sample_model(cards={"1.1": {"sections": {"s1": {"title": "시험", "body": body}}}})
    return replace(m, keyrefs=load_keyref_views(tmp_path / "KeyRef"))


def _fails(out) -> list:
    return [f for f in out.findings if f.kind != RECORD_KIND]


def _records(out) -> list:
    return [f for f in out.findings if f.kind == RECORD_KIND]


def _refs_fixture(tmp_path: Path) -> None:
    _write_ref(tmp_path / "KeyRef", "REF-001",
               excerpt="토양 수분 기준 제어구의 관수량은 시간 기준 제어구보다 18.5% 적었고, 두 해 평균 수량은 "
                       "4,200 kg이었다.",
               key_numbers=["관수량 18.5% 절감", "절감 폭 11.0~26.9%"])


# ── 옛 KeyRef 호환 (Review Focus 4) ──

def test_k9_old_keyref_reads_as_unverified():
    """새 칸이 없는 옛 KeyRef → 오류 없이 verified == 미확인, 기준 시점·종류는 빈 값."""
    from techdoc_core.qc.gates.evidence import load_keyref_views

    for p in sorted((FIX / "KeyRef").glob("*.md")):
        fm, _body = split_keyref(p.read_text(encoding="utf-8"))
        norm, _notes = normalize_keyref(fm)
        ref = KeyRefSchema(**norm)
        assert ref.verified == "미확인" and ref.as_of == "" and ref.source_kind == ""
        assert isinstance(ref.year, int)  # 정수 연도·숫자 글 연도 모두 그대로 읽힌다
    views = load_keyref_views(FIX / "KeyRef")
    assert sorted(views) == ["REF-001", "REF-002", "REF-003"]
    assert {v.verified for v in views.values()} == {"미확인"}


def test_k9_view_verified_normalized(tmp_path):
    """Fix round 1(리뷰 Minor 5) — 보기의 확인 수준은 정규화한 값(별칭·{level} 꼴·모르는 값)."""
    from techdoc_core.qc.gates.evidence import load_keyref_views

    d = tmp_path / "KeyRef"
    _write_ref(d, "REF-001", excerpt="a", extra="verified: abstract\n")
    _write_ref(d, "REF-002", excerpt="b", extra="verified: {level: 원문, locator: 3쪽}\n")
    _write_ref(d, "REF-003", excerpt="c", extra="verified: 읽은 듯\n")
    views = load_keyref_views(d)
    assert [views[r].verified for r in ("REF-001", "REF-002", "REF-003")] == ["초록", "원문", "미확인"]


def test_k9_reflist_unchanged_for_old_keyref():
    """옛 KeyRef 묶음의 build_reflist 결과·인용 렌더(괄호 인용·참고문헌 HTML·MD)가 고치기 전 스냅숏과 같다."""
    from scripts.dedupe_keyref import find_candidates

    r = build_reflist(FIX / "KeyRef")
    expected = json.loads((FIX / "expected_reflist.json").read_text(encoding="utf-8"))
    assert json.loads(json.dumps(r, ensure_ascii=False)) == expected
    c = CiteIndex(r["refs"])
    ids = ["REF-001", "REF-002", "REF-003"]
    got = "\n=====\n".join([c.label(ids), c.references_html(ids), c.references_md(ids)])
    assert got.rstrip("\n") == (FIX / "expected_render.txt").read_text(encoding="utf-8").rstrip("\n")
    assert find_candidates(FIX / "KeyRef") == []  # dedupe_keyref도 옛 묶음을 그대로 읽는다


def test_k9_year_unknown_renders(tmp_path):
    """year: null(또는 「미상」) → 참고문헌에서 빠지지 않고 인용 「(지은이, 연도 미상)」, 참고문헌도 같은 표기."""
    d = tmp_path / "KeyRef"
    _write_ref(d, "REF-001", excerpt="안내 글", year="null", institution="가상 농촌청")
    _write_ref(d, "REF-002", excerpt="안내 글 둘", year="미상", institution="가상 도청")
    r = build_reflist(d)
    assert r["_meta"]["skipped"] == 0 and r["total_refs"] == 2
    assert [x["year"] for x in r["refs"]] == [None, None]
    c = CiteIndex(r["refs"])
    assert c.label(["REF-001"]) == "(가상 농촌청, 연도 미상)"
    assert "가상 농촌청. (연도 미상)." in c.references_md(["REF-001"])
    assert "(연도 미상)" in c.references_html(["REF-001"])


def test_k9_new_fields_kept_and_shown_same_phrase(tmp_path):
    """새 칸(확인 수준·기준 시점·자료 종류)은 reference_list에 실리고, 참고문헌 웹북(HTML)·MD가 같은 문구로 보인다."""
    d = tmp_path / "KeyRef"
    _write_ref(d, "REF-001", excerpt="값 18.5%",
               extra="verified: 원문\nlocator: 12쪽 표 3\nas_of: 2024-06\nsource_kind: 협동지도\n")
    r = build_reflist(d)
    ref = r["refs"][0]
    assert (ref["verified"], ref["locator"], ref["as_of"], ref["source_kind"]) == ("원문", "12쪽 표 3", "2024-06", "협동지도")
    c = CiteIndex(r["refs"])
    phrase = "확인 수준: 원문 · 기준 시점: 2024-06"
    assert phrase in c.references_html(["REF-001"])
    assert phrase in c.references_md(["REF-001"])


# ── V107 원고 수치 ↔ 인용 REF 발췌 ──

def test_v107_number_not_in_excerpt_flagged(tmp_path):
    _refs_fixture(tmp_path)
    out = REGISTRY["V107"](_model(tmp_path, "절감 폭은 11.0~26.9%로 보고되었다 [REF-001]."))
    fails = _fails(out)
    assert len(fails) == 1
    assert "발췌에 없음(key_numbers에만)" in fails[0].msg and "독자가 되짚을 수 없음" in fails[0].msg
    assert "11.0" in fails[0].msg and fails[0].loc.startswith("1.1")


def test_v107_number_nowhere_flagged(tmp_path):
    _refs_fixture(tmp_path)
    fails = _fails(REGISTRY["V107"](_model(tmp_path, "관수량은 23% 줄었다 [REF-001].")))
    assert len(fails) == 1 and "근거에 없는 값" in fails[0].msg and "23%" in fails[0].msg


def test_v107_number_in_excerpt_passes(tmp_path):
    _refs_fixture(tmp_path)
    out = REGISTRY["V107"](_model(tmp_path, "관수량은 18.5% 줄었고 평균 수량은 4200 kg이었다 [REF-001]."))
    assert _fails(out) == [] and out.targets_read == 1


def test_v107_calculated_marker_passes(tmp_path):
    """셈한 값 표지 「(…에서 셈함)」·「(…에서 환산)」·「(계산: …)」가 있는 문장은 대조하지 않는다(citation_rules 꼴)."""
    _refs_fixture(tmp_path)
    for body in ("한 해 평균으로는 약 2,100 kg이다(두 해 값에서 셈함) [REF-001].",
                 "1헥타르로는 약 42,000 kg이다(면적 값에서 환산) [REF-001].",
                 "줄어든 비율은 약 81.5%다(계산: 100-18.5) [REF-001]."):
        assert _fails(REGISTRY["V107"](_model(tmp_path, body))) == [], body
    # 표지가 없으면 잡는다
    assert _fails(REGISTRY["V107"](_model(tmp_path, "한 해 평균으로는 약 2,100 kg이다 [REF-001].")))


def test_v107_calc_marker_reaches_write_brief():
    """셈한 값 표지 꼴은 citation_rules(작성 지시)와 작성 단계 brief(QD-108 예)에 실리고, V107이 그 꼴을 알아본다."""
    from techdoc_core.qc.gates.evidence import CALC_MARK
    from techdoc_core.rules.compile import build_brief

    form = "(두 값에서 셈함) [REF-003]."
    rules_md = (Path(__file__).parents[1] / "prompts" / "_shared" / "citation_rules.md").read_text(encoding="utf-8")
    assert form in rules_md and "V107" in rules_md
    brief = build_brief("write", layers=[("core", core_bundle_dir())]).text
    assert "QD-108" in brief and form in brief
    assert CALC_MARK.search("값은 약 7분의 1이다" + form)


def test_v107_proper_noun_record_only(tmp_path):
    """발췌에 없는 지명은 「발췌에 없는 고유명사 후보」 기록 목록에만 — fail 건수 0."""
    _refs_fixture(tmp_path)
    out = REGISTRY["V107"](_model(tmp_path, "가상군 시험포에서 관수량이 18.5% 줄었다 [REF-001]."))
    assert _fails(out) == []
    recs = _records(out)
    assert len(recs) == 1 and "고유명사 후보" in recs[0].msg and "가상군" in recs[0].msg


def test_v107_uncited_sentence_not_checked(tmp_path):
    """인용 없는 문장의 수치는 이 게이트 몫이 아니다 · 문서 번호(표·그림·절)·REF 번호·한 자리 수는 대조하지 않는다."""
    _refs_fixture(tmp_path)
    body = "관수량은 23% 줄었다. 표 3-12와 4.5절에서 보듯 관수량은 18.5% 줄었다 [REF-001]."
    assert _fails(REGISTRY["V107"](_model(tmp_path, body))) == []


def test_v107_cite_grammar_same_as_renderer(tmp_path):
    """v1.13 최종 리뷰 I-1 — V107의 인용 판정은 렌더러 인용 문법(`cite.citation_tokens`)과 같다.
    줄여 쓴 목록의 뒤 번호(「[REF-136·144]」의 144)·범위 끝 번호는 값이 아니고(오탐), 범위·줄여 쓴 목록·괄호 안 맨 번호·
    서술형 주어로 부른 문장도 대조한다(미검출)."""
    from techdoc_core.qc.gates.evidence import cited, values

    _refs_fixture(tmp_path)
    d = tmp_path / "KeyRef"
    for rid in ("REF-002", "REF-003", "REF-023", "REF-136", "REF-144", "REF-205", "REF-206", "REF-207", "REF-208"):
        _write_ref(d, rid, excerpt="다른 자료의 글이다.", year="2019")
    # 인용 id — 렌더러와 같게 펼친다
    assert cited("값 [REF-001] [REF-136·144].") == ["REF-001", "REF-136", "REF-144"]
    assert cited("값 [REF-001, REF-136·144].") == ["REF-001", "REF-136", "REF-144"]
    assert cited("값 [REF-205~208].") == ["REF-205", "REF-206", "REF-207", "REF-208"]
    assert cited("값이 줄었다(REF-001).") == ["REF-001"]
    assert cited("REF-023은 값이 줄었다고 했다.") == ["REF-023"]
    # 인용 번호는 값이 아니다
    for s in ("관수량은 18.5% 줄었다 [REF-001] [REF-136·144].", "값 [REF-205~208].", "값 [REF-001, REF-136·144].",
              "REF-023은 값을 냈다."):
        assert [v for _r, v, _u in values(s)] == ([] if "18.5" not in s else ["18.5"]), s
    # 오탐 — 줄여 쓴 목록의 뒤 번호 144를 원고 수치로 읽지 않는다
    out = REGISTRY["V107"](_model(tmp_path, "관수량은 18.5% 줄었다 [REF-001] [REF-136·144]."))
    assert _fails(out) == [] and out.targets_read == 1
    # 미검출 — 인용으로 읽어 대조한다
    for body in ("관수량은 23% 줄었다 [REF-205~208].", "관수량은 23% 줄었다 [REF-001, REF-136·144].",
                 "관수량은 23% 줄었다 [REF-001~003].", "관수량은 23% 줄었다(REF-001).",
                 "REF-023은 관수량이 23% 줄었다고 보고했다."):
        fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
        assert len(fails) == 1 and "근거에 없는 값" in fails[0].msg and "23%" in fails[0].msg, body
        assert not re.search(r"(?<![\d.])(?:001|003|023|136|144|205|208)(?![\d.])", fails[0].msg.split("(")[0]), body


def test_v107_source_description_paren_not_values(tmp_path):
    """최종 리뷰 I-1 고침 — 번호 바로 뒤 괄호(출처 설명 「REF-001(학술지 15권 43122, 2022년): …」)는 렌더러가 인용 표기로
    바꾸는 서지 글이라 값으로 대조하지 않는다. 쌍점 뒤 본문 값은 대조한다(M3 대표 회귀 표본에서 다시 지은 합성 글)."""
    _refs_fixture(tmp_path)
    ok = "REF-001(가상 학술지 15권 43122, arXiv 2306.08715, 2022년): 관수량은 18.5% 줄었다."
    assert _fails(REGISTRY["V107"](_model(tmp_path, ok))) == []
    fails = _fails(REGISTRY["V107"](_model(tmp_path, "REF-001(가상 학술지 15권, 2022년): 관수량은 23% 줄었다.")))
    assert len(fails) == 1 and "근거에 없는 값: 23%" in fails[0].msg


def test_v107_measured_false_positive_forms(tmp_path):
    """정본 측정에서 나온 오탐 꼴(합성 글로 다시 지음) — 괄호·조사 앞 절 번호, 부호를 말로 쓴 값, 만 단위 합성 수,
    약어 뒤 영문 풀이·「반드시」 같은 흔한 낱말은 지적·기록하지 않는다."""
    d = tmp_path / "KeyRef"
    _write_ref(d, "REF-001", excerpt="관수량은 12.8% 줄었다. 농가 수는 999,000가구였다.")
    body = ("관수 장벽(3.2)은 규모에서 온다 [REF-001]. 3.2에서 본 장벽은 비용이다 [REF-001]. "
            "관수량 변화는 -12.8%였다 [REF-001]. 농가는 99만 9,000가구였다 [REF-001]. "
            "물 관리(IWM, Integrated Water Management)는 반드시 필요하다 [REF-001]. "
            "| 기간 | 2022~27 | 5월 10일 이앙 | [REF-001] |")  # 시작 연도 2022는 KeyRef 연도 칸에 있다
    out = REGISTRY["V107"](_model(tmp_path, body))
    assert _fails(out) == [] and _records(out) == []


def test_v107_section_ref_rule_keeps_data_values(tmp_path):
    """Fix round 1(리뷰 Important 1) — 절 번호로 빼는 꼴은 괄호 속 번호 하나·「3.2에서 본/보듯」·「3.2절」뿐.
    「A에서 B로」의 A, 괄호 속 통계값, 「12.5의」 같은 데이터 값은 대조한다."""
    _refs_fixture(tmp_path)
    for body, val in (("토양 pH는 5.5에서 6.5로 올랐다 [REF-001].", "5.5"),
                      ("결정계수가 높았다(R² 0.92) [REF-001].", "0.92"),
                      ("상관은 높았다(r=0.85) [REF-001].", "0.85"),
                      ("12.5의 비율로 줄었다 [REF-001].", "12.5")):
        fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
        assert len(fails) == 1 and "근거에 없는 값" in fails[0].msg and val in fails[0].msg, body
    for body in ("관수 장벽(3.2)은 비용이다 [REF-001].", "3.2에서 본 장벽은 비용이다 [REF-001].",
                 "3.2에서 보듯 장벽은 비용이다 [REF-001].", "3.2절의 장벽은 비용이다 [REF-001]."):
        assert _fails(REGISTRY["V107"](_model(tmp_path, body))) == [], body


def test_v107_doc_numbers_lists_and_named_ids(tmp_path):
    """v1.13 판 끝 대표 회귀 — 목록·범위로 쓴 절·장 번호(「3.1·3.2절」·「3.1~3.3절」·「2.4·7·8장」)의 앞 번호, 붙임표로
    이은 이름 속 번호(「ABC-56」·「COVID-19」), 영문 문서·표준 번호(「Table 22」·「Paper 56」·
    「ISO 14046」)는 데이터 값이 아니다. 데이터 값(붙임표 없는 「pH 5.5」·「-12.8%」)은 그대로 대조한다."""
    _refs_fixture(tmp_path)
    for body in ("토양 측 추정(3.1·3.2절)과 견준다 [REF-001].", "3.1~3.3절이 신호 하나로 정한다 [REF-001].",
                 "수원 계측은 2.4·7·8장과 함께 본다 [REF-001].", "ABC-56은 식을 정했다 [REF-001].",
                 "COVID-19 뒤 수요가 바뀌었다 [REF-001].", "기준은 Paper 56 Table 22의 값이다 [REF-001].",
                 "지표는 ISO 14046을 따른다 [REF-001]."):
        assert _fails(REGISTRY["V107"](_model(tmp_path, body))) == [], body
    for body, val in (("토양 pH 5.5에서 시작했다 [REF-001].", "5.5"), ("관수량 변화는 -23.5%였다 [REF-001].", "23.5")):
        fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
        assert len(fails) == 1 and val in fails[0].msg, body


@pytest.mark.parametrize("body,vals", [
    # 문서·표준 번호 뒤 쉼표로 이은 값은 목록이 아니다(리뷰 I-1)
    ("기준은 Table 22, 22 mm다 [REF-001].", ["22mm"]),
    ("Fig. 3, 45%가 줄었다 [REF-001].", ["45%"]),
    ("ISO 14046, 12% 감소다 [REF-001].", ["12%"]),
    ("Section 4, 35 kPa다 [REF-001].", ["35"]),
    ("Eq. 7, 0.408이다 [REF-001].", ["0.408"]),
    ("Paper 56 Table 22, 1.0~2.0 m다 [REF-001].", ["1.0", "2.0m"]),
    # 단위·한 글자 뒤 붙임표는 범위·값이다
    ("깊이는 20cm-40cm다 [REF-001].", ["20cm", "40cm"]),
    ("10mm-25mm 강우다 [REF-001].", ["10mm", "25mm"]),
    ("깊이는 20 cm-40 cm다 [REF-001].", ["20cm", "40cm"]),
    ("토양은 pH-5.5다 [REF-001].", ["5.5"]),
    ("상관은 R-0.85다 [REF-001].", ["0.85"]),
    # 「장·절·쪽」 뒤에 한글이 이어지면 단위가 아니다
    ("2021~2025 장기 관측이다 [REF-001].", ["2021", "2025"]),
    ("2025·2030 장기 목표다 [REF-001].", ["2025", "2030"]),
    ("30, 40 장비를 쓴다 [REF-001].", ["30", "40"]),
    ("관수량 20~30 절감이다 [REF-001].", ["20", "30"]),
])
def test_v107_doc_number_exclusion_keeps_data_values(tmp_path, body, vals):
    """리뷰 I-1 — 문서·표준 번호와 절·장 번호 목록 제외는 그 토큰에만 걸리고, 쉼표 뒤 값·단위 붙임표 범위·「장기·절감」
    앞 값은 대조한다."""
    _refs_fixture(tmp_path)
    fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
    assert len(fails) == 1, body
    for v in vals:
        assert re.search(rf"(?<![\d.]){re.escape(v)}(?![\d.])", fails[0].msg), (body, v, fails[0].msg)


def test_v107_calc_marker_narrow(tmp_path):
    """Fix round 1(리뷰 Minor 1) — 셈한 값 표지는 정한 꼴(「…에서 셈함·계산·환산」·「계산:」)만. 「계산」 낱말이 든
    다른 괄호는 표지가 아니다."""
    _refs_fixture(tmp_path)
    for body in ("관수량은 23% 줄었다(계산 방식은 원문 따름) [REF-001].",
                 "관수량은 23% 줄었다(연간 환산 기준) [REF-001]."):
        fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
        assert len(fails) == 1 and "근거에 없는 값" in fails[0].msg, body


def test_v107_table_rows_with_citation_checked(tmp_path):
    """인용이 붙은 표 줄도 대조한다(독자에게 보이는 값) — 머리줄·구분줄·인용 없는 줄·코드 펜스 속 표는 보지 않는다."""
    _refs_fixture(tmp_path)
    body = ("| 항목 | 값 |\n|---|---|\n| 관수량 절감 | 18.5% [REF-001] |\n| 절감 폭 | 11.0~26.9% [REF-001] |\n"
            "| 다른 값 | 77% |\n\n```\n| 펜스 | 55% [REF-001] |\n```\n")
    fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
    assert len(fails) == 1 and "key_numbers에만" in fails[0].msg and fails[0].loc.endswith(":4")


def test_v107_short_year_with_apostrophe_v94(tmp_path):
    """검증 V-94 — 발췌의 짧은 연도 「'20~'22」(따옴표 U+2019 또는 U+0027)는 원고 「2020~2022년」과 같은 연도다."""
    d = tmp_path / "KeyRef"
    for rid, ex in (("REF-001", "’20~’22 시범사업으로 관수 기기를 보급했다."),  # noqa: RUF001
                    ("REF-002", "'22~'25 확산 단계에서 보급 농가를 늘린다.")):
        _write_ref(d, rid, excerpt=ex, year="2024")
    body = ("2020~2022년 시범사업으로 관수 기기를 보급했다 [REF-001]. "
            "2022~2025년 확산 단계에서 보급 농가를 늘린다 [REF-002].")
    assert _fails(REGISTRY["V107"](_model(tmp_path, body))) == []
    # 원고 쪽 짧은 연도도 같은 연도로 읽는다
    _write_ref(d, "REF-003", excerpt="2020년부터 2022년까지 시범사업을 했다.", year="2024")
    assert _fails(REGISTRY["V107"](_model(tmp_path, "’20~’22 시범사업을 했다 [REF-003]."))) == []  # noqa: RUF001


def test_v107_short_year_no_new_misses_v94(tmp_path):
    """V-94 — 짧은 연도 표지(따옴표 U+2019·U+0027)가 없는 두 자리 수는 연도로 늘리지 않고, 발췌에 없는 연도는 여전히 잡는다."""
    d = tmp_path / "KeyRef"
    _write_ref(d, "REF-001", excerpt="시범사업에 농가 20곳이 참여했다.", year="2024")
    fails = _fails(REGISTRY["V107"](_model(tmp_path, "2020년 시범사업에 참여했다 [REF-001].")))
    assert len(fails) == 1 and "2020" in fails[0].msg
    _write_ref(d, "REF-002", excerpt="’21 시범사업에 참여했다.", year="2024")  # noqa: RUF001
    fails = _fails(REGISTRY["V107"](_model(tmp_path, "2020년 시범사업에 참여했다 [REF-002].")))
    assert len(fails) == 1 and "2020" in fails[0].msg
    # 따옴표로 감싼 수량 「'20곳'」은 연도가 아니다 — 발췌 「2020년」으로 통과시키지 않는다
    _write_ref(d, "REF-003", excerpt="2020년 시범사업이 시작됐다.", year="2024")
    fails = _fails(REGISTRY["V107"](_model(tmp_path, "농가 '20곳'이 참여했다 [REF-003].")))
    assert len(fails) == 1 and "20" in fails[0].msg
    # V-94 리뷰 Minor 1 —바로 붙은 한글 단위·세는 말(「'20대'」·「'15세'」·「'30만 원'」)도 연도가 아니다
    for body in ("농가는 '20대'가 많았다 [REF-003].", "참여자는 '15세' 이상이다 [REF-003].",
                 "지원금은 '30만 원'이다 [REF-003]."):
        fails = _fails(REGISTRY["V107"](_model(tmp_path, body)))
        assert len(fails) == 1 and "2020" not in fails[0].msg and "2015" not in fails[0].msg, body
    # 따옴표 붙은 「'20년」(U+2019)은 연도
    assert _fails(REGISTRY["V107"](_model(tmp_path, "’20년 시범사업이 시작됐다 [REF-003]."))) == []  # noqa: RUF001


def test_v107_short_year_message_shows_original_v94(tmp_path):
    """V-94 리뷰 Minor 2 —지적 메시지는 원고에 적힌 짧은 연도(U+2019 따옴표 + 21)를 함께 보여 준다(원고에서 찾을 수 있게)."""
    _write_ref(tmp_path / "KeyRef", "REF-001", excerpt="2020년 시범사업.", year="2024")
    fails = _fails(REGISTRY["V107"](_model(tmp_path, "’21 시범사업이다 [REF-001].")))  # noqa: RUF001
    assert len(fails) == 1 and "2021(’21)" in fails[0].msg  # noqa: RUF001


def test_v107_unknown_ref_skipped(tmp_path):
    """KeyRef가 없는 REF를 부른 문장은 판정하지 않는다(목록에 없는 인용은 V8 몫)."""
    _refs_fixture(tmp_path)
    assert _fails(REGISTRY["V107"](_model(tmp_path, "관수량은 23% 줄었다 [REF-009]."))) == []


def test_v107_clean_sample_passes(tmp_path):
    """모든 수치가 발췌에 있는 고정물 → V107·V108 지적 0 (Review Focus 3)."""
    d = tmp_path / "KeyRef"
    _write_ref(d, "REF-001", excerpt="관수량은 18.5% 적었고 수량은 4,200 kg이었다.", key_numbers=["관수량 18.5% 절감"])
    _write_ref(d, "REF-002", excerpt="2023년 조사에서 농가 120곳 가운데 37곳이 자동 관수를 썼다.",
               key_numbers=["자동 관수 농가 37곳(120곳 중)"], year="2023")
    body = ("토양 수분 기준 제어로 관수량이 18.5% 줄었다 [REF-001]. 수량은 4200 kg으로 유지되었다 [REF-001].\n\n"
            "2023년 조사에서 120곳 가운데 37곳이 자동 관수를 썼다 [REF-002]. 둘을 함께 보면 물 절감과 보급이 "
            "같이 가지 않는다 [REF-001][REF-002].")
    m = _model(tmp_path, body)
    assert _fails(REGISTRY["V107"](m)) == []
    assert REGISTRY["V108"](m).findings == []


def test_v107_reads_reference_list_when_no_keyref_folder():
    """KeyRef 폴더가 없으면 reference_list.json의 refs(발췌·key_numbers)로 대조한다."""
    from techdoc_core.qc.gates.evidence import views_from_references

    refs = [{"id": "REF-001", "title": "t", "year": 2020, "excerpt": "값은 18.5%였다.", "key_numbers": ["값 23%"]}]
    m = sample_model(cards={"1.1": {"sections": {"s": {"body": "값은 23%였다 [REF-001]."}}}}, references=refs)
    m = replace(m, keyrefs=views_from_references(refs))
    fails = _fails(REGISTRY["V107"](m))
    assert len(fails) == 1 and "key_numbers에만" in fails[0].msg


def test_v107_adapter_loads_keyref_folder(tmp_path):
    """qc 어댑터가 출력 폴더의 KeyRef/를 읽어 모델에 싣는다 — 없으면 None(대상 없음)."""
    from techdoc_core.qc.adapters import build_model
    from techdoc_core.qc.config import default_config

    out = tmp_path / "output"
    (out / "cards").mkdir(parents=True)
    (out / "cards" / "1.1_card.json").write_text(json.dumps(
        {"card_id": "1.1", "sections": {"s": {"title": "t", "body": "관수량은 23% 줄었다 [REF-001]."}}},
        ensure_ascii=False), encoding="utf-8")
    m0 = build_model(tmp_path, default_config(tmp_path))
    assert m0.keyrefs is None and REGISTRY["V107"](m0).targets_read == 0
    _refs_fixture(out)
    m = build_model(tmp_path, default_config(tmp_path))
    assert sorted(m.keyrefs) == ["REF-001"]
    assert len(_fails(REGISTRY["V107"](m))) == 1


# ── V108 key_numbers ↔ 발췌 ──

def test_v108_key_number_outside_excerpt(tmp_path):
    _refs_fixture(tmp_path)  # 「절감 폭 11.0~26.9%」는 발췌에 없다
    out = REGISTRY["V108"](_model(tmp_path, "본문"))
    assert out.targets_read == 1
    assert len(out.findings) == 1
    f = out.findings[0]
    assert "KeyRef/REF-001.md" in f.loc and "11.0~26.9%" in f.msg


def test_k9_gates_registered_warning_level():
    """V107·V108 — 본체 경고, 자기검사 표본 통과. 게이트 수 110."""
    specs = load_gate_specs([("core", core_bundle_dir())])
    for gid in ("V107", "V108"):
        assert specs[gid].level == "경고"
        assert len(REGISTRY[gid].samples) >= 2
        assert run_selftests({gid: REGISTRY[gid]}) == []
    assert len(specs) == 112  # v1.13 Task 4: V109·V110


# ── 검토 사실 추가 ↔ REF 확인 수준 ──

def _review_ref(tmp_path: Path, verified: str | None) -> Path:
    out = tmp_path / "out"
    extra = f"verified: {verified}\n" if verified else ""
    _write_ref(out / "KeyRef", "REF-023", excerpt="처리 지연은 12 ms였다.", extra=extra)
    return out


def _fact(checked: str = "원문") -> dict:
    return {"section_reviews": [], "card_reviews": [{"target_id": "1.1", "issues": [
        {"suggestion": "처리 지연 12 ms를 더한다 [REF-023].", "adds_fact": True, "checked": checked,
         "locator": "REF-023 4절 표 2"}]}]}


def test_k9_review_checked_above_verified_flagged(tmp_path):
    """검토 checked(원문)가 REF verified(초록·미확인)보다 높으면 「확인 수준 어긋남」."""
    for verified in ("초록", "미확인", "발췌만"):
        probs = rf.check_review(_fact("원문"), doc=_review_ref(tmp_path / verified, verified))
        assert len(probs) == 1 and "확인 수준 어긋남" in probs[0].message, verified
    assert rf.check_review(_fact("초록"), doc=_review_ref(tmp_path / "a", "초록")) == []
    assert rf.check_review(_fact("초록"), doc=_review_ref(tmp_path / "b", "원문")) == []
    assert rf.check_review(_fact("원문"), doc=_review_ref(tmp_path / "c", "원문")) == []
    # 칸이 없는 옛 KeyRef는 경과 1판 — 대조하지 않는다(막지 않음)
    assert rf.check_review(_fact("원문"), doc=_review_ref(tmp_path / "d", None)) == []
