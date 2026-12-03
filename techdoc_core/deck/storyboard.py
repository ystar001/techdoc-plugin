"""덱 콘티 승인 관문 — 콘티 묶음 해시·승인 도장·낡음 (v1.12-h5, 결정 E25).

콘티(`<out>/render/deck/storyboard_<장>.md`, LLM이 `prompts/deck_storyboard.md`로 쓴다)는 기획서 덱 절의 흐름을
장 단위로 구체화한 표다. 설계 YAML(④)·빌드(⑤)는 **사용자가 승인한 최신 콘티**에서만 한다.

- 묶음 해시 `bundle_sha256` — 콘티 파일마다 기획서와 같은 정규화(`normalize_plan_text`: BOM·줄끝·줄 끝 공백만
  무시)로 해시하고, `이름\\0해시\\n` 줄을 이름 차례로 이어 다시 해시한다. 파일을 고치거나 더하거나 지우면 바뀐다.
- 승인 토큰 = 묶음 해시 앞 8자. 사용자 전용 `/techdoc-deck-approve`가 부르는 사람용 요약(`deck_storyboard
  show-token`, 승인할 수 있는 상태에서만)에만 보이고, show(모델이 부르는 `/techdoc-deck`)·check·status·JSON·
  빌드 출력 같은 기계용 출력에는 싣지 않는다(기획 승인 p3와 같은 꼴, 결정 E24).
- 도장 `<out>/render/deck/storyboard_approval.json` — 묶음 해시·파일별 해시·typed(= 해시 앞 8자)·승인 문구·
  시각·by=user·mode=직접, 그리고 승인 때의 기획서 해시(승인된 기획서가 있을 때). 도장을 찍는 길은 사용자가
  부르는 `/techdoc-deck-approve` 하나뿐이다(P0-14).
- 판정(`check_storyboard`)은 **매번** 기획 게이트(`check_gate(…, "deck")`)·콘티 내용 검사를 다시 본다 — 도장이
  막음을 덮지 못한다. 낡음 = 지금 묶음 해시 ≠ 도장 · 승인 뒤 기획서가 바뀜.
- 콘티 내용 검사: 콘티 표(머리에 「장」·「헤드라인」이 있는 표)에 필수 칸 `REQUIRED_COLUMNS`가 있고, 장 번호가
  겹치지 않고, 「메시지」 칸의 id가 기획서 덱 흐름(`plan.deck.how.flow`)에 있고(흐름에 없는 메시지를 새로 만들지
  않음), 흐름의 메시지가 모두 어느 장에 실렸는가. 흐름을 모르는 경우(외부 원고·기존 원고)는 칸만 본다.

LLM 0회. 시각은 도장의 `at`(사람의 행위 시각)에만 쓰고 `SOURCE_DATE_EPOCH`가 있으면 그것을 쓴다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from techdoc_core.plan.hashing import normalize_plan_text, plan_sha256
from techdoc_core.plan.trace import DECK_IR

__all__ = [
    "APPROVAL_SCHEMA", "REQUIRED_COLUMNS", "STAMP_FILE", "STORYBOARD_GLOB", "StoryboardApproval",
    "StoryboardApprovalError", "StoryboardGateError", "StoryboardResult", "approve_storyboard",
    "bundle_sha256", "check_storyboard", "deck_dir", "read_storyboards", "require_storyboard",
    "storyboard_files", "storyboard_problems",
]

APPROVAL_SCHEMA = "techdoc-deck-storyboard-approval/1"
STORYBOARD_GLOB = "storyboard_*.md"
STAMP_FILE = "storyboard_approval.json"
HISTORY_DIR = "storyboard_history"
DIRECT_MODE = "직접"
TOKEN_RE = re.compile(r"[0-9a-f]{8}")
# 콘티 표 필수 칸 — 기획서 14절 ④ 칸을 장 단위로 구체화(장 번호·메시지·헤드라인·역할·시선 순서·강조 요소·
# 드러내는 순서·시각·근거·발표 시간). 「유형」·「색」은 권장 칸(지시문 양식에 있음).
REQUIRED_COLUMNS = ("장", "메시지", "헤드라인", "역할", "시선 순서", "강조", "드러내는 순서", "시각", "근거",
                    "시간(분)")
EMPTY = ("", "-", "—")
_SHA = re.compile(r"[0-9a-f]{64}")
_ISO_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})")
_MSG_ID = re.compile(r"[A-Za-z]+\d+")


def _approve_hint(doc) -> str:
    """승인 전 「다음:」 — 기획 승인과 같은 꼴, `--doc` 절대 경로 채움(검증 F3 V-15·V-26)."""
    from techdoc_core.plan.gate import approve_next_command

    return approve_next_command("deck", doc)


class StoryboardApprovalError(Exception):
    """콘티 승인 거부. reason: mode·quote·typed·no_storyboard·incomplete·plan·already_approved."""

    def __init__(self, reason: str, message: str):
        self.reason = reason
        super().__init__(f"[{reason}] {message}")


@dataclass(frozen=True)
class StoryboardApproval:
    bundle_sha256: str
    files: dict[str, str]
    typed: str
    quote: str
    at: str
    plan_sha256: str | None = None
    by: str = "user"
    mode: str = DIRECT_MODE
    schema: str = APPROVAL_SCHEMA
    notes: tuple[str, ...] = ()  # 도장 파일에는 싣지 않는다

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("notes")
        return d


@dataclass(frozen=True)
class StoryboardResult:
    """콘티 관문 판정. 승인 토큰·해시는 싣지 않는다(기계용 출력).

    reason: ok · plan(기획 게이트가 막음) · no_storyboard · incomplete · not_approved · stale."""

    ok: bool
    reason: str
    detail: str = ""
    next_command: str = ""
    plan: str = ""  # 기획 게이트 상태(approved·external·legacy·"")
    files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class StoryboardGateError(Exception):
    """④·⑤ 진입 거부(`require_storyboard`). `result`는 막은 판정."""

    def __init__(self, result: StoryboardResult):
        self.result = result
        msg = f"콘티 승인 관문이 막음 — {result.reason}"
        if result.detail:
            msg += f": {result.detail}"
        if result.next_command:
            from techdoc_core.plan.gate import next_lines

            msg += "\n" + "\n".join(next_lines(result.next_command))
        super().__init__(msg)


# ── 파일·해시 ──

def deck_dir(out_dir) -> Path:
    """덱 폴더 `<out>/render/deck` (덱 IR·뼈대·콘티·설계·도장이 모이는 곳)."""
    return Path(out_dir) / DECK_IR.parent


def storyboard_files(folder) -> list[Path]:
    """덱 폴더의 콘티 파일(이름 차례)."""
    return sorted(Path(folder).glob(STORYBOARD_GLOB), key=lambda p: p.name)


def bundle_sha256(folder) -> tuple[str, dict[str, str]]:
    """(묶음 해시, {파일 이름: 정규화 해시}). 콘티가 없으면 빈 묶음의 해시."""
    files = {p.name: hashlib.sha256(normalize_plan_text(p.read_bytes())).hexdigest()
             for p in storyboard_files(folder)}
    blob = "".join(f"{name}\0{sha}\n" for name, sha in sorted(files.items()))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest(), files


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """마크다운 표들 → [(머리, 행들)]. 구분 줄(`|---|`)이 있는 표만."""
    out: list[tuple[list[str], list[list[str]]]] = []
    lines = text.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.fullmatch(
                r"\s*\|[\s|:-]+\|\s*", lines[i + 1]):
            head = _cells(lines[i])
            rows: list[list[str]] = []
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            out.append((head, rows))
            continue
        i += 1
    return out


def read_storyboards(folder) -> list[tuple[str, list[str], list[dict[str, str]]]]:
    """콘티 표 → [(파일 이름, 머리, 행 dict들)]. 머리에 「장」·「헤드라인」이 있는 표만 콘티 표다
    (도표 배정표 같은 다른 표는 건너뛴다)."""
    out = []
    for p in storyboard_files(folder):
        text = p.read_bytes().decode("utf-8", errors="replace")
        for head, rows in _tables(text):
            if "장" in head and "헤드라인" in head:
                out.append((p.name, head, [dict(zip(head, r + [""] * (len(head) - len(r)), strict=False))
                                           for r in rows]))
    return out


def _msg_ids(cell: str) -> list[str]:
    if cell.strip() in EMPTY:
        return []
    return [x.strip() for x in re.split(r"[,·/]", cell) if x.strip() and x.strip() not in EMPTY]


def storyboard_problems(folder, flow_ids: list[str] | None = None) -> list[str]:
    """콘티 내용 막음 목록(빈 목록 = 통과). `flow_ids`가 None이면 기획서 흐름 대조는 하지 않는다."""
    files = storyboard_files(folder)
    if not files:
        return []
    boards = read_storyboards(folder)
    problems: list[str] = []
    named = {name for name, _h, _r in boards}
    problems += [f"{p.name}: 콘티 표(머리에 「장」·「헤드라인」)가 없음" for p in files if p.name not in named]
    seen: dict[str, str] = {}
    used: list[str] = []
    cols_ok = True
    for name, head, rows in boards:
        missing = [c for c in REQUIRED_COLUMNS if c not in head]
        if missing:
            problems.append(f"{name}: 콘티 표에 칸이 없음 — {', '.join(missing)}")
            cols_ok = False
            continue
        if not rows:
            problems.append(f"{name}: 콘티 표에 장이 없음")
        for r in rows:
            sid = r["장"].strip()
            if not sid:
                problems.append(f"{name}: 장 번호가 빈 행")
                continue
            if sid in seen:
                problems.append(f"{name}: 장 {sid}가 {seen[sid]}에도 있음")
            seen.setdefault(sid, name)
            if r["헤드라인"].strip() in EMPTY:
                problems.append(f"{name}: 장 {sid}의 헤드라인이 비어 있음")
            for mid in _msg_ids(r["메시지"]):
                used.append(mid)
                if flow_ids is not None and mid not in flow_ids:
                    problems.append(f"{name}: 장 {sid}의 메시지 {mid}가 기획서 덱 흐름에 없음 — 흐름에 없는 "
                                    "메시지를 새로 만들지 않는다(바꾸려면 기획서 개정)")
    if flow_ids is not None and cols_ok:  # 칸이 빠진 표가 있으면 실린 메시지를 다 셀 수 없다
        missing_flow = [m for m in dict.fromkeys(flow_ids) if m not in used]
        if missing_flow:
            problems.append(f"기획서 덱 흐름의 메시지가 어느 장에도 없음 — {', '.join(missing_flow)}")
    return problems


# ── 기획 연결 ──

def _plan_context(out_dir, project=None):
    """(기획 게이트 판정, 승인된 기획서 해시 또는 None, 흐름 메시지 id 목록 또는 None)."""
    from techdoc_core.plan.gate import PLAN_DIR, PLAN_FILE, check_gate

    r = check_gate(out_dir, "deck", project=project)
    if not r.ok or r.plan != "approved":
        return r, None, None
    from techdoc_core.qc.adapters_plan import build_plan_model

    plan = build_plan_model(r.doc)
    flow = ([f.message_id.strip() for f in plan.deck.how.flow if f.message_id.strip()]
            if plan is not None and plan.deck is not None else [])
    return r, plan_sha256(Path(r.doc) / PLAN_DIR / PLAN_FILE), flow


# ── 도장 ──

def _now() -> datetime:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.strip().lstrip("-").isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc)
    return datetime.now(timezone.utc)


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def stamp_problems(stamp: dict | None) -> list[str]:
    """도장 칸 검사(손으로 쓴 도장 방지). 지금 콘티와의 일치(낡음)는 따로 본다."""
    if stamp is None:
        return ["도장을 읽지 못함(JSON 아님)"]
    bad: list[str] = []
    if stamp.get("schema") != APPROVAL_SCHEMA:
        bad.append(f"schema ≠ {APPROVAL_SCHEMA}")
    if stamp.get("by") != "user":
        bad.append("by ≠ user")
    if stamp.get("mode") != DIRECT_MODE:
        bad.append(f"mode ≠ {DIRECT_MODE}")
    sha = stamp.get("bundle_sha256")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        bad.append("bundle_sha256이 해시 꼴이 아님")
    elif stamp.get("typed") != sha[:8]:
        bad.append("typed ≠ bundle_sha256 앞 8자")
    files = stamp.get("files")
    if not isinstance(files, dict) or not files:
        bad.append("files가 비어 있음")
    quote = stamp.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        bad.append("quote 비어 있음")
    at = stamp.get("at")
    if not (isinstance(at, str) and _ISO_AT.fullmatch(at)):
        bad.append("at이 ISO 시각이 아님")
    psha = stamp.get("plan_sha256")
    if psha is not None and not (isinstance(psha, str) and _SHA.fullmatch(psha)):
        bad.append("plan_sha256이 해시 꼴이 아님")
    return bad


def approve_storyboard(out_dir, *, typed: str, quote: str, mode: str = DIRECT_MODE,
                       project=None, folder=None) -> StoryboardApproval:
    """사용자의 콘티 승인 도장. 조건을 모두 채울 때만 도장을 쓴다(아니면 `StoryboardApprovalError`).

    조건: 방식 「직접」 · 승인 문구 있음 · 콘티 있음 · 기획 게이트 통과(승인된 최신 기획서에 덱 절, 또는 외부·기존
    원고) · 콘티 내용 막음 0 · 입력 8자 = 지금 묶음 해시 앞 8자. 콘티를 고친 뒤(낡은 도장)는 옛 도장을
    `storyboard_history/`에 보관하고 새로 찍는다 — 같은 판을 두 번 승인하지는 않는다."""
    if mode != DIRECT_MODE:
        raise StoryboardApprovalError("mode", f"승인 방식은 「{DIRECT_MODE}」만 — 위임·일괄 승인은 없다"
                                              f"(받은 값 {mode!r})")
    quote = (quote or "").strip()
    if not quote:
        raise StoryboardApprovalError("quote", "승인 문구(사용자가 쓴 말 그대로)가 비어 있음")
    folder = Path(folder) if folder is not None else deck_dir(out_dir)
    if not storyboard_files(folder):
        raise StoryboardApprovalError("no_storyboard", f"콘티 없음 — {folder / STORYBOARD_GLOB}")
    r, plan_sha, flow = _plan_context(out_dir, project)
    if not r.ok:
        raise StoryboardApprovalError("plan", f"기획 게이트가 덱 단계를 막음 — {r.reason}"
                                              + (f": {r.detail}" if r.detail else ""))
    sha, files = bundle_sha256(folder)
    stamp_path = folder / STAMP_FILE
    old_bytes: bytes | None = None
    if stamp_path.is_file():
        old = _read_json(stamp_path)
        if not stamp_problems(old) and old.get("bundle_sha256") == sha and old.get("plan_sha256") == plan_sha:
            raise StoryboardApprovalError("already_approved", "이미 승인된 콘티")
        old_bytes = stamp_path.read_bytes()
    typed_n = (typed or "").strip().lower()
    if not TOKEN_RE.fullmatch(typed_n) or typed_n != sha[:8]:
        raise StoryboardApprovalError("typed", "입력한 승인 토큰이 지금 콘티와 다름 — 사람이 보는 콘티 요약"
                                               "(토큰 없이 `/techdoc-deck-approve`)에서 보고 있는 판을 다시 확인")
    problems = storyboard_problems(folder, flow)
    if problems:
        head = "; ".join(problems[:5]) + (f" 외 {len(problems) - 5}건" if len(problems) > 5 else "")
        raise StoryboardApprovalError("incomplete", f"콘티 막음 {len(problems)}건 — {head}")
    notes: list[str] = []
    if old_bytes is not None:
        aside = folder / HISTORY_DIR / f"storyboard_approval-{hashlib.sha256(old_bytes).hexdigest()[:12]}.json"
        aside.parent.mkdir(parents=True, exist_ok=True)
        aside.write_bytes(old_bytes)
        notes.append(f"옛 도장을 {aside.relative_to(folder).as_posix()}로 보관")
    stamp = StoryboardApproval(bundle_sha256=sha, files=files, typed=typed_n, quote=quote,
                               at=_now().strftime("%Y-%m-%dT%H:%M:%SZ"), plan_sha256=plan_sha,
                               notes=tuple(notes))
    stamp_path.write_bytes((json.dumps(stamp.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
                            + "\n").encode("utf-8"))
    return stamp


# ── 판정 ──

def check_storyboard(out_dir, *, project=None, folder=None) -> StoryboardResult:
    """④(설계 YAML)·⑤(빌드) 진입 판정. `folder`를 주면 그 폴더의 콘티를 본다(기본 `<out>/render/deck`)."""
    r, plan_sha, flow = _plan_context(out_dir, project)
    if not r.ok:
        return StoryboardResult(False, "plan", f"기획 게이트 {r.reason}" + (f" — {r.detail}" if r.detail else ""),
                                r.next_command, plan=r.plan)
    folder = Path(folder) if folder is not None else deck_dir(out_dir)
    names = [p.name for p in storyboard_files(folder)]
    APPROVE_HINT = _approve_hint(out_dir)  # noqa: N806 — 아래 분기들이 같은 안내를 쓴다

    def res(ok, reason, detail="", nxt="") -> StoryboardResult:
        return StoryboardResult(ok, reason, detail, nxt, plan=r.plan, files=names)

    if not names:
        return res(False, "no_storyboard", f"콘티 없음 — {folder / STORYBOARD_GLOB}",
                   "/techdoc-deck --step storyboard  (② 콘티를 먼저 쓴다)")
    problems = storyboard_problems(folder, flow)
    if problems:
        return res(False, "incomplete", f"콘티 막음 {len(problems)}건 — {problems[0]}",
                   "/techdoc-deck --step storyboard  (콘티를 고친 뒤 다시 승인)")
    stamp_path = folder / STAMP_FILE
    if not stamp_path.is_file():
        return res(False, "not_approved", "콘티 승인 도장 없음", APPROVE_HINT)
    stamp = _read_json(stamp_path)
    bad = stamp_problems(stamp)
    if bad:
        return res(False, "not_approved", f"{STAMP_FILE}이 올바른 도장이 아님({'; '.join(bad)}) — 다시 승인",
                   APPROVE_HINT)
    sha, files = bundle_sha256(folder)
    if stamp["bundle_sha256"] != sha:
        changed = sorted(set(files) ^ set(stamp["files"]) | {n for n in files if stamp["files"].get(n) != files[n]})
        return res(False, "stale", f"승인 뒤 콘티가 바뀜({', '.join(changed)}) — 다시 승인", APPROVE_HINT)
    if stamp.get("plan_sha256") != plan_sha:
        return res(False, "stale", "콘티 승인 뒤 기획서가 바뀜 — 콘티를 기획서에 맞춘 뒤 다시 승인", APPROVE_HINT)
    return res(True, "ok", f"승인된 콘티 {len(names)}개")


def require_storyboard(out_dir, *, project=None, folder=None) -> StoryboardResult:
    """빌드 진입점 공용 — 통과면 판정, 막히면 `StoryboardGateError`. 우회 인자는 없다."""
    r = check_storyboard(out_dir, project=project, folder=folder)
    if not r.ok:
        raise StoryboardGateError(r)
    return r
