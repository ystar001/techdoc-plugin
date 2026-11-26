"""웹 프레젠테이션 렌더러 (v1.12-h3, 결정 E23-1).

같은 덱 IR → `<out>/render/deck/web/index.html` + `assets/`(토큰 CSS `--tok-*`·deck.css·deck.js).
- 유형 14종을 다 그린다 · PPTX와 쌍둥이(장 수·헤드라인·본문 글 차례·숫자 목록·숨김 장 같음, 기하는 비교하지 않음)
- 외부 요청 0(오프라인) · 키보드 이동·`#/n` 주소 · 인쇄 한 장 한 쪽 · 토큰 변수만(리터럴 lint 0)
- 덱 차트 종류(column·stacked·stacked_hbar·hbar·doughnut)를 더해도 기존 차트 출력은 바이트 그대로
- 결정성(같은 입력 → 같은 바이트) · 넘침은 재서 보고한다(h4 V97 입력, Playwright 있을 때만)
"""
from __future__ import annotations

import hashlib
import html as _html
import os
import re
import shutil
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
FIX = PLUGIN / "tests" / "fixtures" / "deck_compat"
DATE = "2026-01-15"
ASSETS = PLUGIN / "techdoc_core" / "renderers" / "assets"


def _copy_fixture(tmp: Path) -> Path:
    for f in sorted(FIX.iterdir()):
        if f.suffix in (".yaml", ".svg"):
            shutil.copy2(f, tmp / f.name)
    return tmp / "deck.yaml"


def _placeholders(d: Path) -> None:
    """PPTX 빌드용 SVG 대체 PNG(투명) — playwright 렌더를 타지 않게(test_deck_pptx와 같은 방식)."""
    from PIL import Image

    for svg in sorted(d.glob("fig_*.svg")):
        m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text(encoding="utf-8"))
        png = svg.with_suffix(".png")
        Image.new("RGBA", (int(float(m.group(1))), int(float(m.group(2)))), (0, 0, 0, 0)).save(png)
        st = svg.stat()
        os.utime(png, (st.st_atime + 10, st.st_mtime + 10))


def _load(tmp: Path):
    from scripts.deck_build import load_deck

    return load_deck(_copy_fixture(tmp))


def _export(tmp: Path, out: Path | None = None):
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    config, ir, tokens = _load(tmp)
    ex = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE)
    index = ex.export(ir, out or tmp / "out")
    return ir, index, ex


_SECTION = re.compile(r'<section class="slide[^"]*"[^>]*>.*?</section>', re.S)


def _sections(html: str) -> list[str]:
    return _SECTION.findall(html)


def _squash(s) -> str:
    """비교용 — 굵게 표식·`<br>`·모든 공백을 지운다(PPTX 어절 줄바꿈 \\v·문단 \\n과 무관하게)."""
    return re.sub(r"\s+", "", re.sub(r"<br\s*/?>", "", str(s).replace("**", "")))


def _html_text(section: str) -> str:
    sec = re.sub(r'<aside class="notes".*?</aside>', "", section, flags=re.S)
    return _html.unescape(re.sub(r"<[^>]+>", " ", sec))


# ── IR → 본문 글 차례 (PPTX 생성기가 그리는 차례 — 같은 필드 의미·같은 순서) ──

def _val(val, unit):
    return (f"{val:.1f}{unit}" if isinstance(val, float) else f"{val:,}{unit}")


def _visual(v: dict) -> list[str]:
    out = [v.get("title") or ""]
    kind = v.get("kind")
    if kind == "table":
        out += [str(c) for r in [v["header"], *v["rows"]] for c in r]
    elif kind == "steps":
        out += [str(x) for st in v["steps"] for x in st[:2]]
    elif kind == "kpis":
        out += [str(x) for r in v["items"] for x in list(r)[:3]]
    elif kind == "boxes":
        out += [str(x) for r in v["items"] for x in list(r)[:2]]
    elif kind == "bars":
        unit = v.get("unit", "")
        for lab, val in v["items"]:
            out += [str(lab), (f"{val:,.1f}{unit}" if isinstance(val, float) else f"{val:,}{unit}")]
    elif kind == "stages":
        out += list(v.get("cols", []))
        out += [str(x) for it in v["items"] for x in (it[0], it[2])]
    elif kind in ("bullets", "text"):
        out += list(v.get("items") or v.get("bullets") or [])
    elif kind in ("flow", "tiers", "tree", "exchange"):
        out += _diagram(dict(v, kind=kind))
    elif kind == "matrix":
        out += _matrix(v)
    elif kind == "timeline":
        out += _timeline(v)
    elif kind == "gantt":
        out += _gantt(v)
    return out


def _diagram(d: dict) -> list[str]:
    k = d["kind"]
    out: list[str] = []
    if k == "flow":
        for row in d["steps"]:
            t, b = ([*list(row), ""])[:2]
            out += [t, *(b if isinstance(b, list) else [b])]
    elif k == "tiers":
        for row in d["layers"]:
            lab, body = ([*list(row), ""])[:2]
            out += [lab, *(body if isinstance(body, list) else [body])]
    elif k == "tree":
        out += [str(x) for x in list(d["root"])[:3]]
        out += [str(x) for row in d["level"] for x in list(row)[:2]]
        groups: dict = {}
        for row in d.get("children", []):
            groups.setdefault(int(row[0]), []).append(row[1:])
        for items in groups.values():
            out += [str(x) for it in items for x in list(it)[:2]]
        if d.get("band"):
            out.append(f"{d['band'][0]}—{d['band'][1]}")
    elif k == "exchange":
        for side in ("left", "right"):
            t, sub, items = ([*list(d[side]), "", "", []])[:3]
            out += [t, sub, *items]
        for arrow in ("to_right", "to_left"):
            if d.get(arrow):
                out += [str(x) for x in list(d[arrow])[:2]]
        pg = d.get("progress")
        if pg:
            out += list(pg["cols"])
            out += [str(x) for ln in pg.get("lanes", []) for x in (ln[0], ln[4])]
            if pg.get("merge"):
                out.append(pg["merge"][1])
    return out


def _cell(c) -> str:
    return str(c[1]) if isinstance(c, list) else str(c)


def _matrix(m: dict) -> list[str]:
    out = list(m["cols"])
    for row in m["rows"]:
        out.append(row[0])
        if len(row) == 3:
            out.append(row[1])
        out += [_cell(c) for c in row[-1]]
    out += [lab for _st, lab in m.get("legend") or []]
    return out


def _timeline(v: dict) -> list[str]:
    return [*v["periods"], *[x for name, cells in v["lanes"] for x in [name, *[c for c in cells if c]]]]


def _gantt(v: dict) -> list[str]:
    out = [str(y) for y in v["years"]]
    for name, bars in v["rows"]:
        out += [name, *[b[3] for b in bars if len(b) > 3]]
    return out


def _content(sl: dict, cover: dict) -> list[str]:
    """본문 글 차례 — 시사점 띠·출처·경로 같은 둘레 글은 빼고(자리만 다름) 몸통만."""
    b, t = sl["body"], sl["type"]
    out: list[str] = []
    if t == "COVER":
        out += [b.get("kicker", cover.get("kicker", "")), b.get("title1", cover.get("title1", "")),
                b.get("title2", cover.get("title2", "")), b.get("subtitle", "")]
        out += [str(x) for st in b.get("stats", []) for x in st]
        out.append(b.get("colophon", ""))
    elif t == "TOC":
        for no, name, desc in (([*list(r), "", "", ""])[:3] for r in b["items"]):
            out += [f"제{no}장" if str(no).isdigit() else str(no), name, desc]
    elif t == "DIV":
        out += [b["name"], *[str(x) for r in b["sections"] for x in r[:2]]]
    elif t == "T1":
        out += [b.get("lead") or "", *b.get("bullets", [])]
        if b.get("side"):
            out += _visual(b["side"])
    elif t == "T2":
        out += b.get("bullets", [])
        for v in b.get("visuals") or []:
            out += _visual(v)
    elif t == "T3":
        out += [str(x) for c in b["cards"] for x in list(c)[:3]]
        for v in b.get("visuals") or []:
            out += _visual(v)
    elif t == "T4":
        out += [b.get("lead") or "", *[str(c) for r in [b["table"]["header"], *b["table"]["rows"]]
                                       for c in r]]
    elif t == "T5":
        out += [*_diagram(b["diagram"]), b["diagram"].get("note") or ""]
    elif t == "T6":
        out += _matrix(b["matrix"])
    elif t == "T7":
        out += _gantt(b["gantt"]) if "gantt" in b else _timeline(b["timeline"])
        out.append(b.get("note") or "")
    elif t == "T8":
        out += [*_visual(b["chart"]), *b.get("bullets", [])]
    elif t == "T9":
        for c in b["cards"]:
            out += [c["title"], c.get("sub") or ""]
            for lab, val in c.get("items") or []:
                out += [lab, _val(val, c.get("unit", "%"))]
            out += c.get("bullets") or []
        out.append(b.get("note") or "")
    elif t == "T10":
        for m in b["messages"]:
            out += [m["title"], m["body"], m.get("ref", "")]
        out += [str(x) for r in b["sections"] for x in r[:3]]
    elif t == "T11":
        out += [b.get("lead") or "", b["image"].get("caption") or ""]
    return [s for s in (_squash(x) for x in out) if s]


def _chart_values(sl: dict) -> list[float]:
    b = sl["body"]
    vis = [b.get("side"), b.get("chart"), *(b.get("visuals") or [])]
    return [float(x) for v in vis if isinstance(v, dict) and v.get("series")
            for _n, vals in v["series"] for x in vals]


_NUM = re.compile(r"\d+(?:\.\d+)?")


def _nums(s: str) -> set[float]:
    return {float(x) for x in _NUM.findall(str(s).replace(",", ""))}


def _in_order(stream: str, items: list[str]) -> str | None:
    """items가 stream 안에 차례대로 나오면 None, 아니면 처음 어긋난 글."""
    pos = 0
    for it in items:
        k = stream.find(it, pos)
        if k < 0:
            return it
        pos = k + len(it)
    return None


# ── 시험 ──

def test_html_deck_all_types_render(tmp_path):
    from techdoc_core.deck.spec import SLIDE_TYPES
    from techdoc_core.plan.trace import DECK_IR

    ir, index, ex = _export(tmp_path)
    out = tmp_path / "out"
    assert index == out / "render" / "deck" / "web" / "index.html"
    assert index.parent.parent == (out / DECK_IR).parent  # IR(deck.json)과 같은 render/deck 아래
    html = index.read_text(encoding="utf-8")
    secs = _sections(html)
    assert len(secs) == len(ir.slides) == 20
    types = [re.search(r'data-type="([^"]+)"', s).group(1) for s in secs]
    assert set(types) == set(SLIDE_TYPES)
    assert types == [s["type"] for s in ir.slides]
    for s, sl in zip(secs, ir.slides, strict=True):
        assert "chart-error" not in s, sl["id"]
        missing = _in_order(_squash(_html_text(s)), _content(sl, ir.cover))
        assert missing is None, f"[{sl['id']}] {sl['type']} 본문 글 차례 어긋남: {missing}"
    # SVG 그림은 인라인(그림 속 글이 문서에 있다), 차트는 c3 SVG
    assert "시범 구역" in html and 'class="chart ' in html
    # 발표자 노트(굵게 표식은 지운다)
    assert "발표자 메모 첫 줄 — 굵게 표식은 노트에서 지운다" in html
    for name in ("tokens.css", "deck.css", "deck.js"):
        assert (index.parent / "assets" / name).is_file(), name
    assert ex.warnings == []


def test_html_pptx_text_parity(tmp_path):
    """같은 IR → PPTX와 웹: 장 수·헤드라인·본문 글 차례·숫자 목록·숨김 장이 같다(기하 동치는 요구하지 않음)."""
    pytest.importorskip("pptx")
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    config, ir, tokens = _load(tmp_path)
    _placeholders(tmp_path)
    try:
        rep = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE).build(ir, tmp_path / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    index = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE).export(ir, tmp_path / "w")
    secs = _sections(index.read_text(encoding="utf-8"))

    from pptx import Presentation

    def shape_text(sh) -> str:
        parts = []
        if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
            parts.append(sh.text_frame.text)
        if getattr(sh, "has_table", False) and sh.has_table:
            parts += [c.text for row in sh.table.rows for c in row.cells]
        if sh.shape_type is not None and sh.shape_type.name == "GROUP":
            parts += [shape_text(c) for c in sh.shapes]
        return " ".join(parts)

    def chart_vals(sl) -> set[float]:
        return {float(v) for sh in sl.shapes if getattr(sh, "has_chart", False) and sh.has_chart
                for s in sh.chart.plots[0].series for v in s.values}

    prs = Presentation(str(rep.out))
    pslides = list(prs.slides)
    assert len(pslides) == len(secs) == len(ir.slides) == rep.slides
    p_hidden = [sl._element.get("show") == "0" for sl in pslides]
    h_hidden = ['data-hidden="1"' in s.split(">", 1)[0] for s in secs]
    assert p_hidden == h_hidden == [s["hidden"] for s in ir.slides]
    h_heads = [re.search(r'<h2 class="sl-headline"[^>]*>(.*?)</h2>', s, re.S) for s in secs]
    for sl, ps, hs, hh in zip(ir.slides, pslides, secs, h_heads, strict=True):
        p_stream = _squash(" ".join(shape_text(sh) for sh in ps.shapes))
        h_stream = _squash(_html_text(hs))
        if sl["type"] != "COVER" and sl["type"] != "DIV":
            head = _squash(sl["headline"] or "목차")
            assert hh is not None and _squash(_html.unescape(re.sub(r"<[^>]+>", "", hh.group(1)))) == head
            assert head in p_stream, sl["id"]
        items = _content(sl, ir.cover)
        assert _in_order(p_stream, items) is None, f"[{sl['id']}] PPTX 차례: {_in_order(p_stream, items)}"
        assert _in_order(h_stream, items) is None, f"[{sl['id']}] 웹 차례: {_in_order(h_stream, items)}"
        want = set().union(*(_nums(x) for x in items)) | set(_chart_values(sl))
        p_nums = _nums(" ".join(shape_text(sh) for sh in ps.shapes)) | chart_vals(ps)
        h_nums = _nums(_html_text(hs))
        assert want <= p_nums, f"[{sl['id']}] PPTX에 없는 수 {sorted(want - p_nums)}"
        assert want <= h_nums, f"[{sl['id']}] 웹에 없는 수 {sorted(want - h_nums)}"
        assert chart_vals(ps) <= h_nums, f"[{sl['id']}] 차트 값 {sorted(chart_vals(ps) - h_nums)}"
        # 발표자 노트도 같은 글
        p_notes = ps.notes_slide.notes_text_frame.text if ps.has_notes_slide else ""
        m = re.search(r'<aside class="notes"[^>]*>(.*?)</aside>', hs, re.S)
        h_notes = _html.unescape(re.sub(r"<[^>]+>", "\n", m.group(1))) if m else ""
        assert _squash(p_notes) == _squash(h_notes), sl["id"]


# 이름공간 선언(xmlns="http://www.w3.org/…")은 요청이 아니다 — 지운 뒤 찾는다
_XMLNS = re.compile(r'\sxmlns(?::\w+)?="[^"]*"')
_URL = re.compile(r"https?://|(?:src|href)=[\"']//|url\(\s*[\"']?//")


def test_html_deck_offline_no_external_urls(tmp_path):
    _ir, index, _ex = _export(tmp_path)
    files = sorted(p for p in index.parent.rglob("*") if p.is_file())
    assert files
    for p in files:
        text = _XMLNS.sub("", p.read_text(encoding="utf-8"))
        hits = [text[max(0, m.start() - 20):m.end() + 20] for m in _URL.finditer(text)]
        assert hits == [], f"{p.name}: 외부 주소 {hits[:3]}"
        assert "@import" not in text and "@font-face" not in text, p.name
    html = index.read_text(encoding="utf-8")
    # 쪽이 부르는 자원은 assets/ 상대 경로뿐
    for ref in re.findall(r'(?:src|href)="([^"#]+)"', html):
        assert ref.startswith("assets/"), ref


def test_html_deck_keyboard_nav_handlers():
    js = (ASSETS / "deck.js").read_text(encoding="utf-8")
    for key in ("ArrowRight", "ArrowLeft", "PageDown", "PageUp", "' '", "Home", "End", "Enter",
                "'n'", "'o'"):
        assert key in js, key
    assert "keydown" in js and "hashchange" in js
    assert "#/" in js  # 주소 `#/<번호>`
    assert "data-hidden" in js or "dataset.hidden" in js  # 숨김 장은 넘긴다


def test_html_deck_print_one_slide_per_page(tmp_path):
    _ir, index, _ex = _export(tmp_path)
    css = re.sub(r"\s+", "", (index.parent / "assets" / "deck.css").read_text(encoding="utf-8"))
    assert "@page{size:13.333in7.5in;margin:0}" in css
    pr = css[css.index("@mediaprint"):]
    assert "break-after:page" in pr
    assert re.search(r'\.slide\[data-hidden="1"\]\{display:none', pr)


def test_html_deck_uses_tokens_only(tmp_path):
    from scripts.check_design_literals import default_targets, scan

    mine = [ASSETS / "deck.css", ASSETS / "deck.js", PLUGIN / "techdoc_core" / "deck" / "html_deck.py"]
    assert scan(mine) == []
    targets = {p.resolve() for p in default_targets()}
    assert all(p.resolve() in targets for p in mine)  # 발행 앞단 점검(기본 대상)도 본다
    src = (ASSETS / "deck.css").read_text(encoding="utf-8")
    assert "var(--tok-deck-" in src
    # 출력 CSS의 색·크기는 토큰 값에서 온다 — 토큰 CSS는 웹북과 같은 css_vars
    _ir, index, _ex = _export(tmp_path)
    from scripts.deck_build import load_deck

    _c, _i, tokens = load_deck(tmp_path / "deck.yaml")
    tok_css = (index.parent / "assets" / "tokens.css").read_text(encoding="utf-8")
    assert tokens.css_vars() in tok_css
    assert f"--tok-deck-color-accent: {tokens.get('deck.color.accent')};" in tok_css


# 기존 차트 9종 출력의 sha256 앞 16자 — 덱 종류를 더하기 전(v1.12-h3 착수 시점)에 잰 값
_OLD_CHART_SHA = {
    "bar": "f7cab072beb02b93", "box": "11c1093b3cf5d4c5", "heatmap": "48a1818bf7ae1ee9",
    "line": "7bd914e0a2c8b954", "paired_bar": "89539d5a4f6de54f", "radar": "d35e537716cc6edf",
    "scatter": "c5f3a725a4c07928", "stacked_bar": "6fff7cac3188cbe7", "timeline": "d1d56ac09a50c6d1",
}


def test_charts_new_kinds_and_old_unchanged():
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.charts import render_chart
    from tests.test_charts import SPECS

    tok = load_tokens()
    got = {k: hashlib.sha256(render_chart(SPECS[k], tok).encode()).hexdigest()[:16] for k in SPECS}
    assert got == _OLD_CHART_SHA
    cats = ["2027", "2028", "2029"]
    two = {"설치": [60, 20, 10], "운영": [15, 25, 30]}
    for kind, spec in {
        "column": {"type": "column", "categories": cats, "series": {"가구": [120, 230, 340]}},
        "hbar": {"type": "hbar", "categories": cats, "series": {"가구": [120, 230, 340]}},
        "stacked": {"type": "stacked", "categories": cats, "series": two},
        "stacked_hbar": {"type": "stacked_hbar", "categories": cats, "series": two},
        "doughnut": {"type": "doughnut", "categories": ["가", "나", "다"], "series": {"몫": [50, 30, 20]}},
    }.items():
        svg = render_chart(spec, tok)
        assert svg.startswith("<svg") and "chart-error" not in svg, (kind, svg[:200])
        vals = {float(x) for x in re.findall(r'class="ch-(?:val|inval)[^"]*"[^>]*>([\d.]+)<', svg)}
        want = {float(v) for vs in spec["series"].values() for v in vs}
        assert want <= vals, (kind, sorted(want - vals))
        assert render_chart(spec, tok) == svg  # 결정성
        for c in spec["categories"]:
            assert f">{c}<" in svg, (kind, c)
    # 누적은 음수를 받지 않는다(가시적 오류 상자)
    bad = render_chart({"type": "stacked", "categories": ["a"], "series": {"x": [-1], "y": [2]}}, tok)
    assert "chart-error" in bad


def test_html_deck_deterministic(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    _ir, ia, _ = _export(a)
    _ir, ib, _ = _export(b)
    fa = sorted(p.relative_to(ia.parent).as_posix() for p in ia.parent.rglob("*") if p.is_file())
    fb = sorted(p.relative_to(ib.parent).as_posix() for p in ib.parent.rglob("*") if p.is_file())
    assert fa == fb
    for rel in fa:
        assert (ia.parent / rel).read_bytes() == (ib.parent / rel).read_bytes(), rel
    html = ia.read_text(encoding="utf-8")
    assert DATE in html and "1980" not in html
    ids = re.findall(r'<section class="slide[^"]*" id="([^"]+)"', html)
    assert len(ids) == len(set(ids)) == 20 and all(re.fullmatch(r"s-[0-9a-f]{10}(-\d+)?", i) for i in ids)
    # 날짜를 주지 않으면 SOURCE_DATE_EPOCH > 1980-01-01 (오늘을 쓰지 않음)
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    config, ir, tokens = _load(tmp_path)
    html2 = HtmlDeckExporter(tokens, base_dir=config.base_dir).export(ir, tmp_path / "c").read_text(
        encoding="utf-8")
    assert "1980-01-01" in html2


def _chromium_or_skip():
    pw = pytest.importorskip("playwright.sync_api")
    try:
        with pw.sync_playwright() as p:
            p.chromium.launch().close()
    except Exception as e:  # 브라우저 미설치 등
        pytest.skip(f"Playwright chromium 없음: {e}")


def test_html_deck_overflow_measured(tmp_path):
    """장마다 `scrollHeight > clientHeight`를 재서 보고 — 자르거나 줄여 숨기지 않는다(h4 V97 입력)."""
    _chromium_or_skip()
    from techdoc_core.deck.html_deck import HtmlDeckExporter, measure_overflow

    config, ir, tokens = _load(tmp_path)
    long = dict(ir.slides[4])  # T1
    long["body"] = dict(long["body"], bullets=["아주 긴 글머리 " * 40] * 8)
    ir.slides[4] = long
    index = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE).export(ir, tmp_path / "o")
    rep = measure_overflow(index)
    assert [r["id"] for r in rep] == [s["id"] for s in ir.slides]
    assert all({"n", "id", "type", "overflow", "parts"} <= set(r) for r in rep)
    bad = rep[4]
    assert bad["overflow"] is True
    assert any(p["scroll"] > p["client"] for p in bad["parts"])
    # 글은 그대로 다 있다(자르지 않음)
    assert index.read_text(encoding="utf-8").count("아주 긴 글머리") >= 8 * 40
