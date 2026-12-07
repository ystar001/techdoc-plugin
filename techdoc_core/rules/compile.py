"""단계별 규칙 묶음(brief) compile · 전달 영수증 (v1.13 k11, k10·s1 흡수 — 설계 G.2~G.6, 결정 E31).

작성·서식 소급·덱 설계·검토·조사 단계의 서브에이전트에게 **그 단계의 규칙**을 파일 하나로 넘긴다.

- 고른다: `lifecycle.status ∈ {active, trial}` ∧ 그 단계가 범위(`scope.stages ∋ stage` — 범위가 비면 `inject`의
  `stage`가 그 단계일 때) ∧ `achieve`에 `inject`. 헌장 K statement는 늘(진행 헌장 PR·운영 헌장 G는 주입하지 않음,
  G.4). 범위 안인데 주입 수단이 없는 규칙은 「점검만 id 목록」 한 줄.
- 줄 세운다: 등급 M0 > M1 > S > MAY → `risk.severity` → id. 원장(위반 기록)과 무관하게 고정이다.
- 낸다: `[반드시] <id> <statement>` 한 줄씩, M0·M1은 나쁜 예 모두(최대 3줄)·S·MAY는 첫 줄, 문턱 토큰(`tok.…`)은 값으로 풀어 적는다.
  작성·서식 소급·검토 단계는 끝에 세 물음 절(`bundles/core/quality_questions.yaml` 맨 앞 셋).
- 예산(G.5 시작값): 단계 규칙 블록 ≤ 6,000자. 넘치면 **자르지 않고** 집행 상태 「집행」인 S부터 점검만 목록으로
  옮기고 「qc가 잡는 규칙 N건: id …」 한 줄로 알린다. 헌장·M0·M1은 빼지 않는다(넘겨도 싣고 `over_budget=True`).
- 파일: `<output>/.techdoc/briefs/<stage>[.<perspective>].<hash8>.md` — 머리에 `brief_id`(무작위 8자, 파일 이름·해시
  계산 밖)·해시·주입 id·점검만 id. 같은 규칙 묶음(같은 해시)이면 파일을 다시 쓰지 않고 돌려준다(병렬 writer 셋이
  같은 brief). 기록 `<output>/.techdoc/compile_log.jsonl`.
- 영수증: 작성자·검토자가 끝 보고에 적은 `brief_id`를 메인 세션이 `<output>/.techdoc/brief_receipts.jsonl`에 남긴다.
  카드 스키마·`writer_state.json` 스키마는 바꾸지 않는다(곁 파일). 모르는 brief_id는 `UnknownBriefError`.

결정적(같은 입력 → 같은 바이트, brief_id 줄 제외), LLM 0회.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import string
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml

from techdoc_core.rules.charter import label, part_of
from techdoc_core.rules.loader import RuleSet, load_rule_set
from techdoc_core.rules.schema import RuleRecord
from techdoc_core.rules.status import StatusContext, compute_status

__all__ = ["BRIEFS_DIR", "COMPILE_LOG", "QUESTION_STAGES", "RECEIPTS", "STAGES", "STAGE_BLOCK_MAX",
           "BriefBody", "BriefInputs", "BriefResult", "UnknownBriefError", "brief_id_of", "build_brief",
           "compile_brief", "load_brief_inputs", "read_compile_log", "read_receipts", "record_receipt",
           "resolve_layers"]

STAGES = ("write", "enrich", "deck_storyboard", "deck_spec", "review", "research")
QUESTION_STAGES = frozenset({"write", "enrich", "review"})   # 세 물음 절을 다는 단계
STAGE_BLOCK_MAX = 6000      # 단계 규칙 블록 예산 — 시작값, 출처 없음(설계 G.5)
BAD_MAX_STRICT = 3          # M0·M1 규칙에 싣는 나쁜 예 줄 수 상한(S·MAY는 1줄)
SIDE = ".techdoc"
BRIEFS_DIR = "briefs"
COMPILE_LOG = "compile_log.jsonl"
RECEIPTS = "brief_receipts.jsonl"
_LIVE = ("active", "trial")
_LEVEL_RANK = {"M0": 0, "M1": 1, "S": 2, "MAY": 3, "I": 4}
_SEVERITY_RANK = {"상": 0, "높음": 0, "high": 0, "중": 1, "보통": 1, "medium": 1, "하": 2, "낮음": 2, "low": 2}
_STAGE_TITLE = {"write": "작성", "enrich": "서식 소급", "deck_storyboard": "덱 콘티", "deck_spec": "덱 설계",
                "review": "검토", "research": "조사"}
_TOKEN = re.compile(r"`tok\.([A-Za-z0-9_.\-]+)`")
_PERSPECTIVE = re.compile(r"[\w가-힣\-]+")
_ID_ALPHABET = string.ascii_lowercase + string.digits
BRIEF_ID_LINE = "brief_id: "
_HASH_LINE = "- 해시: "


class UnknownBriefError(ValueError):
    """영수증의 brief_id가 compile 기록에 없다."""


@dataclass(frozen=True)
class BriefBody:
    """brief 글(brief_id 줄 없음)과 고른 결과 — 파일을 쓰지 않는 순수 계산."""

    text: str
    hash8: str
    injected: list[str]
    check_only: list[str]
    over_budget: bool
    moved: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class BriefResult:
    path: Path
    hash8: str
    brief_id: str
    injected: list[str]
    check_only: list[str]
    over_budget: bool


@dataclass(frozen=True)
class BriefInputs:
    """qc `PLG-brief`가 읽는 곁 파일 — compile 기록과 영수증."""

    out_dir: Path
    log: list[dict]
    receipts: list[dict]


# ── 층·설정 ──

def _find_config(output_dir: Path):
    from techdoc_core.qc.config import CONFIG_NAME, default_config, load_config

    for d in (output_dir, output_dir.parent):
        if (d / CONFIG_NAME).is_file():
            return load_config(d)
    return default_config(output_dir)


def resolve_layers(output_dir: Path, *, config=None, kind: str | None = None,
                   layers: Sequence[tuple[str, Path | None]] | None = None
                   ) -> tuple[list[tuple[str, Path | None]], str | None]:
    """(층 목록, 문서 종류). `layers`를 주면 그대로(문서 종류는 인자만), 아니면 설정에서 — 설정이 없으면 출력 폴더와
    그 부모의 `techdoc.project.yaml`, 그것도 없으면 본체 기본."""
    if layers is not None:
        return list(layers), kind
    from techdoc_core.qc.config import layer_dirs

    cfg = config if config is not None else _find_config(Path(output_dir))
    if kind:
        cfg = replace(cfg, kind=kind)
    return layer_dirs(cfg), cfg.kind


def _questions(kind: str | None) -> list[dict]:
    from techdoc_core.qc.config import load_quality_questions

    return load_quality_questions(SimpleNamespace(kind=kind) if kind else None)


def _token_values(layers: Sequence[tuple[str, Path | None]]) -> dict[str, object]:
    """층 폴더의 `tokens*.yaml` 값(뒤 층이 이김) — 규칙 statement의 `tok.<이름>`을 값으로 풀 때 쓴다."""
    out: dict[str, object] = {}
    for _layer, d in layers:
        if d is None or not Path(d).is_dir():
            continue
        for path in sorted(Path(d).glob("tokens*.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            rows = data.get("tokens") if isinstance(data, dict) else None
            for row in rows or []:
                if isinstance(row, dict) and "name" in row and "value" in row:
                    out[str(row["name"])] = row["value"]
    return out


def _default_status_ctx(layers: Sequence[tuple[str, Path | None]]) -> StatusContext:
    """게이트 레지스트리 수준으로 집행 상태를 셈한다. 예시 효능(L18)은 아직 재는 장치가 없어 잠정으로
    「막음 게이트가 있으면 막힌다」로 본다 — 넘친 S를 점검만으로 옮길 때 「qc가 잡는 규칙」을 가르는 데만 쓴다."""
    from techdoc_core.bundles.loader import BundleError, load_gate_specs

    try:
        present = [(n, Path(d)) for n, d in layers if d is not None and Path(d).is_dir()]
        gate_levels = {gid: spec.level for gid, spec in load_gate_specs(present).items()}
    except (BundleError, OSError, ValueError):
        gate_levels = {}

    def blocks(_rec, check) -> bool | None:
        return True if check.means == "gate" and gate_levels.get(check.ref) == "막음" else None

    return StatusContext(gate_levels=gate_levels, example_blocks=blocks)


# ── 고르기·줄 세우기 ──

def _natural(rule_id: str) -> tuple:
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", rule_id))


def _sort_key(rec: RuleRecord) -> tuple:
    sev = str((rec.risk or {}).get("severity") or "").strip()
    return (_LEVEL_RANK.get(rec.level, 9), _SEVERITY_RANK.get(sev, 3), _natural(rec.id))


def _in_stage(rec: RuleRecord, stage: str) -> bool:
    if rec.scope.stages:
        return stage in rec.scope.stages
    return any(a.means == "inject" and a.stage == stage for a in rec.achieve)


def _kind_ok(rec: RuleRecord, kind: str | None) -> bool:
    return not rec.scope.kinds or (kind is not None and kind in rec.scope.kinds)


def _select(rs: RuleSet, stage: str, kind: str | None) -> tuple[list[RuleRecord], list[RuleRecord],
                                                                 list[RuleRecord]]:
    """(헌장 K, 단계 주입 규칙, 점검만 규칙) — 각각 고정 순서."""
    charter_k, inject, check_only = [], [], []
    for rec in rs.records.values():
        if rec.lifecycle.status not in _LIVE or rec.level == "I" or rec.applies == "none":
            continue
        part = part_of(rec.id)
        if part == "K":
            charter_k.append(rec)
            continue
        if part is not None or not _kind_ok(rec, kind):
            continue
        if not _in_stage(rec, stage):
            continue
        if any(a.means == "inject" for a in rec.achieve):
            inject.append(rec)
        elif stage in rec.scope.stages:
            check_only.append(rec)
    return (sorted(charter_k, key=lambda r: _natural(r.id)), sorted(inject, key=_sort_key),
            sorted(check_only, key=_sort_key))


# ── 글 ──

def _with_values(text: str, values: dict[str, object]) -> str:
    def sub(m: re.Match) -> str:
        v = values.get(m.group(1))
        if v is None or isinstance(v, list | dict):
            return m.group(0)
        return f"{v}(`tok.{m.group(1)}`)"

    return _TOKEN.sub(sub, text)


def _rule_lines(rec: RuleRecord, values: dict[str, object], *, example: bool) -> list[str]:
    out = [f"- `{label(rec)}` **{rec.id}** {_with_values(rec.statement.strip(), values)}"]
    bad = rec.examples.bad if rec.examples else []
    if example and bad:
        # M0·M1은 나쁜 예를 모두(최대 BAD_MAX_STRICT줄), S·MAY는 첫 줄(리뷰 Fix 1 — 지시문 복사 문단의 표지 보존)
        n = BAD_MAX_STRICT if rec.level in ("M0", "M1") else 1
        out += [f"  - 나쁜 예: {' '.join(str(b).split())}" for b in bad[:n]]
    return out


def _block(lines: list[str]) -> str:
    return "\n".join(lines)


def _p0_lines(rs: RuleSet) -> list[str]:
    """아래 층(문서 종류·분야·시리즈·프로젝트)이 옛 P0 꼴로 더한 최우선 규칙 — 단계와 무관하게 늘 싣는다."""
    pr = rs.legacy_principles
    if pr is None:
        return []
    return [f"- `[반드시]` **{i.id}** {i.text}" for i in pr.items if getattr(i, "layer", "core") != "core"]


def build_brief(stage: str, *, layers: Sequence[tuple[str, Path | None]], kind: str | None = None,
                perspective: str | None = None, status_ctx: StatusContext | None = None,
                rule_set: RuleSet | None = None) -> BriefBody:
    """brief 글(brief_id 줄 없음)·해시·고른 id. 파일을 쓰지 않는다 — qc가 「낡은 규칙」을 판정할 때도 쓴다."""
    if stage not in STAGES:
        raise ValueError(f"모르는 단계: {stage!r} — {', '.join(STAGES)} 가운데 하나")
    if perspective is not None and not _PERSPECTIVE.fullmatch(perspective):
        raise ValueError(f"관점 이름은 글자·숫자·밑줄·붙임표만: {perspective!r}")
    rs = rule_set or load_rule_set(list(layers))
    values = _token_values(layers)
    charter_k, inject, check_only = _select(rs, stage, kind)
    p0 = _p0_lines(rs)
    ctx = status_ctx or _default_status_ctx(layers)

    def stage_block(rules: list[RuleRecord]) -> str:
        lines: list[str] = []
        for rec in rules:
            lines += _rule_lines(rec, values, example=True)
        if p0:
            lines += ["", "아래 층이 더한 최우선 규칙(옛 P0 꼴):", *p0]
        return _block(lines)

    # 예산 — 넘치면 「집행」 S를 낮은 순위부터 점검만으로(자르지 않음). 헌장·M0·M1·MAY·경고만 S는 남긴다
    kept = list(inject)
    moved: list[RuleRecord] = []
    movable = [r for r in reversed(inject) if r.level == "S" and compute_status(r, ctx) == "집행"]
    while len(stage_block(kept)) > STAGE_BLOCK_MAX and movable:
        rec = movable.pop(0)
        kept.remove(rec)
        moved.append(rec)
    moved.sort(key=_sort_key)
    body_block = stage_block(kept)
    over = len(body_block) > STAGE_BLOCK_MAX

    injected = [r.id for r in charter_k] + [r.id for r in kept]
    checks = [r.id for r in check_only] + [r.id for r in moved]
    title = _STAGE_TITLE[stage] + (f" · 관점 {perspective}" if perspective else "")
    head = [
        f"# 단계 규칙 묶음 — {title} (`{stage}`)",
        "",
        "> `python -m scripts.compile_brief`가 만든 파일이다. 이 파일을 다 읽고 따른다. 끝 보고에 맨 위 `brief_id` 값을"
        " 그대로 적는다(메인 세션이 받았는지를 영수증으로 남긴다).",
        "",
        f"- 문서 종류: {kind or '지정 없음'}",
        f"- 주입 규칙 id({len(injected)}건): {' '.join(injected) or '없음'}",
        f"- 점검만 규칙 id({len(checks)}건): {' '.join(checks) or '없음'}",
    ]
    if over:
        head.append(f"- 예산: 단계 규칙 블록 {len(body_block):,}자 > {STAGE_BLOCK_MAX:,}자 — 자르지 않고 모두 싣는다"
                    "(헌장·M0·M1은 빼지 않음)")
    parts = [_block(head), "",
             "## 헌장 — 늘 따른다", "", _block([f"- `{label(r)}` **{r.id}** {_with_values(r.statement.strip(), values)}"
                                            for r in charter_k]), "",
             f"## 이 단계 규칙 — {_STAGE_TITLE[stage]}", "", body_block or "- 없음", ""]
    tail = ["## 점검만 — 쓰지 않아도 qc·검토가 본다", ""]
    if check_only:
        tail.append(f"- 이 단계 범위의 점검 규칙 {len(check_only)}건: {' '.join(r.id for r in check_only)}")
    if moved:
        tail.append(f"- qc가 잡는 규칙 {len(moved)}건: {' '.join(r.id for r in moved)} — 예산 때문에 본문에서 옮겼다"
                    "(규칙은 그대로 적용된다)")
    if not check_only and not moved:
        tail.append("- 없음")
    parts += [*tail, ""]
    if stage in QUESTION_STAGES:
        qs = _questions(kind)[:3]
        if stage == "review":  # v1.13 q4 — 검토자는 절마다 판정해 검토 JSON sections[]에 싣는다
            parts += ["## 세 물음 — 절마다 판정한다", ""]
        else:
            parts += ["## 세 물음 — 절마다 스스로 점검한다", ""]
        parts += [f"- **{q['id']}** {q['question']} — 「예」의 조건: {q['observe']}" for q in qs]
        if stage == "review":
            parts += ["- 답은 예·부분·아니오. 「부분」·「아니오」에는 where(원고 위치)와 why를 단다 — 검토 JSON "
                      "`sections[].questions`. 분량은 기준이 아니다 — 짧다고 늘리라 하지 않고, 넘치면 별첨 후보로 적는다."
                      " 검토자는 새 사실을 더하지 않는다 — 더해야 하면 `adds_fact` + 원문 locator.", ""]
        else:
            parts += ["- 자료가 없어 「아니오」로 남긴 물음은 끝 보고에 적는다. 분량은 기준이 아니다 — 짧다고 늘려 쓰지 않고,"
                      " 넘치면 자르지 않고 별첨 후보로 보고한다.", ""]
    text = "\n".join(parts)
    hash8 = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
    # 해시 줄은 머리 목록 첫 줄 — 해시 계산 밖
    text = text.replace("\n- 문서 종류: ", f"\n{_HASH_LINE}{hash8}\n- 문서 종류: ", 1)
    return BriefBody(text, hash8, injected, checks, over, [r.id for r in moved])


# ── 파일·기록 ──

def _side(output_dir: Path) -> Path:
    return Path(output_dir) / SIDE


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def read_compile_log(output_dir: Path) -> list[dict]:
    return _read_jsonl(_side(output_dir) / COMPILE_LOG)


def read_receipts(output_dir: Path) -> list[dict]:
    return _read_jsonl(_side(output_dir) / RECEIPTS)


def brief_id_of(path: Path) -> str | None:
    """brief 파일 첫 줄의 brief_id."""
    first = Path(path).read_text(encoding="utf-8").split("\n", 1)[0]
    return first[len(BRIEF_ID_LINE):].strip() if first.startswith(BRIEF_ID_LINE) else None


def _file_name(stage: str, perspective: str | None, hash8: str) -> str:
    return f"{stage}{'.' + perspective if perspective else ''}.{hash8}.md"


def compile_brief(output_dir: Path, stage: str, *, kind: str | None = None, perspective: str | None = None,
                  config=None, layers: Sequence[tuple[str, Path | None]] | None = None,
                  status_ctx: StatusContext | None = None,
                  new_id: Callable[[], str] | None = None) -> BriefResult:
    """단계 brief를 `<output>/.techdoc/briefs/`에 쓰고 경로를 돌려준다. 같은 규칙 묶음이면 있는 파일 그대로."""
    output_dir = Path(output_dir)
    lays, kind = resolve_layers(output_dir, config=config, kind=kind, layers=layers)
    body = build_brief(stage, layers=lays, kind=kind, perspective=perspective, status_ctx=status_ctx)
    path = _side(output_dir) / BRIEFS_DIR / _file_name(stage, perspective, body.hash8)

    def log(bid: str) -> None:
        _append_jsonl(_side(output_dir) / COMPILE_LOG, {
            "time": _now(), "stage": stage, "perspective": perspective, "kind": kind, "hash": body.hash8,
            "brief_id": bid, "path": path.relative_to(output_dir).as_posix(),
            "injected": body.injected, "check_only": body.check_only, "over_budget": body.over_budget})

    existing = brief_id_of(path) if path.is_file() else None
    if existing:
        # 기록이 지워지거나 잘렸으면 다시 적는다 — 그 실행의 영수증이 영구히 「모르는 brief_id」가 되지 않게
        if not any(r.get("brief_id") == existing for r in read_compile_log(output_dir)):
            log(existing)
        return BriefResult(path, body.hash8, existing, body.injected, body.check_only, body.over_budget)
    brief_id = (new_id or (lambda: "".join(secrets.choice(_ID_ALPHABET) for _ in range(8))))()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{BRIEF_ID_LINE}{brief_id}\n{body.text}", encoding="utf-8", newline="\n")
    log(brief_id)
    return BriefResult(path, body.hash8, brief_id, body.injected, body.check_only, body.over_budget)


def record_receipt(output_dir: Path, *, target: str, stage: str, brief_id: str,
                   perspective: str | None = None) -> dict:
    """끝 보고의 brief_id를 영수증으로 남긴다. compile 기록에 없는 brief_id, 또는 기록의 단계와 영수증 단계가
    다르면 `UnknownBriefError`(CLI 종료 1)."""
    if stage not in STAGES:
        raise ValueError(f"모르는 단계: {stage!r} — {', '.join(STAGES)} 가운데 하나")
    entry = next((r for r in read_compile_log(output_dir) if r.get("brief_id") == brief_id), None)
    if entry is None:
        raise UnknownBriefError(f"brief_id {brief_id!r}가 compile 기록({SIDE}/{COMPILE_LOG})에 없다 — "
                                "작성자가 brief 파일을 읽지 않았거나 다른 실행의 값이다")
    if entry.get("stage") != stage:
        raise UnknownBriefError(f"brief_id {brief_id!r}는 단계 {entry.get('stage')!r}의 brief다 — 영수증 단계 "
                                f"{stage!r}와 다르다(다른 단계의 brief를 받았거나 --stage를 잘못 줌)")
    row = {"target": str(target), "stage": stage, "perspective": perspective, "brief_id": brief_id,
           "hash": entry.get("hash"), "time": _now()}
    _append_jsonl(_side(output_dir) / RECEIPTS, row)
    return row


def load_brief_inputs(output_dir: Path) -> BriefInputs | None:
    """compile 기록·영수증이 하나도 없으면 None(옛 프로젝트 — PLG-brief 대상 없음)."""
    side = _side(output_dir)
    if not (side / COMPILE_LOG).is_file() and not (side / RECEIPTS).is_file():
        return None
    return BriefInputs(Path(output_dir), read_compile_log(output_dir), read_receipts(output_dir))
