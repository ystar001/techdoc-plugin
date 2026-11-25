"""통화 판별 하나로 (v1.12-b2 — F74①·F83⑤). 통화 쪽을 닫힌 꼴로 정의한다."""
import pytest

from techdoc_core.text.currency import is_currency


@pytest.mark.parametrize("seg", [
    "2(m+s)", "1/n", "0 < e(X) < 1", r"n \ge 15/q", "2 \\",
])
def test_f74_math_segments_are_not_currency(seg):
    assert is_currency(seg) is False


@pytest.mark.parametrize("seg", ["1,220 이다", "670M 규모", "25 USD", "210달러"])
def test_f74_currency_closed_form(seg):
    assert is_currency(seg) is True


def test_f74_boundary_plain_integer_is_not_currency():
    assert is_currency("5") is False


def test_f83_decimal_amount_with_trailing_text_is_currency():
    assert is_currency("2889.39 … ") is True
    assert is_currency("3.14") is False


def test_f74_qc_uses_same_rule():
    from techdoc_core.qc import math_hangul

    # 닫힌 꼴 통화는 수식 짝에서 빠진다 / 한글 든 수식 $2(영농)$은 수식으로 남는다
    assert math_hangul.scan_md("값 $1,220 과 $670M 그리고 $영농$") == [(1, "맨", "영농")]
    assert [k for _, k, _ in math_hangul.scan_md("$2 영농$")] == ["맨"]


@pytest.mark.parametrize("seg", [
    "0.05 < p", r"0.95 \le x", r"0.10 \cdot a", "1.00 + x", "0.05 < p ", "5 = x ",
])
def test_f74_decimal_math_not_currency(seg):
    assert is_currency(seg) is False


@pytest.mark.parametrize("seg", ["420 이다 그리고 ", "5 이다 ", "2889.39 … ", "12.50 이고 "])
def test_f83_bare_amount_followed_by_prose_is_currency(seg):
    assert is_currency(seg) is True


_X1_LINE = ("MoARD의 2024 회계연도 예산은 약 ILS 5B(약 $1.3B)·이스라엘 GDP 약 $570B의 약 0.23%·"
            "미국 농무부(USDA) $232.7B의 약 1/180 수준·한국 농림축산식품부 약 $15B의 약 1/12 수준의 기준선이다.")


@pytest.mark.parametrize("seg", ["1.3B)·이스라엘 GDP 약 ", "570B의 약 0.23%·", "232.7B의 약 1/180 수준·",
                                 "15B의 약 1/12 수준의", "2T", "3bn 규모", "4조", "5.5K,"])
def test_f74_magnitude_suffix_amount_is_currency(seg):
    assert is_currency(seg) is True


def test_f74_f83_series_line_magnitude_amounts_are_not_math():
    from techdoc_core.qc import math_hangul
    from techdoc_core.renderers.webbook_md2html import protect_math

    _, store = protect_math(_X1_LINE)
    assert store == []
    assert math_hangul.scan_md(_X1_LINE) == []
    _, s2 = protect_math("$10^3$ 과 $x$ 그리고 $570B의 값")
    assert s2 == ["$10^3$", "$x$"]
