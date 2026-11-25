"""원본·배포본 두 벌 (v1.12-d2 — F90, 사용자 요구 R7).

브라우저 없이 합성 PDF(쪽·책갈피·내부 링크)로 시험한다. 권한 암호 값은 어떤 출력에도 없어야 한다.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="pypdf 미설치 — pip install techdoc-plugin[pdf]")
from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions as P
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject

from techdoc_core.renderers import pdf_release as pr

SECRET = "S3cret-Owner-PW-9431"


def _sample_pdf(path: Path, pages: int = 4) -> Path:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=420, height=595)
    root = w.add_outline_item("1장", 0)
    w.add_outline_item("1.1절", 1, parent=root)
    w.add_outline_item("2장", 2)
    link = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Link"),
        NameObject("/Rect"): ArrayObject([FloatObject(10), FloatObject(10), FloatObject(100), FloatObject(30)]),
        NameObject("/Border"): ArrayObject([NumberObject(0)] * 3),
        NameObject("/Dest"): ArrayObject([w.pages[2].indirect_reference, NameObject("/Fit")]),
    })
    w.pages[0][NameObject("/Annots")] = ArrayObject([w._add_object(link)])
    w.add_metadata({"/Title": "시험 책"})
    with open(path, "wb") as f:
        w.write(f)
    return path


@pytest.fixture
def owner_env(monkeypatch):
    monkeypatch.setenv(pr.ENV, SECRET)


def test_release_two_editions(tmp_path, owner_env):
    src = _sample_pdf(tmp_path / "src.pdf")
    rep = pr.make_release(src, tmp_path / "out")
    orig, dist = tmp_path / "out" / "원본" / "src.pdf", tmp_path / "out" / "배포본" / "src.pdf"
    assert rep.original == orig and rep.distribution == dist
    assert orig.read_bytes() == src.read_bytes()  # 원본은 d1 산출 그대로
    assert not PdfReader(str(orig)).is_encrypted
    assert PdfReader(str(dist)).is_encrypted
    assert rep.problems == []


def test_release_dirs_configurable(tmp_path, owner_env):
    src = _sample_pdf(tmp_path / "src.pdf")
    rep = pr.make_release(src, tmp_path / "out", dirs=("orig", "dist"))
    assert rep.original.parent.name == "orig" and rep.distribution.parent.name == "dist"


def test_release_permissions(tmp_path, owner_env):
    src = _sample_pdf(tmp_path / "src.pdf")
    dst = tmp_path / "d.pdf"
    pr.protect(src, dst)
    r = PdfReader(str(dst))
    assert r.decrypt("") != 0  # 열기 암호 없음
    perm = r.user_access_permissions
    for flag in (P.PRINT, P.PRINT_TO_REPRESENTATION, P.EXTRACT_TEXT_AND_GRAPHICS):
        assert perm & flag
    for flag in (P.MODIFY, P.EXTRACT, P.ADD_OR_MODIFY, P.FILL_FORM_FIELDS, P.ASSEMBLE_DOC):
        assert not perm & flag
    assert b"/V 5" in dst.read_bytes()  # AES-256


def test_release_check_parity(tmp_path, owner_env):
    src = _sample_pdf(tmp_path / "src.pdf", pages=5)
    dst = tmp_path / "d.pdf"
    pr.protect(src, dst)
    assert pr.check_release(src, dst) == []
    other = _sample_pdf(tmp_path / "other.pdf", pages=3)
    bad = pr.check_release(other, dst)
    assert any("쪽 수" in b for b in bad)
    # 암호 없는 파일은 배포본이 아니다
    assert pr.check_release(src, src) == ["암호 없음"]
    # 권한이 규칙과 다르면 지적(인쇄까지 막은 판)
    w = PdfWriter(clone_from=str(src))
    w.encrypt("", SECRET, permissions_flag=P.EXTRACT_TEXT_AND_GRAPHICS, algorithm="AES-256")
    (tmp_path / "w.pdf").write_bytes(b"")
    with open(tmp_path / "w.pdf", "wb") as f:
        w.write(f)
    assert any("인쇄" in b for b in pr.check_release(src, tmp_path / "w.pdf"))


@pytest.mark.parametrize("value", [None, "", "short-pw-11"])
def test_release_fails_without_env(tmp_path, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(pr.ENV, raising=False)
    else:
        monkeypatch.setenv(pr.ENV, value)
    src = _sample_pdf(tmp_path / "src.pdf")
    with pytest.raises(pr.OwnerPasswordError) as e:
        pr.make_release(src, tmp_path / "out")
    assert pr.ENV in str(e.value) and "12" in str(e.value)
    if value:
        assert value not in str(e.value)
    assert not (tmp_path / "out" / "배포본").exists()  # 배포본을 만들지 않는다


def test_cli_release_exit1_without_env_before_build(tmp_path, monkeypatch, capsys):
    from scripts import render
    monkeypatch.delenv(pr.ENV, raising=False)
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(tmp_path),
                                      "-o", str(tmp_path / "o"), "--pdf", "--release"])
    assert render.main() == 1
    err = capsys.readouterr().err
    assert pr.ENV in err and "12" in err
    assert not (tmp_path / "o").exists()  # 빌드 전에 막는다


def test_cli_release_requires_pdf(tmp_path, monkeypatch):
    from scripts import render
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(tmp_path),
                                      "-o", str(tmp_path / "o"), "--release"])
    with pytest.raises(SystemExit) as e:
        render.main()
    assert e.value.code == 2


def test_owner_password_never_printed(tmp_path, monkeypatch, capsys, caplog, owner_env):
    caplog.set_level(logging.DEBUG)
    src = _sample_pdf(tmp_path / "src.pdf")
    rep = pr.make_release(src, tmp_path / "out")
    rep_path = pr.write_report(rep, tmp_path / "out")
    for line in rep.lines():
        print(line)
    # 실패 경로도
    monkeypatch.setenv(pr.ENV, SECRET[:8])
    with pytest.raises(pr.OwnerPasswordError) as e:
        pr.owner_password()
    print(str(e.value), file=sys.stderr)
    out, err = capsys.readouterr()
    assert SECRET not in out + err + caplog.text
    assert SECRET[:8] not in str(e.value)
    for p in (tmp_path / "out").rglob("*"):
        if p.is_file() and p.suffix == ".json":
            assert SECRET not in p.read_text(encoding="utf-8")
    assert SECRET.encode() not in rep_path.read_bytes()
    assert SECRET.encode() not in (tmp_path / "out" / "배포본" / "src.pdf").read_bytes()
    data = json.loads(rep_path.read_text(encoding="utf-8"))
    assert data["pages"] == 4 and data["problems"] == []


def test_release_report_parity_deterministic(tmp_path, owner_env):
    """AES 가 난수(IV·salt)를 쓰므로 배포본 바이트는 매번 다르다 — 점검 보고(쪽·책갈피·링크·권한)는 같다."""
    src = _sample_pdf(tmp_path / "src.pdf")
    a = pr.make_release(src, tmp_path / "a")
    b = pr.make_release(src, tmp_path / "b")
    ja = json.loads(pr.write_report(a, tmp_path / "a").read_text(encoding="utf-8"))
    jb = json.loads(pr.write_report(b, tmp_path / "b").read_text(encoding="utf-8"))
    for j in (ja, jb):
        for k in ("original", "distribution"):
            j.pop(k)
    assert ja == jb
    assert (tmp_path / "a" / "원본" / "src.pdf").read_bytes() == (tmp_path / "b" / "원본" / "src.pdf").read_bytes()


def test_stamp_requires_pymupdf(tmp_path, monkeypatch, owner_env):
    """PyMuPDF 가 없으면 건너뛰지 않고 설치 안내와 함께 실패한다(배포본을 만들지 않음)."""
    monkeypatch.setitem(sys.modules, "fitz", None)
    monkeypatch.setitem(sys.modules, "pymupdf", None)
    src = _sample_pdf(tmp_path / "src.pdf")
    with pytest.raises(pr.StampUnavailableError) as e:
        pr.make_release(src, tmp_path / "out", stamp_org="시험기관")
    assert "pip install" in str(e.value) and "pdf-pymupdf" in str(e.value)
    assert not (tmp_path / "out" / "배포본").exists()


def test_stamp_adds_text_when_pymupdf_present(tmp_path, owner_env):
    fitz = pytest.importorskip("pymupdf")
    src = _sample_pdf(tmp_path / "src.pdf")
    rep = pr.make_release(src, tmp_path / "out", stamp_org="시험기관")
    assert rep.problems == []
    r = PdfReader(str(rep.distribution))
    r.decrypt("")
    doc = fitz.open(str(rep.distribution))
    doc.authenticate("")
    assert "시험기관" in doc[0].get_text()
    assert "시험기관" not in fitz.open(str(rep.original))[0].get_text()  # 원본은 워터마크 없음
    assert len(r.pages) == 4


def test_config_release_dirs(tmp_path):
    from techdoc_core.qc.config import load_config
    (tmp_path / "techdoc.project.yaml").write_text(
        "render:\n  release_dirs:\n    original: master\n    distribution: public\n", encoding="utf-8")
    cfg = load_config(tmp_path)
    assert cfg.render_release_dirs == ("master", "public")
    (tmp_path / "techdoc.project.yaml").write_text(
        "render:\n  release_dirs:\n    original: same\n    distribution: same\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(tmp_path)
    (tmp_path / "techdoc.project.yaml").write_text("kind: tech_report\n", encoding="utf-8")
    assert load_config(tmp_path).render_release_dirs == ("원본", "배포본")
