"""기획 승인 도장·낡음·개정 — 단계 게이트 (v1.12-p3, 결정 E24, 설계 노트 4절 ⑤⑥⑦·5절·6절).

- `approve` — 사람이 보고 있는 판의 승인 토큰(해시 앞 8자)을 직접 입력해야 `plan/approval.json`을 쓴다.
  조건: 방식 「직접」(위임·일괄 없음) · 승인 문구 있음 · 입력 8자 = `plan_sha256[:8]` · 필수 관점 검토 기록과
  「반드시」 미해결 0 · 완전성 V101~V103 막음 0. 도장을 찍는 길은 승인 명령(`plan_gate approve`) 하나뿐이고
  에이전트·autopilot·다른 명령에는 없다(시험 `test_r_plan_approve_only_from_explicit_command`가 고정).
  승인 토큰은 기계용 출력(next_command·JSON·check·status·parse)에 싣지 않고, 사람이 보는 요약
  `plan_gate show-token`에만 보인다(남은 위험은 노트 6.3 — 선의의 에이전트가 파일 해시를 직접 셈하는 길은
  기술로 막지 않고 P0 「승인 명령을 에이전트가 직접 실행하지 않는다」로 막는다).
- `check_gate` — 하위 단계 진입 판정. 도장이 있어도 **매번** 완전성 V101~V103·검토 조건을 다시 본다(도장은
  막음을 덮지 못함). 도장 칸(typed = 해시 앞 8자·문구·ISO 시각·by·mode·판)도 검사한다. 낡음 = 지금 해시 ≠
  승인 해시 · 판 불일치 · parse(기획서.md) ≠ plan.json · 파생 파일(`draft_outline.json`)이 있는데 derived.json이
  없거나 목록·해시·기획서 해시가 어긋남. 단계 요건 = 덱 ⇒ 덱 절, 판 ⇒ 판 절에 그 수준(expert는 원본),
  렌더 ⇒ 형식 필수·형식이 3절 매체에 있음(형식 이름 → 매체 표 `FORMAT_MEDIA`). 끄는 플래그·환경 변수는 없다(6.2).
- 문서 폴더 찾기 — 받은 폴더에서 위로 프로젝트 경계(`techdoc.project.yaml`·`.git`이 있는 폴더, 또는 명시
  `project`)까지 올라가며 `plan/기획서.md`와 프로젝트 흔적(`writer_state.json`·`draft_outline.json`·`plan/`)을
  같은 사슬로 찾는다(`out/cards`는 `out/plan`을 찾는다).
- `revise` — 승인판(`history/rev<N>/`의 사본)과 지금 기획서를 견주어 영향 보고(정렬·결정적)를 내고, 승인 도장을
  `history/rev<N>/`로 옮기고, 개정 이력에 판 N+1 행을 더한다. writer_state는 건드리지 않는다.
- 외부 원고 변환: 렌더·덱 단계가 사슬 어디에도 프로젝트 흔적이 없는 폴더를 받으면 게이트 밖이되,
  「기획 없음」이 아니라 `plan: external` 상태로 명시한다. 작업 단계(조사·작성 등)는 이 판정을 쓰지 않는다.
  `plan/`은 기획 흔적(`PLAN_DIR_SIGNS`)이 있을 때만 프로젝트 흔적이다(이름만 plan인 폴더는 아님, p4).
- `require_plan` — 단계를 실제로 하는 스크립트(autopilot_step·merge_research·render …)의 공용 진입 검사
  (v1.12-p4). 막히면 `PlanGateError`(판정을 실음), 스크립트는 아무것도 쓰지 않고 종료 `PLAN_REFUSED_EXIT`(5).
- `record_derived` — 승인된 기획서에서 만든 파생 파일(`draft_outline.json`)을 쓰고 `derived.json`에 해시로
  묶는다(`plan_gate outline`, S1). 기획서에서 만든 것이 아닌 옛 파일은 `history/`에 보관한 뒤 덮어쓴다.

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
from techdoc_core.plan.model import DECK_MEDIA, OPPOSE_VERDICTS, PlanDoc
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
# 기획서에서 파생하는 파일 — 있으면 derived.json에 해시로 묶여 있어야 한다(손으로 고친 목차 = 낡음)
DERIVED_TARGETS = ("draft_outline.json",)

DIRECT_MODE = "직접"  # 기획 승인은 직접만 — D8의 위임 승인은 S0에 쓰지 않는다(노트 4절 ⑤·6.3)
PLAN_GATES = ("V101", "V102", "V103")
REQUIRED_PERSPECTIVES = ("독자", "분야 전문가", "편집자", "디자이너")
# 관점별 검토 파일 `plan/reviews/<관점>.json`(reviewer 기획 모드, D9 finding 꼴) — 12절 표와 대조(p5 리뷰 1차 I3)
REVIEWS_DIR = "reviews"
REVIEW_SCHEMA = "techdoc-plan-review/1"
MUST_SEVERITY = "반드시"
# 「반드시」 거절을 닫는 사용자 답 — 「사용자 답(YYYY-MM-DD): 「인용」」
_USER_ANSWER = re.compile(r"사용자 답\(\d{4}-\d{2}-\d{2}\)\s*:?\s*「[^」]+」")
TOKEN_RE = re.compile(r"[0-9a-f]{8}")  # 승인 토큰 형식(해시 앞 8자, 소문자 16진)

# 승인 안내 — 기획·콘티가 같은 꼴(검증 F3 V-15·V-26·V-63). 사용자 전용 명령과 그 대상(사람이 읽는 것).
_APPROVE_COMMANDS = {"plan": ("/techdoc-plan-approve", "기획서"), "deck": ("/techdoc-deck-approve", "콘티")}


def _quoted_abs(doc) -> str:
    return f'"{Path(doc).resolve()}"'


def approve_next_command(kind: str, doc) -> str:
    """승인 전 「다음:」 — 칠 명령 한 줄만(설명은 `approve_note`, 다른 줄). 토큰을 모르는 기계용 출력이라
    토큰 없이 `--doc` 절대 경로만 — 사용자가 치면 승인 명령의 「토큰이 없을 때」가 요약과 토큰을 보인다(리뷰 I-1)."""
    cmd, _ = _APPROVE_COMMANDS[kind]
    return f"{cmd} --doc {_quoted_abs(doc)}"


def approve_note(kind: str) -> str:
    """`approve_next_command` 다음 줄에 찍는 설명 — 칠 줄에 섞지 않는다."""
    _, what = _APPROVE_COMMANDS[kind]
    return (f"(위 줄은 사용자가 직접 입력한다 — 먼저 {what} 요약과 승인 토큰, 토큰을 채운 승인 한 줄이 나온다. "
            "에이전트는 승인도 승인 토큰 조회도 실행하지 않는다)")


def next_lines(next_command: str) -> list[str]:
    """「다음: …」 줄 — 승인 명령이면 설명 줄을 따로 덧붙인다(칠 줄에는 명령만)."""
    if not next_command:
        return []
    lines = [f"다음: {next_command}"]
    for kind, (cmd, _) in _APPROVE_COMMANDS.items():
        if re.fullmatch(re.escape(cmd) + r' --doc "[^"]+"', next_command):
            lines.append(f"      {approve_note(kind)}")
    return lines


def approve_ready_lines(kind: str, token: str, doc) -> list[str]:
    """사람이 보는 요약(show-token) 끝 — 토큰, 설명, 그리고 마지막에 토큰·`--doc`을 채워 그대로 칠 한 줄만
    (첫 낱말 = 토큰, 같은 줄에 설명 없음, 자리표시 없음 — `parse_approve_args`가 그대로 읽는다)."""
    cmd, what = _APPROVE_COMMANDS[kind]
    return [f"승인 토큰: {token}",
            f"{what}를 읽고 이대로 진행하려면 아래 한 줄을 그대로 입력한다(사용자가 직접 — 에이전트는 실행하지 않는다):",
            f"{cmd} {token} --doc {_quoted_abs(doc)}"]


_ARG_WORD = re.compile(r'"([^"]*)"|\'([^\']*)\'|(\S+)')


def parse_approve_args(arguments: str) -> tuple[str | None, str | None, str]:
    """승인 명령(`/techdoc-plan-approve`·`/techdoc-deck-approve`) 인자 읽기 규칙 — 명령 문서 「입력 분석」과 같다.

    `--doc DIR`(따옴표 경로 가능)을 뺀 첫 낱말이 토큰 후보다. 반환 (토큰 또는 None, --doc 값 또는 None, 원문).
    토큰 후보가 `^[0-9a-f]{8}$`가 아니면 None — 옵션만 있으면 「토큰이 없을 때」. 승인 문구 = 원문 그대로."""
    # 따옴표(" ')로 묶은 덩이 또는 빈칸 없는 덩이 — 역슬래시는 글자 그대로(Windows·UNC 경로, F3 재검토 사소 2).
    # shlex(posix)는 `\\`를 줄이고 따옴표 끝 `\"`를 이스케이프로 읽는다.
    words = [m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None
             else m.group(3) for m in _ARG_WORD.finditer(arguments or "")]
    doc = None
    rest: list[str] = []
    i = 0
    while i < len(words):
        if words[i] == "--doc" and i + 1 < len(words):
            doc = words[i + 1]
            i += 2
            continue
        rest.append(words[i])
        i += 1
    token = rest[0] if rest and TOKEN_RE.fullmatch(rest[0]) else None
    return token, doc, arguments


AUDIENCE_PERSPECTIVE = "청중"
# 덱 형식이 있으면 청중(헤드라인 통독)을 더한다. 디자이너(덱이면 ④ 잘 칸까지)는 늘 필수(E25).
# 판정 「반대」(= 「반드시」 지적)·「막음」이면 숫자 칸과 상관없이 승인 불가(model.OPPOSE_VERDICTS).
ORIGINAL_LEVEL = "expert"  # 전문가용 = 원본 — 판 단계가 만드는 판이 아니다

# 하위 단계(노트 6.1 막는 명령) — 이 밖의 이름은 설정 오류
STAGES = ("outline", "research", "write", "review", "deepdive", "rewrite", "enrich", "resume",
          "render", "deck", "edition", "autopilot", "export_wiki", "export_notion")
# 형식 변환만 하는 단계 — 외부 원고(TechDoc 프로젝트 흔적 없음)면 `plan: external`
CONVERSION_STAGES = ("render", "deck")
# 내용을 바꾸지 않는 단계 — 기획 흔적 없는 기존 원고(legacy)면 `plan: legacy`로 통과(이전 경로 안내를 붙임).
# 내용 단계(조사·작성·검토·별첨·다시 쓰기·서식·재개·autopilot)는 legacy도 막는다(p4 리뷰 1차 I1·I2, 권장안 —
# 사용자 확인 대기). 외부·legacy 통과를 끄려면 이 두 상수만 바꾼다.
LEGACY_STAGES = ("render", "deck", "export_wiki", "export_notion")
PROJECT_MARKERS = ("writer_state.json", "draft_outline.json", PLAN_DIR)
# 원고 흔적(기존 TechDoc 원고) — 파일 또는 `cards/` 아래 카드
MANUSCRIPT_MARKERS = ("writer_state.json", "draft_outline.json", "document_final.json")
CARDS_DIR = "cards"
# `plan/`은 기획 흔적(아래 이름 중 하나)이 있을 때만 TechDoc 기획 폴더 — 이름만 plan인 폴더(파이썬 패키지·
# 시험 자료·사용자 폴더)는 프로젝트 흔적이 아니다(v1.12-p4)
PLAN_DIR_SIGNS = (PLAN_FILE, PLAN_JSON, APPROVAL_FILE, DERIVED_FILE, HISTORY_DIR, "reviews", "prelim")
BOUNDARY_MARKERS = ("techdoc.project.yaml", ".git")  # 위로 찾기를 멈추는 프로젝트 경계
# 단계를 실제로 하는 스크립트(autopilot_step·merge_research·render …)가 게이트에 막혔을 때의 종료 코드.
# 그 스크립트들의 기존 코드(1·2·3)와 겹치지 않게 따로 둔다. 끄는 플래그·환경 변수는 없다(노트 6.2).
PLAN_REFUSED_EXIT = 5

# 렌더·덱 형식 이름 → 기획서 3절 매체(하나라도 있으면 됨). 호출하는 쪽(render·deck)은 이 표로만 옮긴다.
# docx·md는 책 원고의 편집용 사본이라 책 매체(webbook·pdf) 하나가 있으면 된다.
FORMAT_MEDIA: dict[str, tuple[str, ...]] = {
    "webbook": ("webbook",),
    "html": ("webbook",),
    "pdf": ("pdf",),
    "docx": ("webbook", "pdf"),
    "md": ("webbook", "pdf"),
    "pptx": ("pptx",),
    "web_deck": ("web_deck",),
    "web-deck": ("web_deck",),
}
# 덱 단계에서만 쓰는 형식 별칭 — `/techdoc-deck --formats web,pptx`의 web = 웹 덱(v1.12-h5). 렌더 단계의 판정은
# 바꾸지 않는다(전역 별칭이면 `--stage render --formats web`의 뜻이 바뀐다, h5 리뷰 1차 M1).
DECK_FORMAT_ALIASES: dict[str, str] = {"web": "web_deck"}

REASONS = ("ok", "external", "legacy", "no_plan", "incomplete", "not_approved", "stale",
           "stage_requirement")
_ISO_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})")
_SHA = re.compile(r"[0-9a-f]{64}")

__all__ = [
    "APPROVAL_SCHEMA",
    "CONVERSION_STAGES",
    "DEFAULT_RENDER_FORMATS",
    "DERIVED_SCHEMA",
    "DERIVED_TARGETS",
    "DIRECT_MODE",
    "FORMAT_MEDIA",
    "LEGACY_STAGES",
    "MANUSCRIPT_MARKERS",
    "PLAN_REFUSED_EXIT",
    "REASONS",
    "STAGES",
    "Approval",
    "GateResult",
    "Impact",
    "PlanApprovalError",
    "PlanGateError",
    "approve",
    "approve_next_command",
    "approve_note",
    "approve_ready_lines",
    "check_for_derivation",
    "check_gate",
    "completeness_blocking",
    "compute_impact",
    "find_doc_dir",
    "gate_exit_code",
    "is_external_source",
    "is_plan_derived",
    "is_techdoc_project",
    "next_lines",
    "parse_approve_args",
    "parse_to_json",
    "plan_media_for",
    "plan_render_formats",
    "plan_report_line",
    "record_derived",
    "require_plan",
    "revise",
    "stamp_problems",
]


class PlanGateError(Exception):
    """단계 진입 거부(`require_plan`). `result`는 막은 판정(`GateResult`) — 이유·다음 명령을 싣는다."""

    def __init__(self, result: GateResult):
        self.result = result
        msg = f"기획 게이트가 {result.stage} 단계를 막음 — {result.reason}"
        if result.detail:
            msg += f": {result.detail}"
        if result.next_command:
            msg += "\n" + "\n".join(next_lines(result.next_command))
        super().__init__(msg)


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
    # 승인 중 알림(예: 읽지 못한 옛 도장을 비켜 둠) — 도장 파일에는 싣지 않는다
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("notes")
        return d


@dataclass(frozen=True)
class GateResult:
    """단계 게이트 결과. 승인 토큰(해시 앞 8자)·해시는 싣지 않는다(기계용 출력, 리뷰 1차 I2)."""

    ok: bool
    reason: str
    detail: str = ""
    next_command: str = ""
    # 기획 상태 — approved(승인된 최신 기획서) · external(외부 원고 변환, 게이트 밖) · "" (그 밖)
    plan: str = ""
    stage: str = ""
    revision: int | None = None
    doc: str = ""  # 찾은 문서 폴더(기획서가 있는 곳) — 없으면 받은 폴더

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


def config_root(out_dir) -> Path:
    """설정 파일(techdoc.project.yaml)이 있는 곳 — 문서 폴더, 없으면 그 부모(프로젝트 루트). 둘 다 없으면 문서 폴더.
    기획 게이트·자율 모드 qc(`/techdoc-qc <설정 루트>`·quality 완료 판정)가 함께 쓴다."""
    out_dir = Path(out_dir)
    from techdoc_core.qc.config import CONFIG_NAME

    for cand in (out_dir, out_dir.parent):
        if (cand / CONFIG_NAME).is_file():
            return cand
    return out_dir


def _validate_config(out_dir: Path):
    from techdoc_core.qc.config import load_config

    return load_config(config_root(Path(out_dir)))


# ── 문서 폴더 찾기(위로, 프로젝트 경계까지) ──

def _chain(path, project=None) -> list[Path]:
    """받은 폴더부터 위로 — 명시 `project`(포함)나 경계 표지가 있는 폴더(포함)에서 멈춘다."""
    start = Path(path).resolve()
    stop = Path(project).resolve() if project is not None else None
    out: list[Path] = []
    for d in (start, *start.parents):
        out.append(d)
        if stop is not None:
            if d == stop:
                break
        elif any((d / m).exists() for m in BOUNDARY_MARKERS):
            break
    return out


def find_doc_dir(path, project=None) -> Path | None:
    """사슬에서 `plan/기획서.md`가 있는 첫 폴더(문서 폴더). 없으면 None."""
    return next((d for d in _chain(path, project) if (d / PLAN_DIR / PLAN_FILE).is_file()), None)


def _has_plan_mark(d: Path) -> bool:
    plan = d / PLAN_DIR
    return plan.is_dir() and any((plan / s).exists() for s in PLAN_DIR_SIGNS)


def _has_manuscript(d: Path) -> bool:
    if any((d / m).is_file() for m in MANUSCRIPT_MARKERS):
        return True
    cards = d / CARDS_DIR
    return cards.is_dir() and any(cards.glob("*_card.json"))


def _has_marker(d: Path) -> bool:
    return _has_manuscript(d) or _has_plan_mark(d)


def _marker_dir(path, project=None) -> Path | None:
    return next((d for d in _chain(path, project) if _has_marker(d)), None)


def _plan_mark_dir(path, project=None) -> Path | None:
    return next((d for d in _chain(path, project) if _has_plan_mark(d)), None)


# 이전(migrate)의 부작용 알림 — 골격 `plan/`이 생기면 그 폴더는 「기획 중」이라 legacy 변환도 막힌다(노트 6.4)
MIGRATE_WARNING = "이전하면 승인 전까지 렌더·내보내기도 막힌다 — 되돌리려면 plan/ 삭제"


def _migrate_hint(base: Path) -> str:
    """기획서 없는 기존 원고의 이전 경로(노트 6.4) — 골격을 만든 뒤 인터뷰로 판단 칸을 채운다."""
    return f"python -m scripts.plan_gate migrate --doc {base} 뒤 /techdoc-plan --from-existing"


def is_external_source(path, project=None) -> bool:
    """사슬(받은 폴더 → 프로젝트 경계) 어디에도 TechDoc 프로젝트 흔적(writer_state.json·draft_outline.json·
    기획 흔적이 있는 plan/)이 없음 = 외부 원고."""
    return _marker_dir(path, project) is None


def is_techdoc_project(path, project=None) -> bool:
    """TechDoc 출력 폴더인가 — 받은 폴더(또는 위로 프로젝트 경계·명시 `project`까지)에 `writer_state.json`·
    `draft_outline.json`·기획 흔적이 있는 `plan/` 중 하나가 있다. 아니면 외부 원고(노트 6.5)."""
    return not is_external_source(path, project)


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


def finding_open(f: dict) -> bool:
    """검토 지적 하나가 아직 「반드시」 미해결인가 (v1.12-p5 리뷰 1차 I3).

    닫힘은 둘뿐이다: ① `decision`이 「고침」이고 그 관점이 다시 검토해 `rechecked: true`를 단 것
    ② `decision`이 「거절」이고 사용자 답(날짜·「인용」)이 붙은 것 — 메인 세션 단독 거절은 미해결이다."""
    if not isinstance(f, dict) or str(f.get("severity") or "").strip() != MUST_SEVERITY:
        return False
    d = str(f.get("decision") or "").strip()
    if d.startswith("고침"):
        return f.get("rechecked") is not True
    if d.startswith("거절"):
        return not _USER_ANSWER.search(d)
    return True


def _review_file_problems(out_dir, plan: PlanDoc, name: str, rows: list) -> list[str]:
    """관점 검토 파일 `plan/reviews/<관점>.json`과 12절 표 행 대조 — 표만 고쳐 막음을 지우지 못하게."""
    rel = f"{PLAN_DIR}/{REVIEWS_DIR}/{name}.json"
    path = _paths(out_dir)["dir"] / REVIEWS_DIR / f"{name}.json"
    if not path.is_file():
        return [f"「{name}」 관점 검토 파일 없음 — {rel}(reviewer 기획 모드가 쓴다)"]
    data = _read_json(path)
    if not isinstance(data, dict) or data.get("schema") != REVIEW_SCHEMA:
        return [f"{rel}을 읽지 못함(JSON·schema {REVIEW_SCHEMA} 아님)"]
    out: list[str] = []
    if "".join(str(data.get("perspective") or "").split()) != "".join(name.split()):
        out.append(f"{rel}의 관점이 「{name}」이 아님")
    rev = data.get("plan_revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev != plan.revision:
        out.append(f"「{name}」 검토 판 rev{rev} ≠ 기획서 rev{plan.revision} — 그 관점 다시 검토"
                   "(stale review)")
    findings = data.get("findings")
    if not isinstance(findings, list):
        return [*out, f"{rel}의 findings가 목록이 아님"]
    opened = sum(1 for f in findings if finding_open(f))
    if data.get("must_open") != opened:
        out.append(f"{rel}의 must_open({data.get('must_open')}) ≠ 닫히지 않은 「반드시」 {opened}건")
    if opened:
        out.append(f"「{name}」 검토 파일에 「반드시」 미해결 {opened}건(고침은 다시 검토 확인, 거절은 사용자 답)")
    verdict = str(data.get("verdict") or "").strip()
    for r in rows:
        if r.must_open is not None and r.must_open != opened:
            out.append(f"12절 「{name}」 행의 반드시 미해결 {r.must_open} ≠ 검토 파일 {opened}")
        if r.verdict.strip() != verdict:
            out.append(f"12절 「{name}」 행의 판정 「{r.verdict.strip()}」 ≠ 검토 파일 「{verdict}」")
    return out


def _review_problems(plan: PlanDoc, out_dir=None) -> list[str]:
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
            if "".join(r.verdict.split()).lower() in OPPOSE_VERDICTS:
                # 「반대」 = 「반드시」 지적(E25) — 청중의 헤드라인 통독·디자이너의 ④ 칸 검토가 통하지 않으면
                # 숫자 칸이 0이어도 승인하지 않는다(고친 뒤 그 관점을 다시 검토)
                out.append(f"「{name}」 관점 판정 「{r.verdict.strip()}」 — 반대는 「반드시」 지적, 고친 뒤 다시 검토")
        if out_dir is not None:
            out += _review_file_problems(out_dir, plan, name, rows)
    return out


def stamp_problems(stamp: dict | None) -> list[str]:
    """승인 도장 칸 검사(손으로 쓴 도장 방지) — 형식·by·mode·판·해시·typed = 해시 앞 8자·문구·ISO 시각.

    지금 기획서와의 일치(낡음)는 따로 본다."""
    if stamp is None:
        return ["승인 도장을 읽지 못함(JSON 아님)"]
    bad: list[str] = []
    if stamp.get("schema") != APPROVAL_SCHEMA:
        bad.append(f"schema ≠ {APPROVAL_SCHEMA}")
    if stamp.get("by") != "user":
        bad.append("by ≠ user")
    if stamp.get("mode") != DIRECT_MODE:
        bad.append(f"mode ≠ {DIRECT_MODE}")
    rev = stamp.get("revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 1:
        bad.append("revision이 1 이상 정수가 아님")
    sha = stamp.get("plan_sha256")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        bad.append("plan_sha256이 해시 꼴이 아님")
    elif stamp.get("typed") != sha[:8]:
        bad.append("typed ≠ plan_sha256 앞 8자")
    quote = stamp.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        bad.append("quote 비어 있음")
    at = stamp.get("at")
    ok_at = isinstance(at, str) and bool(_ISO_AT.fullmatch(at))
    if ok_at:
        try:
            datetime.fromisoformat(at.replace("Z", "+00:00"))
        except ValueError:
            ok_at = False
    if not ok_at:
        bad.append("at이 ISO 시각이 아님")
    return bad


# ── 승인 ──

def approve(out_dir, *, typed: str, quote: str, mode: str = DIRECT_MODE) -> Approval:
    """사용자의 승인 도장. 조건을 모두 채울 때만 `plan/approval.json`을 쓴다(아니면 `PlanApprovalError`).

    함께 `plan/plan.json`(파생)을 지금 기획서로 다시 쓰고, 승인판 사본을 `plan/history/rev<N>/`에 둔다.
    읽지 못하거나 칸이 틀린 옛 도장은 막다른 길이 되지 않게 `history/corrupt-approval-<해시>.json`으로 비켜 두고
    새로 승인한다(`Approval.notes`에 알림, 리뷰 1차 M7)."""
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
    notes: list[str] = []
    corrupt: bytes | None = None
    if p["approval"].is_file():
        old = _read_json(p["approval"])
        problems = stamp_problems(old)
        if problems:
            corrupt = p["approval"].read_bytes()
        elif old.get("plan_sha256") == sha:
            raise PlanApprovalError("already_approved", f"이미 승인된 판(rev{old.get('revision')})")
        else:
            raise PlanApprovalError("stale", "승인 뒤 기획서가 바뀜 — 먼저 개정(`plan_gate revise --why`)으로 "
                                             "승인판을 보관하고 판을 올린 뒤 다시 승인")
    typed_n = (typed or "").strip().lower()
    if len(typed_n) != 8 or typed_n != sha[:8]:
        raise PlanApprovalError("typed", "입력한 승인 토큰이 지금 기획서와 다름 — 사람이 보는 요약"
                                         "(`plan_gate show-token`)에서 보고 있는 판을 다시 확인")
    plan, err = _load(out_dir)
    if plan is None:
        raise PlanApprovalError("incomplete", err or "기획서를 읽지 못함")
    problems = _review_problems(plan, out_dir)
    if problems:
        raise PlanApprovalError("reviews", "; ".join(problems))
    blocking = completeness_blocking(out_dir, plan)
    if blocking:
        head = "; ".join(blocking[:5]) + (f" 외 {len(blocking) - 5}건" if len(blocking) > 5 else "")
        raise PlanApprovalError("incomplete", f"완전성 검사 막음 {len(blocking)}건 — {head}")

    if corrupt is not None:
        aside = p["history"] / f"corrupt-approval-{hashlib.sha256(corrupt).hexdigest()[:12]}.json"
        aside.parent.mkdir(parents=True, exist_ok=True)
        aside.write_bytes(corrupt)
        p["approval"].unlink()
        notes.append(f"읽지 못한 옛 승인 도장을 {aside.relative_to(Path(out_dir))}로 비켜 둠")
    rev = plan.revision
    stamp = Approval(revision=rev, plan_sha256=sha, typed=typed_n, quote=quote,
                     at=_now().strftime("%Y-%m-%dT%H:%M:%SZ"), notes=tuple(notes))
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

def plan_media_for(fmt: str) -> tuple[str, ...] | None:
    """렌더·덱 형식 이름 → 기획서 매체(하나라도 있으면 됨). 모르는 이름은 None."""
    return FORMAT_MEDIA.get((fmt or "").strip().lower())


# 형식을 주지 않은 렌더의 후보 — 기획서 없는(legacy·외부) 원고는 이 넷을 그대로 쓴다(v1.11 기본값)
DEFAULT_RENDER_FORMATS = ("html", "pdf", "docx", "md")
# 기획서 3절에서 형식을 정할 때의 후보 — 3절에 webbook이 있으면 다쪽 웹북도 만든다(검증 F3 V-18,
# 예전에는 단일 HTML만 만들고 웹북은 조용히 건너뜀). 기획서 없는 원고의 기본값은 DEFAULT_RENDER_FORMATS 그대로.
PLAN_RENDER_CANDIDATES = ("webbook", *DEFAULT_RENDER_FORMATS)


def plan_render_formats(out_dir, project=None,
                        candidates: tuple[str, ...] = PLAN_RENDER_CANDIDATES
                        ) -> tuple[str, ...] | None:
    """형식을 주지 않은 렌더가 만들 형식 — 사슬에서 찾은 기획서 3절 매체에 맞는 후보만(후보 순서 유지).

    기획서가 없거나 읽지 못하면 None(호출하는 쪽이 v1.11 기본값을 쓴다 — 막을지는 게이트가 따로 본다).
    승인 여부는 보지 않는다(승인·낡음은 `require_plan`이 그대로 막는다). 3절에 책 매체가 없으면 빈 튜플
    (v1.12 최종 리뷰 I2 — 고정 기본값 `html,pdf,docx,md`가 pdf 없는 기획서에서 렌더를 막던 이음매)."""
    found = find_doc_dir(Path(out_dir), project)
    if found is None:
        return None
    plan, _err = _load(found)
    if plan is None:
        return None
    have = {f.media for f in plan.formats}
    return tuple(x for x in candidates if have.intersection(FORMAT_MEDIA.get(x, ())))


def plan_title(out_dir, project=None) -> str | None:
    """사슬에서 찾은 기획서의 제목 — 없거나 읽지 못하거나 비었으면 None. 승인 여부는 보지 않는다(게이트 몫).
    자율 모드 렌더 명령의 `--title`이 쓴다(v1.14 Task 11c)."""
    found = find_doc_dir(Path(out_dir), project)
    if found is None:
        return None
    plan, _err = _load(found)
    title = (plan.title or "").strip() if plan is not None else ""
    return title or None


def _derived_problems(p: dict[str, Path], out_dir: Path, sha: str) -> list[str]:
    present = [t for t in DERIVED_TARGETS if (out_dir / t).is_file()]
    if not p["derived"].is_file():
        return [f"파생 파일 {t}이 있는데 {PLAN_DIR}/{DERIVED_FILE}이 없음 — 기획서에서 만든 것인지 알 수 없음"
                for t in present]
    data = _read_json(p["derived"])
    if data is None or not isinstance(data.get("files"), dict):
        return [f"{PLAN_DIR}/{DERIVED_FILE}을 읽지 못함"]
    out: list[str] = []
    if data.get("plan_sha256") != sha:
        out.append(f"{PLAN_DIR}/{DERIVED_FILE}이 지금 승인된 기획서에 묶여 있지 않음(plan_sha256)")
    files = data["files"]
    out += [f"파생 파일 {t}이 {PLAN_DIR}/{DERIVED_FILE} 목록에 없음" for t in present if t not in files]
    for rel in sorted(files):
        f = out_dir / rel
        if not f.is_file():
            out.append(f"파생 파일 {rel} 없음")
        elif hashlib.sha256(f.read_bytes()).hexdigest() != files[rel]:
            out.append(f"파생 파일 {rel}이 기획서에서 만든 뒤 바뀜")
    return out


def _format_problems(plan: PlanDoc, formats) -> list[str]:
    have = {f.media for f in plan.formats}
    out: list[str] = []
    for x in formats:
        media = plan_media_for(x)
        if media is None:
            out.append(f"모르는 형식 {x!r} — {', '.join(FORMAT_MEDIA)} 중 하나")
        elif not have.intersection(media):
            out.append(f"형식 {x}(기획서 매체 {' 또는 '.join(media)})이 기획서 3절에 없음")
    return out


def _stage_problem(plan: PlanDoc, stage: str, formats, level) -> str:
    if stage == "deck":
        if plan.deck is None:
            return "기획서에 덱 기획 절이 없음"
        return "; ".join(_format_problems(plan, [DECK_FORMAT_ALIASES.get(f, f) for f in formats]))
    if stage == "edition":
        if not level:
            return "판 수준이 주어지지 않음"
        if level == ORIGINAL_LEVEL:
            return "" if ORIGINAL_LEVEL in plan.levels() else (
                "expert는 원본 — 판 단계 대상 아님(2절 독자 수준에도 expert가 없음)")
        if level not in (plan.editions or {}):
            return f"판 기획 절에 수준 {level!r}가 없음"
    if stage == "render":
        if not formats:
            return "렌더 형식이 주어지지 않음 — 만들 형식을 넘겨야 기획서 3절과 대조한다"
        return "; ".join(_format_problems(plan, formats))
    return ""


def _norm_formats(formats) -> tuple[str, ...]:
    """형식 목록 — 글 하나("webbook,pdf")는 쉼표로 나눈다(글자 하나하나로 쪼개지 않게)."""
    if formats is None:
        return ()
    if isinstance(formats, str):
        formats = formats.split(",")
    return tuple(x.strip() for x in formats if x and x.strip())


def check_gate(out_dir, stage: str, *, formats=(), level: str | None = None,
               project=None, outline=None) -> GateResult:
    """하위 단계 진입 판정. 모르는 단계 이름은 ValueError. `project`는 위로 찾기를 멈출 루트(명시).

    `outline`(선택): 그 단계가 읽을 목차 파일. 승인된 기획서 프로젝트에서는 기획서에서 파생한
    `<문서 폴더>/draft_outline.json`이어야 한다(다른 목차 = 기획을 비켜 가는 길, p4 리뷰 1차 I3)."""
    r = _check(out_dir, stage, formats=formats, level=level, project=project, derived=True)
    if r.ok and r.plan == "approved" and outline:
        want = (Path(r.doc) / DERIVED_TARGETS[0]).resolve()
        if Path(outline).resolve() != want:
            return GateResult(False, "stage_requirement",
                              f"목차 {outline}은 기획서에서 파생한 {want}가 아님 — 승인된 프로젝트는 "
                              f"{DERIVED_TARGETS[0]}만 읽는다",
                              f"--outline {want}  (목차를 바꾸려면 기획서 개정 → 다시 승인 → "
                              "python -m scripts.plan_gate outline)",
                              plan="", stage=r.stage, revision=r.revision, doc=r.doc)
    return r


def is_plan_derived(out_dir, rel: str = DERIVED_TARGETS[0]) -> bool:
    """`<out_dir>/<rel>`이 기획서에서 파생한 파일인가(`plan/derived.json` 목록에 있음) — 그러면 다른 도구가
    그 파일을 고쳐 쓰지 않는다(고치면 승인된 프로젝트가 스스로 낡는다, p4 리뷰 1차 I3)."""
    data = _read_json(_paths(out_dir)["derived"]) if _paths(out_dir)["derived"].is_file() else None
    return bool(data) and isinstance(data.get("files"), dict) and rel in data["files"]


def check_for_derivation(out_dir) -> GateResult:
    """목차 파생(`plan_gate outline`) 앞 판정 — `check_gate(…, "outline")`와 같되 파생 파일 낡음만 보지 않는다
    (파생이 바로 그것을 고치는 일이므로). 승인·완전성·검토·plan.json 낡음은 그대로 막는다."""
    return _check(out_dir, "outline", derived=False)


def require_plan(out_dir, stage: str, *, formats=(), level: str | None = None,
                 project=None) -> GateResult:
    """스크립트 진입점 공용 — 통과면 판정을 돌려주고, 막히면 `PlanGateError`. 우회 인자는 없다."""
    r = check_gate(out_dir, stage, formats=formats, level=level, project=project)
    if not r.ok:
        raise PlanGateError(r)
    return r


def plan_report_line(r: GateResult) -> str:
    """통과한 진입점이 보고 첫 줄에 남기는 기획 상태 — approved·legacy·external(승인 토큰은 싣지 않음)."""
    if r.plan == "external":
        return "plan: external — 외부 원고 형식 변환(기획 게이트 밖)"
    if r.plan == "legacy":
        return f"plan: legacy — {r.detail}"
    return f"plan: approved rev{r.revision} ({r.doc})"


def _autopilot_outline_done(out: Path) -> bool:
    """자율 모드 상태(`autopilot_state.json`)에 outline이 completed인가 — 그 뒤 목차가 없어지면 완화하지 않는다
    (실행 중 지워진 목차는 다시 파생하라고 막는다). 상태 파일이 없거나 못 읽으면 False(시작 전)."""
    data = _read_json(out / "autopilot_state.json")
    stages = data.get("stages") if isinstance(data, dict) else None
    return isinstance(stages, dict) and stages.get("outline") == "completed"


def _check(out_dir, stage: str, *, formats=(), level: str | None = None, project=None,
           derived: bool = True) -> GateResult:
    if stage not in STAGES:
        raise ValueError(f"모르는 단계 {stage!r} — {', '.join(STAGES)} 중 하나")
    given = Path(out_dir)
    found = find_doc_dir(given, project)
    out = found or given
    _validate_config(out)  # 설정이 잘못이면 어느 판정보다 먼저 ConfigError(CLI 종료 4)
    p = _paths(out)
    doc = str(out)
    qdoc = _quoted_abs(out)  # 안내 명령 속 경로 — 승인 안내와 같은 꼴(따옴표 친 절대 경로, 리뷰 Minor 4)
    formats = _norm_formats(formats)

    def res(ok, reason, detail="", nxt="", **kw) -> GateResult:
        return GateResult(ok, reason, detail, nxt, stage=stage, doc=doc, **kw)

    if found is None:
        marker = _marker_dir(given, project)
        if stage in CONVERSION_STAGES and marker is None:
            return res(True, "external", "외부 원고 형식 변환 — 기획 게이트 밖",
                       plan="external")
        planned = _plan_mark_dir(given, project)  # 기획 중(기획 흔적 있음) — 전체 게이트
        manuscript = next((d for d in _chain(given, project) if _has_manuscript(d)), None)
        if planned is None and manuscript is not None:
            hint = _migrate_hint(manuscript)
            if stage in LEGACY_STAGES:
                return res(True, "legacy", f"기존 원고, 새 작업 전 migrate 권장({MIGRATE_WARNING}) — {hint}",
                           plan="legacy")
            return res(False, "no_plan", f"기획서 없음(기존 원고 {_paths(manuscript)['md']}) — {hint}",
                       hint)
        if not given.exists():  # 오타일 수 있다 — 새 기획을 권하기 전에 폴더가 없다고 알린다(검증 F3 V-23)
            return res(False, "no_plan", f"출력 폴더가 없음 — {given.resolve()}",
                       f"경로가 맞는지(오타) 확인한다 — 새 문서를 시작하려면 /techdoc-plan \"<제목>\" -o "
                       f"{_quoted_abs(given)}")
        base = planned or marker or given
        return res(False, "no_plan", f"기획서 없음 — {_paths(base)['md']}", "/techdoc-plan \"<제목>\"")

    sha = plan_sha256(p["md"])
    plan, err = _load(out)
    if plan is None:
        return res(False, "incomplete", err or "기획서를 읽지 못함", "/techdoc-plan  (기획서 고침)")
    kw = {"revision": plan.revision}
    revise_cmd = (f"/techdoc-plan --revise --why \"…\" -o {qdoc}  (개정 사유를 사용자에게 묻는다) "
                  f"→ 사용자가 /techdoc-plan-approve --doc {_quoted_abs(out)}")

    # 기존 원고 옆의 승인 전 기획서 = 이전(migrate) 골격을 채우는 중 — 이어 채우기는 --from-existing(p6 리뷰 1차 M4)
    plan_cmd = ("/techdoc-plan --from-existing" if _has_manuscript(out) and not p["approval"].is_file()
                else "/techdoc-plan")
    # 도장이 있어도 매번 — 도장은 완전성·검토 막음을 덮지 못한다(리뷰 1차 I1)
    blocking = completeness_blocking(out, plan)
    if blocking:
        return res(False, "incomplete", f"완전성 검사 막음 {len(blocking)}건 — {blocking[0]}",
                   f"{plan_cmd} -o {qdoc}  (보완 뒤 python -m scripts.plan_gate status --doc {qdoc})", **kw)
    problems = _review_problems(plan, out)
    if problems:
        return res(False, "incomplete", "; ".join(problems), f"{plan_cmd} -o {qdoc}  (다관점 검토)", **kw)

    approve_cmd = approve_next_command("plan", out)
    if not p["approval"].is_file():
        return res(False, "not_approved", f"승인 도장 없음 — 기획서 rev{plan.revision}", approve_cmd, **kw)
    stamp = _read_json(p["approval"])
    bad = stamp_problems(stamp)
    if bad:
        return res(False, "not_approved", f"{PLAN_DIR}/{APPROVAL_FILE}이 올바른 승인 도장이 아님"
                                          f"(읽지 못했거나 칸이 틀림: {'; '.join(bad)}) — 다시 승인",
                   approve_cmd, **kw)
    if stamp["plan_sha256"] != sha:
        return res(False, "stale", f"승인 뒤 기획서가 바뀜(승인 rev{stamp['revision']})", revise_cmd, **kw)
    if stamp["revision"] != plan.revision:
        return res(False, "stale", f"판 불일치(승인 rev{stamp['revision']} ≠ 기획서 "
                                   f"rev{plan.revision})", revise_cmd, **kw)
    pj = _read_json(p["json"]) if p["json"].is_file() else None
    if pj is None or pj != json.loads(plan_json_bytes(plan)):
        what = "없음" if pj is None else "기획서.md와 다름"
        return res(False, "stale", f"{PLAN_DIR}/{PLAN_JSON} {what}",
                   f"python -m scripts.plan_gate parse --doc {qdoc}", **kw)
    # 자율 모드 시작은 승인된 최신 기획서만 본다 — 파생 파일이 아예 없는 것은 첫 단계 outline이 할 일이다
    # (러너가 `plan_gate outline`으로 직접 파생). 파생 파일이 있는데 낡은 것은 그대로 막는다(v1.14 Task 11b).
    if (stage == "autopilot" and not any((out / t).is_file() for t in DERIVED_TARGETS)
            and not _autopilot_outline_done(out)):
        derived = False
    stale_derived = _derived_problems(p, out, sha) if derived else []
    if stale_derived:
        # 기획서·승인은 최신이다 — 파생만 다시 하면 풀린다(개정·재승인은 승인이 낡았을 때만 안내, Task 11b)
        return res(False, "stale", "; ".join(stale_derived),
                   f"python -m scripts.plan_gate outline --doc {qdoc}  (기획서에서 다시 파생 — 손으로 고친 "
                   f"목차는 {PLAN_DIR}/history에 보관된다)", **kw)
    problem = _stage_problem(plan, stage, formats, level)
    if problem:
        return res(False, "stage_requirement", problem, "기획서에 더한 뒤 " + revise_cmd, **kw)
    return res(True, "ok", f"승인된 기획서 rev{plan.revision}", plan="approved", **kw)


def gate_exit_code(result: GateResult) -> int:
    """CLI 종료 코드 — 0 통과(external 포함) · 1 막음 · 2 기획서 없음."""
    if result.ok:
        return 0
    return 2 if result.reason == "no_plan" else 1


def record_derived(out_dir, files: dict[str, bytes]) -> tuple[GateResult, list[Path]]:
    """승인된 기획서에서 만든 파생 파일을 쓰고 `plan/derived.json`에 해시로 묶는다(`plan_gate outline`).

    먼저 `check_for_derivation`으로 승인된 최신 기획서인지 본다(아니면 `PlanGateError`, 아무것도 쓰지 않음).
    기획서에서 만든 것이 아닌 기존 파일(손으로 고친 목차·옛 프로젝트 목차)은 덮어쓰기 전에
    `plan/history/<이름>-<해시 12자>.<확장자>`로 보관한다(지우지 않음). 돌려주는 값: (판정, 보관한 경로)."""
    r = check_for_derivation(out_dir)
    if not r.ok:
        raise PlanGateError(r)
    out = Path(r.doc)
    p = _paths(out)
    unknown = sorted(set(files) - set(DERIVED_TARGETS))
    if unknown:
        raise ValueError(f"파생 대상이 아님: {', '.join(unknown)} — {', '.join(DERIVED_TARGETS)}")
    old = _read_json(p["derived"]) if p["derived"].is_file() else None
    old_files = (old or {}).get("files") if isinstance((old or {}).get("files"), dict) else {}
    kept: list[Path] = []
    recorded: dict[str, str] = {}
    for rel in sorted(files):
        data = files[rel]
        target = out / rel
        if target.is_file():
            cur = target.read_bytes()
            cur_sha = hashlib.sha256(cur).hexdigest()
            if cur != data and old_files.get(rel) != cur_sha:
                stem, dot, ext = rel.rpartition(".")
                aside = p["history"] / f"{stem or rel}-{cur_sha[:12]}{dot}{ext if stem else ''}"
                aside.parent.mkdir(parents=True, exist_ok=True)
                aside.write_bytes(cur)
                kept.append(aside)
        target.write_bytes(data)
        recorded[rel] = hashlib.sha256(data).hexdigest()
    stamp = _read_json(p["approval"]) or {}
    p["derived"].write_bytes(_dump({"schema": DERIVED_SCHEMA, "plan_sha256": stamp.get("plan_sha256"),
                                    "revision": stamp.get("revision"), "files": recorded}))
    return r, kept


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
    if stamp is None or stamp_problems(stamp):
        raise PlanApprovalError("not_approved", "승인된 판이 없음(또는 도장이 올바르지 않음) — 승인 전에는 "
                                                "기획서를 그냥 고친 뒤 다시 승인한다")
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
