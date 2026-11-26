"""`deck_render_check` — 덱 렌더 실측: PowerPoint 렌더 넘침·웹 덱 넘침·확인용 모음 이미지 (v1.12-h4, 결정 E23-1).

사용법:
    python -m scripts.deck_render_check <deck.pptx> [--png] [--limit 6.9] [--sheet [N]]
        [--report-dir <덱 폴더>] [--deck-json <deck.json>]
    python -m scripts.deck_render_check --web <render/deck/web/index.html> [--report-dir <덱 폴더>]

- PPTX: 발표 생성기 `render_check.py` 그대로 — PowerPoint(COM)로 열어 장마다 실제 그려진 글자·표의 아래 끝이 본문
  영역(기본 6.9in) 밖인지 잰다. `--png`는 장마다 PNG(`<이름>_png/sNNN.png`, 1600x900).
  **Windows·PowerPoint가 있을 때만** 돈다 — pywin32가 없거나 Windows가 아니거나 PowerPoint를 띄우지 못하면
  「건너뜀」을 보고한다(실패 아님, 종료 0).
- PowerPoint 정리(원본 안전 동작): 오류가 나도 프레젠테이션을 닫고 PowerPoint를 끝낸다. 다른 프레젠테이션이 열려
  있으면 끄지 않는다. Quit 뒤에도 프로세스가 남으면 **이 실행이 새로 띄운 프로세스(실행 전에 없던 PID)만** 끈다.
- `--sheet [N]`: 발표 생성기 `contact_sheet.py` 흡수 — PNG를 N장(기본 12)씩 모은 `_sheet_NN.png`(`--png` 포함).
- `--web`: 웹 덱(`html_deck`)을 브라우저로 열어 장마다 `scrollHeight > clientHeight`(`html_deck.measure_overflow`,
  Playwright 선택 의존성 — 없으면 건너뜀).
- `--report-dir`: 덱 폴더의 `overflow_report.json`에 출처(`pptx`·`web`)별로 싣는다 — qc V97이 읽는다(넘침 = 막음).
  덱 IR 지문은 `--deck-json`(없으면 덱 폴더의 deck.json)에서. PPTX 장 번호는 덱 IR 장 수와 같을 때 장 id로 바꾼다.

종료 코드: 0(넘침이 있어도 — 판정은 qc V97) · 2 입력 없음. LLM 0회.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from scripts._cli_utf8 import ensure_utf8_streams

__all__ = ["RenderCheck", "cleanup_new_pids", "contact_sheet", "main", "ppt_pids", "render_check",
           "web_check"]

SKIPPED = "건너뜀"


@dataclass
class RenderCheck:
    status: str  # ok · 건너뜀
    items: list[dict] = field(default_factory=list)
    reason: str = ""
    png_dir: Path | None = None
    slides: int = 0


def ppt_pids() -> set[int]:
    """떠 있는 PowerPoint 프로세스 PID(Windows tasklist). Windows가 아니면 빈 집합."""
    if sys.platform != "win32":
        return set()
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq POWERPNT.EXE", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(ln.split('","')[1]) for ln in out.splitlines() if ln.startswith('"POWERPNT')}


def _sleep(sec: float) -> None:
    time.sleep(sec)


def _kill(pid: int) -> None:
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)


def cleanup_new_pids(before: set[int], tries: int = 10) -> None:
    """Quit 뒤에도 남은, 이번에 띄운 프로세스(실행 전에 없던 PID)만 정리 — 원래 떠 있던 PowerPoint는 두고."""
    for _ in range(tries):
        if not ppt_pids() - before:
            return
        _sleep(0.5)
    for pid in sorted(ppt_pids() - before):
        _kill(pid)


def _load_com():
    """(pythoncom, win32com.client) — Windows·pywin32가 아니면 ImportError."""
    if sys.platform != "win32":
        raise ImportError("Windows가 아님")
    import pythoncom
    import win32com.client

    return pythoncom, win32com.client


def render_check(pptx: str | Path, *, png: bool = False, limit: float = 6.9,
                 slide_ids: list[str] | None = None) -> RenderCheck:
    """PowerPoint로 덱을 열어 장마다 그려진 글·표의 아래 끝이 `limit`(in)을 넘는지. COM이 없으면 건너뜀."""
    try:
        pythoncom, client = _load_com()
    except ImportError as e:
        return RenderCheck(SKIPPED, reason=f"PowerPoint COM 없음 — {e}")
    f = os.path.abspath(pptx)
    od = Path(os.path.splitext(f)[0] + "_png")
    before = ppt_pids()
    pythoncom.CoInitialize()
    app = pres = sl = sh = None
    bad: list[dict] = []
    others = False
    count = 0
    try:
        try:
            app = client.Dispatch("PowerPoint.Application")
        except Exception as e:  # PowerPoint가 설치돼 있지 않음
            return RenderCheck(SKIPPED, reason=f"PowerPoint를 띄우지 못함 — {type(e).__name__}")
        pres = app.Presentations.Open(f, ReadOnly=True, WithWindow=False)
        count = pres.Slides.Count
        for i in range(1, count + 1):
            sl = pres.Slides(i)
            if png:
                od.mkdir(parents=True, exist_ok=True)
                sl.Export(str(od / f"s{i:03}.png"), "PNG", 1600, 900)
            for sh in sl.Shapes:
                top = sh.Top / 72
                if top > 6.9 or top < 0.3:
                    continue
                if sh.HasTable:
                    bottom = top + sh.Height / 72
                elif sh.HasTextFrame and sh.TextFrame2.HasText:
                    bottom = top + sh.TextFrame2.TextRange.BoundHeight / 72
                else:
                    continue
                if bottom > limit:
                    text = sh.TextFrame2.TextRange.Text[:40] if sh.HasTextFrame else "TABLE"
                    bad.append({"n": i, "bottom": round(bottom, 2), "text": text})
    finally:
        sl = sh = None  # COM 참조를 먼저 놓아야 Quit가 프로세스를 끝낸다
        try:
            if pres is not None:
                pres.Close()
        except Exception:
            pass
        pres = None
        try:
            if app is not None:
                others = app.Presentations.Count > 0  # 다른 작업이 PowerPoint를 쓰고 있으면 끄지 않는다
                if not others:
                    app.Quit()
        except Exception:
            pass
        app = None
        pythoncom.CoUninitialize()
        if not others:
            cleanup_new_pids(before)
    ids = slide_ids if slide_ids is not None and len(slide_ids) == count else None
    items = [{"slide_id": ids[b["n"] - 1] if ids else f"#{b['n']}", "n": b["n"],
              "msg": f"본문 영역 아래로 넘침 {b['bottom']}in > {limit}in: {b['text']}"} for b in bad]
    return RenderCheck("ok", items, png_dir=od if png else None, slides=count)


def contact_sheet(png_dir: str | Path, per: int = 12) -> list[Path]:
    """렌더 PNG 폴더(sNNN.png)를 `per`장씩 모은 확인용 이미지 `_sheet_NN.png` (원본 contact_sheet 그대로)."""
    from PIL import Image, ImageDraw

    d = Path(png_dir)
    fs = sorted(d.glob("s*.png"))
    w, h = 800, 450
    out: list[Path] = []
    for k in range(0, len(fs), per):
        grp = fs[k:k + per]
        cols = 3
        rows = (len(grp) + 2) // 3
        im = Image.new("RGB", (cols * w + (cols + 1) * 8, rows * h + (rows + 1) * 8), "#888")
        for i, f in enumerate(grp):
            t = Image.open(f).convert("RGB").resize((w, h))
            x = 8 + (i % 3) * (w + 8)
            y = 8 + (i // 3) * (h + 8)
            im.paste(t, (x, y))
            ImageDraw.Draw(im).text((x + 6, y + 6), f.name, fill="red")
        p = d / f"_sheet_{k // per + 1:02d}.png"
        im.save(p)
        out.append(p)
    return out


def web_check(index_html: str | Path) -> RenderCheck:
    """웹 덱 넘침 실측 — Playwright가 없으면 건너뜀."""
    from techdoc_core.deck.checks import items_from_web

    try:
        from techdoc_core.deck.html_deck import measure_overflow

        measured = measure_overflow(index_html)
    except ImportError as e:
        return RenderCheck(SKIPPED, reason=f"Playwright 없음 — {e}")
    return RenderCheck("ok", items_from_web(measured), slides=len(measured))


def _ir(deck_json: Path | None) -> tuple[str, list[str] | None]:
    from techdoc_core.deck.checks import ir_digest

    if deck_json is None or not deck_json.is_file():
        return "", None
    raw = deck_json.read_bytes()
    try:
        ids = [str(s.get("id", "")) for s in json.loads(raw.decode("utf-8")).get("slides") or []]
    except (ValueError, AttributeError):
        ids = None
    return ir_digest(raw), ids


def _report(res: RenderCheck, what: str) -> None:
    if res.status == SKIPPED:
        print(f"{what}: {SKIPPED} — {res.reason}")
        return
    print(f"{what}: 넘침 {len(res.items)}건 (장 {res.slides})" + (f" · PNG {res.png_dir}" if res.png_dir else ""))
    for it in res.items:
        print(f"   [{it['slide_id']}] {it['msg']}")


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="덱 렌더 실측 — PowerPoint·웹 넘침 (결정적 판정은 qc V97)")
    ap.add_argument("deck", nargs="?", help="덱 .pptx")
    ap.add_argument("--png", action="store_true", help="장마다 PNG로 내보내기")
    ap.add_argument("--limit", type=float, default=6.9, help="본문 영역 아래 끝(in, 기본 6.9)")
    ap.add_argument("--sheet", nargs="?", type=int, const=12, help="PNG를 N장(기본 12)씩 모은 확인 이미지")
    ap.add_argument("--web", help="웹 덱 index.html — 장마다 scrollHeight 실측")
    ap.add_argument("--report-dir", help="넘침 보고(overflow_report.json)를 쓸 덱 폴더")
    ap.add_argument("--deck-json", help="덱 IR(deck.json) — 지문·장 id (기본: 덱 폴더의 deck.json)")
    a = ap.parse_args(argv)
    if not a.deck and not a.web:
        print("오류: 덱 .pptx 또는 --web index.html이 필요", file=sys.stderr)
        return 2
    for p in (a.deck, a.web):
        if p and not Path(p).is_file():
            print(f"오류: 파일이 없음 — {p}", file=sys.stderr)
            return 2
    report_dir = Path(a.report_dir) if a.report_dir else None
    deck_json = Path(a.deck_json) if a.deck_json else (report_dir / "deck.json" if report_dir else None)
    digest, ids = _ir(deck_json)
    from techdoc_core.deck.checks import write_overflow_report

    if a.deck:
        res = render_check(a.deck, png=bool(a.png or a.sheet), limit=a.limit, slide_ids=ids)
        _report(res, "PowerPoint 렌더")
        if a.sheet and res.png_dir is not None and res.status == "ok":
            for p in contact_sheet(res.png_dir, a.sheet):
                print(f"   {p}")
        if report_dir is not None:
            write_overflow_report(report_dir, "pptx", res.items, status=res.status, reason=res.reason,
                                  digest=digest)
    if a.web:
        res = web_check(a.web)
        _report(res, "웹 덱")
        if report_dir is not None:
            write_overflow_report(report_dir, "web", res.items, status=res.status, reason=res.reason,
                                  digest=digest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
