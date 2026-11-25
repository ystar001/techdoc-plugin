"""V91 웹북 렌더 결함 스캔 8종 (v1.12-b3 — F74 ②③).

카드가 옳아도 렌더가 틀린 것을 산출물(HTML)에서 잡는다. 위양성 둘(짝 맞는 `$$…$$`·mermaid의
`&lt;br/&gt;`)은 제외한다.
"""
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.adapters_output import build_output_model
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import run_qc, run_selftests
from techdoc_core.qc.gates.render_scan import KINDS, scan_output
from techdoc_core.qc.registry import REGISTRY, sample_model


def _page(main: str, title: str = "쪽") -> str:
    return (f"<!doctype html><html><head><title>{title}</title></head><body>"
            f'<nav><a href="nowhere.html">사이드바</a></nav><main class="article">{main}</main>'
            "</body></html>")


def _site(tmp_path: Path, pages: dict[str, str]) -> Path:
    for rel, main in pages.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(main if main.startswith("<!doctype") else _page(main), encoding="utf-8")
    return tmp_path


def _kinds(tmp_path, pages):
    _site(tmp_path, pages)
    return sorted({k for _u, k, _l in scan_output(build_output_model(tmp_path))})


def test_output_model_main_only_and_cover_contents(tmp_path):
    _site(tmp_path, {"index.html": "<h1>표지</h1>", "Part-1/a.html": "<p>본문</p>"})
    (tmp_path / "contents.html").write_text(
        "<!doctype html><html><head><title>목차</title></head><body><section>목차글</section>"
        "</body></html>", encoding="utf-8")
    m = build_output_model(tmp_path)
    urls = [p.url for p in m.pages]
    assert urls == ["Part-1/a.html", "contents.html", "index.html"]  # 정렬 고정
    a = m.pages[0]
    assert a.title == "쪽" and "사이드바" not in a.main_html and a.main_text == "본문"
    assert "목차글" in m.pages[1].main_text  # <main>이 없는 목차는 body


def test_f74_raw_fence(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<p>```python\nx = 1\n```</p>"}) == ["raw_fence"]


def test_f74_raw_fence_ok_in_pre(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<pre><code>x = 1</code></pre><p>설명</p>"}) == []


def test_f74_raw_pipe(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<p>| 가 | 나 |\n|---|---|\n| 1 | 2 |</p>"}) == ["raw_pipe"]


def test_f74_raw_pipe_ok_in_table(tmp_path):
    assert _kinds(tmp_path, {
        "a.html": "<table><tr><th>가</th><th>나</th></tr></table><p>|x| 는 절댓값</p>"}) == []


def test_f74_raw_pre(tmp_path):
    kinds = _kinds(tmp_path, {"a.html": "<pre>| 가 | 나 |\n|---|---|\n| 1 | 2 |</pre>"})
    assert kinds == ["raw_pre"]


def test_f74_raw_pre_ok_plain_code(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<pre>for i in x:\n    print(i)</pre>"}) == []


def test_f74_chart_err(tmp_path):
    assert _kinds(tmp_path, {
        "a.html": '<div class="chart-error">차트를 그리지 못했다</div>'}) == ["chart_err"]


def test_f74_chart_err_ok_normal_chart(tmp_path):
    assert _kinds(tmp_path, {"a.html": '<figure class="chart"><svg></svg></figure>'}) == []


def test_f74_raw_callout(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<p>!!! note\n    상자 안 글</p>"}) == ["raw_callout"]


def test_f74_raw_callout_ok_rendered(tmp_path):
    assert _kinds(tmp_path, {
        "a.html": '<div class="admonition note"><p class="admonition-title">Note</p><p>글</p></div>'
        }) == []


def test_f74_raw_tag(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<p>입력은 &lt;div class=&quot;x&quot;&gt; 로 감싼다.</p>"}) == [
        "raw_tag"]


def test_f74_raw_tag_ok_inline_code_and_math(tmp_path):
    assert _kinds(tmp_path, {
        "a.html": "<p>태그 <code>&lt;br/&gt;</code> 와 수식 $a&lt;b and c&gt;d$ 는 정상.</p>"}) == []


def test_f74_mermaid_br_not_flagged(tmp_path):
    """위양성 ② — mermaid 라벨의 `&lt;br/&gt;`는 정상."""
    assert _kinds(tmp_path, {
        "a.html": '<pre class="mermaid">graph TD\n A[첫 줄&lt;br/&gt;둘째 줄] --&gt; B</pre>'}) == []


def test_f74_math_unpaired(tmp_path):
    assert _kinds(tmp_path, {"a.html": "<p>수식 $$x = 1 이 닫히지 않음</p>"}) == ["math_unpaired"]


def test_f74_paired_display_math_ok(tmp_path):
    """위양성 ① — 짝 맞는 `$$…$$`는 MathJax 디스플레이 구분자라 정상."""
    assert _kinds(tmp_path, {"a.html": "<p>$$\nx = 1\n$$</p><p>그리고 $$y = 2$$ 도.</p>"}) == []


def test_f74_dead_ref(tmp_path):
    kinds = _kinds(tmp_path, {
        "a.html": '<p><a href="없는쪽.html">링크</a></p>',
        "b.html": '<p><a href="a.html#없는앵커">앵커</a></p>'})
    assert kinds == ["dead_ref"]


def test_f74_dead_ref_valid_links_pass_only_parent_missing(tmp_path):
    assert _kinds(tmp_path, {
        "a.html": '<h2 id="s1">절</h2><p><a href="b.html">b</a> <a href="#s1">위</a> '
                  '<a href="https://example.com/x">밖</a></p>',
        "b.html": '<p><a href="a.html#s1">a</a></p>',
        "P/c.html": '<p><a href="../a.html#s1">a</a> <a href="b.html">같은 폴더</a></p>'}) == [
        "dead_ref"]  # P/b.html은 없다 — 상위(../) 링크만 정상


def test_f74_findings_unique_per_page_kind_line(tmp_path):
    _site(tmp_path, {"a.html": "<p>```\n```</p><p>```</p>"})
    hits = scan_output(build_output_model(tmp_path))
    assert len(hits) == len(set(hits))
    assert all(k in KINDS for _u, k, _l in hits)


def test_f74_all_eight_kinds_defined():
    assert set(KINDS) == {"raw_fence", "raw_pipe", "raw_pre", "chart_err", "raw_callout",
                          "raw_tag", "math_unpaired", "dead_ref"}


def test_v91_registered_blocking_with_samples():
    assert "V91" in REGISTRY and len(REGISTRY["V91"].samples) >= 2
    assert run_selftests({"V91": REGISTRY["V91"]}) == []
    spec = load_gate_specs([("core", core_bundle_dir())])["V91"]
    assert spec.level == "막음" and spec.layer == "본체"


def test_render_scan_no_webbook_is_no_target(tmp_path):
    """웹북이 없으면 통과가 아니라 대상 없음."""
    model = sample_model(root=tmp_path, cards={"1.1": {"sections": {"s1": {"body": "글"}}}})
    specs = {"V91": load_gate_specs([("core", core_bundle_dir())])["V91"]}
    rep = run_qc(model, specs, {"V91": REGISTRY["V91"]}, default_config(tmp_path))
    assert rep["results"][0]["verdict"] == "no-target"


def test_v91_fail_counts_and_blocks(tmp_path):
    _site(tmp_path, {"a.html": "<p>```x```</p>"})
    model = sample_model(root=tmp_path, cards={"1.1": {"sections": {"s1": {"body": "글"}}}})
    model.output = build_output_model(tmp_path)
    specs = {"V91": load_gate_specs([("core", core_bundle_dir())])["V91"]}
    rep = run_qc(model, specs, {"V91": REGISTRY["V91"]}, default_config(tmp_path))
    r = rep["results"][0]
    assert r["verdict"] == "fail" and r["count"] == 1 and rep["summary"]["blocking_total"] == 1


def test_f74_scan_deterministic(tmp_path):
    _site(tmp_path, {"b.html": "<p>```</p>", "a.html": "<p>```</p>"})
    first = scan_output(build_output_model(tmp_path))
    assert first == scan_output(build_output_model(tmp_path))
    assert [h[0] for h in first] == ["a.html", "b.html"]


def test_f74_render_prints_scan_summary(tmp_path, capsys):
    """웹북 생성 뒤 스캔 요약 한 줄 — 결함 있으면 건수, 없으면 0건."""
    from scripts.render import print_webbook_scan

    _site(tmp_path, {"a.html": "<p>```</p>"})
    assert print_webbook_scan(tmp_path) == 1
    assert "렌더 결함 1건" in capsys.readouterr().out
    clean = tmp_path / "clean"
    _site(clean, {"a.html": "<p>정상</p>"})
    assert print_webbook_scan(clean) == 0
    assert "렌더 결함 0건" in capsys.readouterr().out
