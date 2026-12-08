"""검증 V-55·V-56·V-57 — qc 검출 빈틈 셋 (v1.12.1 Task 4).

- V-55(V95): 도표 설명의 「안내 틀」 문장(「표 X는 …을 정리한 것이다」)과 「값 옮김」 문장(도표 안 값 둘 이상을
  판단 없이 늘어놓음)을 문장마다 지적. 수치 비교는 해석 표지로 세지 않는다.
- V-56(V64): 약어 규약을 선언하지 않은 문서에도 범용 규칙 — 장(또는 카드) 첫 등장 약어에 괄호 풀이가 없으면
  지적(알림 지적 → 경고). 렌더 트리가 없으면 카드를 읽는다.
- V-57(V87): 「카드」가 수식어·조사와 붙은 꼴(「각 카드」「카드마다」「카드 C1.1」)과 내부 id 제목(「C1 종합 분석」).

표본은 모두 새로 지은 합성 문장이다(비공개 원고 글 금지).
"""
import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import run_qc, run_selftests
from techdoc_core.qc.registry import ADVISORY_KIND, REGISTRY, sample_model

TABLE = "| 방식 | 효율 |\n|---|---|\n| 점적 | 97% |\n| 살수 | 78% |\n\n"
CAP = "**표 2.1-1.** 방식별 물 이용 효율\n\n"


def _card(body: str, title: str = "본문", **extra) -> dict:
    return {"sections": {"s1": {"title": title, "body": body}}, **extra}


def _v95(body: str):
    return REGISTRY["V95"](sample_model(cards={"2.1": _card(body)})).findings


# ── V-55 V95 ──

def test_v55_template_sentence_flagged():
    body = TABLE + CAP + ("표 2.1-1은 방식별 효율을 정리한 것이다. "
                          "경사지에서는 두 방식의 차이가 의미를 잃는다.\n")
    out = _v95(body)
    assert len(out) == 1
    assert "안내 틀" in out[0].msg and "표 2.1-1" in out[0].msg


def test_v55_template_variants_flagged():
    for s in ("이 표는 방식별 효율을 모은 것이다.", "아래 표는 두 방식을 비교한 것이다.",
              "표 2.1-1은 방식별 효율을 나타낸 것이다.", "그림 2-1은 관수 흐름을 정리하였다.",
              "표 2.1-1은 두 방식에서 볼 점을 견준다.", "표 2.1-1은 그 가운데 밭작물만 골라 옮겼다.",
              "표 2.1-1은 시험장이 잰 두 방식의 효율과 설치 조건이다 [REF-001].",
              "표 2.1-1은 방식을 사례와 짝지은 것이다."):
        assert len(_v95(TABLE + CAP + s + "\n")) == 1, s
    # 도표가 말하는 뜻을 적은 문장은 안내 틀이 아니다
    assert _v95(TABLE + CAP + "표 2.1-1은 효율 차이가 물값보다 작다는 점을 보여 준다.\n") == []


def test_v55_value_echo_flagged():
    body = TABLE + CAP + "점적 방식의 효율은 97%, 살수 방식은 78%이다.\n"
    out = _v95(body)
    assert len(out) == 1 and "값" in out[0].msg


def test_v55_interpretive_passes():
    body = TABLE + CAP + "경사지에서는 이 차이가 의미를 잃는다.\n"
    assert _v95(body) == []


def test_v55_clean_sample_passes():
    """도표에 없는 판단이 붙은 값 언급·값 하나 언급·도표에 없는 값은 통과."""
    for s in ("점적이 97%로 살수 78%보다 높으므로 물이 모자란 밭에 맞다.",
              "점적의 97%는 바람이 없는 날의 값이다.",
              "설치비는 점적이 살수의 1.5배여서 작은 밭에서는 회수가 늦다.",
              "왼쪽에는 점적, 오른쪽에는 살수가 있다. 결국 물값이 비싼 곳에서만 점적이 이긴다."):
        assert _v95(TABLE + CAP + s + "\n") == [], s


YEARS_TABLE = "| 해 | 수량 |\n|---|---|\n| 2023 | 4.52 |\n| 2024 | 5.10 |\n\n"


def test_v55_judgement_sentence_passes():
    """리뷰 1차 I1 — 도표에 없는 판단(원인·효과·뜻·시사·조건·가능성)을 담은 문장은 값이 있어도, 「~다는 결과」
    꼴이어도 지적하지 않는다."""
    for s in ("수량은 4.52에서 5.10으로 늘었는데, 이는 품종 교체의 효과로 본다.",
              "수량이 4.52에서 5.10으로 는 것은 품종 교체 덕이다.",
              "4.52에서 5.10으로 는 폭은 관수 일정을 바꾼 결과로 풀이된다.",
              "4.52와 5.10의 차이는 물을 덜 줘도 수량이 준다는 뜻이다.",
              "4.52에서 5.10으로 늘어 품종 교체를 먼저 검토할 수 있다.",
              "비가 적은 해라면 4.52와 5.10의 차이는 더 벌어진다.",
              "그림 3은 관수량을 줄여도 수량이 유지된다는 결과다.",
              "표 2.1-1은 새 품종이 가뭄에 강하다는 사례다."):
        assert _v95(YEARS_TABLE + CAP + s + "\n") == [], s
    # 판단 없이 값만 늘어놓으면 여전히 지적
    assert len(_v95(YEARS_TABLE + CAP + "수량은 4.52에서 5.10이 되었다.\n")) == 1


def test_v55_echo_needs_only_figure_values():
    """도표 밖 값을 더한 문장(도표에 없는 정보)·연도만 겹치는 문장·한 자리 수는 값 옮김이 아니다."""
    assert _v95(TABLE + CAP + "점적 97%와 살수 78%는 둘 다 다른 밭의 평균 65%를 넘는다.\n") == []
    years = "| 해 | 효율 |\n|---|---|\n| 2019 | 5% |\n| 2023 | 7% |\n\n"
    assert _v95(years + CAP + "2019년과 2023년에 효율은 5%와 7%였다.\n") == []


REFS_TABLE = "| 단계 | 관련 절 |\n|---|---|\n| 입력 | 3.2절 |\n| 결정 | 4.1절 |\n| 실행 | 5.1~5.3절 |\n\n"


def test_v95_section_numbers_are_not_values():
    """v1.13 판 끝 대표 회귀(리뷰 I-3) — 절·장 번호(목록·범위 포함)는 도표 안 「값」이 아니다. 표의 「관련 절」 열과
    같은 절 번호를 부른 상호 참조 문장을 값 옮김으로 잡지 않는다. 절 번호 밖 데이터 값 둘을 옮기면 여전히 잡는다."""
    for s in ("입력은 3.2절, 결정은 4.1절이 맡는다.", "3.2절과 4.1절의 경계를 먼저 정한다.",
              "실행은 5.1~5.3절과 4.1절이 이어 받는다."):
        assert _v95(REFS_TABLE + CAP + s + "\n") == [], s
    assert len(_v95(TABLE + CAP + "점적 방식의 효율은 97%, 살수 방식은 78%이다(3.2절).\n")) == 1


def test_v55_numeric_comparison_not_interpretive():
    """수치 비교(「보다 높」·숫자+%)는 해석 표지가 아니다 — 배치 문장에 붙어도 통과시키지 않는다."""
    body = TABLE + CAP + "왼쪽에는 점적, 오른쪽에는 살수가 있고 점적이 살수보다 높다.\n"
    assert len(_v95(body)) == 1


def test_v55_level_stays_warning():
    spec = load_gate_specs([("core", core_bundle_dir())])["V95"]
    assert spec.level == "경고"
    assert run_selftests({"V95": REGISTRY["V95"]}) == []


# ── V-56 V64 ──

def _v64_cards(cards):
    return REGISTRY["V64"](sample_model(cards=cards))


def test_v56_undeclared_abbr_flagged_on_cards():
    cards = {"3.1": _card("측정값은 LoRaWAN 망으로 서버에 모인다. 예측 오차는 RMSE로 잰다. "
                          "LoRaWAN은 전력이 적게 든다.")}
    out = _v64_cards(cards)
    assert len(out.findings) == 2
    assert all("범용 규칙" in f.msg for f in out.findings)
    assert {t for f in out.findings for t in ("LoRaWAN", "RMSE") if t in f.msg} == {"LoRaWAN", "RMSE"}
    assert all(f.kind == ADVISORY_KIND for f in out.findings)
    assert out.targets_read >= 1


def test_v56_glossed_and_units_pass():
    cards = {"3.1": _card("측정값은 장거리 저전력 무선망(LoRaWAN)으로 모인다. 염도는 2 dS/m 아래다. "
                          "CO2 농도와 NO3 농도를 잰다. RMSE(평균 제곱근 오차)는 작다. "
                          "제II부와 IV장을 본다. 주파수는 900 MHz다.")}
    assert _v64_cards(cards).findings == []


def test_v56_first_use_per_chapter_on_cards():
    """카드 꼴 원고의 장 = 카드 id 첫 마디 — 같은 장(3.1·3.2)에서 한 번 풀면 되고, 다음 장(4.1)에서 다시 푼다."""
    cards = {"3.1": _card("평균 제곱근 오차(RMSE)를 쓴다."),
             "3.2": _card("RMSE가 작다."),
             "4.1": _card("RMSE가 크다.")}
    out = _v64_cards(cards)
    assert [f.loc.split(":")[0] for f in out.findings] == ["4.1|s1"]
    # 장 개요 카드(C1)가 그 장 첫 자리다
    cards = {"C1.1": _card("RMSE가 작다."), "C1": _card("평균 제곱근 오차(RMSE)를 본다.")}
    assert _v64_cards(cards).findings == []


def test_v56_undeclared_tree_generic():
    tree = {"p/c/1.1. 가.md": "## 가\n\nRMSE가 작다.\n"}
    out = REGISTRY["V64"](sample_model(tree=tree))
    assert len(out.findings) == 1 and "범용 규칙" in out.findings[0].msg


def test_v56_generic_is_warning_in_report(tmp_path):
    """V64는 막음 수준이지만 범용 규칙 지적(알림)만이면 경고로 낮춘다(선언한 문서의 수준은 그대로)."""
    cards = {"3.1": _card("예측 오차는 RMSE로 잰다.")}
    model = sample_model(root=tmp_path, cards=cards)
    specs = {"V64": load_gate_specs([("core", core_bundle_dir())])["V64"]}
    rep = run_qc(model, specs, {"V64": REGISTRY["V64"]}, default_config(tmp_path))
    assert rep["summary"]["blocking_total"] == 0 and rep["summary"]["warning_total"] == 1


def test_v56_declared_rule_unchanged():
    tree = {"0.md": "약어는 장마다 처음 나오는 곳에서 푼다.\n\n| FAO | 식량농업기구 |",
            "p/c/1.1. 가.md": "FAO가 정했다. RMSE도 쓴다."}
    out = REGISTRY["V64"](sample_model(
        tree=tree, extra={"terms": {"abbr_rule_sentence": "장마다 처음 나오는 곳에서"}}))
    assert [f.kind for f in out.findings] == [""]  # 약어표의 FAO만 — 수준 그대로
    assert "범용 규칙" not in out.findings[0].msg


# ── V-57 V87 ──

def _v87_tree(text):
    return REGISTRY["V87"](sample_model(tree={"a.md": text})).findings


def test_v57_card_word_and_id_title_flagged():
    text = "## C1 종합 분석\n\n각 카드는 한 가지 방법을 다룬다. 카드뉴스로 알린다.\n"
    out = _v87_tree(text)
    assert len(out) == 2
    kinds = sorted(f.msg.split(":", 1)[0] for f in out)
    assert kinds == ["card_word", "id_title"]


def test_v57_card_word_variants():
    for s, n in (("두 카드의 결론이 같다.", 1), ("카드마다 사례가 있다.", 1),
                 ("자세한 값은 카드 C1.1에 있다.", 1), ("C2.2 카드에서 다룬다.", 1),
                 ("첫 카드는 토양을 본다.", 1), ("이 카드는 원리를 본다.", 1),
                 ("신용카드로 낸다. 카드뉴스를 만든다. SD 카드에 저장한다.", 0),
                 ("교통카드와 체크카드.", 0)):
        assert len(_v87_tree(s)) == n, s


def test_v57_renderer_heading_prefix_not_author_text():
    """렌더러가 붙이는 「<카드 id> — 」 머리는 작성자 글이 아니다 — 그 뒤 제목만 본다."""
    assert _v87_tree("# 3.4 — 종합 분석\n\n본문.\n") == []
    assert len(_v87_tree("# C1.4 — C1 종합 분석\n\n본문.\n")) == 1


def test_v57_on_card_only_draft():
    """렌더 트리가 없는 카드 꼴 원고 — 카드 본문과 제목을 읽는다."""
    cards = {"C1.4": {"title": "C1 종합 분석", "sections": {
        "summary": {"title": "결론", "body": "세 카드는 같은 점을 짚는다."}}},
        "C1.1": {"title": "토양 수분", "sections": {"s1": {"title": "원리",
                                                          "body": "토양 수분을 잰다."}}}}
    out = REGISTRY["V87"](sample_model(cards=cards)).findings
    assert sorted(f.msg.split(":", 1)[0] for f in out) == ["card_word", "id_title"]


def test_v57_card_body_findings_advisory():
    """리뷰 1차 M1 — 카드 꼴 원고의 본문은 이번에 처음 읽는 자리라 옛 꼴(「이 카드」·호출 번호)도 알림 지적."""
    cards = {"3.2": {"sections": {"s1": {"title": "원리",
                                         "body": "이 카드는 원리를 본다. 계산은 3.2.L2에 있다."}}}}
    out = REGISTRY["V87"](sample_model(cards=cards)).findings
    assert len(out) == 2 and all(f.kind == ADVISORY_KIND for f in out)


def test_v57_numeric_section_title_not_id():
    """리뷰 1차 M2 — 숫자만인 절 번호 제목은 독자에게 보이는 정상 번호라 내부 id 제목이 아니다."""
    assert _v87_tree("## 3.4 종합 분석\n\n본문.\n") == []
    assert _v87_tree("## 3 종합 분석\n\n본문.\n") == []
    assert len(_v87_tree("## A2.3 종합 분석\n\n본문.\n")) == 1


def test_v57_clean_sample_passes():
    assert _v87_tree("## 종합 분석\n\n이 절은 두 방법을 견준다. 신용카드 결제.\n") == []
