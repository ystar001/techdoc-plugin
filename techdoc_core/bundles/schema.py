"""묶음 명세 스키마 — 규칙(RuleSpec)·게이트(GateSpec) (v1.11 — F85·F104).

RuleSpec은 시리즈 규칙 대장(rules.yaml)의 필드를 그대로 받는다(필수 7개 검증, 나머지 허용).
GateSpec의 판정 수준(level)과 판정(verdict, 엔진이 계산)은 서로 다른 축이다(설계 D17).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from techdoc_core.rules.schema import LEGACY_RULE_ID_PATTERN

Level = Literal["막음", "경고", "기록만", "시범", "구조"]
Layer = Literal["본체", "문서종류", "분야", "시리즈", "프로젝트"]
Core = Literal["품질", "일관성", "쉬운 말"]
Scope = Literal["문서 안", "문서 사이", "산출물"]
Input = Literal["cards", "tree", "references", "reference_md", "output", "plan", "ir"]


class RuleSpec(BaseModel):
    model_config = ConfigDict(extra="allow")

    # 옛 꼴 id — 접두 레지스트리(`techdoc_core.rules.schema.ID_PREFIXES`)의 「legacy」 갈래와 같은 꼴.
    # 새 접두(K-·PR-·G-·QA~QJ-·층 머리글자)는 새 꼴 규칙 기록(techdoc-rule/2)에서만 받는다(v1.12-k4)
    id: str = Field(..., pattern=LEGACY_RULE_ID_PATTERN)
    title: str
    rule: str
    core: list[Core]
    area: str
    layer: Layer
    # 시리즈 편별 적용 상태 — 본체 규칙 기록(v1.12-k5)에서는 걷어 비공개 provenance로 옮겼다(빈 값)
    status: str = ""
    enforce: list[dict] = Field(default_factory=list)
    rel: dict = Field(default_factory=dict)


class GateSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    rules: list[str] = Field(default_factory=list)
    # 아래 층(문서 종류·분야·시리즈) 규칙 id — 공개 본체 규칙 정본(bundles/core/rules/<영역>.yaml)에 없고
    # private 묶음에 있다. `rules:`에는 공개 본체 규칙만 둔다 (v1.11-c, E15)
    lower_rules: list[str] = Field(default_factory=list)
    layer: Layer
    core: list[Core] = Field(default_factory=list)
    level: Level
    scope: Scope = "문서 안"
    inputs: list[Input]
    expects: dict[str, str] = Field(default_factory=dict)
    promotion: dict | None = None
    override: bool = False
    # 원본이 hit()를 거치지 않아 면제가 먹지 않던 게이트(V6·V7·V8·V12 일부·V13·V59)는 false
    exemptable: bool = True
    # 적용 문서 종류 — 비면 모든 종류. 밖의 종류면 엔진이 skip(「문서 종류 밖」)으로 둔다
    kinds: list[str] = Field(default_factory=list)
    # 재는 것의 성질 — size: 분량(길이·글자 수 상하한) 게이트. `qc --recurring`이 P0 승격 후보에서
    # 따로 묶는다(분량을 맞추라는 P0은 P0-02·E18과 부딪힌다, v1.12-f2-3)
    measure: Literal["size"] | None = None
