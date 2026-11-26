"""PPTX 덱 생성기 이식 (v1.12-h2, 결정 E23-1).

- 호환 지문: 공개 fixture(합성 중립 내용)를 플러그인 생성기로 빌드한 지문 = 원본 생성기로 만든 골든
  (`fixtures/deck_compat/golden_fingerprint.json`, 비공개 `regression/deck_fingerprint_golden.py`가 만든다).
- 용량 상한은 경고만(내용을 자르거나 상한 때문에 글자를 줄이지 않음), 노트·숨김·어절 줄바꿈·편집 가능한 도판,
  결정성(같은 입력 → 같은 바이트), 글꼴 없음은 큰 소리로 실패, `[deck]` 선택 의존성 없음 안내.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

PLUGIN = Path(__file__).resolve().parents[1]
FIX = PLUGIN / "tests" / "fixtures" / "deck_compat"
GOLDEN = FIX / "golden_fingerprint.json"
DATE = "2026-01-15"


def _placeholders(d: Path) -> None:
    """SVG 대체 PNG — viewBox 크기의 투명 PNG를 SVG보다 새것으로 둔다(playwright 렌더를 타지 않게)."""
    import os

    from PIL import Image

    for svg in sorted(d.glob("fig_*.svg")):
        m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text(encoding="utf-8"))
        png = svg.with_suffix(".png")
        Image.new("RGBA", (int(float(m.group(1))), int(float(m.group(2)))), (0, 0, 0, 0)).save(png)
        st = svg.stat()
        os.utime(png, (st.st_atime + 10, st.st_mtime + 10))


def _fixture(tmp: Path, *, editable: bool = False) -> Path:
    for f in sorted(FIX.iterdir()):
        if f.suffix in (".yaml", ".svg"):
            shutil.copy2(f, tmp / f.name)
    _placeholders(tmp)
    if editable:
        from techdoc_core.deck.measure import resolve_fonts
        from techdoc_core.deck.shapes import svg_to_shapes
        from techdoc_core.deck.spec import load_legacy_theme

        fonts = resolve_fonts(load_legacy_theme(tmp / "theme_fixture.yaml"))
        for svg in sorted(tmp.glob("fig_*.svg")):
            svg_to_shapes(svg, fonts)
        cfg = tmp / "deck.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("editable: false", "editable: true"),
                       encoding="utf-8")
    return tmp / "deck.yaml"


def _build(cfg: Path, out: Path, *, word_wrap: bool | None = None, specs=None):
    pytest.importorskip("pptx")
    from scripts.deck_build import load_deck
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    config, ir, tokens = load_deck(cfg, specs, word_wrap=word_wrap)
    try:
        builder = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE)
    except FontMissingError as e:  # 덱 글꼴이 없는 기계 — 지문·넘침 예측을 잴 수 없다
        pytest.skip(f"덱 글꼴 없음: {e}")
    return ir, builder.build(ir, out)


def _first_diff(a, b, path="") -> str:
    if type(a) is not type(b):
        return f"{path}: {a!r} != {b!r}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                return _first_diff(a.get(k), b.get(k), f"{path}.{k}")
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: 길이 {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if x != y:
                return _first_diff(x, y, f"{path}[{i}]")
    return f"{path}: {a!r} != {b!r}"


# ── 호환 지문 ──

@pytest.mark.parametrize("variant", ["wrap", "nowrap", "editable"])
def test_deck_compat_fingerprint(tmp_path, variant):
    """플러그인 빌드 지문 = 원본 생성기로 만든 골든 지문 (같은 설계 YAML·같은 테마)."""
    pytest.importorskip("pptx")
    from techdoc_core.deck.pptx_builder import deck_fingerprint

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["date"] == DATE
    cfg = _fixture(tmp_path, editable=variant == "editable")
    _ir, rep = _build(cfg, tmp_path / "out.pptx", word_wrap=False if variant == "nowrap" else None)
    got = json.loads(json.dumps(deck_fingerprint(rep.out), ensure_ascii=False))
    want = golden["variants"][variant]
    assert got["count"] == want["count"] == 20
    assert got == want, _first_diff(got, want)


def test_pptx_all_types_build_no_warnings(tmp_path, capsys):
    from techdoc_core.deck.spec import SLIDE_TYPES

    cfg = _fixture(tmp_path)
    ir, rep = _build(cfg, tmp_path / "out.pptx")
    assert {s["type"] for s in ir.slides} == set(SLIDE_TYPES)  # 유형 14종을 다 쓴다
    assert rep.slides == 20
    assert rep.warnings == []
    # CLI(원본과 같은 인자)도 같은 덱을 만든다
    from scripts.deck_build import main

    assert main(["--config", str(cfg), "--out", str(tmp_path / "cli.pptx"), "--date", DATE]) == 0
    assert "(20장)" in capsys.readouterr().out
    assert hashlib.sha256((tmp_path / "cli.pptx").read_bytes()).digest() == \
        hashlib.sha256(rep.out.read_bytes()).digest()


def _one_slide(tmp: Path, slide: dict, **top) -> Path:
    cfg = _fixture(tmp)
    (tmp / "spec_one.yaml").write_text(
        yaml.safe_dump({**top, "slides": [slide]}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return cfg


def test_pptx_capacity_warning_on_long_headline(tmp_path):
    """41자 헤드라인 → capacity 경고. 글은 그대로 다 싣고, 글자는 토큰의 두 단계(22·20pt) 밖으로 줄이지 않는다."""
    from pptx import Presentation

    from techdoc_core.deck.spec import load_legacy_theme

    hl = "가상 정원 열두 곳은 세 해 안에 주민 모임이 모두 직접 맡아 운영한다"
    hl = (hl + "가나다라마바사아자차카타파하")[:41]
    assert len(hl) == 41
    cfg = _one_slide(tmp_path, {"id": "x-01", "type": "T1", "crumb": "시험", "headline": hl,
                                "bullets": ["짧은 글머리"]})
    _ir, rep = _build(cfg, tmp_path / "o.pptx", specs=[tmp_path / "spec_one.yaml"])
    cap = [w for w in rep.warnings if w["kind"] == "capacity"]
    assert cap and cap[0]["slide_id"] == "x-01" and "헤드라인 41자" in cap[0]["msg"]
    shapes = [sh for sh in Presentation(str(rep.out)).slides[0].shapes
              if sh.has_text_frame and sh.text_frame.text.replace("\v", "").replace(" ", "")
              == hl.replace(" ", "")]
    assert shapes, "헤드라인 글이 잘리지 않고 그대로 있어야 한다"
    tok = load_legacy_theme(tmp_path / "theme_fixture.yaml")
    sizes = {r.font.size.pt for p in shapes[0].text_frame.paragraphs for r in p.runs}
    assert sizes and min(sizes) >= tok.pt("deck.size.headline_tight")


def test_pptx_notes_and_hidden(tmp_path):
    from pptx import Presentation

    cfg = _fixture(tmp_path)
    _ir, rep = _build(cfg, tmp_path / "out.pptx")
    prs = Presentation(str(rep.out))
    slides = list(prs.slides)
    notes = slides[17].notes_slide.notes_text_frame.text
    assert notes == "발표자 메모 첫 줄 — 굵게 표식은 노트에서 지운다\n발표자 메모 둘째 줄"
    assert slides[19]._element.get("show") == "0"
    assert slides[19].notes_slide.notes_text_frame.text == "숨긴 장의 발표자 메모"
    assert [i for i, s in enumerate(slides) if s._element.get("show") == "0"] == [19]
    # 목차 자리표시 §P부록§ → 표식(mark) 장 번호
    toc = " ".join(sh.text_frame.text for sh in slides[1].shapes if sh.has_text_frame)
    assert "§P" not in toc and "20" in toc


def test_pptx_word_wrap_eojeol(tmp_path):
    """어절 줄바꿈 켜면 어절 사이에만 줄바꿈을 넣는다(단어 가운데를 끊지 않음). 끄면 넣지 않는다."""
    from pptx import Presentation

    bullet = ("가상 정원의 물 관리는 지붕 빗물을 모아 구역마다 나누어 주고 주마다 사용량을 적어 "
              "다음 계절 계획에 쓰는 세 단계로 이루어진다")
    slide = {"id": "w-01", "type": "T1", "crumb": "시험", "headline": "어절 줄바꿈 시험",
             "bullets": [bullet]}
    texts = {}
    for on in (True, False):
        d = tmp_path / ("on" if on else "off")
        d.mkdir()
        cfg = _one_slide(d, slide)
        _ir, rep = _build(cfg, d / "o.pptx", word_wrap=on, specs=[d / "spec_one.yaml"])
        texts[on] = next(sh.text_frame.text for sh in Presentation(str(rep.out)).slides[0].shapes
                         if sh.has_text_frame and "지붕 빗물" in sh.text_frame.text)
    on_text = texts[True].split("\t", 1)[1]
    assert "\v" in on_text
    assert on_text.replace("\v", " ") == bullet  # 줄바꿈 자리는 원래 띄어쓰기 자리
    for k, ch in enumerate(on_text):
        if ch == "\v":
            assert on_text[k - 1] != " " and on_text[k + 1] != " "
    assert "\v" not in texts[False]


def test_pptx_editable_shapes(tmp_path):
    """editable + `<이름>.shapes.json` → 그림 대신 도형 그룹(글자 상자는 고칠 수 있는 글)."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    cfg = _fixture(tmp_path, editable=True)
    data = json.loads((tmp_path / "fig_flow.shapes.json").read_text(encoding="utf-8"))
    assert {o["op"] for o in data["ops"]} >= {"rect", "text", "line", "poly", "ellipse", "path"}
    _ir, rep = _build(cfg, tmp_path / "out.pptx")
    slide = list(Presentation(str(rep.out)).slides)[18]
    groups = [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.GROUP]
    assert len(groups) == 1
    assert not [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    texts = [c.text_frame.text for c in groups[0].shapes if c.has_text_frame]
    assert "① 모으기" in texts
    # 같은 x·크기로 이어지는 두 줄은 글자 상자 하나(문단 둘)로 묶인다
    assert "가상 정원의 물 순환을 세 단계로 나눈다\n각 단계는 주민 모임이 맡는다" in texts
    circled = next(c for c in groups[0].shapes if c.has_text_frame and c.text_frame.text == "① 모으기")
    fonts = [r.font.name for r in circled.text_frame.paragraphs[0].runs]
    assert fonts[0] != fonts[1]  # 원문자 런만 기호 글꼴


def test_pptx_deterministic(tmp_path):
    cfg = _fixture(tmp_path)
    _ir, a = _build(cfg, tmp_path / "a.pptx")
    _ir, b = _build(cfg, tmp_path / "b.pptx")
    assert hashlib.sha256(a.out.read_bytes()).hexdigest() == hashlib.sha256(b.out.read_bytes()).hexdigest()
    with zipfile.ZipFile(a.out) as z:
        assert {i.date_time for i in z.infolist()} == {(1980, 1, 1, 0, 0, 0)}
        core = z.read("docProps/core.xml").decode("utf-8")
    assert "1980-01-01T00:00:00Z" in core and "sha256:" in core


def test_font_missing_fails_loudly():
    pytest.importorskip("pptx")
    from techdoc_core.deck.measure import FontMissingError, resolve_fonts
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder
    from techdoc_core.design.tokens import Token, Tokens, load_tokens

    base = load_tokens(media="deck")
    entries = {n: base.token(n) for n in sorted(base.names())}
    old = entries["deck.font.body"]
    entries["deck.font.body"] = Token(old.name, ["없는글꼴 Zq", "NoSuchFont Zq"], old.unit, old.cls, old.why,
                                      "project")
    tok = Tokens(entries, theme=base.theme)
    with pytest.raises(FontMissingError, match="doctor"):
        resolve_fonts(tok)
    with pytest.raises(FontMissingError, match="NoSuchFont Zq"):
        PptxDeckBuilder(tok)


def test_deck_extra_optional(tmp_path, monkeypatch, capsys):
    """[deck](python-pptx) 없음 → 덱 생성기 import·CLI가 설치 안내를 낸다. 다른 렌더 경로는 영향 없음."""
    for name in [m for m in sys.modules if m == "pptx" or m.startswith("pptx.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "pptx", None)
    for name in ("techdoc_core.deck.pptx_builder", "techdoc_core.deck.shapes"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    with pytest.raises(ImportError, match=r"techdoc-plugin\[deck\]"):
        importlib.import_module("techdoc_core.deck.pptx_builder")
    # 덱 IR·설계 파일·측정기와 다른 렌더 경로는 pptx 없이 import된다
    for mod in ("techdoc_core.deck", "techdoc_core.deck.spec", "techdoc_core.deck.ir",
                "techdoc_core.deck.measure", "techdoc_core.renderers.webbook", "scripts.render",
                "scripts.deck_build"):
        importlib.import_module(mod)
    cfg = _fixture_yaml_only(tmp_path)
    from scripts.deck_build import main

    assert main(["--config", str(cfg), "--out", str(tmp_path / "x.pptx")]) == 3
    err = capsys.readouterr().err
    assert 'pip install "techdoc-plugin[deck]"' in err
    assert not (tmp_path / "x.pptx").exists()


def _fixture_yaml_only(tmp: Path) -> Path:
    for f in sorted(FIX.glob("*.yaml")):
        shutil.copy2(f, tmp / f.name)
    return tmp / "deck.yaml"
