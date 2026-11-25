"""용어 대장 초안 생성 (v1.12-e2 — F94 부분 대응). 합성 카드만 쓴다(분야 낱말 0)."""
import json

import yaml

from scripts.extract_glossary import build_terms_draft, main, write_terms_draft
from techdoc_core.qc.config import load_config
from techdoc_core.terms import TERMS_SCHEMA, load_terms

BODY_A = (
    "## 구성\n\n"
    "**섹션**은 문서의 큰 덩어리를 가리킨다. 섹션(절)마다 요약을 둔다.\n\n"
    "사물인터넷(IoT)은 흔하다. IoT 장비가 늘었다.\n"
)
BODY_B = (
    "절은 장 아래 번호 단위다. 데이터 세트와 데이터세트를 함께 쓴다.\n"
    "데이터세트가 크다. 섹션 둘을 비교한다.\n"
)


def _cards(tmp_path):
    d = tmp_path / "cards"
    d.mkdir()
    for name, body in (("a_card.json", BODY_A), ("b_card.json", BODY_B)):
        (d / name).write_text(
            json.dumps({"sections": {"s1": {"body": body}}}, ensure_ascii=False),
            encoding="utf-8")
    return tmp_path


def test_terms_draft_candidates(tmp_path):
    """F94 부분: 「섹션/절」 괄호 병기 쌍·띄어쓰기 변이 쌍·굵게 정의 자리·약어가 후보로 나온다."""
    draft = build_terms_draft(_cards(tmp_path))
    assert draft["schema"] == TERMS_SCHEMA
    pairs = {frozenset((p["a"], p["b"])): p for p in draft["draft"]["synonym_candidates"]}
    paren = pairs[frozenset(("섹션", "절"))]
    assert paren["basis"] == "paren" and paren["counts"]["섹션"] >= 3
    assert "a" in paren["cards"]
    assert frozenset(("데이터 세트", "데이터세트")) in pairs
    terms = {t["term"]: t for t in draft["terms"]}
    assert terms["섹션"]["defined_at"] == "a"
    assert terms["섹션"]["meaning"].startswith("문서의 큰 덩어리")
    assert "IoT" in terms and "사물인터넷" in terms["IoT"]["meaning"]
    # 초안은 후보다 — 버린 말을 스스로 정하지 않는다
    assert all(not t["rejected"] for t in draft["terms"])


def test_terms_draft_deterministic(tmp_path):
    root = _cards(tmp_path)
    a = write_terms_draft(root).read_bytes()
    b = write_terms_draft(root).read_bytes()
    assert a == b
    assert (root / "terms_draft.yaml").is_file()


def test_terms_draft_validates_against_schema(tmp_path):
    """초안 yaml은 e1 로더가 그대로 읽는다(형식 검증)."""
    root = _cards(tmp_path)
    path = write_terms_draft(root)
    (root / "techdoc.project.yaml").write_text(
        f"schema: techdoc-project/1\nterms: {path.name}\n", encoding="utf-8")
    book = load_terms(load_config(root))
    assert "섹션" in book.terms and book.terms["섹션"].meaning
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["schema"] == TERMS_SCHEMA


def test_terms_draft_cli(tmp_path):
    root = _cards(tmp_path)
    assert main(["--output", str(root), "--terms-draft"]) == 0
    assert (root / "terms_draft.yaml").is_file()
    # 카드 없는 폴더도 빈 초안으로 끝난다
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["--output", str(empty), "--terms-draft"]) == 0


# ── 검토 1차 수정 ──

def _one_card(tmp_path, body):
    d = tmp_path / "cards"
    d.mkdir(exist_ok=True)
    (d / "x_card.json").write_text(
        json.dumps({"sections": {"s": {"body": body}}}, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def _pairs(draft):
    return {frozenset((p["a"], p["b"])): p for p in draft["draft"]["synonym_candidates"]}


def test_terms_draft_spacing_one_syllable_and_multi_eojeol(tmp_path):
    """1음절 꼬리(스마트 팜)·3어절(국가 기술 표준)도 띄어쓰기 변이 — 붙인 꼴이 실제 쓰였을 때만."""
    root = _one_card(tmp_path, "스마트 팜이 있다. 스마트팜은 크다. 국가 기술 표준과 국가기술표준을 쓴다.\n"
                               "큰 것도 있다. 작은 일이다.")
    pairs = _pairs(build_terms_draft(root))
    assert frozenset(("스마트 팜", "스마트팜")) in pairs
    assert frozenset(("국가 기술 표준", "국가기술표준")) in pairs
    assert not any("큰 것" in k or "작은 일" in k for k in pairs)  # 붙인 꼴이 없으면 안 낸다


def test_terms_draft_abbr_two_glosses_unconfirmed(tmp_path):
    """같은 약어에 한글 풀이가 둘이면 뜻 미확정 + 풀이를 증거로, 한글(약어) 쌍을 같은 뜻 후보로."""
    root = _one_card(tmp_path, "에이아이(AI)와 인공지능(AI)는 같다. 인공지능(AI)을 쓴다.")
    draft = build_terms_draft(root)
    terms = {t["term"]: t for t in draft["terms"]}
    assert "미확정" in terms["AI"]["meaning"]
    ev = next(a for a in draft["draft"]["abbreviations"] if a["abbr"] == "AI")
    assert ev["glosses"] == ["에이아이", "인공지능"]
    cand = _pairs(draft)[frozenset(("에이아이", "인공지능"))]
    assert cand["basis"] == "abbr_gloss" and cand["via"] == "AI"


def test_find_explanation_pairs_keeps_leading_particle_like_syllables():
    """「에이아이」 앞 글자를 조사로 깎지 않는다(조사는 뒤에 공백이 있을 때만)."""
    from scripts.extract_glossary import find_explanation_pairs
    assert find_explanation_pairs("에이아이(AI)")[0]["korean"] == "에이아이"
    assert find_explanation_pairs("이는 사물인터넷(IoT)")[0]["korean"] == "사물인터넷"


def test_terms_draft_containment_note(tmp_path):
    root = _one_card(tmp_path, "스마트팜(팜)은 크다. 스마트팜(팜)이다.")
    p = _pairs(build_terms_draft(root))[frozenset(("스마트팜", "팜"))]
    assert "상하위" in p["note"]


def test_terms_draft_no_write_prints_and_zero_cards_warns(tmp_path, capsys):
    root = _cards(tmp_path)
    assert main(["--output", str(root), "--terms-draft", "--no-write"]) == 0
    out = capsys.readouterr().out
    assert "schema: techdoc-terms/1" in out and not (root / "terms_draft.yaml").exists()
    empty = tmp_path / "empty"
    empty.mkdir()
    main(["--output", str(empty), "--terms-draft"])
    assert "카드 0장" in capsys.readouterr().err
