"""check_public_boundary — 공개 레포에 비공개 낱말이 새지 않게 (v1.11-a, 설계 D1·E12)."""
import sys

from scripts.check_public_boundary import main as boundary_main
from scripts.check_public_boundary import scan


def _tree(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n# 비공개낱말 언급\n", encoding="utf-8")
    (tmp_path / "pkg" / "b.md").write_text("깨끗\n", encoding="utf-8")
    (tmp_path / "pkg" / "c.png").write_bytes(b"\x89PNG" + "비공개낱말".encode())
    return tmp_path / "pkg"


def test_boundary_scan_new_hit(tmp_path):
    root = _tree(tmp_path)
    assert scan(root, ["비공개낱말"], set()) == [("a.py: 비공개낱말: # 비공개낱말 언급", 2)]


def test_boundary_baseline_suppresses_known(tmp_path):
    root = _tree(tmp_path)
    assert scan(root, ["비공개낱말"], {"a.py: 비공개낱말: # 비공개낱말 언급"}) == []


def test_boundary_main_exit_codes(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    words = tmp_path / "words.txt"
    words.write_text("# 주석\n비공개낱말\n\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(root), "--words", str(words)])
    assert boundary_main() == 1
    base = tmp_path / "base.txt"
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(root), "--words", str(words),
                                      "--baseline", str(base), "--write-baseline"])
    assert boundary_main() == 0
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(root), "--words", str(words),
                                      "--baseline", str(base)])
    assert boundary_main() == 0


def test_baseline_survives_line_shift(tmp_path):
    root = _tree(tmp_path)
    base = {k for k, _ in scan(root, ["비공개낱말"], set())}
    (root / "a.py").write_text("새 줄\n새 줄\nx = 1\n# 비공개낱말 언급\n", encoding="utf-8")
    assert scan(root, ["비공개낱말"], base) == []
    (root / "a.py").write_text("x = 1\n# 비공개낱말 언급\n# 비공개낱말 새 언급\n", encoding="utf-8")
    assert len(scan(root, ["비공개낱말"], base)) == 1


def test_boundary_missing_word_list_exit_2(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(root), "--words", str(tmp_path / "없음.txt")])
    assert boundary_main() == 2


def _vendor_tree(tmp_path):
    """동봉 라이브러리 하나 + 무결성 목록(MANIFEST.sha256)이 맞는 가짜 플러그인."""
    import hashlib

    vendor = tmp_path / "techdoc_core" / "renderers" / "assets" / "vendor"
    (vendor / "lib").mkdir(parents=True)
    js = vendor / "lib" / "lib.min.js"
    js.write_text("var a=(비공개낱말);\n", encoding="utf-8")
    (vendor / "lib" / "LICENSE").write_text("MIT\n", encoding="utf-8")
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  lib/{p.name}"
             for p in sorted((vendor / "lib").iterdir())]
    (vendor / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (vendor / "README.md").write_text("비공개낱말 판 메모\n", encoding="utf-8")
    (vendor.parent / "webbook.js").write_text("// 비공개낱말\n", encoding="utf-8")
    return vendor


def test_boundary_skips_only_verified_vendor_files(tmp_path):
    """b6 리뷰 1차 — 목록(경로·sha256)과 맞는 동봉 파일만 건너뛰고, README·다른 자산은 본다."""
    _vendor_tree(tmp_path)
    keys = [k for k, _ in scan(tmp_path, ["비공개낱말"], set())]
    assert len(keys) == 2 and all("lib.min.js" not in k for k in keys)


def test_boundary_flags_unlisted_vendor_files(tmp_path):
    """b6 리뷰 1차 — vendor에 목록 밖 .md·.json이 생기면 검사하고 목록 밖이라고 알린다."""
    vendor = _vendor_tree(tmp_path)
    (vendor / "notes.md").write_text("비공개낱말 섞인 메모\n", encoding="utf-8")
    (vendor / "lib" / "data.json").write_text('{"a": 1}\n', encoding="utf-8")
    keys = [k for k, _ in scan(tmp_path, ["비공개낱말"], set())]
    assert any("notes.md" in k and "비공개낱말" in k for k in keys)
    assert any("notes.md" in k and "목록" in k for k in keys)
    assert any("data.json" in k and "목록" in k for k in keys)


def test_boundary_flags_modified_vendor_file(tmp_path):
    """b6 리뷰 1차 — 동봉 js가 1바이트라도 바뀌면 해시가 달라 검사·검출된다."""
    vendor = _vendor_tree(tmp_path)
    js = vendor / "lib" / "lib.min.js"
    js.write_bytes(js.read_bytes() + b" ")
    keys = [k for k, _ in scan(tmp_path, ["비공개낱말"], set())]
    assert any("lib.min.js" in k and "해시" in k for k in keys)
    assert any("lib.min.js" in k and "비공개낱말" in k for k in keys)


def test_real_vendor_manifest_matches():
    """플러그인에 커밋된 동봉본이 MANIFEST.sha256과 맞는다(줄끝 변환 등으로 바뀌지 않음)."""
    from pathlib import Path

    from scripts.check_public_boundary import vendor_integrity

    root = Path(__file__).resolve().parent.parent
    verified, problems = vendor_integrity(root)
    assert problems == [] and len(verified) >= 4


def test_public_docs_no_private_structure_examples():
    """v1.12-f5 — 공개 플러그인 전 파일(문서·프롬프트·예시·fixture·미리보기)에 낱말 목록의 비공개 이름이 없다.

    낱말 목록은 비공개 레포 루트(`.boundary_words.txt`)에만 있다 — 공개 미러에서는 건너뛴다.
    """
    from pathlib import Path

    import pytest

    from scripts.check_public_boundary import _read_lines

    root = Path(__file__).resolve().parent.parent
    words_file = root.parent / ".boundary_words.txt"
    if not words_file.is_file():
        pytest.skip("낱말 목록(.boundary_words.txt)이 없음 — 공개 미러")
    hits = scan(root, _read_lines(words_file), set())
    assert hits == [], "\n".join(f"{k} (줄 {n})" for k, n in hits[:20])


def test_f5_words_file_has_no_common_words():
    """낱말 목록 머리말 계약 — 보통 낱말(분야 일반 용어)은 넣지 않는다(고유 식별자만)."""
    from pathlib import Path

    import pytest

    words_file = Path(__file__).resolve().parent.parent.parent / ".boundary_words.txt"
    if not words_file.is_file():
        pytest.skip("낱말 목록은 비공개 레포에만 있음")
    words = {ln.strip() for ln in words_file.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")}
    assert not words & {"관수", "농업", "스마트팜", "스마트" + "농업"}
