"""덱 토큰·중립 테마·원본 꼴 테마 변환 (v1.12-h1, 결정 E23-1).

덱 토큰(`deck.*`)은 `load_tokens(..., media="deck")`일 때만 겹친다. 색은 웹북 테마 4종과 같은 이름의
덱 테마 층(`bundles/core/themes/deck/<테마>.yaml`)에서 오고, 대부분 웹북 테마 의미색을 참조한다.
사용자 테마 파일(원본 꼴)은 플러그인에 넣지 않고 `--theme-file`로 받아 `load_legacy_theme`이 바꿔 덮는다.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from techdoc_core.design.tokens import TokenLayerError, load_tokens, themes_dir

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
BOUNDARY_WORDS = REPO / ".boundary_words.txt"
BOUNDARY_BASELINE = REPO / ".boundary_baseline.txt"
HEX = re.compile(r"^#[0-9a-f]{6}$")

DECK_COLORS = ("bg", "surface", "surface2", "surface3", "border", "border_strong", "text", "muted",
               "heading", "accent", "accent_soft", "info", "info_soft", "caution", "caution_soft",
               "caution_line", "risk", "risk_soft", "neutral", "on_accent")
DECK_COVER = ("bg", "bg2", "text", "muted", "highlight", "accent", "card", "line")


def _hex6(v: str) -> str:
    v = v.lower()
    return "#" + "".join(c * 2 for c in v[1:]) if len(v) == 4 else v


def test_deck_tokens_media_layer():
    """media="deck"일 때만 `deck.*`가 있고, 웹·인쇄 토큰 집합은 그대로다."""
    web = load_tokens()
    assert not any(n.startswith("deck.") for n in web.names())
    assert load_tokens(media="web").names() == web.names()
    assert not any(n.startswith("deck.") for n in load_tokens(media="print").names())
    deck = load_tokens(media="deck")
    assert web.names() < deck.names()
    for n in web.names():  # 덱 층이 웹 값을 바꾸지 않는다
        assert deck.get(n) == web.get(n), n
    assert deck.inch("deck.slide.width") == pytest.approx(13.333)
    assert deck.inch("deck.slide.height") == pytest.approx(7.5)
    assert deck.inch("deck.body_area.limit") == pytest.approx(6.9)  # render_check --limit 기본
    for k in ("headline", "body", "table", "note", "min"):
        assert deck.unit(f"deck.size.{k}") == "pt"
    assert deck.pt("deck.size.min") == 12
    for c in DECK_COLORS:
        assert HEX.match(deck.get(f"deck.color.{c}")), c
    for c in DECK_COVER:
        assert HEX.match(deck.get(f"deck.cover.{c}")), c
    shades = deck.get("deck.timeline_shades")
    assert isinstance(shades, list) and len(shades) == 4 and all(HEX.match(s) for s in shades)
    assert deck.get("deck.font.body") == web.get("font.body")  # 본체 글꼴 참조
    with pytest.raises(ValueError):
        load_tokens(media="slides")


def test_deck_theme_names_match_webbook():
    """덱 테마 이름 = 웹북 테마 이름(4종), 강조색은 웹북 테마 의미색 그대로(참조)."""
    from techdoc_core.renderers.webbook import THEME_NAMES

    deck_dir = themes_dir() / "deck"
    assert tuple(sorted(p.stem for p in deck_dir.glob("*.yaml"))) == THEME_NAMES
    assert set(THEME_NAMES) == {"light", "green", "premium", "slate"}
    for t in THEME_NAMES:
        tok = load_tokens(theme=t, media="deck")
        assert tok.get("deck.color.accent") == _hex6(tok.get("color.theme.accent")), t
        assert tok.get("deck.color.text") == _hex6(tok.get("color.theme.fg")), t
        assert tok.get("deck.color.bg") == _hex6(tok.get("color.theme.sheet")), t
    assert load_tokens(theme="classic", media="deck").theme == "green"
    # 원본 테마의 색 이름(green·amber 등)은 의미 이름으로 바뀌었다
    names = load_tokens(media="deck").names()
    assert not any(re.search(r"deck\.color\.(green|amber|red|blue|gold|leaf)", n) for n in names)


def test_deck_color_follows_theme_override(tmp_path):
    """참조라서 프로젝트 층이 웹북 강조색을 바꾸면 덱 강조색도 따라간다."""
    from techdoc_core.qc.config import load_config

    (tmp_path / "techdoc.project.yaml").write_text("design:\n  tokens: my.yaml\n", encoding="utf-8")
    (tmp_path / "my.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": [
        {"name": "color.theme.accent", "value": "#123456", "unit": "css", "class": "identity",
         "why": "기관 강조색", "override": True}]}), encoding="utf-8")
    cfg = load_config(tmp_path)
    assert load_tokens(cfg, media="deck").get("deck.color.accent") == "#123456"


def test_deck_min_size_needs_override(tmp_path):
    """`deck.size.min`(12pt, 도판 글자 하한)은 `override: true` 없이 못 내린다 — 올리기는 된다."""
    from techdoc_core.qc.config import load_config

    def proj(rows) -> Path:
        d = tmp_path / str(len(list(tmp_path.iterdir())))
        d.mkdir()
        (d / "techdoc.project.yaml").write_text("design:\n  tokens: my.yaml\n", encoding="utf-8")
        (d / "my.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": rows}),
                                   encoding="utf-8")
        return d

    row = {"name": "deck.size.min", "value": 10, "unit": "pt", "class": "readability", "why": "작게"}
    with pytest.raises(TokenLayerError, match="override"):
        load_tokens(load_config(proj([row])), media="deck")
    ok = load_tokens(load_config(proj([{**row, "override": True}])), media="deck")
    assert ok.pt("deck.size.min") == 10
    up = load_tokens(load_config(proj([{**row, "value": 14}])), media="deck")
    assert up.pt("deck.size.min") == 14
    # 웹 매체에서는 덱 토큰이 없으므로 덱 층 값은 걸러진다
    assert "deck.size.min" not in load_tokens(load_config(proj([row]))).names()


def test_legacy_theme_file_maps_to_tokens(tmp_path):
    """원본 꼴 테마(name·font·colors·cover·timeline_shades) → 덱 토큰 덮어쓰기. 합성 테마(중립 이름)."""
    import warnings

    from techdoc_core.deck.spec import DeckSpecWarning, load_legacy_theme

    f = tmp_path / "sample-theme.yaml"
    f.write_text(yaml.safe_dump({
        "name": "sample-theme",
        "font": "Sample Sans",
        "font_files": ["SAMPLE-R.TTF", "SAMPLE-B.TTF"],
        "symbol_font": "Sample Symbol",
        "colors": {"bg": "fafafa", "green": "336699", "green_soft": "e0e8f0", "amber": "aa6600",
                   "amber_bg": "fff0d0", "amber_line": "bb8800", "red": "cc3333", "blue": "3355aa",
                   "white": "ffffff", "chart_grey": 999999, "mystery": "000000"},
        "cover": {"bg": "112233", "gold": "ddbb55", "leaf": "88cc99"},
        "timeline_shades": ["eeeeee", "bbbbbb", "888888", "444444"],
    }), encoding="utf-8")
    base = load_tokens(media="deck")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        tok = load_legacy_theme(f, base)
    assert any("mystery" in str(x.message) and issubclass(x.category, DeckSpecWarning) for x in w)
    assert tok.get("deck.color.accent") == "#336699"
    assert tok.get("deck.color.accent_soft") == "#e0e8f0"
    assert tok.get("deck.color.caution") == "#aa6600"
    assert tok.get("deck.color.caution_soft") == "#fff0d0"
    assert tok.get("deck.color.caution_line") == "#bb8800"
    assert tok.get("deck.color.risk") == "#cc3333"
    assert tok.get("deck.color.info") == "#3355aa"
    assert tok.get("deck.color.neutral") == "#999999"  # 따옴표 없는 수 → 6자리 hex
    assert tok.get("deck.color.on_accent") == "#ffffff"
    assert tok.get("deck.color.bg") == "#fafafa"
    assert tok.get("deck.cover.bg") == "#112233"
    assert tok.get("deck.cover.highlight") == "#ddbb55"
    assert tok.get("deck.cover.accent") == "#88cc99"
    assert tok.get("deck.timeline_shades") == ["#eeeeee", "#bbbbbb", "#888888", "#444444"]
    assert tok.get("deck.font.body") == ["Sample Sans"]
    assert tok.get("deck.font.symbol") == ["Sample Symbol"]
    assert tok.get("deck.font.files") == ["SAMPLE-R.TTF", "SAMPLE-B.TTF"]
    assert tok.layer("deck.color.accent") == "theme_file"
    # 파일에 없는 값은 바탕 토큰 그대로, 바탕은 바뀌지 않는다
    assert tok.get("deck.color.heading") == base.get("deck.color.heading")
    assert base.get("deck.color.accent") != "#336699"
    assert tok.pt("deck.size.min") == 12


def test_legacy_theme_unquoted_octal_hex_restored(tmp_path):
    """리뷰 1차 M4 — 따옴표 없는 0으로 시작하는 hex(`012345`)를 PyYAML이 8진수 정수로 읽어도 바르게 되살리고
    따옴표를 쓰라고 경고한다. 0으로 시작하지 않는 6자리 수(`147646`)는 경고 없이 그대로."""
    import warnings

    from techdoc_core.deck.spec import DeckSpecWarning, load_legacy_theme

    f = tmp_path / "t.yaml"
    f.write_text("colors:\n  green: 012345\n  red: 147646\n  blue: 000017\n", encoding="utf-8")
    assert isinstance(yaml.safe_load(f.read_text(encoding="utf-8"))["colors"]["green"], int)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        tok = load_legacy_theme(f, load_tokens(media="deck"))
    assert tok.get("deck.color.accent") == "#012345"
    assert tok.get("deck.color.risk") == "#147646"
    assert tok.get("deck.color.info") == "#000017"
    msgs = [str(x.message) for x in w if issubclass(x.category, DeckSpecWarning)]
    assert any("green" in m and "따옴표" in m for m in msgs), msgs
    assert not any("red" in m for m in msgs), msgs


# 공개 경계 낱말 목록에 반드시 들어 있어야 할 사용자 덱 테마 이름·기관 CI 낱말 — 낱말 자체는 공개
# 시험에 쓸 수 없으므로 sha256 앞 16자로 고정한다(대소문자 꼴마다 하나). 리뷰 1차 M8·I2.
REQUIRED_WORD_HASHES = {
    "c8496baff52f0bd6", "e5789ea22dfb0888",  # 사용자 테마 이름(소문자·대문자)
    "2494e0e689082a5a",                      # 사용자 테마 이름 2
    "0ae4757ab8f52de7", "470b9cbc5a30a535",  # 기관 약어(대문자·소문자)
}


def _boundary_words() -> list[str]:
    if not BOUNDARY_WORDS.is_file():
        pytest.skip("공개 경계 낱말 목록 없음(공개 미러) — private 레포에서만 검사")
    from scripts.check_public_boundary import _read_lines

    return _read_lines(BOUNDARY_WORDS)


def test_deck_no_private_theme_names():
    """플러그인 전 파일에 사용자 테마 이름·기관 CI 낱말 0 — 고정 낱말(해시)이 목록에 있고, 목록으로 검사해 0건."""
    import hashlib

    from scripts.check_public_boundary import _read_lines, scan

    words = _boundary_words()
    have = {hashlib.sha256(w.encode("utf-8")).hexdigest()[:16] for w in words}
    assert have >= REQUIRED_WORD_HASHES, sorted(REQUIRED_WORD_HASHES - have)
    baseline = set(_read_lines(BOUNDARY_BASELINE)) if BOUNDARY_BASELINE.is_file() else set()
    hits = scan(PLUGIN, words, baseline)
    assert hits == [], hits[:5]


def test_deck_skill_theme_names_in_boundary_words():
    """원본 발표 스킬 폴더가 있는 환경에서만 — 그 테마 파일 이름·name 칸이 낱말 목록에 든다(없으면 skip)."""
    skill_themes = Path.home() / ".claude" / "skills" / "message-deck" / "themes"
    if not skill_themes.is_dir():
        pytest.skip("원본 발표 스킬 테마 폴더 없음 — 사용자 환경에서만 검사")
    words = _boundary_words()
    for p in sorted(skill_themes.glob("*.yaml")):
        name = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("name", p.stem)
        assert any(w in p.stem for w in words), f"낱말 목록에 테마 파일 이름 없음: {p.name}"
        assert any(w in str(name) for w in words), f"낱말 목록에 테마 이름 없음: {p.name}"
