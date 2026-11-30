"""`qc_capture` — 디자인 검토용 대표 쪽·장 캡처 (v1.12-h7, 요구 R4, 설계 D9 방법 C).

결과물(웹북·PDF·덱)의 표지·대표 쪽·대표 장을 **결정적으로 골라** 찍는다. 디자인 검토(`prompts/design_review.md`,
`/techdoc-deck` ⑦)의 입력이다. 보고서가 아니라 입력을 만들 뿐이라, 지적(`finding`)은 여기서 내지 않는다.

사용법::

    python -m scripts.qc_capture --book <출력>/render/ir [--webbook <폴더>] [--pdf <책.pdf>] --out <캡처 폴더>
    python -m scripts.qc_capture --deck <render/deck/deck.json> [--web <index.html>] --out <캡처 폴더>

- `--book`: IR 폴더(`render/ir`)·그 위 폴더·`book.json`. 웹북 기본은 IR 옆 `webbook/`(`render` 폴더 규약).
  고르는 쪽(`select_pages`) — 표지·목차·부마다 첫 쪽·표가 가장 많은 쪽·그림이 가장 많은 쪽·가장 긴 쪽·참고문헌.
  너비마다(기본 400·1280) 첫 화면을 PNG로 찍고, 같은 쪽의 그림 글자 하한은 c4 `render.measure`가 이미 재는
  값(`measure_web_figures`)을 그대로 요약한다(새 측정 없음).
- `--pdf`: PDF 쪽을 PyMuPDF로 래스터화한다. 고르는 쪽(`select_pdf_pages`) — 표지·글이 가장 많은 쪽·도판이 가장
  많은 쪽. **펼침면**(표지는 혼자, 이후 [짝, 홀] 쌍을 한 이미지로, 대표 쪽이 속한 펼침면)을 함께 낸다.
- **흑백 확인 PNG**: 가장 넓은 너비 캡처·PDF 쪽을 회색조로 한 벌 더 — 색에만 기대는 구분이 사라지는지 본다.
- `--deck`: 덱 IR(`techdoc-deck/1`)의 표지·간지 1·유형마다 첫 장(숨김 장 제외)을 웹 덱에서 장 단위로 찍는다.
- 모아 보기 한 장(`sheet.png`)과 `manifest.json`(PNG 목록·역할·실측 글자 하한 요약·펼침면·흑백·실패)을 쓴다.

결정성(G13): 고르기·manifest는 같은 입력 → 같은 바이트(시각·절대 경로·무작위 없음, 키 정렬). PNG 자체는
브라우저 렌더라 바이트 동일을 요구하지 않는다. 캡처가 하나라도 실패하면 조용히 넘기지 않고 manifest에
`status: fail`·`error`로 남기고 종료 1. 브라우저가 없으면 실측·캡처는 모두 실패 항목으로 남는다.
종료 코드: 0 · 1 캡처·실측 실패 · 2 입력 오류. LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from scripts._cli_utf8 import ensure_utf8_streams

__all__ = ["add_grayscale", "build_manifest", "main", "select_pages", "select_pages_with_roles",
           "select_pdf_pages", "select_slides", "spread_of"]

SCHEMA = "techdoc-capture/1"
DEFAULT_WIDTHS = (400, 1280)
DECK_WIDTHS = (1280,)
_EPS = 0.01
_VIEW_H = {400: 800}  # 좁은 너비는 세로로 길게(폰 비율) — 그 밖은 900
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$", re.M)
_IMG = re.compile(r"!\[[^\]]*\]\([^)]+\)|<img\b", re.I)
_MERMAID = re.compile(r"^\s*(`{3,}|~{3,})\s*mermaid\b", re.M)
_REF_WORDS = ("참고문헌", "references", "bibliography")
SHEET_CELL_W = 480
SHEET_COLS = 3


# ── 고르기 (결정적) ───────────────────────────────────────────────
def _urls_default(ir) -> list[str]:
    from techdoc_core.renderers.markdown_tree import safe_dirname

    out = []
    for part in ir.parts:
        for ch in part.chapters:
            if ch.source:
                out.append(Path(ch.source).with_suffix(".html").as_posix())
            else:
                out.append(f"{safe_dirname(part.id)}/{safe_dirname(ch.id)}.html")
    return out


def _argmax(values: list[int]) -> int | None:
    """0보다 큰 최댓값의 첫 자리(동률은 앞쪽). 없으면 None."""
    best, at = 0, None
    for i, v in enumerate(values):
        if v > best:
            best, at = v, i
    return at


def select_pages_with_roles(ir, urls: list[str] | None = None, *, cover: str = "index.html",
                            contents: str = "contents.html",
                            references: str | None = None) -> list[tuple[str, str]]:
    """대표 쪽 → [(웹북 쪽 주소, 역할)] — 표지·목차·부 첫 쪽·표 최다·그림 최다·가장 긺·참고문헌.

    `urls`는 `ir.chapters()` 순서의 쪽 주소(없으면 `<부>/<장>.html`). 한 쪽이 여러 역할이면 역할을 ` · `로 합친다.
    `references`: 웹북의 별도 참고문헌 뒷쪽 주소(있을 때) — 있으면 그 쪽이 「참고문헌」이고,
    없을 때만 장 이름(참고문헌·references)으로 찾는다.
    """
    chapters = ir.chapters()
    urls = list(urls) if urls is not None else _urls_default(ir)
    if len(urls) != len(chapters):
        raise ValueError(f"쪽 주소 수({len(urls)})가 장 수({len(chapters)})와 다름")
    picks: dict[str, list[str]] = {}

    def take(url: str, role: str) -> None:
        roles = picks.setdefault(url, [])
        if role not in roles:
            roles.append(role)

    take(cover, "표지")
    take(contents, "목차")
    i = 0
    for part in ir.parts:
        if part.chapters:
            take(urls[i], f"부 첫 쪽({part.label})")
        i += len(part.chapters)
    figs: dict[str, int] = {}
    for f in ir.figures:
        figs[f.chapter] = figs.get(f.chapter, 0) + 1
    tables = [len(_TABLE_SEP.findall(c.md)) for c in chapters]
    figcount = [figs.get(c.id) or (len(_IMG.findall(c.md)) + len(_MERMAID.findall(c.md))) for c in chapters]
    longest = [len(c.md) for c in chapters]
    for vals, role in ((tables, "표 최다"), (figcount, "그림 최다"), (longest, "가장 긺")):
        at = _argmax(vals)
        if at is not None:
            take(urls[at], role)
    if references:
        take(references, "참고문헌")
    else:
        for c, u in zip(chapters, urls, strict=True):
            text = f"{c.id} {c.label}".casefold()
            if any(w in text for w in _REF_WORDS):
                take(u, "참고문헌")
                break
    return [(u, " · ".join(r)) for u, r in picks.items()]


def select_pages(ir, urls: list[str] | None = None, **kw) -> list[str]:
    """`select_pages_with_roles`의 쪽 주소만."""
    return [u for u, _ in select_pages_with_roles(ir, urls, **kw)]


def select_slides(slides: list[dict]) -> list[dict]:
    """대표 장 — 표지·간지 1·유형마다 첫 장(숨김 장 제외) → [{id, type, n, role}] 덱 순서(n은 1부터)."""
    seen: set[str] = set()
    out = []
    for n, s in enumerate(slides, 1):
        t = str(s.get("type", ""))
        if s.get("hidden") or t in seen:
            continue
        seen.add(t)
        role = {"COVER": "표지", "DIV": "간지 1"}.get(t, f"유형 {t} 첫 장")
        out.append({"id": str(s.get("id", "")), "type": t, "n": n, "role": role})
    return out


def spread_of(page: int, total: int) -> tuple[int, ...]:
    """펼침면 — 표지(1쪽)는 혼자, 이후 [짝, 홀] 쌍. 끝 쪽이 짝이면 혼자."""
    if page <= 1:
        return (1,)
    left = page if page % 2 == 0 else page - 1
    return (left, left + 1) if left + 1 <= total else (left,)


def select_pdf_pages(stats: list[dict]) -> list[tuple[int, str]]:
    """PDF 대표 쪽 — stats [{page, chars, drawings}] → [(쪽, 역할)] 쪽 순서. 표지·글 최다·도판 최다."""
    if not stats:
        return []
    ordered = sorted(stats, key=lambda s: s["page"])
    picks: dict[int, list[str]] = {ordered[0]["page"]: ["표지"]}
    for key, role in (("chars", "글 최다"), ("drawings", "도판 최다")):
        at = _argmax([int(s.get(key, 0)) for s in ordered])
        if at is not None:
            picks.setdefault(ordered[at]["page"], []).append(role)
    return [(p, " · ".join(picks[p])) for p in sorted(picks)]


# ── manifest·흑백·모아 보기 ──────────────────────────────────────
def build_manifest(source: dict, items: list[dict], *, rows: list[dict], floor_px: float,
                   widths: tuple[int, ...], grayscale: list[dict] | None = None,
                   spreads: list[dict] | None = None, sheet: str | None = None,
                   extra_failures: int = 0, measure_error: str = "") -> dict:
    """캡처 목록 + 실측 글자 하한 요약 → manifest. 같은 입력 → 같은 값(순서는 받은 대로)."""
    cells: dict[tuple[str, int], float] = {}
    for r in rows:
        v = r.get("min_px")
        if v is None:
            continue
        k = (r["page"], int(r["viewport"]))
        cells[k] = v if k not in cells else min(cells[k], v)
    out_items = []
    for it in items:
        d = dict(it)
        d["min_px"] = cells.get((it.get("url", ""), int(it["width"]))) if it.get("width") else None
        out_items.append(d)
    vals = [r["min_px"] for r in rows if r.get("min_px") is not None]
    min_text: dict[str, Any] = {
        "floor_px": floor_px, "min_px": min(vals) if vals else None,
        "fail_count": sum(1 for v in vals if v < floor_px - _EPS), "figure_count": len(rows)}
    if measure_error:
        min_text["error"] = measure_error
    failures = sum(1 for i in out_items if i.get("status") != "ok") + extra_failures
    return {"schema": SCHEMA, "source": source, "widths": list(widths), "items": out_items,
            "spreads": list(spreads or []), "grayscale": list(grayscale or []),
            "min_text": min_text, "sheet": sheet, "failures": failures}


def add_grayscale(out_dir: Path, items: list[dict]) -> list[dict]:
    """가장 넓은 너비(너비 없는 PDF 쪽 포함)의 성공 캡처를 회색조로 한 벌 더 쓴다 → [{of, file}]."""
    from PIL import Image

    widths = [int(i["width"]) for i in items if i.get("width")]
    top = max(widths) if widths else None
    out = []
    for it in items:
        if it.get("status") != "ok":
            continue
        if it.get("width") and int(it["width"]) != top:
            continue
        src = Path(out_dir) / it["file"]
        if not src.is_file():
            continue
        name = src.with_suffix("").name + "_gray.png"
        with Image.open(src) as im:
            im.convert("L").save(Path(out_dir) / name)
        out.append({"of": it["file"], "file": name})
    return out


def make_sheet(out_dir: Path, files: list[str], name: str = "sheet.png") -> str | None:
    """성공 캡처를 한 장에 모은다(칸 너비 고정, 3열). 파일이 없으면 None."""
    from PIL import Image, ImageDraw

    imgs = []
    for f in files:
        p = Path(out_dir) / f
        if p.is_file():
            imgs.append((f, Image.open(p).convert("RGB")))
    if not imgs:
        return None
    cells = []
    for f, im in imgs:
        h = max(1, round(im.height * SHEET_CELL_W / im.width))
        cells.append((f, im.resize((SHEET_CELL_W, h))))
    rows = [cells[k:k + SHEET_COLS] for k in range(0, len(cells), SHEET_COLS)]
    heights = [max(c[1].height for c in r) for r in rows]
    gap = 8
    sheet = Image.new("RGB", (SHEET_COLS * SHEET_CELL_W + (SHEET_COLS + 1) * gap,
                              sum(heights) + (len(rows) + 1) * gap), "#888888")
    y = gap
    for r, h in zip(rows, heights, strict=True):
        for j, (f, im) in enumerate(r):
            x = gap + j * (SHEET_CELL_W + gap)
            sheet.paste(im, (x, y))
            ImageDraw.Draw(sheet).text((x + 6, y + 6), f, fill="red")
        y += h + gap
    sheet.save(Path(out_dir) / name)
    return name


def _write_manifest(out_dir: Path, manifest: dict) -> Path:
    path = Path(out_dir) / "manifest.json"
    path.write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
                     .encode("utf-8"))
    return path


# ── 브라우저 캡처 ─────────────────────────────────────────────────
def _slug(url: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣_-]+", "_", Path(url).with_suffix("").as_posix()).strip("_") or "page"


def _wait_settled(page) -> None:
    """도표(mermaid)가 그려질 때까지 잠깐 기다린다(없으면 바로)."""
    with contextlib.suppress(Exception):
        page.wait_for_function(
            "() => Array.from(document.querySelectorAll('pre.mermaid')).every(f => f.querySelector('svg')"
            " || (f.nextElementSibling && f.nextElementSibling.classList.contains('diagram-error')))",
            timeout=5000)


def _shoot_pages(webbook: Path, items: list[dict], out_dir: Path) -> list[dict]:
    """계획된 웹북 캡처 항목마다 첫 화면을 PNG로 — 항목별로 status(ok|fail)·error를 단다."""
    from techdoc_core.render.measure import browser_session

    done = []
    with browser_session() as browser:
        for it in items:
            d = dict(it)
            path = Path(webbook) / it["url"]
            if not path.is_file():
                done.append({**d, "status": "fail", "error": f"웹북 쪽 파일이 없음: {it['url']}"})
                continue
            page = browser.new_page(viewport={"width": int(it["width"]),
                                              "height": _VIEW_H.get(int(it["width"]), 900)})
            try:
                page.goto(path.as_uri())
                _wait_settled(page)
                page.screenshot(path=str(Path(out_dir) / it["file"]))
                done.append({**d, "status": "ok"})
            except Exception as e:
                done.append({**d, "status": "fail", "error": f"{type(e).__name__}: {str(e).splitlines()[0]}"})
            finally:
                page.close()
    return done


def _shoot_slides(index_html: Path, items: list[dict], out_dir: Path) -> list[dict]:
    """웹 덱에서 장마다 그 장 상자만 PNG로 찍는다."""
    from techdoc_core.render.measure import browser_session

    done = []
    with browser_session() as browser:
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        try:
            page.goto(Path(index_html).resolve().as_uri())
            page.evaluate("() => document.documentElement.classList.add('deck-measure')")
            _wait_settled(page)
            sections = page.locator("section.slide")
            count = sections.count()
            for it in items:
                d = dict(it)
                try:
                    if it["n"] > count:
                        raise IndexError(f"웹 덱에 {it['n']}번 장이 없음(장 {count})")
                    sections.nth(it["n"] - 1).screenshot(path=str(Path(out_dir) / it["file"]))
                    done.append({**d, "status": "ok"})
                except Exception as e:
                    done.append({**d, "status": "fail",
                                 "error": f"{type(e).__name__}: {str(e).splitlines()[0]}"})
        finally:
            page.close()
    return done


def _fail_all(items: list[dict], err: Exception) -> list[dict]:
    return [{**i, "status": "fail", "error": f"{type(err).__name__}: {err}"} for i in items]


# ── PDF ───────────────────────────────────────────────────────────
def _pdf_stats(doc) -> list[dict]:
    return [{"page": i + 1, "chars": len(p.get_text()),
             "drawings": len(p.get_drawings()) + len(p.get_images())} for i, p in enumerate(doc)]


def _pdf_capture(pdf: Path, out_dir: Path) -> tuple[list[dict], list[dict]]:
    """PDF 대표 쪽 PNG + 그 쪽이 속한 펼침면 PNG. 실패는 항목에 남긴다."""
    from PIL import Image

    items: list[dict] = []
    spreads: list[dict] = []
    try:
        import fitz

        doc = fitz.open(str(pdf))
    except Exception as e:
        return [{"role": "PDF 열기", "page": 0, "file": "", "status": "fail",
                 "error": f"{type(e).__name__}: {e}"}], []
    with doc:
        total = doc.page_count
        picks = select_pdf_pages(_pdf_stats(doc))
        cache: dict[int, Path] = {}

        def raster(n: int) -> Path:
            if n not in cache:
                p = Path(out_dir) / f"pdf_p{n:03d}.png"
                doc[n - 1].get_pixmap(matrix=fitz.Matrix(1.0, 1.0), alpha=False).save(str(p))
                cache[n] = p
            return cache[n]

        seen: set[tuple[int, ...]] = set()
        for n, role in picks:
            item = {"role": role, "page": n, "file": f"pdf_p{n:03d}.png"}
            try:
                raster(n)
                items.append({**item, "status": "ok"})
            except Exception as e:
                items.append({**item, "status": "fail", "error": f"{type(e).__name__}: {e}"})
                continue
            pair = spread_of(n, total)
            if pair in seen:
                continue
            seen.add(pair)
            name = "spread_" + "-".join(f"{p:03d}" for p in pair) + ".png"
            try:
                ims = [Image.open(raster(p)).convert("RGB") for p in pair]
                w = sum(im.width for im in ims)
                sheet = Image.new("RGB", (w, max(im.height for im in ims)), "white")
                x = 0
                for im in ims:
                    sheet.paste(im, (x, 0))
                    x += im.width
                sheet.save(Path(out_dir) / name)
                spreads.append({"pages": list(pair), "file": name, "role": role})
            except Exception as e:
                spreads.append({"pages": list(pair), "file": name, "role": role,
                                "status": "fail", "error": f"{type(e).__name__}: {e}"})
    return items, spreads


# ── CLI ───────────────────────────────────────────────────────────
def _resolve_ir(arg: str) -> Path | None:
    p = Path(arg)
    if p.is_file() and p.name == "book.json":
        return p.parent
    for cand in (p, p / "render" / "ir", p / "ir"):
        if (cand / "book.json").is_file():
            return cand
    return None


def _plan_book(ir, webbook: Path, widths: tuple[int, ...]) -> tuple[list[dict], list[str]]:
    from techdoc_core.renderers.cite import REFERENCES_PAGE
    from techdoc_core.renderers.pdf_book import PdfBookError, page_urls_for

    try:
        urls = page_urls_for(webbook, ir)
    except PdfBookError:
        urls = _urls_default(ir)  # 못 찾은 쪽은 캡처 단계에서 「쪽 파일이 없음」 실패 항목으로 남는다
    refs = REFERENCES_PAGE if (Path(webbook) / REFERENCES_PAGE).is_file() else None
    picks = select_pages_with_roles(ir, urls, references=refs)
    items = []
    for idx, (url, role) in enumerate(picks, 1):
        for w in widths:
            items.append({"role": role, "url": url, "width": int(w),
                          "file": f"p{idx:02d}_{_slug(url)}_w{w}.png"})
    return items, [u for u, _ in picks]


def _run_book(a, widths: tuple[int, ...], out: Path) -> int:
    from techdoc_core.render.ir import load_ir
    from techdoc_core.render.measure import build_report, measure_web_figures

    ir_dir = _resolve_ir(a.book)
    if ir_dir is None:
        print(f"오류: IR(book.json)을 찾지 못함 — {a.book}", file=sys.stderr)
        return 2
    ir = load_ir(ir_dir)
    webbook = Path(a.webbook) if a.webbook else ir_dir.parent / "webbook"
    items, urls = _plan_book(ir, webbook, widths)
    try:
        items = _shoot_pages(webbook, items, out)
    except Exception as e:
        items = _fail_all(items, e)
    rows: list[dict] = []
    measure_error = ""
    if any(i["status"] == "ok" for i in items):
        try:
            rows = measure_web_figures(webbook, widths, pages=urls)
        except Exception as e:
            measure_error = f"{type(e).__name__}: {e}"
    floor = build_report([])["floor_px"]
    spreads: list[dict] = []
    if a.pdf:
        if not Path(a.pdf).is_file():
            print(f"오류: PDF가 없음 — {a.pdf}", file=sys.stderr)
            return 2
        pdf_items, spreads = _pdf_capture(Path(a.pdf), out)
        items = items + pdf_items
    gray = add_grayscale(out, items)
    sheet_files = [i["file"] for i in items if i.get("status") == "ok"
                   and (not i.get("width") or int(i["width"]) == max(widths))]
    sheet = make_sheet(out, sheet_files)
    manifest = build_manifest({"kind": "book", "title": ir.title, "source_hash": ir.source_hash},
                              items, rows=rows, floor_px=floor, widths=widths, grayscale=gray,
                              spreads=spreads, sheet=sheet,
                              extra_failures=(1 if measure_error else 0) + sum(
                                  1 for s in spreads if s.get("status") == "fail"),
                              measure_error=measure_error)
    return _finish(out, manifest)


def _run_deck(a, widths: tuple[int, ...], out: Path) -> int:
    from techdoc_core.render.measure import build_report

    deck = Path(a.deck)
    if not deck.is_file():
        print(f"오류: 덱 IR이 없음 — {deck}", file=sys.stderr)
        return 2
    data = json.loads(deck.read_bytes().decode("utf-8"))
    if not str(data.get("schema", "")).startswith("techdoc-deck/"):
        print(f"오류: 덱 IR 스키마가 다름 — {data.get('schema')!r}", file=sys.stderr)
        return 2
    index = Path(a.web) if a.web else deck.parent / "web" / "index.html"
    picks = select_slides(data.get("slides") or [])
    items = [{"role": p["role"], "slide_id": p["id"], "type": p["type"], "n": p["n"], "width": 1280,
              "file": f"s{p['n']:03d}.png"} for p in picks]
    if not index.is_file():
        items = _fail_all(items, FileNotFoundError(f"웹 덱이 없음: {index}"))
    else:
        try:
            items = _shoot_slides(index, items, out)
        except Exception as e:
            items = _fail_all(items, e)
    gray = add_grayscale(out, items)
    sheet = make_sheet(out, [i["file"] for i in items if i.get("status") == "ok"])
    manifest = build_manifest({"kind": "deck", "title": data.get("title", ""),
                               "source_hash": data.get("source_hash", "")},
                              items, rows=[], floor_px=build_report([])["floor_px"], widths=(1280,),
                              grayscale=gray, sheet=sheet)
    return _finish(out, manifest)


def _finish(out: Path, manifest: dict) -> int:
    path = _write_manifest(out, manifest)
    ok = sum(1 for i in manifest["items"] if i.get("status") == "ok")
    print(f"디자인 검토 캡처: {ok}/{len(manifest['items'])}건 성공 · 펼침면 {len(manifest['spreads'])} · "
          f"흑백 {len(manifest['grayscale'])} · 실패 {manifest['failures']} → {path}")
    for i in manifest["items"]:
        if i.get("status") != "ok":
            print(f"   실패 [{i.get('role', '')}] {i.get('url') or i.get('slide_id') or i.get('page')}: "
                  f"{i.get('error', '')}")
    if manifest["min_text"].get("error"):
        print(f"   실측 실패: {manifest['min_text']['error']}")
    return 1 if manifest["failures"] else 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="디자인 검토용 대표 쪽·장 캡처 (R4)")
    ap.add_argument("--book", help="책 IR 폴더(render/ir)·그 위 폴더·book.json")
    ap.add_argument("--webbook", help="웹북 폴더 (기본: IR 옆 webbook/)")
    ap.add_argument("--pdf", help="책 PDF — 대표 쪽·펼침면 래스터화(선택)")
    ap.add_argument("--deck", help="덱 IR(render/deck/deck.json)")
    ap.add_argument("--web", help="웹 덱 index.html (기본: 덱 IR 옆 web/index.html)")
    ap.add_argument("--out", required=True, help="캡처 폴더")
    ap.add_argument("--widths", help="캡처 너비(px, 콤마) — 기본 책 400,1280 · 덱 1280")
    a = ap.parse_args(argv)
    if bool(a.book) == bool(a.deck):
        print("오류: --book 또는 --deck 중 하나만 필요", file=sys.stderr)
        return 2
    try:
        widths = tuple(int(x) for x in a.widths.split(",")) if a.widths else (
            DEFAULT_WIDTHS if a.book else DECK_WIDTHS)
    except ValueError:
        print(f"오류: --widths는 정수 목록 — {a.widths}", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    return _run_book(a, widths, out) if a.book else _run_deck(a, widths, out)


if __name__ == "__main__":
    sys.exit(main())
