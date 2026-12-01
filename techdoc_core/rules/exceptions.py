"""예외 기록·오탐 판정·정정 대장 읽기 (v1.12-k4, 설계 B.4·E 곁 파일 꼴).

벗어남 세 갈래(B.4) 중 둘을 읽는다 — 범위 밖(`allowed_when`)은 규칙 기록 안에 있다.
- **예외 기록**(deviation) `<층 폴더>/exceptions.yaml`(프로젝트 몫은 `<project>/.techdoc/`): M1만.
  사용자 승인(`approved_by: 사용자` + 사용자 전용 명령이 쓴 `approval_token`)과 만료(`expires`)가 있어야
  「적용」이다. 대상이 M0이면 로더 오류. 만료가 지나면 원 집행으로 판정한다.
- **오탐 판정**(dismissal) `<output>/.techdoc/qc_dismissals.jsonl`: 모든 등급(M0 포함). 그 위치·해시 한정이라
  기한이 없다. M0이면 사용자 승인이 있어야 받는다.
- **정정 대장** `<output>/.techdoc/corrections.jsonl`: 검토·보완 단계가 고친 근거·값의 기록.

여기서는 **읽기만** 한다. 제안 파일·승인 명령(`/techdoc-exception-approve`)·원장 쓰기는 k12.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from techdoc_core.rules.schema import RuleSchemaError, is_version, parse_version

EXCEPTIONS_FILE = "exceptions.yaml"
SIDE_DIR = ".techdoc"
DISMISSALS_FILE = "qc_dismissals.jsonl"
CORRECTIONS_FILE = "corrections.jsonl"
APPROVER = "사용자"
DOC_FINAL = "문서 확정"
CORRECTION_REASONS = ("원문 불일치", "출처 부적격", "중복", "범위 밖")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class RuleLoadError(RuleSchemaError):
    """규칙·곁 파일을 읽다 난 오류 — 파일 꼴·층 겹침·M0 덮기·M0 예외."""


class ExceptionScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cards: list[str] = Field(default_factory=list)
    sections: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    selector: str = ""
    sentence_hash: str = ""

    @model_validator(mode="after")
    def _some(self) -> ExceptionScope:
        if not (self.cards or self.sections or self.files or self.sentence_hash):
            raise RuleSchemaError("예외 scope에는 카드·절·파일 패턴·문장 해시 중 하나 이상이 있어야 함")
        return self


class DeviationRecord(BaseModel):
    """예외 기록 한 건(B.4 꼴). 승인·토큰·만료는 비어도 읽되 「무효」로 판정한다(L21)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., pattern=r"^DV-\d{8}-\d{3}$")
    rule: str
    scope: ExceptionScope
    reason: str = Field(..., min_length=1)
    approved_by: str = ""
    approved_at: str = ""
    approval_token: str = ""
    expires: str = ""
    ledger: list[str] = Field(default_factory=list)


@dataclass
class ExceptionEntry:
    record: DeviationRecord
    state: Literal["적용", "만료", "무효"]
    problems: list[str] = field(default_factory=list)


class DismissalWhere(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deliverable: str = ""
    card: str = ""
    page: str = ""
    slide: str = ""
    hash: str = Field(..., min_length=1)


class Dismissal(BaseModel):
    """오탐 판정 한 건 — 검사기 지적이 그 규칙의 위반이 아니라는 판정. 예외 기록이 아니다."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    gate: str = Field(..., min_length=1)
    rule: str = "none"
    where: DismissalWhere
    reason: str = Field(..., min_length=1)
    judged_by: str = Field(..., min_length=1)
    approved_by: str = ""
    date: str
    ledger: list[str] = Field(default_factory=list)


class Correction(BaseModel):
    """정정 대장 한 건 — `{ref|value, card, reason, basis, decided_by, stage, date}`."""

    model_config = ConfigDict(extra="forbid")

    ref: str = ""
    value: str = ""
    card: str = ""
    reason: Literal["원문 불일치", "출처 부적격", "중복", "범위 밖"]
    basis: str = Field(..., min_length=1)
    decided_by: str = Field(..., min_length=1)
    stage: str = Field(..., min_length=1)
    date: str

    @model_validator(mode="after")
    def _target(self) -> Correction:
        if not (self.ref or self.value):
            raise RuleSchemaError("정정 대장 항목에는 ref 또는 value가 있어야 함")
        return self


@dataclass
class SideRecords:
    exceptions: list[ExceptionEntry] = field(default_factory=list)
    dismissals: list[Dismissal] = field(default_factory=list)
    corrections: list[Correction] = field(default_factory=list)

    def active_exceptions(self, rule_id: str) -> list[DeviationRecord]:
        return [e.record for e in self.exceptions if e.state == "적용" and e.record.rule == rule_id]

    def find_exception(self, exc_id: str) -> ExceptionEntry | None:
        return next((e for e in self.exceptions if e.record.id == exc_id), None)


def _expired(expires: str, *, version: str, today: date, doc_final: bool) -> bool | None:
    """만료됐나 — 판(현재 판 ≥ 만료 판)·날짜(오늘 > 날짜)·「문서 확정」. 꼴이 아니면 None."""
    if is_version(expires):
        return parse_version(version) >= parse_version(expires)
    if _DATE.match(expires):
        return today > date.fromisoformat(expires)
    if expires == DOC_FINAL:
        return doc_final
    return None


def judge_exception(rec: DeviationRecord, levels: Mapping[str, str], *, version: str,
                    today: date, doc_final: bool = False) -> ExceptionEntry:
    """예외 한 건의 상태 — 적용·만료·무효. 대상이 M0이면 RuleLoadError(B.4)."""
    level = levels.get(rec.rule)
    if level == "M0":
        raise RuleLoadError(f"{rec.id}: 대상 규칙 {rec.rule}은 M0 — 예외로 벗어날 수 없다(헌장 개정만)")
    problems: list[str] = []
    if level is None:
        problems.append(f"대상 규칙 {rec.rule}의 등급을 모름(옛 꼴이거나 없는 규칙) — 예외는 M1만")
    elif level != "M1":
        problems.append(f"대상 규칙 {rec.rule}은 {level} — 예외 기록은 M1만(S는 층 덮기 override + why)")
    if rec.approved_by != APPROVER:
        problems.append(f"승인자가 {APPROVER}가 아님({rec.approved_by or '빈칸'}) — 거부")
    if not rec.approval_token.strip():
        problems.append("승인 토큰 없음 — 사용자 전용 명령으로 승인해야 적용")
    if not rec.expires.strip():
        problems.append("만료(expires) 없음 — 판·날짜·「문서 확정」 중 하나")
    if problems:
        return ExceptionEntry(rec, "무효", problems)
    gone = _expired(rec.expires.strip(), version=version, today=today, doc_final=doc_final)
    if gone is None:
        return ExceptionEntry(rec, "무효", [f"만료 꼴이 아님: {rec.expires!r}"])
    if gone:
        return ExceptionEntry(rec, "만료", [f"만료({rec.expires}) — 원 집행으로 판정, 원장 재개"])
    return ExceptionEntry(rec, "적용")


def read_exceptions(path: Path, levels: Mapping[str, str], *, version: str, today: date,
                    doc_final: bool = False) -> tuple[list[ExceptionEntry], list[str]]:
    """`exceptions.yaml`(목록) → (항목, 경고). 파일이 없으면 빈 목록. 꼴 오류는 RuleLoadError."""
    path = Path(path)
    if not path.is_file():
        return [], []
    try:
        rows = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except yaml.YAMLError as e:
        raise RuleLoadError(f"{path}: YAML 오류 — {e}") from e
    if not isinstance(rows, list):
        raise RuleLoadError(f"{path}: 최상위는 목록이어야 함")
    out: list[ExceptionEntry] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        try:
            rec = DeviationRecord(**(row if isinstance(row, dict) else {}))
        except (ValidationError, TypeError) as e:
            raise RuleLoadError(f"{path}[{i}]: 예외 기록 꼴 — {e}") from e
        if rec.id in seen:
            raise RuleLoadError(f"{path}: 예외 id 중복 {rec.id}")
        seen.add(rec.id)
        try:
            entry = judge_exception(rec, levels, version=version, today=today, doc_final=doc_final)
        except RuleLoadError as e:
            raise RuleLoadError(f"{path}: {e}") from e
        out.append(entry)
        warnings += [f"{path.name} {rec.id}: {p}" for p in entry.problems]
    return out, warnings


def _read_jsonl(path: Path) -> list[tuple[int, dict]]:
    rows: list[tuple[int, dict]] = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            raise RuleLoadError(f"{path}:{n}: JSON 오류 — {e}") from e
        if not isinstance(obj, dict):
            raise RuleLoadError(f"{path}:{n}: 줄마다 표(dict)여야 함")
        rows.append((n, obj))
    return rows


def read_dismissals(path: Path, levels: Mapping[str, str]) -> tuple[list[Dismissal], list[str]]:
    """`qc_dismissals.jsonl` → (받은 판정, 경고). M0 대상인데 사용자 승인이 없으면 받지 않고 경고."""
    path = Path(path)
    if not path.is_file():
        return [], []
    out: list[Dismissal] = []
    warnings: list[str] = []
    for n, obj in _read_jsonl(path):
        try:
            d = Dismissal(**obj)
        except ValidationError as e:
            raise RuleLoadError(f"{path}:{n}: 오탐 판정 꼴 — {e}") from e
        if levels.get(d.rule) == "M0" and d.approved_by != APPROVER:
            warnings.append(f"{path.name} {d.id}: M0 규칙 {d.rule}의 오탐 판정은 {APPROVER} 승인이 있어야 함"
                            " — 받지 않음")
            continue
        out.append(d)
    return out, warnings


def read_corrections(path: Path) -> list[Correction]:
    path = Path(path)
    if not path.is_file():
        return []
    out: list[Correction] = []
    for n, obj in _read_jsonl(path):
        try:
            out.append(Correction(**obj))
        except ValidationError as e:
            raise RuleLoadError(f"{path}:{n}: 정정 대장(corrections) 꼴 — {e}") from e
    return out
