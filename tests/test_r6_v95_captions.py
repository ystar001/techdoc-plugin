"""요구 R6-2 — 그림·표 설명은 구성 나열이 아니라 이해를 돕게 (v1.12-c5, V95).

캡션과 그 바로 앞뒤 문단이 배치·구성 표지어(「왼쪽에는」「~로 구성된다」「흐름은 ~로 이어진다」)로만
이뤄지고 해석 표지(수치 비교·「보여 준다」「뜻한다」·「따라서」)가 한 문장도 없으면 지적한다.
배치 언급 자체는 막지 않는다 — 해석 문장이 같이 있으면 통과.
"""

import json
import re
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.adapters_output import build_output_model
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import run_qc, run_selftests
from techdoc_core.qc.registry import REGISTRY, sample_model

PLUGIN = Path(__file__).resolve().parents[1]
PROMPTS = PLUGIN / "prompts"
DICT = PLUGIN / "bundles" / "core" / "dicts" / "caption_layout_words.json"

FIG = "```mermaid\nflowchart LR\nA --> B\n```\n\n"


def _card(body: str) -> dict:
    return {"sections": {"s1": {"title": "본문", "body": body}}}


def _v95(model):
    return REGISTRY["V95"](model)


def test_r6_writer_prompts_have_caption_meaning_rule(tmp_path):
    """R6-2 — 작성 지시문 셋과 별첨 지시문 둘이 도표 설명 규칙을 가리킨다. v1.12-k6(설계 C.5 ①)부터 사용자 결정
    꼴 — 「결론과 읽는 법을 쓴다」(설명 필수)에서 「짜임·읽는 법·값을 옮기지 않는다」(QF-007, 금지 쪽)로.
    v1.13 k11: 규칙 본문은 지시문에서 단계 규칙 묶음(brief)으로 옮겼다 — 지시문은 규칙 id 한 줄, 작성 단계 brief에
    QF-007~009 statement와 배치·구성 나열·흐름 서술 꼴의 나쁜 예가 실린다."""
    from techdoc_core.rules.compile import compile_brief

    for name in (
        "tech_card.md",
        "project_card.md",
        "product_card.md",
        "appendix_tech.md",
        "appendix_project.md",
    ):
        text = (PROMPTS / name).read_text(encoding="utf-8")
        assert "단계 규칙 묶음(brief)에 있음" in text, name
        assert "말하는 결론과 읽는 법" not in text, name
        for must in ("QF-007", "QF-008", "QF-009"):
            assert must in text, (name, must)
    brief = compile_brief(tmp_path, "write").path.read_text(encoding="utf-8")
    assert "짜임·읽는 법·값을 글로 옮기지 않는다" in brief
    for must in ("**QF-008**", "**QF-009**", "왼쪽에는", "구성 요소 나열", "흐름은 ~로 이어진다"):
        assert must in brief, must


def test_r6_v95_layout_only_caption_flagged():
    body = FIG + "**그림 1-1.** 관수 제어 구성\n\n왼쪽에는 A, 오른쪽에는 B가 있다.\n"
    out = _v95(sample_model(cards={"1.1": _card(body)}))
    assert len(out.findings) == 1
    assert "그림 1-1" in out.findings[0].msg and out.findings[0].loc.startswith("1.1|")


def test_r6_v95_layout_variants_flagged():
    for desc in (
        "시스템은 센서, 게이트웨이, 서버로 구성된다.",
        "흐름은 수집에서 저장을 거쳐 제어로 이어진다.",
        "구성은 다음과 같다.",
    ):
        body = FIG + f"**그림 1-1.** 관수 제어 구성\n\n{desc}\n"
        assert len(_v95(sample_model(cards={"1.1": _card(body)})).findings) == 1, desc


def test_r6_v95_layout_plus_interpretation_ok():
    body = (
        FIG + "**그림 1-1.** 관수 제어 구성\n\n왼쪽에는 A, 오른쪽에는 B가 있다. "
        "따라서 B 쪽 지연이 A보다 2배 길어 병목은 B다.\n"
    )
    assert _v95(sample_model(cards={"1.1": _card(body)})).findings == []
    # 해석이 앞 문단에 있어도 통과(캡션 바로 앞뒤 문단을 함께 본다)
    body2 = (
        "이 그림은 센서 수가 늘수록 지연이 커진다는 점을 보여 준다.\n\n"
        + FIG
        + "**그림 1-1.** 관수 제어 구성\n\n왼쪽에는 A, 오른쪽에는 B가 있다.\n"
    )
    assert _v95(sample_model(cards={"1.1": _card(body2)})).findings == []


def test_r6_v95_no_layout_words_not_flagged():
    """배치 표지어가 없으면 V95 대상이 아니다(해석 부족은 다른 검토의 몫)."""
    body = FIG + "**그림 1-1.** 관수 제어 구성\n\n센서 값이 서버에 모인다.\n"
    assert _v95(sample_model(cards={"1.1": _card(body)})).findings == []


def test_r6_v95_on_prose_tree():
    """카드가 없으면 원고 트리(md)를 본다."""
    md = "| a | b |\n|---|---|\n| 1 | 2 |\n\n**표 2-1.** 항목\n\n위쪽은 입력, 아래쪽은 출력이다.\n"
    out = _v95(sample_model(tree={"a.md": md}))
    assert len(out.findings) == 1 and out.findings[0].loc.startswith("a.md:")


def _page(main: str) -> str:
    return (
        f'<!doctype html><html><head><title>쪽</title></head><body><main class="article">'
        f"{main}</main></body></html>"
    )


def test_r6_v95_on_webbook_figcaption(tmp_path):
    """웹북 출력 모델의 `<figcaption>`·`<p class="caption">`에도 같은 판정."""
    (tmp_path / "a.html").write_text(
        _page(
            '<figure><img src="x.png"><figcaption>그림 3-1. 장치 배치</figcaption></figure>'
            "<p>왼쪽에는 센서, 오른쪽에는 제어기가 있다.</p>"
            '<div class="table-wrap"><table><tr><td>1</td></tr></table></div>'
            '<p class="caption"><em>표 3-2. 사양 비교</em></p>'
            "<p>위쪽은 센서 사양, 아래쪽은 제어기 사양이다. 제어기 소비전력이 30% 낮다.</p>"
        ),
        encoding="utf-8",
    )
    model = sample_model(root=tmp_path)
    model.output = build_output_model(tmp_path)
    out = _v95(model)
    assert len(out.findings) == 1
    assert out.findings[0].loc.startswith("a.html") and "그림 3-1" in out.findings[0].msg


def test_r6_v95_webbook_caption_already_judged_in_manuscript_not_doubled(tmp_path):
    """원고에서 이미 본 캡션은 웹북에서 다시 세지 않는다(같은 결함 한 번 — F111)."""
    body = FIG + "**그림 1-1.** 관수 제어 구성\n\n왼쪽에는 A, 오른쪽에는 B가 있다.\n"
    (tmp_path / "a.html").write_text(
        _page(
            '<pre class="mermaid">A</pre><p class="caption"><strong>그림 1-1.</strong> 관수 제어 구성</p>'
            "<p>왼쪽에는 A, 오른쪽에는 B가 있다.</p>"
        ),
        encoding="utf-8",
    )
    model = sample_model(root=tmp_path, cards={"1.1": _card(body)})
    model.output = build_output_model(tmp_path)
    assert len(_v95(model).findings) == 1


def test_r6_v95_level_warning():
    spec = load_gate_specs([("core", core_bundle_dir())])["V95"]
    assert spec.level == "경고" and spec.layer == "본체"
    assert run_selftests({"V95": REGISTRY["V95"]}) == []


def test_r6_v95_warning_in_report(tmp_path):
    body = FIG + "**그림 1-1.** 관수 제어 구성\n\n왼쪽에는 A, 오른쪽에는 B가 있다.\n"
    model = sample_model(root=tmp_path, cards={"1.1": _card(body)})
    specs = {"V95": load_gate_specs([("core", core_bundle_dir())])["V95"]}
    rep = run_qc(model, specs, {"V95": REGISTRY["V95"]}, default_config(tmp_path))
    assert rep["summary"]["warning_total"] == 1 and rep["summary"]["blocking_total"] == 0


def test_r6_v95_dict_generic_words():
    """표지어 목록은 사전 파일(범용 한국어만 — 분야 낱말 없음)."""
    d = json.loads(DICT.read_text(encoding="utf-8"))
    assert d["layout"] and d["interpretive"]
    for w in (
        "왼쪽에는 ",
        "오른쪽에는 ",
        "위쪽은 ",
        "아래쪽은 ",
        "구성은 다음과 같다",
        "센서와 서버로 구성된다",
        "흐름은 수집에서 제어로 이어진다",
    ):
        assert any(re.search(p, w) for p in d["layout"]), w
    for w in ("따라서 ", "가까우므로 짧다"):
        assert any(re.search(p, w) for p in d["interpretive"]), w
    # 검증 V-55 — 수치 비교는 도표를 읽으면 아는 것이라 해석 표지가 아니다
    for w in ("B가 A보다 30% 높다", "B가 가장 크다"):
        assert not any(re.search(p, w) for p in d["interpretive"]), w
    assert d["template"] and any(re.search(p, "표 1-1은 항목을 정리한 것이다.") for p in d["template"])
    for w in ("센서 값이 서버에 모인다.", "왼쪽 바퀴를 고친다."):  # 배치 표지어 아님
        assert not any(re.search(p, w) for p in d["layout"]), w


# ── 리뷰 1차: 배치만 적은 설명이 흔한 낱말 하나로 통과하던 것 (R6-2) ──
_MISSED = {
    "보인다 단독": ("관수 장치", "왼쪽에는 센서가 보인다."),
    "캡션 핵심": ("핵심 구성", "왼쪽에는 A, 오른쪽에는 B가 있다."),
    "캡션 차이": ("두 방식의 차이", "왼쪽에는 점적 방식, 오른쪽에는 살수 방식이 있다."),
    "필요한 장치": ("관수 장치", "관수에 필요한 장치는 센서, 밸브, 제어기로 구성된다."),
    "캡션 이유": ("고장 이유 목록", "왼쪽에는 기계 고장, 오른쪽에는 통신 고장이 있다."),
    "특히 가운데": ("제어 구성", "특히 가운데에는 제어기가 있다."),
}


def test_r6_v95_review1_layout_only_with_common_words_flagged():
    """R6-2 리뷰 1차 — 해석 표지는 서술어 꼴로만 본다. 캡션 글은 해석 판정에 넣지 않는다."""
    for name, (cap, desc) in _MISSED.items():
        body = FIG + f"**그림 1-1.** {cap}\n\n{desc}\n"
        assert len(_v95(sample_model(cards={"1.1": _card(body)})).findings) == 1, name


def test_r6_v95_review1_predicate_interpretation_still_ok():
    for desc in (
        "핵심은 B가 A보다 먼저 막힌다는 점이다.",
        "그래서 제어기가 둘 필요하다.",
        "두 방식은 물 사용량 차이가 크다.",
        "이 배치는 센서가 병목이라는 것을 뜻한다.",
        "센서가 가까우므로 지연이 짧다.",
    ):
        body = FIG + f"**그림 1-1.** 구성\n\n왼쪽에는 A, 오른쪽에는 B가 있다. {desc}\n"
        assert _v95(sample_model(cards={"1.1": _card(body)})).findings == [], desc


def test_r6_v95_shares_caption_rule_with_renderer():
    """F71③·R6-2 — 렌더러 캡션 태깅과 V95가 같은 판정 함수를 쓴다(본문 문장은 캡션 아님)."""
    from techdoc_core.text.caption import is_caption_line

    assert is_caption_line("**그림 1-1.** 관수 흐름")
    assert is_caption_line("**표 II.3-1 관측 항목**")
    assert is_caption_line("<strong>그림 1-1.</strong> 관수 흐름")
    assert not is_caption_line("**그림 1**에서 보듯 증가한다.")
    assert not is_caption_line("*그림 2* 참고하라는 문장이다.")
    body = FIG + "**그림 1**에서 보듯 왼쪽에는 A가 있다.\n"
    assert _v95(sample_model(cards={"1.1": _card(body)})).findings == []  # 캡션이 아니다


# ── 리뷰 2차: 판정을 문장 단위로 — 설명 문장이 모두 배치·나열일 때만 지적 (R6-2) ──
_CONCLUSIONS = (
    "결과적으로 서버 한 대가 전체 처리량을 제한한다.",
    "병목은 서버 쪽에 있다.",
    "센서 쪽 지연이 전체 응답을 정한다.",
    "서버를 늘려도 응답은 빨라지지 않는다.",
    "이 구조에서는 서버 용량이 곧 시스템 한계다.",
)

_LAYOUT_ONLY = (
    "왼쪽에는 A, 오른쪽에는 B가 있다.",
    "시스템은 센서, 게이트웨이, 서버로 구성된다.",
    "흐름은 수집에서 저장을 거쳐 제어로 이어진다.",
    "구성은 다음과 같다.",
    "왼쪽에는 센서가 보인다.",
    "관수에 필요한 장치는 센서, 밸브, 제어기로 구성된다.",
    "특히 가운데에는 제어기가 있다.",
    "위쪽은 입력, 아래쪽은 출력이다.",
    "좌측에는 수집 장치, 우측에는 분석 장치가 놓인다.",
    "장치는 입력, 처리, 출력 순서대로 놓여 있다.",
    "위에는 센서가, 아래에는 제어기가 있다.",
    "빨간 선은 기온을, 파란 선은 강수량을 나타낸다.",
    "첫 칸은 지역을, 둘째 칸은 면적을 보여 준다.",
)


def test_r6_v95_review2_conclusion_sentence_passes():
    """R6-2 리뷰 2차 — 배치 표지어 없는 결론 문장 하나가 있으면 해석이 있는 설명이다."""
    for c in _CONCLUSIONS:
        alone = FIG + f"**그림 1-1.** 처리 구조\n\n{c}\n"
        assert _v95(sample_model(cards={"1.1": _card(alone)})).findings == [], c
        mixed = FIG + f"**그림 1-1.** 처리 구조\n\n왼쪽에는 센서, 오른쪽에는 서버가 있다. {c}\n"
        assert _v95(sample_model(cards={"1.1": _card(mixed)})).findings == [], c


def test_r6_v95_review2_layout_only_probes_flagged():
    """R6-2 리뷰 2차 — 배치·나열 문장만으로 된 설명 13꼴(「위에는/아래에는」·「…을 나타낸다」 나열 포함)."""
    for desc in _LAYOUT_ONLY:
        body = FIG + f"**그림 1-1.** 처리 구조\n\n{desc}\n"
        assert len(_v95(sample_model(cards={"1.1": _card(body)})).findings) == 1, desc
    two = FIG + "**그림 1-1.** 처리 구조\n\n" + " ".join(_LAYOUT_ONLY[:3]) + "\n"
    assert len(_v95(sample_model(cards={"1.1": _card(two)})).findings) == 1


def test_r6_v95_review2_meaning_statement_not_layout():
    """뜻을 말하는 한 문장 「…을 보여 준다」(나열 아님)는 배치 문장이 아니다."""
    body = (
        FIG + "**그림 1-1.** 처리 구조\n\n이 그림은 센서가 늘수록 지연이 커진다는 점을 보여 준다.\n"
    )
    assert _v95(sample_model(cards={"1.1": _card(body)})).findings == []
