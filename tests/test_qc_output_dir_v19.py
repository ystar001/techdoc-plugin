"""검증 F3 V-19 — qc가 출력 폴더를 이름 `output`으로만 찾지 않는다.

- 루트 자신이 출력 폴더(카드·기획서가 바로 있음)이면 그 폴더를 본다(`…\\output\\output\\cards` 아님).
- 이름이 `output`이 아닌 출력 폴더 하나가 루트 바로 아래에 있으면 그것을 본다.
- 아무것도 못 찾으면 「입력 없음」에 찾아본 폴더를 모두 적는다.
"""
import json
import shutil
import tempfile
from pathlib import Path

from scripts.qc import main as qc_main
from techdoc_core.qc.config import load_config
from tests.test_qc_cli import _project


def _cards_in(folder):
    src_base = Path(tempfile.mkdtemp(prefix="v19src_"))
    root = _project(src_base)
    src = root / "output"
    folder.mkdir(parents=True, exist_ok=True)
    for p in src.rglob("*"):
        if p.is_file():
            dst = folder / p.relative_to(src)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(p.read_bytes())
    shutil.rmtree(src_base, ignore_errors=True)
    return folder


def test_f3_v19_root_is_output_folder(tmp_path):
    out = _cards_in(tmp_path / "my_out")
    cfg = load_config(out)
    assert cfg.paths.cards == out / "cards"
    assert qc_main([str(out), "--json", str(tmp_path / "r.json")]) in (0, 1)
    rep = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert not rep["input_empty"]


def test_f3_v19_differently_named_output_under_root(tmp_path):
    proj = tmp_path / "proj"
    out = _cards_in(proj / "lora")
    cfg = load_config(proj)
    assert cfg.paths.cards == out / "cards"
    # 리뷰 M-2 — 이름 output이 아닌 곳을 골랐으면 한 줄로 알린다
    assert [w for w in cfg.warnings if "출력 폴더를 자동으로 찾음" in w and str(out) in w]


def test_f3_r1_m2_empty_output_beside_copy_is_announced(tmp_path):
    proj = tmp_path / "proj"
    (proj / "output").mkdir(parents=True)  # 비어 있음(첫 실행 전)
    old = _cards_in(proj / "old_copy")
    cfg = load_config(proj)
    assert cfg.paths.cards == old / "cards"
    assert any("자동으로 찾음" in w and "old_copy" in w for w in cfg.warnings)


def test_f3_v19_plan_only_folder_found(tmp_path):
    proj = tmp_path / "proj"
    (proj / "work" / "plan").mkdir(parents=True)
    (proj / "work" / "plan" / "기획서.md").write_text("# 기획서\n", encoding="utf-8")
    assert load_config(proj).paths.cards == proj / "work" / "cards"


def test_f3_v19_output_name_still_first(tmp_path):
    proj = tmp_path / "proj"
    _cards_in(proj / "output")
    _cards_in(proj / "other")
    assert load_config(proj).paths.cards == proj / "output" / "cards"


def test_f3_v19_nothing_found_lists_tried_paths(tmp_path, capsys):
    proj = tmp_path / "empty_proj"
    (proj / "notes").mkdir(parents=True)
    rep_path = tmp_path / "r.json"
    assert qc_main([str(proj), "--json", str(rep_path)]) == 2
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    msg = rep["warnings"][0]
    assert "입력 없음" in msg and "찾아본 출력 폴더" in msg
    assert str(proj) in msg and str(proj / "output") in msg


def test_f3_v19_ambiguous_candidates_named(tmp_path):
    proj = tmp_path / "proj"
    _cards_in(proj / "a_out")
    _cards_in(proj / "b_out")
    cfg = load_config(proj)
    assert any("a_out" in w and "b_out" in w for w in cfg.warnings)
