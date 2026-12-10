"""자율 모드 단계별 실제 슬래시 명령과 반복 지시문 (v1.14, 설계 10.1·10.2) — 한 곳.

`stage_command`가 단계마다 wake-up이 실행할 슬래시 명령 한 줄(또는 둘)을 만든다. 스크립트가 직접 하는
단계(outline)는 None — quality는 `/techdoc-qc`. 인자는 각 `commands/techdoc-*.md` argument-hint에 있는 것만 쓴다.
`LOOP_PROMPT`는 반복 지시문의 유일한 정본 — 시작 스크립트·재개 명령이 이것을 출력한다. LLM 호출 0회.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# 시작 인자 중 config에 저장하는 키(명령 문서 인자표와 같은 뜻)
START_ARG_KEYS = ("toc", "domain", "style", "depth", "ref", "no_deep_dive")

LOOP_PROMPT = """techdoc autopilot loop iteration for output directory: {output_dir}

1. cd "${{CLAUDE_PLUGIN_ROOT}}" 한 뒤 python -m scripts.autopilot_step --doc "{output_dir}" 를 실행한다.
2. stdout JSON의 status를 읽는다.
   - "run": command 값의 슬래시 명령을 그대로 실제 실행한다(여러 줄이면 줄마다 차례로 실행). 그 명령이 사용자 확인을 물으면 기본값으로 진행한다.
     「다시 내기:」로 시작하는 줄은 명령이 아니라 위 명령 모두를 실행할 때 지킬 지시다 — 같은 단계를 다시 내보낸 것이니
     이전 시도의 산출물을 지우지 말고, 판정 까닭에 적힌 빠진 것만 채운다.
     기획 승인 명령은 어떤 경우에도 실행하지 않는다(승인은 사용자 전용). 명령이 끝나면(성공·실패 무관) ScheduleWakeup
     delaySeconds=60, reason="techdoc autopilot continuation".
   - "continue": ScheduleWakeup delaySeconds=next_wake_up_seconds, reason="techdoc autopilot continuation".
   - "done" 또는 "halt": 루프를 멈추고 reason·autopilot.log 끝부분을 사용자에게 보고한다. done의 user_steps(사용자
     단계로 남은 것 — 덱·표지 설계)는 한 줄씩 그대로 전한다. 그 단계를 대신 실행하지 않는다.
"""


# 같은 단계를 다시 내보낼 때(attempt ≥ 2) 명령 뒤에 붙이는 한 줄 — 까닭은 `done.stage_done`이 돌려준 그대로
RETRY_LINE = "다시 내기: 이전 시도의 산출물이 있다: 지우지 말고, 빠진 것만 채운다(판정 까닭: {why})"
# quality 전용 — 까닭(`done._quality_done`)이 막음 카드 위치·`/techdoc-rewrite` 꼴·교정기 dry-run 줄을 싣는다
QUALITY_RETRY_LINE = "다시 내기: qc 막음이 남았다 — 막음 카드를 고친 뒤 qc를 다시 돌린다: {why}"
_RETRY_LINES = {"quality": QUALITY_RETRY_LINE}


def _q(path: Path | str) -> str:
    return f'"{path}"'


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def deepdive_targets(out_dir: Path, config: dict) -> list[str]:
    """별첨 대상 카드 id 목록 — `--deep-dive` 지정이 있으면 그것, 아니면 importance=high 카드 앞에서 N개."""
    explicit = [t.strip() for t in str(config.get("deep_dive") or "").split(",") if t.strip()]
    if explicit:
        return explicit
    n = int(config.get("deep_dive_auto") or 0)
    if n <= 0:
        return []
    cards = Path(out_dir) / "cards"
    found: list[str] = []
    for f in sorted(cards.glob("*_card.json")) if cards.is_dir() else []:
        data = _read_json(f)
        if not isinstance(data, dict) or data.get("importance") != "high":
            continue
        cid = str(data.get("card_id") or f.name[: -len("_card.json")])
        # 별첨 대상은 tech·project 본문 카드뿐 — 제품·장 개요·별첨(A.n) 카드는 /techdoc-deepdive가 거부한다
        if data.get("type") not in ("tech", "project") or re.match(r"^A\.\d+", cid):
            continue
        parent = str(data.get("parent_id") or "") or cid  # 분할 카드(X.L1·X.L2)는 부모 id로 한 번만
        if parent not in found:
            found.append(parent)
    return found[:n]


def _appendix_done_sources(out_dir: Path) -> set[str]:
    data = _read_json(Path(out_dir) / "writer_state.json")
    done: set[str] = set()
    for a in (data or {}).get("appendices") or [] if isinstance(data, dict) else []:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        if (Path(out_dir) / "cards" / f"{a['id']}.L1_card.json").is_file():
            done.add(str(a.get("source_card_id") or a["id"]))
            done.add(str(a["id"]))
    return done


def _refs_args(refs) -> list[str]:
    if not refs:
        return []
    items = [refs] if isinstance(refs, str) else list(refs)
    return [f"--ref {_q(r)}" for r in items]


def user_steps(out_dir: Path) -> list[str]:
    """자율 모드가 하지 않고 사용자에게 남기는 단계 — 승인된 기획서 3절 형식으로 정한다(단계는 더하지 않는다).

    덱(web_deck·pptx)은 콘티 승인이 사용자 전용이라 `/techdoc-deck`로 남기고, 웹북은 기본 표지로 렌더하므로
    표지 설계(`cover.json`)를 사용자 단계로 알린다(v1.14 Task 11c)."""
    from techdoc_core.plan import gate

    out = Path(out_dir)
    lines: list[str] = []
    if gate.plan_render_formats(out, candidates=("web_deck", "pptx")):
        lines.append(f"덱은 사용자 단계로 남음: /techdoc-deck --doc {_q(out)} (콘티 승인은 사용자 전용)")
    if gate.plan_render_formats(out, candidates=("webbook",)):
        lines.append("웹북은 기본 표지로 렌더함 — 표지 설계(cover.json)는 사용자 단계: /techdoc-render 「책 표지 설계」")
    left = _edit_remaining(out)
    if left:  # 렌더는 막지 않는다(편집 명령 ⑦) — 알리기만
        lines.append(f"편집 남은 지적 {left}건: python -m scripts.edit_check --doc {_q(out)} --report 로 보기")
    return lines


def _edit_remaining(out: Path) -> int:
    """편집 마지막 회차 결과(`edit/edit_result_r<N>.json`)의 남은 지적 수 — 파일 찾기는 `preserve.result_files`."""
    from techdoc_core.edit.preserve import result_files

    files = result_files(out / "edit")
    data = _read_json(files[-1]) if files else None
    return len((data or {}).get("remaining") or []) if isinstance(data, dict) else 0


def _render_title(out: Path, title: str) -> str:
    """렌더 `--title` — 승인된 기획서 제목(`gate.plan_title`), 없으면 상태 제목."""
    from techdoc_core.plan import gate

    t = gate.plan_title(out) or (title or "").strip()
    return t.replace('"', "'")


def stage_command(stage: str, out_dir: Path, config: dict,
                  targets: list[str] | None = None, *, attempt: int = 1, why: str = "",
                  title: str = "") -> str | None:
    """단계에서 실행할 슬래시 명령. outline(러너가 직접)과 실행할 것이 없는 deepdive는 None.

    `targets`는 러너가 deepdive를 처음 내보낼 때 고정한 별첨 대상(state["deepdive_targets"]) — 주면 그 목록에서
    첫 미완 대상, 안 주면 지금 config로 고른다. `attempt` ≥ 2(같은 단계를 다시 내보냄)면 끝에 `RETRY_LINE` 한 줄
    — `why`는 `done.stage_done`이 돌려준 까닭 그대로(Task 11b)."""
    command = _bare_command(stage, out_dir, config, targets, title)
    if command is None or attempt < 2:
        return command
    return command + "\n" + _RETRY_LINES.get(stage, RETRY_LINE).format(why=why or "까닭 없음")


def _bare_command(stage: str, out_dir: Path, config: dict, targets: list[str] | None,
                   title: str = "") -> str | None:
    out = Path(out_dir)
    config = config or {}
    outline = _q(out / "draft_outline.json")
    refs = _q(out / "reference_list.json")
    o = f"-o {_q(out)}"
    if stage == "research":
        parts = [f"/techdoc-research --outline {outline}"]
        if config.get("depth"):
            parts.append(f"--depth {config['depth']}")
        parts += _refs_args(config.get("ref"))
        return " ".join([*parts, o])
    if stage == "write":
        parts = [f"/techdoc-write --outline {outline} --refs {refs}"]
        if config.get("style"):
            parts.append(f"--style {config['style']}")
        return " ".join([*parts, o])
    if stage == "review":
        domain = config.get("domain")
        if not domain:
            return None
        return f"/techdoc-review --input {_q(out)} --refs {refs} --domain {domain} {o}"
    if stage == "deepdive":
        if config.get("no_deep_dive"):
            return None
        done = _appendix_done_sources(out)
        for t in (deepdive_targets(out, config) if targets is None else targets):
            if t not in done:
                return f"/techdoc-deepdive {t} {o}"
        return None
    if stage == "edit":
        return f"/techdoc-review --input {_q(out)} --refs {refs} --domain prose {o}"
    if stage == "quality":
        # qc 엔진 전체(`/techdoc-qc` — 결과 `qc_report.json`), 완료 = 막음 0(v1.14 Task 11c)
        from techdoc_core.plan.gate import config_root

        # 설정 루트(출력 폴더, 없으면 부모 — `/techdoc-new` 꼴은 부모)로 — 프로젝트 설정을 따른다(Task 11c 리뷰)
        return f"/techdoc-qc {_q(config_root(out))}"
    if stage == "render":
        t = _render_title(out, title)
        head = f"/techdoc-render --cards-dir {_q(out / 'cards')} --refs {refs}"
        lines = [f"{head} --title {_q(t)} {o}" if t else f"{head} {o}"]
        if config.get("push_notion_parent_page"):
            lines.append(
                f"/techdoc-export-notion --parent-page {config['push_notion_parent_page']} --doc {_q(out)}")
        if config.get("export_wiki_vault"):
            lines.append(f"/techdoc-export-wiki --vault {_q(config['export_wiki_vault'])} --doc {_q(out)}")
        return "\n".join(lines)
    return None
