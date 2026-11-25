"""webbook_md2html 테스트 (v1.9.0 워크스트림 A·B — F52·F38·F48).

md → HTML 순수 변환. 수식($$/$) 보호(F38)·fenced mermaid 보호(F48)·REF 링크화.
"""
from techdoc_core.renderers.webbook_md2html import md_to_html


def test_table_and_list_render():
    """A1 — 표·리스트가 HTML로 렌더."""
    html, _toc = md_to_html("| a | b |\n|---|---|\n| 1 | 2 |\n\n- x\n- y")
    assert "<table" in html
    assert "<li>x</li>" in html


def test_inline_math_subscripts_preserved():
    """F38 — 인라인 수식 $V_{s,max}$의 밑줄이 emphasis로 잠식되지 않음."""
    html, _ = md_to_html("공식 $V_{s,max} = a_{i}$ 이다.")
    assert "V_{s,max}" in html
    assert "a_{i}" in html
    assert "<em>" not in html  # 밑줄이 <em>으로 변환되면 실패


def test_display_math_preserved():
    """F38 — 디스플레이 수식 $$…$$ 보존."""
    html, _ = md_to_html("식은 다음과 같다.\n\n$$ E = m c^2 $$\n")
    assert "$$" in html and "m c^2" in html


def test_fenced_mermaid_to_pre_escaped():
    """F48 — fenced ```mermaid → <pre class=mermaid>, 내용 HTML 이스케이프(<br/> 보존)."""
    html, _ = md_to_html('```mermaid\ngraph TD\nA["라벨<br/>줄"]-->B\n```')
    assert '<pre class="mermaid">' in html
    assert "&lt;br/&gt;" in html  # textContent용 이스케이프


def test_nested_list_two_levels():
    """F26 — 4칸 들여쓰기 2단 중첩 리스트가 중첩 <ul>로 렌더."""
    html, _ = md_to_html("- 상위 A\n    - 하위 A1\n    - 하위 A2\n- 상위 B")
    assert html.count("<ul>") >= 2
    assert "하위 A1" in html


def test_refs_linkified():
    """REF 토큰이 참고문헌 앵커로 링크화."""
    html, _ = md_to_html("근거가 있다 [REF-0004].", refs_href="../참고문헌/index.html")
    assert 'data-ref="REF-0004"' in html
    assert 'href="../참고문헌/index.html#REF-0004"' in html


def test_h2_toc_extracted():
    """H2 헤딩이 페이지 TOC로 추출."""
    _html, toc = md_to_html("## 첫 절\n내용\n\n## 둘째 절\n내용")
    names = [name for _id, name in toc]
    assert "첫 절" in names and "둘째 절" in names


# ── v1.12-b2 — F66·F68·F74①·F83⑤ ──

def test_f68_attr_list_off_keeps_brace_cells():
    """F68 — attr_list를 끄면 표 셀 끝 {…}가 속성으로 소비되지 않고 셀 내용이 보존된다."""
    md = "| 이름 | 시그니처 |\n|---|---|\n| F1 | 일정 = S(…) → {작업 → (시작, 자원)} |\n| F2 | b |\n"
    html, _ = md_to_html(md)
    assert "{작업 → (시작, 자원)}" in html
    assert html.count("<td") == 4
    assert "<td _=" not in html


def test_f68_attr_list_opt_in():
    """F68 — 명시적 opt-in일 때만 attr_list가 동작한다."""
    html, _ = md_to_html("문단\n{: .note }\n", attr_list=True)
    assert 'class="note"' in html
    html2, _ = md_to_html("문단\n{: .note }\n")
    assert 'class="note"' not in html2


def test_f68_admonition_enabled():
    """F68 — admonition 확장 켜짐."""
    html, _ = md_to_html('!!! note "제목"\n    본문\n')
    assert 'class="admonition note"' in html


def test_f66_code_span_pipe_unescaped():
    """F66 — 표 셀 code span의 \\|는 |로, 펜스 코드·본문 텍스트는 그대로."""
    from techdoc_core.renderers.webbook_md2html import _unescape_pipe_in_code_spans as f

    bs = "\\"
    assert f(f"<td><code>f(A {bs}| B)</code></td>") == "<td><code>f(A | B)</code></td>"
    pre = f"<pre><code>a {bs}| b</code></pre>"
    assert f(pre) == pre
    pre2 = f'<pre><code class="language-x">a {bs}| b</code></pre>'
    assert f(pre2) == pre2
    p = f"<p>텍스트 {bs}| 그대로</p>"
    assert f(p) == p
    assert f(f"<code>a{bs}|b</code> <code>c{bs}|d</code>") == "<code>a|b</code> <code>c|d</code>"
    html, _ = md_to_html(f"| a | b |\n|---|---|\n| `f(A {bs}| B)` | 2 |\n")
    assert "<code>f(A | B)</code>" in html and f"{bs}|" not in html


def test_f74_table_with_math_header_renders_table():
    """F74① — 숫자로 시작하는 인라인 수식이 표 헤더에 있어도 표가 변환된다."""
    md = "| 투입 $m$ | 산출 $s$ | $2(m+s)$ | $3(m+s)$ |\n|---|---|---|---|\n| 1 | 2 | 3 | 4 |\n"
    html, _ = md_to_html(md)
    assert "<table" in html and "$2(m+s)$" in html and "$3(m+s)$" in html


def test_f83_dollar_amounts_not_math():
    """F83⑤ — 달러 금액 사이를 수식으로 묶지 않아 굵게·인용 변환이 유지된다."""
    md = "매출 $2889.39 에서 **굵게** 거쳐 $810.88 로 [REF-012] 줄었다.\n"
    html, _ = md_to_html(md, refs_href="r.html")
    assert "<strong>굵게</strong>" in html
    assert 'data-ref="REF-012"' in html


def test_f74_decimal_math_pair_stays_math():
    r"""F74 — `$0.05 < p$ 이고 $0.95 \le q$` 두 수식 모두 MathJax 구간으로 남는다."""
    from techdoc_core.renderers.webbook_md2html import protect_math

    md = r"$0.05 < p$ 이고 $0.95 \le q$ 이다."
    _, store = protect_math(md)
    assert store == ["$0.05 < p$", r"$0.95 \le q$"]


def test_f83_integer_amounts_not_math():
    """F83⑤ — 단위 없는 정수 금액은 수식으로 묶이지 않고 뒤 수식은 정상."""
    from techdoc_core.renderers.webbook_md2html import protect_math

    _, s1 = protect_math("$420 이다 그리고 $5 이다")
    assert s1 == []
    _, s2 = protect_math("$5 와 $x$ 그리고 $y$")
    assert s2 == ["$x$", "$y$"]


def test_f68_attr_list_wired_from_project_config(tmp_path):
    """F68 — render.markdown.attr_list 설정이 ProjectConfig → WebbookExporter → md_to_html로 이어진다."""
    import json

    from techdoc_core.qc.config import load_config
    from techdoc_core.renderers.webbook import WebbookExporter

    (tmp_path / "techdoc.project.yaml").write_text(
        "render:\n  markdown:\n    attr_list: true\n", encoding="utf-8")
    assert load_config(tmp_path).render_markdown_attr_list is True
    assert load_config(tmp_path / "x").render_markdown_attr_list is False

    md_dir = tmp_path / "md"
    md_dir.mkdir()
    (md_dir / "a.md").write_text("# 제목\n\n문단\n{: .zz }\n", encoding="utf-8")
    json.dumps({})
    on = WebbookExporter().export_md_dir(md_dir, tmp_path / "on", attr_list=True)
    off = WebbookExporter().export_md_dir(md_dir, tmp_path / "off")
    assert on and off
    assert 'class="zz"' in (tmp_path / "on" / "a.html").read_text(encoding="utf-8")
    assert 'class="zz"' not in (tmp_path / "off" / "a.html").read_text(encoding="utf-8")


def test_f74_c7_p6_currency_dollars_not_paired_as_math():
    """c7 P6 (F74① 후속) — 한 문단의 통화 `$`가 여럿이면 `$12.75~15.25/ac … ($278.67)`이 수식 짝으로
    묶이지 않는다. 닫는 `$` 바로 뒤가 숫자면 그 `$`는 다음 금액의 여는 `$`다(pandoc 규칙). 그 사이 인용도
    독자 표기로 바뀐다."""
    import re

    from techdoc_core.renderers.cite import CiteIndex
    from techdoc_core.renderers.webbook_md2html import has_math, protect_math

    md = "비용 $278.67, 약 $9.58로. 수탁료 $12.75~15.25/ac와 비교 [REF-001]. 총비용($278.67)의 일부."
    assert protect_math(md)[1] == []
    assert not has_math(md)
    cite = CiteIndex([{"id": "REF-001", "authors": ["Kim, C."], "year": 2020, "title": "T"}])
    html, _ = md_to_html(md, refs_href="r.html", cite=cite)
    assert "REF-001" not in re.sub(r"<[^>]+>", "", html)
    assert "Kim, 2020" in html
    # 수식은 그대로 — 닫는 `$` 뒤가 숫자가 아니면 수식 짝
    assert protect_math("식 $x_1$와 $y$ 끝")[1] == ["$x_1$", "$y$"]


def test_f74_c7_p10_escaped_dollar_on_page_without_math():
    """c7 P10 (F74① 후속) — 수식이 없는 쪽은 MathJax를 싣지 않으므로 원고의 `\\$`(통화 이스케이프)를
    `$`로 보인다(백슬래시가 독자에게 보이지 않게). 수식이 있는 쪽은 MathJax(processEscapes)가 처리하므로
    그대로 두고, 코드 안은 원고 글자 그대로."""
    import re

    html, _ = md_to_html("| 작물 | ROI(\\$/ha) |\n|---|---|\n| 벼 | 3 |\n\n값 `a\\$b` 끝")
    text = re.sub(r"<code>.*?</code>", "", html)
    assert "ROI($/ha)" in text and "\\$" not in text
    assert "<code>a\\$b</code>" in html
    with_math, _ = md_to_html("식 $x_1$ 과 ROI(\\$/ha)")
    assert "ROI(\\$/ha)" in with_math


def test_f74_c7_m3_unescape_dollar_skips_tag_attributes():
    """c7 리뷰 M3 — `\\$` 풀기는 글자에만, 태그 속성(링크 주소·title)은 원고 그대로."""
    html, _ = md_to_html('값 \\$5 [보기](http://x.test/a\\$b "t\\$t") 끝')
    assert "값 $5" in html
    assert 'href="http://x.test/a\\$b"' in html and 'title="t\\$t"' in html
