"""`plan_gate` — 기획서 파싱·상태·단계 게이트·승인 도장·개정 (v1.12-p3, 결정 E24).

사용법:
    python -m scripts.plan_gate parse      --doc <out>              기획서.md → plan/plan.json
    python -m scripts.plan_gate status     --doc <out>              판·승인 상태(승인 토큰은 싣지 않음)
    python -m scripts.plan_gate check      --doc <out> --stage <단계> [--formats webbook,pdf] [--level general]
                                           [--project <루트>]
    python -m scripts.plan_gate show-token --doc <out>              사람이 읽는 기획서 요약 + 승인 토큰
    python -m scripts.plan_gate approve    --doc <out> --typed <승인 토큰> (--quote "<사용자가 쓴 말>" | --quote-stdin)
    python -m scripts.plan_gate revise     --doc <out> --why "<개정 사유>"
    python -m scripts.plan_gate outline    --doc <out>              승인된 기획서 6절 → draft_outline.json
                                                                    + plan/derived.json (S1 목차 파생, p4)
    python -m scripts.plan_gate migrate    --doc <out> [--yes]      기획서 없는 기존 원고 → plan/기획서.md 골격
                                                                    (사실 칸만, 판단 칸은 비움 — p6)

`approve`는 사용자가 직접 부르는 승인 명령(`/techdoc-plan-approve`) 경로에서만 쓴다 — 에이전트·autopilot·
다른 명령은 부르지 않는다(P0 「승인 명령(approve)을 에이전트가 직접 실행하지 않는다」). 승인 토큰(기획서 해시
앞 8자)은 사람이 보는 `show-token` 요약에만 보이고, check·status·parse·next_command·JSON 같은 기계용 출력에는
싣지 않는다. 게이트를 끄는 플래그·환경 변수는 없다(설계 노트 6.2).

종료 코드: 0 통과 · 1 막음(승인 없음·낡음·불완전·단계 요건·승인 거부) · 2 기획서 없음
· 4 설정 오류(인자·단계 이름·techdoc.project.yaml — `/techdoc-qc`와 같은 표). LLM 0회.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

from scripts.parse_toc import assign_analysis_tag, estimate_length
from techdoc_core.models import Outline
from techdoc_core.plan import PlanDoc, plan_sha256
from techdoc_core.plan.gate import (
    STAGES,
    TOKEN_RE,
    PlanApprovalError,
    PlanGateError,
    approve,
    approve_next_command,
    approve_ready_lines,
    check_gate,
    find_doc_dir,
    gate_exit_code,
    next_lines,
    parse_to_json,
    plan_render_formats,
    record_derived,
    revise,
)
from techdoc_core.qc.config import ConfigError, plugin_output_problem

OUTLINE_FILE = "draft_outline.json"


def derive_outline(plan: PlanDoc) -> dict:
    """기획서 6절 장 구성 → `draft_outline.json` 내용(기존 `Outline` 형식 그대로, 필드를 더하지 않음).

    장 → 섹션: id = 장 id(없으면 순번 — 기획서·영향 보고·V104가 같은 id로 장을 가리킨다), 제목 = 장 제목,
    subtopics = 장 주장 + 필요한 근거(나온 순서, 빈 칸·중복 없음), 분석 태그 = `parse_toc.assign_analysis_tag`,
    예상 분량 = `parse_toc.estimate_length`. 독자 = 2절 독자, 용어집 = 8절 용어 표. 결정적(같은 기획서 → 같은 값).
    """
    sections = []
    for i, ch in enumerate(plan.chapters):
        subtopics: list[str] = []
        for item in (ch.claim, *(e.need for e in ch.evidence)):
            item = (item or "").strip()
            if item and item not in subtopics:
                subtopics.append(item)
        title = ch.title.strip()
        sections.append({
            "id": ch.id.strip() or str(i + 1),
            "title": title,
            "subtopics": subtopics,
            "analysis_tags": assign_analysis_tag(title, subtopics),
            "estimated_length": estimate_length(len(subtopics)),
            "ref_ids": [],
        })
    data: dict = {"title": plan.title.strip(), "sections": sections,
                  "glossary": {t.term.strip(): t.meaning.strip() for t in plan.style.terms
                               if t.term.strip()}}
    readers = [r.who.strip() for r in plan.readers if r.who.strip()]
    if readers:
        data["target_audience"] = ", ".join(dict.fromkeys(readers))
    return Outline.from_dict(data).to_dict()


def outline_bytes(plan: PlanDoc) -> bytes:
    """`Outline.save`와 같은 꼴(들여쓰기 2·한글 그대로)의 바이트."""
    return json.dumps(derive_outline(plan), ensure_ascii=False, indent=2).encode("utf-8")


def write_outline(out_dir) -> tuple[Path, list[Path]]:
    """승인된 최신 기획서에서 `draft_outline.json`을 만들고 `plan/derived.json`에 묶는다.

    승인·완전성·검토가 맞지 않으면 `PlanGateError`(아무것도 쓰지 않음). 장 구성이 빈 기획서(덱 단독)는
    `ValueError`. 승인을 대신하지 않는다 — 도장은 사용자의 승인 명령만 찍는다."""
    from techdoc_core.plan.gate import check_for_derivation

    r = check_for_derivation(out_dir)
    if not r.ok:
        raise PlanGateError(r)
    doc = Path(r.doc)
    plan = _read_plan(doc)
    if not plan.chapters:
        raise ValueError("기획서 6절 장 구성이 없음(덱 단독 기획) — 책 목차를 만들지 않는다")
    _, kept = record_derived(doc, {OUTLINE_FILE: outline_bytes(plan)})
    return doc / OUTLINE_FILE, kept


def _read_plan(doc: Path) -> PlanDoc:
    """기획서.md를 읽기만 한다(plan.json은 승인·parse가 쓴다 — 여기서 고치면 낡음 판정을 덮게 된다)."""
    import warnings

    from techdoc_core.plan import PlanParseWarning, parse_plan_md

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md((doc / "plan" / "기획서.md").read_bytes().decode("utf-8"))


def _read_stdin() -> str:
    """승인 문구(표준 입력) — 바이트를 UTF-8로 읽어 그대로(끝 줄바꿈만 approve가 다듬는다)."""
    buf = getattr(sys.stdin, "buffer", None)
    if buf is not None:
        return buf.read().decode("utf-8", errors="replace")
    return sys.stdin.read()


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # argparse 기본(종료 2)은 「기획서 없음」과 겹친다 → 설정 오류 4
        raise _UsageError(message)


def _build() -> argparse.ArgumentParser:
    ap = _Parser(description="TechDoc 기획 게이트 (결정 E24)")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_Parser)
    for name in ("parse", "status", "check", "show-token", "approve", "revise", "outline", "migrate"):
        sp = sub.add_parser(name)
        sp.add_argument("--doc", required=True, help="문서 출력 폴더(<out>)")
        sp.add_argument("--json", action="store_true", help="결과를 JSON 한 덩이로")
        if name in ("check", "status"):
            sp.add_argument("--project", default=None, help="위로 찾기를 멈출 프로젝트 루트(명시)")
        if name == "check":
            sp.add_argument("--stage", required=True, help=" · ".join(STAGES))
            sp.add_argument("--formats", default="", help="렌더·덱 형식(쉼표 구분). render에서 비우면 기획서 3절 매체에서 정한다")
            sp.add_argument("--level", default=None, help="판 수준(edition 단계)")
            sp.add_argument("--outline", default=None, help="그 단계가 읽을 목차 파일(승인된 프로젝트는 파생 목차만)")
        elif name == "approve":
            sp.add_argument("--typed", required=True, help="사용자가 입력한 승인 토큰(8자)")
            q = sp.add_mutually_exclusive_group(required=True)
            q.add_argument("--quote", help="사용자가 쓴 승인 문구 그대로")
            q.add_argument("--quote-stdin", action="store_true",
                           help="승인 문구를 표준 입력에서 그대로 읽음(셸 펼침 없이 — 따옴표 heredoc과 함께)")
            sp.add_argument("--mode", default="직접", help="승인 방식 — 「직접」만 받는다")
        elif name == "migrate":
            sp.add_argument("--yes", action="store_true",
                            help="이전하면 승인 전까지 렌더·내보내기도 막힌다는 것을 사용자가 확인함")
        elif name == "revise":
            sp.add_argument("--why", required=True, help="개정 사유")
    return ap


def _emit(args, data: dict, lines: list[str]) -> None:
    if getattr(args, "json", False):
        print(json.dumps(data, ensure_ascii=False, sort_keys=True))
    else:
        for ln in lines:
            print(ln)


def _check_lines(r) -> list[str]:
    head = f"plan_gate {r.stage}: {r.reason}" + (f" — {r.detail}" if r.detail else "")
    return [head] + (next_lines(r.next_command) if not r.ok else [])


def _show_token(out: Path) -> int:
    """사람이 읽는 기획서 요약 + 승인 토큰. 에이전트는 이 토큰을 approve에 넣지 않는다."""
    doc = find_doc_dir(out)
    if doc is None:
        print(f"기획서 없음 — {out / 'plan' / '기획서.md'}", file=sys.stderr)
        return 2
    md = doc / "plan" / "기획서.md"
    try:
        plan = parse_to_json(doc)
    except ValueError as e:
        print(f"기획서를 읽지 못함 — {' '.join(str(e).split())}", file=sys.stderr)
        return 1
    print("── 기획서 요약 (사람이 읽고 승인 여부를 정하는 화면) ──")
    print(f"제목: {plan.title}  ·  종류: {plan.kind}  ·  판: rev{plan.revision}")
    print(f"형식: {', '.join(f.media for f in plan.formats) or '없음'}  ·  "
          f"수준: {', '.join(plan.levels()) or '없음'}")
    for m in plan.messages:
        print(f"  {m.id}: {m.text}")
    for c in plan.chapters:
        print(f"  {c.id} {c.title}  (메시지 {', '.join(c.message_ids)} · 시각 {len(c.visuals)})")
    for line in approve_ready_lines("plan", plan_sha256(md)[:8], doc):  # 그대로 칠 한 줄(검증 F3 V-63)
        print(line)
    return 0


def _outline(args, out: Path) -> int:
    """S1 목차 파생. 종료 0 만듦 · 1 막음(승인 없음·낡음·불완전·장 구성 없음) · 2 기획서 없음."""
    try:
        path, kept = write_outline(out)
    except PlanGateError as e:
        r = e.result
        _emit(args, r.to_dict(), _check_lines(r))
        return gate_exit_code(r)
    except ValueError as e:
        print(f"거부 — {e}", file=sys.stderr)
        return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    lines = [f"목차 파생 — {path} ({len(data['sections'])}개 섹션, 기획서에서 만듦)",
             f"묶음: {path.parent / 'plan' / 'derived.json'}"]
    lines += [f"[보관] 기획서에서 만든 것이 아닌 옛 목차 → {k}" for k in kept]
    lines.append("목차를 고치려면 draft_outline.json이 아니라 기획서를 개정한다(손으로 고친 목차 = 낡음).")
    _emit(args, {"outline": str(path), "sections": len(data["sections"]),
                 "kept": [str(k) for k in kept]}, lines)
    return 0


def _migrate(args, out: Path) -> int:
    """기존 프로젝트 이전 골격(노트 6.4). 종료 0 만듦 · 1 거부(plan/이 이미 있음, 또는 --yes 없음 — 알림만)
    · 2 옮길 기존 원고 없음."""
    from techdoc_core.plan.gate import MIGRATE_WARNING
    from techdoc_core.plan.migrate import MigrateError, check_migratable, migrate

    try:
        check_migratable(out)
        if not args.yes:
            print(f"확인 필요 — {MIGRATE_WARNING}", file=sys.stderr)
            print(f"사용자에게 확인받은 뒤 다시: python -m scripts.plan_gate migrate --doc {out} --yes "
                  "(아무것도 쓰지 않음)", file=sys.stderr)
            return 1
        md = migrate(out)
    except MigrateError as e:
        print(f"거부 {e.reason}: {e}", file=sys.stderr)
        return 2 if e.reason == "no_manuscript" else 1
    plan = _read_plan(md.parent.parent)
    lines = [f"기획서 골격 — {md} (장 {len(plan.chapters)}개, 사실 칸만 옮김 · 판단 칸은 비움)",
             f"기존 카드·KeyRef·원고 JSON은 바꾸지 않았다. 이제 이 폴더는 기획 중 — {MIGRATE_WARNING}.",
             f"다음: /techdoc-plan --from-existing -o {out}  (인터뷰로 목적·독자·메시지·시각 계획·디자인 방향을 채움)"]
    _emit(args, {"plan": str(md), "chapters": len(plan.chapters)}, lines)
    return 0


def _run(args) -> int:
    out = Path(args.doc)
    problem = plugin_output_problem(out)  # 플러그인 폴더 안 문서 폴더는 거부(검증 F3 리뷰 I-2)
    if problem:
        print(f"[CONFIG ERROR] {problem} — 종료 코드 4", file=sys.stderr)
        return 4
    if args.cmd == "show-token":
        return _show_token(out)
    if args.cmd == "outline":
        return _outline(args, out)
    if args.cmd == "migrate":
        return _migrate(args, out)
    if args.cmd == "parse":
        try:
            plan = parse_to_json(out)
        except FileNotFoundError as e:
            print(f"기획서 없음 — {e}", file=sys.stderr)
            return 2
        except ValueError as e:
            print(f"기획서를 읽지 못함 — {' '.join(str(e).split())}", file=sys.stderr)
            return 1
        _emit(args, {"revision": plan.revision, "parse_warnings": len(plan.parse_warnings)},
              [f"plan.json 갱신 — rev{plan.revision} (파서 알림 {len(plan.parse_warnings)}건)"])
        return 0
    if args.cmd in ("check", "status"):
        if args.cmd == "check":
            formats = tuple(x.strip() for x in args.formats.split(",") if x.strip())
            derived = None
            if args.stage == "render" and not formats:
                # 형식을 주지 않으면 render.py와 같이 기획서 3절에서 정한다(v1.12 최종 리뷰 I2)
                derived = plan_render_formats(out, project=args.project)
                formats = derived or ()
            r = check_gate(out, args.stage, formats=formats, level=args.level, project=args.project,
                           outline=args.outline)
            data, lines = r.to_dict(), _check_lines(r)
            if derived is not None:
                data["render_formats"] = list(derived)
                lines.append(f"렌더 형식(기획서 3절에서): {','.join(derived) or '없음'}")
            _emit(args, data, lines)
        else:
            r = check_gate(out, "research", project=args.project)
            lines = [f"기획서: {'없음' if r.reason == 'no_plan' else f'rev{r.revision} ({r.doc})'}",
                     f"상태: {r.reason}" + (f" — {r.detail}" if r.detail else "")]
            if not r.ok:
                lines += next_lines(r.next_command)
            _emit(args, r.to_dict(), lines)
        return gate_exit_code(r)
    try:
        if args.cmd == "approve":
            if not TOKEN_RE.fullmatch(args.typed):
                print("거부 typed: 승인 토큰 형식이 아님(소문자 16진 8자 `^[0-9a-f]{8}$`) — 아무것도 쓰지 않음",
                      file=sys.stderr)
                return 1
            quote = _read_stdin() if args.quote_stdin else args.quote
            stamp = approve(out, typed=args.typed, quote=quote, mode=args.mode)
            for note in stamp.notes:
                print(f"[알림] {note}", file=sys.stderr)
            _emit(args, stamp.to_dict(), [f"승인 — 기획서 rev{stamp.revision} ({stamp.at})"])
        else:
            imp = revise(out, why=args.why)
            _emit(args, imp.to_dict(),
                  [f"개정 rev{imp.from_revision} → rev{imp.to_revision} — 다시 쓸 장: "
                   f"{', '.join(imp.chapters_to_rewrite) or '없음'}",
                   f"영향 보고: {out / 'plan' / 'history' / f'rev{imp.from_revision}' / 'impact.json'}",
                   "다음: 바뀐 부분 재검토·완전성 검사 → 사용자가 "
                   + approve_next_command("plan", out)])
    except PlanApprovalError as e:
        print(f"거부 {e}", file=sys.stderr)
        return 2 if e.reason == "no_plan" else 1
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        args = _build().parse_args(argv)
        return _run(args)
    except _UsageError as e:
        print(f"[CONFIG ERROR] 인자 — {e} — 종료 코드 4", file=sys.stderr)
        return 4
    except ConfigError as e:
        print(f"[CONFIG ERROR] {' '.join(str(e).split())} — 종료 코드 4", file=sys.stderr)
        return 4
    except ValueError as e:  # 모르는 단계 이름
        print(f"[CONFIG ERROR] {e} — 종료 코드 4", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
