"""v1.14 최종 리뷰 고침 — 깨진 카드 보존·재실행 멱등·재시작·훑음 inputs·카드 폴더·시작 보호·상태 사본.

M1 `--after`에서 카드가 없거나 JSON이 깨지면 고침으로 치지 않는다(회차 백업으로 되돌림, 없으면 보존 확인 못 함).
S1 같은 회차 `--after` 재실행이 앞 결과의 되돌림 기록을 잃지 않는다(앞 결과는 `.prev.json`으로 남김).
S2 `--restart`가 앞 회차 파일·회차 백업을 `edit/_prev_<시각>/`로 옮겨 1회차부터 다시 돌게 한다.
S3 기존 산출물 폴더에서 `--resume-from-disk` 없이 시작하면 거부한다.
S4 옛 상태 백업·깨진 상태 파일을 덮지 않는다.
S5 훑음 대상 카드가 판정 inputs에 없으면 막는다.
S6 편집·qc 편집 게이트가 설정의 카드 폴더를 따른다.
고정물은 새로 지은 중립 문장·가짜 id만.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import edit_backup_path, edit_status

PLUGIN = Path(__file__).resolve().parent.parent
Q = "수온은 평균 30%였다."


def _c(body, cid="1.1"):
    return {"card_id": cid, "sections": {"sec1": {"title": "개요", "body": body}}}


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _r(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _f(fid="E1", quote=Q, target="1.1", kind="term"):
    return {"id": fid, "kind": kind, "target": target, "quote": quote, "why": "w", "fix": "f",
            "severity": "high"}


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def _handoff(out, n, findings):
    _w(out / "edit" / f"handoff_r{n}.json", {"findings": findings, "dropped": []})


# ---------------------------------------------------------------- M1 깨진 카드

def test_m1_broken_card_with_backup_restored_and_retry(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q + " 센서는 12대다."))
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    (out / "cards" / "1.1_card.json").write_text("{깨진 글", encoding="utf-8")
    p = _cli(out, "--round", "1", "--after")
    assert p.returncode == 3, p.stdout + p.stderr
    assert "[경고]" in p.stderr
    r = _r(out / "edit" / "edit_result_r1.json")
    assert r["fixed"] == [] and r["retry"] == ["E1"]
    assert r["restored"]["1.1"]["scope"] == "card" and r["restored"]["1.1"]["why"] == ["카드 읽기 실패"]
    # 카드가 백업으로 돌아왔다
    assert _r(out / "cards" / "1.1_card.json")["sections"]["sec1"]["body"].startswith(Q)


def test_m1_broken_card_round2_remaining(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q))
    _handoff(out, 2, [_f()])
    assert _cli(out, "--round", "2", "--backup").returncode == 0
    (out / "cards" / "1.1_card.json").unlink()   # 카드가 사라진 경우도 같다
    assert _cli(out, "--round", "2", "--after").returncode == 3
    r = _r(out / "edit" / "edit_result_r2.json")
    assert r["remaining"] == ["E1"] and r["retry"] == [] and "1.1" in r["restored"]


def test_m1_broken_card_without_backup_unverified(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q))
    _handoff(out, 1, [_f()])
    (out / "cards" / "1.1_card.json").write_text("{깨진 글", encoding="utf-8")
    p = _cli(out, "--round", "1", "--after")
    assert p.returncode == 3, p.stdout + p.stderr
    r = _r(out / "edit" / "edit_result_r1.json")
    assert r["fixed"] == [] and r["remaining"] == ["E1"] and "1.1" in r["unverified"]
    assert "카드 읽기 실패" in r["unverified"]["1.1"]


# ---------------------------------------------------------------- S1 재실행 멱등

def test_s1_after_twice_keeps_restored_and_carry_why(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q + " 센서는 12대다."))
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    _w(out / "cards" / "1.1_card.json", _c("수온 안내다. 센서는 12대다."))   # 수치를 지운 고침 → 되돌림
    assert _cli(out, "--round", "1", "--after").returncode == 3
    first = _r(out / "edit" / "edit_result_r1.json")
    assert "1.1" in first["restored"] and first["retry"] == ["E1"]
    assert _cli(out, "--round", "1", "--after").returncode == 3
    second = _r(out / "edit" / "edit_result_r1.json")
    assert second["restored"] == first["restored"] and second["retry"] == first["retry"]
    why = {c["id"]: c["why"] for c in second["carry"]}
    assert why == {c["id"]: c["why"] for c in first["carry"]} and why["E1"].startswith("되돌림")
    assert _r(out / "edit" / "edit_result_r1.prev.json") == first
    # 사본이 있어도 상태·보고가 흔들리지 않는다
    assert edit_status(out) == "in_progress"
    assert _cli(out, "--report").returncode == 0


# ---------------------------------------------------------------- S2 다시 시작

def test_s2_restart_moves_round_files_and_backups(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q))
    _w(out / "edit" / "reader_terms.json", {"terms": []})
    _w(out / "edit" / "parts" / "r1_A.json", {"findings": []})
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    _w(out / "edit" / "edit_result_r1.json", {"fixed": [], "kept": {}, "retry": [], "remaining": [],
                                              "carry": []})
    assert edit_status(out) == "done"
    p = _cli(out, "--restart")
    assert p.returncode == 0, p.stdout + p.stderr
    assert edit_status(out) == "none"
    prev = [d for d in (out / "edit").iterdir() if d.name.startswith("_prev_")]
    assert len(prev) == 1
    assert (prev[0] / "handoff_r1.json").is_file() and (prev[0] / "parts" / "r1_A.json").is_file()
    assert (prev[0] / "backup" / "1.1_card_pre_edit_r1.json").is_file()
    assert not edit_backup_path(out, "1.1", 1).exists()   # 새 1회차 백업이 옛 것에 막히지 않는다
    assert (out / "edit" / "reader_terms.json").is_file()   # 작성 단계 산출은 그대로
    assert (out / "cards" / "1.1_card.json").is_file()


# ---------------------------------------------------------------- S5 훑음 대상이 inputs에 없음

def test_s5_review_blocks_when_target_card_missing_from_inputs(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c("물은 아침에 준다."))
    _w(out / "cards" / "1.2_card.json", _c("센서는 두 곳에 둔다.", cid="1.2"))
    _w(out / "edit" / "edit_review_r1.json",
       {"round": 1, "inputs": [{"card_id": "1.1", "sha256": ""}], "findings": []})
    p = _cli(out, "--round", "1", "--review")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "[훑음 빠짐]" in p.stdout and "1.2·inputs" in p.stdout and "1.1·inputs" not in p.stdout


# ---------------------------------------------------------------- S6 설정의 카드 폴더

def test_s6_edit_check_follows_config_cards_dir(tmp_path):
    out = tmp_path / "output"
    (out).mkdir(parents=True)
    (out / "techdoc.project.yaml").write_text("schema: techdoc-project/1\npaths:\n  cards: kards\n",
                                              encoding="utf-8")
    _w(out / "kards" / "1.1_card.json", _c(Q + " 센서는 12대다."))
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    assert (out / "kards" / "_backup" / "1.1_card_pre_edit_r1.json").is_file()
    _w(out / "kards" / "1.1_card.json", _c("물 온도는 따뜻했다. 센서는 12대다."))
    p = _cli(out, "--round", "1", "--after")
    assert p.returncode == 3, p.stdout + p.stderr   # 30%가 사라져 되돌림 — 카드 폴더를 찾았다
    assert "1.1" in _r(out / "edit" / "edit_result_r1.json")["restored"]
    assert not (out / "cards").exists()


def test_s6_edit_check_ignores_cards_dir_of_other_output(tmp_path):
    from scripts.edit_check import cards_dir_of

    root = tmp_path / "proj"
    out = root / "output"
    out.mkdir(parents=True)
    (root / "techdoc.project.yaml").write_text("schema: techdoc-project/1\npaths:\n  cards: elsewhere/cards\n",
                                               encoding="utf-8")
    assert cards_dir_of(out) == out / "cards"
    (root / "techdoc.project.yaml").write_text("schema: techdoc-project/1\npaths:\n  cards: output/kards\n",
                                               encoding="utf-8")
    assert cards_dir_of(out).resolve() == (out / "kards").resolve()


def test_s6_qc_edit_gate_uses_given_cards_dir(tmp_path):
    from techdoc_core.qc.gates.edit import load_edit_inputs

    out = tmp_path / "output"
    _w(out / "kards" / "1.1_card.json", _c(Q))
    assert load_edit_inputs(out, ["1.1"]).current == {}
    assert set(load_edit_inputs(out, ["1.1"], out / "kards").current) == {"1.1"}
    # 재실행 사본은 결과로 읽지 않는다
    _w(out / "edit" / "edit_review_r1.json", {"inputs": [{"card_id": "1.1", "sha256": "x"}]})
    _w(out / "edit" / "edit_result_r1.prev.json", {"after_hashes": {"1.1": "y"}})
    assert load_edit_inputs(out, ["1.1"], out / "kards").after == {}


# ---------------------------------------------------------------- S3 시작 보호

def _start(out, *extra):
    from scripts.autopilot import main

    return main(["예시 보고서", "--doc", str(out), "--print-loop-prompt", *extra])


def test_s3_start_refused_on_existing_work(tmp_path, approved_plan, capsys):
    out = approved_plan(tmp_path / "output")
    _w(out / "cards" / "1.1_card.json", _c("물은 아침에 준다."))
    assert _start(out) == 1
    err = capsys.readouterr().err
    assert "--resume-from-disk" in err and "cards/" in err
    assert not (out / "autopilot_state.json").exists() and not (out / "autopilot.lock").exists()
    assert _start(out, "--resume-from-disk") == 0
    assert (out / "autopilot_state.json").is_file()


def test_s3_start_refused_on_existing_state(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "output")
    _w(out / "autopilot_state.json", {"schema_version": "0.2.0", "config": {"domain": "tech"}})
    before = (out / "autopilot_state.json").read_bytes()
    assert _start(out) == 1
    assert (out / "autopilot_state.json").read_bytes() == before


def test_s3_plan_only_folder_starts(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "output", outline=True)
    assert _start(out) == 0
    assert (out / "autopilot_state.json").is_file()


# ---------------------------------------------------------------- S4 상태 파일 덮어쓰기

def test_s4_legacy_backup_not_overwritten(tmp_path):
    from scripts.autopilot import state as st

    (tmp_path / st.LEGACY_BACKUP_FILENAME).write_text('{"old": 1}', encoding="utf-8")
    _w(tmp_path / st.STATE_FILENAME, {"schema_version": "0.1.0", "config": {"domain": "tech"}, "stages": {}})
    st.load_state(tmp_path)
    assert (tmp_path / st.LEGACY_BACKUP_FILENAME).read_text(encoding="utf-8") == '{"old": 1}'
    more = list(tmp_path.glob("autopilot_state.v0.1.bak.*.json"))
    assert len(more) == 1 and _r(more[0])["config"] == {"domain": "tech"}


def test_s4_corrupt_state_copied_before_overwrite(tmp_path):
    from scripts.autopilot import state as st
    from scripts.autopilot.runner import record_halt

    raw = '{"schema_version": "0.2.0", "config": {"domain": "tech"}, 깨짐'
    (tmp_path / st.STATE_FILENAME).write_text(raw, encoding="utf-8")
    state = st.load_state(tmp_path)
    st.load_state(tmp_path)   # 다시 읽어도 사본은 하나
    record_halt(tmp_path, state, "state_corruption", "pre-flight")
    copies = list(tmp_path.glob("autopilot_state.corrupt.*.json"))
    assert len(copies) == 1 and copies[0].read_text(encoding="utf-8") == raw


# ---------------------------------------------------------------- 재리뷰 — 깨진 카드 사본·낡은 백업

def _review_inputs(out, n, cid, sha):
    _w(out / "edit" / f"edit_review_r{n}.json", {"round": n, "inputs": [{"card_id": cid, "sha256": sha}]})


def test_rereview_broken_card_copy_kept_bytes(tmp_path):
    import hashlib

    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q))
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    sha = hashlib.sha256(edit_backup_path(out, "1.1", 1).read_bytes()).hexdigest()
    _review_inputs(out, 1, "1.1", sha)   # 백업 = 검토 때 카드
    (out / "cards" / "1.1_card.json").write_bytes("{깨진 글".encode())
    assert _cli(out, "--round", "1", "--after").returncode == 3
    copies = list((out / "cards" / "_backup").glob("1.1_card.broken.*.json"))
    assert len(copies) == 1 and copies[0].read_bytes() == "{깨진 글".encode()
    assert "1.1" in _r(out / "edit" / "edit_result_r1.json")["restored"]


def test_rereview_stale_backup_not_restored(tmp_path):
    out = tmp_path / "output"
    _w(out / "cards" / "1.1_card.json", _c(Q))
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    _review_inputs(out, 1, "1.1", "0" * 64)   # 검토 때 카드와 다른 백업
    (out / "cards" / "1.1_card.json").write_text("{깨진 글", encoding="utf-8")
    assert _cli(out, "--round", "1", "--after").returncode == 3
    r = _r(out / "edit" / "edit_result_r1.json")
    assert r["restored"] == {} and r["remaining"] == ["E1"]
    assert "백업이 검토 때 카드와 다름 — 되돌리지 않음" in r["unverified"]["1.1"]
    assert (out / "cards" / "1.1_card.json").read_text(encoding="utf-8") == "{깨진 글"   # 덮지 않음


# ---------------------------------------------------------------- 재리뷰 — 카드 폴더 짝(편집 ↔ qc)

def test_rereview_deeper_cards_dir_edit_and_qc_pair(tmp_path):
    """설정이 `<doc>/work/cards`를 가리키면 편집은 `<doc>/cards`+`<doc>/edit`, qc는 `<doc>/work/cards`+
    `<doc>/work/edit`를 본다 — 어느 쪽도 한 폴더의 카드와 다른 폴더의 edit/를 섞지 않는다."""
    from scripts.edit_check import cards_dir_of
    from techdoc_core.qc.config import load_config

    out = tmp_path / "output"
    out.mkdir(parents=True)
    (out / "techdoc.project.yaml").write_text("schema: techdoc-project/1\npaths:\n  cards: work/cards\n",
                                              encoding="utf-8")
    assert cards_dir_of(out) == out / "cards"
    assert cards_dir_of(out).parent == out   # 편집의 edit/ = <doc>/edit
    qc_cards = load_config(out).paths.cards
    assert qc_cards.resolve() == (out / "work" / "cards").resolve()   # qc의 edit/ = <doc>/work/edit
    (out / "techdoc.project.yaml").write_text("schema: techdoc-project/1\npaths:\n  cards: kards\n",
                                              encoding="utf-8")
    assert cards_dir_of(out).resolve() == load_config(out).paths.cards.resolve()   # 부모가 doc이면 같은 폴더
