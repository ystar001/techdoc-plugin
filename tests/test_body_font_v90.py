"""동봉 본문 글꼴 Pretendard (검증 V-90·V-20).

본문 글꼴이 시스템에 없는 PC에서도 책 PDF 본문이 내장 Pretendard(Type3 아님)로 찍히고, 웹북이 같은
글꼴 파일을 싣는지 본다. 합성 입력만 쓴다(원고 글 없음). 브라우저가 필요한 시험은 없으면 건너뛴다.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from techdoc_core.design.fonts import (
    FAMILY,
    FONT_DIR,
    LICENSE_FILE,
    BundledFont,
    body_font_face_css,
    bundled_body_fonts,
)
from techdoc_core.design.tokens import load_tokens
from techdoc_core.renderers import pdf_book as pb

MANIFEST = FONT_DIR.parent / "MANIFEST.sha256"


def _manifest() -> dict[str, str]:
    out = {}
    for ln in MANIFEST.read_text(encoding="utf-8").splitlines():
        parts = ln.strip().split(None, 1)
        if len(parts) == 2:
            out[parts[1].strip()] = parts[0].lower()
    return out


def test_v90_bundled_fonts_present_and_hashed():
    """V-90 — 동봉 파일마다 MANIFEST.sha256 값과 같고, 공식 LICENSE(저작권·예약 글꼴 이름·OFL)가 있다."""
    fonts = bundled_body_fonts()
    assert fonts and all(isinstance(f, BundledFont) and f.family == FAMILY for f in fonts)
    assert [f.weight for f in fonts] == sorted({f.weight for f in fonts})
    assert {400, 700} <= {f.weight for f in fonts}   # 본문·굵은 글은 반드시
    listed = _manifest()
    for f in fonts:
        assert f.path.suffix == ".woff2"
        rel = f"{FONT_DIR.name}/{f.path.name}"
        assert listed.get(rel) == hashlib.sha256(f.path.read_bytes()).hexdigest(), rel
    lic = FONT_DIR / LICENSE_FILE
    assert lic.is_file() and f"{FONT_DIR.name}/{LICENSE_FILE}" in listed
    text = lic.read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE Version 1.1" in text and "Copyright" in text
    assert "Reserved Font Name Pretendard" in text   # 공식 원문 그대로(재구성본 아님)


def test_v90_bundled_fonts_static_not_variable():
    """V-90 — 가변 글꼴이 아니라 정적 굵기 파일이고, 파일 안 굵기 = 면 굵기."""
    ttlib = pytest.importorskip("fontTools.ttLib")
    pytest.importorskip("brotli")
    for f in bundled_body_fonts():
        font = ttlib.TTFont(f.path, lazy=True)
        assert "fvar" not in font, f.path
        assert font["OS/2"].usWeightClass == f.weight
        assert font["name"].getDebugName(16) in (FAMILY, None) or \
            font["name"].getDebugName(1).startswith(FAMILY)


def test_v90_print_css_uses_url_only():
    """V-90 — 인쇄 면은 url()만(시스템 글꼴을 먼저 찾지 않음), 굵기마다 @font-face 하나."""
    prefix = FONT_DIR.as_uri() + "/"
    css = body_font_face_css("print", prefix)
    assert "local(" not in css
    faces = re.findall(r"@font-face\{[^}]*\}", css)
    weights = [int(m) for m in re.findall(r"font-weight:(\d+)", css)]
    assert len(faces) == len(bundled_body_fonts()) == len(weights) == len(set(weights))
    for f in bundled_body_fonts():
        assert f'url("{prefix}{f.path.name}")' in css
    assert all(f'font-family:"{FAMILY}"' in face for face in faces)


def test_v90_web_css_local_then_url():
    """V-90 — 웹 면은 local()(설치돼 있으면 그것) 뒤 url()."""
    css = body_font_face_css("web", "vendor/pretendard/")
    for face in re.findall(r"@font-face\{[^}]*\}", css):
        assert face.index("local(") < face.index('url("vendor/pretendard/')


def test_v90_other_family_gets_no_faces():
    """토큰 첫 글꼴이 동봉 가족과 다르면 면을 걸지 않는다(다른 글꼴을 고른 프로젝트)."""
    assert body_font_face_css("print", "x/", family="Noto Sans KR") == ""
    assert body_font_face_css("print", "x/", family=FAMILY) != ""


def test_v90_print_book_css_has_bundled_faces():
    """V-90 — 책 PDF 인쇄 CSS에 동봉 면(절대 file: URI)이 실리고, 가족 이름은 토큰 font.body 첫 이름."""
    t = load_tokens()
    css = pb.body_font_css(t)
    assert t.get("font.body")[0] == FAMILY
    assert FONT_DIR.as_uri() in css and "local(" not in css


# ── 실측 ─────────────────────────────────────────────────────────
def _font_names(pdf: Path) -> list[tuple[str, str, bool]]:
    """PDF 글꼴 → [(BaseFont, Subtype, 글꼴 파일 내장 여부)] (하위 CID 글꼴까지)."""
    from pypdf import PdfReader

    seen: set = set()
    rows = []
    for page in PdfReader(pdf).pages:
        for fo in pb._fonts(page.get("/Resources"), seen):
            sub = str(fo.get("/Subtype"))
            kids = [k.get_object() for k in (fo.get("/DescendantFonts") or [])] or [fo]
            for k in kids:
                fd = k.get("/FontDescriptor")
                fd = fd.get_object() if fd is not None else {}
                embedded = any(x in fd for x in ("/FontFile", "/FontFile2", "/FontFile3"))
                rows.append((str(k.get("/BaseFont") or fo.get("/BaseFont")), sub, embedded))
    return rows


def test_v90_pdf_body_embedded_not_type3(tmp_path):
    """V-90 — 한글 본문 3문단 + 굵은 글 + ㎡를 책 PDF로 찍으면 Type3 0, 본문 글꼴은 내장 Pretendard."""
    pytest.importorskip("pypdf")
    from tests.test_pdf_book_f2 import _PARA, _export

    body = (f"<p>{_PARA}</p>\n<p>{_PARA} 면적은 3,300㎡이다.</p>\n"
            f"<p>{_PARA}<strong>굵은 글로 강조한 문장이다.</strong></p>")
    out, rep = _export(tmp_path, body)
    rows = _font_names(out)
    assert not [r for r in rows if r[1] == "/Type3"], rows
    assert rep.type3_fonts == 0
    pre = [r for r in rows if FAMILY in r[0]]
    assert pre and all(emb for _n, _s, emb in pre), rows
    assert any("Bold" in n for n, _s, _e in pre), rows   # 굵은 글은 굵은 면(흉내 굵기 아님)


def test_v90_pdf_uses_bundled_url_not_system(tmp_path):
    """V-90 — 동봉 면의 url()만으로 찍힌다: 시스템에 있을 수 없는 별칭 가족에 동봉 url()을 걸고 본문을 그
    별칭으로만 찍으면 PDF에 Pretendard(보통·굵은 면)가 내장 Type0으로 들어간다. 동봉 파일·경로가 깨지면
    대체 글꼴(serif)이 나와 실패한다 — 시스템에 Pretendard가 깔린 PC에서도 url() 경로를 증명한다."""
    pytest.importorskip("pypdf")
    from tests.test_pdf_book_f2 import _require_browser

    _require_browser()
    from playwright.sync_api import sync_playwright

    alias = "TdBundledProbeZz"
    css = body_font_face_css("print", FONT_DIR.as_uri() + "/").replace(f'"{FAMILY}"', f'"{alias}"')
    assert css.count(alias) == len(bundled_body_fonts()) and "local(" not in css
    html = tmp_path / "probe.html"
    html.write_text(f'<!doctype html><meta charset="utf-8"><style>{css}'
                    f'body{{font-family:"{alias}",serif}}</style>'
                    "<p>관측 체계는 현장의 값을 모아 판단으로 넘긴다.</p><p><b>굵은 글로 강조한다.</b></p>",
                    encoding="utf-8")
    pdf = tmp_path / "probe.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready.then(() => true)")
        page.pdf(path=str(pdf))
        browser.close()
    rows = _font_names(pdf)
    pre = [r for r in rows if FAMILY in r[0]]
    assert pre and all(s == "/Type0" and emb for _n, s, emb in pre), rows
    assert any("Bold" in n for n, _s, _e in pre) and any("Regular" in n for n, _s, _e in pre), rows
    assert not [r for r in rows if FAMILY not in r[0]], rows   # 대체 글꼴로 빠진 글자 없음


def test_v90_webbook_copies_font_assets(tmp_path):
    """V-90 — 웹북 출력 assets/에 woff2·OFL이 있고 CSS가 상대 경로로 가리킨다. 다시 렌더해도 같은 바이트."""
    from techdoc_core.renderers.webbook import WebbookExporter

    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "1.1_card.json").write_text(json.dumps(
        {"card_id": "1.1", "title": "글꼴", "sections": {"s1": {"title": "개요", "body": "본문."}}},
        ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    fdir = out / "assets" / "vendor" / FONT_DIR.name
    css = (out / "assets" / "webbook.css").read_text(encoding="utf-8")
    for f in bundled_body_fonts():
        copied = fdir / f.path.name
        assert copied.read_bytes() == f.path.read_bytes()
        assert f'url("vendor/{FONT_DIR.name}/{f.path.name}")' in css
    assert (fdir / LICENSE_FILE).is_file()
    assert "file:" not in css
    first = {p: p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
    WebbookExporter().export(cards, out)
    assert {p: p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()} == first
