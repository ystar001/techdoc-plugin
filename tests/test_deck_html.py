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


def _copy_fixture(tmp: Path, *, user: bool = False) -> Path:
    for f in sorted(FIX.iterdir()):
        if f.suffix in (".yaml", ".svg", ".py"):
            shutil.copy2(f, tmp / f.name)
    cfg = tmp / "deck.yaml"
    if user:  # 사용자 장 유형 모듈(slide_types, v1.12-h6)
        cfg.write_text(cfg.read_text(encoding="utf-8").replace(
            "specs: [spec_all_types.yaml]",
            "specs: [spec_all_types.yaml, spec_user_types.yaml]\nslide_types: [types_fixture.py]"), encoding="utf-8")
    return cfg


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
    assert len(secs) == len(ir.slides) == 22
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


def _shape_text(sh) -> str:
    parts = []
    if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
        parts.append(sh.text_frame.text)
    if getattr(sh, "has_table", False) and sh.has_table:
        parts += [c.text for row in sh.table.rows for c in row.cells]
    if sh.shape_type is not None and sh.shape_type.name == "GROUP":
        parts += [_shape_text(c) for c in sh.shapes]
    return " ".join(parts)


def _pptx_chart_vals(ps) -> set[float]:
    return {float(v) for sh in ps.shapes if getattr(sh, "has_chart", False) and sh.has_chart
            for s in sh.chart.plots[0].series for v in s.values}


def _chrome(sl: dict, show_source: bool = True) -> list[str]:
    """둘레 글 — 시사점 띠·출처/자료 줄·경로·항 제목·배지·장 알약·시각 요소 주석(본문 장만, 차례는 보지 않음).
    PPTX `base()`와 같은 규칙: refs가 있으면 「자료 …」(「예시」로 시작하면 그대로), 없으면 「출처 …」."""
    if sl["type"] in ("COVER", "TOC", "DIV"):
        return []
    b = sl["body"]
    out = [sl.get("takeaway"), sl.get("crumb"), sl.get("item"), sl.get("badge"), sl.get("chap")]
    if sl.get("refs"):
        rf = sl["refs"] if isinstance(sl["refs"], str) else " · ".join(str(x) for x in sl["refs"])
        out.append(rf if rf.startswith("예시") else f"자료 {rf}")
    elif sl.get("source") and show_source:
        out.append(f"출처 {sl['source']}")
    for v in [b.get("side"), b.get("chart"), *(b.get("visuals") or [])]:
        if isinstance(v, dict):
            out.append(v.get("note"))
    return [s for s in (_squash(x) for x in out if x) if s]


_SVG = re.compile(r"<svg\b.*?</svg>", re.S)


def _footer_nums(n: int, version: str) -> set[float]:
    """알려진 둘레 수 — 쪽 번호·판(`v0.9`). 대칭 차이 비교에서 뺀다."""
    return {float(n)} | _nums(version)


def _parity_errors(ir, pslides, secs) -> list[str]:
    """PPTX 장들과 웹 장들의 어긋남 목록(빈 목록이면 쌍둥이)."""
    errs: list[str] = []
    if not len(pslides) == len(secs) == len(ir.slides):
        return [f"장 수 PPTX {len(pslides)} · 웹 {len(secs)} · IR {len(ir.slides)}"]
    p_hidden = [sl._element.get("show") == "0" for sl in pslides]
    h_hidden = ['data-hidden="1"' in s.split(">", 1)[0] for s in secs]
    if not p_hidden == h_hidden == [s["hidden"] for s in ir.slides]:
        errs.append(f"숨김 장 PPTX {p_hidden} · 웹 {h_hidden}")
    show_source = bool(ir.options.get("show_source", True))
    for n, (sl, ps, hs) in enumerate(zip(ir.slides, pslides, secs, strict=True), 1):
        sid = sl["id"]
        p_notes = ps.notes_slide.notes_text_frame.text if ps.has_notes_slide else ""
        m = re.search(r'<aside class="notes"[^>]*>(.*?)</aside>', hs, re.S)
        h_notes = _html.unescape(re.sub(r"<[^>]+>", "\n", m.group(1))) if m else ""
        if sl.get("user_type"):  # 사용자 장 유형 — 웹은 「PPTX 전용 장」 표지·제목·노트만(v1.12-h6)
            if "PPTX 전용 장" not in hs or f'data-type="{sl["type"]}"' not in hs:
                errs.append(f"[{sid}] 웹 PPTX 전용 장 표지 없음")
            if _squash(p_notes) != _squash(h_notes):
                errs.append(f"[{sid}] 노트")
            continue
        p_text = " ".join(_shape_text(sh) for sh in ps.shapes)
        p_stream = _squash(p_text)
        h_stream = _squash(_html_text(hs))
        if sl["type"] not in ("COVER", "DIV"):
            head = _squash(sl["headline"] or "목차")
            hh = re.search(r'<h2 class="sl-headline"[^>]*>(.*?)</h2>', hs, re.S)
            if hh is None or _squash(_html.unescape(re.sub(r"<[^>]+>", "", hh.group(1)))) != head:
                errs.append(f"[{sid}] 웹 헤드라인")
            if head not in p_stream:
                errs.append(f"[{sid}] PPTX 헤드라인")
        items = _content(sl, ir.cover)
        for name, stream in (("PPTX", p_stream), ("웹", h_stream)):
            miss = _in_order(stream, items)
            if miss is not None:
                errs.append(f"[{sid}] {name} 본문 차례: {miss}")
            for c in _chrome(sl, show_source):  # 둘레 글은 있는지만
                if c not in stream:
                    errs.append(f"[{sid}] {name} 둘레 글 없음: {c}")
        # 숫자 — 차트 밖 글의 수는 양쪽이 같아야 한다(대칭 차이, 쪽 번호·판은 뺀다)
        known = _footer_nums(n, str(ir.version))
        p_nums = _nums(p_text) - known
        h_nums = _nums(_html_text(_SVG.sub(" ", hs))) - known
        if p_nums ^ h_nums:
            errs.append(f"[{sid}] 수 다름 — PPTX만 {sorted(p_nums - h_nums)} · 웹만 {sorted(h_nums - p_nums)}")
        # 차트 값 — PPTX 차트 XML 값이 웹 차트 SVG 글에 다 있다, IR 값도 양쪽에
        h_all = _nums(_html_text(hs))
        pc = _pptx_chart_vals(ps)
        if not pc <= h_all or not set(_chart_values(sl)) <= pc:
            errs.append(f"[{sid}] 차트 값 PPTX {sorted(pc)} · 웹에 없음 {sorted(pc - h_all)}")
        # 발표자 노트도 같은 글
        if _squash(p_notes) != _squash(h_notes):
            errs.append(f"[{sid}] 노트")
    return errs


@pytest.fixture(scope="module")
def twin(tmp_path_factory):
    """같은 IR로 만든 PPTX 장들과 웹 장들(모듈에서 한 번)."""
    pytest.importorskip("pptx")
    from pptx import Presentation

    from techdoc_core.deck.html_deck import HtmlDeckExporter
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    tmp = tmp_path_factory.mktemp("twin")
    config, ir, tokens = _load(tmp)
    _placeholders(tmp)
    try:
        rep = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE).build(ir, tmp / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    index = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE).export(ir, tmp / "w")
    assert rep.slides == len(ir.slides)
    return ir, list(Presentation(str(rep.out)).slides), _sections(index.read_text(encoding="utf-8"))


def test_html_user_types_pptx_only_marker(tmp_path):
    """사용자 장 유형(slide_types)은 웹에서 빼지 않고 「PPTX 전용 장」 표지·제목·노트, 경고 pptx_only —
    같은 IR의 PPTX와 쌍둥이 시험도 통과(v1.12-h6 리뷰 1차 S1)."""
    pytest.importorskip("pptx")
    from pptx import Presentation

    from scripts.deck_build import load_deck
    from techdoc_core.deck.html_deck import HtmlDeckExporter
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    config, ir, tokens = load_deck(_copy_fixture(tmp_path, user=True))
    _placeholders(tmp_path)
    ex = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE)
    index = ex.export(ir, tmp_path / "w")
    secs = _sections(index.read_text(encoding="utf-8"))
    assert len(secs) == len(ir.slides) == 25
    user = [s for s in ir.slides if s.get("user_type")]
    # 모듈이 공식 DIV를 바꾸므로 본보기 설계 파일의 DIV 장도 사용자 유형(원본 생성기와 같음)
    assert user == [s for s in ir.slides if s["type"] in ("BANNER", "DIV", "NOTE")]
    assert {s["type"] for s in user} == {"BANNER", "DIV", "NOTE"}
    assert [w["slide_id"] for w in ex.warnings if w["kind"] == "pptx_only"] == [s["id"] for s in user]
    banner = next(s for s in secs if 'data-id="u-01"' in s)
    assert "PPTX 전용 장" in banner and "가상 정원의 네 계절" in banner and "사용자 유형 장의 발표자 노트" in banner
    assert 'data-hidden="1"' in next(s for s in secs if 'data-id="u-03"' in s)
    try:
        rep = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE).build(ir, tmp_path / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    assert _parity_errors(ir, list(Presentation(str(rep.out)).slides), secs) == []


def test_html_pptx_text_parity(twin):
    """같은 IR → PPTX와 웹: 장 수·헤드라인·본문 글 차례·둘레 글(시사점·출처·경로·배지·장 알약·주석)·
    차트 밖 숫자(대칭 차이)·차트 값·숨김 장·노트가 같다(기하 동치는 요구하지 않음)."""
    ir, pslides, secs = twin
    assert _parity_errors(ir, pslides, secs) == []


@pytest.mark.parametrize("cut", ["takeaway", "source", "crumb", "badge", "number"])
def test_html_pptx_parity_catches_missing_chrome(twin, cut):
    """리뷰 1차 I1 — 웹에서 둘레 글 하나를 지우면 쌍둥이 시험이 잡는다(음성 확인)."""
    ir, pslides, secs = twin
    secs = list(secs)
    pat = {"takeaway": r'<div class="sl-takeaway">.*?</div>',
           "source": r'<span class="sl-src">.*?</span>',
           "crumb": r'<span class="sl-crumb[^"]*">.*?</span>',
           "badge": r'<span class="sl-badge">.*?</span>',
           "number": None}[cut]
    k = next(i for i, sl in enumerate(ir.slides) if (sl.get(cut) if cut in ("takeaway", "source", "crumb",
                                                                             "badge") else sl["type"] == "T4"))
    if pat:
        secs[k] = re.sub(pat, "", secs[k], count=1, flags=re.S)
    else:  # 웹에만 있는 수 하나(표 칸 글을 바꿈)
        secs[k] = secs[k].replace("주 2회", "주 7회", 1)
    errs = _parity_errors(ir, pslides, secs)
    assert errs and all(e.startswith(f"[{ir.slides[k]['id']}]") for e in errs), errs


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
    "scatter": "c5f3a725a4c07928", "stacked_bar": "6fff7cac3188cbe7",
    # timeline만 바뀜(v1.12.1 검증 V-59): 양 끝이 정수(0~3)인 축의 눈금이 0·0.6·1.2…(구간 5등분)에서 0·1·2·3
    # (정수 간격)으로. 옛 값 d1d56ac09a50c6d1
    "timeline": "67d7256e72b28334",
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
    assert len(ids) == len(set(ids)) == 22 and all(re.fullmatch(r"s-[0-9a-f]{10}(-\d+)?", i) for i in ids)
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
    # 숨김 장도 잰다(리뷰 1차 M5 — 기본 CSS가 숨김 장을 감춰도 재기 모드에서는 펼친다)
    last = rep[-1]
    assert last["hidden"] is True and last["id"] == "9-01"
    assert next(p for p in last["parts"] if p["part"] == "slide")["client"] > 0


# ── 리뷰 1차 ──

def _one_slide_ir(ir, body: dict, typ: str = "T7"):
    sl = dict(ir.slides[14], type=typ, body=body)
    ir.slides = [sl]
    return ir


def test_timeline_shades_must_be_hex(tmp_path):
    """M1 — 시각 요소 shades 값은 hex만 style에 싣는다. 아니면 경고하고 건너뛴다(속성 주입 없음)."""
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    config, ir, tokens = _load(tmp_path)
    tl = {"periods": ["가", "나"], "lanes": [["줄", ["a", "b"]]],
          "shades": ["#123abc", 'red;x:1" onmouseover="y', "fff"]}
    ex = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE)
    html = ex.export(_one_slide_ir(ir, {"timeline": tl}), tmp_path / "o").read_text(encoding="utf-8")
    assert "--deck-shade-0:#123abc" in html and "--deck-shade-2:#fff" in html
    assert "onmouseover" not in html and "red;x" not in html
    assert any(w["kind"] == "visual" and "shades" in w["msg"] for w in ex.warnings)


def test_chart_same_series_names_no_zero_width_in_text(tmp_path):
    """M2 — 같은 이름 계열 둘: 둘 다 그리고, 범례 글에 보이지 않는 표식(U+200B)을 싣지 않는다."""
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    config, ir, tokens = _load(tmp_path)
    chart = {"kind": "column", "categories": ["a", "b"], "series": [["값", [1, 2]], ["값", [3, 4]]]}
    html = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE).export(
        _one_slide_ir(ir, {"chart": chart}, "T8"), tmp_path / "o").read_text(encoding="utf-8")
    assert "​" not in html
    svg = re.search(r'<svg class="chart .*?</svg>', html, re.S).group(0)
    assert len(re.findall(r'class="ch-legend"[^>]*>값<', svg)) == 2
    assert {float(x) for x in re.findall(r'class="ch-val"[^>]*>([\d.]+)<', svg)} >= {1, 2, 3, 4}


def test_hidden_slide_hidden_without_script():
    """M5 — 스크립트가 꺼져도 숨김 장은 보이지 않는다(기본 CSS). 전체 보기·재기 모드에서만 다시 보인다."""
    css = re.sub(r"\s+", "", (ASSETS / "deck.css").read_text(encoding="utf-8"))
    base = css[:css.index("@mediaprint")]
    assert '.slide[data-hidden="1"]{display:none}' in base
    assert re.search(r'html\.js\.overview\.slide\[data-hidden="1"\]\{[^}]*display:block', base)
    assert re.search(r"html\.deck-measure\.slide\{[^}]*display:block!important", base)
