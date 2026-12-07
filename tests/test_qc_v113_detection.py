"""v1.13 Task 4(q4 축소, E35 ④) — qc 검출 보강. 새 검출·넓힌 검출은 경고(V94 새 꼴은 시범)로 시작한다.

- V95 짜임 옮김: 도표의 열·행 이름을 차례로 늘어놓는 문장, 캡션에서 떨어진 같은 절 문단의 값 옮김,
  항목 수를 세는 서두·캡션 되풀이(k11 측정에서 나온 두 꼴)
- V94 번역투 넓힘(검증 V-75): 가벼운 피동·「~을 보였다」·사물 주어 「보여 준다」 — 시범
- V109 용어 첫 풀이(검증 V-47): 용어 대장(기획서 8절 용어표 파생, 없으면 terms.yaml) 용어가 장 안 첫 등장에 풀이 없이
- V-76: 기획서 8절 용어표 → V93·V109가 같은 대장을 읽는다
- V110 한계 항: 장 종합 분석 카드에 「한계」 블록·제목·문장이 없으면
- 검증 V-92: visual_density가 카드 `figures`·`diagrams` 칸 그림을 센다
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import default_config, load_config
from techdoc_core.qc.engine import run_qc
from techdoc_core.qc.registry import PILOT_KIND, REGISTRY, sample_model
from techdoc_core.terms import STYLE_FILE, Rejected, Term, TermBook, read_style_file

PLUGIN = Path(__file__).resolve().parents[1]
STYLE = PLUGIN / "bundles" / "core" / STYLE_FILE
PLAN_FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"

TABLE = ("| 방식 | 효율 | 조건 |\n|---|---|---|\n"
         "| 가 방식 | 80.5% | 평지 |\n| 나 방식 | 92.3% | 경사지 |")
CAP = "**표 1-1.** 방식별 효율과 조건"


def _card(body: str, title: str = "본문", **extra) -> dict:
    return {"title": title, "sections": {"s1": {"title": "본문", "body": body}}, **extra}


def _run(gid: str, model) -> list:
    return REGISTRY[gid](model).findings


def _v95(body: str) -> list:
    return _run("V95", sample_model(cards={"1.1": _card(body)}))


# ── V95 짜임 옮김 넓힘 ──

def test_v95_structure_enumeration_flagged():
    """도표의 열 이름 셋 이상을 차례로 늘어놓는 문장 — 1건."""
    hits = _v95(f"{CAP}\n\n{TABLE}\n\n1열은 방식, 2열은 효율, 3열은 조건이다.\n")
    assert len(hits) == 1, [f.msg for f in hits]
    assert "짜임" in hits[0].msg
    # 열 번호 없이 머리 칸 이름만 차례로 늘어놓아도
    hits = _v95(f"{CAP}\n\n{TABLE}\n\n이 표는 방식, 효율, 조건 차례로 적었다.\n")
    assert len(hits) == 1, [f.msg for f in hits]


def test_v95_distant_paragraph_same_section():
    """캡션에서 두 문단 떨어진 같은 절 문단이 도표 값을 판단 없이 옮기면 1건."""
    body = (f"{CAP}\n\n{TABLE}\n\n표 1-1에서 경사지는 따로 본다.\n\n"
            "둘째 문단은 관리 이야기를 한다.\n\n가 방식은 80.5%, 나 방식은 92.3%였다.\n")
    hits = _v95(body)
    assert len(hits) == 1, [f.msg for f in hits]
    assert "80.5%" in hits[0].msg
    # 다른 절(표제 아래)의 문단은 이 도표의 설명 묶음이 아니다
    body2 = (f"{CAP}\n\n{TABLE}\n\n표 1-1에서 경사지는 따로 본다.\n\n## 다른 절\n\n"
             "가 방식은 80.5%, 나 방식은 92.3%였다.\n")
    assert _v95(body2) == []


def test_v95_pointer_sentence_flagged():
    """Fix round 2 — 머리 칸 이름 둘 이상을 주어로 늘어놓고 「표 N과 같다·표 N에 정리했다·나타냈다」로 끝나는
    안내 문장은 경고 1건. 머리 칸 이름이 흩어진 판단 문장은 0."""
    for s in ("방식별 효율과 조건은 표 1-1과 같다.", "방식과 효율, 조건은 표 1-1에 정리했다.",
              "방식과 조건은 표 1-1에 나타냈다."):
        hits = _v95(f"{CAP}\n\n{TABLE}\n\n{s}\n")
        assert len(hits) == 1 and hits[0].kind == "" and "안내" in hits[0].msg, (s, [f.msg for f in hits])
    for s in ("공급 방식에 따라 효율과 작동 조건이 달라진다.", "공급 방식을 고를 때는 효율보다 현장 조건을 먼저 본다."):
        assert _v95(f"{CAP}\n\n{TABLE}\n\n{s}\n") == [], s


def test_v95_far_echo_is_pilot():
    """Fix round 2 — 떨어진 문단 값 옮김은 시범(확인 목록, 건수 밖). 떨어진 자리 부르기는 경고 그대로."""
    from techdoc_core.qc.registry import PILOT_KIND

    far = (f"{CAP}\n\n{TABLE}\n\n표 1-1에서 경사지는 따로 본다.\n\n둘째 문단은 관리 이야기를 한다.\n\n")
    hits = _v95(far + "가 방식은 80.5%, 나 방식은 92.3%였다.\n")
    assert len(hits) == 1 and hits[0].kind == PILOT_KIND
    hits = _v95(far + "1열은 방식, 2열은 효율을 적는다.\n")
    assert len(hits) == 1 and hits[0].kind == ""


def test_v95_count_preface_and_caption_echo_flagged():
    """k11 측정의 두 꼴 — 항목 수를 세는 서두(행 수와 같은 수)와 캡션 되풀이."""
    table = "| 기관 | 역할 |\n|---|---|\n| 가 기관 | 시험 |\n| 나 기관 | 보급 |"
    hits = _v95(f"참여 기관은 두 곳이다.\n\n**표 1.3-1.** 자료에 나온 기관과 역할\n\n{table}\n")
    assert len(hits) == 1 and "수" in hits[0].msg, [f.msg for f in hits]
    hits = _v95(f"**표 1.3-1.** 자료에 나온 기관과 역할\n\n{table}\n\n표 1.3-1은 자료에 나온 기관과 역할이다.\n")
    assert len(hits) == 1 and "캡션" in hits[0].msg, [f.msg for f in hits]


def test_v95_clean_sample_passes():
    """해석 문장·도표 밖 판단이 든 설명, 행 수와 다른 수, 캡션과 다른 주장은 통과(Review Focus 3)."""
    table = "| 기관 | 역할 |\n|---|---|\n| 가 기관 | 시험 |\n| 나 기관 | 보급 |"
    body = (f"{CAP}\n\n{TABLE}\n\n공급 방식에 따라 효율과 작동 조건이 달라진다.\n\n"
            "주: 방식, 효율, 조건 칸의 값은 한 연구의 것이다.\n\n"
            "공급 방식을 고를 때는 효율보다 현장 조건을 먼저 본다.\n\n"  # 리뷰 I2 — 머리 칸 이름이 차례로 나오는 판단 문장
            "경사지에서는 나 방식이 낫지만 여과 관리가 따로 든다는 점이 고르는 기준이다.\n\n"
            "가 방식 80.5%와 나 방식 92.3%의 차이보다 경사 조건이 더 중요하다.\n\n"
            "관리 인력은 세 명이다.\n\n가 방식의 80.5%는 평지에서만 나온 값이라 경사지에 그대로 쓸 수 없다.\n\n"
            "## 다음 절\n\n참여 기관은 세 곳이다.\n\n**표 1-2.** 자료에 나온 기관과 역할\n\n"
            f"{table}\n\n표 1-2는 보급을 맡은 기관이 한 곳뿐이라는 결과다.\n")
    assert _v95(body) == [], [f.msg for f in _v95(body)]


# ── V94 번역투 넓힘(시범) ──

def test_v94_light_passive_pilot(tmp_path):
    """목록 밖 번역투 꼴(검증 V-75)은 시범 규칙에만 — 지적은 확인 목록(합계 밖), fail 0."""
    rules = {r.id: r for r in read_style_file(STYLE, "core")}
    new = [r for r in rules.values() if r.group == "translationese" and r.level == "시범"]
    assert {r.id for r in new} >= {"TR-15", "TR-16", "TR-17"}
    for r in new:  # 표본 그대로
        for s in r.examples.hit:
            assert r.find(s), (r.id, s)
        for s in r.examples.ok:
            assert not r.find(s), (r.id, s, r.find(s))
    body = ("장치는 센서와 제어기로 구성되었다.\n\n이 보정식은 모든 시료에서 0.95 이상을 보였다.\n\n"
            "현장 사례가 예보의 효과를 보여 준다.\n")
    model = sample_model(cards={"1.1": _card(body)})
    specs = {"V94": load_gate_specs([("core", core_bundle_dir())])["V94"]}
    rep = run_qc(model, specs, {"V94": REGISTRY["V94"]}, default_config(tmp_path))
    row = rep["results"][0]
    assert row["count"] == 0 and row["verdict"] != "fail"
    assert len(row["records"]) == 3 and all(r["level"] == "시범" for r in row["records"])
    assert all(f.kind == PILOT_KIND for f in _run("V94", model))


# ── V109 용어 첫 풀이 ──

def _book() -> TermBook:
    return TermBook(terms={"지연 시간": Term(term="지연 시간", meaning=GLOSS, rejected=[Rejected(word="레이턴시")])})


GLOSS = "요청을 보낸 뒤 첫 답이 올 때까지 걸린 시간"


def _v109(cards: dict, book: TermBook | None = None) -> list:
    m = sample_model(cards=cards)
    m.termbook = book
    return _run("V109", m)


def test_v109_term_first_use_unglossed():
    """장 안 첫 등장에 풀이가 없으면 1건 — 같은 장 뒤 카드에서 다시 나와도 한 번."""
    cards = {"1.1": _card("서버는 지연 시간이 길면 요청을 버린다."),
             "1.2": _card("지연 시간은 망마다 다르다.")}
    hits = _v109(cards, _book())
    assert len(hits) == 1 and hits[0].loc.startswith("1.1|") and "지연 시간" in hits[0].msg
    # 다른 장이면 그 장의 첫 등장도 본다
    cards["2.1"] = _card("지연 시간을 다시 잰다.")
    assert len(_v109(cards, _book())) == 2
    # 핵심요약 상자는 본문을 줄인 것 — 첫 등장으로 세지 않고 본문 첫 등장의 풀이를 본다
    summ = _card(f"지연 시간({GLOSS})이 길면 요청을 버린다.", quick_summary="지연 시간이 길면 요청을 버린다.")
    assert _v109({"3.1": summ}, _book()) == []


def test_v109_glossed_passes():
    """괄호 풀이·「~(이)란」·정의 문장·풀이 줄표는 풀이다."""
    for body in (f"지연 시간({GLOSS})이 길면 요청을 버린다.",
                 f"{GLOSS}(지연 시간)이 길면 요청을 버린다.",
                 f"지연 시간이란 {GLOSS}이다.",
                 f"지연 시간은 {GLOSS}을 말한다.",
                 f"**지연 시간** — {GLOSS}.",
                 f"## 지연 시간\n\n지연 시간이란 {GLOSS}이다.",
                 "지연 시간은 요청을 보낸 뒤 첫 답이 오기까지 걸린 때의 길이다."):
        assert _v109({"1.1": _card(body)}, _book()) == [], body


def test_v109_no_ledger_no_target():
    """대장이 없으면 대상 없음 — 범용 추측을 하지 않는다(약어는 V64 범용 규칙)."""
    out = REGISTRY["V109"](sample_model(cards={"1.1": _card("지연 시간이 길면 요청을 버린다.")}))
    assert out.targets_read == 0 and out.findings == []


def test_v76_plan_section8_feeds_term_ledger(tmp_path):
    """기획서 8절 용어표(버릴 동의어 포함) → qc 용어 대장. V93(버린 말)·V109(첫 풀이)가 같은 대장을 읽는다."""
    root = tmp_path / "proj"
    out = root / "output"
    (out / "plan").mkdir(parents=True)
    shutil.copyfile(PLAN_FIXTURE, out / "plan" / "기획서.md")
    (out / "cards").mkdir()
    (out / "cards" / "1.1_card.json").write_text(json.dumps(_card(
        "의미 검색을 쓰면 문서를 빨리 찾는다. 시맨틱 서치라고 부르기도 한다."), ensure_ascii=False),
        encoding="utf-8")
    cfg = load_config(root)
    model = build_model(root, cfg)
    assert model.termbook is not None and "의미 검색" in model.termbook.terms
    v93 = _run("V93", model)
    assert len(v93) == 1 and "시맨틱 서치" in v93[0].msg
    v109 = _run("V109", model)
    assert len(v109) == 1 and "의미 검색" in v109[0].msg


def test_v76_plan_row_keeps_ledger_rejected_and_kind():
    """리뷰 I1 — 기획서 8절이 terms.yaml과 같은 핵심어를 다시 적어도 층 대장의 버린 말(뜻 한정 포함)·종류는
    남고 둘이 합쳐진다. 뜻은 기획서 값, 기획서 뜻이 비면 층 대장 뜻(자리표시가 지적 글에 새지 않는다)."""
    from types import SimpleNamespace

    from techdoc_core.terms import plan_term_book

    base = TermBook(terms={
        "절": Term(term="절", meaning="장 아래 번호 단위",
                  rejected=[Rejected(word="섹션"), Rejected(word="항", only_in_sense="절 아래 단위")]),
        "E1": Term(term="E1", meaning="무작위 대조 시험 근거", kind="code"),
    })
    rows = [SimpleNamespace(term="절", meaning="", rejected=["파트"]),
            SimpleNamespace(term="E1", meaning="무작위 시험 근거", rejected=[])]
    book = plan_term_book(rows, base)
    sec = book.terms["절"]
    assert sec.meaning == "장 아래 번호 단위"
    assert {r.word: r.only_in_sense for r in sec.rejected} == {"섹션": None, "항": "절 아래 단위", "파트": None}
    assert book.terms["E1"].kind == "code" and book.terms["E1"].meaning == "무작위 시험 근거"
    # 기획서에만 있고 뜻이 빈 행 — 지적 글에 자리표시가 나오지 않는다
    only = plan_term_book([SimpleNamespace(term="응답 시간", meaning="", rejected=[])], None)
    m = sample_model(cards={"1.1": _card("응답 시간이 길다.")})
    m.termbook = only
    hits = _run("V109", m)
    assert len(hits) == 1 and "기획서 8절에 뜻 없음" not in hits[0].msg
    # V93은 층 대장 버린 말을 그대로 잡는다
    m2 = sample_model(cards={"1.1": _card("이 섹션은 파트 둘로 나뉜다.")})
    m2.termbook = book
    assert len(_run("V93", m2)) == 2


# ── V110 한계 항 ──

def test_v110_synthesis_without_limits_flagged():
    cards = {"1.3": _card("두 방식을 견준다.", title="종합 분석", type="analysis"),
             "1.1": _card("한 방식을 본다.")}
    hits = _run("V110", sample_model(cards=cards))
    assert len(hits) == 1 and hits[0].loc.startswith("1.3"), [f.msg for f in hits]
    out = REGISTRY["V110"](sample_model(cards={"1.1": _card("한 방식을 본다.")}))
    assert out.targets_read == 0


def test_v110_limits_present_passes():
    limits = {"title": "종합 분석", "type": "analysis",
              "sections": {"s1": {"title": "비교", "body": "두 방식을 견준다."},
                           "s2": {"title": "이 비교의 한계", "body": "자료가 한 지역뿐이다."}}}
    assert _run("V110", sample_model(cards={"1.3": limits})) == []
    in_body = _card("두 방식을 견준다.\n\n### 한계\n\n자료가 한 지역뿐이다.", title="1장 종합 분석")
    assert _run("V110", sample_model(cards={"1.3": in_body})) == []
    sentence = _card("두 방식을 견준다. 이 비교의 한계는 자료가 한 지역뿐이라는 점이다.", title="종합 분석")
    assert _run("V110", sample_model(cards={"1.3": sentence})) == []


def test_v109_v110_warning_level():
    specs = load_gate_specs([("core", core_bundle_dir())])
    assert specs["V109"].level == "경고" and specs["V110"].level == "경고"


# ── 검증 V-92 ──

def test_v92_visual_density_counts_figure_fields():
    """카드 `figures`·`diagrams` 칸 그림도 시각 요소로 센다 — 절 글에 그림이 없어도 칸에 있으면 통과."""
    body = "가" * 3200
    bare = sample_model(cards={"1.1": _card(body)})
    assert len(_run("PLG-FG-visual_density", bare)) == 1
    with_fig = sample_model(cards={"1.1": _card(body, diagrams=[{"mermaid": "flowchart LR\nA-->B",
                                                                  "caption": "그림 1-1. 흐름"}])})
    assert _run("PLG-FG-visual_density", with_fig) == []
    with_img = sample_model(cards={"1.1": _card(body, figures=[{"path": "figures/a.png",
                                                                 "caption": "그림 1-1. 값"}])})
    assert _run("PLG-FG-visual_density", with_img) == []
    # 천 자당 기준(extra.readability.min_visual_per_1000)으로 판정할 때도
    per = {"readability": {"min_visual_per_1000": 0.3}}
    assert len(_run("PLG-FG-visual_density", sample_model(cards={"1.1": _card(body)}, extra=per))) == 1
    assert _run("PLG-FG-visual_density", sample_model(cards={"1.1": _card(
        body, figures=[{"path": "a.png", "caption": "그림 1"}])}, extra=per)) == []
    # 리뷰 Minor 2 — 렌더되는 키만 센다(figures→path, diagrams→mermaid). 그 밖의 키뿐인 항목은 그림이 아니다
    for field, item in (("figures", {"src": "a.png"}), ("figures", {"mermaid": "flowchart LR\nA-->B"}),
                        ("diagrams", {"path": "a.png"}), ("diagrams", {"chart": {"type": "bar"}})):
        assert len(_run("PLG-FG-visual_density", sample_model(cards={"1.1": _card(
            body, **{field: [item]})}))) == 1, (field, item)
