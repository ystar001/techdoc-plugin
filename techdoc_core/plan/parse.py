"""기획서.md → `PlanDoc` 결정적 파서 (v1.12-p1, 결정 E24, 설계 노트 2.2~2.5절).

읽는 꼴은 세 가지뿐이다.
- 이름 붙은 줄 `- 라벨: 값`(값 없이 `- 라벨:` 아래 들여 쓴 `  - 항목`은 목록)
- 표(`| 머리 | … |` + 구분 줄) — 첫 머리 칸으로 어떤 표인지 가린다
- 소제목 `### …`(장 구성의 장, 판 기획의 판)
`>`로 시작하는 안내 줄과 HTML 주석은 읽지 않는다. 그 밖의 줄·모르는 라벨·모르는 표·모르는 절은
조용히 버리지 않고 `PlanParseWarning`으로 알린다. 무조건 필수인 절의 제목이 없으면
`PlanParseError(section_id)`로 멈춘다. 조건부 절(덱·판)과 칸의 빈 값은 막지 않는다 — 완전성 검사
(qc V101~V103)의 몫이다. LLM 0회, 같은 입력 → 같은 모델.
"""
from __future__ import annotations

import json
import re
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from techdoc_core.bundles.loader import core_bundle_dir
from techdoc_core.plan.hashing import text_sha256
from techdoc_core.plan.model import (
    KINDS,
    PLAN_SCHEMA,
    QA,
    Chapter,
    Claim,
    ColorMeaning,
    Deck,
    DeckHow,
    DeckLook,
    DeckPurpose,
    DeckWell,
    DeckWhat,
    Design,
    Edition,
    Evidence,
    FlowItem,
    Format,
    HistoryEntry,
    Manuscript,
    Message,
    Omit,
    OpenQuestion,
    ParseNote,
    PlanDoc,
    Prelim,
    Purpose,
    Quality,
    Question,
    Reader,
    Research,
    Reveal,
    Review,
    Risk,
    Scope,
    ScopeOut,
    SlidePlan,
    SlideVisual,
    Style,
    Term,
    Visual,
)

PLAN_DIR = core_bundle_dir() / "plan"
PLAN_TEMPLATE = PLAN_DIR / "plan_template.md"
SECTIONS_FILE = PLAN_DIR / "sections.yaml"
SECTIONS_SCHEMA = "techdoc-plan-sections/1"
USAGES_FILE = core_bundle_dir() / "deck" / "usages.yaml"
USAGES_SCHEMA = "techdoc-deck-usages/1"


class PlanParseError(ValueError):
    """기획서를 모델로 만들 수 없음 — 필수 절 누락·절 중복·머리말(제목·종류) 오류."""

    def __init__(self, section_id: str, message: str):
        self.section_id = section_id
        super().__init__(f"기획서 [{section_id}] {message}")


class PlanParseWarning(UserWarning):
    """읽지 못하고 넘긴 것 — 모르는 절·라벨·표·줄, 읽지 못한 값."""


@dataclass(frozen=True)
class SectionSpec:
    id: str
    title: str
    required: bool
    when: str | None = None
    alt_title: str | None = None
    alt_when: str | None = None
    filled: str = ""


@lru_cache(maxsize=4)
def _load_specs(path: str) -> tuple[SectionSpec, ...]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != SECTIONS_SCHEMA or data.get("plan_schema") != PLAN_SCHEMA:
        raise ValueError(f"{path}: schema는 {SECTIONS_SCHEMA}·plan_schema는 {PLAN_SCHEMA}여야 함")
    return tuple(SectionSpec(**s) for s in data["sections"])


def load_section_specs(path: str | Path | None = None) -> list[SectionSpec]:
    """`bundles/core/plan/sections.yaml`의 절 정의(순서 그대로)."""
    return list(_load_specs(str(path or SECTIONS_FILE)))


@lru_cache(maxsize=4)
def _load_usages(path: str) -> tuple[tuple[str, dict], ...]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != USAGES_SCHEMA:
        raise ValueError(f"{path}: schema는 {USAGES_SCHEMA}여야 함")
    return tuple((str(k), dict(v or {})) for k, v in (data.get("usages") or {}).items())


def load_deck_usages(path: str | Path | None = None) -> dict[str, dict]:
    """`bundles/core/deck/usages.yaml`의 쓰임새 기본 틀 {키: 안내}(파일 순서) — 안내만, 상한 아님(E25)."""
    return {k: dict(v) for k, v in _load_usages(str(path or USAGES_FILE))}


# ── 본문 조각 ──

@dataclass
class _Item:
    label: str | None
    value: str
    children: list[str]
    line: int

    def values(self) -> list[str]:
        """`- 라벨: 값`의 값과 아래 목록을 한 목록으로."""
        return ([self.value] if self.value else []) + self.children


@dataclass
class _Table:
    headers: list[str]
    rows: list[tuple[int, list[str]]]  # (행 번호, 칸들)
    line: int


@dataclass
class _Body:
    items: list[_Item] = field(default_factory=list)
    tables: list[_Table] = field(default_factory=list)
    stray: list[tuple[int, str]] = field(default_factory=list)


_BULLET = re.compile(r"^[-*+]\s+(.*)$")
_CHILD = re.compile(r"^[ \t]+[-*+]\s+(.*)$")
# 전각 쌍점·쉼표·반각 대시도 받는다(편집기·입력기 차이) — 글자는 코드 번호로 적는다
_FW_COLON, _FW_COMMA, _EN_DASH = chr(0xFF1A), chr(0xFF0C), chr(0x2013)
_LABEL = re.compile(rf"^([^:{_FW_COLON}|]{{1,40}}?)\s*[:{_FW_COLON}]\s*(.*)$")
_SEP_ROW = re.compile(r"^\|?[\s:|-]+\|?$")
_NUM_PREFIX = re.compile(r"^\d+\s*[.)]\s*")
_EMPTY = {"", "-", "—", _EN_DASH}
# 인터뷰 지시문이 칸 끝·표 아래에 붙이라는 출처 표지 줄 — 「사용자 답(2026-12-03)」(+ 「— 명령 인자」·「: 「인용」」)
_USER_ANSWER_LINE = re.compile(r"^(?:[-*+]\s+)?\(?사용자 답\(\d{4}-\d{2}-\d{2}\)")
_LIST_SEP = re.compile(rf"[,{_FW_COMMA}、·;]")
_ID_SEP = re.compile(rf"[,{_FW_COMMA}、·;\s]+")


def _key(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


def _cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", inner)]


def _body(lines: list[tuple[int, str]]) -> _Body:
    body = _Body()
    i = 0
    while i < len(lines):
        no, s = lines[i]
        st = s.strip()
        if not st or st.startswith(">") or _USER_ANSWER_LINE.match(st):
            i += 1  # 안내 줄·인터뷰 답 출처 표지(「사용자 답(YYYY-MM-DD)」 줄, 검증 V-28)는 값이 아니다
            continue
        if st.startswith("|"):
            block = []
            while i < len(lines) and lines[i][1].strip().startswith("|"):
                block.append(lines[i][1])
                i += 1
            headers = _cells(block[0])
            numbered = list(enumerate(block[1:], start=no + 1))
            if numbered and _SEP_ROW.match(numbered[0][1].strip()):
                numbered = numbered[1:]
            rows = [(ln, _cells(r)) for ln, r in numbered]
            body.tables.append(_Table(headers, [(ln, r) for ln, r in rows if any(r)], no))
            continue
        m = _BULLET.match(s)
        if m:
            text = m.group(1).strip()
            lm = _LABEL.match(text)
            item = _Item(lm.group(1).strip(), lm.group(2).strip(), [], no) if lm else \
                _Item(None, text, [], no)
            i += 1
            while i < len(lines) and lines[i][1].strip() and lines[i][1][:1] in (" ", "\t"):
                cm = _CHILD.match(lines[i][1])
                if cm:
                    item.children.append(cm.group(1).strip())
                elif item.children:
                    item.children[-1] += " " + lines[i][1].strip()
                else:
                    item.value = (item.value + " " + lines[i][1].strip()).strip()
                i += 1
            body.items.append(item)
            continue
        body.stray.append((no, st))
        i += 1
    return body


# ── 값 읽기 ──

_TRUE = {"예", "네", "yes", "y", "true", "o", "확인", "동의", "확인함"}
_FALSE = {"아니오", "아니요", "no", "n", "false", "x"}
_DIST = {"원본": "original", "배포본": "release", "original": "original", "release": "release"}


def _split(s: str) -> list[str]:
    if s.strip() in _EMPTY:
        return []
    return [x.strip() for x in _LIST_SEP.split(s) if x.strip()]


def _ids(s: str) -> list[str]:
    if s.strip() in _EMPTY:
        return []
    return [x for x in _ID_SEP.split(s) if x]


class _Ctx:
    """한 절을 읽는 동안의 알림 창구 — 알림은 공유 목록(`PlanDoc.parse_warnings`)에 모두 남고,
    파이썬 경고로도 낸다(경고 필터가 같은 문구를 한 번만 보여 줘도 목록에는 빠짐없이 남음)."""

    def __init__(self, where: str, notes: list[ParseNote]):
        self.where = where
        self.notes = notes

    def warn(self, msg: str, line: int | None = None, code: str = "unread") -> None:
        self.notes.append(ParseNote(line=line, section=self.where, code=code, message=msg))
        at = f" {line}행" if line else ""
        warnings.warn(f"기획서 「{self.where}」{at}: {msg}", PlanParseWarning, stacklevel=4)

    def bool(self, s: str, line: int) -> bool:
        v = s.strip().lower()
        if v in _TRUE:
            return True
        if v not in _FALSE and v not in _EMPTY:
            self.warn(f"예/아니오로 읽지 못함 → 아니오로 둠: {s!r}", line, code="bad_value")
        return False

    def int(self, s: str, line: int) -> int | None:
        v = s.strip()
        if v in _EMPTY:
            return None
        m = re.fullmatch(r"(?:rev\.?\s*)?(\d+)\s*(?:분|판|건|개)?", v, flags=re.I)
        if not m:
            self.warn(f"숫자로 읽지 못함 → 빈 값으로 둠: {s!r}", line, code="bad_value")
            return None
        return int(m.group(1))

    def stray(self, body: _Body) -> None:
        for no, text in body.stray:
            self.warn(f"읽지 않은 줄: {text!r}", no)

    def labels(self, body: _Body, known: dict[str, str]) -> dict[str, _Item]:
        """`- 라벨: 값` → {필드: 줄}. 모르는 라벨·라벨 없는 줄은 알림."""
        out: dict[str, _Item] = {}
        table = {_key(k): v for k, v in known.items()}
        for it in body.items:
            name = table.get(_key(it.label)) if it.label else None
            if name is None:
                self.warn(f"모르는 줄: {(it.label or it.value)!r}", it.line, code="unknown_label")
                continue
            if name in out:
                self.warn(f"「{it.label}」이 두 번 나옴 — 뒤의 것을 씀", it.line, code="duplicate")
            out[name] = it
        return out

    def tables(self, body: _Body, known: dict[str, tuple[str, dict[str, str]]]
               ) -> dict[str, list[dict[str, tuple[str, int]]]]:
        """첫 머리 칸으로 표를 가려 {표 이름: [{필드: (칸 값, 행)}]}."""
        out: dict[str, list[dict[str, tuple[str, int]]]] = {}
        table = {_key(k): v for k, v in known.items()}
        for t in body.tables:
            hit = table.get(_key(t.headers[0])) if t.headers else None
            if hit is None:
                self.warn(f"모르는 표: 머리 {t.headers!r}", t.line, code="unknown_table")
                continue
            name, cols = hit
            colmap = {_key(k): v for k, v in cols.items()}
            fields = []
            for h in t.headers:
                f = colmap.get(_key(h))
                if f is None:
                    self.warn(f"표 「{t.headers[0]}」의 모르는 칸: {h!r}", t.line, code="unknown_column")
                fields.append(f)
            rows = out.setdefault(name, [])
            for ln, row in t.rows:
                if len(row) != len(fields):
                    # 칸이 모자라거나 남으면(이스케이프 안 한 `|`·빠진 칸) 값이 옆 칸으로 밀렸을 수 있다 —
                    # 어느 칸에도 넣지 않고 빈 행으로 남겨 완전성 검사가 빈 칸으로 막게 한다
                    self.warn(f"표 「{t.headers[0]}」의 칸 수 {len(row)}개가 머리 {len(fields)}개와 "
                              f"다름 — 이 행의 값을 읽지 않음(칸 안의 `|`는 `\\|`로 씀)", ln,
                              code="malformed_row")
                    rows.append({f: ("", ln) for f in fields if f})
                    continue
                rows.append({f: (row[j], ln) for j, f in enumerate(fields) if f})
        return out


def _v(rec: dict[str, tuple[str, int]], name: str) -> str:
    return rec.get(name, ("", 0))[0]


def _ln(rec: dict[str, tuple[str, int]]) -> int:
    return next(iter(rec.values()), ("", 0))[1]


# ── 절마다 ──

def _purpose(body: _Body, cx: _Ctx) -> dict:
    lb = cx.labels(body, {"목적": "goal", "할 수 있게 될 것": "reader_can"})
    goal = lb["goal"].values() if "goal" in lb else []
    return {"purpose": Purpose(goal=" ".join(goal),
                               reader_can=lb["reader_can"].values() if "reader_can" in lb else [])}


def _readers(body: _Body, cx: _Ctx) -> dict:
    cx.labels(body, {})
    tb = cx.tables(body, {"독자": ("r", {"독자": "who", "사전 지식": "prior", "수준": "level"})})
    return {"readers": [Reader(who=_v(r, "who"), prior=_v(r, "prior"), level=_v(r, "level"))
                        for r in tb.get("r", [])]}


def _formats(body: _Body, cx: _Ctx) -> dict:
    cx.labels(body, {})
    tb = cx.tables(body, {"형식": ("f", {"형식": "media", "수준": "levels", "방식": "dist"})})
    return {"formats": [Format(media=_v(r, "media"), levels=_ids(_v(r, "levels")),
                               distribution=[_DIST.get(_key(d), d) for d in _split(_v(r, "dist"))])
                        for r in tb.get("f", [])]}


def _messages(body: _Body, cx: _Ctx) -> dict:
    out = []
    for it in body.items:
        if it.label and re.fullmatch(r"M\d+", it.label.strip()):
            out.append(Message(id=it.label.strip(), text=" ".join(it.values())))
        else:
            cx.warn(f"메시지는 `- M1: 문장` 꼴로 씀: {(it.label or it.value)!r}", it.line, code="unknown_label")
    cx.tables(body, {})
    return {"messages": out}


def _scope(body: _Body, cx: _Ctx) -> dict:
    lb = cx.labels(body, {"다루는 것": "in"})
    tb = cx.tables(body, {"다루지 않는 것": ("o", {"다루지 않는 것": "item", "이유": "why"})})
    return {"scope": Scope(in_=lb["in"].values() if "in" in lb else [],
                           out=[ScopeOut(item=_v(r, "item"), why=_v(r, "why"))
                                for r in tb.get("o", [])])}


_CHAPTER_HEAD = re.compile(r"^([A-Za-z]+\d+)\s*[.)]?\s+(.+)$")


def _chapter(head: str, body: _Body, cx: _Ctx, line: int) -> Chapter:
    m = _CHAPTER_HEAD.match(head)
    if m:
        cid, title = m.group(1), m.group(2).strip()
    else:
        cx.warn(f"장 소제목은 `### C1. 장 제목` 꼴로 씀 — id 없음: {head!r}", line, code="bad_value")
        cid, title = "", head
    lb = cx.labels(body, {"메시지": "msg", "주장": "claim", "시각 없음 이유": "none"})
    tb = cx.tables(body, {
        "필요한 근거": ("e", {"필요한 근거": "need", "질문": "q", "출처 유형": "src"}),
        "id": ("v", {"id": "id", "종류": "kind", "보여 주는 것": "shows",
                     "독자가 이해하게 되는 것": "understands", "자료 출처": "data"}),
    })
    visuals = [Visual(id=_v(r, "id"), kind=_v(r, "kind"), shows=_v(r, "shows"),
                      reader_understands=_v(r, "understands"), data_from=_v(r, "data"))
               for r in tb.get("v", [])]
    if "none" in lb:
        why = " ".join(lb["none"].values()).strip()
        if why:
            visuals.append(Visual(kind="none", none_why=why))
        else:
            # 이유 없는 「시각 없음」은 시각 계획으로 세지 않는다(빈 칸이 계획 1건으로 통과하지 않게)
            cx.warn("`시각 없음 이유:`가 비어 있음 — 시각 계획으로 세지 않음", lb["none"].line,
                    code="empty_value")
    return Chapter(
        id=cid, title=title,
        message_ids=_ids(" ".join(lb["msg"].values())) if "msg" in lb else [],
        claim=" ".join(lb["claim"].values()) if "claim" in lb else "",
        evidence=[Evidence(need=_v(r, "need"), question_ids=_ids(_v(r, "q")),
                           source_types=_split(_v(r, "src"))) for r in tb.get("e", [])],
        visuals=visuals,
    )


def _research(body: _Body, cx: _Ctx) -> dict:
    lb = cx.labels(body, {"알려진 공백": "gaps"})
    tb = cx.tables(body, {
        "id": ("q", {"id": "id", "질문": "q", "장": "ch", "출처 유형": "src"}),
        "질문": ("p", {"질문": "qid", "실현 가능": "feasible", "메모": "note"}),
    })
    return {"research": Research(
        questions=[Question(id=_v(r, "id"), q=_v(r, "q"), chapter_ids=_ids(_v(r, "ch")),
                            source_types=_split(_v(r, "src"))) for r in tb.get("q", [])],
        prelim=[Prelim(question_id=_v(r, "qid"), feasible=_v(r, "feasible"), note=_v(r, "note"))
                for r in tb.get("p", [])],
        gaps=lb["gaps"].values() if "gaps" in lb else [],
    )}


def _style(body: _Body, cx: _Ctx) -> dict:
    lb = cx.labels(body, {"서술 형식": "form", "쉬운 평서문 확인": "ack"})
    tb = cx.tables(body, {"용어": ("t", {"용어": "term", "뜻": "meaning", "버릴 동의어": "rej"})})
    ack = lb.get("ack")
    return {"style": Style(
        form=lb["form"].value if "form" in lb else "",
        plain_korean_ack=cx.bool(ack.value, ack.line) if ack else False,
        terms=[Term(term=_v(r, "term"), meaning=_v(r, "meaning"), rejected=_split(_v(r, "rej")))
               for r in tb.get("t", [])],
    )}


def _design(body: _Body, cx: _Ctx) -> dict:
    names = {"표지 개념": "cover_concept", "톤": "tone", "테마": "theme", "쪽 밀도": "density",
             "그림 양식": "figure_style"}
    lb = cx.labels(body, names)
    cx.tables(body, {})
    return {"design": Design(**{f: " ".join(it.values()) for f, it in lb.items()})}


def _quality(body: _Body, cx: _Ctx) -> dict:
    # 틀은 쉬운 말(「최우선 규칙」「검사」)로 쓰고, 옛 이름(P0·게이트)도 받는다
    lb = cx.labels(body, {"최우선 규칙 확인": "ack", "P0 확인": "ack",
                          "검사 집행 수준": "gate", "게이트 집행 수준": "gate",
                          "완료 조건": "done"})
    cx.tables(body, {})
    ack = lb.get("ack")
    return {"quality": Quality(
        p0_ack=cx.bool(ack.value, ack.line) if ack else False,
        gate_level=lb["gate"].value if "gate" in lb else "",
        done_when=lb["done"].values() if "done" in lb else [],
    )}


def _risks(body: _Body, cx: _Ctx) -> dict:
    cx.labels(body, {})
    tb = cx.tables(body, {"위험": ("r", {"위험": "risk", "대응": "response"}),
                          "물을 질문": ("q", {"물을 질문": "q", "답": "answer"})})
    return {
        "risks": [Risk(risk=_v(r, "risk"), response=_v(r, "response")) for r in tb.get("r", [])],
        "questions": [OpenQuestion(q=_v(r, "q"),
                                   answer=None if _v(r, "answer") in _EMPTY else _v(r, "answer"))
                      for r in tb.get("q", [])],
    }


def _reviews(body: _Body, cx: _Ctx) -> dict:
    cx.labels(body, {})
    tb = cx.tables(body, {"관점": ("r", {"관점": "p", "판정": "verdict", "반드시 미해결": "open"})})
    return {"reviews": [Review(perspective=_v(r, "p"), verdict=_v(r, "verdict"),
                               must_open=cx.int(_v(r, "open"), _ln(r))) for r in tb.get("r", [])]}


def _history(body: _Body, cx: _Ctx) -> dict:
    cx.labels(body, {})
    tb = cx.tables(body, {"판": ("h", {"판": "rev", "날짜": "date", "바뀐 것": "change",
                                       "사유": "why"})})
    return {"history": [HistoryEntry(rev=cx.int(_v(r, "rev"), _ln(r)), date=_v(r, "date"),
                                     change=_v(r, "change"), why=_v(r, "why"))
                        for r in tb.get("h", [])]}


# ── 덱 절 다섯 칸 (v1.12-h0, 결정 E25) — `## 14. 덱 기획` 아래 `### 1. 목적` … `### 5. 질문과 답변` ──

DECK_COLUMNS = ("purpose", "what", "how", "well", "qa")
# 소제목(번호·괄호 풀이는 떼고 비교) → 칸
_DECK_SUBS = {"목적": "purpose", "무엇을": "what", "어떻게": "how", "잘": "well",
              "질문과답변": "qa", "준비된질문과답변": "qa"}
_FW_LP, _FW_RP = chr(0xFF08), chr(0xFF09)  # 전각 괄호
_PAREN = re.compile(rf"[({_FW_LP}][^){_FW_RP}]*[){_FW_RP}]")
# 차례 칸(시선 순서·드러내는 순서)은 쉼표·가운뎃점 말고 화살표도 받는다
_SEQ_SEP = re.compile(rf"[,{_FW_COMMA}、·;→]|->")


def _seq(s: str) -> list[str]:
    if s.strip() in _EMPTY:
        return []
    return [x.strip() for x in _SEQ_SEP.split(s) if x.strip()]


def _cell(s: str) -> str:
    return "" if s.strip() in _EMPTY else s.strip()


def _deck_sub_key(head: str) -> str | None:
    return _DECK_SUBS.get(_key(_PAREN.sub("", _NUM_PREFIX.sub("", head))))


def _deck_purpose(body: _Body, cx: _Ctx) -> DeckPurpose:
    lb = cx.labels(body, {"청중": "audience", "청중이 지금 아는 것": "audience_now",
                          "판단 기준": "criteria", "발표 뒤 할 일": "audience_after",
                          "핵심 한 문장": "one_sentence"})
    cx.tables(body, {})
    return DeckPurpose(**{f: " ".join(it.values()) for f, it in lb.items()})


def _deck_what(body: _Body, cx: _Ctx) -> DeckWhat:
    cx.labels(body, {})
    tb = cx.tables(body, {"id": ("c", {"id": "id", "주장": "text", "근거": "ev"}),
                          "뺄 것": ("o", {"뺄 것": "item", "까닭": "why"})})
    return DeckWhat(
        claims=[Claim(id=_cell(_v(r, "id")), text=_cell(_v(r, "text")), evidence=_ids(_v(r, "ev")))
                for r in tb.get("c", [])],
        omit=[Omit(item=_cell(_v(r, "item")), why=_cell(_v(r, "why"))) for r in tb.get("o", [])])


def _deck_how(body: _Body, cx: _Ctx) -> DeckHow:
    lb = cx.labels(body, {"쓰임새": "usage", "발표 방식": "delivery", "장소": "venue",
                          "시간(분)": "min", "시간": "min", "이야기 구조": "structure",
                          "도입": "opening", "끝맺음": "closing", "발표자 노트 방침": "notes_policy"})
    tb = cx.tables(body, {"헤드라인": ("f", {"헤드라인": "headline", "메시지": "mid", "주장": "claim",
                                            "장": "cid", "시간(분)": "min", "시간": "min"})})

    def text(name: str) -> str:
        return " ".join(lb[name].values()) if name in lb else ""

    return DeckHow(
        usage=[u for v in lb["usage"].values() for u in _ids(v)] if "usage" in lb else [],
        delivery=text("delivery"), venue=text("venue"),
        minutes=cx.int(lb["min"].value, lb["min"].line) if "min" in lb else None,
        structure=[x for v in lb["structure"].values() for x in _seq(v)] if "structure" in lb else [],
        opening=text("opening"), closing=text("closing"), notes_policy=text("notes_policy"),
        flow=[FlowItem(headline=_cell(_v(r, "headline")), message_id=_cell(_v(r, "mid")),
                       claim_id=_cell(_v(r, "claim")), chapter_id=_cell(_v(r, "cid")),
                       minutes=cx.int(_v(r, "min"), _ln(r)))
              for r in tb.get("f", [])])


def _deck_well(body: _Body, cx: _Ctx) -> DeckWell:
    lb = cx.labels(body, {"되풀이 모티프": "motif", "모티프": "motif", "리듬": "rhythm",
                          "표지 개념": "cover_concept", "톤": "tone", "글 밀도": "density",
                          "브랜드 색": "brand"})
    tb = cx.tables(body, {
        "색": ("c", {"색": "token", "뜻": "means"}),
        "흐름": ("s", {"흐름": "idx", "역할": "role", "시선 순서": "eye", "강조": "emph",
                       "드러내는 순서": "rorder", "드러내는 까닭": "rwhy", "보여 줄 것": "shows",
                       "청중이 얻을 것": "gets", "시각 없음 이유": "none"}),
    })
    look = DeckLook(
        color_map=[ColorMeaning(token=_cell(_v(r, "token")), means=_cell(_v(r, "means")))
                   for r in tb.get("c", [])],
        brand_colors=[x for v in lb["brand"].values() for x in _split(v)] if "brand" in lb else None,
        **{f: " ".join(lb[f].values()) for f in ("motif", "rhythm", "cover_concept", "tone",
                                                  "density") if f in lb})
    slides = []
    for r in tb.get("s", []):
        order, why = _seq(_v(r, "rorder")), _cell(_v(r, "rwhy"))
        none = _cell(_v(r, "none"))
        slides.append(SlidePlan(
            flow_idx=cx.int(_v(r, "idx"), _ln(r)), role=_cell(_v(r, "role")),
            eye_order=_seq(_v(r, "eye")), emphasis=_cell(_v(r, "emph")),
            reveal=Reveal(order=order, why=why) if (order or why) else None,
            visual=SlideVisual(shows=_cell(_v(r, "shows")), audience_gets=_cell(_v(r, "gets")),
                               none_why=none or None)))
    return DeckWell(deck=look, slides=slides)


def _deck_qa(body: _Body, cx: _Ctx) -> list[QA]:
    cx.labels(body, {})
    tb = cx.tables(body, {"예상 질문": ("q", {"예상 질문": "q", "답 요지": "answer", "근거": "ev",
                                              "백업 장": "backup"})})
    return [QA(q=_cell(_v(r, "q")), answer=_cell(_v(r, "answer")), evidence=_ids(_v(r, "ev")),
               backup_slide=_cell(_v(r, "backup")) or None) for r in tb.get("q", [])]


_DECK_READERS: dict[str, Callable[[_Body, _Ctx], object]] = {
    "purpose": _deck_purpose, "what": _deck_what, "how": _deck_how, "well": _deck_well,
    "qa": _deck_qa,
}


def _deck(body: _Body, subs: list, cx: _Ctx) -> Deck:
    """덱 절 — 다섯 칸 소제목마다 읽는다. 소제목 밖 줄·모르는 소제목·두 번 나온 칸은 알림."""
    if body.items or body.tables:
        cx.warn("덱 기획은 `### 1. 목적` … `### 5. 질문과 답변` 소제목 아래에 쓴다 — 소제목 밖 줄을 읽지 않음",
                (body.items[0].line if body.items else body.tables[0].line), code="unread")
    got: dict[str, object] = {}
    for sub in subs:
        key = _deck_sub_key(sub.head)
        sb = _body(sub.lines)
        cx.stray(sb)
        if key is None:
            cx.warn(f"모르는 덱 기획 칸: {sub.head!r} — 목적·무엇을·어떻게·잘·질문과 답변 가운데 하나",
                    sub.line, code="unknown_section")
            continue
        if key in got:
            cx.warn(f"덱 기획 칸 「{sub.head}」이 두 번 나옴 — 뒤의 것을 씀", sub.line, code="duplicate")
        got[key] = _DECK_READERS[key](sb, cx)
    return Deck(**got)


def _edition(body: _Body, cx: _Ctx) -> Edition:
    lb = cx.labels(body, {"독자": "reader", "얻을 것": "gain", "깊이": "depth",
                          "메시지": "msg", "돌려보낼 자리": "back"})
    cx.tables(body, {})

    def text(name: str) -> str:
        return " ".join(lb[name].values()) if name in lb else ""

    return Edition(reader=text("reader"), gain=text("gain"), depth=text("depth"),
                   message_ids=_ids(text("msg")), back_link=text("back"))


_FLAT: dict[str, Callable[[_Body, _Ctx], dict]] = {
    "purpose": _purpose, "readers": _readers, "formats": _formats, "messages": _messages,
    "scope": _scope, "research": _research, "style": _style, "design": _design,
    "quality": _quality, "risks": _risks, "reviews": _reviews, "history": _history,
}


# ── 문서 ──

@dataclass
class _Section:
    head: str
    line: int
    lines: list[tuple[int, str]] = field(default_factory=list)
    subs: list[_Section] = field(default_factory=list)


def _split_sections(text: str) -> tuple[list[tuple[int, str]], list[_Section], str | None, int]:
    # 주석은 줄 수를 지키며 지운다(행 번호가 어긋나지 않게)
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    header: list[tuple[int, str]] = []
    sections: list[_Section] = []
    title, title_line = None, 0
    in_fence = False
    for no, line in enumerate(text.split("\n"), start=1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            sections.append(_Section(line[3:].strip(), no))
            continue
        if not in_fence and line.startswith("### ") and sections:
            sections[-1].subs.append(_Section(line[4:].strip(), no))
            continue
        if not in_fence and line.startswith("# ") and title is None and not sections:
            title, title_line = line[2:].strip(), no
            continue
        target = (sections[-1].subs[-1].lines if sections and sections[-1].subs
                  else sections[-1].lines if sections else header)
        target.append((no, line))
    return header, sections, title, title_line


def _match(head: str, specs: list[SectionSpec]) -> tuple[SectionSpec, bool] | None:
    k = _key(_NUM_PREFIX.sub("", head))
    for s in specs:
        if _key(s.title) == k:
            return s, False
        if s.alt_title and _key(s.alt_title) == k:
            return s, True
    return None


def _when_holds(cond: str | None, kind: str) -> bool:
    """`alt_when` 조건(지금은 `kind=<값>` 꼴만) — 모르는 꼴은 거짓으로 보아 알린다."""
    if not cond:
        return True
    key, _, val = cond.partition("=")
    return key.strip() == "kind" and kind == val.strip()


def parse_plan_md(text: str, specs: list[SectionSpec] | None = None) -> PlanDoc:
    """기획서.md 글 → `PlanDoc`. 필수 절 누락은 `PlanParseError`.

    읽지 못하고 넘긴 것은 모두 `PlanDoc.parse_warnings`(행·절·코드·문구)에 남고 `PlanParseWarning`으로도
    낸다. 코드 `malformed_row`(칸 수가 머리와 다른 표 행 — 값을 읽지 않음)는 값이 밀렸을 수 있다는 뜻이라
    완전성 검사가 막음으로 다루기를 권한다.
    """
    specs = specs or load_section_specs()
    source_sha = text_sha256(text)
    text = text.removeprefix(chr(0xFEFF)).replace("\r\n", "\n").replace("\r", "\n")
    header, sections, title, _ = _split_sections(text)
    if not title:
        raise PlanParseError("title", "맨 앞에 `# 문서 제목` 줄이 없음")

    notes: list[ParseNote] = []
    hx = _Ctx("머리말", notes)
    hb = _body(header)
    hx.stray(hb)
    hl = hx.labels(hb, {"기획서 형식": "schema", "종류": "kind"})
    if "schema" in hl and hl["schema"].value != PLAN_SCHEMA:
        raise PlanParseError("header", f"기획서 형식은 {PLAN_SCHEMA}여야 함: {hl['schema'].value!r}")
    if "schema" not in hl:
        hx.warn(f"`- 기획서 형식: {PLAN_SCHEMA}` 줄이 없음 — {PLAN_SCHEMA}로 읽음", code="header")
    kind = hl["kind"].value if "kind" in hl else ""
    if kind not in KINDS:
        raise PlanParseError("header", f"`- 종류:`는 {'·'.join(KINDS)} 가운데 하나여야 함: {kind!r}")

    data: dict = {"title": title, "kind": kind, "source_sha256": source_sha}
    seen: dict[str, int] = {}
    order = [s.id for s in specs]
    last = -1
    for sec in sections:
        hit = _match(sec.head, specs)
        if hit is None:
            _Ctx(sec.head, notes).warn("모르는 절 — 읽지 않음(절 제목은 sections.yaml을 따름)",
                                       sec.line, code="unknown_section")
            continue
        spec, alt = hit
        if spec.id in seen:
            raise PlanParseError(spec.id, f"「{spec.title}」 절이 두 번 나옴({seen[spec.id]}행·{sec.line}행)")
        seen[spec.id] = sec.line
        cx = _Ctx(spec.alt_title if alt else spec.title, notes)
        if alt and not _when_holds(spec.alt_when, kind):
            cx.warn(f"「{spec.alt_title}」은 {spec.alt_when}일 때 쓰는 제목 — 지금 종류는 {kind}",
                    sec.line, code="alt_title")
        idx = order.index(spec.id)
        if idx < last:
            cx.warn("절 순서가 sections.yaml과 다름", sec.line, code="order")
        last = max(last, idx)
        body = _body(sec.lines)
        cx.stray(body)
        if spec.id == "chapters" and alt:
            lb = cx.labels(body, {"원고 위치": "src", "진단": "facts"})
            cx.tables(body, {})
            data["manuscript"] = Manuscript(
                source=" ".join(lb["src"].values()) if "src" in lb else "",
                facts=lb["facts"].values() if "facts" in lb else [])
            for sub in sec.subs:
                cx.warn(f"소제목을 읽지 않음: {sub.head!r}", sub.line)
        elif spec.id == "chapters":
            cx.labels(body, {})
            cx.tables(body, {})
            chapters = []
            for sub in sec.subs:
                sb = _body(sub.lines)
                cx.stray(sb)
                chapters.append(_chapter(sub.head, sb, cx, sub.line))
            data["chapters"] = chapters
        elif spec.id == "deck":
            data["deck"] = _deck(body, sec.subs, cx)
        elif spec.id == "editions":
            cx.labels(body, {})
            cx.tables(body, {})
            editions: dict[str, Edition] = {}
            for sub in sec.subs:
                sb = _body(sub.lines)
                cx.stray(sb)
                level = sub.head.strip()
                if level in editions:
                    cx.warn(f"판 「{level}」이 두 번 나옴 — 뒤의 것을 씀", sub.line, code="duplicate")
                editions[level] = _edition(sb, cx)
            data["editions"] = editions
        else:
            for sub in sec.subs:
                cx.warn(f"이 절에는 소제목을 쓰지 않음 — 읽지 않음: {sub.head!r}", sub.line)
            data.update(_FLAT[spec.id](body, cx))

    for spec in specs:
        if spec.required and spec.when is None and spec.id not in seen:
            raise PlanParseError(spec.id, f"필수 절 「{spec.title}」이 없음")

    revs = [h.rev for h in data.get("history", []) if h.rev is not None]
    data["revision"] = max(revs) if revs else 0
    data["parse_warnings"] = notes
    return PlanDoc.model_validate(data)


def plan_json_bytes(plan: PlanDoc) -> bytes:
    """`plan.json` 바이트 — 키 정렬·`\\n`·시각 없음(같은 기획서 → 같은 바이트)."""
    dumped = plan.model_dump(mode="json", by_alias=True)
    return (json.dumps(dumped, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_plan_json(md_path: str | Path, out_path: str | Path) -> PlanDoc:
    """기획서.md를 읽어 `plan.json`을 쓰고 모델을 돌려준다."""
    plan = parse_plan_md(Path(md_path).read_bytes().decode("utf-8"))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(plan_json_bytes(plan))
    return plan
