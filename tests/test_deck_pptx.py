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


def _fixture(tmp: Path, *, editable: bool = False, user: bool = False) -> Path:
    for f in sorted(FIX.iterdir()):
        if f.suffix in (".yaml", ".svg", ".py"):
            shutil.copy2(f, tmp / f.name)
    _placeholders(tmp)
    if user:  # 사용자 장 유형 모듈(slide_types) — 골든 변형 user와 같은 설정(v1.12-h6)
        cfg = tmp / "deck.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace(
            "specs: [spec_all_types.yaml]",
            "specs: [spec_all_types.yaml, spec_user_types.yaml]\nslide_types: [types_fixture.py]"), encoding="utf-8")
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

@pytest.mark.parametrize("variant", ["wrap", "nowrap", "editable", "user"])
def test_deck_compat_fingerprint(tmp_path, variant):
    """플러그인 빌드 지문 = 원본 생성기로 만든 골든 지문 (같은 설계 YAML·같은 테마).
    user: 사용자 장 유형 모듈(slide_types — 새 유형 BANNER·NOTE, 공식 DIV 바꿈)도 원본과 같은 장(v1.12-h6)."""
    pytest.importorskip("pptx")
    from techdoc_core.deck.pptx_builder import deck_fingerprint

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["date"] == DATE
    cfg = _fixture(tmp_path, editable=variant == "editable", user=variant == "user")
    _ir, rep = _build(cfg, tmp_path / "out.pptx", word_wrap=False if variant == "nowrap" else None)
    got = json.loads(json.dumps(deck_fingerprint(rep.out), ensure_ascii=False))
    want = golden["variants"][variant]
    assert got["count"] == want["count"] == (25 if variant == "user" else 22)
    assert got == want, _first_diff(got, want)


def test_pptx_all_types_build_no_warnings(tmp_path, capsys):
    from techdoc_core.deck.spec import SLIDE_TYPES

    cfg = _fixture(tmp_path)
    ir, rep = _build(cfg, tmp_path / "out.pptx")
    assert {s["type"] for s in ir.slides} == set(SLIDE_TYPES)  # 유형 14종을 다 쓴다
    assert rep.slides == 22
    assert rep.warnings == []
    # CLI(원본과 같은 인자)도 같은 덱을 만든다
    from scripts.deck_build import main

    assert main(["--config", str(cfg), "--out", str(tmp_path / "cli.pptx"), "--date", DATE]) == 0
    assert "(22장)" in capsys.readouterr().out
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


def test_pptx_t2_left_w_and_t8_chart_w_kept(tmp_path):
    """원본 설계 필드 T2 `left_w`(글머리 폭)·T8 `chart_w`(차트 폭)를 싣고 그대로 쓴다 — 경고 없이 (h6 호환 회귀에서 찾음)."""
    import warnings as _w

    from pptx import Presentation

    from techdoc_core.deck.spec import load_spec

    t2 = {"id": "w-01", "type": "T2", "crumb": "시험", "headline": "왼쪽 폭을 좁힌다", "left_w": 5.2,
          "bullets": ["첫째 글머리는 조금 길게 써서 폭을 본다", "둘째 글머리"],
          "visuals": [{"kind": "table", "header": ["가", "나"], "rows": [["1", "2"]]}]}
    t8 = {"id": "w-02", "type": "T8", "crumb": "시험", "headline": "차트 폭을 좁힌다", "chart_w": 5.0,
          "chart": {"kind": "column", "categories": ["가", "나"], "series": [["값", [1, 2]]]},
          "bullets": ["차트 옆 글머리"]}
    cfg = _fixture(tmp_path)
    spec = tmp_path / "spec_w.yaml"
    spec.write_text(yaml.safe_dump({"slides": [t2, t8]}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    with _w.catch_warnings(record=True) as caught:
        _w.simplefilter("always")
        loaded = load_spec(spec)
    assert not [str(c.message) for c in caught if "알 수 없는 필드" in str(c.message)]
    assert loaded[0].body["left_w"] == 5.2 and loaded[1].body["chart_w"] == 5.0
    _ir, rep = _build(cfg, tmp_path / "o.pptx", specs=[spec])
    prs = Presentation(str(rep.out))
    bullets = next(sh for sh in prs.slides[0].shapes if sh.has_text_frame and "첫째 글머리" in sh.text_frame.text)
    assert round(bullets.width / 914400, 2) == 5.2
    # T8: 차트 폭 5.0 → 옆 글머리는 x = ML + 5.0 + 0.4, 폭 = CW - 5.0 - 0.4 (원본 생성기 배치 그대로)
    side = next(sh for sh in prs.slides[1].shapes if sh.has_text_frame and "차트 옆 글머리" in sh.text_frame.text)
    assert round(side.left / 914400, 2) == round(0.8 + 5.0 + 0.4, 2)
    assert round(side.width / 914400, 2) == round(11.73 - 5.0 - 0.4, 2)


def _user_cfg(tmp: Path, module_text: str | None, name: str = "my_types.py") -> Path:
    cfg = _fixture(tmp)
    if module_text is not None:
        (tmp / name).write_text(module_text, encoding="utf-8")
    (tmp / "spec_u.yaml").write_text("slides:\n- {id: u-09, type: BANNER2, title: 가}\n", encoding="utf-8")
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        "specs: [spec_all_types.yaml]", f"specs: [spec_u.yaml]\nslide_types: [{name}]"), encoding="utf-8")
    return cfg


@pytest.mark.parametrize("module_text,needle", [
    (None, "slide_types 모듈이 없다: my_types.py"),
    ("def register(b):\n    raise RuntimeError('일부러')\n", "my_types.py register 실패 — RuntimeError: 일부러"),
    ("x = 1\n", "my_types.py에 register(B)가 없다"),
    ("raise ImportError('깨짐')\n", "my_types.py 불러오기 실패"),
])
def test_slide_types_load_failures_are_loud(tmp_path, capsys, module_text, needle):
    """사용자 장 유형 모듈 없음·register 오류는 모듈 이름과 함께 실패(조용히 건너뛰지 않음) — CLI 종료 4."""
    from scripts.deck_build import load_deck, main
    from techdoc_core.deck.legacy_api import SlideTypeError

    cfg = _user_cfg(tmp_path, module_text)
    with pytest.raises(SlideTypeError, match=re.escape(needle)):
        load_deck(cfg)
    assert main(["--config", str(cfg), "--out", str(tmp_path / "o.pptx"), "--date", DATE]) == 4
    assert needle in capsys.readouterr().err
    assert not (tmp_path / "o.pptx").exists()


def test_slide_types_draw_failure_names_slide(tmp_path, capsys):
    """사용자 유형 함수가 그리다 실패하면 장 id·모듈 이름과 함께 종료 4."""
    from scripts.deck_build import main

    mod = ("B = None\ndef BANNER2(d, sp):\n    d.new()\n    raise ValueError('그림 실패')\n"
           "def register(b):\n    global B\n    B = b\n    B.TYPES['BANNER2'] = BANNER2\n")
    cfg = _user_cfg(tmp_path, mod)
    try:
        from techdoc_core.deck.measure import resolve_fonts
        from techdoc_core.deck.spec import load_legacy_theme

        resolve_fonts(load_legacy_theme(tmp_path / "theme_fixture.yaml"))
    except Exception as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    assert main(["--config", str(cfg), "--out", str(tmp_path / "o.pptx"), "--date", DATE]) == 4
    err = capsys.readouterr().err
    assert "[u-09]" in err and "BANNER2" in err and "my_types" in err and "그림 실패" in err


def test_slide_types_refused_for_techdoc_deck(tmp_path):
    """TechDoc 덱(--doc — LLM이 쓰는 설정)은 사용자 코드 모듈을 실행하지 않는다(결정 기록)."""
    from scripts.deck_build import load_deck
    from techdoc_core.deck.spec import DeckSpecError

    cfg = _user_cfg(tmp_path, "def register(b):\n    raise SystemExit('실행되면 안 됨')\n")
    with pytest.raises(DeckSpecError, match="slide_types"):
        load_deck(cfg, allow_slide_types=False)


def test_pptx_notes_and_hidden(tmp_path):
    from pptx import Presentation

    cfg = _fixture(tmp_path)
    _ir, rep = _build(cfg, tmp_path / "out.pptx")
    prs = Presentation(str(rep.out))
    slides = list(prs.slides)
    notes = slides[17].notes_slide.notes_text_frame.text
    assert notes == "발표자 메모 첫 줄 — 굵게 표식은 노트에서 지운다\n발표자 메모 둘째 줄"
    assert slides[21]._element.get("show") == "0"  # h6: T2 left_w·T8 chart_w 장 둘이 앞에 들어감
    assert slides[21].notes_slide.notes_text_frame.text == "숨긴 장의 발표자 메모"
    assert [i for i, s in enumerate(slides) if s._element.get("show") == "0"] == [21]
    # 목차 자리표시 §P부록§ → 표식(mark) 장 번호
    toc = " ".join(sh.text_frame.text for sh in slides[1].shapes if sh.has_text_frame)
    assert "§P" not in toc and "22" in toc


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


# ── 리뷰 1차 (h2) ──

def test_pptx_shrink_warns_on_long_bullets(tmp_path):
    """칸 맞춤으로 글자를 줄이면 조용히 넘기지 않고 shrink 경고(부품·시작→끝pt)를 남긴다."""
    long = ("가상 정원의 물 관리는 지붕 빗물을 모아 구역마다 나누어 주고 주마다 사용량을 적어 다음 계절 "
            "계획에 쓰는 세 단계로 이루어지며 모임이 끝까지 맡고 해마다 결과를 주민 모두에게 알린다 끝")
    assert 100 < len(long) <= 120
    cfg = _one_slide(tmp_path, {"id": "s-01", "type": "T1", "crumb": "시험", "headline": "축소 경고 시험",
                                "takeaway": "글머리가 많으면 칸 맞춤으로 글자가 줄어든다.",
                                "bullets": [long] * 5})
    _ir, rep = _build(cfg, tmp_path / "o.pptx", specs=[tmp_path / "spec_one.yaml"])
    shrink = [w for w in rep.warnings if w["kind"] == "shrink"]
    assert shrink and shrink[0]["slide_id"] == "s-01"
    assert re.search(r"글머리.*16(\.0)?→\d+(\.\d)?pt", shrink[0]["msg"]), shrink[0]["msg"]
    assert not [w for w in rep.warnings if w["kind"] == "capacity"]


def test_pptx_below_min_warns_on_dense_table(tmp_path):
    """표가 칸 맞춤으로 deck.size.min(12pt) 아래로 내려가면 below_min 경고를 따로 남긴다."""
    cell = "가상 구역의 관리 주기와 담당 모임 이름과 비고를 한 칸에 길게 적은 시험용 글"
    assert len(cell) <= 45
    cfg = _one_slide(tmp_path, {"id": "b-01", "type": "T4", "crumb": "시험", "headline": "빽빽한 표 시험",
                                "table": {"header": ["가", "나", "다", "라", "마"],
                                          "rows": [[cell] * 5 for _ in range(8)]}})
    _ir, rep = _build(cfg, tmp_path / "o.pptx", specs=[tmp_path / "spec_one.yaml"])
    kinds = [w["kind"] for w in rep.warnings]
    assert "shrink" in kinds and "below_min" in kinds
    low = next(w for w in rep.warnings if w["kind"] == "below_min")
    assert "표" in low["msg"] and "12" in low["msg"]


def test_pptx_default_date_fixed_without_env(tmp_path, monkeypatch):
    """라이브러리는 date도 SOURCE_DATE_EPOCH도 없으면 오늘이 아닌 고정값(1980-01-01) — 두 번 빌드 바이트 같음."""
    from datetime import date

    from pptx import Presentation

    from scripts.deck_build import load_deck
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    cfg = _fixture(tmp_path)
    config, ir, tokens = load_deck(cfg)
    outs = [PptxDeckBuilder(tokens, base_dir=config.base_dir).build(ir, tmp_path / f"{n}.pptx").out
            for n in ("a", "b")]
    assert hashlib.sha256(outs[0].read_bytes()).digest() == hashlib.sha256(outs[1].read_bytes()).digest()
    cover = " ".join(sh.text_frame.text for sh in Presentation(str(outs[0])).slides[0].shapes
                     if sh.has_text_frame)
    assert "1980-01-01" in cover and date.today().isoformat() not in cover


def test_deck_build_cli_default_date_today(tmp_path, monkeypatch):
    """원본 CLI 호환 경로(scripts.deck_build)만 --date 없을 때 오늘을 쓴다."""
    from datetime import date

    from pptx import Presentation

    from scripts.deck_build import main

    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    cfg = _fixture(tmp_path)
    assert main(["--config", str(cfg), "--out", str(tmp_path / "c.pptx")]) == 0
    cover = " ".join(sh.text_frame.text for sh in Presentation(str(tmp_path / "c.pptx")).slides[0].shapes
                     if sh.has_text_frame)
    assert date.today().isoformat() in cover


def test_pptx_capacity_check_failure_warns(tmp_path):
    """IR 장이 설계 모양 검증을 못 넘어 용량 검사를 못 하면 조용히 넘기지 않고 경고한다."""
    pytest.importorskip("pptx")
    from scripts.deck_build import load_deck
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    cfg = _fixture(tmp_path)
    config, ir, tokens = load_deck(cfg)
    d = ir.to_dict()
    t2 = next(s for s in d["slides"] if s["type"] == "T2")
    t2["body"] = {**t2["body"], "zz_unknown": 5.0}  # 설계 모양에 없는 칸(h6부터 left_w는 설계 칸)
    d["slides"] = [t2]
    rep = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=DATE).build(d, tmp_path / "o.pptx")
    w = [w for w in rep.warnings if w["kind"] == "capacity"]
    assert w and "용량 검사" in w[0]["msg"] and w[0]["slide_id"] == t2["id"]


def test_font_bold_fallback_warns(monkeypatch):
    """굵은 글꼴 파일이 없어 보통 굵기로 대신 재면 경고(doctor 안내)."""
    from techdoc_core.deck import measure
    from techdoc_core.design.tokens import load_tokens

    real = measure._family_files

    def only_regular(family):
        files = real(family)
        return {k: v for k, v in files.items() if k == "regular"} if files else files

    monkeypatch.setattr(measure, "_family_files", only_regular)
    tok = load_tokens(media="deck")
    try:
        with pytest.warns(measure.FontFallbackWarning, match="doctor"):
            fs = measure.resolve_fonts(tok)
    except measure.FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    assert fs.bold == fs.regular


def _fixture_yaml_only(tmp: Path) -> Path:
    for f in sorted(FIX.glob("*.yaml")):
        shutil.copy2(f, tmp / f.name)
    return tmp / "deck.yaml"
