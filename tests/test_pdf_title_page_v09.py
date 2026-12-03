"""책 PDF 표제지 (검증 V-09) — 표지 설계(`--cover`)·명령줄·기획 승인 기록의 부제·기관·해·판을 싣는다.

값은 입력에서만 온다 — 없는 칸은 비운다(가짜 해·「None」·빈 괄호 금지). 합성 입력만 쓴다(원고 글 없음).
브라우저가 필요한 시험은 없으면 사유를 밝히고 건너뛴다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import pytest

from techdoc_core.design.tokens import load_tokens
from techdoc_core.render.docmeta import resolve_doc_meta
from techdoc_core.renderers import pdf_book as pb
from techdoc_core.renderers.pdf_book import TitlePage, Unit, assemble_html, title_page_info

_COVER = {"title": "합성 관측 체계 안내", "subtitle": "현장 값을 판단으로 잇는 방법",
          "institutions": ["가상연구소"], "date": "2026", "edition": "1판"}


@pytest.fixture(autouse=True)
def _no_sde(monkeypatch):
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)


def _html(tp: TitlePage | None, *, title: str = "합성 관측 체계 안내", subtitle: str = "") -> str:
    units = [Unit("u-title", "title", title, False, True), Unit("u-toc", "toc", "차례", False, True)]
    return assemble_html(units, {}, tokens=load_tokens(theme="light"), title=title, ir_parts=[],
                         blanks=[], numbers=None, math=False, subtitle=subtitle, title_page=tp)


def _title_block(html: str) -> str:
    m = re.search(r'<div class="title-page">(.*?)<nav class="td-dests"', html, re.S)
    assert m, "표제지 블록이 없다"
    return m.group(1)


def _visible(block: str) -> str:
    return re.sub(r"<[^>]+>", "\n", block)


def test_v09_title_page_has_cover_fields(tmp_path):
    meta = resolve_doc_meta(cover=_COVER, doc_dir=tmp_path)
    tp = title_page_info(_COVER, meta, title=_COVER["title"])
    assert tp.subtitle == _COVER["subtitle"] and tp.institutions == ["가상연구소"]
    assert tp.year == "2026" and "1판" in tp.edition
    block = _title_block(_html(tp))
    order = [block.index(v) for v in (_COVER["title"], _COVER["subtitle"], "가상연구소", "2026", "1판")]
    assert order == sorted(order), f"순서가 제목→부제→기관→해·판이 아니다: {order}"


def test_v09_missing_fields_left_empty(tmp_path):
    """표지 설계 없음·기획 승인 기록 없음 → 제목(과 원본 표시)만. 「None」·빈 괄호·가짜 해 없음."""
    meta = resolve_doc_meta(cover={}, doc_dir=tmp_path)
    tp = title_page_info({}, meta, title="합성 제목")
    assert (tp.subtitle, tp.institutions, tp.year, tp.version) == ("", [], "", "")
    block = _title_block(_html(tp, title="합성 제목"))
    text = [s.strip() for s in _visible(block).split("\n") if s.strip()]
    assert text == ["합성 제목", "원본"]
    for bad in ("None", "()", "[]", "·  ·"):
        assert bad not in block
    assert not re.search(r"\b(19|20)\d\d\b", block)
    for cls in ("tp-sub", "tp-inst", "tp-year", "tp-version"):
        assert cls not in block


def test_v09_year_from_plan_approval(tmp_path):
    """표지에 날짜가 없으면 기획 승인 기록의 해(입력에 있는 유일한 날짜)."""
    (tmp_path / "plan").mkdir()
    (tmp_path / "plan" / "approval.json").write_text(json.dumps({"at": "2025-03-04T09:00:00+09:00"}),
                                                     encoding="utf-8")
    meta = resolve_doc_meta(cover={}, doc_dir=tmp_path)
    assert title_page_info({}, meta, title="t").year == "2025"


def test_v09_sde_is_not_a_publication_year(tmp_path, monkeypatch):
    """`SOURCE_DATE_EPOCH`는 빌드 재현 값이지 발행 해가 아니다 — 표제지 해로 쓰지 않는다."""
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    meta = resolve_doc_meta(cover={}, doc_dir=tmp_path)
    assert title_page_info({}, meta, title="t").year == ""


def test_v09_release_marks_edition():
    tp = title_page_info({"edition": "1판"}, None, title="t", release=True)
    assert "배포본" in tp.edition and "원본" not in tp.edition
    assert "배포본" in _title_block(_html(tp, title="t"))
    assert "원본" in title_page_info({}, None, title="t").edition


def test_v09_subtitle_argument_is_fallback():
    """부제는 표지 설계 값, 없으면 인자(명령줄 --subtitle)."""
    assert title_page_info({}, None, title="t", subtitle="인자 부제").subtitle == "인자 부제"
    assert title_page_info({"subtitle": "설계 부제"}, None, title="t",
                           subtitle="인자 부제").subtitle == "설계 부제"


def test_v09_old_subtitle_path_unchanged():
    """title_page가 없으면 옛 표제지(제목 + 부제 한 줄) 그대로."""
    block = _title_block(_html(None, subtitle="옛 부제"))
    assert '<div class="tp-title">합성 관측 체계 안내</div><div class="tp-sub">옛 부제</div>' in block


def test_v09_title_page_css_uses_tokens_only():
    """표제지 꼴은 토큰 변수만(색·길이 리터럴 없음 — check_design_literals와 같은 뜻)."""
    css = (pb.ASSETS_DIR / "print.css").read_text(encoding="utf-8")
    rules = re.findall(r"\.title-page[^{]*\{[^}]*\}", css)
    assert any(".tp-inst" in r for r in rules) and any(".tp-meta" in r for r in rules)
    for r in rules:
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|pt|mm|cm)\b", r), r


def test_v09_render_title_page_merges_cover_and_cli(tmp_path):
    """render: 표지 설계 파일 위에 명령줄 값(--subtitle·--institutions·--edition·--doc-version)을
    웹북 표지와 같은 규칙(명령줄이 앞섬)으로 얹어 표제지를 만든다."""
    from scripts import render

    cover = tmp_path / "cover.json"
    cover.write_text(json.dumps({**_COVER, "version": "v0.9"}, ensure_ascii=False), encoding="utf-8")
    args = argparse.Namespace(cover=str(cover), subtitle="", institutions="가상기관 둘",
                              edition="", doc_version="v1.0", release=False)
    meta = resolve_doc_meta(cover=_COVER, doc_dir=tmp_path)
    tp = render._title_page(args, meta, title="합성 관측 체계 안내")
    assert tp.subtitle == _COVER["subtitle"]
    assert tp.institutions == ["가상기관 둘"]
    assert tp.year == "2026" and tp.version == "v1.0"
    assert "1판" in tp.edition and "원본" in tp.edition
    none = render._title_page(argparse.Namespace(cover="", subtitle="", institutions="", edition="",
                                                 doc_version="", release=True),
                              resolve_doc_meta(cover={}, doc_dir=tmp_path), title="t")
    assert (none.subtitle, none.institutions, none.year) == ("", [], "")
    assert none.edition == "배포본"


# ── 실제 PDF (브라우저 필요) ────────────────────────────────────────
def _require_browser() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright 미설치 — 실측 시험 건너뜀")
    try:
        with sync_playwright() as p:
            p.chromium.launch().close()
    except Exception as e:
        pytest.skip(f"chromium을 띄우지 못함 — {e}")


def _pdf(tmp: Path, name: str, tp: TitlePage) -> Path:
    pytest.importorskip("pypdf", reason="pypdf 미설치 — pip install techdoc-plugin[pdf]")
    from techdoc_core.render.ir import IRBook, IRChapter, IRPart
    from techdoc_core.renderers.pdf_book import (
        PdfBookExporter,
        PdfUnavailableError,
        load_pdf_profile,
    )

    _require_browser()
    wb = tmp / "wb"
    (wb / "P").mkdir(parents=True, exist_ok=True)
    (wb / "P" / "a.html").write_text('<main class="article" id="main">\n<h1>장</h1><p>합성 본문 한 줄.</p>\n'
                                     "</main>", encoding="utf-8")
    book = IRBook(tp.title, [IRPart("P", "부", [IRChapter("1", "장", "md/1.md")])],
                  [], {}, [], "sha256:" + "09" * 32)
    out = tmp / name / "o.pdf"
    try:
        PdfBookExporter(load_tokens(theme="light"), load_pdf_profile("tech_report")).export(
            wb, book, out, page_urls=["P/a.html"], title_page=tp)
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    return out


def test_v09_pdf_page1_text(tmp_path):
    from pypdf import PdfReader

    meta = resolve_doc_meta(cover=_COVER, doc_dir=tmp_path)
    tp = title_page_info(_COVER, meta, title=_COVER["title"])
    a = _pdf(tmp_path, "a", tp)
    reader = PdfReader(a)
    first = next(i for i, p in enumerate(reader.pages) if "가상연구소" in (p.extract_text() or ""))
    page = re.sub(r"\s+", "", reader.pages[first].extract_text() or "")
    assert first == 0, f"표제지가 1쪽이 아니다({first + 1}쪽)"
    for v in ("가상연구소", "2026", "1판", re.sub(r"\s+", "", _COVER["subtitle"])):
        assert v in page
    b = _pdf(tmp_path, "b", tp)
    assert hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest()
