"""원본·배포본 리뷰 1차 (v1.12-d2 fix round 1) — 원자성·분권·crypto·UTF-8 콘솔·예약 비트."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="pypdf 미설치 — pip install techdoc-plugin[pdf]")
from pypdf import PdfReader

from techdoc_core.renderers import pdf_release as pr
from tests.test_pdf_release import SECRET, _sample_pdf, owner_env  # noqa: F401


def test_protect_failure_leaves_no_partial_file(tmp_path, owner_env, monkeypatch):  # noqa: F811
    """쓰는 도중 실패하면 깨진 배포본·임시 파일을 남기지 않는다."""
    src = _sample_pdf(tmp_path / "src.pdf")
    dst = tmp_path / "dist" / "d.pdf"
    real = pr.PdfWriter.write

    def boom(self, stream, *a, **k):
        stream.write(b"%PDF-partial")
        raise OSError("디스크 가득")
    monkeypatch.setattr(pr.PdfWriter, "write", boom)
    with pytest.raises(OSError):
        pr.protect(src, dst)
    assert not dst.exists()
    assert list(dst.parent.glob("*")) == []
    monkeypatch.setattr(pr.PdfWriter, "write", real)
    pr.protect(src, dst)
    assert dst.exists() and list(dst.parent.glob("*.tmp")) == []


def test_release_failure_leaves_no_original_copy(tmp_path, owner_env, monkeypatch):  # noqa: F811
    """배포본이 실패하면 원본 복사본·폴더도 남기지 않는다(둘 다 성공해야 남김)."""
    src = _sample_pdf(tmp_path / "src.pdf")

    def boom(self, stream, *a, **k):
        raise OSError("쓰기 실패")
    monkeypatch.setattr(pr.PdfWriter, "write", boom)
    with pytest.raises(OSError):
        pr.make_release(src, tmp_path / "out")
    assert not (tmp_path / "out" / "원본").exists()
    assert not (tmp_path / "out" / "배포본").exists()


def test_release_volumes_each_get_two_editions(tmp_path, owner_env):  # noqa: F811
    a = _sample_pdf(tmp_path / "t_1권.pdf", pages=3)
    b = _sample_pdf(tmp_path / "t_2권.pdf", pages=5)
    rs = pr.make_releases([a, b], tmp_path / "out")
    names = sorted(p.name for p in (tmp_path / "out" / "배포본").iterdir())
    assert names == ["t_1권.pdf", "t_2권.pdf"]
    assert sorted(p.name for p in (tmp_path / "out" / "원본").iterdir()) == names
    assert [e.pages for e in rs.editions] == [3, 5] and rs.problems == []
    data = json.loads(pr.write_report(rs, tmp_path / "out").read_text(encoding="utf-8"))
    assert [e["pages"] for e in data["editions"]] == [3, 5]


def test_release_volumes_all_or_nothing(tmp_path, owner_env):  # noqa: F811
    a = _sample_pdf(tmp_path / "t_1권.pdf")
    missing = tmp_path / "t_2권.pdf"  # 이번 빌드 산출물이 없다
    with pytest.raises(pr.ReleaseInputError):
        pr.make_releases([a, missing], tmp_path / "out")
    assert not (tmp_path / "out" / "원본").exists()


def test_release_removes_only_files_it_produced(tmp_path, owner_env):  # noqa: F811
    """이전 빌드가 만든(매니페스트에 있는) 옛 권만 치운다 — 비슷한 이름의 사용자 파일은 둔다."""
    out = tmp_path / "out"
    v1 = [_sample_pdf(tmp_path / f"t_{n}권.pdf") for n in (1, 2, 3)]
    pr.make_releases(v1, out, book="t")
    for d in ("원본", "배포본"):
        (out / d / "t_9권.pdf").write_bytes(b"user")  # 우리가 만들지 않은 파일
    one = _sample_pdf(tmp_path / "t.pdf")
    rs = pr.make_releases([one], out, book="t")
    for d in ("원본", "배포본"):
        assert not (out / d / "t_3권.pdf").exists() and not (out / d / "t_1권.pdf").exists()
        assert (out / d / "t_9권.pdf").read_bytes() == b"user"
        assert (out / d / "t.pdf").exists()
    assert sorted(rs.removed) == sorted(f"{d}/t_{n}권.pdf" for d in ("원본", "배포본") for n in (1, 2, 3))
    data = json.loads(pr.write_report(rs, out).read_text(encoding="utf-8"))
    assert len(data["removed"]) == 6
    assert any("치움" in ln for ln in rs.lines())
    manifest = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["books"]["t"]["원본"] == ["t.pdf"]


def test_release_without_manifest_deletes_nothing(tmp_path, owner_env):  # noqa: F811
    out = tmp_path / "out"
    for d in ("원본", "배포본"):
        (out / d).mkdir(parents=True)
        (out / d / "t_3권.pdf").write_bytes(b"user")
    rs = pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    assert rs.removed == []
    assert (out / "원본" / "t_3권.pdf").read_bytes() == b"user"


def test_release_other_book_manifest_untouched(tmp_path, owner_env):  # noqa: F811
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "a.pdf")], out, book="a")
    pr.make_releases([_sample_pdf(tmp_path / "b.pdf")], out, book="b")
    assert (out / "원본" / "a.pdf").exists() and (out / "배포본" / "a.pdf").exists()


def test_release_stale_kept_when_replace_fails_midway(tmp_path, owner_env, monkeypatch):  # noqa: F811
    """옮기는 도중 실패하면 이전 산출물(낡은 권 포함)은 그대로 — 지우기는 전부 성공한 뒤에만."""
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / f"t_{n}권.pdf") for n in (1, 2)], out, book="t")
    before = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*.pdf")}
    real = pr.os.replace
    calls = {"n": 0}

    def flaky(a, b):
        if str(b).endswith("배포본" + os_sep + "t.pdf"):
            raise OSError("옮기기 실패")
        return real(a, b)
    os_sep = __import__("os").sep
    monkeypatch.setattr(pr.os, "replace", flaky)
    with pytest.raises(OSError):
        pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    monkeypatch.setattr(pr.os, "replace", real)
    assert calls["n"] == 0
    for rel, data in before.items():
        assert (out / rel).read_bytes() == data  # 낡은 권은 남아 있다
    manifest = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["books"]["t"]["원본"] == ["t_1권.pdf", "t_2권.pdf"]


@pytest.mark.parametrize("bad", ["../victim.pdf", "ABS", "sub/x.pdf", "sub\\x.pdf", "C:x.pdf",
                                 "notes.txt", "..", ".", ""])
def test_manifest_entries_never_delete_outside(tmp_path, owner_env, bad, capsys):  # noqa: F811
    """매니페스트가 변조돼도 폴더 밖·비PDF·경로꼴 이름은 지우지 않고 알린다."""
    out = tmp_path / "out"
    victim = tmp_path / "victim.pdf"
    victim.write_bytes(b"keep")
    inside_txt = out / "원본" / "notes.txt"
    pr.make_releases([_sample_pdf(tmp_path / "t_1권.pdf")], out, book="t")
    inside_txt.write_bytes(b"keep")
    name = str(victim) if bad == "ABS" else bad
    man = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    man["books"]["t"]["원본"].append(name)
    man["books"]["t"]["배포본"].append(name)
    (out / pr.MANIFEST).write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    rs = pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    assert victim.read_bytes() == b"keep" and inside_txt.read_bytes() == b"keep"
    assert len(rs.skipped) == 2 and all(name in s for s in rs.skipped)
    data = json.loads(pr.write_report(rs, out).read_text(encoding="utf-8"))
    assert len(data["skipped_manifest_entries"]) == 2
    assert any("건너뜀" in ln for ln in rs.lines())
    assert not (out / "원본" / "t_1권.pdf").exists()  # 정상 항목은 그대로 치운다


def test_manifest_symlink_escape_not_followed(tmp_path, owner_env):  # noqa: F811
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "t_1권.pdf")], out, book="t")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "x.pdf").write_bytes(b"keep")
    link = out / "원본" / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("심볼릭 링크를 만들 수 없음")
    man = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    man["books"]["t"]["원본"].append("link")
    (out / pr.MANIFEST).write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    assert (outside / "x.pdf").read_bytes() == b"keep"


def test_rollback_failure_keeps_backups_and_reports(tmp_path, owner_env, monkeypatch, capsys):  # noqa: F811
    """되돌리기 복원이 실패해도 나머지를 계속하고, 백업(.release_stage)을 남기며 위치를 stderr로 알린다."""
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    old = {d: (out / d / "t.pdf").read_bytes() for d in ("원본", "배포본")}
    capsys.readouterr()
    real_replace, real_copy = pr.os.replace, pr.shutil.copyfile
    sep = __import__("os").sep

    def flaky(a, b):
        if str(b).endswith("배포본" + sep + "t.pdf"):
            raise OSError("옮기기 실패")
        return real_replace(a, b)

    def bad_copy(a, b, *k, **kw):
        if "bak" in str(a):  # 되돌리기(백업 → 자리) 복사만 실패
            raise OSError("복원 실패")
        return real_copy(a, b, *k, **kw)
    monkeypatch.setattr(pr.os, "replace", flaky)
    monkeypatch.setattr(pr.shutil, "copyfile", bad_copy)
    with pytest.raises(OSError):
        pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    err = capsys.readouterr().err
    stage = out / ".release_stage"
    assert stage.is_dir() and ".release_stage" in err and "복원" in err
    backups = sorted(p.read_bytes() for p in (stage / "bak").rglob("*.pdf"))
    assert backups == sorted(old.values())
    assert SECRET not in err


def test_manifest_written_before_removals(tmp_path, owner_env, monkeypatch):  # noqa: F811
    """지우다 실패해도 매니페스트는 이미 새 목록 — 다음 빌드가 같은 파일을 다시 지우려 하지 않는다."""
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "t_1권.pdf")], out, book="t")
    real = Path.unlink

    def boom(self, *a, **k):
        if self.name == "t_1권.pdf":
            raise OSError("삭제 실패")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "unlink", boom)
    rs = pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    man = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    assert man["books"]["t"]["원본"] == ["t.pdf"]
    assert rs.skipped == [] and rs.removed == [] and len(rs.remove_failed) == 2


@pytest.mark.parametrize("bad", ["a\x00.pdf", "a\n.pdf", "a\x1f.pdf", "a\x7f.pdf"])
def test_manifest_entry_control_chars_skipped(tmp_path, owner_env, bad):  # noqa: F811
    """NUL·제어 문자 이름은 resolve()에서 ValueError — 미리 거르고 알리며, 이후 실행도 막히지 않는다."""
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "t_1권.pdf")], out, book="t")
    man = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    man["books"]["t"]["원본"].append(bad)
    (out / pr.MANIFEST).write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    rs = pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")
    assert len(rs.skipped) == 1
    assert (out / "원본" / "t.pdf").exists() and (out / "배포본" / "t.pdf").exists()
    again = pr.make_releases([_sample_pdf(tmp_path / "t.pdf")], out, book="t")  # 다음 실행도 통과
    assert again.skipped == []


def test_safe_entry_catches_valueerror(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "resolve", lambda self, *a, **k: (_ for _ in ()).throw(ValueError("x")))
    assert pr._safe_entry(tmp_path, "원본", "ok.pdf") is False


def test_rename_case_keeps_this_runs_output(tmp_path, owner_env):  # noqa: F811
    """대소문자만 바뀐 이름으로 다시 빌드해도(대소문자 구분 없는 파일 시스템) 이번 산출물을 지우지 않는다."""
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "Book_1.pdf")], out, book="b")
    (tmp_path / "Book_1.pdf").unlink()
    pr.make_releases([_sample_pdf(tmp_path / "book_1.pdf")], out, book="b")
    for d in ("원본", "배포본"):
        files = [p for p in (out / d).iterdir() if p.suffix == ".pdf"]
        assert len(files) >= 1 and (out / d / "book_1.pdf").exists()


def test_tampered_uppercase_pdf_does_not_delete_new_output(tmp_path, owner_env):  # noqa: F811
    out = tmp_path / "out"
    pr.make_releases([_sample_pdf(tmp_path / "책_1권.pdf")], out, book="t")
    man = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    for d in ("원본", "배포본"):
        man["books"]["t"][d].append("책_1권.PDF")
    (out / pr.MANIFEST).write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    rs = pr.make_releases([_sample_pdf(tmp_path / "책_1권.pdf")], out, book="t")
    for d in ("원본", "배포본"):
        assert (out / d / "책_1권.pdf").exists()
    assert not [r for r in rs.removed if r.lower().endswith("책_1권.pdf")]


def test_short_name_alias_does_not_delete_new_output(tmp_path, owner_env):  # noqa: F811
    if sys.platform != "win32":
        pytest.skip("8.3 짧은 이름은 Windows 전용")
    import ctypes
    out = tmp_path / "out"
    long_name = "verylongbookname_1.pdf"
    pr.make_releases([_sample_pdf(tmp_path / long_name)], out, book="t")
    buf = ctypes.create_unicode_buffer(260)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(out / "원본" / long_name), buf, 260)
    short = Path(buf.value).name if n else ""
    if not short or short.lower() == long_name.lower():
        pytest.skip("8.3 별칭을 만들 수 없음")
    man = json.loads((out / pr.MANIFEST).read_text(encoding="utf-8"))
    man["books"]["t"]["원본"].append(short)
    (out / pr.MANIFEST).write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    pr.make_releases([_sample_pdf(tmp_path / long_name)], out, book="t")
    assert (out / "원본" / long_name).exists()


def test_cli_utf8_helper_is_shared():
    from scripts import _cli_utf8, render
    assert render.ensure_utf8_streams is _cli_utf8.ensure_utf8_streams


def test_release_requires_crypto_provider(tmp_path, owner_env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pr, "crypto_provider", lambda: "local_crypt_fallback")
    src = _sample_pdf(tmp_path / "src.pdf")
    with pytest.raises(pr.CryptoUnavailableError) as e:
        pr.make_release(src, tmp_path / "out")
    assert "pypdf[crypto]" in str(e.value)
    assert not (tmp_path / "out").exists()


def test_pdf_extra_has_crypto():
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert "pypdf[crypto]" in text
    assert "pdf-pymupdf" not in text  # pymupdf는 core 의존 — 중복 extra를 두지 않는다


def test_cli_release_crypto_missing_exit1(tmp_path, monkeypatch, capsys):
    from scripts import render
    monkeypatch.setenv(pr.ENV, SECRET)
    monkeypatch.setattr(pr, "crypto_provider", lambda: "local_crypt_fallback")
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(tmp_path),
                                      "-o", str(tmp_path / "o"), "--pdf", "--release"])
    assert render.main() == 1
    assert "cryptography" in capsys.readouterr().err
    assert not (tmp_path / "o").exists()


def test_cli_release_utf8_guard_on_cp949_console(tmp_path, monkeypatch):
    """cp949 콘솔에서 오류 메시지의 「—」로 UnicodeEncodeError가 나지 않는다."""
    from scripts import render
    raw_err = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp949", errors="strict"))
    err = io.TextIOWrapper(raw_err, encoding="cp949", errors="strict")
    monkeypatch.setattr(sys, "stderr", err)
    monkeypatch.delenv(pr.ENV, raising=False)
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(tmp_path),
                                      "-o", str(tmp_path / "o"), "--pdf", "--release"])
    assert render.main() == 1
    err.flush()
    assert pr.ENV.encode() in raw_err.getvalue()


def test_permission_reserved_bits_and_encryption_report(tmp_path, owner_env):  # noqa: F811
    """/P 예약 비트(ISO 32000 Table 22: 7-8·13-32)는 1 — 그리고 /V 5·/R 6을 보고한다."""
    src = _sample_pdf(tmp_path / "src.pdf")
    dst = tmp_path / "d.pdf"
    pr.protect(src, dst)
    r = PdfReader(str(dst))
    p = int(r.trailer["/Encrypt"]["/P"]) & 0xFFFFFFFF
    reserved = 0xFFFFF0C0
    assert p & reserved == reserved
    assert pr.encryption_info(dst) == {"V": 5, "R": 6}
    rep = pr.make_release(src, tmp_path / "out")
    assert rep.encryption == {"V": 5, "R": 6}
    data = json.loads(pr.write_report(rep, tmp_path / "out").read_text(encoding="utf-8"))
    assert data["encryption"] == {"V": 5, "R": 6}


def test_stamp_width_uses_text_length(tmp_path, owner_env):  # noqa: F811
    """긴 기관 이름도 쪽 안에 들어간다(글자 폭 실측으로 가운데 정렬)."""
    fitz = pytest.importorskip("pymupdf")
    src = _sample_pdf(tmp_path / "src.pdf")
    org = "한국스마트시티융합연구기관협의회"
    rep = pr.make_release(src, tmp_path / "out", stamp_org=org)
    doc = fitz.open(str(rep.distribution))
    doc.authenticate("")
    page = doc[0]
    seen = 0
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            if org[:4] in "".join(s["text"] for s in ln["spans"]):
                seen += 1
                assert ln["bbox"][0] >= 0 and ln["bbox"][2] <= page.rect.width
    assert seen >= 1


def test_cli_notice_when_pdf_problems_skip_release(tmp_path, monkeypatch, capsys):
    """배포 막음 지적이 있으면 배포본만 건너뛰고 원본은 만든다(검증 V-03 — 예전에는 둘 다 건너뜀)."""
    import argparse

    from scripts import render
    from techdoc_core.renderers import pdf_book as pb
    (tmp_path / "pdf").mkdir()
    _sample_pdf(tmp_path / "pdf" / "t.pdf")

    class Rep:
        volumes: list = []  # noqa: RUF012
        figure_errors: list = []  # noqa: RUF012
        path = "x.pdf"

        def problems(self):
            return True

        def blocking(self):
            return ["못 그린 도표: pg-0 mermaid 1번째 — 도표 문법을 고칠 것"]

        def failures(self):
            return []

        def warnings(self):
            return []

        def lines(self):
            return []

    class Book:
        title = "t"

    class Exp:
        last_book = Book()
        last_page_urls: list = []  # noqa: RUF012

    class Fake:
        def __init__(self, *a, **k):
            pass

        def export(self, *a, **k):
            return Rep()
    monkeypatch.setattr(pb, "PdfBookExporter", Fake)
    args = argparse.Namespace(project="", pdf_channel="chromium", subtitle="", title="t",
                              release=True, stamp_org="")
    assert render._book_pdf(argparse.ArgumentParser(), args, Exp(), tmp_path) == 1
    err = capsys.readouterr().err
    assert "배포본을 만들지 않음" in err and "못 그린 도표" in err
    assert (tmp_path / "원본" / "t.pdf").is_file() and not (tmp_path / "배포본").exists()


def test_cli_release_volumes_use_report_list(tmp_path, monkeypatch, owner_env):  # noqa: F811
    """분권이면 이번 빌드 보고의 권 목록으로 권마다 두 벌(낡은 `<이름>.pdf`는 쓰지 않는다)."""
    import argparse

    from scripts import render
    from techdoc_core.renderers import pdf_book as pb
    pdfdir = tmp_path / "pdf"
    pdfdir.mkdir()
    _sample_pdf(pdfdir / "t_1권.pdf", pages=3)
    _sample_pdf(pdfdir / "t_2권.pdf", pages=4)
    _sample_pdf(pdfdir / "t.pdf", pages=9)  # 낡은 파일

    class Rep:
        volumes = [{"path": "t_1권.pdf"}, {"path": "t_2권.pdf"}]  # noqa: RUF012
        figure_errors: list = []  # noqa: RUF012
        path = "t.pdf"

        def problems(self):
            return False

        def lines(self):
            return []

    class Book:
        title = "t"

    class Exp:
        last_book = Book()
        last_page_urls: list = []  # noqa: RUF012

    class Fake:
        def __init__(self, *a, **k):
            pass

        def export(self, *a, **k):
            return Rep()
    monkeypatch.setattr(pb, "PdfBookExporter", Fake)
    # 가짜 권에는 표제지 쪽이 없다 — 「배포본」 표제지는 권마다 찍는지만 본다(V-09 리뷰 C1)
    asked: list = []
    monkeypatch.setattr(render, "_release_title_pdfs",
                        lambda _a, _m, _t, names_titles, _w: asked.extend(names_titles) or None)
    args = argparse.Namespace(project="", pdf_channel="chromium", subtitle="", title="t",
                              release=True, stamp_org="")
    assert render._book_pdf(argparse.ArgumentParser(), args, Exp(), tmp_path) == 0
    assert [n for n, _t in asked] == ["t_1권.pdf", "t_2권.pdf"]
    assert sorted(p.name for p in (tmp_path / "배포본").iterdir()) == ["t_1권.pdf", "t_2권.pdf"]
