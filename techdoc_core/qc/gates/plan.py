"""기획서 완전성 게이트 V101~V103 (v1.12-p2, 결정 E24 「기획 우선」).

입력은 `<out>/plan/기획서.md`를 결정적 파서로 읽은 `PlanDoc`(`DocModel.plan`)이다. 기획서가 없으면
대상 없음(no-target) — 단계 거부(「기획서 없음」)는 `plan_gate`가 따로 한다. 좋은 기획인지는 다관점 검토가
보고, 이 게이트는 형식·연결만 본다(설계 노트 4절 ④). LLM 0회.

- **V101 필수 항목** — 노트 2.2 표의 「찼다」 기준, 자리표시·`[추정]`(사전 `dicts/plan_placeholders.json`),
  물을 질문의 답 빈 칸, 메시지 0개 막음·3~7개 밖 경고(자르지 않는다 — 「묶기 권장」 안내만, P0-02).
  파서 알림 가운데 필수 절의 `malformed_row`(칸이 밀린 행)·`empty_value`(빈 값)는 막음, 그 밖의 알림은 경고.
- **V102 연결** — 노트 2.4: 메시지 ↔ 장, 장 ↔ 근거 ↔ 조사 질문, 장 ↔ 시각 계획(「보여 주는 것」과 「독자가
  이해하게 되는 것」 둘 다, `시각 없음`은 이유 + 디자이너 관점 검토 동의), 예비 조사 `no` 장의 처리.
- **V103 변형 일관** — 독자 수준 ⊆ 형식 수준, 종류 ↔ 덱 형식, 덱 형식 ⇒ 덱 절(청중·분·흐름, 모든 메시지가
  흐름에), 일반용·요약본 ⇒ 판 절(그 수준 키), 「이해」 칸이 V95 배치 표지어뿐이면 경고(요구 R6-2 앞당김).

덱 절 다섯 칸(v1.12-h0, 결정 E25 — 목적·무엇을·어떻게·잘·질문과 답변, 지적 위치 `기획서:덱 기획/<칸>`):
V101 칸 채움(드러내기는 까닭 필수, 뺄 것 빔 경고, 12절 판정 「반대」 막음) · V102 주장↔근거·흐름↔주장·장 계획↔흐름·
시각 두 칸, 설득 쓰임새 질문 3개 미만 경고 · V103 쓰임새 키(`bundles/core/deck/usages.yaml`) 막음, 명사형 헤드라인
(`dicts/deck_headline.json`)·구조 차례·발표용/읽기용 섞임 경고. 쓰임새 틀은 안내만 — 상한 아님(P0-02).
장 역할 값은 h1d 역할 패턴 묶음(`roles.yaml`)이 생기면 그 키로 대조한다 — 지금은 빈 칸만 본다.

경고는 알림 지적(`kind=advisory`)으로 낸다 — 알림만 있는 행은 엔진이 경고로 낮춰 막지 않는다.
지적 위치는 `기획서:<절 제목>[/<장 id>[/<시각 id>]]`, 같은 결손이 여러 자리면 글에 대상(행 번호·칸)을 담아
(위치, 글)이 고유하다(F111). 읽지 못한 숫자(`None`)는 0으로 읽지 않는다.
"""
from __future__ import annotations

import re
import warnings
from functools import lru_cache

from techdoc_core.plan import (
    DISTRIBUTIONS,
    FEASIBLE,
    LEVELS,
    MEDIA,
    STYLE_FORMS,
    VISUAL_KINDS,
    PlanParseWarning,
    load_deck_usages,
    load_section_specs,
    parse_plan_md,
)
from techdoc_core.plan.model import OPPOSE_VERDICTS  # 「반대」 = 「반드시」 지적(E25)
from techdoc_core.qc.dicts import layers_key, load_dict
from techdoc_core.qc.gates.captions import _v95_judge, _v95_words
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import ADVISORY_KIND, Finding, GateOutput, Sample, gate, sample_model

MESSAGE_RANGE = (3, 7)  # 권장 범위 — 밖이면 경고만(상한으로 자르지 않음)
REQUIRED_PERSPECTIVES = ("독자", "분야 전문가", "편집자", "디자이너")
AUDIENCE_PERSPECTIVE = "청중"  # 덱 형식이 있으면 더함
DESIGNER = "디자이너"
# 디자이너 관점 「동의」로 보는 판정 값(빈칸·대소문자 무시)
AGREE_VERDICTS = frozenset({"동의", "통과", "승인", "agree", "pass", "ok", "approved"})
BLOCKING_NOTES = frozenset({"malformed_row", "empty_value"})  # 필수 절에서 나면 막음(p1 리뷰)
# 덱 절 다섯 칸(E25) — 지적 위치 `기획서:덱 기획/<칸>`
DECK_COLUMN_TITLES = {"purpose": "목적", "what": "무엇을", "how": "어떻게", "well": "잘",
                      "qa": "질문과 답변"}
QA_MIN_PERSUASIVE = 3  # 설득 쓰임새의 예상 질문 권장 수 — 밖이면 경고만
HANDOUT = "handout"
EDITION_LEVELS = ("general", "summary")
BOOK_KINDS = ("book", "book+deck")
DECK_KINDS = ("deck", "book+deck")

# 자리표시를 찾는 최상위 칸 → 절 id(sections.yaml). title은 머리말
_FIELD_SECTION = {
    "purpose": "purpose", "readers": "readers", "formats": "formats", "messages": "messages",
    "scope": "scope", "chapters": "chapters", "manuscript": "chapters", "research": "research",
    "style": "style", "design": "design", "quality": "quality", "risks": "risks",
    "questions": "risks", "reviews": "reviews", "history": "history", "deck": "deck",
    "editions": "editions",
}


# ── 공통 ──

@lru_cache(maxsize=1)
def _titles() -> dict[str, tuple[str, str | None]]:
    return {s.id: (s.title, s.alt_title) for s in load_section_specs()}


def _title(sec: str, plan=None) -> str:
    title, alt = _titles().get(sec, (sec, None))
    if sec == "chapters" and plan is not None and plan.manuscript is not None and alt:
        return alt
    return title


def _loc(sec: str, *parts: str, plan=None) -> str:
    return "/".join([f"기획서:{_title(sec, plan)}", *[p for p in parts if p]])


_EMPTY_MARKS = {"", "-", "—", chr(0x2013)}  # 파서가 빈 칸으로 보는 값과 같다(표의 「-」)


def _blank(s) -> bool:
    return s is None or str(s).strip() in _EMPTY_MARKS


def _key(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "")).lower()


def _deck_needed(plan) -> bool:
    return bool(plan.deck_formats())


def _usages() -> dict[str, dict]:
    """쓰임새 기본 틀(`bundles/core/deck/usages.yaml`) — 안내만, 상한 아님."""
    return load_deck_usages()


def _persuasive(d) -> list[str]:
    """덱이 고른 쓰임새 가운데 의사결정·설득 쓰임새(usages.yaml `persuasive`)."""
    usages = _usages()
    return [u for u in d.how.usage if (usages.get(u) or {}).get("persuasive")]


def _reading_only(d) -> bool:
    """고른 쓰임새가 모두 아는 키이고 모두 발표자 없이 읽는 것(`presenter: false`)인가."""
    usages = _usages()
    return bool(d.how.usage) and all(u in usages and not (usages[u] or {}).get("presenter", True)
                                     for u in d.how.usage)


@lru_cache(maxsize=16)
def _headline_endings(layers: tuple = ()) -> tuple[str, ...]:
    """결론형 헤드라인으로 보는 끝 꼴(층 사전 `dicts/deck_headline.json`) — 결정적 꼴 대조."""
    d = load_dict("deck_headline.json", list(layers)) or {}
    return tuple(str(x) for x in (d.get("conclusion_endings") or []) if str(x)) if isinstance(d, dict) \
        else ()


_HEAD_TRAIL = re.compile(r"[\s.。…\"'」』)]+$")


def _noun_headline(text: str, endings: tuple[str, ...]) -> bool:
    """헤드라인이 결론형(서술어·물음 끝)이 아니라 명사형 제목으로 끝나는가. 사전이 없으면 판정하지 않음."""
    t = _HEAD_TRAIL.sub("", text or "")
    return bool(t) and bool(endings) and not t.endswith(endings)


BOOK_MEDIA = ("webbook", "pdf")


def _editions_needed(plan) -> list[str]:
    """판 절이 맡을 수준 — 판은 책 산출물(webbook·pdf)의 판이다(리뷰 1차 M1). 독자 수준 가운데 일반용·요약본이
    책 형식 행에 있을 때만. 덱만 만드는 기획(종류 deck)은 일반 청중이어도 판 절이 없다."""
    if plan.kind == "deck":
        return []
    book_levels = {lv for fm in plan.formats if fm.media in BOOK_MEDIA for lv in fm.levels}
    return [lv for lv in plan.levels() if lv in EDITION_LEVELS and lv in book_levels]


def _section_required(plan, section_title: str) -> bool:
    """파서 알림의 절(제목)이 지금 기획서에서 필수인가 — 조건부 절(덱·판)은 조건이 참일 때만."""
    k = _key(section_title)
    for s in load_section_specs():
        if k not in (_key(s.title), _key(s.alt_title or "")):
            continue
        if not s.required:
            return False
        if s.when is None:
            return True
        if s.when == "formats∋deck":
            return _deck_needed(plan)
        if s.when.startswith("levels∋"):
            return bool(_editions_needed(plan))
        return True
    return False


def _has_chapters(plan) -> bool:
    """장 구성으로 읽는 기획인가 — 덱만 만드는 기획의 「원고 진단」이면 장 연결 검사를 하지 않는다."""
    return not (plan.kind == "deck" and plan.manuscript is not None)


def _mentions(text: str, token: str) -> bool:
    """`C3`이 `C30`·`AC3`과 섞이지 않게 영숫자 경계로 찾는다."""
    return bool(token) and re.search(rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])",
                                     text or "") is not None


def _label(vis, j: int) -> str:
    return vis.id or f"시각 {j}"


# ── 자리표시 ──

@lru_cache(maxsize=16)
def _placeholder_re(layers: tuple = ()) -> tuple[re.Pattern | None, re.Pattern | None]:
    """(자리표시 전부, 어디서든 막는 표지 = anywhere + guess_markers)."""
    d = load_dict("plan_placeholders.json", list(layers)) or {}

    def comp(*keys: str) -> re.Pattern | None:
        items = [str(x) for k in keys for x in ((d.get(k) or []) if isinstance(d, dict) else [])
                 if str(x)]
        alts = [r"\s*".join(re.escape(p) for p in it.split()) for it in items]
        return re.compile("|".join(f"(?:{a})" for a in alts), re.I) if alts else None

    return comp("placeholders", "anywhere", "guess_markers"), comp("anywhere", "guess_markers")


# 「칸 전체가 자리표시」 판정에서 걷는 앞뒤·사이 문장부호와 빈칸(「…」·「?」는 자리표시 글자라 걷지 않음)
_CELL_PUNCT = re.compile(r"[\s.,;:!·()「」『』\"'`*_~\-—" + chr(0x2013) + r"]+")


def _placeholder_hit(text: str, ph: re.Pattern | None, strong: re.Pattern | None
                     ) -> tuple[list[str], bool]:
    """(찾은 자리표시, 막는가). 막음 = 뜻이 하나뿐인 표지가 있음 또는 칸 전체가 자리표시뿐(리뷰 1차 I2)."""
    hits = [m.group(0) for m in ph.finditer(text)] if ph is not None else []
    if not hits:
        return [], False
    if strong is not None and strong.search(text):
        return hits, True
    return hits, not _CELL_PUNCT.sub("", ph.sub("", text))


def _walk(value, path: str):
    """모델 덤프 → [(경로, 글)] — 문서 순서(목록은 1부터 센 번호)."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value, 1):
            yield from _walk(v, f"{path}[{i}]")


def _placeholder_findings(plan, layers: tuple) -> list[Finding]:
    ph, strong = _placeholder_re(layers)
    if ph is None:
        return []
    out: list[Finding] = []
    units: list[tuple[str, str, object]] = [("", "title", plan.title)]
    for field, sec in _FIELD_SECTION.items():
        val = getattr(plan, field)
        if val is None:
            continue
        if field == "chapters":
            for ch in val:
                units.append((_loc("chapters", ch.id, plan=plan), f"장 {ch.id}",
                              ch.model_dump(by_alias=True)))
            continue
        dumped = val.model_dump(by_alias=True) if hasattr(val, "model_dump") else (
            [v.model_dump(by_alias=True) for v in val] if isinstance(val, list)
            else {k: v.model_dump(by_alias=True) for k, v in val.items()})
        units.append((_loc(sec, plan=plan), field, dumped))
    for loc, root, value in units:
        for path, text in _walk(value, root):
            hits, block = _placeholder_hit(text, ph, strong)
            if not hits:
                continue
            uniq = "·".join(f"「{h}」" for h in dict.fromkeys(hits))
            where = loc or "기획서:머리말"
            if block:
                out.append(Finding(where, f"자리표시가 남음({uniq}) — {path}: {text!r}. "
                                          "모르는 것은 「물을 질문」으로 옮긴다"))
            else:  # 문장 안에 쓰인 낱말 — 자리표시인지 사람이 본다(경고)
                out.append(Finding(where, f"자리표시일 수 있는 낱말({uniq}) — {path}: {text!r}. "
                                          "정말 정하지 않은 것이면 「물을 질문」으로 옮긴다",
                                   ADVISORY_KIND))
    return out


# ── V101 ──

def _v101_sections(plan) -> list[Finding]:
    f: list[Finding] = []

    def add(sec: str, msg: str, *parts: str) -> None:
        f.append(Finding(_loc(sec, *parts, plan=plan), msg))

    # 1 목적
    if _blank(plan.purpose.goal):
        add("purpose", "목적 문장이 빈 칸")
    if not [x for x in plan.purpose.reader_can if not _blank(x)]:
        add("purpose", "「할 수 있게 될 것」이 하나도 없음")
    # 2 독자·수준
    if not plan.readers:
        add("readers", "독자가 한 행도 없음")
    for i, r in enumerate(plan.readers, 1):
        for name, label in (("who", "독자"), ("prior", "사전 지식")):
            if _blank(getattr(r, name)):
                add("readers", f"독자 {i}행 「{label}」 빈 칸")
        if r.level not in LEVELS:
            add("readers", f"독자 {i}행 수준 {r.level!r} — {'·'.join(LEVELS)} 가운데 하나")
    # 3 산출 형식·판
    if not plan.formats:
        add("formats", "형식이 한 행도 없음")
    for i, fm in enumerate(plan.formats, 1):
        if fm.media not in MEDIA:
            add("formats", f"형식 {i}행 {fm.media!r} — {'·'.join(MEDIA)} 가운데 하나")
        if not fm.levels:
            add("formats", f"형식 {i}행 수준 빈 칸")
        for lv in fm.levels:
            if lv not in LEVELS:
                add("formats", f"형식 {i}행 수준 {lv!r} — {'·'.join(LEVELS)} 가운데 하나")
        if not fm.distribution:
            add("formats", f"형식 {i}행 방식(원본·배포본) 빈 칸")
        for d in fm.distribution:
            if d not in DISTRIBUTIONS:
                add("formats", f"형식 {i}행 방식 {d!r} — 원본·배포본 가운데 하나")
    # 4 핵심 메시지 — 0개 막음, 3~7 밖은 경고(아래 _v101_message_count)
    if not plan.messages:
        add("messages", "메시지 0개 — 독자에게 남길 주장을 `- M1: 문장` 꼴로 하나 이상 쓴다")
    seen: set[str] = set()
    for m in plan.messages:
        if m.id in seen:
            add("messages", f"메시지 id {m.id}이 두 번 나옴")
        seen.add(m.id)
        if _blank(m.text):
            add("messages", f"{m.id} 문장이 빈 칸")
    # 5 범위
    if not [x for x in plan.scope.in_ if not _blank(x)]:
        add("scope", "「다루는 것」이 하나도 없음")
    if not plan.scope.out:
        add("scope", "「다루지 않는 것」이 하나도 없음")
    for i, o in enumerate(plan.scope.out, 1):
        if _blank(o.item):
            add("scope", f"다루지 않는 것 {i}행 항목 빈 칸")
        if _blank(o.why):
            add("scope", f"다루지 않는 것 {i}행 「이유」 빈 칸")
    # 6 장 구성(또는 원고 진단)
    if not _has_chapters(plan):
        if _blank(plan.manuscript.source):
            add("chapters", "원고 위치가 빈 칸")
        if not [x for x in plan.manuscript.facts if not _blank(x)]:
            add("chapters", "원고 진단(장·절·표·그림 수)이 하나도 없음")
    else:
        if not plan.chapters:
            add("chapters", "장이 하나도 없음 — `### C1. 장 제목` 꼴로 장마다 소제목")
        ids: set[str] = set()
        for j, ch in enumerate(plan.chapters, 1):
            if _blank(ch.id):
                add("chapters", f"{j}번째 장 소제목에 id가 없음(`### C1. 장 제목` 꼴) — {ch.title!r}")
            elif ch.id in ids:
                add("chapters", f"장 id {ch.id}이 두 번 나옴", ch.id)
            ids.add(ch.id)
            if _blank(ch.title):
                add("chapters", "장 제목 빈 칸", ch.id or f"장 {j}")
            if _blank(ch.claim):
                add("chapters", "「주장」 빈 칸", ch.id or f"장 {j}")
    # 7 조사 계획
    qs = plan.research.questions
    if _has_chapters(plan) and len(qs) < len(plan.chapters):
        add("research", f"조사 질문 {len(qs)}개 — 장 {len(plan.chapters)}개보다 적음(장마다 하나 이상)")
    if not qs:
        add("research", "조사 질문이 하나도 없음")
    prelim = {p.question_id: p for p in plan.research.prelim}
    for i, q in enumerate(qs, 1):
        name = q.id or f"질문 {i}행"
        if _blank(q.id):
            add("research", f"조사 질문 {i}행 id 빈 칸")
        if _blank(q.q):
            add("research", f"조사 질문 {name} 「질문」 빈 칸")
        if not q.source_types:
            add("research", f"조사 질문 {name} 「출처 유형」 빈 칸")
        if q.id and q.id not in prelim:
            add("research", f"조사 질문 {q.id}의 예비 조사 판정 행이 없음")
    for i, p in enumerate(plan.research.prelim, 1):
        if p.feasible not in FEASIBLE:
            add("research", f"예비 조사 {i}행({p.question_id or '질문 빈 칸'}) 「실현 가능」 {p.feasible!r} — "
                            f"{'·'.join(FEASIBLE)} 가운데 하나")
    # 8 용어·문체
    if plan.style.form not in STYLE_FORMS:
        add("style", f"서술 형식 {plan.style.form!r} — {'·'.join(STYLE_FORMS)} 가운데 하나")
    if not plan.style.terms:
        add("style", "핵심 용어가 하나도 없음")
    for i, t in enumerate(plan.style.terms, 1):
        if _blank(t.term) or _blank(t.meaning):
            add("style", f"용어 {i}행 「용어」·「뜻」 빈 칸")
    # 9 디자인
    for name, label in (("cover_concept", "표지 개념"), ("tone", "톤"), ("theme", "테마")):
        if _blank(getattr(plan.design, name)):
            add("design", f"「{label}」 빈 칸")
    # 10 품질
    if not [x for x in plan.quality.done_when if not _blank(x)]:
        add("quality", "완료 조건이 하나도 없음")
    # 11 위험·물을 질문
    for i, r in enumerate(plan.risks, 1):
        if _blank(r.risk):
            add("risks", f"위험 {i}행 「위험」 빈 칸")
        if _blank(r.response):
            add("risks", f"위험 {i}행 「대응」 빈 칸 — {r.risk!r}")
    for i, q in enumerate(plan.questions, 1):
        if _blank(q.q):
            add("risks", f"물을 질문 {i}행 질문 빈 칸")
        if _blank(q.answer):
            add("risks", f"물을 질문 {i}행 「{q.q}」의 답이 빈 칸 — 사용자 답을 받아 적는다")
    # 12 검토 기록
    need = list(REQUIRED_PERSPECTIVES) + ([AUDIENCE_PERSPECTIVE] if _deck_needed(plan) else [])
    have = {_key(r.perspective) for r in plan.reviews}
    for p in need:
        if _key(p) not in have:
            add("reviews", f"필수 관점 「{p}」 검토 기록이 없음")
    for i, r in enumerate(plan.reviews, 1):
        name = r.perspective or f"{i}행"
        if _blank(r.perspective):
            add("reviews", f"검토 {i}행 관점 빈 칸")
        if _blank(r.verdict):
            add("reviews", f"검토 {name} 「판정」 빈 칸")
        if r.must_open is None:
            add("reviews", f"검토 {name} 「반드시 미해결」을 숫자로 읽지 못함(빈 칸은 0이 아님)")
        elif r.must_open > 0:
            add("reviews", f"검토 {name} 「반드시」 미해결 {r.must_open}건")
        if _key(r.verdict) in OPPOSE_VERDICTS:
            add("reviews", f"검토 {name} 판정 「{r.verdict.strip()}」 — 반대는 「반드시」 지적이라 고친 뒤 "
                           "그 관점을 다시 검토한다(E25)")
    # 13 개정 이력
    if not plan.history:
        add("history", "개정 이력이 한 행도 없음 — 판 1부터")
    revs = [h.rev for h in plan.history if h.rev is not None]
    if plan.history and 1 not in revs:
        add("history", "판 1 행이 없음 — 판은 1부터")
    for i, h in enumerate(plan.history, 1):
        if h.rev is None:
            add("history", f"개정 이력 {i}행 「판」을 숫자로 읽지 못함")
        if _blank(h.date) or _blank(h.change):
            add("history", f"개정 이력 {i}행 「날짜」·「바뀐 것」 빈 칸")
    return f


def _v101_deck(plan) -> list[Finding]:
    """덱 절 다섯 칸 채움(E25) — 덱 형식이 있을 때만. 선택 칸: 브랜드 색·백업 장·흐름 시간·드러내기."""
    d = plan.deck
    if not _deck_needed(plan) or d is None:
        return []
    f: list[Finding] = []

    def add(col: str, msg: str, advisory: bool = False) -> None:
        f.append(Finding(_loc("deck", DECK_COLUMN_TITLES[col], plan=plan), msg,
                         ADVISORY_KIND if advisory else ""))

    def need(col: str, obj, fields: tuple[tuple[str, str], ...]) -> None:
        for name, label in fields:
            if _blank(getattr(obj, name)):
                add(col, f"「{label}」 빈 칸")

    # ① 목적
    need("purpose", d.purpose, (("audience", "청중"), ("audience_now", "청중이 지금 아는 것"),
                                ("criteria", "판단 기준"), ("audience_after", "발표 뒤 할 일"),
                                ("one_sentence", "핵심 한 문장")))
    # ② 무엇을
    if not d.what.claims:
        add("what", "주장이 하나도 없음 — 핵심 한 문장을 받치는 주장(3~5 권장)을 `| id | 주장 | 근거 |` 표로")
    seen: set[str] = set()
    for i, c in enumerate(d.what.claims, 1):
        if _blank(c.id):
            add("what", f"주장 {i}행 id 빈 칸")
        elif c.id in seen:
            add("what", f"주장 id {c.id}이 두 번 나옴")
        seen.add(c.id)
        if _blank(c.text):
            add("what", f"주장 {c.id or f'{i}행'} 「주장」 빈 칸")
    if not d.what.omit:
        add("what", "「뺄 것」이 비어 있음 — 부록·원고로 돌릴 것과 까닭을 적기 권장", advisory=True)
    for i, o in enumerate(d.what.omit, 1):
        if _blank(o.item) or _blank(o.why):
            add("what", f"뺄 것 {i}행 「뺄 것」·「까닭」 빈 칸")
    # ③ 어떻게
    if not d.how.usage:
        add("how", f"「쓰임새」 빈 칸 — {'·'.join(_usages())} 가운데 하나 이상")
    need("how", d.how, (("opening", "도입"), ("closing", "끝맺음"), ("notes_policy", "발표자 노트 방침")))
    # 발표 상황(발표 방식·장소·시간)은 말로 이끄는 쓰임새일 때만 필수 — 읽기용(handout)만이면 선택(리뷰 1차 I2,
    # 없는 상황을 짐작으로 채우게 하지 않음)
    if not _reading_only(d):
        need("how", d.how, (("delivery", "발표 방식"), ("venue", "장소")))
        if d.how.minutes is None:
            add("how", "「시간(분)」을 숫자로 읽지 못함")
    if not d.how.structure:
        add("how", "「이야기 구조」가 비어 있음 — 단계 이름을 차례로")
    if not d.how.flow:
        add("how", "장별 흐름이 한 행도 없음")
    for i, it in enumerate(d.how.flow, 1):
        if _blank(it.headline):
            add("how", f"흐름 {i} 헤드라인 빈 칸")
    # ④ 잘 — 덱 전체
    look = d.well.deck
    if not look.color_map:
        add("well", "색의 뜻 지도가 비어 있음 — `| 색 | 뜻 |` 표로 의미색마다 무엇을 뜻하나")
    for i, c in enumerate(look.color_map, 1):
        if _blank(c.token) or _blank(c.means):
            add("well", f"색의 뜻 {i}행 「색」·「뜻」 빈 칸")
    need("well", look, (("motif", "되풀이 모티프"), ("rhythm", "리듬"), ("cover_concept", "표지 개념"),
                        ("tone", "톤"), ("density", "글 밀도")))
    # ④ 잘 — 장마다
    if not d.well.slides:
        add("well", "장마다의 계획이 한 행도 없음 — `| 흐름 | 역할 | 시선 순서 | 강조 | … |` 표")
    for i, s in enumerate(d.well.slides, 1):
        name = f"흐름 {s.flow_idx}" if s.flow_idx is not None else f"장 계획 {i}행"
        if _blank(s.role):
            add("well", f"{name} 「역할」 빈 칸")
        if not s.eye_order:
            add("well", f"{name} 「시선 순서」 빈 칸 — 첫째·둘째·셋째로 보이는 것")
        if _blank(s.emphasis):
            add("well", f"{name} 「강조」 빈 칸 — 강조 요소 하나")
        if s.reveal is not None:
            if not s.reveal.order:
                add("well", f"{name} 드러내는 까닭은 있는데 「드러내는 순서」가 빈 칸")
            if _blank(s.reveal.why):
                add("well", f"{name} 「드러내는 순서」를 쓰면 「드러내는 까닭」이 필수 — 효과는 까닭이 있어야 쓴다")
    # ⑤ 질문과 답변
    # 질문 수는 경고만(노트 3절) — 설득 쓰임새는 V102가 3개 미만(0개 포함)을 경고하므로 여기서는 그 밖만
    if not d.qa and not _persuasive(d):
        add("qa", "예상 질문이 하나도 없음 — 받을 만한 질문이 있으면 `| 예상 질문 | 답 요지 | 근거 | 백업 장 |` 표로",
            advisory=True)
    for i, q in enumerate(d.qa, 1):
        if _blank(q.q) or _blank(q.answer):
            add("qa", f"질문 {i}행 「예상 질문」·「답 요지」 빈 칸")
        if not q.evidence:
            add("qa", f"질문 {i}행 「근거」 빈 칸 — 장 id·REF id·원고 위치")
    return f


def _v101_message_count(plan) -> list[Finding]:
    n = len(plan.messages)
    lo, hi = MESSAGE_RANGE
    if n == 0 or lo <= n <= hi:
        return []
    hint = ("겹치는 주장을 묶기 권장 — 자르지 않는다" if n > hi
            else "더 나눌 주장이 있는지 검토 권장 — 억지로 늘리지 않는다")
    return [Finding(_loc("messages", plan=plan), f"메시지 {n}개 — 권장 {lo}~{hi}개 밖, {hint}",
                    ADVISORY_KIND)]


def _v101_parse_notes(plan) -> list[Finding]:
    out: list[Finding] = []
    for i, n in enumerate(plan.parse_warnings, 1):
        at = f" {n.line}행" if n.line else f" 알림 {i}"
        msg = f"파서 알림 {n.code}{at}: {n.message}"
        block = n.code in BLOCKING_NOTES and _section_required(plan, n.section)
        if block:
            msg += " — 필수 절의 칸이 밀렸거나 비어 완전성을 판정할 수 없음"
        out.append(Finding(f"기획서:{n.section or '머리말'}", msg, "" if block else ADVISORY_KIND))
    return out


def v101_core(model: DocModel) -> GateOutput:
    if model.plan is None:
        if model.plan_error:
            return GateOutput(1, [Finding("기획서", f"기획서를 읽지 못함 — {model.plan_error}")])
        return GateOutput(0, [])
    plan = model.plan
    finds = (_v101_parse_notes(plan) + _v101_sections(plan) + _v101_deck(plan)
             + _v101_message_count(plan) + _placeholder_findings(plan, layers_key(model)))
    sections = 13 + int(plan.deck is not None) + int(plan.editions is not None)
    return GateOutput(sections, finds)


# ── V102 ──

def _designer_agrees(plan) -> bool:
    return any(_key(r.perspective) == _key(DESIGNER) and _key(r.verdict) in AGREE_VERDICTS
               for r in plan.reviews)


def v102_core(model: DocModel) -> GateOutput:
    plan = model.plan
    if plan is None:
        return GateOutput(0, [])
    f: list[Finding] = []
    msg_ids = {m.id for m in plan.messages}
    q_by_id = {q.id: q for q in plan.research.questions if q.id}
    chapters = plan.chapters if _has_chapters(plan) else []
    ch_ids = {c.id for c in chapters if c.id}

    if _has_chapters(plan):
        covered = {mid for c in chapters for mid in c.message_ids}
        for m in plan.messages:
            if m.id not in covered:
                f.append(Finding(_loc("messages", plan=plan), f"{m.id}을 맡은 장이 없음"))
    for j, ch in enumerate(chapters, 1):
        loc = _loc("chapters", ch.id or f"장 {j}", plan=plan)
        if not ch.message_ids:
            f.append(Finding(loc, "맡은 메시지가 없음 — 왜 있는 장인지 `- 메시지: M1` 꼴로"))
        for mid in ch.message_ids:
            if mid not in msg_ids:
                f.append(Finding(loc, f"없는 메시지 {mid}을 맡음"))
        if not ch.evidence:
            f.append(Finding(loc, "필요한 근거가 없음"))
        for i, ev in enumerate(ch.evidence, 1):
            name = f"근거 {i} 「{ev.need}」" if ev.need else f"근거 {i}"
            if _blank(ev.need):
                f.append(Finding(loc, f"근거 {i}행 「필요한 근거」 빈 칸"))
            if not ev.question_ids:
                f.append(Finding(loc, f"{name}에 대응하는 조사 질문이 없음"))
            for qid in ev.question_ids:
                if qid not in q_by_id:
                    f.append(Finding(loc, f"{name}의 질문 {qid}이 조사 계획에 없음"))
        if not ch.visuals:
            f.append(Finding(loc, "시각 계획이 없음 — 필요 없으면 `- 시각 없음 이유:`와 디자이너 동의"))
        for j2, vis in enumerate(ch.visuals, 1):
            if vis.kind == "none":
                if _blank(vis.none_why):
                    f.append(Finding(loc, f"시각 없음 {j2} — 이유가 빈 칸"))
                elif not _designer_agrees(plan):
                    f.append(Finding(loc, f"시각 없음 {j2}(이유 {vis.none_why!r}) — 디자이너 관점 검토의 "
                                          "동의가 없음(검토 기록 「디자이너」 판정)"))
                continue
            vloc = f"{loc}/{_label(vis, j2)}"
            if vis.kind not in VISUAL_KINDS:
                kinds = "·".join(k for k in VISUAL_KINDS if k != "none")
                f.append(Finding(vloc, f"종류 {vis.kind!r} — {kinds} 가운데 하나"))
            if _blank(vis.shows):
                f.append(Finding(vloc, "「보여 주는 것」 빈 칸"))
            if _blank(vis.reader_understands):
                f.append(Finding(vloc, "「독자가 이해하게 되는 것」 빈 칸 — 그림을 본 독자가 얻을 결론·읽는 법"))
    # 조사 질문 ↔ 장
    for i, q in enumerate(plan.research.questions, 1):
        name = q.id or f"질문 {i}행"
        if _has_chapters(plan) and not q.chapter_ids:
            f.append(Finding(_loc("research", plan=plan), f"조사 질문 {name}의 「장」 빈 칸"))
        for cid in q.chapter_ids:
            if _has_chapters(plan) and cid not in ch_ids:
                f.append(Finding(_loc("research", plan=plan), f"조사 질문 {name}의 장 {cid}이 장 구성에 없음"))
    for i, p in enumerate(plan.research.prelim, 1):
        if p.question_id not in q_by_id:
            f.append(Finding(_loc("research", plan=plan),
                             f"예비 조사 {i}행의 질문 {p.question_id!r}이 조사 질문에 없음"))
    # 예비 조사 no → 범위 밖 또는 위험 대응
    for p in plan.research.prelim:
        if p.feasible != "no" or p.question_id not in q_by_id:
            continue
        q = q_by_id[p.question_id]
        linked = [c for c in chapters
                  if c.id in q.chapter_ids or any(q.id in ev.question_ids for ev in c.evidence)]
        for ch in linked:
            tokens = [t for t in (ch.id, q.id) if t]
            out_text = " ".join(f"{o.item} {o.why}" for o in plan.scope.out)
            risk_ok = any(not _blank(r.response)
                          and any(_mentions(f"{r.risk} {r.response}", t) for t in tokens)
                          for r in plan.risks)
            title_ok = bool(ch.title) and (ch.title in out_text or any(
                ch.title in f"{r.risk} {r.response}" for r in plan.risks if not _blank(r.response)))
            if not (any(_mentions(out_text, t) for t in tokens) or risk_ok or title_ok):
                f.append(Finding(_loc("chapters", ch.id, plan=plan),
                                 f"예비 조사에서 질문 {q.id}의 근거가 없음(no) — 장을 범위 밖으로 옮기거나 "
                                 "위험 절에 대응을 적는다"))
    deck_targets = 0
    if _deck_needed(plan) and plan.deck is not None:
        deck_finds, deck_targets = _v102_deck(plan, ch_ids)
        f += deck_finds
    return GateOutput(max(1, len(plan.messages) + len(chapters) + deck_targets), f)


def _chapter_like(token: str, ch_ids: set[str]) -> bool:
    """근거 낱말이 장 id 꼴인가 — 장 구성에 쓰인 머리 글자(예: C) + 숫자만(시각 id `C1-V1`·REF·질문 id 제외)."""
    prefixes = {re.match(r"[A-Za-z]+", c).group(0) for c in ch_ids if re.match(r"[A-Za-z]+\d+$", c)}
    m = re.fullmatch(r"([A-Za-z]+)\d+", token)
    return bool(m) and m.group(1) in prefixes


def _v102_deck(plan, ch_ids: set[str]) -> tuple[list[Finding], int]:
    """덱 절 연결(E25) — 주장 ↔ 근거, 흐름 ↔ 주장, ④ 장 계획 ↔ 흐름, 시각 두 칸, 설득 쓰임새의 질문 수."""
    d = plan.deck
    f: list[Finding] = []

    def loc(col: str) -> str:
        return _loc("deck", DECK_COLUMN_TITLES[col], plan=plan)

    claims = {c.id: c for c in d.what.claims if c.id}
    for c in d.what.claims:
        name = f"주장 {c.id}" if c.id else "id 없는 주장"
        if not c.evidence:
            f.append(Finding(loc("what"), f"{name}에 근거가 없음 — 장 id·REF id·원고 위치를 하나 이상"))
        for tok in c.evidence:
            if ch_ids and _chapter_like(tok, ch_ids) and tok not in ch_ids:
                f.append(Finding(loc("what"), f"{name}의 근거 장 {tok}이 장 구성에 없음"))
    flow = d.how.flow
    used: set[str] = set()
    for i, it in enumerate(flow, 1):
        if _blank(it.claim_id):
            f.append(Finding(loc("how"), f"흐름 {i} 「{it.headline}」에 주장 id가 없음 — ② 무엇을의 주장 id"))
            continue
        used.add(it.claim_id)
        if it.claim_id not in claims:
            f.append(Finding(loc("how"), f"흐름 {i} 「{it.headline}」의 주장 {it.claim_id}이 ② 무엇을에 없음"))
    for cid in claims:
        if cid not in used:
            f.append(Finding(loc("what"), f"주장 {cid}이 흐름에 한 번도 나오지 않음 — 흐름에 넣거나 뺄 것으로",
                             ADVISORY_KIND))
    # ④ 장 계획이 흐름 항목을 모두 덮음
    covered: dict[int, int] = {}
    for j, s in enumerate(d.well.slides, 1):
        if s.flow_idx is None:
            f.append(Finding(loc("well"), f"장 계획 {j}행 「흐름」 번호를 숫자로 읽지 못함"))
            continue
        if not 1 <= s.flow_idx <= len(flow):
            f.append(Finding(loc("well"), f"장 계획 {j}행의 흐름 {s.flow_idx}이 장별 흐름(1~{len(flow)})에 없음"))
            continue
        covered[s.flow_idx] = covered.get(s.flow_idx, 0) + 1
        vis = s.visual
        if _blank(vis.none_why) and (_blank(vis.shows) or _blank(vis.audience_gets)):
            miss = "·".join(lb for lb, v in (("보여 줄 것", vis.shows), ("청중이 얻을 것", vis.audience_gets))
                            if _blank(v))
            f.append(Finding(loc("well"), f"흐름 {s.flow_idx} 시각 「{miss}」 빈 칸 — 보여 줄 것과 청중이 얻을 것을 "
                                          "둘 다, 시각이 필요 없으면 「시각 없음 이유」"))
    for i in range(1, len(flow) + 1):
        if i not in covered:
            f.append(Finding(loc("well"), f"흐름 {i} 「{flow[i - 1].headline}」의 장 계획(역할·시선 순서·강조·시각)이 없음"))
        elif covered[i] > 1:
            f.append(Finding(loc("well"), f"흐름 {i}의 장 계획이 {covered[i]}행 — 한 행으로 합치기 권장",
                             ADVISORY_KIND))
    # ⑤ 설득 쓰임새의 질문 수 — 경고만
    persuasive = _persuasive(d)
    if persuasive and len(d.qa) < QA_MIN_PERSUASIVE:
        f.append(Finding(loc("qa"), f"예상 질문 {len(d.qa)}개 — 의사결정·설득 쓰임새({', '.join(persuasive)})는 "
                                    f"{QA_MIN_PERSUASIVE}개 이상 준비하기 권장", ADVISORY_KIND))
    return f, len(d.what.claims) + len(flow) + len(d.well.slides)


# ── V103 ──

def _v103_deck(plan, d, hloc: str, layers: tuple) -> list[Finding]:
    """덱 절 쓰임새·헤드라인·구조(E25). 쓰임새 키만 막고 나머지는 경고 — 쓰임새 틀은 안내(상한 아님)."""
    f: list[Finding] = []
    usages = _usages()
    for u in d.how.usage:
        if u not in usages:
            f.append(Finding(hloc, f"쓰임새 {u!r} — {'·'.join(usages)} 가운데 하나(bundles/core/deck/usages.yaml)"))
    # 발표용과 읽기용 섞임 — 따로 기획 안내
    known = [u for u in dict.fromkeys(d.how.usage) if u in usages]
    talks = [u for u in known if (usages[u] or {}).get("presenter", True)]
    reads = [u for u in known if not (usages[u] or {}).get("presenter", True)]
    if len(known) >= 2 and talks and reads:
        f.append(Finding(hloc, f"쓰임새에 발표용({', '.join(talks)})과 읽기용({', '.join(reads)})이 섞임 — "
                               "말로 이끄는 덱과 혼자 읽는 덱은 밀도·노트가 달라 발표용·읽기용을 따로 기획하기 권장",
                         ADVISORY_KIND))
    # 결론형 헤드라인 — 명사형 제목으로 끝나면 경고
    endings = _headline_endings(layers)
    for i, it in enumerate(d.how.flow, 1):
        if not _blank(it.headline) and _noun_headline(it.headline, endings):
            f.append(Finding(hloc, f"흐름 {i} 헤드라인 「{it.headline}」이 명사형 제목으로 끝남 — 결론형(주장 한 문장)으로 "
                                   "쓰기 권장", ADVISORY_KIND))
    # 흐름이 이야기 구조 단계 차례를 따르나 — 장 역할이 구조 단계 이름과 같을 때만 대조
    stage = {_key(s): j for j, s in enumerate(d.how.structure)}
    wloc = _loc("deck", DECK_COLUMN_TITLES["well"], plan=plan)
    last, last_role = -1, ""
    for s in sorted((s for s in d.well.slides if s.flow_idx is not None), key=lambda s: s.flow_idx):
        j = stage.get(_key(s.role))
        if j is None:
            continue
        if j < last:
            f.append(Finding(wloc, f"흐름 {s.flow_idx}의 역할 「{s.role}」이 앞 장의 「{last_role}」보다 이야기 구조"
                                   f"({' → '.join(d.how.structure)})에서 앞 단계 — 구조 차례를 다시 보기 권장",
                             ADVISORY_KIND))
        else:
            last, last_role = j, s.role
    # 「청중이 얻을 것」이 배치 나열뿐 — 경고(V95 사전)
    layout, interp = _v95_words(layers)
    if layout is not None:
        for s in d.well.slides:
            if _blank(s.visual.audience_gets):
                continue
            hit = _v95_judge(["", s.visual.audience_gets], layout, interp)
            if hit:
                f.append(Finding(wloc, f"흐름 {s.flow_idx} 「청중이 얻을 것」이 배치·구성 나열뿐(「{hit}」) — 그 장을 본 "
                                       "청중이 얻을 결론을 쓴다", ADVISORY_KIND))
    return f


def v103_core(model: DocModel) -> GateOutput:
    plan = model.plan
    if plan is None:
        return GateOutput(0, [])
    f: list[Finding] = []
    msg_ids = [m.id for m in plan.messages]
    chapters = plan.chapters if _has_chapters(plan) else []
    ch_ids = {c.id for c in chapters if c.id}
    fmt_levels = {lv for fm in plan.formats for lv in fm.levels}
    reader_levels = plan.levels()

    # 독자 수준 ⊆ 형식 수준
    for lv in reader_levels:
        if lv not in fmt_levels:
            f.append(Finding(_loc("formats", plan=plan), f"독자 수준 {lv}이 형식 표에 없음 — 그 독자의 판을 만들 형식"))
    # 종류 ↔ 덱 형식
    deck_media = plan.deck_formats()
    if plan.kind in DECK_KINDS and not deck_media:
        f.append(Finding(_loc("formats", plan=plan), f"종류 {plan.kind}인데 덱 형식(web_deck·pptx)이 없음"))
    if plan.kind not in DECK_KINDS and deck_media:
        f.append(Finding(_loc("formats", plan=plan),
                         f"종류 {plan.kind}인데 덱 형식({', '.join(deck_media)})이 있음 — 종류를 book+deck으로"))
    # 덱 절
    if deck_media:
        dloc = _loc("deck", plan=plan)
        d = plan.deck
        if d is None:
            f.append(Finding(dloc, f"덱 형식({', '.join(deck_media)})이 있는데 덱 기획 절이 없음"))
        else:
            # 빈 칸(청중·시간·흐름 행 수)은 V101 다섯 칸 채움이 본다(E25) — 여기는 메시지·장 연결과 쓰임새
            hloc = _loc("deck", DECK_COLUMN_TITLES["how"], plan=plan)
            flow = d.how.flow
            for i, it in enumerate(flow, 1):
                name = f"흐름 {i} 「{it.headline}」" if it.headline else f"흐름 {i}"
                if _blank(it.message_id):
                    f.append(Finding(hloc, f"{name}에 메시지 id가 없음"))
                elif it.message_id not in msg_ids:
                    f.append(Finding(hloc, f"{name}의 메시지 {it.message_id}이 핵심 메시지에 없음"))
                if chapters and not _blank(it.chapter_id) and it.chapter_id not in ch_ids:
                    f.append(Finding(hloc, f"{name}의 장 {it.chapter_id}이 장 구성에 없음"))
            in_flow = {it.message_id for it in flow}
            for mid in msg_ids:
                if mid not in in_flow:
                    f.append(Finding(hloc, f"{mid}이 덱 흐름에 한 번도 나오지 않음"))
            f += _v103_deck(plan, d, hloc, layers_key(model))
    # 판 절
    need = _editions_needed(plan)
    eloc = _loc("editions", plan=plan)
    if need and plan.editions is None:
        f.append(Finding(eloc, f"일반용·요약본 수준({', '.join(need)})이 있는데 판 기획 절이 없음"))
    elif plan.editions is not None:
        for lv in need:
            if lv not in plan.editions:
                f.append(Finding(eloc, f"판 {lv}의 소제목(`### {lv}`)이 없음"))
        known = set(reader_levels) | fmt_levels
        for lv, ed in plan.editions.items():
            if lv not in known:
                f.append(Finding(eloc, f"판 「{lv}」은 독자·형식 수준에 없음"))
            for name, label in (("reader", "독자"), ("gain", "얻을 것"), ("depth", "깊이")):
                if _blank(getattr(ed, name)):
                    f.append(Finding(eloc, f"판 {lv} 「{label}」 빈 칸"))
            if lv == "summary" and not ed.message_ids:
                f.append(Finding(eloc, "판 summary가 고를 메시지가 없음"))
            for mid in ed.message_ids:
                if mid not in msg_ids:
                    f.append(Finding(eloc, f"판 {lv}의 메시지 {mid}이 핵심 메시지에 없음"))
    # 「이해」 칸 배치 나열 — 경고(V95 사전)
    layout, interp = _v95_words(layers_key(model))
    if layout is not None:
        for j, ch in enumerate(chapters, 1):
            for j2, vis in enumerate(ch.visuals, 1):
                if vis.kind == "none" or _blank(vis.reader_understands):
                    continue
                hit = _v95_judge(["", vis.reader_understands], layout, interp)
                if hit:
                    f.append(Finding(f"{_loc('chapters', ch.id or f'장 {j}', plan=plan)}/{_label(vis, j2)}",
                                     f"「독자가 이해하게 되는 것」이 배치·구성 나열뿐(「{hit}」) — 그림을 본 "
                                     "독자가 얻을 결론이나 읽는 법을 쓴다", ADVISORY_KIND))
    return GateOutput(max(1, len(plan.readers) + len(plan.formats) + len(chapters)), f)


# ── 표본 ──

_SAMPLE_MD = """# 표본 기획서

- 기획서 형식: techdoc-plan/1
- 종류: book

## 1. 목적

- 목적: 표본 주제를 판단할 근거를 모은다.
- 할 수 있게 될 것:
  - 두 방식의 차이를 설명한다

## 2. 독자·수준

| 독자 | 사전 지식 | 수준 |
|---|---|---|
| 담당자 | 기본 개념을 안다 | expert |

## 3. 산출 형식·판

| 형식 | 수준 | 방식 |
|---|---|---|
| webbook | expert | 원본 |

## 4. 핵심 메시지

- M1: 첫째 주장은 근거로 뒷받침된다.
- M2: 둘째 주장은 비교로 드러난다.
- M3: 셋째 주장은 순서를 정한다.

## 5. 범위

- 다루는 것:
  - 두 방식의 원리

| 다루지 않는 것 | 이유 |
|---|---|
| 바깥 주제 | 대상이 아니다 |

## 6. 장 구성

### C1. 첫 장

- 메시지: M1, M2, M3
- 주장: 두 방식은 쓰임이 다르다.

| 필요한 근거 | 질문 | 출처 유형 |
|---|---|---|
| 방식별 비교 자료 | Q1 | 학술 |

| id | 종류 | 보여 주는 것 | 독자가 이해하게 되는 것 | 자료 출처 |
|---|---|---|---|---|
| C1-V1 | chart | 방식별 결과 | 어느 방식이 나은지 안다 | Q1 조사 |

## 7. 조사 계획

| id | 질문 | 장 | 출처 유형 |
|---|---|---|---|
| Q1 | 두 방식의 결과 차이는 | C1 | 학술 |

| 질문 | 실현 가능 | 메모 |
|---|---|---|
| Q1 | yes | 비교 자료 있음 |

## 8. 용어·문체 방침

- 서술 형식: 서술형
- 쉬운 평서문 확인: 예

| 용어 | 뜻 | 버릴 동의어 |
|---|---|---|
| 방식 | 일을 하는 꼴 | 메소드 |

## 9. 디자인 방향

- 표지 개념: 두 길이 만나는 모습
- 톤: 차분한
- 테마: light

## 10. 품질 기준·완료 조건

- 최우선 규칙 확인: 예
- 검사 집행 수준: 기본
- 완료 조건:
  - 모든 장에 계획한 시각 자료가 있다

## 11. 위험·미확인 사항

| 위험 | 대응 |
|---|---|
| 자료 부족 | 범위를 좁힌다 |

| 물을 질문 | 답 |
|---|---|
| 분량은 | 보통 |

## 12. 검토 기록

| 관점 | 판정 | 반드시 미해결 |
|---|---|---|
| 독자 | 통과 | 0 |
| 분야 전문가 | 통과 | 0 |
| 편집자 | 통과 | 0 |
| 디자이너 | 통과 | 0 |

## 13. 개정 이력

| 판 | 날짜 | 바뀐 것 | 사유 |
|---|---|---|---|
| 1 | 2026-01-01 | 첫 판 | 새 기획 |
"""


def _sample(text: str = _SAMPLE_MD, *, error: str | None = None) -> DocModel:
    m = sample_model()
    if error:
        m.plan_error = error
        return m
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        m.plan = parse_plan_md(text)
    return m


def _swap(old: str, new: str) -> str:
    assert old in _SAMPLE_MD, old
    return _SAMPLE_MD.replace(old, new)


V101 = gate("V101", samples=[
    Sample(_sample(), 0),
    Sample(_sample(_swap("- 목적: 표본 주제를 판단할 근거를 모은다.", "- 목적:")), 1),
    Sample(_sample(_swap("- 톤: 차분한", "- 톤: 미정")), 1),
    Sample(_sample(error="필수 절 없음"), 1),
])(v101_core)

V102 = gate("V102", samples=[
    Sample(_sample(), 0),
    Sample(_sample(_swap("| 어느 방식이 나은지 안다 |", "|  |")), 1),
])(v102_core)

V103 = gate("V103", samples=[
    Sample(_sample(), 0),
    # general 독자를 형식 없이 더함 → 형식 표에 없음(책 형식에 없으니 판 절은 요구하지 않음)
    Sample(_sample(_swap("| 담당자 | 기본 개념을 안다 | expert |",
                         "| 담당자 | 기본 개념을 안다 | expert |\n| 일반 독자 | 처음 본다 | general |")), 1),
    # 책 형식에 general → 판 기획 절 없음
    Sample(_sample(_swap("| 담당자 | 기본 개념을 안다 | expert |\n\n## 3. 산출 형식·판\n\n"
                         "| 형식 | 수준 | 방식 |\n|---|---|---|\n| webbook | expert | 원본 |",
                         "| 담당자 | 기본 개념을 안다 | expert |\n| 일반 독자 | 처음 본다 | general |"
                         "\n\n## 3. 산출 형식·판\n\n| 형식 | 수준 | 방식 |\n|---|---|---|\n"
                         "| webbook | expert, general | 원본 |")), 1),
    Sample(_sample(_swap("| 어느 방식이 나은지 안다 |", "| 왼쪽에는 가, 오른쪽에는 나를 놓았다 |")), 1),
])(v103_core)
