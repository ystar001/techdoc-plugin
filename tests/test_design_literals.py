"""렌더러 디자인 값은 토큰에서만 — 리터럴 lint (v1.12-a3, F92)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from scripts.check_design_literals import DEFAULT_TARGETS, Hit, scan

PLUGIN = Path(__file__).resolve().parent.parent


def _py(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_f92_no_design_literals_in_renderers():
    """F92 — 대상 렌더러 5파일에 디자인 값 리터럴 0 (값은 토큰 파일에만)."""
    names = {Path(t).name for t in DEFAULT_TARGETS}
    assert names == {"webbook.py", "webbook_cover.py", "html_renderer.py",
                     "docx_export.py", "pdf_export.py"}
    hits = scan([PLUGIN / t for t in DEFAULT_TARGETS])
    assert hits == [], "\n".join(f"{h.file}:{h.line}: {h.literal}" for h in hits)


def test_scan_finds_each_literal_kind(tmp_path):
    src = _py(tmp_path, "r.py", (
        'CSS = """\n'
        'a{color:#1a2b3c;border:1px solid red}\n'
        'b{box-shadow:0 0 4px rgba(0,0,0,.5)}\n'
        '"""\n'
        'from docx.shared import Pt, RGBColor\n'
        'x = Pt(12)\n'
        'y = RGBColor(0x1B, 0x3A, 0x5C)\n'
        'm = {"top": "25mm"}\n'
    ))
    hits = scan([src])
    got = {(h.line, h.literal) for h in hits}
    assert (2, "#1a2b3c") in got
    assert (2, "1px") in got
    assert (3, "4px") in got and (3, "rgba(") in got
    assert (6, "Pt(1") in got
    assert (7, "RGBColor(") in got
    assert (8, "25mm") in got
    assert all(isinstance(h, Hit) and h.file == str(src) for h in hits)


def test_scan_ignores_comments_names_and_structural_values(tmp_path):
    src = _py(tmp_path, "r.py", (
        '# 주석 속 #abcdef 와 12px 는 대상 아님\n'
        'h2px = 1\n'
        'w = "100%"\n'
        'z = "0"\n'
        'href = f"#{anchor}"\n'
        'fn = "#fnref-1"\n'
        'v = "var(--tok-web-line-hair)"\n'
        'p = Pt(tokens.pt("print.size.body"))\n'
        'c = RGBColor.from_string("1B3A5C")\n'
    ))
    assert scan([src]) == []


def test_scan_allow_comment_needs_reason(tmp_path):
    src = _py(tmp_path, "r.py", (
        'a = "1px"  # design-literal-ok: 머리카락 선 — 구조값\n'
        'b = "2px"  # design-literal-ok:\n'
        'CSS = """\n'
        'x{width:3px} /* design-literal-ok: 마스크 */\n'
        'y{width:4px}\n'
        '"""\n'
    ))
    got = {h.literal for h in scan([src])}
    assert got == {"2px", "4px"}


def test_scan_skips_token_files_themes_and_tests(tmp_path):
    tok = _py(tmp_path, "bundles/core/tokens_cover.yaml", "value: '#0b2545'\n")
    theme = _py(tmp_path, "bundles/core/themes/light.yaml", "value: '#fff'\n")
    test = _py(tmp_path, "tests/test_x.py", 'a = "#abcdef"\n')
    other = _py(tmp_path, "assets/x.css", "a{color:#abcdef}\n")
    hits = scan([tok, theme, test, other])
    assert [(Path(h.file).name, h.literal) for h in hits] == [("x.css", "#abcdef")]


def test_cli_exit_codes(tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    good = _py(tmp_path, "g.py", 'a = "var(--x)"\n')
    bad = _py(tmp_path, "b.py", 'a = "#abcdef"\n')
    run = [sys.executable, "-m", "scripts.check_design_literals"]
    r0 = subprocess.run([*run, str(good)], capture_output=True, text=True, encoding="utf-8",
                        env=env, cwd=PLUGIN)
    r1 = subprocess.run([*run, str(bad)], capture_output=True, text=True, encoding="utf-8",
                        env=env, cwd=PLUGIN)
    assert r0.returncode == 0, r0.stderr
    assert r1.returncode == 1 and "#abcdef" in r1.stdout
    rd = subprocess.run(run, capture_output=True, text=True, encoding="utf-8", env=env, cwd=PLUGIN)
    assert rd.returncode == 0, rd.stdout + rd.stderr  # 기본 대상 = 렌더러 5파일


def test_new_tokens_have_why_and_identity_outside_core_file():
    """새 토큰(web.*·cover.*·legacy.*)은 why가 있고, 정체성 색은 본체 tokens.yaml에 없다."""
    core = PLUGIN / "bundles" / "core"
    body = yaml.safe_load((core / "tokens.yaml").read_text(encoding="utf-8"))["tokens"]
    assert all(e["class"] != "identity" for e in body)
    for f in ("tokens.yaml", "tokens_cover.yaml", "tokens_legacy.yaml"):
        rows = yaml.safe_load((core / f).read_text(encoding="utf-8"))["tokens"]
        for e in rows:
            assert str(e.get("why", "")).strip(), (f, e["name"])
    cover = yaml.safe_load((core / "tokens_cover.yaml").read_text(encoding="utf-8"))["tokens"]
    assert {e["name"].split(".")[0] for e in cover} == {"cover"}


def test_docx_colors_from_tokens(tmp_path):
    """F92 — DOCX 제목·표지 색과 글자 크기를 토큰에서 읽는다(프로젝트 층이 바꾸면 따라 바뀜)."""
    pytest.importorskip("docx")
    from docx import Document

    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.qc.config import load_config
    from techdoc_core.renderers.docx_export import DOCXExporter

    (tmp_path / "techdoc.project.yaml").write_text("design:\n  tokens: my.yaml\n", encoding="utf-8")
    (tmp_path / "my.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": [
        {"name": "color.legacy.primary", "value": "#112233", "unit": "hex", "class": "identity",
         "why": "프로젝트 기관 색", "override": True},
        {"name": "legacy.docx.size.title", "value": 30, "unit": "pt", "class": "readability",
         "why": "표지 제목을 더 크게"},
    ]}, allow_unicode=True), encoding="utf-8")
    toks = load_tokens(load_config(tmp_path))
    html = tmp_path / "d.html"
    html.write_text('<div class="doc-section" id="s"><h2>개요</h2><p>본문. 둘째.</p></div>',
                    encoding="utf-8")
    out = DOCXExporter().export(html, tmp_path, title="제목", tokens=toks)
    assert out is not None
    doc = Document(str(out))
    title_run = next(r for p in doc.paragraphs for r in p.runs if r.text == "제목")
    assert str(title_run.font.color.rgb) == "112233"
    assert title_run.font.size.pt == 30
    head_run = next(r for p in doc.paragraphs for r in p.runs if r.text == "개요")
    assert str(head_run.font.color.rgb) == "112233"
    # 기본 토큰이면 옛 값 그대로 (공개 동작 불변)
    out2 = DOCXExporter().export(html, tmp_path, title="제목", filename="d2.docx")
    doc2 = Document(str(out2))
    run2 = next(r for p in doc2.paragraphs for r in p.runs if r.text == "제목")
    assert str(run2.font.color.rgb) == "1B3A5C" and run2.font.size.pt == 24
    # 판형·여백 = a3 이전 Cm(21.0)·Cm(29.7)·Cm(2.5)·Cm(2.0) (docx는 twip 저장 → 같은 왕복으로 비교)
    from docx.shared import Cm
    ref = Document()
    rs = ref.sections[0]
    rs.page_width, rs.page_height = Cm(21.0), Cm(29.7)
    rs.top_margin = rs.bottom_margin = rs.left_margin = Cm(2.5)
    rs.right_margin = Cm(2.0)
    ref.save(str(tmp_path / "ref.docx"))
    rs = Document(str(tmp_path / "ref.docx")).sections[0]
    sec = doc2.sections[0]
    for attr in ("page_width", "page_height", "top_margin", "bottom_margin", "left_margin",
                 "right_margin"):
        assert getattr(sec, attr) == getattr(rs, attr), attr
