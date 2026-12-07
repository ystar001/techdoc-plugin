"""KeyRef 정규화 — 조용히 버리지 않음 (v1.10.2 — F55·F61·F78)."""
from techdoc_core.keyref_normalize import normalize_keyref
from techdoc_core.schemas import KeyRefSchema


def _minimal(**kw):
    d = {"id": "REF-001", "category": "학술", "source": "출처", "year": 2020,
         "title": "제목", "reliability": "확인됨"}
    d.update(kw)
    return d


def test_key_numbers_dict_is_stringified():
    d, notes = normalize_keyref({"key_numbers": [{"ISO 11783 유지": "TC23/SC19"}, "30%"]})
    assert d["key_numbers"] == ["ISO 11783 유지: TC23/SC19", "30%"]
    assert len(notes) == 1


def test_reliability_alias_mapped():
    d, _ = normalize_keyref({"reliability": "교차확인필요"})
    assert d["reliability"] == "단일출처"


def test_unknown_reliability_demoted_not_dropped():
    d, notes = normalize_keyref({"reliability": "애매함"})
    assert d["reliability"] == "미확인"
    assert "애매함" in notes[0]


def test_valid_data_untouched_and_input_not_mutated():
    src = _minimal(key_numbers=["a"])
    d, notes = normalize_keyref(src)
    assert d == src and notes == []
    src2 = {"key_numbers": [{"k": "v"}]}
    normalize_keyref(src2)
    assert src2 == {"key_numbers": [{"k": "v"}]}


def test_year_numeric_string_coerced():
    d, _ = normalize_keyref({"year": "1985"})
    assert d["year"] == 1985


def test_keyref_accepts_pre_1990_year():
    KeyRefSchema(**_minimal(year=1985))


# 실데이터 회귀에서 남은 skip: category 이탈값 37건 · key_numbers None 8건
def test_category_alias_mapped():
    d, _ = normalize_keyref({"category": "정부보고서"})
    assert d["category"] == "정부공공"
    d, _ = normalize_keyref({"category": "법령·고시"})
    assert d["category"] == "정부공공"


def test_unknown_category_demoted_to_other():
    d, notes = normalize_keyref({"category": "블로그"})
    assert d["category"] == "기타"
    assert "블로그" in notes[0]


def test_key_numbers_none_becomes_empty_list():
    d, notes = normalize_keyref({"key_numbers": None})
    assert d["key_numbers"] == []
    assert notes


def test_year_nd_is_not_invented():
    """연도를 지어내지 않는다 — v1.13 k9(검증 V-87)부터 「n.d.」·「미상」은 연도 미상(None)으로 읽혀 참고문헌에 남는다
    (옛: 검증 실패로 skip·종료 코드 2)."""
    for raw in ("n.d.", "미상", "연도 미상", ""):
        d, notes = normalize_keyref({"year": raw})
        assert d["year"] is None and notes, raw
    assert KeyRefSchema(**_minimal(year=None)).year is None
    assert KeyRefSchema(**{k: v for k, v in _minimal().items() if k != "year"}).year is None


def test_k9_verified_forms():
    """확인 수준 — QD-101 예시 꼴 {level, locator}는 두 칸으로, 별칭은 바꾸고 모르는 값은 미확인으로(버리지 않음)."""
    d, notes = normalize_keyref({"verified": {"level": "원문", "locator": "12쪽 표 3"}})
    assert (d["verified"], d["locator"]) == ("원문", "12쪽 표 3") and notes
    assert normalize_keyref({"verified": "abstract"})[0]["verified"] == "초록"
    d, notes = normalize_keyref({"verified": "읽은 듯"})
    assert d["verified"] == "미확인" and "읽은 듯" in notes[0]
    d, notes = normalize_keyref({"verified": "원문", "source_kind": "학술"})
    assert notes == []
    ref = KeyRefSchema(**_minimal(**normalize_keyref({"verified": {"level": "초록"}})[0]))
    assert ref.verified == "초록"


def test_k9_as_of_and_source_kind():
    """기준 시점은 YYYY·YYYY-MM으로, 읽을 수 없는 꼴은 비우고 알린다. 자료 종류 별칭·모르는 값은 기타."""
    assert normalize_keyref({"as_of": "2024년 6월"})[0]["as_of"] == "2024-06"
    assert normalize_keyref({"as_of": "2024.6"})[0]["as_of"] == "2024-06"
    assert normalize_keyref({"as_of": 2023})[0]["as_of"] == "2023"
    d, notes = normalize_keyref({"as_of": "작년 여름"})
    assert d["as_of"] == "" and "작년 여름" in notes[0]
    # Fix round 1(리뷰 Minor 6) — 달이 범위 밖이면 해만 남기지 않고 비운다(읽을 수 없는 꼴)
    for bad in ("2024-13", "2024년 0월"):
        d, notes = normalize_keyref({"as_of": bad})
        assert d["as_of"] == "" and bad in notes[0], bad
    assert normalize_keyref({"source_kind": "논문"})[0]["source_kind"] == "학술"
    assert normalize_keyref({"source_kind": "블로그"})[0]["source_kind"] == "기타"
    ref = KeyRefSchema(**_minimal(as_of="2024-06", source_kind="협동지도"))
    assert (ref.as_of, ref.source_kind) == ("2024-06", "협동지도")
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        KeyRefSchema(**_minimal(as_of="2024-13"))
