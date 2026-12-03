"""검증 F3 — 렌더 사용 흐름(V-17·V-18).

- V-17: 없는 입력 파일·폴더 → 파이썬 추적 없이 경로와 다음 할 일을 담은 한 줄, 종료 2(입력 없음).
- V-18: 기획서 3절에 `webbook`이 있으면 기본 렌더(-i document_final.json)가 다쪽 웹북을 `<출력>/render/webbook/`에
  만든다(조용히 건너뛰지 않음). 단일파일 렌더가 만들지 않는 형식은 까닭을 알린다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

from tests.test_docx_from_ir import _doc_json
from tests.test_plan_enforcement import _plan_without, _render_ns, _techdoc_out


@pytest.mark.parametrize("flag", ["-i", "--cards-dir", "--from-md"])
def test_f3_v17_missing_input_one_line_no_traceback(tmp_path, monkeypatch, capsys, flag):
    from scripts.render import main

    missing = tmp_path / "no_such_dir" / ("document_final.json" if flag == "-i" else "cards")
    monkeypatch.setattr(sys, "argv", ["render", flag, str(missing), "-o", str(tmp_path / "o")])
    assert main() == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err
    lines = [ln for ln in err.splitlines() if ln.strip()]
    assert len(lines) == 1 and "입력" in lines[0] and "없음" in lines[0]
    assert str(missing.resolve()) in lines[0]
    assert not (tmp_path / "o").exists()


def test_f3_v17_invalid_json_one_line(tmp_path, monkeypatch, capsys):
    from scripts.render import main

    bad = tmp_path / "document_final.json"
    bad.write_text("{ 이건 JSON 아님", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(bad), "--formats", "md", "--gate", "off",
                                      "-o", str(tmp_path / "o")])
    assert main() == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err and str(bad.resolve()) in err


def test_f3_v18_plan_webbook_in_default_formats(tmp_path, capsys, approved_plan):
    from scripts import render

    out = _techdoc_out(tmp_path)
    approved_plan(out, outline=True, text=_plan_without(("| pdf | expert | 원본, 배포본 |\n",)))
    ns = _render_ns(input=str(out / "document_final.json"))
    assert render._plan_gate(argparse.ArgumentParser(), ns) is None
    assert ns.formats.split(",")[0] == "webbook" and "html" in ns.formats


def test_f3_v18_single_path_makes_webbook(tmp_path, monkeypatch, capsys):
    from scripts.render import main

    out = tmp_path / "out"
    doc = _doc_json(tmp_path)
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(doc), "--formats", "webbook,md", "--gate", "off",
                                      "-o", str(out)])
    assert main() == 0
    text = capsys.readouterr().out
    index = out / "render" / "webbook" / "index.html"
    assert index.is_file()
    assert "웹북" in text and str(index) in text


def test_f3_r1_i3_webbook_and_pdf_keep_themed_webbook(tmp_path, monkeypatch, capsys):
    """리뷰 I-3 — webbook·pdf를 함께 만들 때 PDF용 중립 웹북이 테마 웹북(render/webbook/)을 덮지 않는다."""
    from scripts import render

    seen = {}

    def fake_book_pdf(ap, args, exporter, wb_dir, out=None, meta=None):
        seen["dir"] = Path(wb_dir)
        return 0

    monkeypatch.setattr(render, "_book_pdf", fake_book_pdf)
    out = tmp_path / "out"
    doc = _doc_json(tmp_path)
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(doc), "--formats", "webbook,pdf", "--theme", "green",
                                      "--gate", "off", "-o", str(out)])
    assert render.main() == 0
    text = capsys.readouterr().out
    css = (out / "render" / "webbook" / "assets" / "webbook.css").read_text(encoding="utf-8")
    assert "#147646" in css  # green 그대로
    assert "green 테마" in text and "쪽" in text
    assert seen["dir"] == out / "render" / render.PRINT_WEBBOOK_DIR
    assert (seen["dir"] / "index.html").is_file()


def test_f3_v18_unsupported_format_explained(tmp_path, monkeypatch, capsys):
    from scripts.render import main

    out = tmp_path / "out"
    doc = _doc_json(tmp_path)
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(doc), "--formats", "md,pptx", "--gate", "off",
                                      "-o", str(out)])
    assert main() == 0
    err = capsys.readouterr().err
    assert "pptx" in err and "/techdoc-deck" in err


def test_f3_v18_docs_describe_order():
    cmd = Path(__file__).resolve().parents[1] / "commands"
    for name in ("techdoc-render.md", "techdoc.md"):
        t = (cmd / name).read_text(encoding="utf-8")
        assert "완성 원고에서" in t, name
        sec = t.split("완성 원고에서", 1)[1]
        i = [sec.index(k) for k in ("render/webbook", "--pdf", "--ir", "/techdoc-deck")]
        assert i == sorted(i), name
