"""용어 대장·문체 금지 목록 형식과 층 로더 (v1.12-e1 — F94 부분 대응, 설계 D6, 요구 R5)."""
from pathlib import Path

import pytest
import yaml

from techdoc_core.bundles.loader import core_bundle_dir
from techdoc_core.qc.config import load_config
from techdoc_core.terms import (
    STYLE_GROUPS,
    TermsError,
    load_style,
    load_terms,
    read_style_file,
)

PLUGIN = Path(__file__).resolve().parents[1]


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _project(tmp_path, extra: str = "") -> Path:
    """분야·시리즈 묶음 경로를 가진 합성 프로젝트."""
    _write(tmp_path / "techdoc.project.yaml",
           f"schema: techdoc-project/1\ndomain: bundles/dom\nseries: bundles/ser\n{extra}")
    (tmp_path / "bundles" / "dom").mkdir(parents=True)
    (tmp_path / "bundles" / "ser").mkdir(parents=True)
    return tmp_path


# ── F94 — 용어 대장 형식과 층 겹침 ──

def test_f94_terms_schema_and_layers(tmp_path):
    """F94 부분 대응: 형식(techdoc-terms/1)·층 겹침·override·버린 말 정규화·kind·layer."""
    schema = yaml.safe_load((core_bundle_dir() / "terms.schema.yaml").read_text(encoding="utf-8"))
    assert schema["schema"] == "techdoc-terms/1"
    term_fields = schema["term"]["fields"]
    assert {"term", "meaning", "defined_at", "rejected", "kind", "override"} <= set(term_fields)
    assert set(schema["unit"]["fields"]) >= {"canonical", "variants"}
    # 형식 문서와 로더 모델이 갈라지지 않게
    from techdoc_core.terms import Rejected, Term, Unit
    assert set(term_fields) == set(Term.model_fields)
    assert set(schema["unit"]["fields"]) == set(Unit.model_fields)
    assert set(schema["rejected"]["fields"]) == set(Rejected.model_fields)
    # 본체에는 형식만 — 값(terms.yaml)은 아래 층
    assert not (core_bundle_dir() / "terms.yaml").exists()

    root = _project(tmp_path, "terms: my_terms.yaml\n")
    _write(root / "bundles" / "dom" / "terms.yaml",
           "schema: techdoc-terms/1\nterms:\n"
           "  - {term: 절, meaning: 장 아래 번호 단위, defined_at: '1.2', rejected: [섹션]}\n"
           "  - {term: 승인, meaning: 사람이 확정함, rejected: [{word: 결정, only_in_sense: 사람 확정}]}\n")
    _write(root / "bundles" / "ser" / "terms.yaml",
           "schema: techdoc-terms/1\nterms:\n"
           "  - {term: 절, meaning: 장 아래 번호 단위(시리즈), rejected: [섹션, 섹터], override: true}\n"
           "  - {term: X-01, meaning: 첫 시험 코드, kind: code}\n")
    _write(root / "my_terms.yaml",
           "schema: techdoc-terms/1\nterms:\n  - {term: 대장, meaning: 정본 목록}\n")
    book = load_terms(load_config(root))

    assert set(book.terms) == {"절", "승인", "X-01", "대장"}
    sec = book.terms["절"]
    assert sec.layer == "series" and sec.meaning.endswith("(시리즈)")
    assert [r.word for r in sec.rejected] == ["섹션", "섹터"]
    assert book.terms["승인"].layer == "domain"
    assert book.terms["승인"].rejected[0].only_in_sense == "사람 확정"
    assert book.terms["X-01"].kind == "code"
    assert book.terms["대장"].layer == "project" and book.terms["대장"].kind == "word"
    assert book.rejected_index()["섹션"] == "절"

    # 아래 층이 같은 term을 override 없이 바꾸면 오류(조용한 덮어쓰기 금지)
    _write(root / "my_terms.yaml",
           "schema: techdoc-terms/1\nterms:\n  - {term: 절, meaning: 다른 뜻}\n")
    with pytest.raises(TermsError, match="override"):
        load_terms(load_config(root))
    # 형식 표지가 틀리면 오류
    _write(root / "my_terms.yaml", "schema: techdoc-terms/9\nterms: []\n")
    with pytest.raises(TermsError, match="techdoc-terms/1"):
        load_terms(load_config(root))
    # 버린 말이 다른 핵심어와 같으면 오류(한 말 한 뜻)
    _write(root / "my_terms.yaml",
           "schema: techdoc-terms/1\nterms:\n  - {term: 장, meaning: 큰 단위, rejected: [절]}\n")
    with pytest.raises(TermsError, match="절"):
        load_terms(load_config(root))


def test_f94_terms_absent_is_empty_book(tmp_path):
    """F94: 대장은 선택 산출물 — 어디에도 없으면 빈 대장(오류 아님)."""
    book = load_terms(load_config(tmp_path))
    assert book.terms == {} and book.units == [] and book.sources == []


def test_units_canonical_forms(tmp_path):
    """F94(PD-04): 단위 정본 꼴 — 값은 분야 층, 찾기는 본체 로더."""
    root = _project(tmp_path)
    _write(root / "bundles" / "dom" / "terms.yaml",
           "schema: techdoc-terms/1\nunits:\n"
           "  - {canonical: °C, variants: [도씨, ℃, deg C]}\n"
           "  - {canonical: m², variants: [m2, 제곱미터]}\n")
    book = load_terms(load_config(root))
    assert [u.canonical for u in book.units] == ["°C", "m²"]
    assert book.canonical_unit("℃") == "°C"
    assert book.canonical_unit("m2") == "m²"
    assert book.canonical_unit("°C") == "°C"
    assert book.canonical_unit("kg") is None
    assert all(u.layer == "domain" for u in book.units)

    # 같은 변이 꼴이 두 정본에 걸치면 오류
    _write(root / "bundles" / "ser" / "terms.yaml",
           "schema: techdoc-terms/1\nunits:\n  - {canonical: K, variants: [도씨]}\n")
    with pytest.raises(TermsError, match="도씨"):
        load_terms(load_config(root))
    # 같은 정본을 아래 층이 다시 적으려면 override
    _write(root / "bundles" / "ser" / "terms.yaml",
           "schema: techdoc-terms/1\nunits:\n  - {canonical: m², variants: [㎡]}\n")
    with pytest.raises(TermsError, match="override"):
        load_terms(load_config(root))
    _write(root / "bundles" / "ser" / "terms.yaml",
           "schema: techdoc-terms/1\nunits:\n  - {canonical: m², variants: [㎡], override: true}\n")
    book = load_terms(load_config(root))
    assert book.canonical_unit("㎡") == "m²" and book.canonical_unit("m2") is None


# ── PD-09 — 문체 금지 목록 한 벌 ──

DOMAIN_WORDS = ("농업", "농가", "작물", "재배", "수확", "관수", "관개", "토양", "비료", "축산",
                "온실", "스마트팜", "드론", "로봇", "CAD", "농기계", "병해충", "시설원예")


def _boundary_words() -> list[str]:
    path = PLUGIN.parent / ".boundary_words.txt"
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [w.strip() for w in lines if w.strip() and not w.startswith("#")]


def test_f94_style_core_has_no_domain_words():
    """F94·PD-09: 본체 style.yaml은 범용 문체 목록만 — 분야 낱말·비공개 이름 0."""
    text = (core_bundle_dir() / "style.yaml").read_text(encoding="utf-8")
    hits = [w for w in (*DOMAIN_WORDS, *_boundary_words()) if w in text]
    assert hits == []
    rules = read_style_file(core_bundle_dir() / "style.yaml", "core")
    assert rules and all(r.layer == "core" for r in rules)


def test_prompts_reference_style_yaml():
    """PD-09: 문체 금지 목록의 정본은 style.yaml 하나 — 프롬프트는 가리키기만."""
    for name in ("edit_rules.md", "terminology_rules.md"):
        text = (PLUGIN / "prompts" / name).read_text(encoding="utf-8")
        assert "bundles/core/style.yaml" in text, name
        # 작성·교정 전에 style.yaml의 replace_hint를 따르라는 한 줄
        assert "replace_hint" in text, name
    edit = (PLUGIN / "prompts" / "edit_rules.md").read_text(encoding="utf-8")
    term = (PLUGIN / "prompts" / "terminology_rules.md").read_text(encoding="utf-8")
    # 옛 인라인 목록은 데이터로 옮겼다 — 두 벌로 갈라지지 않게(PD-09 한 벌, 리뷰 1차)
    for dup in ('"가지고 있다" → "있다"', '"~되어지다" → "~되다"', "「~에 있어서」", "「~되어지다」",
                "데이타→데이터", "알고리듬→알고리즘", "「~의 ~의 ~의」"):
        assert dup not in edit, dup
    for dup in ("`데이타`(✗)", "`알고리듬`(✗)", "`94.3 %`(✗)"):
        assert dup not in term, dup
    # 검토·작성 지시문도 목록을 다시 적지 않고 style.yaml을 가리킨다(리뷰 2차)
    for rel in ("prompts/review_consistency.md", "prompts/section_write.md",
                "agents/techdoc-reviewer.md"):
        text = (PLUGIN / rel).read_text(encoding="utf-8")
        assert "style.yaml" in text and "데이타" not in text, rel
    # 옛 목록의 꼴은 style.yaml이 모두 잡는다
    rules = load_style(load_config(PLUGIN / "tests"))
    for sample in ("설계에 있어서 중요한 점", "측정함에 있어 오차를", "특징을 가지고 있다",
                   "결과가 정리되어진다", "데이타를 모은다", "알고리듬을 쓴다"):
        assert any(r.find(sample) for r in rules), sample


# ── 요구 R5 — 번역투·명사 나열 ──

R5_TRANSLATIONESE = ("에 있어서", "함에 있어", "하는 데 있어", "를 가지다", "되어지다",
                     "에 의해 ~되다", "하는 것이 가능하다", "를 필요로 하다", "에 다름 아니다",
                     "로부터 기인하다", "을 통해 남용", "에 대한 반복",
                     "가장 ~한 것 중 하나", "이루어지고 있다")  # 리뷰 1차(R5 대표 꼴 보탬)
R5_NOUN_CHAIN = ("의 3연속", "명사 5연속", "적 연쇄", "명사형 종결")


def test_r5_style_has_translationese_and_noun_chain_groups():
    """요구 R5: 본체 style.yaml에 translationese·noun_chain 두 묶음 — 꼴마다 replace_hint·경고."""
    rules = load_style(load_config(PLUGIN / "tests"))
    assert {"translationese", "noun_chain"} <= set(STYLE_GROUPS)
    by_group: dict[str, list] = {}
    for r in rules:
        by_group.setdefault(r.group, []).append(r)
    names = {g: {r.name for r in rs} for g, rs in by_group.items()}
    assert set(R5_TRANSLATIONESE) <= names["translationese"]
    assert set(R5_NOUN_CHAIN) <= names["noun_chain"]
    for r in by_group["translationese"] + by_group["noun_chain"]:
        assert r.replace_hint.strip(), r.id
        # 본체 기본은 경고(E18) — NC-02(명사 5연속)와 v1.13 Task 4 목록 밖 번역투 넓힘(TR-15~17, 검증 V-75)만
        # 시범: 보류 표본 정밀도 85% 이상이 확인된 뒤에 문서 종류·설정이 경고로 올린다(e3 리뷰)
        assert r.level == ("시범" if r.id in ("NC-02", "TR-15", "TR-16", "TR-17") else "경고"), r.id
    assert len({r.id for r in rules}) == len(rules)


def _core_rules():
    return read_style_file(core_bundle_dir() / "style.yaml", "core")


@pytest.mark.parametrize("rule", _core_rules(), ids=lambda r: r.id)
def test_r5_style_rule_samples(rule):
    """요구 R5·F94: 규칙마다 위반 표본은 잡고, 비슷하지만 맞는 표본은 놓아 준다(오탐 방지)."""
    assert rule.examples.hit and rule.examples.ok, rule.id
    for s in rule.examples.hit:
        assert rule.find(s), f"{rule.id} 못 잡음: {s}"
    for s in rule.examples.ok:
        assert not rule.find(s), f"{rule.id} 오탐: {s} → {rule.find(s)}"


def test_r5_style_rules_linear_time_on_long_runs():
    """요구 R5·F94(리뷰 2차): 띄어쓰기 없는 긴 글에서 규칙이 제곱 시간으로 늘지 않는다(게이트 멈춤 방지)."""
    import time

    rules = _core_rules()
    texts = ["가" * 20_000, "성능" * 10_000, "있어" * 10_000,
             ("시스템의 구조의 변화의 원인을 찾는다. " * 600)]
    t = time.perf_counter()
    for text in texts:
        for r in rules:
            r.find(text)
    assert time.perf_counter() - t < 1.0


def test_r5_possession_sense_of_gajida_passes():
    """요구 R5: 「집을 가지다」 같은 소유 뜻은 번역투가 아니다."""
    rule = next(r for r in _core_rules() if r.name == "를 가지다")
    for s in ("그는 집을 가지고 있다.", "책을 가지고 왔다.", "두 사람이 열쇠를 가졌다."):
        assert not rule.find(s), s
    assert rule.find("이 방법은 세 가지 장점을 가지고 있다.")


# ── 층 겹침(문체) ──

def test_style_layers_override_and_project_path(tmp_path):
    """F94: 아래 층이 본체 규칙 id를 바꾸려면 override, 프로젝트 `style:` 경로가 마지막 층."""
    root = _project(tmp_path, "style: my_style.yaml\n")
    core = _core_rules()
    first = core[0].id
    _write(root / "bundles" / "dom" / "style.yaml",
           "schema: techdoc-style/1\nrules:\n"
           f"  - {{id: {first}, group: translationese, name: 바꿈, pattern: 'xyz', "
           "replace_hint: 다르게, level: 기록만, override: true}\n")
    _write(root / "my_style.yaml",
           "schema: techdoc-style/1\nrules:\n"
           "  - {id: P-1, group: project, name: 금지 낱말, pattern: 무조건, "
           "replace_hint: 근거를 대고 쓴다, level: warning}\n")
    rules = load_style(load_config(root))
    ids = [r.id for r in rules]
    assert ids[: len(core)] == [r.id for r in core]  # 본체 순서 유지
    changed = next(r for r in rules if r.id == first)
    assert changed.layer == "domain" and changed.level == "기록만"
    proj = rules[-1]
    assert proj.id == "P-1" and proj.layer == "project" and proj.level == "경고"  # warning 별칭
    assert proj.regex is False and proj.find("무조건 좋다") == ["무조건"]

    _write(root / "my_style.yaml",
           "schema: techdoc-style/1\nrules:\n"
           f"  - {{id: {first}, group: x, name: y, pattern: z, replace_hint: w}}\n")
    with pytest.raises(TermsError, match="override"):
        load_style(load_config(root))
    _write(root / "my_style.yaml",
           "schema: techdoc-style/1\nrules:\n  - {id: Q, group: x, name: y, pattern: z}\n")
    with pytest.raises(TermsError, match="replace_hint"):
        load_style(load_config(root))


def test_r5_nc04_off_when_narration_is_gaejosik(tmp_path):
    """요구 R5·리뷰 1차: 개조식 문서(`narration: 개조식`)는 명사형 종결(NC-04)을 끈다."""
    ids = {r.id for r in load_style(load_config(tmp_path))}
    assert "NC-04" in ids
    _write(tmp_path / "techdoc.project.yaml", "narration: 개조식\n")
    cfg = load_config(tmp_path)
    assert cfg.narration == "개조식"
    assert "NC-04" not in {r.id for r in load_style(cfg)}
    _write(tmp_path / "techdoc.project.yaml", "narration: 시조\n")
    with pytest.raises(ValueError, match="narration"):
        load_config(tmp_path)


def test_style_levels_aliases_and_errors(tmp_path):
    """리뷰 1차: 수준 별칭(warn 등)·문체 규칙에 「구조」 불허·오류에 규칙 id와 한국어 안내."""
    root = _project(tmp_path, "style: my_style.yaml\n")
    body = "schema: techdoc-style/1\nrules:\n  - {{id: S-1, group: x, name: y, pattern: z, " \
           "replace_hint: w, level: {lv}}}\n"
    _write(root / "my_style.yaml", body.format(lv="warn"))
    assert load_style(load_config(root))[-1].level == "경고"
    _write(root / "my_style.yaml", body.format(lv="구조"))
    with pytest.raises(TermsError, match=r"rules\[0\]\(S-1\).*level"):
        load_style(load_config(root))
    _write(root / "my_style.yaml",
           "schema: techdoc-style/1\nrules:\n  - {id: S-2, group: x, name: y, pattern: z}\n")
    with pytest.raises(TermsError, match=r"rules\[0\]\(S-2\).*replace_hint.*빠짐"):
        load_style(load_config(root))


def test_config_terms_style_paths(tmp_path):
    """F94: 설정 `terms:`·`style:` 경로는 프로젝트 기준 상대 경로."""
    _write(tmp_path / "techdoc.project.yaml", "terms: a/t.yaml\nstyle: b/s.yaml\n")
    cfg = load_config(tmp_path)
    assert cfg.terms == tmp_path / "a" / "t.yaml"
    assert cfg.style == tmp_path / "b" / "s.yaml"
    assert load_config(tmp_path / "none").terms is None
