"""덱 설계 파일·프로젝트 설정·원본 꼴 테마 (v1.12-h1, 결정 E23-1).

설계 파일 형식은 발표 생성기의 「검토 덱 설계 파일(YAML) 작성 규칙 v2」 그대로다::

    defaults: {chap: 제3장 …}        # 모든 장에 겹칠 공통 필드(장에서 덮어쓸 수 있음)
    options: {word_wrap: true}       # 파일 단위 선택
    slides:
      - {id: 3-01, type: DIV, "no": 3, name: …, sections: [[제1절, …], …]}
      - {id: 3-02, type: T10, crumb: …, headline: …, source: …, messages: […], sections: […]}

- 유형 14종(`SLIDE_TYPES`): 구조 장 COVER·TOC·DIV + 본문 장 T1~T11. 유형별 필드는 `TYPE_FIELDS`, 용량 상한은
  `LIMITS`(원본 3절 표). 상한을 넘으면 **경고**(`DeckLimitWarning`) — 장을 나누라는 뜻이고, 자르거나 글자를
  줄이지 않는다.
- 알 수 없는 필드는 **경고**(`DeckSpecWarning`)하고 IR에 싣지 않는다(원본처럼 조용히 무시하지 않음).
  필수 필드가 없거나 모양이 틀리면 `DeckSpecError`.
- 선택 필드 `plan_msg`(기획서 메시지 id `M1` 꼴) — qc V104가 기획서 덱 흐름과 슬라이드를 맞춘다(p7).

원본 꼴 테마 파일(`name·font·colors·cover·timeline_shades`)은 플러그인에 넣지 않는다 — 사용자가
`--theme-file <경로>`로 넘기면 `load_legacy_theme`이 덱 토큰을 덮는다(원본 색 이름 → 의미 이름).

LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from techdoc_core.design.tokens import (
    _REF,
    DECK_CORE_FILE,
    THEME_ALIASES,
    Token,
    Tokens,
    _read_layer,
    core_tokens_path,
    load_tokens,
)

__all__ = [
    "BODY_TYPES", "CARD_SEQ", "CHART_SERIES", "COMMON_FIELDS", "EMPHASIS_SLOTS", "HOT_MEANINGS",
    "LEGACY_COLOR_MAP", "LEGACY_COVER_MAP", "LIMITS", "MEANING_IDS", "MEANING_LABELS", "SLIDE_TYPES",
    "STRUCTURE_TYPES", "TONES", "TONE_SEQ", "TYPE_FIELDS", "VISUAL_KINDS", "DeckConfig", "DeckLimitWarning",
    "DeckSpecError", "DeckSpecWarning", "SlideSpec", "apply_meaning_colors", "check_limits", "legacy_palette",
    "load_deck_config", "load_legacy_theme", "load_spec", "load_specs", "tone_class", "tone_css", "tone_fill",
    "tone_meaning", "tone_seqs", "tone_tokens",
]


class DeckSpecError(ValueError):
    """설계 파일·설정을 읽을 수 없음(필수 필드 없음·모양 틀림·모르는 유형)."""


class DeckSpecWarning(UserWarning):
    """알 수 없는 필드(설계 파일·설정·원본 꼴 테마) — 싣지 않고 알린다."""


class DeckLimitWarning(UserWarning):
    """용량 상한 넘음 — 장을 나누라는 경고. 내용을 자르지 않는다."""


# ── 유형·필드·상한 (원본 규칙 v2 3절·4절) ──

STRUCTURE_TYPES = ("COVER", "TOC", "DIV")
BODY_TYPES = tuple(f"T{i}" for i in range(1, 12))
SLIDE_TYPES = STRUCTURE_TYPES + BODY_TYPES

# 모든 장 공통 — id(콘티 번호)·type·crumb(절 경로)·item(항 제목)·headline·source·takeaway(시사점 띠)·
# badge(「비용 보류」)·notes(발표자 노트)·hidden(숨김 장)·chap(장 알약)·refs(대표 참조 줄)·mark(쪽 표식)·
# plan_msg(기획서 메시지 id)·word_wrap(파일 options에서 온 어절 줄바꿈)·emphasis(강조 한 곳의 자리와 뜻, V-58)
COMMON_FIELDS = frozenset({"id", "type", "crumb", "item", "headline", "source", "takeaway", "badge",
                           "notes", "hidden", "chap", "refs", "mark", "plan_msg", "word_wrap", "emphasis"})

TYPE_FIELDS: dict[str, set[str]] = {
    "COVER": {"kicker", "title1", "title2", "subtitle", "stats", "image", "logo", "colophon"},
    "TOC": {"items"},
    "DIV": {"no", "name", "sections"},
    "T1": {"lead", "bullets", "side"},
    "T2": {"bullets", "visuals", "ratios", "left_w"},  # left_w: 글머리 폭(in, 원본 기본 5.7)
    "T3": {"cards", "visuals", "ratios"},
    "T4": {"lead", "table"},
    "T5": {"diagram"},
    "T6": {"matrix"},
    "T7": {"timeline", "gantt", "note"},
    "T8": {"chart", "bullets", "chart_w"},  # chart_w: 차트 폭(in, 원본 기본 6.6·글머리 없으면 본문 폭)
    "T9": {"cards", "note"},
    "T10": {"messages", "sections"},
    "T11": {"image", "lead"},
}

LIMITS: dict[str, Any] = {
    "headline": 40,
    "T1": {"bullets": 5, "bullet": 120, "bullet_side": 80},
    "T2": {"bullets": 5, "bullet": 85},
    "T3": {"cards_min": 2, "cards_max": 4, "value": 8, "desc": 45},
    "T4": {"rows": 8, "cols": 5, "cell": 45},
    "T5": {"steps_min": 2, "steps_max": 5, "step_title": 16, "step_body": 50, "step_bullets": 3,
           "layers_min": 2, "layers_max": 5, "layer_label": 12, "exchange_label": 16,
           "exchange_desc": 40, "exchange_bullets": 3, "tree_level_min": 2, "tree_level_max": 5,
           "tree_children": 2},
    "T6": {"rows": 6, "cols": 5, "cell": 32},
    "T7": {"lanes": 5, "cell": 30, "gantt_rows": 12},
    "T8": {"bullets": 4, "bullet": 80},
    "T9": {"cards_min": 2, "cards_max": 4, "items": 4, "bullet": 45},
    "T10": {"messages": 3, "title": 18, "body": 55},
    # 시각 요소(visuals·side·chart) — 4절
    "visual": {"series": 3, "categories": 10, "table_rows": 6, "steps": 4, "kpis": 4, "boxes": 5,
               "box_body": 60},
}

VISUAL_KINDS = frozenset({"column", "bar", "line", "stacked", "stacked_bar", "doughnut", "table",
                          "steps", "kpis", "boxes", "bars", "stages", "bullets", "image", "matrix",
                          "timeline", "gantt", "flow", "tiers", "tree", "exchange"})
_CHART_KINDS = frozenset({"column", "bar", "line", "stacked", "stacked_bar", "doughnut"})
# ── 의미색 이름 한 벌 (검증 F4 V-58) ──
# 색 칸(카드·도식·차트 `tone`·강조 칸 `emphasis.tone`)에 쓰는 이름 → 뜻 id. 기획서 「색의 뜻」·콘티 「색」 칸의
# 한국어 뜻 이름(roles.yaml meanings), 영문 뜻 id, 원본 색 이름(green·amber·red·blue·grey), 옛 덱 토큰 이름
# (caution·info)이 모두 같은 뜻으로 풀린다. 뜻은 테마 강조색이 아니다 — 「제안」은 테마마다 녹색 계열.
# `accent`만 뜻이 없는 **장식색**(`deck.color.ornament` — 어느 뜻 색과도 겹치지 않는 회색 계열)이다. 의미색은 뜻이
# 있을 때만 쓰고, 뜻 없는 자리(장식·색을 적지 않은 칸)는 장식색·중립(검증 F4 fix 1).
MEANING_IDS = ("proposal", "caution", "risk", "reference", "current", "neutral")
MEANING_LABELS: dict[str, str] = {"제안": "proposal", "주의": "caution", "위험": "risk", "참고": "reference",
                                  "기존": "current", "중립": "neutral"}
TONES: dict[str, str] = {
    **{m: m for m in MEANING_IDS}, **MEANING_LABELS,
    "green": "proposal", "amber": "caution", "red": "risk", "blue": "reference", "grey": "neutral",
    "info": "reference", "accent": "accent",
}
# 회색이 아닌 뜻(강조로 보이는 색) — 기존·중립은 회색이라 굵기·테두리로만 강조한다
HOT_MEANINGS = frozenset({"proposal", "caution", "risk", "reference", "accent"})


def tone_meaning(name: Any) -> str | None:
    """색 이름 → 뜻 id(`accent`는 테마 강조색). 모르는 이름·빈 값은 None."""
    return TONES.get(str(name).strip()) if name not in (None, "") else None


def tone_tokens(name: Any) -> tuple[str, str]:
    """색 이름 → (선·글 색 토큰, 옅은 면 토큰) 이름. 웹(CSS 클래스 `tone-<뜻>`)·PPTX가 이 한 길로 고른다.
    모르는 이름·빈 값·`accent`는 뜻 없는 장식색."""
    m = tone_meaning(name) or "accent"
    if m == "accent":
        return "deck.color.ornament", "deck.color.ornament_soft"
    return f"deck.meaning.{m}", f"deck.meaning.{m}_soft"


# 색을 적지 않은 칸의 기본 차례(웹·PPTX 같음) — 첫 칸만 장식색, 나머지는 중립. 뜻 없는 칸에 주의·위험·참고 색을
# 돌려 칠하지 않는다(검증 F4 fix 1 I2). 원본 꼴 테마 파일(`--theme-file`)로 그릴 때만 원본 생성기 차례
# (green·blue·amber·red·grey — 원본과의 호환 지문)를 쓴다.
TONE_SEQ = ("accent", "neutral", "neutral", "neutral", "neutral")
CARD_SEQ = TONE_SEQ
LEGACY_TONE_SEQ = ("green", "blue", "amber", "red", "grey")
LEGACY_CARD_SEQ = ("green", "amber", "red", "blue", "grey")
# 차트 계열 기본색(토큰 `deck.color.<이름>`) — 장식색·차트 회색·짙은 규선 회색(계열 ≤3, 명도로 가른다)
CHART_SERIES = ("ornament", "neutral", "border_strong", "info", "caution")
LEGACY_CHART_SERIES = ("ornament", "neutral", "info", "caution", "risk")


def legacy_palette(tokens: Any) -> bool:
    """원본 꼴 테마 파일로 덮은 토큰인가 — 그때만 원본 생성기의 기본 색 차례를 쓴다."""
    try:
        return any(tokens.layer(n) == _LEGACY_LAYER for n in tokens.names())
    except Exception:
        return False


def tone_seqs(tokens: Any) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """(기본 색 차례, T3 카드 기본 차례, 차트 계열 토큰 이름) — 웹·PPTX가 같은 값을 쓴다."""
    if legacy_palette(tokens):
        return LEGACY_TONE_SEQ, LEGACY_CARD_SEQ, LEGACY_CHART_SERIES
    return TONE_SEQ, CARD_SEQ, CHART_SERIES


def tone_fill(name: Any) -> str:
    """차트 막대 면 색 토큰 — 회색 뜻(기존·중립)은 차트 회색(`deck.color.neutral`), 그 밖은 선·글 색."""
    m = tone_meaning(name)
    return "deck.color.neutral" if m in ("current", "neutral") else tone_tokens(name)[0]


def tone_class(name: Any) -> str:
    """CSS 클래스 이름 `tone-<뜻>`(웹 덱 — tokens.css가 `tone_tokens`로 같은 클래스를 정의한다)."""
    return "tone-" + (tone_meaning(name) or "accent")


def tone_css() -> str:
    """`.tone-<뜻>{--tone-fg;--tone-bg}` 규칙 — `tone_tokens`와 같은 토큰을 가리킨다(웹 tokens.css에 싣는다)."""
    def var(n: str) -> str:
        return "var(--tok-" + re.sub(r"[^a-zA-Z0-9]+", "-", n) + ")"

    out = []
    for m in ("accent", *MEANING_IDS):
        fg, bg = tone_tokens(m)
        out.append(f".tone-{m}{{--tone-fg:{var(fg)};--tone-bg:{var(bg)}}}")
    return "\n".join(out) + "\n"


# 강조 칸 `emphasis` — 장 하나의 강조 한 곳(roles.yaml emphasis_rule). 자리 하나 + 뜻(선택, 없으면 굵기만)
EMPHASIS_SLOTS: dict[str, tuple[str, ...]] = {
    "bullet": ("T1", "T2", "T8"), "lead": ("T1", "T4", "T11"), "row": ("T4",), "col": ("T4",),
    "card": ("T3",), "takeaway": BODY_TYPES,
}


def _check_emphasis(sp: SlideSpec) -> None:
    em = sp.emphasis
    if em is None:
        return
    if not isinstance(em, dict):
        raise ValueError("emphasis는 표(dict) — {bullet|lead|row|col|card|takeaway: 자리, tone: 뜻}")
    slots = [k for k in em if k in EMPHASIS_SLOTS]
    unknown = sorted(set(em) - set(EMPHASIS_SLOTS) - {"tone"})
    if unknown:
        raise ValueError(f"emphasis 모르는 칸 {unknown} — {', '.join(EMPHASIS_SLOTS)}·tone")
    if len(slots) != 1:
        raise ValueError(f"emphasis 자리는 하나 — {', '.join(EMPHASIS_SLOTS)} 가운데 하나만 ({slots or '없음'})")
    slot = slots[0]
    if sp.type not in EMPHASIS_SLOTS[slot]:
        raise ValueError(f"emphasis {slot} — {sp.type} 장에는 그 자리가 없음 ({', '.join(EMPHASIS_SLOTS[slot])})")
    if "tone" in em and tone_meaning(em["tone"]) is None:
        raise ValueError(f"emphasis tone {em['tone']!r} — {', '.join(TONES)} 중 하나")
    b, v = sp.body, em[slot]
    if slot in ("lead", "takeaway"):
        have = b.get("lead") if slot == "lead" else sp.takeaway
        if v is not True or not have:
            raise ValueError(f"emphasis {slot}: true — 그 장에 {slot} 글이 있어야 함")
        # 띠 강조에 tone이 없으면 오류가 아니라 중립 장식색 띠 그대로 그린다(이미 쓴 설계 파일 호환 — fix 2)
        return
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"emphasis {slot}: 1부터 세는 번호여야 함 ({v!r})")
    table = b.get("table") or {}
    n = {"bullet": len(b.get("bullets") or []), "row": len(table.get("rows") or []),
         "col": len(table.get("header") or []), "card": len(b.get("cards") or [])}[slot]
    if not 1 <= v <= n:
        raise ValueError(f"emphasis {slot}: {v} — 1~{n} 사이(그 장의 {slot} 수 {n})")


_TOP_KEYS = frozenset({"defaults", "options", "slides"})


# ── 유형별 본문 모양 ──

class _B(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Open(BaseModel):
    model_config = ConfigDict(extra="allow")


class _Visual(_Open):
    kind: str


class _Table(_Open):
    header: list[Any]
    rows: list[list[Any]]
    widths: list[float] | None = None


class _Message(_Open):
    title: str
    body: str
    ref: str = ""


class _Image(_Open):
    src: str
    caption: str | None = None


class _Diagram(_Open):
    kind: Literal["flow", "tiers", "tree", "exchange"]


class _Matrix(_Open):
    cols: list[Any]
    rows: list[list[Any]]


class _Cover(_B):
    kicker: str | None = None
    title1: str | None = None
    title2: str | None = None
    subtitle: str | None = None
    stats: list[list[Any]] | None = None
    image: str | None = None
    logo: str | None = None
    colophon: str | None = None


class _Toc(_B):
    items: list[list[Any]]


class _Div(_B):
    no: int | str
    name: str
    sections: list[list[Any]]


class _T1(_B):
    lead: str | None = None
    bullets: list[str] = Field(default_factory=list)
    side: _Visual | None = None


class _T2(_B):
    bullets: list[str] = Field(default_factory=list)
    visuals: list[_Visual] = Field(default_factory=list)
    ratios: list[float] | None = None
    left_w: float | None = None


class _T3(_B):
    cards: list[list[Any]]
    visuals: list[_Visual] = Field(default_factory=list)
    ratios: list[float] | None = None


class _T4(_B):
    lead: str | None = None
    table: _Table


class _T5(_B):
    diagram: _Diagram


class _T6(_B):
    matrix: _Matrix


class _T7(_B):
    timeline: dict[str, Any] | None = None
    gantt: dict[str, Any] | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _one(self):
        if self.timeline is None and self.gantt is None:
            raise ValueError("timeline 또는 gantt 중 하나가 필요")
        return self


class _T8(_B):
    chart: _Visual
    bullets: list[str] = Field(default_factory=list)
    chart_w: float | None = None


class _T9(_B):
    cards: list[dict[str, Any]]
    note: str | None = None

    @field_validator("cards")
    @classmethod
    def _items_are_bars(cls, cards):
        """카드 `items`는 [이름표, 수] 막대 목록(원본 규칙 — 생성기가 수로 막대 길이를 잰다). 글 항목은 `bullets`."""
        for k, c in enumerate(cards):
            for it in c.get("items") or []:
                ok = (isinstance(it, (list, tuple)) and len(it) >= 2
                      and isinstance(it[1], (int, float)) and not isinstance(it[1], bool))
                if not ok:
                    raise ValueError(f"카드 {k + 1} items 항목 {it!r} — [이름표, 수] 막대여야 함. "
                                     "글 항목이면 bullets로 쓴다")
        return cards


class _T10(_B):
    messages: list[_Message]
    sections: list[list[Any]]


class _T11(_B):
    image: _Image
    lead: str | None = None


BODY_MODELS: dict[str, type[BaseModel]] = {
    "COVER": _Cover, "TOC": _Toc, "DIV": _Div, "T1": _T1, "T2": _T2, "T3": _T3, "T4": _T4,
    "T5": _T5, "T6": _T6, "T7": _T7, "T8": _T8, "T9": _T9, "T10": _T10, "T11": _T11,
}


class SlideSpec(BaseModel):
    """설계 파일의 장 하나 — 공통 필드 + 유형별 `body`(유형 필드만, 원본 값 그대로)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    crumb: str = ""
    item: str | None = None
    headline: str = ""
    source: str = ""
    takeaway: str | None = None
    badge: str | None = None
    notes: str | None = None
    hidden: bool = False
    chap: str | None = None
    refs: str | list[str] | None = None
    mark: str | int | None = None
    plan_msg: str | None = None
    word_wrap: bool | None = None
    # 강조 칸(검증 F4 V-58) — {bullet|lead|row|col|card|takeaway: 자리, tone: 뜻}. 색 칸이 없던 글머리·표 행·열에
    # 뜻 색과 흑백 단서(굵게·막대·굵은 테두리)를 단다
    emphasis: dict[str, Any] | None = None
    body: dict[str, Any] = Field(default_factory=dict)
    # 사용자 장 유형(설정 slide_types, v1.12-h6) — {"module": 모듈 이름, "spec_dir": 설정 폴더 기준 설계 파일 폴더}
    user_type: dict[str, str] | None = None

    @field_validator("id", "crumb", "source", "headline", mode="before")
    @classmethod
    def _str(cls, v):
        return "" if v is None else str(v)

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, v):
        if isinstance(v, (list, tuple)):
            return "\n".join(str(x) for x in v)
        return v

    @field_validator("plan_msg", mode="before")
    @classmethod
    def _plan_msg(cls, v):
        return (str(v).strip() or None) if v is not None else None

    @model_validator(mode="after")
    def _shape(self):
        if self.user_type is not None:  # 사용자 유형 — 모양은 그 모듈이 안다(원본 생성기와 같음)
            return self
        if self.type not in BODY_MODELS:
            raise ValueError(f"모르는 유형 {self.type!r} — {', '.join(SLIDE_TYPES)} 중 하나")
        if self.type in BODY_TYPES and not self.headline.strip():
            raise ValueError("본문 장(T1~T11)은 headline이 필요")
        BODY_MODELS[self.type].model_validate(self.body)
        _check_emphasis(self)
        return self


# ── 용량 상한 ──

def _n(s: Any) -> int:
    """글자 수 — 굵게 표식 `**`와 줄바꿈 `<br>`은 세지 않는다."""
    return len(re.sub(r"\*\*|<br\s*/?>", "", str(s)))


def _cell_text(c: Any) -> str:
    if isinstance(c, (list, tuple)):
        return str(c[1]) if len(c) > 1 else (str(c[0]) if c else "")
    return "" if c is None else str(c)


def _bullets(out: list[str], i: str, items: list, max_n: int | None, max_chars: int) -> None:
    if max_n is not None and len(items) > max_n:
        out.append(f"[{i}] 글머리 {len(items)}개 > {max_n}개 — 장을 나눈다")
    for t in items:
        if _n(t) > max_chars:
            out.append(f"[{i}] 글머리 김({_n(t)}자 > {max_chars}자) {str(t)[:20]}")


def _visual(out: list[str], i: str, v: dict) -> None:
    lv = LIMITS["visual"]
    kind = v.get("kind")
    if kind not in VISUAL_KINDS:
        out.append(f"[{i}] 시각 요소 종류 {kind!r} — {', '.join(sorted(VISUAL_KINDS))} 중 하나")
        return
    if kind in _CHART_KINDS:
        series = v.get("series") or []
        cats = v.get("categories") or []
        if len(series) > lv["series"]:
            out.append(f"[{i}] 차트 계열 {len(series)}개 > {lv['series']}개")
        if len(cats) > lv["categories"]:
            out.append(f"[{i}] 차트 범주 {len(cats)}개 > {lv['categories']}개")
    elif kind == "table" and len(v.get("rows") or []) > lv["table_rows"]:
        out.append(f"[{i}] 작은 표 {len(v['rows'])}행 > {lv['table_rows']}행")
    elif kind in ("steps", "kpis"):
        items = v.get("steps" if kind == "steps" else "items") or []
        if len(items) > lv[kind]:
            out.append(f"[{i}] {kind} {len(items)}개 > {lv[kind]}개")
    elif kind == "boxes":
        items = v.get("items") or []
        if len(items) > lv["boxes"]:
            out.append(f"[{i}] boxes {len(items)}개 > {lv['boxes']}개")
        for it in items:
            if isinstance(it, (list, tuple)) and len(it) > 1 and _n(it[1]) > lv["box_body"]:
                out.append(f"[{i}] boxes 본문 김({_n(it[1])}자 > {lv['box_body']}자)")


def _diagram(out: list[str], i: str, d: dict) -> None:
    lim = LIMITS["T5"]
    kind = d.get("kind")
    if kind == "flow":
        steps = d.get("steps") or []
        if not lim["steps_min"] <= len(steps) <= lim["steps_max"]:
            out.append(f"[{i}] 흐름 {len(steps)}단계 — {lim['steps_min']}~{lim['steps_max']}단계")
        for st in steps:
            st = [*list(st), "", ""]
            if _n(st[0]) > lim["step_title"]:
                out.append(f"[{i}] 흐름 제목 김({_n(st[0])}자 > {lim['step_title']}자)")
            body = st[1] if isinstance(st[1], list) else [st[1]]
            if len(body) > lim["step_bullets"]:
                out.append(f"[{i}] 흐름 본문 글머리 {len(body)}개 > {lim['step_bullets']}개")
            for b in body:
                if _n(b) > lim["step_body"]:
                    out.append(f"[{i}] 흐름 본문 김({_n(b)}자 > {lim['step_body']}자)")
    elif kind == "tiers":
        layers = d.get("layers") or []
        if not lim["layers_min"] <= len(layers) <= lim["layers_max"]:
            out.append(f"[{i}] 층 {len(layers)}개 — {lim['layers_min']}~{lim['layers_max']}개")
        for la in layers:
            if la and _n(la[0]) > lim["layer_label"]:
                out.append(f"[{i}] 층 라벨 김({_n(la[0])}자 > {lim['layer_label']}자)")
    elif kind == "exchange":
        for side in ("left", "right"):
            s = [*list(d.get(side) or []), "", "", []]
            if isinstance(s[2], list) and len(s[2]) > lim["exchange_bullets"]:
                out.append(f"[{i}] 교환 {side} 글머리 {len(s[2])}개 > {lim['exchange_bullets']}개")
        for arrow in ("to_right", "to_left"):
            a = [*list(d.get(arrow) or []), "", ""]
            if _n(a[0]) > lim["exchange_label"]:
                out.append(f"[{i}] 교환 {arrow} 라벨 김({_n(a[0])}자 > {lim['exchange_label']}자)")
            if _n(a[1]) > lim["exchange_desc"]:
                out.append(f"[{i}] 교환 {arrow} 설명 김({_n(a[1])}자 > {lim['exchange_desc']}자)")
    elif kind == "tree":
        level = d.get("level") or []
        if not lim["tree_level_min"] <= len(level) <= lim["tree_level_max"]:
            out.append(f"[{i}] 체계도 단계 {len(level)}개 — {lim['tree_level_min']}~{lim['tree_level_max']}개")
        per: dict[Any, int] = {}
        for ch in d.get("children") or []:
            if ch:
                per[ch[0]] = per.get(ch[0], 0) + 1
        for parent, k in sorted(per.items(), key=lambda x: str(x[0])):
            if k > lim["tree_children"]:
                out.append(f"[{i}] 체계도 부모 {parent}의 자식 {k}개 > {lim['tree_children']}개")


def check_limits(sp: SlideSpec) -> list[str]:
    """용량 상한 넘음 목록(원본 3절 표). 빈 목록이면 상한 안."""
    out: list[str] = []
    i, b, t = sp.id, sp.body, sp.type
    if t in BODY_TYPES and _n(sp.headline) > LIMITS["headline"]:
        out.append(f"[{i}] 헤드라인 {_n(sp.headline)}자 > {LIMITS['headline']}자 — 한 줄 결론으로 줄인다")
    lim = LIMITS.get(t, {})
    visuals = list(b.get("visuals") or [])
    if b.get("side"):
        visuals.append(b["side"])
    if t == "T1":
        _bullets(out, i, b.get("bullets") or [], lim["bullets"],
                 lim["bullet_side"] if b.get("side") else lim["bullet"])
    elif t == "T2":
        _bullets(out, i, b.get("bullets") or [], lim["bullets"], lim["bullet"])
    elif t == "T3":
        cards = b.get("cards") or []
        if not lim["cards_min"] <= len(cards) <= lim["cards_max"]:
            out.append(f"[{i}] 카드 {len(cards)}개 — {lim['cards_min']}~{lim['cards_max']}개")
        for c in cards:
            c = [*list(c), "", "", "", None]
            if _n(c[1]) > lim["value"]:
                out.append(f"[{i}] 카드 값 김({_n(c[1])}자 > {lim['value']}자) {c[1]}")
            if _n(c[2]) > lim["desc"]:
                out.append(f"[{i}] 카드 설명 김({_n(c[2])}자 > {lim['desc']}자)")
            if c[3] not in (None, "") and c[3] not in TONES:
                out.append(f"[{i}] 카드 색 {c[3]!r} — {', '.join(TONES)} 중 하나")
    elif t == "T4":
        tb = b.get("table") or {}
        rows, header = tb.get("rows") or [], tb.get("header") or []
        if len(rows) > lim["rows"]:
            out.append(f"[{i}] 표 {len(rows)}행 > {lim['rows']}행 — 장을 나눈다")
        if len(header) > lim["cols"]:
            out.append(f"[{i}] 표 {len(header)}열 > {lim['cols']}열")
        for row in [header, *rows]:
            for c in row:
                if _n(c) > lim["cell"]:
                    out.append(f"[{i}] 표 칸 김({_n(c)}자 > {lim['cell']}자) {str(c)[:20]}")
    elif t == "T5":
        _diagram(out, i, b.get("diagram") or {})
    elif t == "T6":
        m = b.get("matrix") or {}
        rows, cols = m.get("rows") or [], m.get("cols") or []
        if len(rows) > lim["rows"]:
            out.append(f"[{i}] 매트릭스 {len(rows)}행 > {lim['rows']}행")
        if len(cols) > lim["cols"]:
            out.append(f"[{i}] 매트릭스 {len(cols)}열 > {lim['cols']}열")
        for row in rows:
            cells = row[-1] if row and isinstance(row[-1], list) else []
            for c in cells:
                if _n(_cell_text(c)) > lim["cell"]:
                    out.append(f"[{i}] 매트릭스 칸 김({_n(_cell_text(c))}자 > {lim['cell']}자)")
    elif t == "T7":
        tl = b.get("timeline") or {}
        lanes = tl.get("lanes") or []
        if len(lanes) > lim["lanes"]:
            out.append(f"[{i}] 타임라인 레인 {len(lanes)}개 > {lim['lanes']}개")
        for lane in lanes:
            for c in (lane[1] if len(lane) > 1 and isinstance(lane[1], list) else []):
                if _n(_cell_text(c)) > lim["cell"]:
                    out.append(f"[{i}] 타임라인 칸 김({_n(_cell_text(c))}자 > {lim['cell']}자)")
        grows = (b.get("gantt") or {}).get("rows") or []
        if len(grows) > lim["gantt_rows"]:
            out.append(f"[{i}] 간트 {len(grows)}행 > {lim['gantt_rows']}행")
    elif t == "T8":
        _bullets(out, i, b.get("bullets") or [], lim["bullets"], lim["bullet"])
        if b.get("chart"):
            visuals.append(b["chart"])
    elif t == "T9":
        cards = b.get("cards") or []
        if not lim["cards_min"] <= len(cards) <= lim["cards_max"]:
            out.append(f"[{i}] 카드 {len(cards)}개 — {lim['cards_min']}~{lim['cards_max']}개")
        for c in cards:
            if len(c.get("items") or []) > lim["items"]:
                out.append(f"[{i}] 카드 항목 {len(c['items'])}개 > {lim['items']}개")
            _bullets(out, i, c.get("bullets") or [], None, lim["bullet"])
    elif t == "T10":
        msgs = b.get("messages") or []
        if len(msgs) != lim["messages"]:
            out.append(f"[{i}] 메시지 {len(msgs)}개 — {lim['messages']}개")
        for m in msgs:
            if _n(m.get("title", "")) > lim["title"]:
                out.append(f"[{i}] 메시지 제목 김({_n(m['title'])}자 > {lim['title']}자)")
            if _n(m.get("body", "")) > lim["body"]:
                out.append(f"[{i}] 메시지 본문 김({_n(m['body'])}자 > {lim['body']}자)")
    for v in visuals:
        if isinstance(v, dict):
            _visual(out, i, v)
    return out


# ── 읽기 ──

def _read_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise DeckSpecError(f"읽지 못함: {path} — {e}") from e


def _warn(msg: str, cat: type[Warning] = DeckSpecWarning) -> None:
    warnings.warn(msg, cat, stacklevel=3)


def _has_accent(v: Any) -> bool:
    """설계 값 어딘가에 색 이름 `accent`가 있나(옛 지시문은 이것을 「제안」 뜻 이름으로 안내했다 — fix 1 Minor 1)."""
    if isinstance(v, str):
        return v.strip() == "accent"
    if isinstance(v, dict):
        return any(_has_accent(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return any(_has_accent(x) for x in v)
    return False


USER_TYPE_ANY = "*"  # 사용자 장 유형 이름을 모를 때(모듈을 실행하지 않는 읽기 — qc·수치 대조) 「모르는 유형 = 사용자 유형」


def _tables(v: Any):
    """장 몸체 속 표 — `{header, rows}` 꼴(T4 `table`·시각 요소 `kind: table`)을 모두."""
    if isinstance(v, dict):
        if isinstance(v.get("header"), list) and isinstance(v.get("rows"), list):
            yield v
        for x in v.values():
            yield from _tables(x)
    elif isinstance(v, list):
        for x in v:
            yield from _tables(x)


def table_shape_problem(body: dict) -> str | None:
    """표 행의 칸 수가 머리 칸 수와 다른 첫 자리 「표 <n>행 칸 <k> ≠ 머리 <m>」, 없으면 None(검증 V-61)."""
    for tb in _tables(body):
        m = len(tb["header"])
        for n, row in enumerate(tb["rows"], 1):
            if isinstance(row, list) and len(row) != m:
                return f"표 {n}행 칸 {len(row)} ≠ 머리 {m}"
    return None


def load_spec(path: str | Path, user_types: dict[str, str] | str | None = None) -> list[SlideSpec]:
    """설계 파일 하나 → 장 목록. 모르는 필드·상한 넘음은 경고, 필수 필드 없음·모양 틀림은 `DeckSpecError`.

    `user_types`(v1.12-h6): 설정 `slide_types` 모듈이 등록한 {유형 이름: 모듈 이름}. 그 유형의 장은 모양 검사 없이
    원본 필드를 그대로 `body`에 싣고 `user_type={"module": …}`을 단다(생성기가 원본 생성기처럼 사용자 함수에 넘긴다).
    `USER_TYPE_ANY`면 공식 14종이 아닌 유형을 모두 사용자 유형으로 본다(모듈을 실행하지 않는 읽기)."""
    path = Path(path)
    raw = _read_yaml(path)
    if not isinstance(raw, dict) or not isinstance(raw.get("slides"), list):
        raise DeckSpecError(f"{path.name}: 맨 위에 slides 목록이 필요")
    for k in sorted(set(raw) - _TOP_KEYS, key=str):
        _warn(f"{path.name}: 알 수 없는 맨 위 필드 {k!r} — 싣지 않는다 ({', '.join(sorted(_TOP_KEYS))})")
    defaults = raw.get("defaults") or {}
    options = raw.get("options") or {}
    for k in sorted(set(options) - {"word_wrap"}, key=str):
        _warn(f"{path.name}: 알 수 없는 options 필드 {k!r}")
    out: list[SlideSpec] = []
    for n, item in enumerate(raw["slides"], 1):
        if not isinstance(item, dict):
            raise DeckSpecError(f"{path.name}: {n}번째 장이 표(dict)가 아님")
        sp = {**defaults, **item}
        if False in sp and "no" not in sp:  # YAML 1.1은 따옴표 없는 키 no를 False로 읽는다
            sp["no"] = sp.pop(False)
        sid = str(sp.get("id", f"#{n}"))
        stype = sp.get("type")
        module = (user_types.get(stype) if isinstance(user_types, dict)
                  else "*" if user_types == USER_TYPE_ANY and stype not in TYPE_FIELDS else None)
        if module is not None:
            common = {k: v for k, v in sp.items() if k in COMMON_FIELDS}
            if "word_wrap" in options and "word_wrap" not in common:
                common["word_wrap"] = bool(options["word_wrap"])
            raw_body = {k: v for k, v in sp.items() if k not in ("id", "type")}
            try:
                out.append(SlideSpec(**common, body=raw_body, user_type={"module": module}))
            except ValidationError as e:
                raise DeckSpecError(f"{path.name} [{sid}] {stype}(사용자 유형 {module}): {e}") from e
            continue
        if stype not in TYPE_FIELDS:
            raise DeckSpecError(f"{path.name} [{sid}]: 모르는 유형 {stype!r} — {', '.join(SLIDE_TYPES)} 중 하나")
        fields = TYPE_FIELDS[stype]
        for k in sorted(set(sp) - COMMON_FIELDS - fields, key=str):
            _warn(f"{path.name} [{sid}]: 알 수 없는 필드 {k!r} (유형 {stype}: "
                  f"{', '.join(sorted(fields))}) — 싣지 않는다")
        common = {k: v for k, v in sp.items() if k in COMMON_FIELDS}
        if "word_wrap" in options and "word_wrap" not in common:
            common["word_wrap"] = bool(options["word_wrap"])
        body = {k: v for k, v in sp.items() if k in fields}
        try:
            spec = SlideSpec(**common, body=body)
        except ValidationError as e:
            raise DeckSpecError(f"{path.name} [{sid}] {stype}: {e}") from e
        bad = table_shape_problem(body)
        if bad:  # 빌더가 칸 폭을 머리 칸 수로 잡아 IndexError로 죽기 전에 — 어느 장·몇 행(검증 V-61)
            raise DeckSpecError(f"{path.name} [장 {sid}] {bad} — 행마다 칸 수를 머리와 같게 맞춘다")
        for msg in check_limits(spec):
            _warn(f"{path.name} {msg}", DeckLimitWarning)
        if _has_accent(spec.body) or _has_accent(spec.emphasis):
            _warn(f"{path.name} [{sid}]: 색 칸 `accent`는 뜻 없는 장식색(회색 계열)으로 그린다 — 뜻을 칠하려면 "
                  f"뜻 이름(제안·주의·위험·참고·기존·중립)을 쓴다")
        out.append(spec)
    return out


class DeckConfig(BaseModel):
    """프로젝트 덱 설정 `deck.yaml` — 제목·판·표식·기관·테마·설계 파일 순서·표지·원고 출처."""

    model_config = ConfigDict(extra="forbid")

    title: str = ""
    version: str = ""
    label: str = "내부 검토용"
    org: str = ""
    word_wrap: bool = False
    theme: str = "light"
    theme_file: str | None = None
    out: str | None = None
    specs: list[str] = Field(default_factory=list)
    cover: dict[str, Any] = Field(default_factory=dict)
    sources: dict[str, list[str]] = Field(default_factory=dict)
    show_source: bool = True
    editable: bool = False
    slide_types: list[str] = Field(default_factory=list)
    # 수치 대조(qc V96)에서 뺄 장 유형 — 다른 검사가 원고와 대조하는 장(원본 설정 그대로, v1.12-h4)
    numcheck_skip_types: list[str] = Field(default_factory=list)
    edition: str | None = None
    # 뜻 이름 → 6자리 hex(검증 F4 V-58) — 기획서 「색의 뜻」이 테마 기본과 다른 색을 정할 때(예: 「제안 = 파랑」)
    meaning_colors: dict[str, str] = Field(default_factory=dict)
    base_dir: Path = Field(default=Path("."), exclude=True)

    @field_validator("title", "version", "label", "org", mode="before")
    @classmethod
    def _str(cls, v):
        return "" if v is None else str(v)

    @field_validator("sources", mode="before")
    @classmethod
    def _sources(cls, v):
        if not v:
            return {}
        return {str(k): ([str(x) for x in p] if isinstance(p, (list, tuple)) else [str(p)])
                for k, p in dict(v).items()}

    def spec_paths(self) -> list[Path]:
        return [self.base_dir / s for s in self.specs]


_CONFIG_FIELDS = frozenset(set(DeckConfig.model_fields) - {"base_dir"})


def load_deck_config(path: str | Path) -> DeckConfig:
    """`deck.yaml` → `DeckConfig`. 모르는 필드는 경고. `theme`가 `.yaml` 경로면 원본 꼴 테마 파일로 본다."""
    path = Path(path)
    raw = _read_yaml(path) or {}
    if not isinstance(raw, dict):
        raise DeckSpecError(f"{path.name}: 표(dict)여야 함")
    for k in sorted(set(raw) - _CONFIG_FIELDS, key=str):
        _warn(f"{path.name}: 알 수 없는 설정 {k!r} — 싣지 않는다")
    data = {k: v for k, v in raw.items() if k in _CONFIG_FIELDS}
    theme = str(data.get("theme") or "light")
    if theme.endswith((".yaml", ".yml")):
        data.setdefault("theme_file", theme)
        theme = "light"
    data["theme"] = THEME_ALIASES.get(theme, theme)
    try:
        return DeckConfig(**data, base_dir=path.parent)
    except ValidationError as e:
        raise DeckSpecError(f"{path.name}: {e}") from e


def load_specs(config: DeckConfig) -> list[SlideSpec]:
    """설정의 `specs` 순서대로 읽어 이어 붙인다. 같은 id가 두 번 나오면 경고."""
    out: list[SlideSpec] = []
    seen: set[str] = set()
    for p in config.spec_paths():
        for sp in load_spec(p, USER_TYPE_ANY if config.slide_types else None):
            if sp.id in seen:
                _warn(f"{p.name} [{sp.id}]: 같은 id가 앞 장에 있음")
            seen.add(sp.id)
            out.append(sp)
    return out


# ── 원본 꼴 테마 파일 → 덱 토큰 ──

# 원본 색 이름 → 덱 의미 이름 (`deck.color.<의미>`)
LEGACY_COLOR_MAP: dict[str, str] = {
    "bg": "bg", "surface": "surface", "surface2": "surface2", "surface3": "surface3",
    "border": "border", "border_strong": "border_strong", "text": "text", "muted": "muted",
    "heading": "heading", "green": "accent", "green_soft": "accent_soft", "blue": "info",
    "blue_soft": "info_soft", "amber": "caution", "amber_bg": "caution_soft",
    "amber_line": "caution_line", "red": "risk", "red_soft": "risk_soft", "chart_grey": "neutral",
    "white": "on_accent",
}
# 원본 표지 색 이름 → `deck.cover.<의미>`
LEGACY_COVER_MAP: dict[str, str] = {
    "bg": "bg", "bg2": "bg2", "text": "text", "muted": "muted", "gold": "highlight",
    "leaf": "accent", "card": "card", "line": "line",
}
_LEGACY_KEYS = frozenset({"name", "font", "font_files", "symbol_font", "colors", "cover",
                          "timeline_shades"})
_LEGACY_LAYER = "theme_file"
_HEX6 = re.compile(r"^[0-9a-fA-F]{6}$")


def _legacy_hex(where: str, v: Any) -> str:
    """원본 꼴 색 값 → `#rrggbb`. 따옴표 없는 수는 YAML이 정수로 읽는다 — 0으로 시작하지 않는 6자리는
    그대로 쓰고, 그보다 짧으면 YAML 1.1이 0으로 시작하는 글을 8진수로 읽은 것이라 8진수 글로 되살린다
    (따옴표를 쓰라고 경고)."""
    if isinstance(v, int) and not isinstance(v, bool):
        if len(str(v)) == 6:
            s = str(v)
        else:
            s = format(v, "o").zfill(6)
            _warn(f"{where}: 따옴표 없는 색 값 {v!r}을 8진수로 읽은 것으로 보고 {s}로 되살림 — "
                  f"색 값은 따옴표로 감싼다(\"{s}\")")
    else:
        s = str(v).strip()
    s = s.lstrip("#")
    if not _HEX6.match(s):
        raise DeckSpecError(f"{where}: 6자리 hex 색이 아님 ({v!r})")
    return "#" + s.lower()


def load_legacy_theme(path: str | Path, tokens: Tokens | None = None) -> Tokens:
    """원본 꼴 테마 YAML → `tokens`(없으면 `load_tokens(media="deck")`)를 덮은 새 Tokens. 바탕은 그대로 둔다.

    `colors.<원본 이름>` → `deck.color.<의미>`, `cover.<원본 이름>` → `deck.cover.<의미>`,
    `timeline_shades` → `deck.timeline_shades`, `font`·`symbol_font`·`font_files` → `deck.font.*`.
    모르는 키·색 이름은 `DeckSpecWarning`. 덮은 토큰의 층 이름은 `theme_file`.
    """
    path = Path(path)
    raw = _read_yaml(path) or {}
    if not isinstance(raw, dict):
        raise DeckSpecError(f"{path.name}: 표(dict)여야 함")
    base = tokens if tokens is not None else load_tokens(media="deck")
    entries = {n: base.token(n) for n in sorted(base.names())}
    why = f"원본 꼴 테마 파일 {path.name}"

    def put(name: str, value: Any, unit: str) -> None:
        old = entries.get(name)
        entries[name] = Token(name, value, old.unit if old else unit, old.cls if old else "identity",
                              why, _LEGACY_LAYER)

    for k in sorted(set(raw) - _LEGACY_KEYS, key=str):
        _warn(f"{path.name}: 알 수 없는 테마 키 {k!r}")
    for group, mapping, prefix in (("colors", LEGACY_COLOR_MAP, "deck.color."),
                                   ("cover", LEGACY_COVER_MAP, "deck.cover.")):
        for k, v in (raw.get(group) or {}).items():
            if k not in mapping:
                _warn(f"{path.name}: 알 수 없는 {group} 색 {k!r} — {', '.join(mapping)} 중 하나")
                continue
            put(prefix + mapping[k], _legacy_hex(f"{path.name} {group}.{k}", v), "hex")
    # 원본 생성기의 green은 장식색이자 「확보·제안」 녹색 — 뜻 색 「제안」(deck.color.positive)과 장식색
    # (deck.color.ornament)도 함께 덮는다(원본 생성기와 같은 화면·호환 지문, V-58)
    for k, names in (("green", ("deck.color.positive", "deck.color.ornament")),
                     ("green_soft", ("deck.color.positive_soft", "deck.color.ornament_soft"))):
        if k in (raw.get("colors") or {}):
            for name in names:
                put(name, entries[f"deck.color.{LEGACY_COLOR_MAP[k]}"].value, "hex")
    if raw.get("timeline_shades"):
        put("deck.timeline_shades", [_legacy_hex(f"{path.name} timeline_shades", v)
                                     for v in raw["timeline_shades"]], "hex")
    if raw.get("font"):
        put("deck.font.body", [str(raw["font"])], "font")
    if raw.get("symbol_font"):
        put("deck.font.symbol", [str(raw["symbol_font"])], "font")
    if raw.get("font_files"):
        put("deck.font.files", [str(x) for x in raw["font_files"]], "file")
    # 덱 본체 층에서 덮은 색을 참조하는 토큰(의미색 `deck.meaning.*` 등)도 새 값을 따른다(v1.12-h1d) —
    # 바탕 Tokens는 참조가 이미 풀린 값이라 본체 파일의 참조 꼴을 다시 읽는다. 아래 층(분야·프로젝트)이 직접
    # 정한 값(층이 core가 아님)은 그대로 둔다.
    touched = {n for n, t in entries.items() if t.layer == _LEGACY_LAYER}
    for row in _read_layer("core", core_tokens_path().parent / DECK_CORE_FILE):
        m = _REF.match(str(row["value"]))
        if m and m.group(1) in touched and row["name"] in entries \
                and entries[row["name"]].layer == "core":
            old = entries[row["name"]]
            entries[row["name"]] = Token(old.name, entries[m.group(1)].value, old.unit, old.cls, old.why,
                                         _LEGACY_LAYER)
    return Tokens(entries, theme=base.theme)


# ── deck.yaml meaning_colors → 뜻 색 덮기 (검증 F4 V-58) ──

_MEANING_LAYER = "meaning_colors"
_SOFT_MIX = 0.12  # 옅은 면 = 뜻 색 12%를 지면색 위에 섞은 값(웹북 accent-soft와 같은 꼴)


def _mix(fg: str, bg: str, a: float) -> str:
    f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a * x + (1 - a) * y):02x}" for x, y in zip(f, b, strict=True))


def apply_meaning_colors(tokens: Tokens, mapping: dict[str, Any] | None) -> Tokens:
    """뜻 이름(한국어·영문 id·원본 색 이름) → hex로 `deck.meaning.<뜻>`과 옅은 면(지면 위 12%)을 덮은 새 Tokens.
    빈 지도면 그대로. 모르는 뜻·hex가 아닌 값은 `DeckSpecError`(조용히 버리지 않는다). 결정적."""
    if not mapping:
        return tokens
    entries = {n: tokens.token(n) for n in sorted(tokens.names())}
    bg = str(tokens.get("deck.color.bg")).lower()
    for k in sorted(mapping, key=str):
        m = tone_meaning(k)
        if m is None or m == "accent":
            raise DeckSpecError(f"meaning_colors: 모르는 뜻 {k!r} — {', '.join(MEANING_LABELS)} 또는 "
                                f"{', '.join(MEANING_IDS)}")
        v = str(mapping[k]).strip()
        if not _HEX6.match(v.lstrip("#")) or not v.startswith("#"):
            raise DeckSpecError(f"meaning_colors: {k} 값 {mapping[k]!r} — '#rrggbb' 꼴 6자리 hex")
        fg = v.lower()
        why = f"deck.yaml meaning_colors {k}"
        for name, value in ((f"deck.meaning.{m}", fg), (f"deck.meaning.{m}_soft", _mix(fg, bg, _SOFT_MIX))):
            old = entries[name]
            entries[name] = Token(name, value, old.unit, old.cls, why, _MEANING_LAYER)
    return Tokens(entries, theme=tokens.theme)
