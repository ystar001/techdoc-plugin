"""F106 — 긴 KeyRef 발췌를 본문 `## 발췌` 절로 옮긴다, 자르지 않는다 (v1.12-f10).

frontmatter `excerpt`가 `LONG_EXCERPT_CHARS`(2,000)를 넘으면 본문 맨 앞 `## 발췌` 절로 글자 그대로
옮기고 frontmatter는 빈 문자열(스키마 그대로). `keyref_tidy`는 기본 dry-run, `--apply`로 옮기며 원본은
`KeyRef_backup_tidy/`. 읽는 쪽(build_reflist → 참고문헌 쪽, dedupe 병합, wiki)은 같은 전문을 본다.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import yaml

from scripts.build_reflist import build_reflist
from scripts.dedupe_keyref import apply_pairs
from techdoc_core.keyref_normalize import (
    EXCERPT_HEADING,
    LONG_EXCERPT_CHARS,
    body_excerpt,
    keyref_excerpt,
    move_long_excerpt,
    split_keyref,
)
from techdoc_core.renderers.cite import CiteIndex

PLUGIN = Path(__file__).resolve().parents[1]

# 줄바꿈·따옴표·콜론·「## 」 줄·끝 공백이 든 긴 발췌 — 글자 그대로 옮겨져야 한다
LONG = ("첫 줄: \"인용\" 'quote' — 값 94.3%.\n"
        + "## 원문 안의 제목 줄\n"
        + "\n".join(f"{i:04d} 원문 문장이 이어진다. Measured accuracy was {i % 97}.%"
                    for i in range(120))
        + "\n마지막 줄  ")
assert len(LONG) > LONG_EXCERPT_CHARS


def _keyref(rid="REF-001", excerpt=LONG, body="\n원문 요약 메모.\n\n[인용 위치 메모]\n- 1.1\n",
            title="Long excerpt source"):
    fm = {"schema_version": "0.1.0", "id": rid, "category": "학술", "source": "Lab",
          "institution": "Lab", "authors": ["Kim, A."], "year": 2024, "venue": "Journal",
          "title": title, "url": f"https://example.org/{rid}", "excerpt": excerpt,
          "reliability": "확인됨", "related_sections": ["1.1"], "key_numbers": ["값 94.3%"]}
    return "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False) + "---\n" + body


def _dir(tmp_path, *texts) -> Path:
    kr = tmp_path / "output" / "KeyRef"
    kr.mkdir(parents=True)
    for i, t in enumerate(texts, 1):
        (kr / f"{i:03d}_src.md").write_bytes(t.encode("utf-8"))
    return kr


def _cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "scripts.keyref_tidy", *args], cwd=PLUGIN,
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def test_f106_long_excerpt_moved_verbatim():
    text = _keyref()
    new, moved = move_long_excerpt(text)
    assert moved
    fm, body = split_keyref(new)
    old_fm, _old_body = split_keyref(text)
    assert fm["excerpt"] == "" and {**old_fm, "excerpt": ""} == fm  # 다른 칸은 그대로
    assert body.lstrip("\n").startswith(EXCERPT_HEADING + "\n")  # 본문 맨 앞
    assert body_excerpt(body) == LONG  # 글자 그대로
    assert keyref_excerpt(fm, body) == LONG
    assert "원문 요약 메모." in body and "[인용 위치 메모]" in body  # 원래 본문 보존
    # 짧은 발췌는 그대로
    short = _keyref(excerpt="짧은 요약.")
    assert move_long_excerpt(short) == (short, False)


def test_f106_existing_section_left_alone():
    text = _keyref(body=f"\n{EXCERPT_HEADING}\n\n다른 발췌.\n")
    assert move_long_excerpt(text) == (text, False)


def test_f106_crlf_file_moved_verbatim():
    text = _keyref().replace("\n", "\r\n")
    new, moved = move_long_excerpt(text)
    assert moved and "\r\n" in new and "\n" not in new.replace("\r\n", "")
    fm, body = split_keyref(new)
    assert keyref_excerpt(fm, body) == LONG


def test_f106_dry_run_default(tmp_path):
    kr = _dir(tmp_path, _keyref(), _keyref("REF-002", excerpt="짧다."))
    before = {p.name: p.read_bytes() for p in kr.iterdir()}
    out = _cli(str(kr))
    assert out.returncode == 0, out.stderr
    assert {p.name: p.read_bytes() for p in kr.iterdir()} == before  # 바꾸지 않음
    assert not (kr.parent / "KeyRef_backup_tidy").exists()
    assert "옮길 후보 1건" in out.stdout and "001_src.md" in out.stdout and "dry-run" in out.stdout
    out = _cli(str(kr), "--apply")
    assert out.returncode == 0, out.stderr
    assert (kr.parent / "KeyRef_backup_tidy" / "001_src.md").read_bytes() == before["001_src.md"]
    assert not (kr.parent / "KeyRef_backup_tidy" / "002_src.md").exists()
    assert out.stderr.count("[NORM]") == 1  # 파일당 한 건
    assert (kr / "002_src.md").read_bytes() == before["002_src.md"]


def test_f106_bad_encoding_file_held_run_continues(tmp_path):
    """리뷰 1차 — cp949 KeyRef 하나가 실행 전체를 멈추지 않는다: [WARN]·보류 목록, 나머지는 옮김, 종료 3."""
    kr = _dir(tmp_path, _keyref())
    bad = kr / "000_cp949.md"  # 정렬상 맨 앞 — 이 파일에서 멈추면 뒤 파일이 옮겨지지 않는다
    bad.write_bytes(_keyref("REF-009").encode("cp949", errors="replace"))
    before = bad.read_bytes()
    out = _cli(str(kr), "--apply")
    assert out.returncode == 3, out.stderr
    assert "000_cp949.md" in out.stderr and "UTF-8" in out.stderr
    assert bad.read_bytes() == before
    fm, body = split_keyref((kr / "001_src.md").read_text(encoding="utf-8"))
    assert fm["excerpt"] == "" and keyref_excerpt(fm, body) == LONG


def test_f106_bom_file_moved_and_reported(tmp_path):
    """리뷰 1차 — UTF-8 BOM 파일도 frontmatter로 읽고(조용히 건너뛰지 않음) BOM은 지켜 쓰며 보고한다."""
    kr = _dir(tmp_path)
    (kr / "001_bom.md").write_bytes(b"\xef\xbb\xbf" + _keyref().encode("utf-8"))
    fm, _ = split_keyref("﻿" + _keyref())
    assert fm is not None and fm["id"] == "REF-001"
    out = _cli(str(kr), "--apply")
    assert out.returncode == 0, out.stderr
    assert "BOM" in out.stdout and "001_bom.md" in out.stdout
    raw = (kr / "001_bom.md").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    fm, body = split_keyref(raw.decode("utf-8"))
    assert fm["excerpt"] == "" and keyref_excerpt(fm, body) == LONG
    assert build_reflist(kr)["refs"][0]["excerpt"] == LONG


def test_f106_idempotent(tmp_path):
    kr = _dir(tmp_path, _keyref(), _keyref("REF-002", body="\n"))
    assert _cli(str(kr), "--apply").returncode == 0
    once = {p.name: p.read_bytes() for p in kr.iterdir()}
    backup = {p.name: p.read_bytes() for p in (kr.parent / "KeyRef_backup_tidy").iterdir()}
    out = _cli(str(kr), "--apply")
    assert out.returncode == 0 and "옮긴 파일 0건" in out.stdout
    assert {p.name: p.read_bytes() for p in kr.iterdir()} == once
    assert {p.name: p.read_bytes()
            for p in (kr.parent / "KeyRef_backup_tidy").iterdir()} == backup  # 원본 백업 유지


def test_f106_reference_page_folds_not_truncates(tmp_path):
    """옮긴 뒤에도 reference_list·참고문헌 쪽이 전문을 싣는다 — 화면에서는 접은 상자(보일 때만 줄임)."""
    kr = _dir(tmp_path, _keyref())
    before = build_reflist(kr)
    assert before["_meta"]["long_excerpt_candidates"] == ["001_src.md"]
    assert _cli(str(kr), "--apply").returncode == 0
    after = build_reflist(kr)
    assert after["refs"][0]["excerpt"] == LONG == before["refs"][0]["excerpt"]
    assert after["_meta"]["long_excerpt_candidates"] == []
    cite = CiteIndex(after["refs"])
    html = cite.references_html(["REF-001"])
    assert '<details class="ref-excerpt">' in html
    assert "0119 원문 문장이 이어진다" in html and "마지막 줄" in html  # 끝까지 실림


def test_f106_dedupe_merge_keeps_body_excerpt(tmp_path):
    """병합 — 정본의 본문 발췌가 별칭의 frontmatter 발췌에 밀리지 않고, 발췌 없는 정본은 별칭의 본문 발췌를 받는다."""
    canon_moved, _ = move_long_excerpt(_keyref("REF-001"))
    alias = _keyref("REF-002", excerpt="별칭의 짧은 요약.", title="Alias title")
    kr = _dir(tmp_path, canon_moved, alias)
    apply_pairs(kr, [{"canonical": "REF-001", "alias": "REF-002"}])
    fm, body = split_keyref((kr / "001_src.md").read_text(encoding="utf-8"))
    assert keyref_excerpt(fm, body) == LONG

    kr2 = tmp_path / "b"
    kr2.mkdir()
    (kr2 / "001_src.md").write_text(_keyref("REF-001", excerpt=""), encoding="utf-8")
    (kr2 / "002_src.md").write_text(move_long_excerpt(_keyref("REF-002"))[0], encoding="utf-8")
    apply_pairs(kr2, [{"canonical": "REF-001", "alias": "REF-002"}])
    fm, body = split_keyref((kr2 / "001_src.md").read_text(encoding="utf-8"))
    assert keyref_excerpt(fm, body) == LONG and fm["excerpt"] == ""  # 긴 발췌는 본문 절로


def test_f106_wiki_source_page_keeps_full_text(tmp_path):
    from scripts.wiki.builders.source import build_source_page

    kr = _dir(tmp_path, move_long_excerpt(_keyref())[0])
    page = build_source_page({"id": "REF-001", "title": "t", "file": "001_src.md"}, kr, None)
    assert "0119 원문 문장이 이어진다" in page and EXCERPT_HEADING in page


def test_f106_prompts_point_long_excerpt_to_body():
    """조사·작성 지시문 — 긴 발췌는 본문 `## 발췌` 절(자르지 않음), 작성자는 그 절도 근거로 읽는다."""
    schema = (PLUGIN / "prompts" / "keyref_schema.md").read_text(encoding="utf-8")
    researcher = (PLUGIN / "agents" / "techdoc-researcher.md").read_text(encoding="utf-8")
    writer = (PLUGIN / "agents" / "techdoc-writer.md").read_text(encoding="utf-8")
    for text in (schema, researcher, writer):
        assert EXCERPT_HEADING in text
    for text in (schema, researcher):
        assert "2000자 상한" not in text and "excerpt 2000자)" not in text
        assert "자르지 않" in text
