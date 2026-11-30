"""디자인 검토 캡처 `qc_capture` (v1.12-h7, 요구 R4) — 고르기·manifest는 항상, 실측·캡처는 Playwright가 있을 때만."""
from __future__ import annotations

import json

import pytest

from techdoc_core.render.ir import IRBook, IRChapter, IRFigure, IRPart

TABLE = "| a | b |\n|---|---|\n| 1 | 2 |\n"


def _ch(cid: str, md: str, label: str | None = None) -> IRChapter:
    return IRChapter(cid, label or f"{cid} 장", f"md/{cid}.md", [], md)


def _book() -> IRBook:
    p1 = IRPart("A", "제1부", [
        _ch("A1", "# 일\n짧다.\n"),
        _ch("A2", "# 이\n" + TABLE * 3),                 # 표 3개 — 표 최다
        _ch("A3", "# 삼\n" + "긴 글. " * 400),            # 가장 긺
    ])
    p2 = IRPart("B", "제2부", [
        _ch("B1", "# 사\n" + TABLE),
        _ch("B2", "# 오\n그림.\n"),                        # 그림 2개 — 그림 최다
        _ch("B3", "# 참고문헌\n[REF-001]\n", label="참고문헌"),
    ])
    figs = [IRFigure("B2-f1", "B2", "c", "mermaid", "x"), IRFigure("B2-f2", "B2", "c", "chart", "y"),
            IRFigure("A1-f1", "A1", "c", "chart", "z")]
    return IRBook("시험 책", [p1, p2], [], {}, figs, "sha256:0")


def _urls(book: IRBook) -> list[str]:
    return [f"{p.id}/{c.id}.html" for p in book.parts for c in p.chapters]


def test_r4_capture_selects_references_page_from_webbook():
    """참고문헌이 IR 장이 아니라 웹북의 별도 뒷쪽(references.html)일 때 그 쪽이 「참고문헌」 역할."""
    from scripts.qc_capture import select_pages_with_roles
    from techdoc_core.renderers.cite import REFERENCES_PAGE

    book = IRBook("책", [IRPart("A", "부", [_ch("A1", "# 일\n글\n"), _ch("A2", "# 이\n글\n")])],
                  [], {}, [], "sha256:0")
    roles = dict(select_pages_with_roles(book, _urls(book), references=REFERENCES_PAGE))
    assert "참고문헌" in roles[REFERENCES_PAGE]
    # 쪽이 없으면(references=None) 장 이름 대체 경로를 타되, 이름 맞는 장도 없으면 역할이 없다
    assert not any("참고문헌" in r for r in dict(select_pages_with_roles(book, _urls(book))).values())


def test_r4_capture_references_chapter_name_fallback():
    """별도 참고문헌 쪽이 없을 때만 장 이름(참고문헌)으로 찾는다."""
    from scripts.qc_capture import select_pages_with_roles

    book = _book()
    roles = dict(select_pages_with_roles(book, _urls(book)))
    assert "참고문헌" in roles["B/B3.html"]


def test_r4_capture_pdf_capture_pairs_spreads_and_gray(tmp_path):
    """합성 PDF(5쪽)로 래스터 → 펼침면 → 흑백 → manifest 통합 경로 — Playwright 없이."""
    fitz = pytest.importorskip("fitz")
    from scripts.qc_capture import _pdf_capture, add_grayscale, build_manifest

    pdf = tmp_path / "t.pdf"
    doc = fitz.open()
    for i in range(5):
        pg = doc.new_page()
        pg.insert_text((72, 72), f"page {i} " * (1 + i * 30))
        if i == 3:
            pg.draw_rect(fitz.Rect(10, 10, 100, 100))
    doc.save(str(pdf))
    doc.close()
    out = tmp_path / "cap"
    out.mkdir()
    items, spreads = _pdf_capture(pdf, out)
    assert all(i["status"] == "ok" for i in items)
    assert [s["pages"] for s in spreads] == [[1], [2, 3], [4, 5]]
    assert all((out / s["file"]).is_file() for s in spreads)
    gray = add_grayscale(out, items)
    assert gray and all((out / g["file"]).is_file() for g in gray)
    m = build_manifest({"kind": "book"}, items, rows=[], floor_px=11.0, widths=(1280,),
                       grayscale=gray, spreads=spreads)
    assert m["grayscale"] == gray and m["failures"] == 0


def test_r4_capture_pdf_without_pymupdf_recorded_as_failure(tmp_path, monkeypatch):
    """PyMuPDF(fitz)를 못 불러오면 traceback이 아니라 「PDF 열기」 실패 항목 + 종료 비 0, manifest는 남는다."""
    import builtins

    import scripts.qc_capture as qc

    real_import = builtins.__import__

    def no_fitz(name, *a, **k):
        if name == "fitz":
            raise ImportError("fitz 없음(시험)")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_fitz)
    monkeypatch.setattr(qc, "_shoot_pages", lambda wb, items, out: [{**i, "status": "ok"} for i in items])
    monkeypatch.setattr("techdoc_core.render.measure.measure_web_figures", lambda *a, **k: [])
    _book().write(tmp_path)
    (tmp_path / "x.pdf").write_bytes(b"%PDF-1.4")
    out = tmp_path / "cap"
    code = qc.main(["--book", str(tmp_path / "render" / "ir"), "--pdf", str(tmp_path / "x.pdf"),
                    "--out", str(out)])
    assert code != 0
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    bad = [i for i in m["items"] if i["role"] == "PDF 열기"]
    assert bad and bad[0]["status"] == "fail" and "fitz" in bad[0]["error"]


def test_r4_capture_selects_representative_pages():
    from scripts.qc_capture import select_pages, select_pages_with_roles

    book = _book()
    got = select_pages(book, _urls(book))
    assert got[0] == "index.html" and got[1] == "contents.html"
    roles = dict(select_pages_with_roles(book, _urls(book)))
    assert "부 첫 쪽" in roles["A/A1.html"]
    assert "부 첫 쪽" in roles["B/B1.html"]
    assert "표 최다" in roles["A/A2.html"]
    assert "그림 최다" in roles["B/B2.html"]
    assert "가장 긺" in roles["A/A3.html"]
    assert "참고문헌" in roles["B/B3.html"]
    assert len(got) == len(set(got))


def test_r4_capture_deterministic_selection():
    from scripts.qc_capture import select_pages, select_slides

    book = _book()
    assert select_pages(book, _urls(book)) == select_pages(_book(), _urls(_book()))
    slides = [{"id": "s1", "type": "COVER"}, {"id": "s2", "type": "T1"}, {"id": "s3", "type": "T1"}]
    assert select_slides(slides) == select_slides(list(slides))


def test_r4_capture_selects_slides_per_type():
    from scripts.qc_capture import select_slides

    slides = [{"id": "c", "type": "COVER"}, {"id": "t", "type": "TOC"}, {"id": "d1", "type": "DIV"},
              {"id": "a", "type": "T1"}, {"id": "b", "type": "T1"}, {"id": "d2", "type": "DIV"},
              {"id": "e", "type": "T3"}, {"id": "h", "type": "T4", "hidden": True}]
    picked = select_slides(slides)
    ids = [s["id"] for s in picked]
    assert ids == ["c", "t", "d1", "a", "e"]  # 덱 순서
    assert "d2" not in ids   # 간지는 첫 번째 하나만
    assert "b" not in ids    # 유형마다 첫 장만
    assert "h" not in ids    # 숨김 장은 고르지 않는다
    assert [s["n"] for s in picked] == [1, 2, 3, 4, 7]  # 덱 안의 1부터의 번호


def test_r4_capture_manifest_has_min_text():
    from scripts.qc_capture import build_manifest

    rows = [{"page": "A/A2.html", "fig_id": "f1", "viewport": 400, "min_px": 9.0},
            {"page": "A/A2.html", "fig_id": "f1", "viewport": 1280, "min_px": 12.5},
            {"page": "B/B2.html", "fig_id": "f2", "viewport": 1280, "min_px": None}]
    items = [{"role": "표 최다", "url": "A/A2.html", "width": 400, "file": "p02_w400.png", "status": "ok"},
             {"role": "그림 최다", "url": "B/B2.html", "width": 1280, "file": "p03_w1280.png", "status": "ok"}]
    m = build_manifest({"kind": "book"}, items, rows=rows, floor_px=11.0, widths=(400, 1280))
    assert m["min_text"]["floor_px"] == 11.0 and m["min_text"]["min_px"] == 9.0
    assert m["min_text"]["fail_count"] == 1
    by = {(i["url"], i["width"]): i for i in m["items"]}
    assert by[("A/A2.html", 400)]["min_px"] == 9.0
    assert by[("B/B2.html", 1280)]["min_px"] is None
    # 같은 입력 → 같은 바이트
    again = build_manifest({"kind": "book"}, items, rows=rows, floor_px=11.0, widths=(400, 1280))
    assert json.dumps(m, sort_keys=True) == json.dumps(again, sort_keys=True)


def test_r4_capture_spreads_pair_even_odd():
    from scripts.qc_capture import spread_of

    assert spread_of(1, 10) == (1,)           # 표지는 혼자
    assert spread_of(2, 10) == (2, 3)         # 짝, 홀
    assert spread_of(3, 10) == (2, 3)
    assert spread_of(8, 10) == (8, 9)
    assert spread_of(10, 10) == (10,)         # 끝 쪽이 짝이면 짝 없음


def test_r4_capture_grayscale_variant_listed(tmp_path):
    from PIL import Image

    from scripts.qc_capture import add_grayscale, build_manifest

    Image.new("RGB", (20, 10), (200, 30, 30)).save(tmp_path / "a_w1280.png")
    items = [{"role": "표지", "url": "index.html", "width": 1280, "file": "a_w1280.png", "status": "ok"}]
    gray = add_grayscale(tmp_path, items)
    assert gray == [{"of": "a_w1280.png", "file": "a_w1280_gray.png"}]
    px = Image.open(tmp_path / "a_w1280_gray.png").convert("RGB").getpixel((0, 0))
    assert px[0] == px[1] == px[2]
    m = build_manifest({"kind": "book"}, items, rows=[], floor_px=11.0, widths=(1280,), grayscale=gray,
                       spreads=[{"pages": [2, 3], "file": "spread_02-03.png"}])
    assert m["grayscale"] == gray and m["spreads"][0]["pages"] == [2, 3]


def test_r4_capture_pdf_pages_pick_deterministic():
    from scripts.qc_capture import select_pdf_pages

    stats = [{"page": 1, "chars": 10, "drawings": 0}, {"page": 2, "chars": 50, "drawings": 1},
             {"page": 3, "chars": 900, "drawings": 2}, {"page": 4, "chars": 300, "drawings": 40},
             {"page": 5, "chars": 100, "drawings": 40}]
    got = dict(select_pdf_pages(stats))
    assert got[1] == "표지" and "글 최다" in got[3] and "도판 최다" in got[4]
    assert [p for p, _ in select_pdf_pages(stats)] == sorted(got)


def test_r4_capture_failure_recorded_and_exit_nonzero(tmp_path, monkeypatch):
    import scripts.qc_capture as qc

    _book().write(tmp_path)
    (tmp_path / "render" / "webbook").mkdir(parents=True)  # 쪽 파일은 없다

    def boom(*a, **k):
        from techdoc_core.render.measure import MeasureUnavailableError
        raise MeasureUnavailableError("브라우저 없음(시험)")

    monkeypatch.setattr(qc, "_shoot_pages", boom)
    out = tmp_path / "cap"
    code = qc.main(["--book", str(tmp_path / "render" / "ir"), "--out", str(out)])
    assert code != 0
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["failures"] >= 1 and all(i["status"] == "fail" for i in m["items"])
    assert "브라우저 없음" in m["items"][0]["error"]


# ── 실제 브라우저(Playwright)가 있을 때만 ─────────────────────────
def _require_browser() -> None:
    """수집 단계에선 브라우저를 띄우지 않는다 — 시험 본문에서 한 번 띄워 보고 안 되면 건너뛴다."""
    pytest.importorskip("playwright.sync_api")
    from techdoc_core.render.measure import MeasureUnavailableError, browser_session

    try:
        with browser_session():
            pass
    except MeasureUnavailableError as e:
        pytest.skip(f"Playwright chromium 없음: {e}")


def test_r4_capture_real_deck_slides(tmp_path):
    _require_browser()
    from scripts.qc_capture import main

    deck = tmp_path / "deck"
    (deck / "web").mkdir(parents=True)
    (deck / "web" / "index.html").write_text(
        "<html><body><section class='slide' style='height:200px'>A</section>"
        "<section class='slide' style='height:200px'>B</section></body></html>", encoding="utf-8")
    (deck / "deck.json").write_text(json.dumps({"schema": "techdoc-deck/1", "title": "t", "slides": [
        {"id": "a", "type": "COVER"}, {"id": "b", "type": "T1"}]}), encoding="utf-8")
    out = tmp_path / "cap"
    assert main(["--deck", str(deck / "deck.json"), "--out", str(out)]) == 0
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert [i["file"] for i in m["items"]] == ["s001.png", "s002.png"]
    assert all((out / i["file"]).is_file() for i in m["items"]) and m["grayscale"]


def test_r4_capture_real_pages(tmp_path):
    _require_browser()
    from scripts.qc_capture import main

    web = tmp_path / "wb"
    (web / "A").mkdir(parents=True)
    page = "<html><body><main class='article'><h1>제목</h1><p>본문 글</p></main></body></html>"
    for u in ("index.html", "contents.html", "A/A1.html"):
        (web / u).write_text(page, encoding="utf-8")
    IRBook("책", [IRPart("A", "부", [_ch("A1", "# 일\n글\n")])], [], {}, [], "sha256:0").write(tmp_path)
    out = tmp_path / "cap"
    code = main(["--book", str(tmp_path / "render" / "ir"), "--webbook", str(web), "--out", str(out)])
    assert code == 0
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["failures"] == 0 and (out / m["items"][0]["file"]).is_file()
    assert (out / m["sheet"]).is_file()
    assert m["grayscale"]
