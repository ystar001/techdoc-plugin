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
