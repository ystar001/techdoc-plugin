"""용어 대장·문체 금지 목록 — 형식과 층 로더 (v1.12-e1, 설계 D6, F94 부분 대응, 요구 R5).

- **용어 대장** `terms.yaml`(`schema: techdoc-terms/1`): 핵심어·뜻·정의 자리·버린 동의어·종류(word|code)와
  단위 정본 꼴(`units`). 형식은 `bundles/core/terms.schema.yaml`, 값은 아래 층(문서 종류·분야·시리즈·
  프로젝트)에만 둔다. 경계 규칙: 둘 이상 시리즈가 쓰면 분야, 하나면 시리즈.
- **문체 금지 목록** `style.yaml`(`schema: techdoc-style/1`): 본체 `bundles/core/style.yaml`이 범용 꼴
  (번역투·명사 나열·외래어·표기)의 정본이다. 프롬프트(`edit_rules`·`terminology_rules`)는 이 파일을 가리킨다.

층 겹침은 게이트 묶음과 같다: 본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트(`.techdoc/`) → 설정의
`terms:`·`style:` 경로. 아래 층이 같은 항목(핵심어·단위 정본·규칙 id)을 다시 적으려면 `override: true`가
있어야 한다 — 조용한 덮어쓰기는 오류다. 이 모듈은 읽기·검증만 한다(LLM 0회, 결정론적).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, field_validator

from techdoc_core.bundles.schema import Level
from techdoc_core.qc.config import ProjectConfig, layer_dirs

TERMS_SCHEMA = "techdoc-terms/1"
STYLE_SCHEMA = "techdoc-style/1"
TERMS_FILE = "terms.yaml"
STYLE_FILE = "style.yaml"
# 본체 style.yaml의 묶음 — 번역투·명사 나열(요구 R5)·외래어 표기·표현 부호(옛 프롬프트 목록)
STYLE_GROUPS = ("translationese", "noun_chain", "loanword", "notation")
# 영어 수준 이름도 받는다(설정 파일 편의) — 저장은 게이트 수준 낱말로
LEVEL_ALIASES = {"warning": "경고", "warn": "경고", "block": "막음", "record": "기록만",
                 "trial": "시범", "structure": "구조"}
_LEVELS = get_args(Level)
# 문체 규칙은 글 조각을 잡는 규칙이라 「구조」(문서 구조 점검) 수준을 쓰지 않는다
STYLE_LEVELS = tuple(v for v in _LEVELS if v != "구조")


class TermsError(ValueError):
    """용어 대장·문체 목록 파일의 형식·겹침 오류."""


def _level(v, allowed: tuple[str, ...] = _LEVELS) -> str:
    v = LEVEL_ALIASES.get(str(v), str(v))
    if v not in allowed:
        raise ValueError(f"level은 {'·'.join(allowed)} 중 하나여야 함"
                         f"(영어 별칭 {'·'.join(LEVEL_ALIASES)}): {v!r}")
    return v


def _explain(e: ValidationError) -> str:
    """pydantic 오류 → 한국어 안내(필드마다 한 줄)."""
    parts = []
    for err in e.errors():
        loc = ".".join(str(x) for x in err.get("loc", ())) or "(전체)"
        if err.get("type") == "missing":
            msg = "빠짐(필수)"
        elif err.get("type") == "extra_forbidden":
            msg = "모르는 필드"
        else:
            msg = str(err.get("msg", "")).removeprefix("Value error, ")
        parts.append(f"{loc}: {msg}")
    return "; ".join(parts)


# ── 용어 대장 ──

class Rejected(BaseModel):
    """버린 동의어. `only_in_sense`가 있으면 그 뜻으로 쓸 때만 버린 말(확인 목록, PD-06)."""

    model_config = ConfigDict(extra="forbid")
    word: str = Field(..., min_length=1)
    only_in_sense: str | None = None


class Term(BaseModel):
    model_config = ConfigDict(extra="forbid")
    term: str = Field(..., min_length=1)
    meaning: str = Field(..., min_length=1)
    defined_at: str | None = None
    rejected: list[Rejected] = Field(default_factory=list)
    kind: Literal["word", "code"] = "word"
    override: bool = False
    layer: str = ""  # 로더가 채운다(읽은 층 이름)

    @field_validator("rejected", mode="before")
    @classmethod
    def _norm_rejected(cls, v):
        return [{"word": x} if isinstance(x, str) else x for x in (v or [])]

    @field_validator("defined_at", mode="before")
    @classmethod
    def _str_defined_at(cls, v):
        return None if v is None else str(v)


class Unit(BaseModel):
    """단위 정본 꼴과 변이 꼴(PD-04) — 값은 분야 층, 찾기는 본체."""

    model_config = ConfigDict(extra="forbid")
    canonical: str = Field(..., min_length=1)
    variants: list[str] = Field(default_factory=list)
    override: bool = False
    layer: str = ""


@dataclass
class TermBook:
    terms: dict[str, Term] = field(default_factory=dict)
    units: list[Unit] = field(default_factory=list)
    sources: list[Path] = field(default_factory=list)  # 읽은 파일(층 순서)
    reader_variants: dict[str, list[str]] = field(default_factory=dict)  # 독자 용어 → 섞여 쓰이기 쉬운 말(v1.14, V93 확인 목록)

    def rejected_index(self) -> dict[str, str]:
        """버린 말 → 핵심어."""
        return {r.word: t.term for t in self.terms.values() for r in t.rejected}

    def canonical_unit(self, form: str) -> str | None:
        """단위 꼴 → 정본 꼴(정본이면 그대로). 모르는 꼴이면 None."""
        for u in self.units:
            if form == u.canonical or form in u.variants:
                return u.canonical
        return None


def _read_yaml(path: Path, schema: str) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise TermsError(f"{path}: YAML 오류 — {e}") from e
    if not isinstance(data, dict):
        raise TermsError(f"{path}: 최상위는 표(dict)여야 함")
    if data.get("schema") != schema:
        raise TermsError(f"{path}: schema는 {schema}여야 함: {data.get('schema')!r}")
    return data


def _layer_files(cfg: ProjectConfig, name: str, explicit: Path | None,
                 include_core: bool) -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    for layer, directory in layer_dirs(cfg):
        if directory is None or (layer == "core" and not include_core):
            continue
        path = Path(directory) / name
        if path.is_file():
            out.append((layer, path))
    if explicit is not None:
        if not explicit.is_file():
            raise TermsError(f"설정이 가리키는 파일이 없음: {explicit}")
        out.append(("project", explicit))
    return out


def _models(rows, model, path: Path, what: str, layer: str) -> list:
    if not isinstance(rows, list):
        raise TermsError(f"{path}: {what}는 목록이어야 함")
    out = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TermsError(f"{path}: {what}[{i}]: 표(dict)여야 함 — {row!r}")
        ident = row.get("id") or row.get("term") or row.get("canonical") or "?"
        where = f"{path}: {what}[{i}]({ident})"
        try:
            # 파일에 적은 layer(설계 D6 예시)는 읽은 층 이름으로 바꾼다 — 층은 위치가 정한다
            out.append(model(**{**row, "layer": layer}))
        except ValidationError as e:
            raise TermsError(f"{where}: {_explain(e)}") from e
        except (TypeError, ValueError) as e:
            raise TermsError(f"{where}: {e}") from e
    return out


def load_terms(config: ProjectConfig) -> TermBook:
    """층을 겹쳐 용어 대장을 읽는다. 어디에도 없으면 빈 대장(대장은 선택 산출물)."""
    book = TermBook()
    units: dict[str, Unit] = {}
    for layer, path in _layer_files(config, TERMS_FILE, getattr(config, "terms", None), False):
        data = _read_yaml(path, TERMS_SCHEMA)
        book.sources.append(path)
        for t in _models(data.get("terms") or [], Term, path, "terms", layer):
            if t.term in book.terms and not t.override:
                raise TermsError(f"{path}: 핵심어 {t.term!r}을 {book.terms[t.term].layer} 층이 이미 "
                                 "정의함 — 바꾸려면 override: true")
            book.terms[t.term] = t
        for u in _models(data.get("units") or [], Unit, path, "units", layer):
            if u.canonical in units and not u.override:
                raise TermsError(f"{path}: 단위 {u.canonical!r}를 {units[u.canonical].layer} 층이 이미 "
                                 "정의함 — 바꾸려면 override: true")
            units[u.canonical] = u
    book.units = list(units.values())
    _check_book(book)
    return book


PLAN_LAYER = "plan"
PLAN_NO_MEANING = "(기획서 8절에 뜻 없음)"   # 자리표시 — 게이트는 뜻이 없는 것으로 다룬다(`term_meaning`)
_NO_MEANING = PLAN_NO_MEANING


def term_meaning(term) -> str:
    """대장 핵심어의 뜻 — 기획서 자리표시면 빈 글(지적 글·정의 대조에 새지 않게, 리뷰 I1)."""
    m = str(getattr(term, "meaning", "") or "")
    return "" if m == PLAN_NO_MEANING else m


def plan_term_book(plan_terms, base: TermBook | None = None, source: Path | None = None) -> TermBook:
    """기획서 8절 용어표(`PlanDoc.style.terms` — 용어·뜻·버릴 동의어) → 용어 대장(검증 V-76).

    층 대장(`base`, terms.yaml)에 기획서 행을 더한다. 같은 핵심어면 기획서 행이 이긴다 — 그 문서의 승인된 기획이
    정한 말이다(층 겹침의 프로젝트 층보다 뒤). 버릴 동의어는 뜻 한정 없이 버린 말로. 한 말 한 뜻 검사를 다시 하고,
    어긋나면 `TermsError`. qc V93(버린 말)·V109(첫 풀이)가 이 한 대장을 읽는다."""
    book = TermBook(terms=dict(base.terms) if base else {}, units=list(base.units) if base else [],
                    sources=list(base.sources) if base else [])
    for row in plan_terms or []:
        term = str(getattr(row, "term", "") or "").strip()
        if not term:
            continue
        old = book.terms.get(term)
        # 같은 핵심어(리뷰 I1): 층 대장의 버린 말(뜻 한정 포함)·종류는 남기고 기획서 버린 말을 더한다
        rejected = [r.model_copy() for r in old.rejected] if old else []
        for w in getattr(row, "rejected", None) or []:
            w = str(w).strip()
            if w and w != term and w not in {r.word for r in rejected}:
                rejected.append(Rejected(word=w))
        meaning = (str(getattr(row, "meaning", "") or "").strip()
                   or (old.meaning if old else "") or _NO_MEANING)
        if old:
            book.terms[term] = old.model_copy(update={"meaning": meaning, "rejected": rejected})
        else:
            book.terms[term] = Term(term=term, meaning=meaning, rejected=rejected, layer=PLAN_LAYER)
    if source is not None:
        book.sources.append(Path(source))
    _check_book(book)
    return book


def _check_book(book: TermBook) -> None:
    """한 말 한 뜻 — 버린 말이 핵심어이거나 두 핵심어에 걸치면, 단위 변이가 두 정본에 걸치면 오류."""
    owner: dict[str, str] = {}
    for t in book.terms.values():
        for r in t.rejected:
            if r.word in book.terms:
                raise TermsError(f"버린 말 {r.word!r}(핵심어 {t.term!r})이 다른 핵심어와 같음")
            if owner.setdefault(r.word, t.term) != t.term:
                raise TermsError(f"버린 말 {r.word!r}이 두 핵심어({owner[r.word]}·{t.term})에 걸침")
    seen: dict[str, str] = {u.canonical: u.canonical for u in book.units}
    for u in book.units:
        for v in u.variants:
            if seen.setdefault(v, u.canonical) != u.canonical:
                raise TermsError(f"단위 변이 꼴 {v!r}이 두 정본({seen[v]}·{u.canonical})에 걸침")


# ── 문체 금지 목록 ──

class StyleExamples(BaseModel):
    """규칙 표본 — hit는 잡아야 하는 문장, ok는 비슷하지만 맞는 문장(오탐 시험)."""

    model_config = ConfigDict(extra="forbid")
    hit: list[str] = Field(default_factory=list)
    ok: list[str] = Field(default_factory=list)


class StyleRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(..., min_length=1)
    group: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    pattern: str = Field(..., min_length=1)
    regex: bool = False  # 거짓이면 글자 그대로 찾는다
    replace_hint: str = Field(..., min_length=1)  # 쉬운 우리말 대안
    level: str = "경고"
    unless: str | None = None  # 찾은 글이 이 정규식에 걸리면 놓아 준다(오탐 방지)
    examples: StyleExamples = Field(default_factory=StyleExamples)
    # 문서 서술 형식(설정 `narration`)이 이 목록에 있으면 규칙을 끈다 — 예: 개조식 문서의 명사형 종결
    off_in_narration: list[str] = Field(default_factory=list)
    # 이 글 덩이에서는 규칙을 보지 않는다 — heading(표제)·caption(그림·표 캡션). 게이트 V94가 읽는다
    # (예: 명사 5연속은 표제·캡션의 명사구가 정상 꼴이라 끈다). 표·코드·인용은 늘 건너뛴다
    skip_blocks: list[Literal["heading", "caption"]] = Field(default_factory=list)
    # 참이면 고유 이름 후보(굵게 쓴 말·참고문헌 제목)를 가린 글에서 찾는다(V94) — 대장 핵심어는 늘 가린다
    mask_names: bool = False
    override: bool = False
    layer: str = ""
    _rx: re.Pattern | None = PrivateAttr(default=None)
    _unless: re.Pattern | None = PrivateAttr(default=None)

    @field_validator("level", mode="before")
    @classmethod
    def _norm_level(cls, v):
        return _level(v, STYLE_LEVELS)

    def model_post_init(self, __context) -> None:
        try:
            self._rx = re.compile(self.pattern if self.regex else re.escape(self.pattern))
            self._unless = re.compile(self.unless) if self.unless else None
        except re.error as e:
            raise ValueError(f"{self.id}: 정규식 오류 — {e}") from e

    def find(self, text: str) -> list[str]:
        """text에서 이 꼴에 걸린 글 조각들(겹치지 않게, 나온 순서)."""
        out = []
        for m in self._rx.finditer(text):
            s = m.group(0)
            if self._unless is not None and self._unless.search(s):
                continue
            out.append(s)
        return out


def read_style_file(path: Path, layer: str) -> list[StyleRule]:
    data = _read_yaml(Path(path), STYLE_SCHEMA)
    return _models(data.get("rules") or [], StyleRule, Path(path), "rules", layer)


def load_style(config: ProjectConfig) -> list[StyleRule]:
    """본체 style.yaml부터 층을 겹쳐 문체 규칙 목록을 만든다(본체 순서 유지, 새 규칙은 뒤에)."""
    rules: dict[str, StyleRule] = {}
    for layer, path in _layer_files(config, STYLE_FILE, getattr(config, "style", None), True):
        for r in read_style_file(path, layer):
            if r.id in rules and not r.override:
                raise TermsError(f"{path}: 문체 규칙 {r.id!r}를 {rules[r.id].layer} 층이 이미 정의함 "
                                 "— 바꾸려면 override: true")
            rules[r.id] = r
    narration = getattr(config, "narration", None)
    return [r for r in rules.values() if narration not in r.off_in_narration]
