"""디자인 토큰 정본·층 로더 (v1.12-a2, F92 첫 단계)."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from techdoc_core.design.tokens import (
    TokenLayerError,
    Tokens,
    core_tokens_path,
    load_tokens,
)
from techdoc_core.qc.config import default_config, load_config

REQUIRED = {
    "font.body": None,
    "web.size.body": "px",
    "web.size.small": "px",
    "web.size.min": "px",
    "web.size.diagram_min": "px",
    "print.size.body": "pt",
    "print.size.small": "pt",
    "print.size.note": "pt",
    "print.size.min": "pt",
    "print.size.h1": "pt",
    "print.size.h2": "pt",
    "print.size.h3": "pt",
    "print.size.h4": "pt",
    "print.leading.body": "ratio",
    "print.page.width": "mm",
    "print.page.height": "mm",
    "print.page.margin.top": "mm",
    "print.page.margin.bottom": "mm",
    "print.page.margin.inner": "mm",
    "print.page.margin.outer": "mm",
    "print.page.text_width": "mm",
    "contrast.text_min": "ratio",
    "contrast.text_body": "ratio",
    "contrast.large_min": "ratio",
    "contrast.graphic_min": "ratio",
    "color.semantic.risk": "hex",
    "color.semantic.caution": "hex",
    "color.semantic.info": "hex",
    "color.semantic.sub": "hex",
    "color.ink.print": "hex",
    "fig.web_max_w": "px",
}


def _write(path: Path, tokens: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": tokens},
                                   allow_unicode=True), encoding="utf-8")
    return path


def test_f92_core_tokens_load():
    t = load_tokens()
    assert isinstance(t, Tokens)
    for name, unit in REQUIRED.items():
        assert name in t.names(), name
        if unit:
            assert t.unit(name) == unit, name
        assert t.why(name).strip(), f"{name}: why 없음"
    # a1 결정값
    assert t.get("web.size.body") == 16
    assert t.get("web.size.small") == 14
    assert t.get("print.size.body") == 10.5
    assert t.get("print.size.small") == 9.5
    assert t.get("print.size.note") == 8.5
    assert t.get("print.size.min") == 7
    assert t.get("web.size.min") == 11
    assert t.get("print.leading.body") == 1.66
    assert t.get("contrast.text_min") == 4.5
    assert t.get("contrast.text_body") == 7.0
    assert t.get("color.semantic.caution") == "#9A5C00"
    assert t.get("color.ink.print") == "#1C2025"
    assert t.get("print.page.text_width") == 178
    assert t.get("print.size.steps") == [17, 12.5, 11.5, 10.5, 9.5, 8.5]
    body = t.get("font.body")
    assert body[:3] == ["Pretendard", "Noto Sans KR", "Malgun Gothic"]
    assert all("/" not in f and "\\" not in f for f in body)  # 경로 없음


def test_every_core_entry_has_class_and_why():
    raw = yaml.safe_load(core_tokens_path().read_text(encoding="utf-8"))
    assert raw["schema"] == "techdoc-tokens/1"
    for e in raw["tokens"]:
        assert e["class"] in {"readability", "identity", "kind_layout"}, e["name"]
        assert str(e["why"]).strip(), e["name"]
        assert e["class"] == "readability", f"본체에는 가독성 값만: {e['name']}"


def test_units_conversion():
    t = load_tokens()
    assert t.pt("print.size.body") == 10.5
    assert t.px("web.size.body") == 16
    assert abs(t.mm("print.page.text_width") - 178) < 1e-9
    assert abs(t.px("print.size.body") - 14.0) < 1e-9  # 10.5pt = 14px
    assert abs(t.mm("print.page.margin.top") - 20) < 1e-9
    with pytest.raises(TypeError):
        t.pt("font.body")


def test_css_vars_sorted_deterministic():
    a = load_tokens().css_vars()
    b = load_tokens().css_vars()
    assert a == b
    lines = [ln for ln in a.splitlines() if ln.strip()]
    names = [ln.split(":")[0].strip() for ln in lines]
    assert names == sorted(names)
    assert all(n.startswith("--tok-") for n in names)
    assert "--tok-web-size-body: 16px;" in a
    assert "--tok-print-size-body: 10.5pt;" in a
    assert "--tok-print-leading-body: 1.66;" in a
    assert load_tokens().css_vars(prefix="--x-").splitlines()[0].startswith("--x-")


def test_layer_override_requires_flag(tmp_path):
    cfg = default_config(tmp_path)
    cfg.design_tokens = _write(tmp_path / "p.yaml", [
        {"name": "color.ink.print", "value": "#000000", "unit": "hex",
         "class": "readability", "why": "프로젝트 먹색"}])
    with pytest.raises(TokenLayerError, match=r"color.ink.print"):
        load_tokens(cfg)
    cfg.design_tokens = _write(tmp_path / "p.yaml", [
        {"name": "color.ink.print", "value": "#000000", "unit": "hex",
         "class": "readability", "why": "프로젝트 먹색", "override": True}])
    assert load_tokens(cfg).get("color.ink.print") == "#000000"


def test_readability_floor_lowering_needs_override(tmp_path):
    cfg = default_config(tmp_path)
    low = {"name": "print.size.min", "value": 6, "unit": "pt", "class": "readability",
           "why": "촘촘한 도표"}
    cfg.design_tokens = _write(tmp_path / "p.yaml", [low])
    with pytest.raises(TokenLayerError, match=r"print.size.min"):
        load_tokens(cfg)
    cfg.design_tokens = _write(tmp_path / "p.yaml", [{**low, "override": True}])
    assert load_tokens(cfg).pt("print.size.min") == 6
    # 올리는 것은 플래그 없이 허용
    cfg.design_tokens = _write(tmp_path / "p.yaml", [{**low, "value": 8}])
    assert load_tokens(cfg).pt("print.size.min") == 8


def test_series_layer_overrides_book_color(tmp_path):
    cfg = default_config(tmp_path)
    cfg.series = tmp_path / "series"
    _write(cfg.series / "tokens.yaml", [
        {"name": "color.book.900", "value": "#123456", "unit": "hex", "class": "identity",
         "why": "시리즈 편 색"},
        {"name": "color.theme.accent", "value": "#abcdef", "unit": "hex", "class": "identity",
         "why": "시리즈 강조색", "override": True}])
    t = load_tokens(cfg)
    assert t.get("color.book.900") == "#123456"
    assert t.get("color.theme.accent") == "#abcdef"  # 테마 위에 시리즈
    assert t.layer("color.book.900") == "series"
    assert load_tokens().names().isdisjoint({"color.book.900"})


def test_layer_order_kind_then_project(tmp_path):
    cfg = default_config(tmp_path)
    cfg.kind = "methodology"
    t = load_tokens(cfg)
    assert t.layer("font.epigraph") == "kind"
    assert "font.epigraph" not in load_tokens().names()  # 본체엔 책 조판 없음


def test_no_deck_tokens_in_core():
    t = load_tokens()
    assert not [n for n in t.names() if n.startswith(("deck.", "tok.deck"))]
    text = core_tokens_path().read_text(encoding="utf-8")
    assert "deck." not in text.replace("text_deck", "")


def test_identity_colors_only_in_theme_or_series():
    core = yaml.safe_load(core_tokens_path().read_text(encoding="utf-8"))
    for e in core["tokens"]:
        assert not e["name"].startswith(("color.book", "color.theme", "color.palette")), e["name"]


@pytest.mark.parametrize("theme", ["light", "green", "premium", "slate"])
def test_theme_files_complete(theme):
    t = load_tokens(theme=theme)
    names = sorted(n for n in t.names() if n.startswith("color.theme."))
    assert len(names) == 24
    assert "gradient" in t.get("color.theme.hero-bg")


def test_theme_values_match_webbook_themes():
    """테마 토큰 = a3 이전 webbook._THEMES 값(스냅숏 fixture, v1.12-a3에서 _THEMES 삭제)."""
    import json

    snap_path = Path(__file__).resolve().parent / "fixtures" / "design_a3" / "theme_css_vars.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    for theme in ("light", "green", "premium", "slate"):
        t = load_tokens(theme=theme)
        got = {n[len("color.theme."):]: t.get(n) for n in t.names() if n.startswith("color.theme.")}
        assert got == snap[theme], theme


def test_theme_alias_and_unknown(tmp_path):
    assert load_tokens(theme="classic").get("color.theme.accent") == \
        load_tokens(theme="green").get("color.theme.accent")
    with pytest.raises(TokenLayerError, match="nope"):
        load_tokens(theme="nope")


def test_config_design_keys(tmp_path):
    (tmp_path / "techdoc.project.yaml").write_text(
        "design:\n  theme: slate\n  tokens: my.yaml\n", encoding="utf-8")
    _write(tmp_path / "my.yaml", [
        {"name": "color.book.500", "value": "#010203", "unit": "hex", "class": "identity",
         "why": "프로젝트 편 색"}])
    cfg = load_config(tmp_path)
    assert cfg.design_theme == "slate"
    assert cfg.design_tokens == tmp_path / "my.yaml"
    t = load_tokens(cfg)
    assert t.get("color.book.500") == "#010203"
    assert t.get("color.theme.accent") == load_tokens(theme="slate").get("color.theme.accent")


def test_bad_layer_file(tmp_path):
    cfg = default_config(tmp_path)
    p = tmp_path / "bad.yaml"
    p.write_text("schema: techdoc-tokens/9\ntokens: []\n", encoding="utf-8")
    cfg.design_tokens = p
    with pytest.raises(TokenLayerError, match="schema"):
        load_tokens(cfg)
    cfg.design_tokens = _write(p, [{"name": "x.y", "value": 1, "unit": "px", "class": "readability"}])
    with pytest.raises(TokenLayerError, match="why"):
        load_tokens(cfg)


def test_explicit_theme_beats_config(tmp_path):
    (tmp_path / "techdoc.project.yaml").write_text("design:\n  theme: green\n", encoding="utf-8")
    cfg = load_config(tmp_path)
    accent = lambda t: t.get("color.theme.accent")  # noqa: E731
    assert accent(load_tokens(cfg, theme="light")) == accent(load_tokens(theme="light"))
    assert accent(load_tokens(cfg)) == accent(load_tokens(theme="green"))
    assert accent(load_tokens(cfg, theme=None)) == accent(load_tokens(theme="green"))
    assert accent(load_tokens(default_config(tmp_path), theme=None)) == accent(load_tokens(theme="light"))
    assert accent(load_tokens(None, theme=None)) == accent(load_tokens(theme="light"))


@pytest.mark.parametrize("bad", ["a;b", "x{y", "x}y", "a\nb"])
def test_css_vars_rejects_injection(tmp_path, bad):
    cfg = default_config(tmp_path)
    cfg.design_tokens = _write(tmp_path / "p.yaml", [
        {"name": "color.book.900", "value": bad, "unit": "css", "class": "identity", "why": "x"}])
    with pytest.raises(TokenLayerError, match=r"color\.book\.900"):
        load_tokens(cfg).css_vars()
