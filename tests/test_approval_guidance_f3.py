"""검증 F3 — 승인 안내(V-15·V-23·V-26·V-63).

- V-15: not_approved 안내에 `--doc <절대 경로>`가 붙는다(기본 아닌 출력 폴더에서도 같은 폴더를 승인).
- V-63: show-token이 자리표시(`<승인 토큰>`) 대신 토큰과 `--doc`을 채운 「그대로 칠 한 줄」을 찍는다. HTML 이스케이프 없음.
- V-26: 기획·콘티의 안내 문구가 한 꼴(공용 함수)에서 나온다.
- V-23: 없는 `--doc` 폴더(오타)는 「기획서 없음 → 새 기획」이 아니라 「출력 폴더 없음」으로 알린다.
"""
from __future__ import annotations

import re
from pathlib import Path

from scripts import plan_gate as cli
from techdoc_core.plan.gate import (
    approve_next_command,
    approve_ready_lines,
    check_gate,
    parse_approve_args,
)
from tests.test_deck_command import _deck_dir, _sb, _token, _write_board
from tests.test_plan_gate import _out, _typed

READY = re.compile(r'^/techdoc-(plan|deck)-approve [0-9a-f]{8} --doc "[^"<>]+"$')


def test_f3_v15_not_approved_next_command_has_abs_doc(tmp_path, capsys):
    out = _out(tmp_path)
    r = check_gate(out, "write")
    assert r.reason == "not_approved"
    assert f'--doc "{out.resolve()}"' in r.next_command
    assert r.next_command.startswith("/techdoc-plan-approve --doc ")
    assert _typed(out) not in r.next_command  # 기계용 출력에는 토큰 없음(그대로)
    capsys.readouterr()
    assert cli.main(["status", "--doc", str(out)]) == 1
    text = capsys.readouterr().out
    assert f'/techdoc-plan-approve --doc "{out.resolve()}"' in text


def test_f3_v63_plan_show_token_prints_ready_line(tmp_path, capsys):
    out = _out(tmp_path)
    tok = _typed(out)
    capsys.readouterr()
    assert cli.main(["show-token", "--doc", str(out)]) == 0
    lines = capsys.readouterr().out.splitlines()
    ready = [ln for ln in lines if READY.match(ln)]
    assert ready == [f'/techdoc-plan-approve {tok} --doc "{out.resolve()}"']
    text = "\n".join(lines)
    assert "<승인 토큰>" not in text and "&lt;" not in text and "&gt;" not in text


def test_f3_v63_deck_show_token_prints_ready_line(tmp_path, approved_plan, capsys):
    out = approved_plan(tmp_path / "out")
    _write_board(out)
    tok = _token(out)
    code, text = _sb(["show-token", "--doc", str(out)], capsys)
    assert code == 0
    ready = [ln for ln in text.splitlines() if READY.match(ln)]
    assert ready == [f'/techdoc-deck-approve {tok} --doc "{out.resolve()}"']
    assert "<승인 토큰>" not in text and "&lt;" not in text
    # 모델이 부르는 show·check에는 토큰 없이, --doc을 채운 안내
    code, text = _sb(["check", "--doc", str(out)], capsys)
    assert tok not in text and f'/techdoc-deck-approve --doc "{out.resolve()}"' in text
    code, text = _sb(["show", "--doc", str(out)], capsys)
    assert tok not in text and f'/techdoc-deck-approve --doc "{out.resolve()}"' in text
    assert _deck_dir(out).is_dir()


def test_f3_v26_one_wording_for_plan_and_deck(tmp_path):
    p = approve_next_command("plan", tmp_path)
    d = approve_next_command("deck", tmp_path)
    assert p.replace("plan", "X").replace("기획서", "Y") == d.replace("deck", "X").replace("콘티", "Y")
    lp = approve_ready_lines("plan", "1a2b3c4d", tmp_path)
    ld = approve_ready_lines("deck", "1a2b3c4d", tmp_path)
    assert [x.replace("plan", "X").replace("기획서", "Y") for x in lp] == \
           [x.replace("deck", "X").replace("콘티", "Y") for x in ld]
    assert lp[0] == "승인 토큰: 1a2b3c4d"


def test_f3_v26_command_docs_use_same_wording():
    """명령 문서(승인 두 개·기획·덱)는 자리표시를 사용자에게 옮겨 적으라 하지 않는다."""
    cmd = Path(__file__).resolve().parents[1] / "commands"
    for name in ("techdoc-plan-approve.md", "techdoc-deck-approve.md", "techdoc-plan.md", "techdoc-deck.md",
                 "techdoc-outline.md"):
        t = (cmd / name).read_text(encoding="utf-8")
        assert "approve <승인 토큰>" not in t, name
        assert "approve <토큰>" not in t, name


READY_NO_TOKEN = re.compile(r'^/techdoc-(plan|deck)-approve --doc "[^"]+"$')


def test_f3_r1_i1_next_command_is_only_the_command(tmp_path, approved_plan, capsys):
    """리뷰 I-1 — 「다음:」 칠 줄에는 명령만(설명은 다음 줄), 토큰을 모르니 --doc만."""
    out = _out(tmp_path / "p")
    r = check_gate(out, "write")
    assert READY_NO_TOKEN.fullmatch(r.next_command)
    capsys.readouterr()
    cli.main(["status", "--doc", str(out)])
    lines = capsys.readouterr().out.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("다음: "))
    assert READY_NO_TOKEN.fullmatch(lines[i][len("다음: "):])
    assert "에이전트는 승인도 승인 토큰 조회도 실행하지 않는다" in lines[i + 1]
    # 콘티도 같은 꼴
    d = approved_plan(tmp_path / "d")
    _write_board(d)
    from techdoc_core.deck.storyboard import check_storyboard

    assert READY_NO_TOKEN.fullmatch(check_storyboard(d).next_command)


def test_f3_r1_i1_lines_parse_by_approve_rule(tmp_path, approved_plan, capsys):
    """리뷰 I-1 — 안내 줄을 그대로 치면 승인 명령 입력 분석(첫 낱말 = 토큰, --doc 옵션)이 그대로 읽는다."""
    out = _out(tmp_path / "p")
    tok = _typed(out)
    capsys.readouterr()
    cli.main(["show-token", "--doc", str(out)])
    ready = capsys.readouterr().out.splitlines()[-1]
    args = ready.split(" ", 1)[1]  # 슬래시 명령 이름 뒤가 $ARGUMENTS
    assert parse_approve_args(args)[:2] == (tok, str(out.resolve()))
    assert parse_approve_args(args + " 이대로 진행해 주세요")[:2] == (tok, str(out.resolve()))
    # 「다음:」 줄(토큰 없음) → 토큰 없을 때 분기
    nxt = check_gate(out, "write").next_command.split(" ", 1)[1]
    assert parse_approve_args(nxt)[:2] == (None, str(out.resolve()))
    # 덱 show-token 마지막 줄
    d = approved_plan(tmp_path / "d")
    _write_board(d)
    code, text = _sb(["show-token", "--doc", str(d)], capsys)
    assert code == 0
    last = text.strip().splitlines()[-1]
    assert parse_approve_args(last.split(" ", 1)[1])[:2] == (_token(d), str(d.resolve()))


def test_f3_r1_i1_no_doc_tells_agent_to_run_approve():
    """승인은 사용자 전용 — 에이전트에게 그 줄을 실행하라는 문구가 없다."""
    root = Path(__file__).resolve().parents[1]
    bad = re.compile(r"(에이전트|Claude|모델|메인 세션)[^\n。.]{0,30}(승인 명령|approve)[^\n.]{0,20}(실행한다|부른다|입력한다)")
    for p in [*root.glob("commands/*.md"), *root.glob("agents/*.md"), root / "USAGE.md", root / "README.md"]:
        assert not bad.search(p.read_text(encoding="utf-8")), p.name


def test_f3_v23_missing_doc_folder_says_folder_missing(tmp_path, capsys):
    missing = tmp_path / "outptu"  # 오타
    r = check_gate(missing, "research")
    assert r.reason == "no_plan" and not r.ok
    assert "출력 폴더가 없음" in r.detail and str(missing.resolve()) in r.detail
    assert "오타" in r.next_command
    capsys.readouterr()
    assert cli.main(["status", "--doc", str(missing)]) == 2
    assert "출력 폴더가 없음" in capsys.readouterr().out
