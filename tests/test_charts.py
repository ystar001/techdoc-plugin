"""차트 블록 → 인라인 SVG (v1.12-c3, F71① 부분 대응·F91 웹 부분 일부).

종류 5종(+scatter·box·timeline·stacked_bar)·width/height·`<br/>` 글자 노출 0·어절 줄바꿈·
하한 글자 크기·결정성·오류 상자.
"""
import json
import re

import pytest

from techdoc_core.design.tokens import load_tokens
from techdoc_core.renderers.charts import render_chart, render_chart_block, render_error
from techdoc_core.renderers.webbook_md2html import has_math, md_to_html

TOK = load_tokens()

SPECS = {
    "bar": {"type": "bar", "title": "수확량", "categories": ["A", "B", "C"], "values": [3, 5, 2],
            "ylabel": "수량(t)", "xlabel": "품종"},
    "paired_bar": {"type": "paired_bar", "categories": ["봄", "여름"],
                   "series": {"실측": [1, 2], "추정": [1.5, 2.5]}, "ylabel": "값", "xlabel": "계절"},
    "line": {"type": "line", "x": ["1월", "2월", "3월"], "series": {"기온": [3, 6, 9]},
             "xlabel": "월", "ylabel": "도"},
    "radar": {"type": "radar", "axes": ["가", "나", "다"], "series": {"s": [1, 2, 3]}},
    "heatmap": {"type": "heatmap", "rows": ["r1", "r2"], "cols": ["c1", "c2"],
                "matrix": [[1, 2], [3, 4]]},
    "scatter": {"type": "scatter", "points": [[1, 2], [2, 3], [3, 5]], "xlabel": "x", "ylabel": "y",
                "fit": True},
    "box": {"type": "box", "categories": ["a", "b"], "values": [[1, 2, 3, 4], [2, 3, 4, 8]],
            "xlabel": "군", "ylabel": "값"},
    "timeline": {"type": "timeline", "rows": [{"label": "조사", "start": 0, "end": 3}],
                 "xlabel": "주", "ylabel": "작업"},
    "stacked_bar": {"type": "stacked_bar", "parts_of": "sum", "categories": ["a", "b"],
                    "series": {"x": [1, 2], "y": [2, 1]}, "xlabel": "군", "ylabel": "값"},
}


def _text_of(svg: str) -> str:
    return "".join(re.findall(r">([^<>]+)<", svg))


@pytest.mark.parametrize("kind", sorted(SPECS))
def test_f71_each_kind_renders(kind):
    svg = render_chart(SPECS[kind], TOK)
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>"), svg[:120]
    assert "chart-error" not in svg


@pytest.mark.parametrize("kind", sorted(SPECS))
def test_svg_has_width_height(kind):
    """F71 부수 발견 — width/height가 없으면 본문 폭까지 늘어난다. viewBox와 같은 값."""
    svg = render_chart(SPECS[kind], TOK)
    head = re.match(r"<svg [^>]*>", svg).group(0)
    w = re.search(r'\swidth="(\d+(?:\.\d+)?)"', head)
    h = re.search(r'\sheight="(\d+(?:\.\d+)?)"', head)
    vb = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', head)
    assert w and h and vb
    assert float(w.group(1)) == float(vb.group(1)) and float(h.group(1)) == float(vb.group(2))
    assert "xmlns=" in head and 'role="img"' in head


def test_no_br_text():
    """F91 시리즈 판 1 — 항목 이름 속 `<br/>`가 글자로 노출되지 않는다(줄바꿈으로)."""
    spec = {"type": "bar", "categories": ["첫째<br/>둘째", "셋째<br>넷째", "x<BR />y"],
            "values": [1, 2, 3], "title": "제목<br/>둘", "note": "각주<br/>끝"}
    svg = render_chart(spec, TOK)
    assert "&lt;br" not in svg.lower() and "<br" not in svg.lower()
    assert "첫째" in svg and "둘째" in svg


def test_korean_wrap_on_eojeol():
    """어절 단위로만 접는다 — 낱말 가운데에서 끊지 않는다."""
    cat = "스마트 농업 데이터 플랫폼 구축사업 추진현황"
    spec = {"type": "bar", "categories": [cat, "다른 항목 이름도 길게 이어진다"],
            "values": [3, 4], "ylabel": "건"}
    svg = render_chart(spec, TOK)
    words = set(cat.split()) | {"다른", "항목", "이름도", "길게", "이어진다"}
    texts = re.findall(r"<(?:text|tspan)\b[^>]*>([^<]+)</", svg)
    for t in texts:
        for tok in t.split():
            # 글자 조각이 어절의 접두·접미 조각이면 안 된다(어절 전체이거나 이 그림의 다른 글)
            if any(tok != wd and wd.startswith(tok) and len(tok) > 1 for wd in words):
                pytest.fail(f"낱말 가운데 끊김: {tok!r}")
    joined = " ".join(texts)
    for wd in cat.split():
        assert wd in joined, wd


def test_long_word_grows_canvas_not_cut():
    """한 어절이 칸보다 길어도 글자를 끊지 않고 캔버스를 키운다."""
    word = "초장문어절" * 8
    svg = render_chart({"type": "bar", "categories": [word, "b"], "values": [1, 2],
                        "ylabel": "u"}, TOK)
    assert word in svg


def test_min_text_px_respected():
    """토큰 fig.text_px가 하한(web.size.diagram_min) 아래여도 그림 글자는 11px 아래로 안 내려간다."""
    floor = TOK.px("web.size.diagram_min")
    for kind in ("bar", "line", "radar", "heatmap"):
        svg = render_chart(SPECS[kind], TOK)
        px = float(re.search(r'data-text-px="([\d.]+)"', svg).group(1))
        assert px >= floor, (kind, px)

    from techdoc_core.design.tokens import Token, Tokens
    low = Tokens({n: TOK.token(n) for n in TOK.names()}, theme=TOK.theme)
    low._e["fig.text_px"] = Token("fig.text_px", 8, "px", "readability", "t", "project")
    svg = render_chart(SPECS["bar"], low)
    assert float(re.search(r'data-text-px="([\d.]+)"', svg).group(1)) >= floor


def test_f91_font_and_color_from_tokens():
    """글꼴은 본문 글꼴 토큰, 계열 색은 color.chart.s0~, 리터럴 색이 새지 않는다."""
    svg = render_chart(SPECS["paired_bar"], TOK)
    assert "Pretendard" in svg and "Malgun Gothic" in svg
    assert TOK.get("color.chart.s0").lower() in svg.lower()
    assert TOK.get("color.chart.s1").lower() in svg.lower()
    assert "<style" not in svg and "<script" not in svg and "http" not in svg.replace(
        "http://www.w3.org/2000/svg", "")


def test_chart_deterministic():
    """같은 입력 → 같은 바이트(랜덤 id·타임스탬프 없음). id는 내용 해시."""
    for kind, spec in SPECS.items():
        a = render_chart(spec, TOK)
        b = render_chart(json.loads(json.dumps(spec)), load_tokens())
        assert a == b, kind
    a = render_chart(SPECS["bar"], TOK)
    ident = re.search(r'\bid="(chart-[0-9a-f]+)"', a).group(1)
    assert ident == re.search(r'\bid="(chart-[0-9a-f]+)"',
                              render_chart(SPECS["bar"], TOK)).group(1)
    assert ident != re.search(r'\bid="(chart-[0-9a-f]+)"',
                              render_chart(SPECS["line"], TOK)).group(1)


def test_chart_error_box():
    """명세 오류는 가시적 오류 상자(V91 chart-error)이고 원문 일부를 보여 준다."""
    box = render_error("나쁜 명세", "{raw}")
    assert 'class="chart-error"' in box and "나쁜 명세" in box and "{raw}" in box
    out = render_chart_block("{not json", TOK)
    assert "chart-error" in out
    out2 = render_chart_block(json.dumps({"type": "nope"}), TOK)
    assert "chart-error" in out2
    out3 = render_chart_block(json.dumps({"type": "stacked_bar", "series": {"a": [1], "b": [2]}}), TOK)
    assert "chart-error" in out3  # parts_of 가드
    ok = render_chart_block(json.dumps(SPECS["bar"]), TOK)
    assert "chart-error" not in ok and 'class="chart-fig"' in ok


def test_md_chart_fence_to_svg_and_error_reported():
    """md ```chart → 인라인 SVG, 오류 명세는 상자 + 보고(조용히 사라지지 않는다), 캡션 보존."""
    md = ("앞 글.\n\n```chart\n" + json.dumps(SPECS["bar"], ensure_ascii=False)
          + "\n```\n\n*그림 1. 수확량*\n\n```chart\n{깨짐\n```\n\n*그림 2. 깨진 차트*\n")
    errs: list = []
    html, _ = md_to_html(md, chart_tokens=TOK, chart_errors=errs)
    assert html.count("<svg") == 1 and "chart-fig" in html
    assert html.count('class="chart-error"') == 1
    assert "그림 1. 수확량" in html and "그림 2. 깨진 차트" in html
    assert len(errs) == 1 and "JSON" in errs[0]
    assert "```" not in html and "CHTBLOCK" not in html


def test_chart_fence_json_dollar_not_math():
    """차트 JSON 속 `$`가 수식 보호에 걸리지 않는다."""
    spec = dict(SPECS["bar"], ylabel="$ 단위", note="$5 와 $6")
    md = "```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n"
    assert not has_math(md)
    html, _ = md_to_html(md, chart_tokens=TOK)
    assert "$ 단위" in html


def test_f71_webbook_export_inlines_chart_and_reports_failure(tmp_path):
    """웹북 쪽에 SVG가 들어가고, 못 그린 차트는 상자·캡션 보존 + stats 보고. 두 번 내보내도 쪽 바이트 같음."""
    from techdoc_core.renderers.webbook import WebbookExporter

    md_dir = tmp_path / "md"
    (md_dir / "Part-본문").mkdir(parents=True)
    body = ("# 1.1 차트 장\n\n본문.\n\n```chart\n" + json.dumps(SPECS["line"], ensure_ascii=False)
            + "\n```\n\n*그림 1. 기온*\n\n```chart\n{깨짐\n```\n\n*그림 2. 깨짐*\n")
    (md_dir / "Part-본문" / "1.1.md").write_text(body, encoding="utf-8")
    pages = []
    for name in ("a", "b"):
        out = tmp_path / name
        stats = WebbookExporter().export_md_dir(md_dir, out, title="t")
        pages.append((out / "Part-본문" / "1.1.html").read_bytes())
    page = pages[0].decode("utf-8")
    assert "<svg" in page and 'class="chart-error"' in page
    assert "그림 1. 기온" in page and "그림 2. 깨짐" in page
    assert stats["chart_errors"] and "JSON" in stats["chart_errors"][0]
    assert pages[0] == pages[1]


def test_f71_duplicate_spec_unique_ids_deterministic():
    """같은 명세가 한 쪽에 두 번 나와도 SVG id가 겹치지 않고, 두 번 빌드해도 바이트가 같다."""
    code = json.dumps(SPECS["bar"], ensure_ascii=False)
    md = f"```chart\n{code}\n```\n\n*a*\n\n```chart\n{code}\n```\n\n*b*\n\n```chart\n{code}\n```\n"
    h1, _ = md_to_html(md, chart_tokens=TOK)
    h2, _ = md_to_html(md, chart_tokens=load_tokens())
    ids = re.findall(r'<svg[^>]*\sid="([^"]+)"', h1)
    assert len(ids) == 3 and len(set(ids)) == 3
    assert ids[1].endswith("-2") and ids[2].endswith("-3") and not ids[0].endswith("-2")
    assert h1 == h2


@pytest.mark.parametrize("theme", ["light", "green", "premium", "slate"])
def test_chart_series_contrast_and_cvd_safe_on_every_theme(theme):
    """가독성 — 계열 색 6종: 시트 바탕 대비 3:1 이상(WCAG 1.4.11) + 정상·제2색약·제1색약 시뮬레이션에서
    계열끼리 최소 ΔE76 15 이상(색만으로 구분이 무너지지 않는다). 회색 계열 색 금지."""
    from techdoc_core.renderers.charts import _contrast, _rgb
    from tests.cvd_helpers import min_pairwise
    t = load_tokens(theme=theme)
    sheet = _rgb(t.get("color.theme.sheet"))
    cols = [t.get(f"color.chart.s{i}") for i in range(6)]
    for i, c in enumerate(cols):
        assert _contrast(_rgb(c), sheet) >= 3.0, (theme, i, c)
        r, g, b = (int(c.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4))
        assert max(r, g, b) - min(r, g, b) >= 40, (theme, i, c, "회색 계열 색")
    for kind in ("normal", "deutan", "protan"):
        de, pair = min_pairwise(cols, kind)
        assert de >= 15, (theme, kind, round(de, 1), pair, [cols[pair[0]], cols[pair[1]]])


def test_line_series_not_color_only():
    """선 그래프: 계열 1 이상은 색 말고도 선 무늬·점 모양이 서로 다르다(색이 유일한 단서가 아님)."""
    spec = {"type": "line", "x": ["a", "b", "c"], "xlabel": "x", "ylabel": "y",
            "series": {f"s{k}": [1 + k, 2 + k, 3 + k] for k in range(6)}}
    svg = render_chart(spec, TOK)
    paths = re.findall(r"<polyline[^>]*>", svg)
    assert len(paths) == 6
    dashes = [re.search(r'stroke-dasharray="([^"]*)"', p).group(1) if "stroke-dasharray" in p else "" for p in paths]
    assert len(set(dashes)) == 6, dashes
    marks = [m for m in re.findall(r'data-marker="(\w+)"', svg)]
    assert len(set(marks)) >= 4, marks


# ── v1.12-c7 — 비공개 웹북 대조 회귀(c6)가 찾은 차트 결함 P4·P5 (합성 자료) ──
C7_CITE = [{"id": "REF-301", "authors": ["Kim, C."], "year": 2020, "title": "T1"},
           {"id": "REF-302", "authors": ["Lee, Y."], "year": 2021, "title": "T2"}]


def test_f71_c7_p4_chart_caption_kept():
    """c7 P4 (F71① 후속) — 차트 JSON의 `caption`을 버리지 않고 `<figcaption>`으로 싣는다(내용 보존).
    캡션 속 인용은 저자-연도 링크로 바뀐다."""
    from techdoc_core.renderers.cite import CiteIndex

    spec = dict(SPECS["bar"], caption="품종별 수확량 — 3년 평균 [REF-301].")
    html, _ = md_to_html("```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n",
                         refs_href="r.html", cite=CiteIndex(C7_CITE))
    cap = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", html, re.S)
    assert cap, html[-300:]
    assert "품종별 수확량 — 3년 평균" in cap.group(1)
    assert 'href="r.html#ref-301"' in cap.group(1) and "Kim, 2020" in cap.group(1)
    assert "REF-301" not in re.sub(r"<[^>]+>", "", html)
    # 인용 색인이 없어도 캡션 글은 남는다
    plain, _ = md_to_html("```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n")
    assert "품종별 수확량 — 3년 평균" in plain and "<figcaption" in plain
    # 그리지 못한 차트도 캡션은 남는다
    bad = {"type": "nope", "caption": "못 그린 차트의 캡션"}
    errs: list[str] = []
    out = render_chart_block(json.dumps(bad, ensure_ascii=False), TOK, errs)
    assert errs and "못 그린 차트의 캡션" in out


def test_f89_c7_p5_chart_svg_text_has_no_ref_numbers():
    """c7 P5 (F89 후속) — 차트 제목·범례·축·각주 속 `[REF-n]`은 SVG 안에서 링크 없는 저자-연도 글로.
    목록에 없는 번호는 「[출처 미확인]」. 렌더 HTML에 `REF-\\d` 글자 0."""
    from techdoc_core.renderers.cite import CiteIndex

    spec = {"type": "paired_bar", "title": "수량 비교 [REF-301]", "categories": ["봄", "여름"],
            "series": {"실측 [REF-302]": [1, 2], "추정": [1.5, 2.5]},
            "xlabel": "계절 (REF-301)", "ylabel": "값", "note": "자료: [REF-301][REF-302], [REF-999]"}
    cite = CiteIndex(C7_CITE)
    html, _ = md_to_html("```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n",
                         refs_href="r.html", cite=cite)
    svg = re.search(r"<svg.*?</svg>", html, re.S).group(0)
    assert not re.search(r"REF-\d", svg), svg
    text = _text_of(svg)
    assert "(Kim, 2020)" in text and "Lee, 2021" in text and "[출처 미확인]" in text
    assert "<a " not in svg  # SVG 안은 링크 없이 글자만
    assert "REF-999" in cite.missing
    # 결정적 — 같은 입력 같은 바이트
    again, _ = md_to_html("```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n",
                          refs_href="r.html", cite=CiteIndex(C7_CITE))
    assert again == html


def test_f89_c7_i1_chart_only_citation_listed_in_references(tmp_path):
    """c7 리뷰 I1 — 차트 명세(제목·범례·축·각주·caption)에서만 인용한 문헌도 쓰인 문헌으로 센다:
    저자-연도로 보이고(「[출처 미확인]」 아님) 참고문헌 쪽에 실리며, 목록 밖 번호는 missing으로 보고."""
    from techdoc_core.renderers.cite import CiteIndex, scan_text
    from techdoc_core.renderers.webbook import WebbookExporter

    spec = {"type": "bar", "title": "수량 [REF-301]", "categories": ["A", "B"], "values": [1, 2],
            "note": "자료: [REF-999]", "caption": "품종 비교 [REF-302]."}
    fence = "```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n"
    md_dir = tmp_path / "md"
    (md_dir / "Part-본문").mkdir(parents=True)
    (md_dir / "Part-본문" / "1.1.md").write_text("# 1.1 — 차트\n\n본문은 인용 없음.\n\n" + fence,
                                                encoding="utf-8")
    out = tmp_path / "wb"
    stats = WebbookExporter().export_md_dir(md_dir, out, title="t", refs=CiteIndex(C7_CITE))
    page = (out / "Part-본문" / "1.1.html").read_text(encoding="utf-8")
    svg = re.search(r"<svg.*?</svg>", page, re.S).group(0)
    assert "Kim, 2020" in _text_of(svg)
    assert "Lee, 2021" in page and 'href="../references.html#ref-302"' in page
    refs = (out / "references.html").read_text(encoding="utf-8")
    assert "Kim, C." in refs and "Lee, Y." in refs
    assert stats["citations"]["cited"] == 2 and stats["citations"]["missing"] == ["REF-999"]
    # qc V92·렌더 앞 게이트가 읽는 규칙도 같다 — 차트 속 번호는 수식 밖 인용
    outside, inside = scan_text(fence)
    assert {"REF-301", "REF-302", "REF-999"} <= set(outside) and inside == []
