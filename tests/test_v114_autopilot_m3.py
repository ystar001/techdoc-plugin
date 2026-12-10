"""v1.14 측정 3 — 별첨 그림 경로(출력 폴더 기준)·그림 빠짐이면 render 미완·편집 남은 지적 알림.

고정물은 새로 지은 중립 문장·가짜 id만.
"""
from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path

from scripts.autopilot import commands, done

PLUGIN = Path(__file__).resolve().parents[1]
# 1x1 PNG
_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _j(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _appendix_card(out: Path, fig: str) -> None:
    """별첨 카드 하나 — figures path는 출력 폴더 기준(deepdive가 `$OUTPUT_DIR/figures/`에 그린다)."""
    _j(out / "cards" / "A.1.L1_card.json", {
        "card_id": "A.1.L1", "parent_id": "A.1", "type": "tech", "title": "예시 별첨",
        "sections": {"overview": {"title": "개요", "body": "예시 장치의 구성을 그림 A.1-1로 보인다."}},
        "figures": [{"path": fig, "caption": "그림 A.1-1. 예시 구성"}]})


def _render(out: Path, formats: str) -> int:
    from unittest import mock

    from scripts import render

    argv = ["render", "--cards-dir", str(out / "cards"), "-o", str(out), "--formats", formats,
            "--gate", "off", "--title", "예시 보고서"]
    with mock.patch("sys.argv", argv):
        return render.main()


def test_ir_finds_figure_relative_to_output_dir(tmp_path):
    from techdoc_core.render.ir import assemble_ir_from_cards, missing_images

    out = tmp_path / "out"
    (out / "figures").mkdir(parents=True)
    (out / "figures" / "A.1_fig.png").write_bytes(_PNG)
    _appendix_card(out, "figures/A.1_fig.png")
    book = assemble_ir_from_cards(out / "cards")
    assert any(name.endswith("A.1_fig.png") for name in book.assets)
    assert missing_images(book) == []


def test_html_and_webbook_carry_output_relative_figure(tmp_path):
    out = tmp_path / "out"
    (out / "figures").mkdir(parents=True)
    (out / "figures" / "A.1_fig.png").write_bytes(_PNG)
    _appendix_card(out, "figures/A.1_fig.png")
    assert _render(out, "html,webbook,md") == 0
    html = next(out.glob("*_[0-9]*.html")).read_text(encoding="utf-8")
    assert "data:image/png;base64" in html or "A.1_fig.png" in html
    wb = out / "render" / "webbook"
    srcs = [m for p in wb.rglob("*.html") for m in re.findall(r'<img[^>]+src="([^"]+)"', p.read_text("utf-8"))
            if "A.1_fig" in m]
    assert srcs
    for p in wb.rglob("*.html"):
        for src in re.findall(r'<img[^>]+src="([^"]+)"', p.read_text(encoding="utf-8")):
            if "A.1_fig" in src and not src.startswith("data:"):
                assert (p.parent / src).resolve().is_file(), src  # 링크가 맞음
    rep = json.loads((out / "render" / "render_report.json").read_text(encoding="utf-8"))
    assert rep["missing_figures"] == []


def test_missing_figure_recorded_and_render_not_done(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _appendix_card(out, "figures/없는_그림.png")
    started = 1000.0
    assert _render(out, "md") == 0  # 사용자 렌더 종료 코드는 그대로
    rep = json.loads((out / "render" / "render_report.json").read_text(encoding="utf-8"))
    assert rep["missing_figures"] and "없는_그림.png" in rep["missing_figures"][0]
    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats", lambda o, project=None: ("md",))
    ok, why = done.stage_done(out, "render", {"stage_started": {"render": started}})
    assert not ok and "그림 파일 없음" in why and "없는_그림.png" in why


def test_render_done_ignores_report_older_than_stage(tmp_path, monkeypatch):
    out = tmp_path
    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats", lambda o, project=None: ("md",))
    md = out / "예시_202612110000.md"
    md.write_text("x", encoding="utf-8")
    rep = out / "render" / "render_report.json"
    _j(rep, {"missing_figures": ["A.1: figures/x.png"]})
    os.utime(rep, (500, 500))
    assert done.stage_done(out, "render", {"stage_started": {"render": 1000.0}})[0]


def test_figure_path_rule_written_in_docs():
    conv = (PLUGIN / "prompts" / "_shared" / "card_layout_conventions.md").read_text(encoding="utf-8")
    deep = (PLUGIN / "commands" / "techdoc-deepdive.md").read_text(encoding="utf-8")
    for text in (conv, deep):
        assert "출력 폴더 기준" in text


# ── 편집 남은 지적 ──

def test_user_steps_edit_remaining(tmp_path, monkeypatch):
    monkeypatch.setattr("techdoc_core.plan.gate.plan_render_formats", lambda *a, **k: ())
    _j(tmp_path / "edit" / "edit_result_r1.json", {"remaining": ["A-01"]})
    _j(tmp_path / "edit" / "edit_result_r2.json", {"remaining": ["A-01", "A-02", "B-03"]})
    lines = commands.user_steps(tmp_path)
    assert any("편집 남은 지적 3건" in ln and 'cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.edit_check' in ln
               and "--report" in ln for ln in lines)
    _j(tmp_path / "edit" / "edit_result_r2.json", {"remaining": []})
    assert not any("편집 남은 지적" in ln for ln in commands.user_steps(tmp_path))


def test_single_html_missing_figure_warned_once(tmp_path, capsys):
    out = tmp_path / "out"
    _appendix_card(out, "figures/없는_그림.png")
    assert _render(out, "html") == 0
    err = capsys.readouterr().err
    assert err.count("없는_그림.png") == 1
