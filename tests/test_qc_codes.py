"""V90 기본 꼴·허용 사전·선형 시간 (v1.12-f3 — v1.11-c 리뷰, F75 후속)."""
from __future__ import annotations

import time

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.qc.registry import REGISTRY, sample_model


def _card(body: str) -> dict:
    return {"sections": {"s1": {"body": body}}}


def _table(*rows: tuple[str, str]) -> str:
    return "| 코드 | 뜻 |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows) + "\n"


def _findings(cards, **kw):
    return REGISTRY["V90"](sample_model(cards=cards, **kw)).findings


def test_v90_ignores_co2_pm10():
    """화학식·측정 단위 꼴(CO2·PM10·PM2.5·H2O·NH3·CH4·N2O·NO2·SO2)은 코드가 아니다."""
    a = _table(("CO2", "이산화탄소"), ("PM10", "미세먼지"), ("PM2.5", "초미세먼지"),
               ("H2O", "물"), ("NH3", "암모니아"), ("CH4", "메탄"), ("N2O", "아산화질소"),
               ("NO2", "이산화질소"), ("SO2", "이산화황"))
    b = _table(("CO2", "탄소 배출량"), ("PM10", "입자 지수"), ("PM2.5", "다른 뜻"),
               ("H2O", "수분"), ("NH3", "질소 화합물"), ("CH4", "가스"), ("N2O", "온실가스"),
               ("NO2", "대기 오염물"), ("SO2", "황 산화물"))
    assert _findings({"3.1": _card(a), "5.1": _card(b)}) == []


def test_v90_allow_dict_covers_single_letter_formulas():
    """한 글자 + 숫자 꼴이어도 O3·A4 같은 범용 허용 사전 항목은 세지 않는다."""
    a = _table(("O3", "오존"), ("A4", "용지 규격"))
    b = _table(("O3", "세 번째 선택지"), ("A4", "네 번째 항목"))
    assert _findings({"3.1": _card(a), "5.1": _card(b)}) == []


def test_v90_still_flags_e1_l4_conflict():
    """F75 표본: 한 글자 + 숫자(E1·L4)는 기본 꼴 — 절마다 다른 뜻이면 경고."""
    a = _table(("E1", "무작위 대조 시험"), ("L4", "에스컬레이션 4단계"))
    b = _table(("E1", "비용 항목 식별"), ("L4", "발현 4개월 이내"))
    got = _findings({"8.3": _card(a), "19.1": _card(b)})
    assert sorted(f.msg.split(" ")[0] for f in got) == ["E1", "L4"]


def test_v90_hyphen_codes_with_two_or_three_letters():
    a, b = _table(("OP-30", "공정 30")), _table(("OP-30", "운영 30"))
    assert len(_findings({"1.1": _card(a), "2.1": _card(b)})) == 1
    # 2~3글자 + 숫자(하이픈 없음)는 기본 꼴이 아니다
    a, b = _table(("OP30", "공정 30")), _table(("OP30", "운영 30"))
    assert _findings({"1.1": _card(a), "2.1": _card(b)}) == []


def test_v90_project_pattern_widens():
    a, b = _table(("XY10", "공정 번호")), _table(("XY10", "장비 번호"))
    cards = {"1.1": _card(a), "2.1": _card(b)}
    assert _findings(cards) == []  # 기본 꼴이 아님
    got = _findings(cards, extra={"code_namespace": {"pattern": r"[A-Z]{2,3}\d{1,3}"}})
    assert [f.msg.split(" ")[0] for f in got] == ["XY10"]


def test_v90_one_finding_per_token():
    cards = {f"{i}.1": _card(_table(("E1", f"뜻 {i}번 서로 다른 정의 {'가나다라마'[i]}")))
             for i in range(5)}
    got = _findings(cards)
    assert len(got) == 1 and got[0].msg.split(" ")[0] == "E1"
    # 절 목록이 글에 모두 들어간다
    assert all(f"{i}.1" in got[0].msg for i in range(5))


def test_v90_linear_time():
    """토큰 5,000개 · 절 500개 — 한 토큰이 절마다 다르게 정의된 경우를 포함해 1초 이내."""
    cards = {}
    for s in range(500):
        rows = [(f"AB-{s % 100}{k}", f"뜻 {s} {k}") for k in range(9)]
        rows.append(("Q-01", f"서로 다른 {s} 정의 {s * 7919 % 1000}"))
        cards[f"{s}.1"] = _card(_table(*rows))
    model = sample_model(cards=cards)
    t0 = time.perf_counter()
    out = REGISTRY["V90"](model)
    assert time.perf_counter() - t0 < 1.0
    assert any(f.msg.startswith("Q-01") for f in out.findings)
