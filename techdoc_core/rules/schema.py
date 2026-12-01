"""규칙 기록 꼴 `techdoc-rule/2`·id 접두 레지스트리·판 번호 (v1.12-k4, 설계 B.1·B.5·D.4·E).

- 등급(`level`)과 집행 수준(검사기 동작)은 다른 축이다(B.1). 집행 상태는 칸이 아니라 계산값이다
  (`techdoc_core.rules.status`) — `enforcement.status`를 적어도 믿지 않는다(B.3·F.2).
- `polarity`는 칸이 아니라 statement 종결에서 계산한다(E절 표). 적었으면 종결과 같아야 한다.
- 등급별 필수 칸은 E절 표를 따른다. 문구 길이·힘 낱말 같은 문체 검사는 lint(k8)의 몫이다.

이 모듈은 `techdoc_core.bundles`를 불러오지 않는다(`bundles.schema`가 접두 레지스트리를 쓴다).
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RULE_SCHEMA = "techdoc-rule/2"

Grade = Literal["M0", "M1", "S", "MAY", "I"]
Polarity = Literal["must", "must_not", "may"]
Action = Literal["막음", "구조", "경고", "시범", "기록만"]
MeansKind = Literal["inject", "template", "fixer", "gate", "measure", "review", "procedure"]
RuleLayer = Literal["core", "kind", "domain", "series", "project"]
Core = Literal["품질", "일관성", "쉬운 말"]
Lifecycle = Literal["proposed", "trial", "active", "deprecated", "retired"]

# 집행 동작의 세기 — 덮기 표(D.4)의 「올리기·내리기」 판정에 쓴다. 구조(틀이 위반 자리를 없앰)는 막음과 같다
ACTION_RANK = {"막음": 3, "구조": 3, "경고": 2, "시범": 1, "기록만": 0}
# 등급별 예외 갈래(E절 `exceptions.deviation`) — M0 forbidden · M1 record · S·MAY free
DEVIATION_BY_LEVEL = {"M0": "forbidden", "M1": "record", "S": "free", "MAY": "free"}
# 디자인 영역(F 시각 자료·G 디자인·조판·J 접근성) 규칙은 글 예 대신 견본 캡처를 쓸 수 있다(W8, des-14)
DESIGN_AREAS = frozenset({"F", "G", "J"})
TOKEN_CLASSES = ("readability", "identity", "kind_layout")
TOKEN_DIRECTIONS = ("higher_is_stricter", "lower_is_stricter", "n/a")


class RuleSchemaError(ValueError):
    """규칙 기록 꼴·id 접두·판 번호 오류."""


# ── id 접두 레지스트리(E절 끝) ──
# 기존 id(P-·Q1~Q9-·W-·DP-·P0-)는 그대로 받고, 헌장(K-·PR-·G-)·영역(QA~QJ-)·층 머리글자(D.4 ①
# 문서 종류 T- · 분야 D- · 시리즈 S- · 프로젝트 X-)를 더한다. 층 머리글자 뒤에는 이름 한 토막이 올 수 있다
# (예 `T-methodology-001`).
LEGACY_RULE_ID_PATTERN = r"^(P|W|Q[1-9])-\d{3}[a-z]?$"  # 옛 꼴 rules.yaml(RuleSpec)이 받는 꼴
_LAYER_TAIL = r"-(?:[a-z][a-z0-9_]*-)?\d{3}"
ID_PREFIXES: dict[str, str] = {
    "charter": r"(?:K|PR|G)-\d{2}",
    "legacy": r"(?:P|W|Q[1-9])-\d{3}[a-z]?",
    "area": r"Q[A-J]-\d{3}",
    "deck": r"DP-\d{2}",
    "p0": r"P0-[KDSP]?\d{2,}",
    "kind": "T" + _LAYER_TAIL,
    "domain": "D" + _LAYER_TAIL,
    "series": "S" + _LAYER_TAIL,
    "project": "X" + _LAYER_TAIL,
}
_ID_RES = {name: re.compile(pat) for name, pat in ID_PREFIXES.items()}
# 아래 층이 새로 만드는 규칙의 id 갈래(D.4 ①)
LAYER_ID_FAMILY = {"kind": "kind", "domain": "domain", "series": "series", "project": "project"}


def id_family(rule_id: str) -> str | None:
    """규칙 id → 레지스트리 갈래 이름. 어느 갈래에도 맞지 않으면 None."""
    for name, rx in _ID_RES.items():
        if rx.fullmatch(rule_id or ""):
            return name
    return None


def check_rule_id(rule_id: str) -> str:
    """레지스트리에 있는 접두면 갈래 이름, 아니면 RuleSchemaError."""
    fam = id_family(rule_id)
    if fam is None:
        raise RuleSchemaError(f"모르는 id 접두: {rule_id!r} — 받는 꼴: {', '.join(ID_PREFIXES.values())}")
    return fam


# ── 판 번호 ──
_VER = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")


def is_version(value: str) -> bool:
    return bool(_VER.match(str(value or "").strip()))


def parse_version(value: str) -> tuple[int, int, int]:
    m = _VER.match(str(value or "").strip())
    if m is None:
        raise RuleSchemaError(f"판 번호 꼴이 아님: {value!r} (예: 1.13.0)")
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def next_releases(version: str) -> set[tuple[int, int, int]]:
    """한 판 뒤로 칠 수 있는 판 — 다음 부 판(1.12 → 1.13.0)과 다음 주 판(→ 2.0.0)."""
    major, minor, _ = parse_version(version)
    return {(major, minor + 1, 0), (major + 1, 0, 0)}


# ── 기록 꼴 ──

class Means(BaseModel):
    """`achieve[]`·`check[]`의 한 수단(D.2). 수단마다 쓰는 칸이 달라 모르는 칸도 받는다."""

    model_config = ConfigDict(extra="allow")

    means: MeansKind
    ref: str = ""
    action: Action | None = None
    when: str | None = None
    stage: str | None = None
    kind: Literal["checklist", "rubric"] | None = None   # review 하위 꼴
    blocking: bool = False                               # review — 배포 문에서 판정을 요구하나
    reviewer_kind: Literal["agent", "human"] | None = None
    inputs: list[str] = Field(default_factory=list)
    threshold: str | None = None                         # rubric 문턱 토큰
    auto: bool = False                                   # fixer — 자동 수정(강)·제안(중)


class Examples(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad: list[str] = Field(default_factory=list)
    good: list[str] = Field(default_factory=list)
    capture: list[str] = Field(default_factory=list)


class Scope(BaseModel):
    """적용 범위. 목록이 비면 「모두」다(좁히기 판정도 이 뜻으로 한다)."""

    model_config = ConfigDict(extra="forbid")

    deliverables: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    stages: list[str] = Field(default_factory=list)
    layer: RuleLayer
    kinds: list[str] = Field(default_factory=list)


class Deviation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deviation: Literal["forbidden", "record", "free"]
    allowed_when: str = ""


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: str = Field(..., min_length=1)
    due: str

    @field_validator("due")
    @classmethod
    def _due_is_version(cls, v: str) -> str:
        parse_version(v)
        return v


class Decided(BaseModel):
    """사용자가 집행 수준만 정한 결정(B.3 「결정된 경고」) — 등급은 그대로."""

    model_config = ConfigDict(extra="forbid")

    action: Action
    by: Literal["사용자"]
    ref: str = Field(..., min_length=1)
    report: str = ""


class Enforcement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: Plan | None = None
    decided: Decided | None = None
    # 선언한 상태 — 읽기만 하고 믿지 않는다(로더가 경고). 상태는 status.compute_status가 계산
    status: str | None = None


class Effective(BaseModel):
    model_config = ConfigDict(extra="forbid")

    since: str
    grace_until: str | None = None

    @model_validator(mode="after")
    def _grace(self) -> Effective:
        since = parse_version(self.since)
        if self.grace_until is not None:
            grace = parse_version(self.grace_until)
            if grace <= since:
                raise RuleSchemaError(f"effective.grace_until({self.grace_until})는 since({self.since}) 뒤여야 함")
            if grace not in next_releases(self.since):
                raise RuleSchemaError(
                    f"유예는 한 판을 넘지 않는다(B.5): since {self.since} → grace_until {self.grace_until}")
        return self


class PromoteWhen(BaseModel):
    model_config = ConfigDict(extra="allow")

    sample_n: int | None = None
    precision_min: str | float | None = None
    recall_cases: str | None = None


class LifecycleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Lifecycle
    since: str
    replaced_by: str | None = None
    promote_when: PromoteWhen | None = None


class History(BaseModel):
    model_config = ConfigDict(extra="allow")

    date: str
    change: str
    origin: list[str] = Field(default_factory=list)
    decided_by: str
    method: str = ""


class Rel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supersedes: list[str] = Field(default_factory=list)
    refines: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    same_as: list[str] = Field(default_factory=list)


class RuleRecord(BaseModel):
    """`techdoc-rule/2` 한 규칙. 필수 칸은 E절 표(등급에 따라 다름)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    alias: list[str] = Field(default_factory=list)
    title: str = Field(..., min_length=1)
    level: Grade
    statement: str = Field(..., min_length=1)
    polarity: Polarity | None = None          # 선언 — 있으면 종결에서 계산한 값과 같아야 함
    rationale: str = ""
    examples: Examples | None = None
    scope: Scope
    core: list[Core] = Field(..., min_length=1)
    threshold: dict = Field(default_factory=dict)
    exceptions: Deviation | None = None
    risk: dict | None = None
    achieve: list[Means] = Field(default_factory=list)
    check: list[Means] = Field(default_factory=list)
    enforcement: Enforcement = Field(default_factory=Enforcement)
    effective: Effective
    lifecycle: LifecycleSpec
    baseline: dict | None = None              # 계산값(F.5, k14) — 읽기만
    review_by: dict | None = None
    history: list[History] = Field(..., min_length=1)
    rel: Rel = Field(default_factory=Rel)
    tests: list[str] = Field(default_factory=list)
    owner: str | None = None
    on_violation: str | None = None
    evidence: str | None = None
    legacy_area: str | None = None            # 시리즈 Q1~Q9 대응(D.1)
    # 출력·디자인 규칙 판정(v1.12-a1, E18 7·8) — 가독성 값·품질(readability) 또는 렌더·검증 기능(function).
    # 판정 근거 한 줄은 rationale에 둔다(옛 공개판 `basis`, k5 이전)
    design_class: Literal["readability", "function"] | None = None
    applies: str | None = None                # `none` — 범위 밖 행(D.1 컬렉션)
    # 아래 층 덮기(D.4) — 층 로더만 쓴다
    override: bool = False
    why: str = ""
    exception: str | None = None              # M1 낮춤의 근거 예외 기록 id(DV-…)

    @model_validator(mode="after")
    def _check(self) -> RuleRecord:
        check_rule_id(self.id)
        for a in self.alias:
            check_rule_id(a)
        lv = self.level
        if lv == "I" and (self.check or self.achieve or (self.examples and self.examples.bad)):
            raise RuleSchemaError(f"{self.id}: 등급 I(참고)는 check·achieve·examples.bad를 두지 않는다")
        if self.polarity is not None and self.polarity != computed_polarity(self):
            raise RuleSchemaError(f"{self.id}: polarity {self.polarity}가 statement 종결"
                                  f"({computed_polarity(self)})과 다르다 — 종결이 정한다")
        if lv in ("M0", "M1", "S") and not self.rationale.strip():
            raise RuleSchemaError(f"{self.id}: {lv}는 rationale 필요")
        if lv in DEVIATION_BY_LEVEL and self.exceptions is not None \
                and self.exceptions.deviation != DEVIATION_BY_LEVEL[lv]:
            raise RuleSchemaError(f"{self.id}: {lv}의 exceptions.deviation은 "
                                  f"{DEVIATION_BY_LEVEL[lv]} — {self.exceptions.deviation}")
        if lv in ("M0", "M1"):
            self._check_strict()
        pw = self.lifecycle.promote_when
        if pw is not None and self.lifecycle.status != "trial":
            raise RuleSchemaError(f"{self.id}: lifecycle.promote_when은 trial에만 둔다")
        return self

    def _check_strict(self) -> None:
        lv, rid = self.level, self.id
        missing = [k for k in ("exceptions", "review_by") if getattr(self, k) is None]
        if not self.tests:
            missing.append("tests")
        if missing:
            raise RuleSchemaError(f"{rid}: {lv}는 {'·'.join(missing)} 필요")
        ex = self.examples
        design = bool(DESIGN_AREAS & set(self.scope.areas))
        if ex is None or not ((ex.bad and ex.good) or (design and ex.capture)):
            raise RuleSchemaError(f"{rid}: {lv}는 examples.bad·good 각 1개 이상"
                                  "(디자인 영역 F·G·J는 capture로 갈음 가능)")
        if not (self.achieve and self.check) and self.enforcement.plan is None:
            raise RuleSchemaError(f"{rid}: {lv}는 achieve·check 각 1개 이상 또는 enforcement.plan {{task, due}}")


def computed_polarity(rec: RuleRecord) -> str:
    """statement 종결로 정하는 극성 — MAY는 may, 「~하지 않는다」 종결은 must_not, 나머지 must."""
    if rec.level == "MAY":
        return "may"
    end = rec.statement.strip().rstrip(".。").rstrip()
    return "must_not" if end.endswith("않는다") else "must"


class TokenMeta(BaseModel):
    """토큰 정의의 규칙 쪽 메타(E절 끝, des-02) — 이름·class·direction·rule만 읽는다."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str = Field(..., min_length=1)
    cls: Literal["readability", "identity", "kind_layout"] = Field(..., alias="class")
    direction: Literal["higher_is_stricter", "lower_is_stricter", "n/a"] | None = None
    rule: str | None = None

    @field_validator("rule")
    @classmethod
    def _rule_id(cls, v: str | None) -> str | None:
        if v is not None:
            check_rule_id(v)
        return v
