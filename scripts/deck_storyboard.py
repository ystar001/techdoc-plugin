"""`deck_storyboard` — 덱 콘티 승인 관문: 상태·판정·사람이 보는 요약·승인 도장 (v1.12-h5, 결정 E25).

사용법:
    python -m scripts.deck_storyboard status     --doc <out> [--deck-dir D] [--json]   상태(승인 토큰은 싣지 않음)
    python -m scripts.deck_storyboard check      --doc <out> [--deck-dir D] [--json]   ④·⑤ 진입 판정
    python -m scripts.deck_storyboard show       --doc <out> [--deck-dir D]            콘티 표 전체 + 상태(토큰 없음)
    python -m scripts.deck_storyboard show-token --doc <out> [--deck-dir D]            콘티 표 전체 + 승인 토큰
                                                 (사용자 전용 /techdoc-deck-approve만 — 막힌 콘티엔 토큰 없음)
    python -m scripts.deck_storyboard approve    --doc <out> [--deck-dir D] --typed <승인 토큰>
                                                 (--quote "<사용자가 쓴 말>" | --quote-stdin)

덱 폴더는 `<out>/render/deck`(콘티 `storyboard_<장>.md`·도장 `storyboard_approval.json`), `--deck-dir`로 바꿀 수 있다.
`approve`는 사용자가 직접 부르는 `/techdoc-deck-approve` 경로에서만 쓴다 — 에이전트·autopilot·다른 명령은
부르지 않는다(P0-14). 승인 토큰(콘티 묶음 해시 앞 8자)은 `show-token`에만 보이고 check·status·show·JSON에는
없다. `show-token`도 사용자 전용 명령 문서에서만 부른다 — 모델이 부르는 `/techdoc-deck`은 `show`를 쓴다.
게이트를 끄는 플래그·환경 변수는 없다.

종료 코드: 0 통과 · 1 막음(승인 없음·낡음·콘티 막음·승인 거부) · 2 콘티 없음 · 4 설정 오류(인자·
techdoc.project.yaml) · 5 기획 게이트가 덱 단계를 막음. LLM 0회.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

from techdoc_core.deck.storyboard import (
    STAMP_FILE,
    TOKEN_RE,
    StoryboardApprovalError,
    approve_storyboard,
    bundle_sha256,
    check_storyboard,
    deck_dir,
    read_storyboards,
    storyboard_files,
)
from techdoc_core.plan.gate import (
    PLAN_REFUSED_EXIT,
    approve_next_command,
    approve_ready_lines,
    next_lines,
)
from techdoc_core.qc.config import ConfigError, plugin_output_problem


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # argparse 기본(종료 2)은 「콘티 없음」과 겹친다 → 설정 오류 4
        raise _UsageError(message)


def _build() -> argparse.ArgumentParser:
    ap = _Parser(description="TechDoc 덱 콘티 승인 관문 (결정 E25)")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_Parser)
    for name in ("status", "check", "show", "show-token", "approve"):
        sp = sub.add_parser(name)
        sp.add_argument("--doc", required=True, help="문서 출력 폴더(<out>)")
        sp.add_argument("--deck-dir", default=None, help="덱 폴더(기본 <out>/render/deck)")
        sp.add_argument("--project", default=None, help="위로 찾기를 멈출 프로젝트 루트(명시)")
        sp.add_argument("--json", action="store_true", help="결과를 JSON 한 덩이로")
        if name == "approve":
            sp.add_argument("--typed", required=True, help="사용자가 입력한 승인 토큰(8자)")
            q = sp.add_mutually_exclusive_group(required=True)
            q.add_argument("--quote", help="사용자가 쓴 승인 문구 그대로")
            q.add_argument("--quote-stdin", action="store_true",
                           help="승인 문구를 표준 입력에서 그대로 읽음(셸 펼침 없이 — 따옴표 heredoc과 함께)")
            sp.add_argument("--mode", default="직접", help="승인 방식 — 「직접」만 받는다")
    return ap


def _read_stdin() -> str:
    buf = getattr(sys.stdin, "buffer", None)
    if buf is not None:
        return buf.read().decode("utf-8", errors="replace")
    return sys.stdin.read()


def _exit(r) -> int:
    if r.ok:
        return 0
    return {"plan": PLAN_REFUSED_EXIT, "no_storyboard": 2}.get(r.reason, 1)


def _emit(args, data: dict, lines: list[str]) -> None:
    if args.json:
        print(json.dumps(data, ensure_ascii=False, sort_keys=True))
    else:
        for ln in lines:
            print(ln)


def _show(out: Path, folder: Path, *, token: bool) -> int:
    """사람이 읽는 콘티 표 전체 + 상태. `token`이면(사용자 전용 `/techdoc-deck-approve`의 show-token) 승인할 수
    있는 상태(승인 없음·낡음·이미 승인)에서만 승인 토큰을 덧붙인다 — 막힌 콘티(기획 게이트·콘티 막음)에는 토큰
    대신 막힌 까닭만 보이고 종료 코드로 알린다(리뷰 1차 M5). `show`(모델이 부르는 `/techdoc-deck`)는 토큰을
    싣지 않는다(리뷰 1차 I1)."""
    first = check_storyboard(out, folder=folder)
    if first.reason == "plan":  # 기획이 막혔으면 콘티 유무보다 먼저 — 까닭과 다음 명령(검증 V-25)
        print(f"기획 승인이 먼저 — {first.detail}", file=sys.stderr)
        for line in next_lines(first.next_command):
            print(line, file=sys.stderr)
        return _exit(first)
    if not storyboard_files(folder):
        print(f"콘티 없음 — {folder}", file=sys.stderr)
        return 2
    print("── 콘티 요약 (사람이 읽고 승인 여부를 정하는 화면) ──")
    for name, head, rows in read_storyboards(folder):
        print(f"\n[{name}]")
        print("| " + " | ".join(head) + " |")
        print("|" + "---|" * len(head))
        for row in rows:
            print("| " + " | ".join(row.get(h, "") for h in head) + " |")
    r = check_storyboard(out, folder=folder)
    print(f"\n상태: {r.reason}" + (f" — {r.detail}" if r.detail else ""))
    approvable = r.ok or r.reason in ("not_approved", "stale")
    if not approvable:
        print("승인할 수 없는 상태 — 위 까닭을 먼저 고친다" + (f" (다음: {r.next_command})" if r.next_command else ""))
        return _exit(r)
    if not token:
        for line in next_lines(approve_next_command("deck", out)):
            print(line)
        return 0
    for line in approve_ready_lines("deck", bundle_sha256(folder)[0][:8], out):  # 그대로 칠 한 줄(검증 F3 V-63)
        print(line)
    return 0


def _run(args) -> int:
    out = Path(args.doc)
    problem = plugin_output_problem(out)  # 플러그인 폴더 안 문서 폴더는 거부(검증 F3 리뷰 I-2)
    if problem:
        print(f"[CONFIG ERROR] {problem} — 종료 코드 4", file=sys.stderr)
        return 4
    folder = Path(args.deck_dir) if args.deck_dir else deck_dir(out)
    if args.cmd in ("show", "show-token"):
        return _show(out, folder, token=args.cmd == "show-token")
    if args.cmd in ("check", "status"):
        r = check_storyboard(out, project=args.project, folder=folder)
        lines = [f"deck_storyboard {args.cmd}: {r.reason}" + (f" — {r.detail}" if r.detail else "")]
        if not r.ok:
            lines += next_lines(r.next_command)
        _emit(args, r.to_dict(), lines)
        return _exit(r)
    if not TOKEN_RE.fullmatch(args.typed):
        print("거부 typed: 승인 토큰 형식이 아님(소문자 16진 8자 `^[0-9a-f]{8}$`) — 아무것도 쓰지 않음",
              file=sys.stderr)
        return 1
    quote = _read_stdin() if args.quote_stdin else args.quote
    try:
        stamp = approve_storyboard(out, typed=args.typed, quote=quote, mode=args.mode, project=args.project,
                                   folder=folder)
    except StoryboardApprovalError as e:
        print(f"거부 {e}", file=sys.stderr)
        return {"no_storyboard": 2, "plan": PLAN_REFUSED_EXIT}.get(e.reason, 1)
    for note in stamp.notes:
        print(f"[알림] {note}", file=sys.stderr)
    _emit(args, {"stamp": str(folder / STAMP_FILE), "files": sorted(stamp.files), "at": stamp.at},
          [f"콘티 승인 — {len(stamp.files)}개 파일 ({stamp.at}) → {folder / STAMP_FILE}"])
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return _run(_build().parse_args(argv))
    except _UsageError as e:
        print(f"[CONFIG ERROR] 인자 — {e} — 종료 코드 4", file=sys.stderr)
        return 4
    except ConfigError as e:
        print(f"[CONFIG ERROR] {' '.join(str(e).split())} — 종료 코드 4", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
