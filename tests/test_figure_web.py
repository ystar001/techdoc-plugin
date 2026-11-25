"""웹 그림 글꼴·크기 토큰 주입 · 좁은 화면 가로 이동 · 그림 글자 실측 (v1.12-c4 — F91 부분 대응).

PDF 쪽 배치·그림별 배율·돌림은 d3 몫이라 이 파일은 F91 웹 부분만 다룬다.
브라우저(Playwright chromium)가 필요한 시험은 없으면 사유를 밝히고 건너뛴다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from techdoc_core.renderers.webbook import ASSETS_DIR, WebbookExporter


def _card(d: Path, cid: str, title: str, body: str) -> None:
    card = {"card_id": cid, "title": title, "sections": {"s1": {"title": "개요", "body": body}}}
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


def _measure(wb, widths=(400, 1280)):
    """측정 — 브라우저가 없으면 사유를 밝히고 건너뛴다."""
    from techdoc_core.render.measure import MeasureUnavailableError, measure_web_figures
    try:
        return measure_web_figures(wb, viewport_widths=widths)
    except MeasureUnavailableError as e:
        pytest.skip(f"브라우저 실측 불가: {e}")


def test_f91_mermaid_init_uses_token_font():
    """mermaid 초기화가 글꼴·크기를 토큰 변수에서 읽고(리터럴 글꼴 이름 없음), 하한 아래로 내리지 않는다."""
    js = (ASSETS_DIR / "webbook.js").read_text(encoding="utf-8")
    assert "--tok-font-body" in js
    assert "--tok-web-size-small" in js
    assert "--tok-web-size-diagram-min" in js
    assert not re.search(r"Malgun|Pretendard|Noto Sans|맑은", js)


def test_f91_fig_box_scrolls_not_scales():
    """그림 상자는 가로 이동이고 축소 규칙(transform: scale·svg max-width:100%)이 없다."""
    css = (ASSETS_DIR / "webbook-reader.css").read_text(encoding="utf-8")
    assert not re.search(r"(?<!text-)transform\s*:\s*scale|\bzoom\s*:", css)
    assert not re.search(r"pre\.mermaid\s+svg\s*\{[^}]*max-width:\s*100%", css)
    m = re.search(r"\.article pre\.mermaid\s*\{[^}]*\}", css)
    assert m and "overflow-x:auto" in m.group(0)
    assert "좌우로" in css  # 좁은 화면에서 가로 이동임을 알린다


def test_f91_webbook_has_scroll_hint_text(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "도표", "```mermaid\ngraph LR; A-->B\n```")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    css = (out / "assets" / "webbook-reader.css").read_text(encoding="utf-8")
    assert "좌우로" in css


def test_f91_figure_report_flags_below_min(tmp_path):
    """단위 시험(브라우저 없이) — 하한 미달만 fail, 보고서 파일 꼴."""
    from techdoc_core.render.measure import FIG_GATE_ID, build_report, write_report

    rows = [{"page": "Part-본문/1.1.html", "fig_id": "fig-1", "viewport": 400, "min_px": 12.0},
            {"page": "Part-본문/1.1.html", "fig_id": "fig-2", "viewport": 400, "min_px": 7.5}]
    rep = build_report(rows, min_px=11.0)
    assert rep["gate"] == FIG_GATE_ID == "PLG-FIG-web_min_text"
    assert rep["verdict"] == "fail" and rep["fail_count"] == 1
    assert [r["fig_id"] for r in rep["items"] if r["status"] == "fail"] == ["fig-2"]
    p = write_report(rep, tmp_path)
    assert p.name == "figure_report.json"
    assert json.loads(p.read_text(encoding="utf-8"))["fail_count"] == 1
    ok = build_report([rows[0]], min_px=11.0)
    assert ok["verdict"] == "pass"
    empty = build_report([], min_px=11.0)
    assert empty["verdict"] == "no-target"


def test_f91_measure_reports_below_min(tmp_path):
    """합성 쪽(브라우저 필요) — 작게 그린 SVG 글자(7px)는 보고되고, 정상 글자는 하한 이상."""
    wb = tmp_path / "wb"
    (wb / "Part").mkdir(parents=True)
    (wb / "Part" / "a.html").write_text(
        '<!doctype html><meta charset="utf-8"><body><main class="article">'
        '<pre class="mermaid" id="big"><svg viewBox="0 0 200 40" width="200" height="40">'
        '<text x="5" y="20" style="font-size:14px">정상</text></svg></pre>'
        '<pre class="mermaid" id="tiny"><svg viewBox="0 0 200 40" width="200" height="40">'
        '<text x="5" y="20" style="font-size:7px">작은 글자</text></svg></pre>'
        '</main></body>', encoding="utf-8")
    rows = _measure(wb)
    got = {(r["fig_id"], r["viewport"]): r["min_px"] for r in rows}
    assert got[("big", 400)] >= 11 and got[("big", 1280)] >= 11
    assert got[("tiny", 400)] < 11 and got[("tiny", 1280)] < 11
    assert all(r["page"] == "Part/a.html" for r in rows)


def test_f91_measure_real_webbook_mermaid_not_scaled_down(tmp_path):
    """실제 웹북(동봉 mermaid)의 좁은 화면(400px)에서도 그림 글자가 하한 이상이고 가로로 이동한다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    nodes = "; ".join(f"N{i}[긴 이름의 노드 {i}] --> N{i + 1}[다음 단계 {i + 1}]" for i in range(8))
    _card(cards, "1.1", "도표", f"```mermaid\ngraph LR; {nodes}\n```")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    rows = _measure(out)
    assert rows, "도표가 실측되지 않았다"
    for r in rows:
        assert r["min_px"] is not None and r["min_px"] >= 11, r


def test_f91_render_measure_flag_writes_report(tmp_path, capsys, monkeypatch):
    """`render --webbook --measure` — 실측 보고서를 쓰고, 웹북 HTML은 --measure 유무와 상관없이 같다."""
    import hashlib
    import sys

    from scripts.render import main

    def run(out: Path, extra: list[str]) -> int:
        monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                          "-o", str(out), "--gate", "off", *extra])
        return main()

    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "도표", "```mermaid\ngraph LR; A-->B\n```")
    plain, measured = tmp_path / "plain", tmp_path / "measured"
    assert run(plain, []) == 0
    rc = run(measured, ["--measure"])
    if rc == 2:
        pytest.skip("브라우저 실측 불가")
    assert rc == 0, capsys.readouterr()
    rep = json.loads((measured / "figure_report.json").read_text(encoding="utf-8"))
    assert rep["gate"] == "PLG-FIG-web_min_text" and rep["verdict"] == "pass"

    def digest(d: Path) -> str:
        h = hashlib.sha256()
        for p in sorted(d.rglob("*.html")):
            h.update(p.relative_to(d).as_posix().encode() + p.read_bytes())
        return h.hexdigest()
    assert digest(plain) == digest(measured)
