"""기획서 기계 형식 `techdoc-plan/1` (v1.12-p1, 결정 E24, 설계 노트 2.5절).

정본은 사람이 고치는 `plan/기획서.md`이고, 이 모델은 그것을 결정적 파서(`parse.py`)로 읽은 결과다.
파서는 너그럽게 읽는다 — 칸이 비었거나 값이 목록 밖이어도 모델은 만들어지고, 「찼는가·맞는가」는
완전성 검사(qc V101~V103)가 판정한다. 그래서 사용자가 채우는 열거 값(수준·형식·시각 종류·실현 가능 등)은
`str`로 두고 허용 값은 아래 상수로만 알린다. 숫자를 읽지 못한 칸은 낙관적 기본값(0) 대신 `None`으로 둔다
(「반드시 미해결」을 0으로 잘못 읽어 승인이 열리지 않게).

카드·KeyRef·writer_state 스키마(`SCHEMA_VERSION 0.2.0`)와 `draft_outline.json` 형식은 건드리지 않는다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PLAN_SCHEMA = "techdoc-plan/1"
KINDS = ("book", "deck", "book+deck")
LEVELS = ("expert", "general", "summary")
MEDIA = ("webbook", "pdf", "web_deck", "pptx")
DECK_MEDIA = ("web_deck", "pptx")
DISTRIBUTIONS = ("original", "release")
VISUAL_KINDS = ("table", "chart", "diagram", "figure", "photo", "none")
FEASIBLE = ("yes", "partial", "no")
STYLE_FORMS = ("서술형", "개조식")

Kind = Literal["book", "deck", "book+deck"]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Purpose(_M):
    goal: str = ""
    reader_can: list[str] = Field(default_factory=list)


class Reader(_M):
    who: str = ""
    prior: str = ""
    level: str = ""


class Format(_M):
    media: str = ""
    levels: list[str] = Field(default_factory=list)
    distribution: list[str] = Field(default_factory=list)


class Message(_M):
    id: str
    text: str = ""


class ScopeOut(_M):
    item: str = ""
    why: str = ""


class Scope(_M):
    in_: list[str] = Field(default_factory=list, alias="in")
    out: list[ScopeOut] = Field(default_factory=list)


class Evidence(_M):
    need: str = ""
    question_ids: list[str] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)


class Visual(_M):
    id: str = ""
    kind: str = ""
    shows: str = ""
    reader_understands: str = ""
    data_from: str = ""
    none_why: str | None = None


class Chapter(_M):
    id: str = ""
    title: str = ""
    message_ids: list[str] = Field(default_factory=list)
    claim: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    visuals: list[Visual] = Field(default_factory=list)


class Manuscript(_M):
    """덱 단독 기획의 「원고 진단」(노트 2.3) — 6절 「장 구성」 자리에 온다."""

    source: str = ""
    facts: list[str] = Field(default_factory=list)


class Question(_M):
    id: str = ""
    q: str = ""
    chapter_ids: list[str] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)


class Prelim(_M):
    question_id: str = ""
    feasible: str = ""
    note: str = ""


class Research(_M):
    questions: list[Question] = Field(default_factory=list)
    prelim: list[Prelim] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class Term(_M):
    term: str = ""
    meaning: str = ""
    rejected: list[str] = Field(default_factory=list)


class Style(_M):
    form: str = ""
    plain_korean_ack: bool = False
    terms: list[Term] = Field(default_factory=list)


class Design(_M):
    cover_concept: str = ""
    tone: str = ""
    theme: str = ""
    density: str = ""
    figure_style: str = ""


class Quality(_M):
    p0_ack: bool = False
    gate_level: str = ""
    done_when: list[str] = Field(default_factory=list)


class Risk(_M):
    risk: str = ""
    response: str = ""


class OpenQuestion(_M):
    q: str = ""
    answer: str | None = None


class DeckAudience(_M):
    who: str = ""
    prior: str = ""
    after: str = ""


class FlowItem(_M):
    headline: str = ""
    message_id: str = ""
    chapter_id: str = ""


class Deck(_M):
    audience: DeckAudience = Field(default_factory=DeckAudience)
    minutes: int | None = None
    slide_budget_hint: str = ""
    structure: list[str] = Field(default_factory=list)
    flow: list[FlowItem] = Field(default_factory=list)
    assets_policy: str = ""
    summary_deck: bool = False


class Edition(_M):
    reader: str = ""
    gain: str = ""
    depth: str = ""
    message_ids: list[str] = Field(default_factory=list)
    back_link: str = ""


class Review(_M):
    perspective: str = ""
    verdict: str = ""
    must_open: int | None = None


class HistoryEntry(_M):
    rev: int | None = None
    date: str = ""
    change: str = ""
    why: str = ""


class ParseNote(_M):
    """파서가 읽지 못하고 넘긴 것 한 건 — 완전성 검사·명령이 사람에게 보여 줄 수 있게 남긴다.

    code: unknown_section · unknown_label · unknown_table · unknown_column · unread(읽지 않은 줄) ·
    malformed_row(칸 수가 머리와 달라 값을 읽지 않은 표 행) · bad_value · empty_value · duplicate ·
    order · alt_title · header
    """

    line: int | None = None
    section: str = ""
    code: str = "unread"
    message: str = ""


class PlanDoc(_M):
    """`plan/plan.json` — 기획서.md의 결정적 파생. `source_sha256` = `plan_sha256(기획서.md)`."""

    schema_: Literal["techdoc-plan/1"] = Field(PLAN_SCHEMA, alias="schema")
    revision: int = 0
    title: str = ""
    kind: Kind = "book"
    purpose: Purpose = Field(default_factory=Purpose)
    readers: list[Reader] = Field(default_factory=list)
    formats: list[Format] = Field(default_factory=list)
    messages: list[Message] = Field(default_factory=list)
    scope: Scope = Field(default_factory=Scope)
    chapters: list[Chapter] = Field(default_factory=list)
    manuscript: Manuscript | None = None
    research: Research = Field(default_factory=Research)
    style: Style = Field(default_factory=Style)
    design: Design = Field(default_factory=Design)
    quality: Quality = Field(default_factory=Quality)
    risks: list[Risk] = Field(default_factory=list)
    questions: list[OpenQuestion] = Field(default_factory=list)
    deck: Deck | None = None
    editions: dict[str, Edition] | None = None
    reviews: list[Review] = Field(default_factory=list)
    history: list[HistoryEntry] = Field(default_factory=list)
    source_sha256: str = ""
    # 파서 알림(문서 순서) — 같은 기획서면 같은 목록이라 plan.json 결정성을 해치지 않는다
    parse_warnings: list[ParseNote] = Field(default_factory=list)

    def deck_formats(self) -> list[str]:
        """3절에 있는 덱 형식(web_deck·pptx) — 덱 절이 필수인지(V103) 판정용."""
        return [f.media for f in self.formats if f.media in DECK_MEDIA]

    def levels(self) -> list[str]:
        """2절 독자 수준(나온 순서, 중복 없음)."""
        seen: list[str] = []
        for r in self.readers:
            if r.level and r.level not in seen:
                seen.append(r.level)
        return seen
