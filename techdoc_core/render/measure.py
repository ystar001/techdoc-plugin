"""그림 글자 실측 — 웹(v1.12-c4)·PDF 배치 판단(v1.12-d3 `place_figures`) (F91).

만든 웹북의 도표(mermaid)·차트 SVG를 실제 브라우저(Playwright chromium)로 열어, 그림마다
화면에 보이는 가장 작은 글자 크기(px)를 잰다. 하한(`web.size.diagram_min`) 아래면 fail로 보고한다 —
글자를 줄여 숨기거나 지우지 않는다. 측정은 보고서일 뿐 HTML 출력에는 들어가지 않는다(결정성 보존).

보고서 `figure_report.json`은 게이트 `PLG-FIG-web_min_text`(새 게이트 번호를 만들지 않고 V80 계열의
화면 측 보고)로 읽는다. 브라우저가 없으면 `MeasureUnavailableError`을 던진다(조용히 통과시키지 않는다).
"""
from __future__ import annotations

import contextlib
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


@contextlib.contextmanager
def browser_session():
    """Playwright chromium 한 번 띄워 `browser`를 내주고 끝나면 닫는다. 없으면 `MeasureUnavailableError`.

    웹 실측(`measure_web_figures`)과 디자인 검토 캡처(`scripts.qc_capture`)가 같은 기동 경로를 쓴다.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise MeasureUnavailableError("playwright가 설치되어 있지 않다 (pip install playwright)") from e
    pw = sync_playwright().start()
    try:
        try:
            browser = pw.chromium.launch()
        except Exception as e:
            raise MeasureUnavailableError(f"chromium을 띄우지 못했다 ({e}) — playwright install chromium") from e
        try:
            yield browser
        finally:
            browser.close()
    finally:
        pw.stop()


def measure_web_figures(webbook_dir, viewport_widths=(400, 1280), pages=None) -> list[dict]:
    """웹북 폴더의 쪽마다 그림의 가장 작은 글자 크기를 잰다 → [{page, fig_id, viewport, min_px}].

    글자가 없거나 그리지 못한 그림은 min_px=None. 쪽·너비·그림 순서가 정해져 있어 결과 순서가 같다.
    `pages`(웹북 폴더 기준 상대 주소 목록)를 주면 그 쪽만 잰다(없는 쪽은 건너뜀 — 호출처가 따로 알린다).
    """
    root = Path(webbook_dir).resolve()
    if pages is None:
        paths = sorted(p for p in root.rglob("*.html") if "assets" not in p.relative_to(root).parts)
    else:
        paths = [root / u for u in sorted(set(pages)) if (root / u).is_file()]
    rows: list[dict] = []
    with browser_session() as browser:
        for path in paths:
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


# ── PDF 그림 배치 (v1.12-d3 — F91 PDF 부분) ─────────────────────────
# 1회차 인쇄에서 그림마다 잰 값(인쇄된 최소 글자 pt·그림 내용 크기 pt·캡션 높이 pt)으로 놓을 자리를 정한다.
# 흐름(판면 폭·그림 높이 상한 안)에서 하한(`print.size.min`)을 지키면 흐름, 아니면 90° 돌림(판면을 눕혀
# 한 쪽)·한 쪽(세로 판면 전체) 가운데 지키는 자리 — 둘 다 되면 바로 선 한 쪽. 어디서도 못 지키면 흐름
# 그대로 두고 실패로 보고한다 —
# 글자를 줄이거나 그림을 쪼개 맞추지 않는다. 한 쪽·돌림 상자는 판면 x FIG_PAGE_FILL(반올림 오차로
# 쪽이 넘지 않게 남기는 몫 — 구조 비율이지 디자인 값이 아니다).
PLACEMENTS = ("flow", "rotate90", "own_page")
FIG_PAGE_FILL = 0.97
_PT_EPS = 0.005


def predict_figure(m: dict, tokens) -> dict:
    """그림 한 개의 자리별 예상 최소 글자(pt) — {flow, rotate90, own_page}.

    m: {min_pt, w_pt, h_pt, cap_h_pt} — 1회차(흐름) 실측. 내용 크기(w·h)를 새 상자에 맞춰 넣을 때의
    배율 = min(상자 폭/w, 상자 높이/h). 글자가 없거나 크기를 못 쟀으면 흐름 값만.
    """
    flow = m.get("min_pt")
    w, h = float(m.get("w_pt") or 0), float(m.get("h_pt") or 0)
    if flow is None or w <= 0 or h <= 0:
        return {"flow": flow}
    tw = tokens.pt("print.page.text_width")
    th = tokens.pt("print.page.text_height") * FIG_PAGE_FILL
    cap = float(m.get("cap_h_pt") or 0)
    rot = min(th / w, max(tw - cap, 0) / h)  # 돌린 상자: 폭 = 판면 높이, 높이 = 판면 폭 - 캡션
    own = min(tw / w, max(th - cap, 0) / h)
    return {"flow": flow, "rotate90": round(flow * rot, 2), "own_page": round(flow * own, 2)}


def place_figures(measures: list[dict], tokens) -> dict[str, str]:
    """1회차 실측 → {그림 id: flow | rotate90 | own_page}. 하한 미달이 어디서도 안 풀리면 flow(그대로)."""
    floor = tokens.pt("print.size.min")
    out: dict[str, str] = {}
    for m in measures:
        p = predict_figure(m, tokens)
        choice = "flow"
        if p["flow"] is not None and p["flow"] < floor - _PT_EPS:
            ok = [alt for alt in ("own_page", "rotate90")
                  if p.get(alt) is not None and p[alt] >= floor - _PT_EPS]
            if ok:  # 둘 다 되면 바로 선 한 쪽(돌리지 않아도 읽힌다)
                choice = ok[0]
        out[m["fig"]] = choice
    return out


def place_tables(measures: list[dict], tokens) -> dict[str, str]:
    """판면보다 넓은 표(1회차 실측) → {표 id: rotate90 | wrap} (검증 V-01).

    m: {table, width, rot_w, rot_h} — px. 돌린 상자(폭 = 판면 높이 x FIG_PAGE_FILL, 높이 = 판면 폭)에
    들어가면 그 표만 90° 돌린 한 쪽, 안 들어가면(행이 많음) 그 표만 칸 안 끊기를 허용한다(경고).
    표를 줄이거나 행을 잘라 맞추지 않는다 — 돌린 표는 쪽을 넘겨 이어질 수 없어 한 쪽에 드는 표만 돌린다.
    """
    tw = tokens.px("print.page.text_width")
    box = tokens.px("print.page.text_height") * FIG_PAGE_FILL
    tol = tokens.px("print.check.width_tolerance") + 1  # 1 = 상자 폭을 px로 맞출 때의 반올림 몫
    out: dict[str, str] = {}
    for m in measures:
        fits = (float(m.get("rot_w") or 0) <= box + tol and 0 < float(m.get("rot_h") or 0) <= tw)
        out[m["table"]] = "rotate90" if fits else "wrap"
    return out


def below_small(figures: list[dict], tokens) -> list[str]:
    """그림 글자가 `print.size.small`(그림·표 글자 단계) 미만인 그림 id — 측정 목록(실패 아님)."""
    small = tokens.pt("print.size.small")
    return [f["fig"] for f in figures
            if f.get("min_pt") is not None and f["min_pt"] < small - _PT_EPS]


def below_min(final: list[dict], pass1: dict[str, dict], placements: dict[str, str],
              tokens) -> list[dict]:
    """마지막 인쇄 실측에서 하한 미달 그림 → 실패 목록(자리·잰 값·하한·얻을 수 있던 최댓값)."""
    floor = tokens.pt("print.size.min")
    out = []
    for f in final:
        v = f.get("min_pt")
        if v is None or v >= floor - _PT_EPS:
            continue
        pred = predict_figure(pass1.get(f["fig"], f), tokens)
        best_at, best = max(((k, pred[k]) for k in PLACEMENTS if pred.get(k) is not None),
                            key=lambda kv: kv[1], default=("flow", v))
        out.append({"fig": f["fig"], "page": f.get("page"), "unit": f.get("unit", ""),
                    "placement": placements.get(f["fig"], "flow"), "min_pt": v,
                    "floor_pt": floor, "best_pt": best, "best_placement": best_at})
    return out


def summary_lines(report: dict) -> list[str]:
    lines = [f"그림 글자 실측({report['gate']}): {report['verdict']} — 그림 {report['figure_count']}개, "
             f"하한 {report['floor_px']:g}px 미달 {report['fail_count']}개"]
    for i in report["items"]:
        if i["status"] == "fail":
            lines.append(f"  - {i['page']} · {i['fig_id']} · 화면 {i['viewport']}px: "
                         f"가장 작은 글자 {i['min_px']}px")
    return lines
