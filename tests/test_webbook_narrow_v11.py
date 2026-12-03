"""좁은 화면(400px) 쪽 전체 가로 밀림 (검증 V-11) — 넘친 요소 찾기와 웹 폭 규칙.

실측(v1.12.1 Task 2 Step 1)에서 400px 쪽 넘침의 원인은 두 갈래였다:
① 본문 문단·목록 안의 끊을 곳 없는 긴 낱말(경로·식별자 나열, 긴 인라인 code) — `overflow-wrap`이 없음.
② MathJax 수식 — 디스플레이 수식 상자(`mjx-container[display]`) 속 SVG와 문단·목록 안 인라인 수식.
표는 이미 상자 안 가로 이동이라 규칙을 바꾸지 않는다. 합성 입력만 쓴다(원고 글 없음).
브라우저가 필요한 시험은 없으면 사유를 밝히고 건너뛴다.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from techdoc_core.renderers.webbook import ASSETS_DIR, WebbookExporter

WIDTH = 400


def _require_browser():
    from techdoc_core.render.measure import MeasureUnavailableError, browser_session
    try:
        with browser_session():
            pass
    except MeasureUnavailableError as e:
        pytest.skip(f"브라우저 실측 불가: {e}")


# ── 넘친 요소 찾기 ──────────────────────────────────────────────────
def test_v11_overflow_elements_lists_offender():
    """화면보다 넓은 고정 폭 요소는 목록에 — 넘침을 숨기는(가로 이동) 상자 안 요소·고정 위치 요소는 빼고,
    가장 바깥 요소만. 끊을 곳 없는 글이 넘친 문단은 그 문단(글 마디의 부모)을 낸다."""
    from techdoc_core.render.measure import browser_session, overflow_elements

    _require_browser()
    html = ('<!doctype html><html><body style="margin:0">'
            '<div class="wide-x" style="width:600px"><span class="inner" style="display:inline-block;'
            'width:580px">x</span></div>'
            '<div class="scroller" style="overflow-x:auto"><div class="hidden-wide" style="width:900px">'
            'y</div></div>'
            '<div class="fixed-x" style="position:fixed;left:350px;width:300px">z</div>'
            '<p class="long-word">' + "a" * 120 + '</p>'
            '<p class="ok">짧은 문단</p></body></html>')
    with browser_session() as browser:
        page = browser.new_page(viewport={"width": WIDTH, "height": 600})
        try:
            page.set_content(html)
            got = overflow_elements(page, WIDTH)
        finally:
            page.close()
    sels = [g["selector"] for g in got]
    assert any(s.endswith("div.wide-x") for s in sels), sels
    assert any(s.endswith("p.long-word") for s in sels), sels
    assert not any("inner" in s or "hidden-wide" in s or "fixed-x" in s or "p.ok" in s for s in sels)
    for g in got:
        assert set(g) == {"selector", "text40", "right_px"}
        assert g["right_px"] > WIDTH and len(g["text40"]) <= 40


# ── 요소 종류마다: 합성 웹북에서 400px 쪽 폭 안 ───────────────────────
_SUM = "+".join(f"x_{{{i}}}" for i in range(1, 41))
_LONG_PATH = "·".join(f"trial_dir_{i}/result_file_{i}.md" for i in range(6))
_PAGES = {
    "1.1": "# 긴 낱말\n\n합성 기록을 살폈다(" + _LONG_PATH + ")고 적는다.\n\n- 목록 항목("
           + _LONG_PATH + ")\n",
    "1.2": "# 긴 인라인 코드\n\n식별자 `" + "very_long_identifier_name_" * 5 + "end`를 쓴다.\n",
    "1.3": "# 디스플레이 수식\n\n합성 문단.\n\n$$\n" + _SUM + "\n$$\n\n뒤 문단.\n",
    "1.4": "# 인라인 수식\n\n문단 속 수식 $" + _SUM + "$ 끝.\n\n- 목록 속 수식 $" + _SUM + "$\n",
}


@pytest.fixture(scope="module")
def narrow(tmp_path_factory) -> dict[str, dict]:
    from techdoc_core.render.measure import MeasureUnavailableError, measure_web_overflow

    root = tmp_path_factory.mktemp("v11")
    md = root / "md" / "Part-본문"
    md.mkdir(parents=True)
    for cid, text in _PAGES.items():
        (md / f"{cid}.md").write_text(text, encoding="utf-8")
    wb = root / "wb"
    WebbookExporter().export_md_dir(root / "md", wb)
    try:
        rows = measure_web_overflow(wb, width=WIDTH)
    except MeasureUnavailableError as e:
        pytest.skip(f"브라우저 실측 불가: {e}")
    return {Path(r["page"]).stem: r for r in rows}


def _fits(narrow: dict, cid: str, kind: str) -> None:
    row = narrow[cid]
    assert row["scroll_width"] <= WIDTH, f"{kind}: 쪽 폭 {row['scroll_width']} — {row['elements']}"
    assert row["elements"] == []


def test_v11_long_word_fits_400(narrow):
    _fits(narrow, "1.1", "긴 낱말(경로·식별자 나열)")


def test_v11_inline_code_fits_400(narrow):
    _fits(narrow, "1.2", "긴 인라인 code")


def test_v11_display_math_fits_400(narrow):
    _fits(narrow, "1.3", "디스플레이 수식")


def test_v11_inline_math_fits_400(narrow):
    _fits(narrow, "1.4", "인라인 수식")


def test_v11_measure_rows_shape(narrow):
    """쪽마다 {page, scroll_width, elements} — 표지·차례 쪽도 잰다."""
    assert {"index", "contents", "1.1", "1.2", "1.3", "1.4"} <= set(narrow)
    for r in narrow.values():
        assert set(r) == {"page", "scroll_width", "elements"}


# ── 규칙: 수식은 줄이지 않고 가로 이동, 화면에만, 표 규칙 그대로 ───────────
def _reader_css() -> str:
    return (ASSETS_DIR / "webbook-reader.css").read_text(encoding="utf-8")


def _screen_block(css: str) -> str:
    m = re.search(r"/\* ── 좁은 화면 넘침[^*]*\*/\s*@media screen\{(.*?)\n\}", css, re.S)
    assert m, "좁은 화면 넘침 규칙(@media screen) 묶음이 없다"
    return m.group(1)


def test_v11_math_scrolls_not_scales():
    """수식 상자는 가로 이동(overflow-x:auto) — 축소(scale·zoom·svg max-width:100%)가 없다."""
    block = _screen_block(_reader_css())
    m = re.search(r"mjx-container\[display=\"true\"\]\{[^}]*\}", block)
    assert m and "overflow-x:auto" in m.group(0)
    # 인라인 수식 상자는 기준선 보정을 아는 브라우저에서만(리뷰 I1) — 모르면 모든 인라인 수식이 뜬다
    sup = re.search(r"@supports \(baseline-source:first\)\{(.*?)\n  \}", block, re.S)
    assert sup, "인라인 수식 규칙이 @supports (baseline-source:first) 안에 없다"
    inline = re.search(r"mjx-container:not\(\[display=\"true\"\]\)\{[^}]*\}", sup.group(1))
    assert inline and "overflow-x:auto" in inline.group(0)
    assert "baseline-source:first" in inline.group(0)  # 글줄 기준선을 지킨다
    outside = block.replace(sup.group(0), "")
    assert not re.search(r"mjx-container:not\(\[display=\"true\"\]\)\{", outside)
    # 모르는 브라우저의 대체 규칙: 수식이 든 문단만 가로 이동 상자(기준선 그대로), 목록 항목은 아님(표지 잘림)
    fb = re.search(r"@supports not \(baseline-source:first\)\{(.*?)\n  \}", block, re.S)
    assert fb and "p:has(>mjx-container" in fb.group(1) and "overflow-x:auto" in fb.group(1)
    assert "li:has(" not in block
    # N-4(재검토): overflow-x:auto만 주면 overflow-y가 auto로 계산돼 세로 막대가 생길 수 있다 — 세로는
    # 막대 없이(hidden) 두고 수식 글자가 상자 밖으로 삐져나온 몫은 위아래 안쪽 여백으로 받는다
    assert "overflow-y:hidden" in fb.group(1)
    assert re.search(r"padding-block:[^;}]+", fb.group(1))
    assert not re.search(r"(?<!text-)transform\s*:\s*scale|\bzoom\s*:", block)
    assert not re.search(r"svg\s*\{[^}]*max-width:\s*100%", block)
    assert "overflow-wrap:break-word" in block


def test_v11_rules_are_screen_only():
    """책 PDF(인쇄)는 같은 읽기 층을 싣는다 — 인쇄에서 수식 상자가 가로 이동(=잘림)이 되지 않게 화면에만."""
    css = _reader_css()
    outside = css.replace(_screen_block(css), "")
    assert "mjx-container" not in outside


# 표 칸 줄바꿈 규칙 스냅숏 — 좁은 화면에서 이미 시리즈보다 나은 규칙(상자 안 가로 이동)을 바꾸지 않는다
_TABLE_RULES = (
    ".table-wrap{overflow-x:auto;margin:1.6rem 0;border:var(--tok-web-line-hair) solid var(--line);"
    "border-radius:var(--tok-web-radius-box);\n  box-shadow:var(--tok-web-shadow-subtle)}",
    "table{border-collapse:collapse;width:100%;font-size:.9rem}",
    "th,td{padding:.68rem .95rem;text-align:left;border-bottom:var(--tok-web-line-hair) solid var(--line)}",
    "thead th{background:var(--th-bg);color:var(--th-fg);font-weight:650;letter-spacing:.01em;\n"
    "  border-bottom:0;white-space:nowrap}",
)


def test_v11_tables_rule_unchanged(tmp_path):
    md = tmp_path / "md" / "Part-본문"
    md.mkdir(parents=True)
    (md / "1.1.md").write_text("# 표\n\n| 가 | 나 |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
    WebbookExporter().export_md_dir(tmp_path / "md", tmp_path / "wb")
    base = (tmp_path / "wb" / "assets" / "webbook.css").read_text(encoding="utf-8")
    for rule in _TABLE_RULES:
        assert rule in base, rule
    reader = _reader_css()
    assert ".article table{font-size:var(--tok-web-size-small)}" in reader
    assert not re.search(r"\b(table|th|td|thead|tbody|tr)\b", _screen_block(reader))
