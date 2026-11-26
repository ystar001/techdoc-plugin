"""렌더러 디자인 값은 토큰에서만 — 리터럴 lint (v1.12-a3, F92)."""
from __future__ import annotations

import os
import re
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


# ── a3 수정 1회차 ──
def test_f92_lint_targets_whole_renderers_dir():
    """F92 부분 대응 — lint 기본 대상은 고정 5파일이 아니라 techdoc_core/renderers/ 전체."""
    from scripts.check_design_literals import EXTRA_TARGETS, default_targets

    got = {p.name for p in default_targets()}
    on_disk = {p.name for p in (PLUGIN / "techdoc_core" / "renderers").glob("*.py")}
    extra = {Path(p).name for p in EXTRA_TARGETS}  # 웹 덱 렌더러·자산(v1.12-h3)
    assert got == on_disk | extra and "webbook_cover.py" in got and "md_export.py" in got
    assert scan(default_targets()) == []


def test_docx_rgb_short_hex():
    """3자리 hex 토큰(#fff)도 6자리로 펼쳐 RGBColor로 읽는다."""
    pytest.importorskip("docx")
    from techdoc_core.design.tokens import Token, Tokens
    from techdoc_core.renderers.docx_export import _rgb

    t = Tokens({"c": Token("c", "#fA3", "hex", "identity", "why", "core")})
    assert str(_rgb(t, "c")) == "FFAA33"


def _project(tmp_path: Path, tokens: list[dict], theme: str = "") -> Path:
    proj = tmp_path / "proj"
    proj.mkdir()
    design = "design:\n  tokens: t.yaml\n" + (f"  theme: {theme}\n" if theme else "")
    (proj / "techdoc.project.yaml").write_text(design, encoding="utf-8")
    (proj / "t.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": tokens},
                                                allow_unicode=True), encoding="utf-8")
    return proj


_PRIMARY = [{"name": "color.legacy.primary", "value": "#112233", "unit": "hex",
             "class": "identity", "why": "프로젝트 기관 색", "override": True},
            {"name": "color.legacy.muted", "value": "#445566", "unit": "hex",
             "class": "identity", "why": "프로젝트 보조 색", "override": True}]


def test_single_file_render_uses_project_tokens(tmp_path, monkeypatch):
    """F92 — 옛 단일파일 경로(--legacy)도 HTML 인라인·DOCX가 --project 설정 층 토큰을 따른다.

    기본 경로(IR)는 tests/test_docx_from_ir.py::test_f92_default_render_project_tokens_and_theme."""
    pytest.importorskip("docx")
    import json

    from docx import Document as Docx

    from scripts.render import main

    doc = tmp_path / "document_final.json"
    doc.write_text(json.dumps({"title": "제목", "metadata": {"sources": ["출처 하나"]}},
                              ensure_ascii=False), encoding="utf-8")
    proj = _project(tmp_path, _PRIMARY)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(doc), "--formats", "html,docx",
                                      "--legacy", "--project", str(proj), "-o", str(out)])
    assert main() == 0
    html = next(out.glob("*.html")).read_text(encoding="utf-8")
    # design_templates CSS(<style>)는 --legacy 전용(v2.0 제거, 토큰화하지 않음) — 인라인 style만 본다
    body = re.sub(r"<style>.*?</style>", "", html, flags=re.DOTALL)
    assert "#112233" in body and "#445566" in body
    assert "#1B3A5C" not in body and "#64748B" not in body
    run = next(r for p in Docx(str(next(out.glob("*.docx")))).paragraphs for r in p.runs
               if r.text == "제목")
    assert str(run.font.color.rgb) == "112233"


def test_html_renderer_default_style_not_pinned_by_project(tmp_path):
    """설정 층 토큰으로 한 번 그린 뒤에도 기본 렌더는 본체 값 — 캐시가 층을 고정하지 않는다."""
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.models import Document
    from techdoc_core.qc.config import load_config
    from techdoc_core.renderers.html_renderer import HTMLRenderer

    toks = load_tokens(load_config(_project(tmp_path, _PRIMARY)))
    doc = Document(title="제목", metadata={"sources": ["출처"]})
    a = HTMLRenderer(tokens=toks).render(doc, "", tmp_path / "a").read_text(encoding="utf-8")
    b = HTMLRenderer().render(doc, "", tmp_path / "b").read_text(encoding="utf-8")
    assert "#112233" in a and "#1B3A5C" not in a
    assert "#1B3A5C" in b and "#112233" not in b


def test_render_unknown_design_theme_is_cli_error(tmp_path, monkeypatch, capsys):
    """설정 design.theme이 모르는 이름이면 트레이스백 대신 한국어 CLI 오류(종료 2)."""
    from scripts.render import main

    proj = _project(tmp_path, [], theme="없는테마")
    cards = tmp_path / "cards"
    cards.mkdir()
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                      "--project", str(proj), "-o", str(tmp_path / "wb")])
    with pytest.raises(SystemExit) as e:
        main()
    assert e.value.code == 2
    assert "테마" in capsys.readouterr().err


def test_render_project_ignored_mode_warns(tmp_path, monkeypatch, capsys):
    """--project를 쓰지 않는 모드(--tree)면 경고 한 줄."""
    from scripts.render import main

    cards = tmp_path / "cards"
    cards.mkdir()
    proj = _project(tmp_path, [])
    monkeypatch.setattr(sys, "argv", ["render", "--tree", "--cards-dir", str(cards),
                                      "--project", str(proj), "-o", str(tmp_path / "t")])
    assert main() == 0
    assert "--project" in capsys.readouterr().err
