"""기획 승인 도장·낡음·개정 — 단계 게이트 (v1.12-p3, 결정 E24, 설계 노트 4절 ⑤⑥⑦·5절·6절).

- `approve` — 사람이 보고 있는 판의 해시 앞 8자를 직접 입력해야 `plan/approval.json`을 쓴다. 조건: 방식 「직접」
  (위임·일괄 없음) · 승인 문구 있음 · 입력 8자 = `plan_sha256[:8]` · 필수 관점 검토 기록과 「반드시」 미해결 0 ·
  완전성 V101~V103 막음 0. 도장을 찍는 길은 승인 명령(`plan_gate approve`) 하나뿐이고 에이전트·autopilot·
  다른 명령에는 없다(시험 `test_r_plan_approve_only_from_explicit_command`가 고정).
- `check_gate` — 하위 단계 진입 판정. 낡음 = 지금 해시 ≠ 승인 해시 · 판 불일치 · parse(기획서.md) ≠ plan.json ·
  derived.json의 파일 해시 불일치. 단계 요건 = 덱 ⇒ 덱 절, 판 ⇒ 판 절에 그 수준, 렌더 ⇒ 형식이 3절에 있음.
  끄는 플래그·환경 변수는 두지 않는다(노트 6.2).
- `revise` — 승인판(`history/rev<N>/`의 사본)과 지금 기획서를 견주어 영향 보고(정렬·결정적)를 내고, 승인 도장을
  `history/rev<N>/`로 옮기고, 개정 이력에 판 N+1 행을 더한다. writer_state는 건드리지 않는다.
- 외부 원고 변환(결정 대기 D-4): 렌더·덱 빌드가 TechDoc 프로젝트 흔적(`writer_state.json`·`draft_outline.json`·
  `plan/`)이 없는 폴더를 받으면 게이트 밖이되, 「기획 없음」이 아니라 `plan: external` 상태로 명시한다.
  작업 단계(조사·작성 등)는 이 판정을 쓰지 않는다.

LLM 0회. 시각은 승인 도장의 `at`(사람의 행위 시각)에만 쓰고 `SOURCE_DATE_EPOCH`가 있으면 그것을 쓴다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import warnings
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from techdoc_core.plan.hashing import plan_sha256
from techdoc_core.plan.model import DECK_MEDIA, PlanDoc
from techdoc_core.plan.parse import PlanParseWarning, parse_plan_md, plan_json_bytes

APPROVAL_SCHEMA = "techdoc-plan-approval/1"
DERIVED_SCHEMA = "techdoc-plan-derived/1"
IMPACT_SCHEMA = "techdoc-plan-impact/1"
PLAN_DIR = "plan"
PLAN_FILE = "기획서.md"
PLAN_JSON = "plan.json"
APPROVAL_FILE = "approval.json"
DERIVED_FILE = "derived.json"
HISTORY_DIR = "history"
IMPACT_FILE = "impact.json"

DIRECT_MODE = "직접"  # 기획 승인은 직접만 — D8의 위임 승인은 S0에 쓰지 않는다(노트 4절 ⑤·6.3)
PLAN_GATES = ("V101", "V102", "V103")
REQUIRED_PERSPECTIVES = ("독자", "분야 전문가", "편집자", "디자이너")
AUDIENCE_PERSPECTIVE = "청중"

# 하위 단계(노트 6.1 막는 명령) — 이 밖의 이름은 설정 오류
STAGES = ("outline", "research", "write", "review", "deepdive", "rewrite", "enrich", "resume",
          "render", "deck", "edition", "autopilot", "export_wiki", "export_notion")
# 형식 변환만 하는 단계 — 외부 원고(TechDoc 프로젝트 흔적 없음)면 `plan: external`(D-4)
CONVERSION_STAGES = ("render", "deck")
PROJECT_MARKERS = ("writer_state.json", "draft_outline.json", PLAN_DIR)

REASONS = ("ok", "external", "no_plan", "incomplete", "not_approved", "stale", "stage_requirement")

__all__ = [
    "APPROVAL_SCHEMA",
    "CONVERSION_STAGES",
    "DERIVED_SCHEMA",
    "DIRECT_MODE",
    "REASONS",
    "STAGES",
    "Approval",
    "GateResult",
    "Impact",
    "PlanApprovalError",
    "approve",
    "check_gate",
    "completeness_blocking",
    "compute_impact",
    "gate_exit_code",
    "is_external_source",
    "parse_to_json",
    "revise",
]


class PlanApprovalError(Exception):
    """승인·개정 거부. reason: mode·quote·typed·reviews·incomplete·no_plan·already_approved·stale·
    not_approved·why."""

    def __init__(self, reason: str, message: str):
        self.reason = reason
        super().__init__(f"[{reason}] {message}")


@dataclass(frozen=True)
class Approval:
    revision: int
    plan_sha256: str
    typed: str
    quote: str
    at: str
    by: str = "user"
    mode: str = DIRECT_MODE
    schema: str = APPROVAL_SCHEMA

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class GateResult:
    ok: bool
    reason: str
    detail: str = ""
    next_command: str = ""
    # 기획 상태 — approved(승인된 최신 기획서) · external(외부 원고 변환, 게이트 밖) · "" (그 밖)
    plan: str = ""
    stage: str = ""
    revision: int | None = None
    plan_sha256: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Impact:
    from_revision: int
    to_revision: int
    why: str
    changed_messages: list[str] = field(default_factory=list)
    changed_chapters: list[str] = field(default_factory=list)
    changed_visuals: list[str] = field(default_factory=list)
    chapters_to_rewrite: list[str] = field(default_factory=list)
    deck_changed: bool = False
    editions_changed: list[str] = field(default_factory=list)
    schema: str = IMPACT_SCHEMA

    def to_dict(self) -> dict:
        return asdict(self)


# ── 경로·읽기 ──

def _paths(out_dir) -> dict[str, Path]:
    plan = Path(out_dir) / PLAN_DIR
    return {"dir": plan, "md": plan / PLAN_FILE, "json": plan / PLAN_JSON,
            "approval": plan / APPROVAL_FILE, "derived": plan / DERIVED_FILE,
            "history": plan / HISTORY_DIR}


def _parse_text(text: str) -> PlanDoc:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md(text)


def _read_md(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _load(out_dir) -> tuple[PlanDoc | None, str | None]:
    """(기획서 모델, 읽지 못한 까닭). 파일이 없으면 (None, None)."""
    md = _paths(out_dir)["md"]
    if not md.is_file():
        return None, None
    try:
        return _parse_text(_read_md(md)), None
    except (ValueError, OSError) as e:
        return None, f"{PLAN_DIR}/{PLAN_FILE}을 읽지 못함 — {type(e).__name__}: {e}"


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _dump(data: dict) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _now() -> datetime:
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch.isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc)
    return datetime.now(tz=timezone.utc)


def _config_root(out_dir: Path) -> Path:
    """설정 파일(techdoc.project.yaml)이 있는 곳 — 문서 폴더, 없으면 그 부모(프로젝트 루트)."""
    from techdoc_core.qc.config import CONFIG_NAME

    for cand in (out_dir, out_dir.parent):
        if (cand / CONFIG_NAME).is_file():
            return cand
    return out_dir


def _validate_config(out_dir: Path):
    from techdoc_core.qc.config import load_config

    return load_config(_config_root(Path(out_dir)))


# ── 완전성(V101~V103) ──

def completeness_blocking(out_dir, plan: PlanDoc | None, plan_error: str | None = None
                          ) -> list[str]:
    """V101~V103을 돌려 막음 지적을 「Vnnn 위치 — 글」로 돌려준다(알림·기록·시범 지적은 빼고).

    게이트 사전은 프로젝트 설정의 층(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트)으로 읽는다.
    설정 파일이 잘못이면 `ConfigError`를 그대로 낸다(CLI 종료 4)."""
    import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
    from techdoc_core.qc.config import layer_dirs
    from techdoc_core.qc.registry import (
        ADVISORY_KIND,
        PILOT_KIND,
        RECORD_KIND,
        REGISTRY,
        sample_model,
    )

    out_dir = Path(out_dir)
    cfg = _validate_config(out_dir)
    model = sample_model(root=out_dir)
    model.layers = layer_dirs(cfg)
    model.plan = plan
    model.plan_error = plan_error
    soft = {ADVISORY_KIND, RECORD_KIND, PILOT_KIND}
    found: list[str] = []
    for gid in PLAN_GATES:
        for f in REGISTRY[gid](model).findings:
            if f.kind not in soft:
                found.append(f"{gid} {f.loc} — {f.msg}")
    return found


def _review_problems(plan: PlanDoc) -> list[str]:
    need = list(REQUIRED_PERSPECTIVES)
    if any(f.media in DECK_MEDIA for f in plan.formats) or plan.kind in ("deck", "book+deck"):
        need.append(AUDIENCE_PERSPECTIVE)
    by_name: dict[str, list] = {}
    for r in plan.reviews:
        by_name.setdefault("".join(r.perspective.split()), []).append(r)
    out: list[str] = []
    for name in need:
        rows = by_name.get("".join(name.split()), [])
        if not rows:
            out.append(f"검토 기록에 「{name}」 관점이 없음")
            continue
        for r in rows:
            if r.must_open is None:
                out.append(f"「{name}」 관점의 「반드시 미해결」 수를 읽지 못함(빈 칸·숫자 아님)")
            elif r.must_open > 0:
                out.append(f"「{name}」 관점 「반드시」 미해결 {r.must_open}건")
    return out


# ── 승인 ──

def approve(out_dir, *, typed: str, quote: str, mode: str = DIRECT_MODE) -> Approval:
    """사용자의 승인 도장. 조건을 모두 채울 때만 `plan/approval.json`을 쓴다(아니면 `PlanApprovalError`).

    함께 `plan/plan.json`(파생)을 지금 기획서로 다시 쓰고, 승인판 사본을 `plan/history/rev<N>/`에 둔다."""
    p = _paths(out_dir)
    if mode != DIRECT_MODE:
        raise PlanApprovalError("mode", f"승인 방식은 「{DIRECT_MODE}」만 — 위임·일괄 승인은 기획에 쓰지 "
                                        f"않는다(받은 값 {mode!r})")
    quote = (quote or "").strip()
    if not quote:
        raise PlanApprovalError("quote", "승인 문구(사용자가 쓴 말 그대로)가 비어 있음")
    if not p["md"].is_file():
        raise PlanApprovalError("no_plan", f"기획서 없음 — {p['md']}")
    sha = plan_sha256(p["md"])
    if p["approval"].is_file():
        old = _read_json(p["approval"]) or {}
        if old.get("plan_sha256") == sha:
            raise PlanApprovalError("already_approved", f"이미 승인된 판(해시 {sha[:8]})")
        raise PlanApprovalError("stale", "승인 뒤 기획서가 바뀜 — 먼저 개정(`plan_gate revise --why`)으로 "
                                         "승인판을 보관하고 판을 올린 뒤 다시 승인")
    typed_n = (typed or "").strip().lower()
    if len(typed_n) != 8 or typed_n != sha[:8]:
        raise PlanApprovalError("typed", f"입력한 8자 {typed!r}가 지금 기획서 해시 앞 8자와 다름 — "
                                         "보고 있는 판을 다시 확인(`plan_gate status`)")
    plan, err = _load(out_dir)
    if plan is None:
        raise PlanApprovalError("incomplete", err or "기획서를 읽지 못함")
    problems = _review_problems(plan)
    if problems:
        raise PlanApprovalError("reviews", "; ".join(problems))
    blocking = completeness_blocking(out_dir, plan)
    if blocking:
        head = "; ".join(blocking[:5]) + (f" 외 {len(blocking) - 5}건" if len(blocking) > 5 else "")
        raise PlanApprovalError("incomplete", f"완전성 검사 막음 {len(blocking)}건 — {head}")

    rev = plan.revision
    stamp = Approval(revision=rev, plan_sha256=sha, typed=typed_n, quote=quote,
                     at=_now().strftime("%Y-%m-%dT%H:%M:%SZ"))
    snap = p["history"] / f"rev{rev}"
    snap.mkdir(parents=True, exist_ok=True)
    md_bytes = p["md"].read_bytes()
    pj = plan_json_bytes(plan)
    (snap / PLAN_FILE).write_bytes(md_bytes)
    (snap / PLAN_JSON).write_bytes(pj)
    p["json"].write_bytes(pj)
    p["approval"].write_bytes(_dump(stamp.to_dict()))
    return stamp


# ── 단계 게이트 ──

def is_external_source(path) -> bool:
    """TechDoc 프로젝트 흔적(writer_state.json·draft_outline.json·plan/)이 폴더와 그 부모 어디에도 없음."""
    path = Path(path)
    return not any((d / m).exists() for d in (path, path.parent) for m in PROJECT_MARKERS)


def _derived_problems(p: dict[str, Path], out_dir: Path, sha: str) -> list[str]:
    if not p["derived"].is_file():
        return []
    data = _read_json(p["derived"])
    if data is None or not isinstance(data.get("files"), dict):
        return [f"{PLAN_DIR}/{DERIVED_FILE}을 읽지 못함"]
    out: list[str] = []
    if data.get("plan_sha256") not in (None, sha):
        out.append(f"{PLAN_DIR}/{DERIVED_FILE}이 다른 판의 기획서에서 파생됨")
    for rel in sorted(data["files"]):
        f = out_dir / rel
        if not f.is_file():
            out.append(f"파생 파일 {rel} 없음")
        elif hashlib.sha256(f.read_bytes()).hexdigest() != data["files"][rel]:
            out.append(f"파생 파일 {rel}이 기획서에서 만든 뒤 바뀜")
    return out


def _stage_problem(plan: PlanDoc, stage: str, formats, level) -> str:
    if stage == "deck" and plan.deck is None:
        return "기획서에 덱 기획 절이 없음"
    if stage == "edition":
        if not level:
            return "판 수준이 주어지지 않음"
        if level not in (plan.editions or {}):
            return f"판 기획 절에 수준 {level!r}가 없음"
    if stage == "render" and formats:
        have = {f.media for f in plan.formats}
        missing = [x for x in formats if x not in have]
        if missing:
            return f"산출 형식 {', '.join(missing)}이 기획서 3절에 없음"
    return ""


def check_gate(out_dir, stage: str, *, formats=(), level: str | None = None) -> GateResult:
    """하위 단계 진입 판정. 모르는 단계 이름은 ValueError."""
    if stage not in STAGES:
        raise ValueError(f"모르는 단계 {stage!r} — {', '.join(STAGES)} 중 하나")
    out = Path(out_dir)
    _validate_config(out)  # 설정이 잘못이면 어느 판정보다 먼저 ConfigError(CLI 종료 4)
    p = _paths(out)
    doc = str(out)
    formats = tuple(formats or ())

    def res(ok, reason, detail="", nxt="", **kw) -> GateResult:
        return GateResult(ok, reason, detail, nxt, stage=stage, **kw)

    if not p["md"].is_file():
        if stage in CONVERSION_STAGES and is_external_source(out):
            return res(True, "external", "외부 원고 형식 변환 — 기획 게이트 밖(결정 대기 D-4)",
                       plan="external")
        existing = any((out / m).is_file() for m in PROJECT_MARKERS[:2])
        nxt = ("/techdoc-plan --from-existing  (골격: python -m scripts.plan_gate migrate --doc "
               f"{doc})" if existing else "/techdoc-plan \"<제목>\"")
        return res(False, "no_plan", f"기획서 없음 — {p['md']}", nxt)

    sha = plan_sha256(p["md"])
    plan, err = _load(out)
    if plan is None:
        return res(False, "incomplete", err or "기획서를 읽지 못함", "/techdoc-plan  (기획서 고침)",
                   plan_sha256=sha)
    kw = {"revision": plan.revision, "plan_sha256": sha}
    revise_cmd = (f"/techdoc-plan --revise  (python -m scripts.plan_gate revise --doc {doc} "
                  "--why \"…\") → /techdoc-plan-approve <새 해시 8자>")

    if not p["approval"].is_file():
        blocking = completeness_blocking(out, plan)
        if blocking:
            return res(False, "incomplete", f"완전성 검사 막음 {len(blocking)}건 — {blocking[0]}",
                       f"/techdoc-plan  (보완 뒤 python -m scripts.plan_gate status --doc {doc})", **kw)
        problems = _review_problems(plan)
        if problems:
            return res(False, "incomplete", "; ".join(problems), "/techdoc-plan  (다관점 검토)", **kw)
        return res(False, "not_approved", f"승인 도장 없음 — 기획서 rev{plan.revision} 해시 {sha[:8]}",
                   f"/techdoc-plan-approve {sha[:8]}", **kw)

    stamp = _read_json(p["approval"])
    if stamp is None or stamp.get("schema") != APPROVAL_SCHEMA or stamp.get("mode") != DIRECT_MODE \
            or stamp.get("by") != "user":
        return res(False, "stale", f"{PLAN_DIR}/{APPROVAL_FILE}이 올바른 승인 도장이 아님", revise_cmd, **kw)
    if stamp.get("plan_sha256") != sha:
        return res(False, "stale", f"승인 뒤 기획서가 바뀜(승인 {str(stamp.get('plan_sha256'))[:8]} → "
                                   f"지금 {sha[:8]})", revise_cmd, **kw)
    if stamp.get("revision") != plan.revision:
        return res(False, "stale", f"판 불일치(승인 rev{stamp.get('revision')} ≠ 기획서 "
                                   f"rev{plan.revision})", revise_cmd, **kw)
    pj = _read_json(p["json"]) if p["json"].is_file() else None
    if pj is None or pj != json.loads(plan_json_bytes(plan)):
        what = "없음" if pj is None else "기획서.md와 다름"
        return res(False, "stale", f"{PLAN_DIR}/{PLAN_JSON} {what}",
                   f"python -m scripts.plan_gate parse --doc {doc}", **kw)
    derived = _derived_problems(p, out, sha)
    if derived:
        return res(False, "stale", "; ".join(derived),
                   "기획서에서 다시 파생(손으로 고칠 것은 기획서 개정으로) — " + revise_cmd, **kw)
    problem = _stage_problem(plan, stage, formats, level)
    if problem:
        return res(False, "stage_requirement", problem,
                   "기획서에 더한 뒤 " + revise_cmd, **kw)
    return res(True, "ok", f"승인된 기획서 rev{plan.revision} ({sha[:8]})", plan="approved", **kw)


def gate_exit_code(result: GateResult) -> int:
    """CLI 종료 코드 — 0 통과(external 포함) · 1 막음 · 2 기획서 없음."""
    if result.ok:
        return 0
    return 2 if result.reason == "no_plan" else 1


def parse_to_json(out_dir) -> PlanDoc:
    """기획서.md → plan/plan.json(파생). 기획서가 없으면 FileNotFoundError, 읽지 못하면 ValueError."""
    p = _paths(out_dir)
    if not p["md"].is_file():
        raise FileNotFoundError(str(p["md"]))
    plan = _parse_text(_read_md(p["md"]))
    p["json"].parent.mkdir(parents=True, exist_ok=True)
    p["json"].write_bytes(plan_json_bytes(plan))
    return plan


# ── 개정 ──

def _nat(s: str):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", s) if t]


def _sorted(items) -> list[str]:
    return sorted(set(items), key=lambda s: (_nat(s), s))


def _visual_key(cid: str, j: int, v) -> str:
    return v.id or f"{cid}#V{j + 1}"


def compute_impact(old: PlanDoc, new: PlanDoc, *, why: str = "") -> Impact:
    """두 판의 차이 → 영향 보고. 목록은 자연 정렬·중복 없음, 시각 없음(같은 두 판 → 같은 보고)."""
    om = {m.id: m.text for m in old.messages}
    nm = {m.id: m.text for m in new.messages}
    changed_messages = _sorted(k for k in om.keys() | nm.keys() if om.get(k) != nm.get(k))

    def chapters(plan):
        return {c.id or f"#{i + 1}": c for i, c in enumerate(plan.chapters)}

    oc, nc = chapters(old), chapters(new)
    changed_chapters, changed_visuals = [], []
    for cid in oc.keys() | nc.keys():
        a, b = oc.get(cid), nc.get(cid)
        if a is None or b is None or a.model_dump() != b.model_dump():
            changed_chapters.append(cid)
        av = {_visual_key(cid, j, v): v.model_dump() for j, v in enumerate(a.visuals)} if a else {}
        bv = {_visual_key(cid, j, v): v.model_dump() for j, v in enumerate(b.visuals)} if b else {}
        changed_visuals += [k for k in av.keys() | bv.keys() if av.get(k) != bv.get(k)]
    msg_set = set(changed_messages)
    rewrite = [cid for cid, c in nc.items()
               if cid in changed_chapters or msg_set.intersection(c.message_ids)]
    od = old.deck.model_dump() if old.deck else None
    nd = new.deck.model_dump() if new.deck else None
    oe = {k: v.model_dump() for k, v in (old.editions or {}).items()}
    ne = {k: v.model_dump() for k, v in (new.editions or {}).items()}
    editions_changed = _sorted(k for k in oe.keys() | ne.keys() if oe.get(k) != ne.get(k))
    return Impact(from_revision=old.revision, to_revision=max(new.revision, old.revision + 1),
                  why=why, changed_messages=changed_messages,
                  changed_chapters=_sorted(changed_chapters), changed_visuals=_sorted(changed_visuals),
                  chapters_to_rewrite=_sorted(rewrite), deck_changed=od != nd,
                  editions_changed=editions_changed)


_HISTORY_HEAD = re.compile(r"^##\s+(?:\d+\.\s*)?개정 이력\s*$")


def _append_history_row(text: str, rev: int, date: str, change: str, why: str) -> str:
    """개정 이력 절 표의 끝에 판 행을 더한다(표가 없으면 표를 만든다)."""
    crlf = "\r\n" in text  # 사용자의 줄끝 꼴을 지킨다(해시는 줄끝을 무시하지만 파일은 그대로)
    lines = text.replace("\r\n", "\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if _HISTORY_HEAD.match(ln.strip())), None)
    if start is None:
        raise PlanApprovalError("incomplete", "기획서에 「개정 이력」 절이 없음")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    cell = lambda s: s.replace("|", "/").replace("\n", " ").strip()  # noqa: E731
    row = f"| {rev} | {date} | {cell(change)} | {cell(why)} |"
    rows = [i for i in range(start + 1, end) if lines[i].lstrip().startswith("|")]
    if rows:
        lines.insert(rows[-1] + 1, row)
    else:
        block = ["", "| 판 | 날짜 | 바뀐 것 | 사유 |", "|---|---|---|---|", row]
        lines[start + 1:start + 1] = block
    joined = "\n".join(lines)
    return joined.replace("\n", "\r\n") if crlf else joined


def _change_summary(imp: Impact) -> str:
    parts = []
    if imp.changed_messages:
        parts.append("메시지 " + "·".join(imp.changed_messages))
    if imp.changed_chapters:
        parts.append("장 " + "·".join(imp.changed_chapters))
    if imp.deck_changed:
        parts.append("덱")
    if imp.editions_changed:
        parts.append("판 " + "·".join(imp.editions_changed))
    return "개정 — " + (", ".join(parts) if parts else "내용 차이 없음")


def revise(out_dir, *, why: str) -> Impact:
    """승인된 기획서의 개정판을 연다: 승인판 보관 · 영향 보고 · 도장 이동 · 판 +1. writer_state 무변경."""
    why = (why or "").strip()
    p = _paths(out_dir)
    if not p["md"].is_file():
        raise PlanApprovalError("no_plan", f"기획서 없음 — {p['md']}")
    stamp = _read_json(p["approval"]) if p["approval"].is_file() else None
    if stamp is None:
        raise PlanApprovalError("not_approved", "승인된 판이 없음 — 승인 전에는 기획서를 그냥 고친다")
    if not why:
        raise PlanApprovalError("why", "개정 사유(--why)가 비어 있음")
    rev = int(stamp.get("revision") or 0)
    snap = p["history"] / f"rev{rev}"
    approved_md = snap / PLAN_FILE
    if not approved_md.is_file():
        raise PlanApprovalError("stale", f"승인판 사본이 없음 — {approved_md}")
    old = _parse_text(_read_md(approved_md))
    text = _read_md(p["md"])
    try:
        new = _parse_text(text)
    except ValueError as e:
        raise PlanApprovalError("incomplete", f"지금 기획서를 읽지 못함 — {e}") from e
    imp = compute_impact(old, new, why=why)
    if new.revision < rev + 1:
        date = _now().strftime("%Y-%m-%d")
        text = _append_history_row(text, rev + 1, date, _change_summary(imp), why)
        p["md"].write_bytes(text.encode("utf-8"))
        new = _parse_text(text)
    imp = Impact(**{**imp.to_dict(), "to_revision": new.revision})
    (snap / IMPACT_FILE).write_bytes(_dump(imp.to_dict()))
    shutil.move(str(p["approval"]), str(snap / APPROVAL_FILE))
    p["json"].write_bytes(plan_json_bytes(new))
    return imp
