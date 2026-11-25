"""웹 그림 글자 실측 (v1.12-c4 — F91 웹 부분).

만든 웹북의 도표(mermaid)·차트 SVG를 실제 브라우저(Playwright chromium)로 열어, 그림마다
화면에 보이는 가장 작은 글자 크기(px)를 잰다. 하한(`web.size.diagram_min`) 아래면 fail로 보고한다 —
글자를 줄여 숨기거나 지우지 않는다. 측정은 보고서일 뿐 HTML 출력에는 들어가지 않는다(결정성 보존).

보고서 `figure_report.json`은 게이트 `PLG-FIG-web_min_text`(새 게이트 번호를 만들지 않고 V80 계열의
화면 측 보고)로 읽는다. 브라우저가 없으면 `MeasureUnavailableError`을 던진다(조용히 통과시키지 않는다).
"""
from __future__ import annotations

import json
from pathlib import Path

FIG_GATE_ID = "PLG-FIG-web_min_text"
REPORT_NAME = "figure_report.json"
_EPS = 0.01  # 소수 반올림 여유(px)

_MEASURE_JS = """
async () => {
  const figs = Array.from(document.querySelectorAll('pre.mermaid, figure.chart-fig'));
  if (!figs.length) return [];
  const t0 = Date.now();
  const settled = (f) => f.querySelector('svg') || (f.nextElementSibling &&
    f.nextElementSibling.classList.contains('diagram-error'));
  while (Date.now() - t0 < 15000 && !figs.every(settled)) {
    await new Promise(r => setTimeout(r, 100));
  }
  await new Promise(r => setTimeout(r, 150));
  const out = [];
  figs.forEach((f, i) => {
    const svg = f.querySelector('svg');
    let id = f.id || (svg && svg.id) || ('fig-' + (i + 1));
    if (!svg || svg.getAttribute('aria-roledescription') === 'error') {
      out.push({fig_id: id, min_px: null, note: '그림을 그리지 못했다'});
      return;
    }
    let min = null;
    const take = (el, ctmEl) => {
      const m = ctmEl.getScreenCTM();
      if (!m) return;
      const px = parseFloat(getComputedStyle(el).fontSize) * Math.abs(m.a);
      if (isFinite(px) && px > 0 && (min === null || px < min)) min = px;
    };
    svg.querySelectorAll('text').forEach(el => {
      if ((el.textContent || '').trim()) take(el, el);
    });
    svg.querySelectorAll('foreignObject').forEach(fo => {
      const w = document.createTreeWalker(fo, NodeFilter.SHOW_TEXT);
      let n;
      while ((n = w.nextNode())) {
        if ((n.nodeValue || '').trim() && n.parentElement) take(n.parentElement, fo);
      }
    });
    out.push({fig_id: id, min_px: min === null ? null : Math.round(min * 100) / 100});
  });
  return out;
}
"""


class MeasureUnavailableError(RuntimeError):
    """Playwright·chromium이 없어 잴 수 없다."""


def _diagram_min_px() -> float:
    from techdoc_core.design.tokens import load_tokens
    return float(load_tokens().px("web.size.diagram_min"))


def measure_web_figures(webbook_dir, viewport_widths=(400, 1280)) -> list[dict]:
    """웹북 폴더의 쪽마다 그림의 가장 작은 글자 크기를 잰다 → [{page, fig_id, viewport, min_px}].

    글자가 없거나 그리지 못한 그림은 min_px=None. 쪽·너비·그림 순서가 정해져 있어 결과 순서가 같다.
    """
    root = Path(webbook_dir).resolve()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise MeasureUnavailableError("playwright가 설치되어 있지 않다 (pip install playwright)") from e
    pages = sorted(p for p in root.rglob("*.html")
                   if "assets" not in p.relative_to(root).parts)
    rows: list[dict] = []
    pw = sync_playwright().start()
    try:
        try:
            browser = pw.chromium.launch()
        except Exception as e:
            raise MeasureUnavailableError(f"chromium을 띄우지 못했다 ({e}) — playwright install chromium") from e
        try:
            for path in pages:
                rel = path.relative_to(root).as_posix()
                for w in viewport_widths:
                    page = browser.new_page(viewport={"width": int(w), "height": 900})
                    try:
                        page.goto(path.as_uri())
                        for r in page.evaluate(_MEASURE_JS):
                            rows.append({"page": rel, "fig_id": r["fig_id"], "viewport": int(w),
                                         "min_px": r["min_px"]})
                    finally:
                        page.close()
        finally:
            browser.close()
    finally:
        pw.stop()
    return rows


def build_report(rows: list[dict], min_px: float | None = None) -> dict:
    """실측 행 → 보고서. 하한 미달은 `status: fail`, 글자가 없는 그림은 `unmeasured`(실패 아님)."""
    floor = _diagram_min_px() if min_px is None else float(min_px)
    items = []
    for r in rows:
        v = r["min_px"]
        status = "unmeasured" if v is None else ("fail" if v < floor - _EPS else "pass")
        items.append({**r, "status": status})
    fails = sum(1 for i in items if i["status"] == "fail")
    measured = sum(1 for i in items if i["status"] != "unmeasured")
    verdict = "fail" if fails else ("pass" if measured else "no-target")
    return {"gate": FIG_GATE_ID, "verdict": verdict, "floor_px": floor, "fail_count": fails,
            "figure_count": len(items), "items": items}


def write_report(report: dict, out_dir) -> Path:
    path = Path(out_dir) / REPORT_NAME
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def summary_lines(report: dict) -> list[str]:
    lines = [f"그림 글자 실측({report['gate']}): {report['verdict']} — 그림 {report['figure_count']}개, "
             f"하한 {report['floor_px']:g}px 미달 {report['fail_count']}개"]
    for i in report["items"]:
        if i["status"] == "fail":
            lines.append(f"  - {i['page']} · {i['fig_id']} · 화면 {i['viewport']}px: "
                         f"가장 작은 글자 {i['min_px']}px")
    return lines
