"""F114 — V24 「보인다」 자칭 꼴 · V56 자기 선언 사전화 (v1.12-f13).

「보인다」는 추정 표현(「…로 보인다」·「…어 보인다」)이 대부분이라 동사 목록에 그냥 넣으면 오탐이 크다
(v1.11-c 판단). 주어가 자칭(「이 절은/장은/섹션은/문서는」)이고 같은 절(clause) 안에서 목적어를 받아
「…을/를 보인다」·「…는지 보인다」로 끝날 때만 잡는다. 합성 표본만(E17).
"""
import json

import techdoc_core.qc.gates  # noqa: F401
from techdoc_core.qc.registry import REGISTRY, sample_model

CAUGHT = [
    "이 절은 관측값이 어떻게 바뀌는지 보인다.",
    "이 장은 세 가지 사례를 보인다.",
    "이 섹션은 도구 배정의 근거를 보인다.",
    "이 문서는 두 방법의 차이를 보인다.",
    "이 장은 설계가 어디서 갈리는가를 보인다.",
    "이 절은 계산 사슬의 첫 고리만 보인다.",
    "이 장은 최고 수준의 정확도를 보인다.",
    "이 절은 참고 자료의 범위를 보인다.",
    "이 문서는 생산 구간 밖의 일도 보인다.",
]

# 추정 표현 20문 — 「…로 보인다」·「…어 보인다」·「…처럼/듯 보인다」. 자칭 주어(이 장은 …)가 있어도 추정이면 놓아 준다
ESTIMATION = [
    "수확량은 해마다 늘어날 것으로 보인다.",
    "이 장비는 내구성이 높은 것으로 보인다.",
    "원인은 관리 소홀로 보인다.",
    "이 값은 측정 오차로 보인다.",
    "두 지역의 차이는 토양 때문으로 보인다.",
    "이 절차는 현장에 맞지 않는 것으로 보인다.",
    "이 방법은 비용이 커 보인다.",
    "이 결과는 다소 낮아 보인다.",
    "이 시기의 생육은 늦어 보인다.",
    "이 문제는 쉽게 풀릴 것처럼 보인다.",
    "이 지역은 가뭄에 강한 듯 보인다.",
    "이 장은 비어 보인다.",
    "이 절은 다른 절보다 길어 보인다.",
    "이 섹션은 짧게 보인다.",
    "이 문서는 오래된 것으로 보인다.",
    "이 장의 결론은 타당한 것으로 보인다.",
    "이 문서는 표를 잘못 그린 것으로 보인다.",
    "이 절은 농가가 받아들이기 어려운 것으로 보인다.",
    "이 장에서는 효과가 크지 않은 것으로 보인다.",
    "이 섹션은 내용이 맞지 않아 보인다.",
]


def _v24(text, **kw):
    return REGISTRY["V24"](sample_model(tree={"a.md": text}, **kw)).findings


def test_f114_boinda_self_reference_caught():
    for s in CAUGHT:
        out = _v24(s + "\n")
        assert len(out) == 1, s
        assert "자칭 서술" in out[0].msg


def test_f114_boinda_estimation_not_flagged():
    hits = [s for s in ESTIMATION if _v24(s + "\n")]
    assert hits == []
    assert len(ESTIMATION) == 20


def test_f114_boinda_same_clause_only():
    """자칭 주어와 「보인다」 사이에 절이 끊기면(쉼표·「…고」·「…며」) 그 「보인다」의 주어가 아니다."""
    for s in ("이 절은 원리를 설명하고 시험 결과는 뚜렷한 경향을 보인다.",
              "이 장은 짧지만 그래프는 큰 차이를 보인다.",
              "이 섹션은 길며 표는 두 값을 보인다.",
              "이 문서는 2019년에 나왔다. 표는 세 지점을 보인다.",
              # 다른 주어·주제어가 끼면 그 「보인다」의 주어는 자칭이 아니다(f13 리뷰 1차)
              "이 문서가 다룬 품종은 높은 수량을 보인다.",
              # 「이 절에서는」은 장소 틀 — 주어는 뒤의 「국내 사례가」
              "이 절에서는 국내 사례가 높은 성장세를 보인다.",
              "이 장에서는 효과가 큰 품종이 높은 수량을 보인다."):
        assert _v24(s + "\n") == [], s


def test_f114_boinda_list_from_dict_and_config():
    """「보인다」 꼴은 사전 `clause_verbs`·`clause_nouns`에서 — 설정 `selfref_clause_verbs: []`이면 끔."""
    from techdoc_core.qc.dicts import load_dict

    d = load_dict("meta_self_reference.json", [])
    assert "보인다" in d["clause_verbs"]
    assert {"장", "절", "섹션", "문서"} <= set(d["clause_nouns"])
    off = _v24(CAUGHT[1] + "\n", extra={"prose": {"selfref_clause_verbs": []}})
    assert off == []


def test_f114_v56_patterns_from_dict(tmp_path):
    """V56 자기 선언 꼴은 층 사전 `self_declaration` — 아래 층이 통째로 바꾼다."""
    from techdoc_core.qc.dicts import load_dict

    core = load_dict("meta_self_reference.json", [])
    assert any("이 문서의" in p for p in core["self_declaration"])
    text = "이 책의 기여는 셋이다.\n\n이 문서의 독자는 농가다.\n"
    m = sample_model(tree={"a.md": text})
    assert [f.loc for f in REGISTRY["V56"](m).findings] == ["a.md:3"]  # 본체 사전
    (tmp_path / "dicts").mkdir()
    (tmp_path / "dicts" / "meta_self_reference.json").write_text(
        json.dumps({"self_declaration": ["이 책의 (?:기여|독자)"]}, ensure_ascii=False),
        encoding="utf-8")
    m = sample_model(tree={"a.md": text})
    m.layers = [("core", None), ("series", tmp_path)]
    assert [f.loc for f in REGISTRY["V56"](m).findings] == ["a.md:1"]


def test_f114_v56_dict_default_same_as_before():
    """본체 사전 기본은 v1.11 꼴 그대로 — 시리즈 V56 건수 불변."""
    for s in ("그것이 이 문서의 기여다", "이 문서의 독자는 농가다", "독자는 농가·기관·연구자 셋이다",
              "단계 구분은 이 문서의 해석이다", "배정은 이 문서의 판단이며 바뀔 수 있다",
              "요약에 그치지 않고 방법을 세운 것이 이 문서"):
        assert len(REGISTRY["V56"](sample_model(tree={"a.md": s + "\n"})).findings) == 1, s
    for s in ("이 문서는 농가를 대상으로 작성되었다", "단계 구분(이 문서의 정리)은 표와 같다"):
        assert REGISTRY["V56"](sample_model(tree={"a.md": s + "\n"})).findings == [], s


def test_f114_self_decl_fallback_matches_dict_default():
    from techdoc_core.qc.dicts import load_dict
    from techdoc_core.qc.gates.sentences import SELF_DECL

    assert SELF_DECL.pattern == "|".join(load_dict("meta_self_reference.json", [])["self_declaration"])


def test_f114_two_selfref_forms_same_place_counted_once():
    """자칭 서술 동사 꼴과 「보인다」 꼴이 같은 자칭 주어에서 둘 다 맞아도 지적 하나(F111)."""
    out = _v24("이 절은 경계를 다룬다는 근거를 보인다.\n")
    assert len(out) == 1
