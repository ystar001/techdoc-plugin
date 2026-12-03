"""doctor 항목 — markdown·pypdf·배포본 암호 설정 여부·동봉 라이브러리 (v1.12-d5)."""

from __future__ import annotations

import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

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


def test_doctor_item_count_22(monkeypatch):
    """20항목 + 덱(python-pptx·Pillow·덱 글꼴·PowerPoint 선택, v1.12-h5) + 마켓 위치(검증 V-89)."""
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
    assert seen == [22]


def test_doctor_vendor_integrity_reports_tamper(tmp_path):
    r = doctor.DoctorResult()
    root = tmp_path
    vdir = root / "techdoc_core" / "renderers" / "assets" / "vendor"
    vdir.mkdir(parents=True)
    (vdir / "a.js").write_text("x", encoding="utf-8")
    (vdir / "MANIFEST.sha256").write_text("0" * 64 + "  a.js\n", encoding="utf-8")
    doctor.check_vendor_assets(r, plugin_root=root)
    assert r.checks[0]["status"] == "WARN"


# ── 본문 글꼴(V-20·V-90)·마켓 위치(V-89) ─────────────────────────
def test_v20_body_font_ok_when_bundled():
    """V-20 — 시스템 글꼴 집합에 Pretendard가 없어도 동봉 파일이 있으면 OK, Detail 「동봉 글꼴 사용」."""
    r = doctor.DoctorResult()
    doctor.check_body_font(r, available={"Malgun Gothic"})
    c = r.checks[-1]
    assert c["status"] == "OK" and "동봉 글꼴 사용" in c["detail"], c


def test_v20_body_font_warns_without_bundle_or_system():
    """동봉 파일도 시스템 글꼴도 없으면 경고 — 대체 글꼴 이름과 처방."""
    r = doctor.DoctorResult()
    doctor.check_body_font(r, available={"Malgun Gothic"}, bundled=[])
    c = r.checks[-1]
    assert c["status"] == "WARN" and "Malgun Gothic" in c["detail"] and c["fix"]


def test_v90_per_user_font_dir_detected(tmp_path, monkeypatch):
    """V-90 — 사용자별 글꼴 폴더(Windows %LOCALAPPDATA%\\Microsoft\\Windows\\Fonts 등)의 글꼴도 설치로 센다."""
    import shutil

    import matplotlib

    src = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    for plat, env, rel in (("win32", "LOCALAPPDATA", "Microsoft/Windows/Fonts"),
                           ("darwin", None, "Library/Fonts"),
                           ("linux", None, ".local/share/fonts")):
        base = tmp_path / plat
        if env:
            monkeypatch.setenv(env, str(base))
        d = base / rel
        d.mkdir(parents=True)
        shutil.copyfile(src, d / "MYUSERFONT.TTF")
        dirs = doctor.user_font_dirs(platform=plat, home=base)
        assert d in dirs, (plat, dirs)
        assert "DejaVu Sans" in doctor.font_families_in(doctor.font_files(dirs))


def test_v90_body_font_ok_when_only_per_user(monkeypatch):
    """V-90 — 동봉이 없어도 사용자별 설치 글꼴에서 찾으면 OK(이 PC의 거짓 경고)."""
    monkeypatch.setattr(doctor, "installed_font_families", lambda: {"Pretendard", "Malgun Gothic"})
    r = doctor.DoctorResult()
    doctor.check_body_font(r, bundled=[])
    assert r.checks[-1]["status"] == "OK"


def test_v20_detail_not_truncated(capsys):
    """V-20 — 60자 넘는 Detail이 잘리지 않고 다음 줄로 이어 찍힌다."""
    detail = ("Pretendard 미설치 — 본문·그림이 Noto Sans KR(으)로 대체되어 찍힘 · 시스템 글꼴 폴더와 "
              "사용자별 글꼴 폴더를 모두 보았음 끝표지")
    assert len(detail) > 60
    r = doctor.DoctorResult()
    r.add("body font (token)", "WARN", detail=detail)
    r.print_summary()
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    i = next(k for k, ln in enumerate(lines) if ln.startswith("body font (token)"))
    j = next(k for k, ln in enumerate(lines) if "끝표지" in ln)
    assert j > i   # 다음 줄로 이어진다
    joined = "".join(ln[45:] if k > i else ln for k, ln in enumerate(lines[i:j + 1], start=i))
    assert re.sub(r"\s+", "", detail) in re.sub(r"\s+", "", joined)
    # 표시 폭(한글 2칸) 기준으로 줄을 나눈다 — 이름·상태 칸 45 + 상세 칸 폭을 넘지 않는다(리뷰 M4)
    for ln in lines[i:j + 1]:
        assert doctor._cols(ln) <= 45 + doctor.DETAIL_WIDTH, ln
    assert doctor.wrap_columns("가" * 30, 10) == ["가" * 5] * 6


def _mp_home(tmp_path, loc) -> Path:
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "techdoc-plugin@techdoc-marketplace": [{"scope": "user", "installPath": str(loc)}]}}),
        encoding="utf-8")
    mp = plugins / "known_marketplaces.json"
    mp.write_text(json.dumps({
        "techdoc-marketplace": {"source": {"source": "github", "repo": "x/y"},
                                "installLocation": str(loc)},
        "other": {"installLocation": str(tmp_path / "nowhere-other")}}), encoding="utf-8")
    return mp


def test_v89_doctor_warns_missing_marketplace_location(tmp_path):
    """V-89 — techdoc 마켓 위치가 없는 폴더면 경고와 처방(다른 마켓의 끊긴 기록은 보지 않는다)."""
    mp = _mp_home(tmp_path, tmp_path / "cache" / "gone" / "1.11.0")
    r = doctor.DoctorResult()
    doctor.check_marketplace_location(r, mp)
    c = r.checks[-1]
    assert c["status"] == "WARN" and "techdoc-marketplace" in c["detail"]
    assert "/techdoc-update --force" in c["fix"] and "/plugin" in c["fix"]
    assert "other" not in c["detail"]

    ok = tmp_path / "ok"
    ok.mkdir()
    (tmp_path / "b").mkdir()
    r2 = doctor.DoctorResult()
    doctor.check_marketplace_location(r2, _mp_home(tmp_path / "b", ok))
    assert r2.checks[-1]["status"] == "OK"


def test_v89_doctor_marketplace_missing_file_skips(tmp_path):
    r = doctor.DoctorResult()
    doctor.check_marketplace_location(r, tmp_path / "none" / "known_marketplaces.json")
    assert r.checks[-1]["status"] == "OK" and "건너뜀" in r.checks[-1]["detail"]
