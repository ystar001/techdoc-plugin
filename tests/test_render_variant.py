"""판본 제외 규칙 채널 (v1.12-b5, F62) — `techdoc-exclude/1`·--exclude-config."""
import json
import sys
from pathlib import Path

import pytest

from techdoc_core.render import build_ir_from_cards
from techdoc_core.render.variant import ExcludeConfig, apply_variant, load_exclude_config
from techdoc_core.renderers.webbook import WebbookExporter


def _card(d: Path, cid: str, title: str, **secs: str) -> None:
    secs = secs or {"s1": "기본 본문."}
    card = {"card_id": cid, "title": title,
            "sections": {k: {"title": k, "body": v} for k, v in secs.items()}}
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


def _cfg(tmp_path: Path, **data) -> Path:
    p = tmp_path / "general_exclude.json"
    p.write_text(json.dumps({"schema": "techdoc-exclude/1", **data}, ensure_ascii=False),
                 encoding="utf-8")
    return p


def _pages(out: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(out.rglob("*.html"))
                     if p.name not in ("index.html", "contents.html"))


def test_f62_exclude_cards_sections_appendix_letters(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요", s1="개요 본문 유지.")
    _card(cards, "1.2", "제외될 카드", s1="카드 통째 제외 문구.")
    _card(cards, "2.1", "부분", s1="남는 절 문구.", sec2="빠질 절 문구.")
    _card(cards, "H-1", "구현 사양", s1="별첨 H 문구.")
    _card(cards, "A-1", "다른 별첨", s1="별첨 A 문구.")
    cfg = load_exclude_config(_cfg(
        tmp_path, cards=["1.2"], sections={"2.1": ["sec2"]},
        appendix_letters_excluded=["H"]))
    assert isinstance(cfg, ExcludeConfig)

    stats = WebbookExporter().export(cards, tmp_path / "out", variant="general",
                                     exclude_config=cfg)
    text = _pages(tmp_path / "out")
    assert "개요 본문 유지" in text and "남는 절 문구" in text and "별첨 A 문구" in text
    assert "카드 통째 제외 문구" not in text
    assert "빠질 절 문구" not in text
    assert "별첨 H 문구" not in text
    rep = stats["variant"]
    ids = {e["card_id"] for e in rep["excluded_cards"]}
    assert ids == {"1.2", "H-1"}  # 조용한 제외 금지 — 이유와 함께 보고
    assert all(e["reason"] for e in rep["excluded_cards"])
    assert rep["excluded_sections"] == [{"card_id": "2.1", "section": "sec2"}]
    assert not rep["warnings"]


def test_f62_full_variant_ignores_config_with_warning(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요")
    _card(cards, "1.2", "둘째")
    cfg = load_exclude_config(_cfg(tmp_path, cards=["1.2"]))
    stats = WebbookExporter().export(cards, tmp_path / "out", variant="full", exclude_config=cfg)
    assert stats["pages"] == 2
    assert stats["variant"]["warnings"]  # 무시했다는 사실을 알림


def test_f62_text_patches_applied_and_reported(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요", s1="SW 구현은 Foo 모듈 v12 를 쓴다.")
    _card(cards, "1.2", "둘째", s1="Foo 모듈은 여기서도 나온다.")
    cfg = load_exclude_config(_cfg(tmp_path, text_patches=[
        {"find": "Foo 모듈", "replace": "해당 모듈", "scope": "1.1"},
        {"find": r"v\d+", "replace": "", "regex": True},
        {"find": "없는문구", "replace": "x"},
    ]))
    stats = WebbookExporter().export(cards, tmp_path / "out", variant="general",
                                     exclude_config=cfg)
    text = _pages(tmp_path / "out")
    assert "해당 모듈" in text           # scope 1.1만
    assert "Foo 모듈은 여기서도" in text  # scope 밖 1.2 유지
    assert "v12" not in text             # 정규식 전역
    rep = stats["variant"]["patches"]
    assert [p["count"] for p in rep] == [1, 1, 0]
    assert any("없는문구" in w for w in stats["variant"]["warnings"])  # 0건 패치도 알림


def test_f62_apply_variant_does_not_mutate_input():
    cards = [{"card_id": "1.1", "sections": {"a": {"body": "AAA"}, "b": {"body": "BBB"}}}]
    cfg = ExcludeConfig(sections={"1.1": ["b"]}, text_patches=[{"find": "AAA", "replace": "Z"}])
    out, report = apply_variant(cards, cfg)
    assert cards[0]["sections"]["b"] and cards[0]["sections"]["a"]["body"] == "AAA"
    assert list(out[0]["sections"]) == ["a"] and out[0]["sections"]["a"]["body"] == "Z"
    assert report.excluded_sections


def test_f62_general_without_rules_warns(tmp_path, monkeypatch, capsys):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요")
    stats = WebbookExporter().export(cards, tmp_path / "out", variant="general")
    warns = stats["variant"]["warnings"]
    assert warns and "제외" in warns[0]
    # CLI도 stderr로 알린다 (무음 회귀 방지)
    from scripts import render
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                      "-o", str(tmp_path / "cli"), "--variant", "general"])
    render.main()
    assert "경고" in capsys.readouterr().err


def test_f62_cli_exclude_config_reports(tmp_path, monkeypatch, capsys):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요")
    _card(cards, "1.2", "둘째 제외")
    cfgp = _cfg(tmp_path, cards=["1.2"])
    from scripts import render
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                      "-o", str(tmp_path / "cli"), "--variant", "general",
                                      "--exclude-config", str(cfgp)])
    assert render.main() == 0
    cap = capsys.readouterr()
    assert "1.2" in cap.out and "제외" in cap.out  # 무엇을 뺐는지 보고


def test_f62_bad_schema_rejected(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"schema": "other/9", "cards": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_exclude_config(p)
    p.write_text(json.dumps({"cards": ["1.1"], "text_patches": [{"replace": "a"}]}),
                 encoding="utf-8")
    with pytest.raises(ValueError):  # find 없는 패치
        load_exclude_config(p)


def test_f62_chapter_labels_from_routing_config(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "첫 카드")
    _card(cards, "2.1", "둘째 카드")
    routing = {"parts": [{"key": "body", "pattern": r"^\d+(?:\.\d+)*$", "dir": "Part-본문",
                          "label": "본문"}],
               "chapters": {"1": "제1장 기초", "2": "제2장 응용"}}
    WebbookExporter(routing).export(cards, tmp_path / "out")
    side = (tmp_path / "out" / "contents.html").read_text(encoding="utf-8")
    assert "제1장 기초" in side and "제2장 응용" in side
    assert side.index("제1장 기초") < side.index("첫 카드") < side.index("제2장 응용")
    book = build_ir_from_cards(cards, tmp_path / "ir", routing_config=routing)
    assert book.front_matter["chapter_labels"] == {"1": "제1장 기초", "2": "제2장 응용"}
    # 설정 없으면 book.json 구조 불변
    book2 = build_ir_from_cards(cards, tmp_path / "ir2")
    assert "chapter_labels" not in book2.front_matter


def test_variant_badge_color_from_token(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요")
    cfg = load_exclude_config(_cfg(tmp_path, cards=[], badge={
        "label": "일반용", "color_token": "color.theme.accent"}))
    exp = WebbookExporter()
    exp.export(cards, tmp_path / "out", variant="general", exclude_config=cfg)
    cover = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert "일반용" in cover
    from techdoc_core.design.tokens import load_tokens
    accent = load_tokens(theme="light").css("color.theme.accent")
    assert f"background:{accent}" in cover
    bad = load_exclude_config(_cfg(tmp_path, cards=[], badge={
        "label": "x", "color_token": "color.없음"}))
    with pytest.raises(ValueError, match=r"color\.없음"):
        exp.export(cards, tmp_path / "out2", variant="general", exclude_config=bad)


@pytest.mark.parametrize("bad", [
    {"cards": "1.2"},
    {"cards": [1, 2]},
    {"appendix_letters_excluded": "H"},
    {"sections": ["a"]},
    {"sections": {"1.1": "sec2"}},
    {"badge": "일반용"},
    {"badge": {"label": 3}},
    {"text_patches": "x"},
    {"text_patches": [{"find": 3}]},
    {"text_patches": [{"find": "a", "replace": 5}]},
])
def test_f62_load_rejects_wrong_types(tmp_path, bad):
    with pytest.raises(ValueError, match=r"general_exclude.json"):
        load_exclude_config(_cfg(tmp_path, **bad))


def test_f62_regex_replace_validated_at_load(tmp_path):
    with pytest.raises(ValueError, match="정규식"):
        load_exclude_config(_cfg(tmp_path, text_patches=[
            {"find": "(a)", "replace": r"\2", "regex": True}]))


def test_f62_patch_skips_figure_path_and_mermaid(tmp_path):
    card = {"card_id": "1.1", "title": "개요 foo",
            "sections": {"s1": {"body": "foo 본문"}},
            "figures": [{"path": "figs/foo.png", "caption": "foo 그림"}],
            "diagrams": [{"mermaid": "graph TD; foo-->B", "caption": "foo 도표"}]}
    cfg = ExcludeConfig(text_patches=[{"find": "foo", "replace": "BAR"}])
    out, _ = apply_variant([card], cfg)
    c = out[0]
    assert c["figures"][0]["path"] == "figs/foo.png"
    assert c["diagrams"][0]["mermaid"] == "graph TD; foo-->B"
    assert c["figures"][0]["caption"] == "BAR 그림" and c["sections"]["s1"]["body"] == "BAR 본문"


@pytest.mark.parametrize("extra", [["--tree"], ["--ir"], []])
def test_f62_exclude_config_rejected_outside_webbook_cards(tmp_path, monkeypatch, extra):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "개요")
    from scripts import render
    monkeypatch.setattr(sys, "argv", ["render", "--cards-dir", str(cards), "-o", str(tmp_path / "o"),
                                      "--exclude-config", str(_cfg(tmp_path, cards=[])), *extra])
    with pytest.raises(SystemExit) as e:
        render.main()
    assert e.value.code == 2
