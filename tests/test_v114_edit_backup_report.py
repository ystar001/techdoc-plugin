"""편집 고침 백업·남은 지적 보고 — edit_check --backup·--report (v1.14 Task 4 리뷰 I1·I2).

`--backup --round N`은 넘길 지적의 대상 카드마다 회차 백업 `cards/_backup/<id>_card_pre_edit_r<N>.json`을 한 번 만든다
(이미 있으면 덮어쓰지 않음). `--after`는 그 백업만 기준으로 대조·되돌림한다 — 작성자가 다른 백업을 더 만들어도 흔들리지
않는다. `--report`는 모든 회차를 합쳐 남은 지적을 회차 표시와 함께 낸다.
"""
import json
import subprocess
import sys
from pathlib import Path

from techdoc_core.edit.preserve import edit_backup_path

PLUGIN = Path(__file__).resolve().parent.parent
Q = "수온은 평균 30%였다."


def _c(body, cid="1.1"):
    return {"card_id": cid, "sections": {"sec1": {"title": "개요", "body": body}}}


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _card(out, body, cid="1.1"):
    _w(out / "cards" / f"{cid}_card.json", _c(body, cid))


def _f(fid="E1", quote=Q, target="1.1", kind="term"):
    return {"id": fid, "kind": kind, "target": target, "quote": quote, "why": "w", "fix": "f",
            "severity": "high"}


def _handoff(out, n, findings, dropped=()):
    _w(out / "edit" / f"handoff_r{n}.json", {"findings": findings, "dropped": list(dropped)})


def _cli(out, *args):
    return subprocess.run([sys.executable, "-m", "scripts.edit_check", "--doc", str(out), *args],
                          cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")


def test_backup_name_and_no_overwrite(tmp_path):
    out = tmp_path / "output"
    _card(out, Q + " 센서는 12대다.")
    _card(out, "다른 카드다.", cid="1.2")
    _handoff(out, 1, [_f()])
    p = _cli(out, "--round", "1", "--backup")
    assert p.returncode == 0, p.stdout + p.stderr
    b = edit_backup_path(out, "1.1", 1)
    assert b == out / "cards" / "_backup" / "1.1_card_pre_edit_r1.json"
    assert json.loads(b.read_text(encoding="utf-8"))["sections"]["sec1"]["body"].startswith(Q)
    assert not edit_backup_path(out, "1.2", 1).exists()  # 지적 없는 카드는 백업하지 않음
    # 카드를 고친 뒤 다시 불러도 덮어쓰지 않는다
    _card(out, "고친 글이다.")
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    assert json.loads(b.read_text(encoding="utf-8"))["sections"]["sec1"]["body"].startswith(Q)


def test_backup_without_handoff_is_error(tmp_path):
    out = tmp_path / "output"
    _card(out, Q)
    assert _cli(out, "--round", "1", "--backup").returncode == 4


def test_after_uses_pre_edit_backup_not_writer_backup(tmp_path):
    """작성자가 반쯤 고친 상태를 더 늦은 이름의 백업으로 남겨도 --after는 회차 백업과 견준다."""
    out = tmp_path / "output"
    _card(out, Q + " 센서는 12대다.")
    _handoff(out, 1, [_f()])
    assert _cli(out, "--round", "1", "--backup").returncode == 0
    # 작성자가 30%를 지운 중간 상태를 늦은 이름으로 백업해 두고, 같은 상태로 저장
    _w(out / "cards" / "_backup" / "1.1_card_20991231_235959_pre_write.json", _c("수온 안내다. 센서는 12대다."))
    _card(out, "수온 안내다. 센서는 12대다.")
    p = _cli(out, "--round", "1", "--after")
    assert p.returncode == 3, p.stdout + p.stderr
    r = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert "1.1" in r["restored"] and r["retry"] == ["E1"]
    back = json.loads((out / "cards" / "1.1_card.json").read_text(encoding="utf-8"))
    assert Q in back["sections"]["sec1"]["body"]  # 회차 백업으로 되돌림


def test_after_without_round_backup_is_unverified(tmp_path):
    """회차 백업이 없으면 다른 이름의 백업이 있어도 「백업 없음」."""
    out = tmp_path / "output"
    _card(out, "수온 안내는 30%다.")
    _handoff(out, 1, [_f()])
    _w(out / "cards" / "_backup" / "1.1_card_20261209_100000_pre_write.json", _c(Q))
    p = _cli(out, "--round", "1", "--after")
    assert p.returncode == 3
    r = json.loads((out / "edit" / "edit_result_r1.json").read_text(encoding="utf-8"))
    assert "백업 없음" in r["unverified"]["1.1"] and r["remaining"] == ["E1"]


def _result(out, n, **kw):
    base = {"fixed": [], "kept": {}, "retry": [], "remaining": [], "restored": {}, "unverified": {}}
    _w(out / "edit" / f"edit_result_r{n}.json", {**base, **kw})


def test_report_merges_rounds(tmp_path):
    out = tmp_path / "output"
    _card(out, "글.")
    _card(out, "글.", cid="2.1")
    # 1회차: E1 kept · E2 남음(2회차에 같은 자리를 고침) · E3 보존 확인 못 함 · D1 넘기지 않음
    _handoff(out, 1, [_f("A-01", "가 문장."), _f("A-02", "나 문장."), _f("A-03", "다 문장.", target="2.1")],
             dropped=[{"id": "A-09", "why": "인용이 대상 카드의 글에 글자 그대로 없음"}])
    _result(out, 1, fixed=[], kept={"A-01": "원문이 맞다"}, remaining=["A-02", "A-03"],
            unverified={"2.1": "백업 없음 — 보존을 확인하지 못함"})
    # 2회차: 같은 자리 「나 문장.」을 새 id로 고침 · 새 지적 A-02는 남음
    _handoff(out, 2, [_f("A-01", "나 문장."), _f("A-02", "라 문장.")])
    _result(out, 2, fixed=["A-01"], remaining=["A-02"])
    p = _cli(out, "--report")
    assert p.returncode == 0, p.stdout + p.stderr
    lines = p.stdout.splitlines()
    text = p.stdout
    assert any(ln.startswith("r1") and "A-01" in ln and "원문이 맞다" in ln for ln in lines)  # 1회차 kept
    assert any(ln.startswith("r1") and "A-03" in ln for ln in lines)  # 1회차 남음(뒤에서 안 고침)
    assert any(ln.startswith("r1") and "2.1" in ln and "백업 없음" in ln for ln in lines)  # unverified
    assert any(ln.startswith("r1") and "A-09" in ln for ln in lines)  # dropped
    assert any(ln.startswith("r2") and "A-02" in ln and "라 문장." in ln for ln in lines)  # 마지막 회차 남음
    assert "나 문장." not in text  # 2회차에 고친 자리는 빠진다


def test_report_none_left(tmp_path):
    out = tmp_path / "output"
    _handoff(out, 1, [_f()])
    _result(out, 1, fixed=["E1"])
    p = _cli(out, "--report")
    assert p.returncode == 0 and "남은 지적 없음" in p.stdout


def test_report_without_results(tmp_path):
    out = tmp_path / "output"
    (out / "edit").mkdir(parents=True)
    assert _cli(out, "--report").returncode == 4
