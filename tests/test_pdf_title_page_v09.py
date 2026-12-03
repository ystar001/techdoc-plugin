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
    assert none.edition == "원본"


def test_v09_render_print_is_always_original(tmp_path):
    """C1(리뷰): 인쇄본(작업 PDF·원본/ 사본·배포가 막힌 빌드의 원본)은 --release여도 「원본」 —
    「배포본」 표시는 배포본 사본에만(release=True로 따로 찍은 표제지)."""
    from scripts import render

    args = argparse.Namespace(cover="", subtitle="", institutions="", edition="1판", doc_version="",
                              release=True)
    meta = resolve_doc_meta(cover={}, doc_dir=tmp_path)
    assert render._title_page(args, meta, title="t").edition == "1판 · 원본"
    assert render._title_page(args, meta, title="t", release=True).edition == "1판 · 배포본"


def test_v09_cover_read_once(tmp_path, capsys):
    """Minor 5(리뷰): 표지 설계는 한 번만 읽는다 — 못 읽으면 경고 한 번, 표제지도 같은 결과."""
    from scripts import render

    bad = tmp_path / "cover.json"
    bad.write_text("{not json", encoding="utf-8")
    args = argparse.Namespace(cover=str(bad), subtitle="", institutions="가상기관", edition="",
                              doc_version="", release=False)
    first = render._doc_cover(args, warn=True)
    second = render._doc_cover(args, warn=True)
    assert first == second == {"institutions": ["가상기관"]}
    assert capsys.readouterr().err.count("표지 설계를 읽지 못해") == 1


def test_v09_release_title_swap_failure_blocks_distribution_only(tmp_path, monkeypatch):
    """「배포본」 표제지를 끼우지 못하면(표제지 쪽이 없는 PDF) 원본은 내놓고 배포본만 막는다 — 원본에
    「배포본」을 찍거나 표제지 없는 배포본을 내지 않는다."""
    pytest.importorskip("pypdf", reason="pypdf 미설치")
    from techdoc_core.renderers import pdf_release as pr
    from tests.test_pdf_release import _sample_pdf

    monkeypatch.setenv(pr.ENV, "S3cret-Owner-PW-9431")
    try:
        pr.require_crypto()
    except pr.CryptoUnavailableError as e:
        pytest.skip(f"암호 라이브러리 없음 — {e}")
    src = _sample_pdf(tmp_path / "s.pdf", pages=3)
    rs = pr.make_releases([src], tmp_path / "rel", title_pdfs={src.name: src})
    assert (tmp_path / "rel" / "원본" / src.name).read_bytes() == src.read_bytes()
    assert not (tmp_path / "rel" / "배포본" / src.name).exists()
    assert rs.editions[0].distribution is None
    assert any("배포본 표제지" in p for p in rs.problems)


def _release_env(tmp_path, monkeypatch):
    pytest.importorskip("pypdf", reason="pypdf 미설치")
    from techdoc_core.renderers import pdf_release as pr
    from tests.test_pdf_release import _sample_pdf

    monkeypatch.setenv(pr.ENV, "S3cret-Owner-PW-9431")
    try:
        pr.require_crypto()
    except pr.CryptoUnavailableError as e:
        pytest.skip(f"암호 라이브러리 없음 — {e}")
    return pr, _sample_pdf


def test_v09_release_missing_volume_title_blocks_that_distribution(tmp_path, monkeypatch):
    """N-2(재검토): 표제지 목록이 주어졌는데 어떤 권이 빠졌으면(이름 어긋남) 「원본」 표제지 배포본을
    조용히 내지 않는다 — 배포본을 막고 까닭을 문제로 올린다. 원본은 낸다."""
    pr, sample = _release_env(tmp_path, monkeypatch)
    a, b = sample(tmp_path / "t_1권.pdf", pages=3), sample(tmp_path / "t_2권.pdf", pages=3)
    called: list = []
    monkeypatch.setattr(pb, "swap_title_page", lambda src, t: called.append(t) or Path(src).read_bytes())
    rs = pr.make_releases([a, b], tmp_path / "rel", title_pdfs={"다른이름.pdf": a})
    assert (tmp_path / "rel" / "원본" / a.name).is_file() and (tmp_path / "rel" / "원본" / b.name).is_file()
    assert not (tmp_path / "rel" / "배포본").exists()
    assert any("표제지" in p and a.name in p for p in rs.problems)
    assert called == []


def test_v09_release_unexpected_swap_error_keeps_original(tmp_path, monkeypatch):
    """N-2(재검토): 끼우기가 PdfBookError 밖 예외(pypdf 내부·KeyError)를 내도 트레이스백으로 끝나지 않고
    원본은 내며 배포본만 막는다."""
    pr, sample = _release_env(tmp_path, monkeypatch)
    a = sample(tmp_path / "t.pdf", pages=3)

    def boom(src, t):
        raise KeyError("/Resources")
    monkeypatch.setattr(pb, "swap_title_page", boom)
    rs = pr.make_releases([a], tmp_path / "rel", title_pdfs={a.name: a})
    assert (tmp_path / "rel" / "원본" / a.name).read_bytes() == a.read_bytes()
    assert not (tmp_path / "rel" / "배포본" / a.name).exists()
    assert any("배포본 표제지" in p and "KeyError" in p for p in rs.problems)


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


def _page1(path: Path) -> str:
    from pypdf import PdfReader

    r = PdfReader(path)
    if r.is_encrypted:
        r.decrypt("")
    return re.sub(r"\s+", "", r.pages[0].extract_text() or "")


def test_v09_release_original_copy_says_original(tmp_path, monkeypatch):
    """C1(리뷰): 원본/ 사본은 인쇄 바이트 그대로 「원본」, 배포본/ 사본만 「배포본」 표제지. 쪽·책갈피·링크는
    원본과 같고(check_release), 배포가 막힌 빌드의 원본도 「원본」."""
    from techdoc_core.renderers import pdf_release as pr

    monkeypatch.setenv(pr.ENV, "S3cret-Owner-PW-9431")
    try:
        pr.require_crypto()
    except pr.CryptoUnavailableError as e:
        pytest.skip(f"암호 라이브러리 없음 — {e}")
    meta = resolve_doc_meta(cover=_COVER, doc_dir=tmp_path)
    tp = title_page_info(_COVER, meta, title=_COVER["title"])
    a = _pdf(tmp_path, "a", tp)
    rel_tp = title_page_info(_COVER, meta, title=_COVER["title"], release=True)
    tpdf = pb.print_title_page(load_tokens(theme="light"), rel_tp, tmp_path / "t" / "title.pdf")
    rs = pr.make_releases([a], tmp_path / "rel", title_pdfs={a.name: tpdf})
    orig, dist = tmp_path / "rel" / "원본" / a.name, tmp_path / "rel" / "배포본" / a.name
    assert orig.read_bytes() == a.read_bytes()
    assert "원본" in _page1(orig) and "배포본" not in _page1(orig)
    d1 = _page1(dist)
    assert "배포본" in d1 and "원본" not in d1 and "가상연구소" in d1
    assert not rs.problems, rs.problems
    assert rs.distribution_made
    # N-1(재검토): 배포본 본문 = 원본 본문 — 2쪽 이후 쪽별 글·이름 목적지 쪽 번호·쪽 이름표가 같다
    from pypdf import PdfReader

    ro, rd = PdfReader(orig), PdfReader(dist)
    rd.decrypt("")
    assert len(ro.pages) == len(rd.pages) >= 2
    for i in range(1, len(ro.pages)):
        assert ro.pages[i].extract_text() == rd.pages[i].extract_text(), f"{i + 1}쪽 글이 다르다"

    def dests(r):
        return {str(k): r.get_destination_page_number(v) for k, v in r.named_destinations.items()}
    assert dests(ro) == dests(rd) and "u-title" in {k.lstrip("/") for k in dests(ro)}
    assert list(ro.page_labels) == list(rd.page_labels)
    blocked = pr.make_releases([a], tmp_path / "blk", distribution=False, blocked=["합성 막음"],
                               title_pdfs={a.name: tpdf})
    assert blocked.editions[0].distribution is None
    assert "배포본" not in _page1(tmp_path / "blk" / "원본" / a.name)
    try:  # 워터마크 경로도 같은 표제지(바꿔 끼운 뒤 덧찍기)
        pr.require_pymupdf()
    except pr.StampUnavailableError:
        return
    st = pr.make_releases([a], tmp_path / "stamp", stamp_org="가상기관", title_pdfs={a.name: tpdf})
    assert not st.problems, st.problems
    assert "배포본" in _page1(tmp_path / "stamp" / "배포본" / a.name)
