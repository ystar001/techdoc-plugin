"""doctor 항목 — markdown·pypdf·배포본 암호 설정 여부·동봉 라이브러리 (v1.12-d5)."""

from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout

from scripts import doctor

SECRET = "zQ7-Secret-Value-NEVER-PRINT-9981"


def _names(r):
    return [c["name"] for c in r.checks]


def _run_main(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["doctor"])
    doctor.main()
    cap = capsys.readouterr()
    return cap.out + cap.err


def test_doctor_checks_markdown_import(monkeypatch, capsys):
    r = doctor.DoctorResult()
    doctor.check_import(r, "markdown", required=True)
    assert "import markdown" in _names(r)
    # main()이 markdown을 필수로 점검한다
    out = _run_main(monkeypatch, capsys)
    assert "import markdown" in out


def test_doctor_pypdf_and_env_presence_only(monkeypatch):
    monkeypatch.setenv("TECHDOC_PDF_OWNER_PW", SECRET)
    r = doctor.DoctorResult()
    doctor.check_pdf_release(r)
    names = _names(r)
    assert "import pypdf" in names
    assert "TECHDOC_PDF_OWNER_PW" in names
    env = next(c for c in r.checks if c["name"] == "TECHDOC_PDF_OWNER_PW")
    assert env["status"] == "OK"
    assert "설정됨" in env["detail"]
    blob = repr(r.checks)
    assert SECRET not in blob and str(len(SECRET)) not in env["detail"]

    monkeypatch.delenv("TECHDOC_PDF_OWNER_PW")
    r2 = doctor.DoctorResult()
    doctor.check_pdf_release(r2)
    env2 = next(c for c in r2.checks if c["name"] == "TECHDOC_PDF_OWNER_PW")
    assert env2["status"] == "WARN" and "없음" in env2["detail"]


def test_owner_password_never_printed_by_doctor(monkeypatch, capsys):
    monkeypatch.setenv("TECHDOC_PDF_OWNER_PW", SECRET)
    out = _run_main(monkeypatch, capsys)
    assert SECRET not in out
    assert "TECHDOC_PDF_OWNER_PW" in out


def test_doctor_item_count_21(monkeypatch):
    """20항목 + 덱(python-pptx·Pillow·덱 글꼴·PowerPoint 선택, v1.12-h5)."""
    seen = []
    orig = doctor.DoctorResult.print_summary

    def spy(self):
        seen.append(len(self.checks))
        buf = io.StringIO()
        with redirect_stdout(buf):
            orig(self)

    monkeypatch.setattr(doctor.DoctorResult, "print_summary", spy)
    monkeypatch.setattr(sys, "argv", ["doctor"])
    doctor.main()
    assert seen == [21]


def test_doctor_vendor_integrity_reports_tamper(tmp_path):
    r = doctor.DoctorResult()
    root = tmp_path
    vdir = root / "techdoc_core" / "renderers" / "assets" / "vendor"
    vdir.mkdir(parents=True)
    (vdir / "a.js").write_text("x", encoding="utf-8")
    (vdir / "MANIFEST.sha256").write_text("0" * 64 + "  a.js\n", encoding="utf-8")
    doctor.check_vendor_assets(r, plugin_root=root)
    assert r.checks[0]["status"] == "WARN"
