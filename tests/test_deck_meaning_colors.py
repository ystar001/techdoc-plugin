"""덱 의미색 — 뜻 이름 한 벌·테마마다 다른 색·강조 칸·흑백 단서 (검증 F4 · V-58).

- 뜻 이름(제안·주의·위험·참고·기존·중립)은 테마 강조색이 아니라 **뜻**이다 — 테마 넷 모두에서 서로 다른 색,
  「제안」은 녹색 계열(light 테마에서 파랑으로 그려지던 결함), 「주의」는 주황 계열.
- 설계 파일·콘티·생성기가 같은 이름을 쓴다 — 한국어 뜻 이름·영문 id·원본 색 이름이 같은 토큰으로 풀린다.
- T8 글머리·T4 행·열(그리고 T1 lead·T3 카드·시사점 띠)에 강조 칸 `emphasis` — 웹·PPTX가 같은 토큰을 칠한다.
- 흑백 — 강조 요소는 색 말고도 굵기·막대(이름표 `techdoc-emph`)·굵은 테두리로 가른다(밝기 대비로 잰다).
- deck.yaml `meaning_colors`로 기획서가 정한 다른 색을 쓸 수 있다.
"""
from __future__ import annotations

import colorsys
import re
import warnings
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
THEMES = ("light", "green", "premium", "slate")
DATE = "2026-01-15"
HOT = ("proposal", "caution", "risk", "reference")


def _tok(theme: str):
    from techdoc_core.design.tokens import load_tokens

    return load_tokens(media="deck", theme=theme)


def _rgb(h: str) -> tuple[float, float, float]:
    h = str(h).lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _lum(h: str) -> float:
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in _rgb(h)]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _hue(h: str) -> float:
    return colorsys.rgb_to_hls(*_rgb(h))[0] * 360


# ── 토큰: 뜻마다 다른 색, 테마 강조색과 무관 ──

@pytest.mark.parametrize("theme", THEMES)
def test_v58_meanings_distinct_and_proposal_green(theme):
    t = _tok(theme)
    fg = {m: t.get(f"deck.meaning.{m}") for m in (*HOT, "current", "neutral")}
    assert len({fg[m] for m in HOT}) == len(HOT), (theme, fg)
    assert not {fg[m] for m in HOT} & {fg["neutral"], fg["current"]}, (theme, fg)
    assert 85 <= _hue(fg["proposal"]) <= 165, (theme, "제안이 녹색 계열이 아님", fg["proposal"])
    assert 20 <= _hue(fg["caution"]) <= 50, (theme, "주의가 주황 계열이 아님", fg["caution"])
    assert fg["caution"] != fg["risk"]


def test_v58_light_proposal_is_not_theme_accent():
    t = _tok("light")
    assert t.get("deck.meaning.proposal") != t.get("deck.color.accent")


@pytest.mark.parametrize("theme", THEMES)
def test_v58_meaning_text_contrast(theme):
    """강조한 글은 뜻 색으로 쓴다 — 지면·옅은 면 위에서 4.5:1 이상(회색 뜻의 강조 글은 헤드라인 색으로 쓴다)."""
    t = _tok(theme)
    bg = t.get("deck.color.bg")
    for m in (*HOT, "current", "neutral"):
        fg, soft = t.get(f"deck.meaning.{m}"), t.get(f"deck.meaning.{m}_soft")
        assert _contrast(fg, bg) >= 4.5, (theme, m, fg, bg)
        if m in HOT:
            assert _contrast(fg, soft) >= 4.5, (theme, m, fg, soft)


@pytest.mark.parametrize("theme", THEMES)
def test_v58_gray_cue_luminance(theme):
    """흑백 — 강조 막대·굵은 테두리(뜻 색)는 지면과 3:1 이상, 보통 칸 테두리(옅은 회색)보다 확실히 짙다."""
    t = _tok(theme)
    bg, border = t.get("deck.color.bg"), t.get("deck.color.border")
    assert _contrast(border, bg) < 1.6
    for m in HOT:
        fg = t.get(f"deck.meaning.{m}")
        assert _contrast(fg, bg) >= 3.0, (theme, m)
        assert _contrast(fg, border) >= 2.5, (theme, m)


# ── 이름 한 벌 ──

@pytest.mark.parametrize(("names", "meaning"), [
    (("제안", "proposal", "green"), "proposal"),
    (("주의", "caution", "amber"), "caution"),
    (("위험", "risk", "red"), "risk"),
    (("참고", "reference", "blue", "info"), "reference"),
    (("기존", "current"), "current"),
    (("중립", "neutral", "grey"), "neutral"),
])
def test_v58_tone_names_resolve_to_one_meaning(names, meaning):
    from techdoc_core.deck.spec import TONES, tone_tokens

    for n in names:
        assert TONES[n] == meaning, n
        assert tone_tokens(n) == (f"deck.meaning.{meaning}", f"deck.meaning.{meaning}_soft"), n


def test_v58_roles_meanings_has_caution_and_match_tones():
    import yaml

    from techdoc_core.deck.spec import TONES

    roles = yaml.safe_load((PLUGIN / "bundles" / "core" / "deck" / "roles.yaml").read_text(encoding="utf-8"))
    assert roles["meanings"]["주의"] == "caution"
    for label, mid in roles["meanings"].items():
        assert TONES[label] == mid


# ── 설계 파일 강조 칸 ──

def _spec(tmp: Path, slides: str, *, theme: str = "light", extra: str = "") -> Path:
    (tmp / "spec.yaml").write_text("slides:\n" + slides, encoding="utf-8")
    cfg = tmp / "deck.yaml"
    cfg.write_text(f"title: 합성 덱\nversion: v1\ntheme: {theme}\nspecs: [spec.yaml]\n{extra}", encoding="utf-8")
    return cfg


T8 = """\
  - id: a1
    type: T8
    headline: 막대와 조건을 함께 본다
    chart: {kind: bar, categories: [가, 나], series: [[값, [10, 20]]], tone: 중립}
    bullets: [첫째 조건, 둘째 조건]
    emphasis: {bullet: 2, tone: 주의}
"""
T4_ROW = """\
  - id: a2
    type: T4
    headline: 마지막 행이 낮게 읽는다
    table: {header: [방법, 오차], rows: [[가 방법, "0.1"], [나 방법, "0.2"]]}
    emphasis: {row: 2, tone: 주의}
"""
T4_COL = """\
  - id: a3
    type: T4
    headline: 맞지 않으면 미룬다
    table: {header: [항목, 맞지 않으면], rows: [[가 항목, 미룬다], [나 항목, 다시 잰다]]}
    emphasis: {col: 2, tone: caution}
"""
T5 = """\
  - id: a4
    type: T5
    headline: 판단이 기준값에서 나온다
    diagram:
      kind: flow
      steps: [[측정, 잰다, grey], [판단, 기준값과 견준다, green], [밸브, 연다, grey]]
"""
T3 = """\
  - id: a5
    type: T3
    headline: 셋째 값이 가장 크다
    cards: [[가, "34%", 설명, grey], [나, "31%", 설명, grey], [다, "95%", 설명, grey]]
    emphasis: {card: 3}
"""
T1 = """\
  - id: a6
    type: T1
    headline: 끊길 때의 동작은 확인해야 한다
    lead: 그 동작은 확인한 자료에 없다
    bullets: [첫째, 둘째]
    emphasis: {lead: true, tone: 주의}
  - id: a7
    type: T1
    headline: 우리 밭부터 점검하자
    bullets: [첫째]
    takeaway: 점검이 다음 할 일이다
    emphasis: {takeaway: true, tone: 제안}
"""
ALL = T8 + T4_ROW + T4_COL + T5 + T3 + T1


def _load(cfg: Path):
    from scripts.deck_build import load_deck

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return load_deck(cfg)


def test_v58_emphasis_loads_into_ir(tmp_path):
    _config, ir, _t = _load(_spec(tmp_path, ALL))
    em = {s["id"]: s.get("emphasis") for s in ir.slides}
    assert em["a1"] == {"bullet": 2, "tone": "주의"}
    assert em["a2"] == {"row": 2, "tone": "주의"}
    assert em["a5"] == {"card": 3}


@pytest.mark.parametrize(("slide", "msg"), [
    ("  - {id: x, type: T8, headline: 가, chart: {kind: bar, categories: [가], series: [[값, [1]]]}, "
     "bullets: [가], emphasis: {bullet: 3, tone: 주의}}\n", "bullet"),
    ("  - {id: x, type: T4, headline: 가, table: {header: [가], rows: [[나]]}, emphasis: {row: 0}}\n", "row"),
    ("  - {id: x, type: T4, headline: 가, table: {header: [가], rows: [[나]]}, emphasis: {col: 2}}\n", "col"),
    ("  - {id: x, type: T4, headline: 가, table: {header: [가], rows: [[나]]}, emphasis: {row: 1, tone: 보라}}\n",
     "tone"),
    ("  - {id: x, type: T4, headline: 가, table: {header: [가], rows: [[나]]}, emphasis: {row: 1, col: 1}}\n",
     "하나"),
    ("  - {id: x, type: T5, headline: 가, diagram: {kind: flow, steps: [[가, 나], [다, 라]]}, "
     "emphasis: {bullet: 1}}\n", "bullet"),
    ("  - {id: x, type: T1, headline: 가, bullets: [가], emphasis: {takeaway: true}}\n", "takeaway"),
])
def test_v58_emphasis_rejects_bad_slot(tmp_path, slide, msg):
    from techdoc_core.deck.spec import DeckSpecError

    with pytest.raises(DeckSpecError, match=msg):
        _load(_spec(tmp_path, slide))


def test_v58_emphasis_counted_once_and_not_screen_text(tmp_path):
    from techdoc_core.deck.checks import emphasis_count, screen_fields, slide_strings

    _config, ir, _t = _load(_spec(tmp_path, ALL))
    for s in ir.slides:
        assert emphasis_count(s) == 1, s["id"]  # a4는 회색 사이 제안색 한 칸
        assert not any(t in ("주의", "caution", "제안") for _f, t in screen_fields(s)), s["id"]
    a2 = next(s for s in ir.slides if s["id"] == "a2")
    assert "주의" not in slide_strings(a2) and "2" not in slide_strings(a2)  # 그리기 지시 값은 수치 대조 밖


# ── PPTX — 같은 토큰, 흑백 단서 ──

def _pptx(tmp: Path, theme: str = "light", extra: str = ""):
    pytest.importorskip("pptx")
    from pptx import Presentation

    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    config, ir, tokens = _load(_spec(tmp, ALL, theme=theme, extra=extra))
    try:
        b = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE)
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    b.build(ir, tmp / "d.pptx")
    return Presentation(str(tmp / "d.pptx")), tokens


def _hex(rgb) -> str:
    return "#" + str(rgb).lower()


def _runs(slide):
    for sh in slide.shapes:
        if sh.has_text_frame:
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    yield r
        if getattr(sh, "has_table", False) and sh.has_table:
            for row in sh.table.rows:
                for c in row.cells:
                    for p in c.text_frame.paragraphs:
                        for r in p.runs:
                            yield r


def _run(slide, text):
    return next(r for r in _runs(slide) if r.text.strip() == text)


def _marks(slide) -> list:
    return [sh for sh in slide.shapes if sh.name == "techdoc-emph"]


@pytest.mark.parametrize("theme", THEMES)
def test_v58_pptx_emphasis_uses_meaning_tokens(tmp_path, theme):
    from techdoc_core.deck.spec import tone_tokens

    prs, t = _pptx(tmp_path, theme)
    sl = {i: prs.slides[i] for i in range(len(prs.slides))}
    caution = t.get(tone_tokens("주의")[0]).lower()
    soft = t.get(tone_tokens("주의")[1]).lower()
    proposal = t.get(tone_tokens("제안")[0]).lower()
    # T8 둘째 글머리 — 주의색·굵게 + 막대 표식, 첫째는 보통
    r2, r1 = _run(sl[0], "둘째 조건"), _run(sl[0], "첫째 조건")
    assert _hex(r2.font.color.rgb) == caution and r2.font.bold
    assert not r1.font.bold and _hex(r1.font.color.rgb) != caution
    assert len(_marks(sl[0])) == 1 and _hex(_marks(sl[0])[0].fill.fore_color.rgb) == caution
    # T8 차트 막대는 중립(차트 회색) — 테마 강조색이 아님(웹과 같은 tone_fill)
    from techdoc_core.deck.spec import tone_fill

    ch = next(sh for sh in sl[0].shapes if getattr(sh, "has_chart", False) and sh.has_chart).chart
    bar = _hex(ch.plots[0].series[0].format.fill.fore_color.rgb)
    assert bar == t.get(tone_fill("중립")).lower() and bar != t.get("deck.color.accent").lower()
    # T4 둘째 행 — 옅은 주의 면·주의색 굵은 글
    tbl = next(sh for sh in sl[1].shapes if getattr(sh, "has_table", False) and sh.has_table).table
    cell = tbl.cell(2, 0)
    assert _hex(cell.fill.fore_color.rgb) == soft
    assert _hex(cell.text_frame.paragraphs[0].runs[0].font.color.rgb) == caution
    assert cell.text_frame.paragraphs[0].runs[0].font.bold
    assert not tbl.cell(1, 0).text_frame.paragraphs[0].runs[0].font.bold
    # T4 둘째 열
    tbl = next(sh for sh in sl[2].shapes if getattr(sh, "has_table", False) and sh.has_table).table
    assert _hex(tbl.cell(1, 1).fill.fore_color.rgb) == soft and _hex(tbl.cell(1, 0).fill.fore_color.rgb) != soft
    # T5 판단(green) — 제안색 윗선 + 굵은 테두리(흑백 단서), 측정(grey)은 얇은 테두리
    hot = [sh for sh in sl[3].shapes if sh.name == "techdoc-emph"]
    assert len(hot) == 1 and _hex(hot[0].line.color.rgb) == proposal and hot[0].line.width.pt >= 2
    assert any(_hex(getattr(sh.fill, "fore_color", None).rgb) == proposal
               for sh in sl[3].shapes if sh.shape_type == 1 and sh.fill.type == 1)
    # T3 셋째 카드 — 색 없는 강조(굵은 테두리, 글 색)
    hot = _marks(sl[4])
    assert len(hot) == 1 and hot[0].line.width.pt >= 2
    # T1 lead — 주의 / 시사점 띠 — 제안
    lead = _run(sl[5], "그 동작은 확인한 자료에 없다")
    assert _hex(lead.font.color.rgb) == caution and lead.font.bold and len(_marks(sl[5])) == 1
    band = [sh for sh in sl[6].shapes if sh.shape_type == 1 and sh.fill.type == 1
            and _hex(sh.fill.fore_color.rgb) == proposal]
    assert band, "시사점 띠 막대가 제안색이 아님"


# ── 웹 — 같은 토큰 이름 ──

def _web(tmp: Path, theme: str = "light"):
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    config, ir, tokens = _load(_spec(tmp, ALL, theme=theme))
    index = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE).export(ir, tmp)
    html = index.read_text(encoding="utf-8")
    css = (index.parent / "assets" / "tokens.css").read_text(encoding="utf-8") + \
        (index.parent / "assets" / "deck.css").read_text(encoding="utf-8")
    return html, css, tokens


def _section(html: str, sid: str) -> str:
    m = re.search(rf'<section [^>]*data-id="{sid}".*?</section>', html, re.S)
    assert m, sid
    return m.group(0)


def test_v58_web_emphasis_same_tokens(tmp_path):
    from techdoc_core.deck.spec import tone_tokens

    html, css, _t = _web(tmp_path)
    for name in ("제안", "주의", "중립"):
        fg, soft = tone_tokens(name)
        cls = fg.rsplit(".", 1)[1]
        var = "--tok-" + re.sub(r"[^a-zA-Z0-9]+", "-", fg)
        rule = re.search(rf"\.tone-{cls}\{{([^}}]*)\}}", css)
        assert rule and f"var({var})" in rule.group(1), (name, cls)
        assert "var(--tok-" + re.sub(r"[^a-zA-Z0-9]+", "-", soft) + ")" in rule.group(1)
    s = _section(html, "a1")
    assert re.search(r'<li class="emph tone-caution">둘째 조건</li>', s), s
    assert '<li>첫째 조건</li>' in s
    s = _section(html, "a2")
    assert '<tr class="emph tone-caution">' in s
    s = _section(html, "a3")
    assert s.count('class="emph tone-caution"') == 3  # 머리 칸 + 본문 두 칸
    s = _section(html, "a4")
    assert 'class="fstep tone-proposal hot"' in s and 'class="fstep tone-neutral"' in s
    s = _section(html, "a5")
    assert s.count(" hot") == 1 and 'kcard tone-neutral hot' in s
    assert 'class="lead emph tone-caution"' in _section(html, "a6")
    assert 'class="sl-takeaway tone-proposal"' in _section(html, "a7")


def test_v58_web_gray_cue_rules():
    """흑백 단서 — 강조(.emph)는 굵게 + 뜻 색 막대, 칠한 칸(.hot)은 굵은 테두리. 색만으로 가르지 않는다."""
    css = (PLUGIN / "techdoc_core" / "renderers" / "assets" / "deck.css").read_text(encoding="utf-8")
    emph = " ".join(re.findall(r"[^{}]*\.emph[^{}]*\{([^}]*)\}", css))
    assert "font-weight:700" in emph and "var(--tone-fg" in emph
    hot = " ".join(re.findall(r"[^{}]*\.hot[^{}]*\{([^}]*)\}", css))
    assert re.search(r"border[^;]*calc\(var\(--hair\) \* [2-9]", hot), hot


DEFAULTS = """\
  - id: d1
    type: T5
    headline: 가
    diagram: {kind: flow, steps: [[가, 나], [다, 라]]}
  - id: d2
    type: T3
    headline: 나
    cards: [[가, "1", 설명], [나, "2", 설명], [다, "3", 설명]]
    takeaway: 띠 글이다
  - id: d3
    type: T1
    headline: 다
    bullets: [가]
    side: {kind: kpis, items: [[가, "1"], [나, "2"], [다, "3"]]}
"""


def test_v58_default_tones_neutral_web(tmp_path):
    """색을 적지 않은 칸은 뜻 없는 장식색(첫 칸)·중립(나머지) — 주의·위험·참고 색을 돌려 칠하지 않고 굵은 테두리도
    없다(fix 1 I2. 예전 시험은 「테마 강조색 차례 그대로」를 굳혔으나 원칙 「뜻 없으면 의미색 금지」로 바꿈)."""
    from techdoc_core.deck.html_deck import HtmlDeckExporter

    config, ir, tokens = _load(_spec(tmp_path, DEFAULTS))
    html = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=DATE).export(ir, tmp_path).read_text(
        encoding="utf-8")
    assert html.count('class="fstep tone-accent"') == 2 and " hot" not in html
    tones = re.findall(r'class="(?:kcard|kpi) (tone-[a-z]+)', html)
    assert tones == ["tone-accent", "tone-neutral", "tone-neutral"] * 2, tones
    assert 'class="sl-takeaway"' in html  # 띠 기본은 장식(뜻 클래스 없음)


@pytest.mark.parametrize("theme", THEMES)
def test_v58_decoration_is_not_a_meaning_color(tmp_path, theme):
    """장식(장 알약·글머리 점·시사점 띠 기본·색을 적지 않은 카드)은 어느 뜻 색과도 다르다 — green 테마에서도
    「제안」 녹색이 아니다(fix 1 I1·I2)."""
    t = _tok(theme)
    meanings = {t.get(f"deck.meaning.{m}").lower() for m in (*HOT, "current", "neutral")}
    orn = t.get("deck.color.ornament").lower()
    assert orn not in meanings and t.get("deck.color.ornament_soft").lower() not in {
        t.get(f"deck.meaning.{m}_soft").lower() for m in HOT}
    assert colorsys.rgb_to_hls(*_rgb(orn))[2] < 0.25, "장식색은 채도 낮은 회색 계열"
    assert _contrast(orn, t.get("deck.color.bg")) >= 4.5
    assert _contrast(orn, t.get("deck.color.ornament_soft")) >= 4.5
    pytest.importorskip("pptx")
    from pptx import Presentation

    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    config, ir, tokens = _load(_spec(tmp_path, DEFAULTS, theme=theme))
    try:
        PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE).build(ir, tmp_path / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    prs = Presentation(str(tmp_path / "d.pptx"))
    hot = {t.get(f"deck.meaning.{m}").lower() for m in HOT}
    for sl in prs.slides:
        fills = {_hex(sh.fill.fore_color.rgb) for sh in sl.shapes
                 if sh.shape_type == 1 and sh.fill.type == 1}
        assert not fills & hot, (theme, fills & hot)
        runs = {_hex(r.font.color.rgb) for r in _runs(sl) if r.font.color and r.font.color.type is not None}
        assert not runs & hot, (theme, runs & hot)


# ── 차트 강조 막대 — 웹·PPTX 같은 색 (fix 1 I3) ──

HL = """\
  - id: h1
    type: T8
    headline: 셋째 값이 크다
    chart: {kind: column, categories: [가, 나, 다], series: [[값, [10, 20, 30]]], highlight: 2, tone: 제안}
  - id: h2
    type: T8
    headline: 셋째 값이 크다
    chart: {kind: column, categories: [가, 나, 다], series: [[값, [10, 20, 30]]], highlight: 2}
"""


def test_v58_highlight_same_color_web_and_pptx(tmp_path):
    pytest.importorskip("pptx")
    from pptx import Presentation

    from techdoc_core.deck.html_deck import HtmlDeckExporter
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder
    from techdoc_core.deck.spec import tone_fill

    config, ir, t = _load(_spec(tmp_path, HL))
    html = HtmlDeckExporter(t, base_dir=config.base_dir, date=DATE).export(ir, tmp_path).read_text(encoding="utf-8")
    grey, prop, orn = (t.get(n).lower() for n in ("deck.color.neutral", tone_fill("제안"), "deck.color.ornament"))
    for sid, hot in (("h1", prop), ("h2", orn)):
        bars = re.findall(r'class="ch-s0 ch-bar" fill="(#[0-9a-fA-F]{6})"', _section(html, sid))
        assert [b.lower() for b in bars] == [grey, grey, hot], (sid, bars)
    try:
        PptxDeckBuilder(t, base_dir=config.base_dir, date=DATE).build(ir, tmp_path / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    prs = Presentation(str(tmp_path / "d.pptx"))
    for sl, hot in zip(prs.slides, (prop, orn), strict=True):
        ser = next(sh for sh in sl.shapes if getattr(sh, "has_chart", False) and sh.has_chart).chart.plots[0].series[0]
        assert [_hex(ser.points[j].format.fill.fore_color.rgb) for j in range(3)] == [grey, grey, hot]


def test_v58_accent_slot_warns(tmp_path):
    from techdoc_core.deck.spec import DeckSpecWarning, load_spec

    (tmp_path / "s.yaml").write_text(
        "slides:\n  - {id: a, type: T3, headline: 가, cards: [[가, '1', 설명, accent], [나, '2', 설명]]}\n",
        encoding="utf-8")
    with pytest.warns(DeckSpecWarning, match="accent"):
        load_spec(tmp_path / "s.yaml")


def test_v58_takeaway_emphasis_without_tone_builds(tmp_path):
    """tone 없는 띠 강조(F4 첫 커밋 꼴로 이미 쓴 설계 파일)는 오류 없이 중립 장식색 띠로 그린다(fix 2 — 호환)."""
    import warnings as _w

    from techdoc_core.deck.html_deck import HtmlDeckExporter

    with _w.catch_warnings():
        _w.simplefilter("error")  # 경고도 내지 않는다
        config, ir, t = _load(_spec(tmp_path, "  - {id: x, type: T1, headline: 가, bullets: [가], takeaway: 띠, "
                                              "emphasis: {takeaway: true}}\n"))
    html = HtmlDeckExporter(t, base_dir=config.base_dir, date=DATE).export(ir, tmp_path).read_text(encoding="utf-8")
    assert 'class="sl-takeaway"' in _section(html, "x")
    pytest.importorskip("pptx")
    from pptx import Presentation

    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    try:
        PptxDeckBuilder(t, base_dir=config.base_dir, date=DATE).build(ir, tmp_path / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    sl = Presentation(str(tmp_path / "d.pptx")).slides[0]
    fills = {_hex(sh.fill.fore_color.rgb) for sh in sl.shapes if sh.shape_type == 1 and sh.fill.type == 1}
    assert t.get("deck.color.ornament").lower() in fills
    assert not fills & {t.get(f"deck.meaning.{m}").lower() for m in HOT}


# ── deck.yaml meaning_colors — 기획서가 다른 색을 정하면 ──

def test_v58_meaning_colors_override(tmp_path):
    cfg = _spec(tmp_path, T8, extra="meaning_colors: {제안: '#1d4ed8', caution: '#c2410c'}\n")
    _c, _ir, t = _load(cfg)
    assert t.get("deck.meaning.proposal") == "#1d4ed8"
    assert t.get("deck.meaning.caution") == "#c2410c"
    soft = t.get("deck.meaning.caution_soft")
    assert soft != "#c2410c" and _contrast("#c2410c", soft) >= 4.0
    assert t.get("deck.meaning.risk") == _tok("light").get("deck.meaning.risk")


def test_v58_meaning_colors_rejects_bad(tmp_path):
    from techdoc_core.deck.spec import DeckSpecError

    with pytest.raises(DeckSpecError, match="meaning_colors"):
        _load(_spec(tmp_path, T8, extra="meaning_colors: {보라: '#123456'}\n"))
    with pytest.raises(DeckSpecError, match="meaning_colors"):
        _load(_spec(tmp_path, T8, extra="meaning_colors: {제안: 녹색}\n"))
