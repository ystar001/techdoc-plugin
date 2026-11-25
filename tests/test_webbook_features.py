"""IR 기반 웹북 기능 (v1.12-b6 — F93 부분 대응, E18 8).

전문 검색(상한 없음·쪽 경계 분할 지연 적재)·경로(부 - 장 - 절)·「이 페이지」 레일(h2·h3)·
상자 5종(범용 class)·글자 단계(본문 > 표 = 캡션 = 그림)·동봉 mermaid·MathJax(오프라인)·결정성.
DOCX·MD를 같은 IR에서 내는 것은 d4 몫이라 이 파일은 F93 부분 대응이다.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from techdoc_core.design.tokens import load_tokens
from techdoc_core.renderers.webbook import WebbookExporter

SEP = chr(0x203A)  # 경로 막대 구분자 (U+203A)


def _card(d: Path, cid: str, title: str, body: str = "본문.", **extra) -> None:
    card = {"card_id": cid, "title": title, "sections": {"s1": {"title": "개요", "body": body}},
            **extra}
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


def _pages(out: Path) -> dict[str, str]:
    return {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(out.rglob("*.html")) if p.name not in ("index.html", "contents.html")}


def _search_records(out: Path) -> list[dict]:
    """assets/search/NN.js 조각을 모두 읽어 색인 기록으로."""
    manifest = (out / "assets" / "search" / "manifest.js").read_text(encoding="utf-8")
    files = json.loads(re.search(r"=\s*(\{.*\});?\s*$", manifest, re.S).group(1))["files"]
    recs: list[dict] = []
    for name in files:
        js = (out / "assets" / "search" / name).read_text(encoding="utf-8")
        recs += json.loads(re.search(r"\.push\((.*)\);\s*$", js, re.S).group(1))
    return recs


# ── 전문 검색 ─────────────────────────────────────────────────────
def test_search_index_full_text(tmp_path):
    """F93 부분 대응 — 색인은 쪽 전문(상한 없음): 3,000자 쪽의 끝 낱말도 검색된다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    long_body = ("관수 일정은 토양 수분 장력과 증발산량으로 정한다. " * 120) + "마지막낱말끝단"
    assert len(long_body) > 3000
    _card(cards, "1.1", "긴 쪽", long_body)
    _card(cards, "1.2", "짧은 쪽", "## 소제목 둘\n\n짧은 본문.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)

    recs = _search_records(out)
    assert {r["u"] for r in recs} == set(_pages(out))
    long_rec = next(r for r in recs if r["u"].endswith("1.1.html"))
    assert set(long_rec) == {"u", "t", "h", "x"}
    assert "마지막낱말끝단" in long_rec["x"] and len(long_rec["x"]) >= 3000
    short = next(r for r in recs if r["u"].endswith("1.2.html"))
    assert "소제목 둘" in short["h"]
    # 옛 한 덩어리 색인(1,500자 잘림)은 없다 — 쪽들은 지연 적재 검색 스크립트만 싣는다
    assert not (out / "assets" / "search-index.js").exists()
    page = _pages(out)[long_rec["u"]]
    assert "search-index.js" not in page and "assets/search.js" in page
    # 검색 스크립트에도 글자 상한이 없다
    js = (out / "assets" / "search.js").read_text(encoding="utf-8")
    assert "slice(0,1500)" not in js.replace(" ", "") and "manifest.js" in js


def test_search_chunks_split_at_page_boundaries(tmp_path):
    """큰 문서 대비 — 색인은 쪽 경계에서 여러 조각(NN.js)으로 나뉘고 한 쪽이 두 조각에 걸치지 않는다."""
    from techdoc_core.renderers import webbook

    cards = tmp_path / "cards"
    cards.mkdir()
    for i in range(1, 7):
        _card(cards, f"1.{i}", f"쪽 {i}", f"쪽{i} 본문 " * 300)
    out = tmp_path / "wb"
    old = webbook._SEARCH_CHUNK_CHARS
    webbook._SEARCH_CHUNK_CHARS = 2000
    try:
        WebbookExporter().export(cards, out)
    finally:
        webbook._SEARCH_CHUNK_CHARS = old
    names = sorted(p.name for p in (out / "assets" / "search").glob("[0-9]*.js"))
    assert len(names) > 1 and names[0] == "01.js"
    recs = _search_records(out)
    assert len(recs) == 6 and len({r["u"] for r in recs}) == 6
    assert all(f"쪽{i} 본문" in r["x"] for i, r in enumerate(
        sorted(recs, key=lambda r: r["u"]), start=1))


# ── 경로·「이 페이지」 ─────────────────────────────────────────────
def test_breadcrumb_present(tmp_path):
    """F93 부분 대응 — 본문 쪽마다 경로(부 - 장 - 절). 장 층은 config `chapters` 라벨이 있을 때."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "2.1", "토양 수분", "본문.")
    routing = {"parts": [{"key": "body", "pattern": r"^\d+(?:\.\d+)*$", "dir": "Part-본문",
                          "label": "제1부 기술"}],
               "chapters": {"2": "관수 기술"}}
    out = tmp_path / "wb"
    WebbookExporter(routing).export(cards, out)
    page = _pages(out)["Part-본문/2.1.html"]
    m = re.search(r'<nav class="breadcrumb"[^>]*>(.*?)</nav>', page, re.S)
    assert m, "경로 막대 없음"
    crumbs = [re.sub(r"<[^>]+>", "", c).strip()
              for c in re.split(r'<span class="sep"[^>]*>' + SEP + r'</span>', m.group(1))]
    assert crumbs == ["제1부 기술", "관수 기술", "2.1 토양 수분"]
    # 부 칸은 목차의 그 부로 간다 — 링크 대상 앵커가 있어야 한다(V91 dead_ref 0)
    href = re.search(r'href="([^"]+)"', m.group(1)).group(1)
    target, anchor = href.split("#")
    assert target.endswith("contents.html")
    assert f'id="{anchor}"' in (out / "contents.html").read_text(encoding="utf-8")


def test_toc_rail_lists_h2_h3(tmp_path):
    """F93 부분 대응 — 오른쪽 「이 페이지」 레일이 h2·h3을 본문 순서대로, 본문 앵커로 잇는다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    card = {"card_id": "1.1", "title": "레일", "sections": {
        "s1": {"title": "첫째 절", "body": "가.\n\n### 첫째 하위\n\n나."},
        "s2": {"title": "둘째 절", "body": "다."}}}
    (cards / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    page = _pages(out)["Part-본문/1.1.html"]
    rail = re.search(r'<aside class="toc-rail"[^>]*>(.*?)</aside>', page, re.S)
    assert rail and "이 페이지" in rail.group(1)
    items = re.findall(r'<a class="lv([23])" href="#([^"]+)">([^<]*)</a>', rail.group(1))
    assert [(lv, text) for lv, _id, text in items] == [
        ("2", "첫째 절"), ("3", "첫째 하위"), ("2", "둘째 절")]
    for _lv, hid, _t in items:  # 레일 앵커는 본문 헤딩 id와 같다
        assert re.search(rf'<h[23] id="{re.escape(hid)}"', page)
    # 레일·경로는 <main> 밖 — V91·출력 지표가 본문으로 세지 않는다
    main = re.search(r"<main\b[^>]*>(.*)</main>", page, re.S).group(1)
    assert "toc-rail" not in main and "breadcrumb" not in main


# ── 상자 ──────────────────────────────────────────────────────────
def test_admonition_rendered(tmp_path):
    """F93 부분 대응 — 상자 5종(정의·주의·수식·핵심·예시)이 범용 class 이름의 상자로 렌더된다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    body = "\n\n".join(f'!!! {k} "{k} 제목"\n    {k} 상자 내용.'
                       for k in ("정의", "주의", "수식", "핵심", "예시"))
    body += '\n\n!!! key\n    영문 이름도 같은 상자.'
    _card(cards, "1.1", "상자", body)
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    page = _pages(out)["Part-본문/1.1.html"]
    for kind in ("definition", "caution", "formula", "key", "example"):
        assert f'class="admonition {kind}"' in page, kind
    assert "정의 제목" in page and "정의 상자 내용" in page
    assert "!!!" not in page  # 상자 표기가 글로 남지 않음(V91 raw_callout)
    assert page.count('class="admonition key"') == 2
    assert '<p class="admonition-title">핵심</p>' in page  # 영문 종류의 기본 제목은 한국어
    css = (out / "assets" / "webbook-reader.css").read_text(encoding="utf-8")
    for kind in ("definition", "caution", "formula", "key", "example"):
        assert f".admonition.{kind}" in css, kind


def test_admonition_kinds_md2html():
    from techdoc_core.renderers.webbook_md2html import ADMONITION_KINDS, md_to_html

    assert set(ADMONITION_KINDS.values()) == {"definition", "caution", "formula", "key", "example"}
    html, _ = md_to_html('!!! 주의 "물 빠짐"\n    배수로를 확인한다.')
    assert 'class="admonition caution"' in html and "물 빠짐" in html
    html, _ = md_to_html("!!! 참고\n    모르는 종류는 그대로 둔다.")
    assert 'class="admonition 참고"' in html


# ── 글자 단계 ─────────────────────────────────────────────────────
def _font_sizes(css: str) -> dict[str, str]:
    out: dict[str, str] = {}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        m = re.search(r"font-size:([^;]+)", body)
        if m:
            for s in sel.split(","):
                out[s.strip()] = m.group(1).strip()
    return out


def test_type_scale_body_gt_table_eq_caption_eq_fig(tmp_path):
    """F93 부분 대응(E18 8) — 본문 > 표 = 캡션 = 그림: 토큰 web.size.body > web.size.small."""
    t = load_tokens()
    assert t.px("web.size.body") > t.px("web.size.small")
    cards = tmp_path / "cards"
    cards.mkdir()
    body = ("| 가 | 나 |\n|---|---|\n| 1 | 2 |\n\n*표 1. 값 비교*\n\n"
            "```mermaid\ngraph LR; A-->B\n```\n\n*그림 1. 흐름*")
    _card(cards, "1.1", "글자 단계", body)
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    css = (out / "assets" / "webbook-reader.css").read_text(encoding="utf-8")
    sizes = _font_sizes(css)
    body_var, small_var = "var(--tok-web-size-body)", "var(--tok-web-size-small)"
    assert sizes[".article"] == body_var
    for sel in (".article table", ".article .caption", ".article figcaption",
                ".article pre.mermaid", ".article figure"):
        assert sizes[sel] == small_var, sel
    page = _pages(out)["Part-본문/1.1.html"]
    # 그림·표 바로 옆 기울임 한 줄은 캡션 class를 단다
    assert '<p class="caption"><em>표 1. 값 비교</em></p>' in page
    assert '<p class="caption"><em>그림 1. 흐름</em></p>' in page


# ── 동봉 mermaid·MathJax (D-3) ────────────────────────────────────
def test_vendored_mermaid_mathjax_offline(tmp_path):
    """D-3 — mermaid·MathJax는 플러그인 동봉본을 assets/vendor로 복사, 쪽은 CDN을 부르지 않는다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "도표", "```mermaid\ngraph LR; A-->B\n```")
    _card(cards, "1.2", "수식", "증발산 $ET_0 = K_c$ 이다.")
    _card(cards, "1.3", "평문", "그림도 수식도 없다.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    vendor = out / "assets" / "vendor"
    assert (vendor / "mermaid" / "mermaid.min.js").is_file()
    assert (vendor / "mermaid" / "LICENSE").is_file()
    assert (vendor / "mathjax" / "tex-svg.js").is_file()
    assert (vendor / "mathjax" / "LICENSE").is_file()
    pages = _pages(out)
    allhtml = "\n".join(pages.values()) + (out / "index.html").read_text(encoding="utf-8") \
        + (out / "contents.html").read_text(encoding="utf-8")
    assert "cdn.jsdelivr" not in allhtml and not re.search(r'<script[^>]+src="https?:', allhtml)
    assert "../assets/vendor/mermaid/mermaid.min.js" in pages["Part-본문/1.1.html"]
    assert "../assets/vendor/mathjax/tex-svg.js" in pages["Part-본문/1.2.html"]
    plain = pages["Part-본문/1.3.html"]  # 필요 없는 쪽은 무거운 스크립트를 싣지 않는다
    assert "mermaid.min.js" not in plain and "tex-svg.js" not in plain


def test_vendor_not_copied_when_unused(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "평문", "그림도 수식도 없다.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    assert not (out / "assets" / "vendor").exists()


# ── 결정성(G13) ───────────────────────────────────────────────────
def _tree_hash(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_webbook_deterministic(tmp_path):
    """G13 — 같은 카드 → 같은 웹북 파일 목록·바이트(2회 빌드 해시 같음)."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "도표", "```mermaid\ngraph LR; A-->B\n```\n\n*그림 1. 흐름*")
    _card(cards, "1.2", "수식·상자", '$x_1$ 값.\n\n!!! 핵심 "요점"\n    핵심 내용.')
    _card(cards, "A-1", "별첨", "## 별첨 절\n\n별첨 본문.")
    a, b = tmp_path / "a", tmp_path / "b"
    WebbookExporter().export(cards, a, title="결정성")
    WebbookExporter().export(cards, b, title="결정성")
    ha, hb = _tree_hash(a), _tree_hash(b)
    assert ha == hb and len(ha) > 5


def test_webbook_md_path_deterministic(tmp_path):
    md = tmp_path / "md"
    (md / "Part-본문").mkdir(parents=True)
    (md / "Part-본문" / "1.1.md").write_text("# 1.1 — 제목\n\n## 절\n\n본문.", encoding="utf-8")
    a, b = tmp_path / "a", tmp_path / "b"
    WebbookExporter().export_md_dir(md, a)
    WebbookExporter().export_md_dir(md, b)
    assert _tree_hash(a) == _tree_hash(b)


# ── IR에서 렌더 ───────────────────────────────────────────────────
def test_webbook_order_from_ir_natural(tmp_path):
    """웹북 카드 경로도 IR 순서(자연 정렬 `1.2 < 1.10`)를 따른다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    for cid in ("1.10", "1.2", "1.1"):
        _card(cards, cid, f"제목 {cid}", f"{cid} 본문.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    contents = (out / "contents.html").read_text(encoding="utf-8")
    pos = [contents.index(f"{c}.html") for c in ("1.1", "1.2", "1.10")]
    assert pos == sorted(pos)


def test_from_md_duplicate_chapter_stops_cli(tmp_path, monkeypatch, capsys):
    """md 경로도 IR 규칙 — 같은 부에 같은 장 id md가 둘이면 내용을 버리지 않고 오류(종료 2)."""
    import sys

    from scripts.render import main

    md = tmp_path / "md"
    (md / "Part-본문" / "x").mkdir(parents=True)
    (md / "Part-본문" / "1.1.md").write_text("# 1.1 — 가\n\n가.", encoding="utf-8")
    (md / "Part-본문" / "x" / "1.1.md").write_text("# 1.1 — 나\n\n나.", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--from-md", str(md),
                                      "-o", str(tmp_path / "wb")])
    assert main() == 2
    assert "장 id 중복" in capsys.readouterr().err


def test_variant_exclusion_before_ir_and_visual_position(tmp_path):
    """a4 이월 — 일반용 판본 제외는 IR을 만들기 전에 적용되고, 도표 위치는 render_group_md와 같다."""
    from techdoc_core.renderers.markdown_tree import render_group_md

    cards = tmp_path / "cards"
    cards.mkdir()
    diag = {"diagrams": [{"mermaid": "graph LR; A-->B", "caption": "그림 1. 흐름"}]}
    _card(cards, "1.1", "일반", "그림 1에서 보듯이 흐른다.\n\n둘째 문단.", **diag)
    _card(cards, "1.2", "정형", "정형 본문.", formal_section=True)
    out = tmp_path / "wb"
    stats = WebbookExporter().export(cards, out, variant="general")
    pages = _pages(out)
    assert stats["pages"] == 1 and "정형 본문" not in "\n".join(pages.values())
    assert all("정형 본문" not in r["x"] for r in _search_records(out))  # 색인에도 없음
    page = pages["Part-본문/1.1.html"]
    _, md = render_group_md("1.1", [json.loads((cards / "1.1_card.json").read_text("utf-8"))])
    assert md.index("그림 1에서") < md.index("```mermaid") < md.index("둘째 문단")
    assert page.index("그림 1에서") < page.index('class="mermaid"') < page.index("둘째 문단")
