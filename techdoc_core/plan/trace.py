"""사후 대조 — 승인된 기획서 ↔ 결과물 (v1.12-p7, 결정 E24, 설계 노트 4절 ⑧ · qc V104).

결과물은 셋을 읽는다(있는 것만): 책 IR `<out>/render/ir/`(a4, `book.json`·장 md·그림 manifest) · 덱 IR
`<out>/render/deck/deck.json`(h1, 슬라이드 선택 필드 `plan_msg`) · 판 manifest
`<out>/editions/<수준>/edition_manifest.json`(i2, `level`). 맞추는 것은 **구조뿐**이다:

- 기획 장 ↔ IR 장: 같은 id(`C1`), 또는 그 아래 점 경로(`C1.1` — 카드 장), 그래도 없으면 **같은 제목**
  (공백 무시 완전 일치). 유사도·LLM은 쓰지 않는다.
- 장마다 계획 시각 수(종류 `none`·「시각 없음」 제외) ↔ 실제(IR 그림 manifest의 그림·도식 + 장 md의 표).
- 덱 흐름 항목(메시지 id) ↔ 보이는 슬라이드의 `plan_msg`.
- 판 manifest의 수준 ↔ 기획서 판 절의 수준(원본 `expert`는 판 절 밖이 정상).

메시지가 원고에서 실제로 말해졌는지는 결정적으로 판정하지 않는다 — 검토 지시문의 기획 발췌 자리
(`PLAN_BRIEF_MARK`, `plan_brief`)로 reviewer가 판정한다(`nature: 답`).

기획 밖 내용(어느 기획 장에도 맞지 않는 본편 장·기획에 없는 메시지를 단 슬라이드)은 **자르라고 하지 않는다** —
「기획 밖 내용 — 기획 개정 또는 별첨」 알림만(P0-02·E18). 별첨 부(部)의 장은 기획 밖으로 보지 않는다.
결정적(정렬된 입력·시각 없음). LLM 0회.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from techdoc_core.plan.model import Chapter, PlanDoc
from techdoc_core.plan.parse import load_section_specs
from techdoc_core.text.fence import fence_open, is_fence_close

__all__ = ["DECK_IR", "EDITIONS_DIR", "EDITION_MANIFEST", "IR_DIR", "OUTSIDE_PLAN",
           "PLAN_BRIEF_MARK", "PLAN_BRIEF_PROMPTS", "ChapterTrace", "IRChapterView", "TraceInputs",
           "TraceIssue", "TraceResult", "count_visuals", "edition_md_path", "load_trace_inputs", "plan_brief",
           "planned_visuals", "resolve_chapter", "trace_plan"]

IR_DIR = Path("render") / "ir"
DECK_IR = Path("render") / "deck" / "deck.json"
EDITIONS_DIR = "editions"
EDITION_MANIFEST = "edition_manifest.json"


def edition_md_path(out_dir: str | Path, edition: str, ir_file: str) -> Path:
    """판 md 자리 — IR 장 파일의 상대 경로 전체(`md/<…>/<이름>.md`)를 `editions/<판>/` 아래에 그대로.
    하위 폴더의 같은 이름 파일이 섞이지 않는다(h4 리뷰 1차 M4 — 덱 뼈대·덱 수치 대조가 같은 함수)."""
    return Path(out_dir) / EDITIONS_DIR / edition / Path(ir_file)


SOURCE_LEVEL = "expert"  # 원본 판 — 판 절이 맡지 않는다(노트 2.3)
OUTSIDE_PLAN = "기획 밖 내용 — 기획 개정 또는 별첨"
APPENDIX_PART_IDS = frozenset({"appendix", "appendices"})
APPENDIX_PART_WORDS = ("별첨", "부록")

# 검토 지시문의 기획 발췌 자리 — 메인 세션이 `review_rules --plan-brief <장>` 출력을 넣는다
PLAN_BRIEF_MARK = "<!-- techdoc:plan-brief -->"
PLAN_BRIEF_PROMPTS = ("review_tech.md", "review_market.md", "review_policy.md",
                      "review_consistency.md", "design_review.md")

# IR 그림 kind → 보고 갈래(그림·표·도식)
_FIG_GROUP = {"mermaid": "도식", "chart": "그림", "image": "그림"}
_MD_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
_HTML_TABLE = re.compile(r"<table\b", re.I)
_HTML_IMG = re.compile(r"<img\b", re.I)
GROUPS = ("그림", "표", "도식")


# ── 입력 ──

@dataclass(frozen=True)
class IRChapterView:
    id: str
    label: str
    part_id: str
    part_label: str
    md: str
    figures: tuple[tuple[str, str], ...] = ()  # (그림 id, kind)

    @property
    def in_appendix(self) -> bool:
        return (self.part_id.lower() in APPENDIX_PART_IDS
                or any(w in self.part_label for w in APPENDIX_PART_WORDS))


@dataclass
class TraceInputs:
    ir: list[IRChapterView] | None = None  # None = IR 없음
    deck_slides: list[dict] | None = None  # None = 덱 IR 없음
    editions: list[tuple[str, str]] = field(default_factory=list)  # (수준, 상대 경로)
    errors: list[str] = field(default_factory=list)  # 읽지 못한 결과물(경로 — 까닭)

    def empty(self) -> bool:
        return self.ir is None and self.deck_slides is None and not self.editions


def _load_ir(out: Path, errors: list[str]) -> list[IRChapterView] | None:
    ir_dir = out / IR_DIR
    if not (ir_dir / "book.json").is_file():
        return None
    from techdoc_core.render.ir import load_ir

    try:
        book = load_ir(ir_dir)
    except (OSError, ValueError, KeyError, TypeError) as e:  # JSONDecodeError는 ValueError
        errors.append(f"{IR_DIR.as_posix()}/book.json — {type(e).__name__}: {e}")
        return None
    figs: dict[str, list[tuple[str, str]]] = {}
    for f in book.figures:
        figs.setdefault(f.chapter, []).append((f.id, f.kind))
    return [IRChapterView(c.id, c.label, p.id, p.label, c.md, tuple(figs.get(c.id, ())))
            for p in book.parts for c in p.chapters]


def _load_deck(out: Path, errors: list[str]) -> list[dict] | None:
    p = out / DECK_IR
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_bytes().decode("utf-8"))
        slides = data.get("slides", [])
        if not isinstance(slides, list):
            raise ValueError("slides가 목록이 아님")
    except (OSError, ValueError, AttributeError) as e:
        errors.append(f"{DECK_IR.as_posix()} — {type(e).__name__}: {e}")
        return None
    return [s for s in slides if isinstance(s, dict)]


def _load_editions(out: Path, errors: list[str]) -> list[tuple[str, str]]:
    base = out / EDITIONS_DIR
    if not base.is_dir():
        return []
    found = []
    for d in sorted((x for x in base.iterdir() if x.is_dir()), key=lambda x: x.name):
        p = d / EDITION_MANIFEST
        if not p.is_file():
            continue
        rel = f"{EDITIONS_DIR}/{d.name}/{EDITION_MANIFEST}"
        try:
            level = str(json.loads(p.read_bytes().decode("utf-8")).get("level") or d.name)
        except (OSError, ValueError, AttributeError) as e:
            errors.append(f"{rel} — {type(e).__name__}: {e}")
            continue
        found.append((level, rel))
    return found


def load_trace_inputs(out_dir: str | Path) -> TraceInputs:
    """출력 폴더의 결과물(책 IR·덱 IR·판 manifest) — 없는 것은 비워 둔다."""
    out = Path(out_dir)
    errors: list[str] = []
    return TraceInputs(ir=_load_ir(out, errors), deck_slides=_load_deck(out, errors),
                       editions=_load_editions(out, errors), errors=errors)


# ── 시각 수 ──

def planned_visuals(ch: Chapter) -> int:
    """계획한 시각 자료 수 — 종류 `none`(「시각 없음」)·빈 종류·없음 이유가 있는 행은 세지 않는다."""
    return sum(1 for v in ch.visuals
               if (v.kind or "").strip() and v.kind.strip().lower() != "none" and not v.none_why)


def count_visuals(md: str, figures: tuple[tuple[str, str], ...] = ()) -> dict[str, int]:
    """실제 시각 자료 — IR 그림(manifest: 그림·도식) + 장 md의 표(md 표·HTML 표)·HTML 그림.

    mermaid·chart 펜스와 md 그림은 IR이 그림 manifest에 이미 올리므로 md에서 다시 세지 않는다."""
    n = dict.fromkeys(GROUPS, 0)
    for _fid, kind in figures:
        n[_FIG_GROUP.get(kind, "그림")] += 1
    fence = 0
    for line in (md or "").splitlines():
        if fence:
            if is_fence_close(line, fence):
                fence = 0
            continue
        opened = fence_open(line)
        if opened:
            fence = opened[0]
            continue
        if _MD_TABLE_SEP.match(line):
            n["표"] += 1
        n["표"] += len(_HTML_TABLE.findall(line))
        n["그림"] += len(_HTML_IMG.findall(line))
    return n


# ── 대조 ──

@dataclass
class ChapterTrace:
    plan_id: str
    title: str
    ir_ids: list[str]
    matched_by: str  # id | title | "" (없음)
    planned: int
    actual: dict[str, int]

    @property
    def actual_total(self) -> int:
        return sum(self.actual.values())


@dataclass(frozen=True)
class TraceIssue:
    code: str  # missing_chapter · fewer_visuals · outside_plan · deck_flow_unmatched · deck_outside_plan ·
    #           edition_unplanned · unreadable
    loc: str
    msg: str
    advisory: bool = False


@dataclass
class TraceResult:
    chapters: list[ChapterTrace] = field(default_factory=list)
    issues: list[TraceIssue] = field(default_factory=list)
    targets: int = 0


def _section_title(sec: str, plan: PlanDoc) -> str:
    for s in load_section_specs():
        if s.id == sec:
            if sec == "chapters" and plan.manuscript is not None and s.alt_title:
                return s.alt_title
            return s.title
    return sec


def _loc(plan: PlanDoc, sec: str, *parts: str) -> str:
    return "/".join([f"기획서:{_section_title(sec, plan)}", *[p for p in parts if p]])


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "")).lower()


def _under(ir_id: str, plan_id: str) -> bool:
    return ir_id == plan_id or ir_id.startswith(plan_id + ".")


def _has_chapters(plan: PlanDoc) -> bool:
    return not (plan.kind == "deck" and plan.manuscript is not None)


def _match(plan: PlanDoc, ir: list[IRChapterView]) -> dict[str, tuple[list[str], str]]:
    """기획 장 id → (IR 장 id 목록, 맞춘 길). 한 IR 장은 가장 긴(가장 구체적인) 기획 장 id 하나에 붙는다."""
    pids = [c.id for c in plan.chapters if c.id]
    owner: dict[str, str] = {}
    for c in ir:
        hits = [p for p in pids if _under(c.id, p)]
        if hits:
            owner[c.id] = max(hits, key=len)
    out: dict[str, tuple[list[str], str]] = {}
    for ch in plan.chapters:
        if not ch.id:
            continue
        ids = [c.id for c in ir if owner.get(c.id) == ch.id]
        if ids:
            out[ch.id] = (ids, "id")
            continue
        t = _norm(ch.title)
        ids = [c.id for c in ir if t and c.id not in owner and _norm(c.label) == t]
        if ids:
            for i in ids:
                owner[i] = ch.id
            out[ch.id] = (ids, "title")
        else:
            out[ch.id] = ([], "")
    return out


def _sum(views: list[IRChapterView]) -> dict[str, int]:
    tot = dict.fromkeys(GROUPS, 0)
    for v in views:
        for k, n in count_visuals(v.md, v.figures).items():
            tot[k] += n
    return tot


def _trace_chapters(plan: PlanDoc, ir: list[IRChapterView], res: TraceResult) -> None:
    by_id = {c.id: c for c in ir}
    matched = _match(plan, ir)
    for ch in plan.chapters:
        if not ch.id:
            continue
        res.targets += 1
        ids, how = matched[ch.id]
        planned = planned_visuals(ch)
        loc = _loc(plan, "chapters", ch.id)
        if not ids:
            res.issues.append(TraceIssue(
                "missing_chapter", loc,
                f"기획 장 {ch.id} 「{ch.title}」이 결과물(IR)에 없음 — 장 id({ch.id}·{ch.id}.x)나 "
                "같은 제목의 장을 찾지 못함(작성 누락이면 작성, 장 구성을 바꿨으면 기획 개정)"))
            continue
        actual = _sum([by_id[i] for i in ids])
        tr = ChapterTrace(ch.id, ch.title, ids, how, planned, actual)
        res.chapters.append(tr)
        if planned > tr.actual_total:
            res.issues.append(TraceIssue(
                "fewer_visuals", loc,
                f"장 {ch.id} 시각 자료 계획 {planned} > 실제 {tr.actual_total} "
                f"({_breakdown(actual)}) — 계획한 시각을 더하거나, 빼기로 했으면 기획 개정"))
    claimed = {i for ids, _how in matched.values() for i in ids}
    for c in ir:
        if c.id in claimed or c.in_appendix:
            continue
        res.issues.append(TraceIssue(
            "outside_plan", f"IR:{c.id}",
            f"IR 장 {c.id} 「{c.label}」은 어느 기획 장에도 맞지 않음 — {OUTSIDE_PLAN}", advisory=True))


def _breakdown(actual: dict[str, int]) -> str:
    return "·".join(f"{k} {actual[k]}" for k in GROUPS)


def _trace_deck(plan: PlanDoc, slides: list[dict], res: TraceResult) -> None:
    msg_ids = {m.id for m in plan.messages if m.id}
    shown: set[str] = set()
    hidden: set[str] = set()
    for s in slides:
        pm = str(s.get("plan_msg") or "").strip()
        if pm:
            (hidden if s.get("hidden") else shown).add(pm)
    flow = plan.deck.how.flow if plan.deck is not None else []
    for n, item in enumerate(flow, 1):
        res.targets += 1
        mid = (item.message_id or "").strip()
        if not mid or mid in shown:
            continue
        why = " — 숨김 장에만 있음" if mid in hidden else ""
        res.issues.append(TraceIssue(
            "deck_flow_unmatched", _loc(plan, "deck", f"흐름 {n}"),
            f"덱 흐름 {n} 「{item.headline}」({mid}) — 대응 장 없음(슬라이드 plan_msg {mid}){why}"))
    for s in slides:
        pm = str(s.get("plan_msg") or "").strip()
        if pm and pm not in msg_ids:
            res.targets += 1
            res.issues.append(TraceIssue(
                "deck_outside_plan", f"덱:{s.get('id', '?')}",
                f"슬라이드 {s.get('id', '?')}의 plan_msg {pm}은 기획서 메시지에 없음 — {OUTSIDE_PLAN}",
                advisory=True))


def _trace_editions(plan: PlanDoc, editions: list[tuple[str, str]], res: TraceResult) -> None:
    planned = set((plan.editions or {}).keys())
    for level, rel in editions:
        res.targets += 1
        if level == SOURCE_LEVEL or level in planned:
            continue
        res.issues.append(TraceIssue(
            "edition_unplanned", f"판:{level}",
            f"판 {level}({rel})은 기획서 「{_section_title('editions', plan)}」 절에 없는 수준 — "
            f"기획한 수준: {', '.join(sorted(planned)) or '없음'} (판을 두려면 기획 개정)"))


def trace_plan(plan: PlanDoc, inputs: TraceInputs) -> TraceResult:
    """기획서 ↔ 결과물 대조. 결과물이 하나도 없으면 대상 0(빈 결과)."""
    res = TraceResult()
    for e in inputs.errors:
        res.issues.append(TraceIssue("unreadable", "결과물",
                                     f"결과물을 읽지 못해 대조하지 못함 — {e}", advisory=True))
    if inputs.ir is not None and _has_chapters(plan):
        _trace_chapters(plan, inputs.ir, res)
    if inputs.deck_slides is not None:
        _trace_deck(plan, inputs.deck_slides, res)
    _trace_editions(plan, inputs.editions, res)
    return res


# ── 검토 지시문의 기획 발췌 ──

def resolve_chapter(plan: PlanDoc, target: str) -> Chapter | None:
    """장 id 또는 그 아래 카드 id(`C2.1`) → 기획 장. 가장 긴 장 id가 이긴다."""
    t = (target or "").strip()
    hits = [c for c in plan.chapters if c.id and _under(t, c.id)]
    return max(hits, key=lambda c: len(c.id)) if hits else None


def plan_brief(plan: PlanDoc, target: str) -> str:
    """한 장의 기획 발췌 — 메시지·주장·근거·시각 계획. 없는 장이면 KeyError."""
    ch = resolve_chapter(plan, target)
    if ch is None:
        raise KeyError(target)
    texts = {m.id: m.text for m in plan.messages}
    lines = [f"<!-- techdoc:plan-brief 장 {ch.id} -->",
             f"### 기획서 발췌 — 장 {ch.id} 「{ch.title}」 (기획서 rev{plan.revision})",
             "", "- 이 장이 맡은 메시지:"]
    lines += [f"  - {mid}: {texts.get(mid, '(기획서 메시지에 없는 id)')}" for mid in ch.message_ids] \
        or ["  - (없음)"]
    lines.append(f"- 주장: {ch.claim or '(없음)'}")
    if ch.evidence:
        lines.append("- 필요한 근거:")
        lines += [f"  - {e.need}" + (f" (질문 {', '.join(e.question_ids)})" if e.question_ids else "")
                  for e in ch.evidence]
    lines.append("- 시각 계획:")
    if not ch.visuals:
        lines.append("  - (없음)")
    for v in ch.visuals:
        if (v.kind or "").strip().lower() == "none" or v.none_why:
            lines.append(f"  - {v.id or '시각'} 시각 없음 — 이유: {v.none_why or '(없음)'}")
            continue
        lines.append(f"  - {v.id or '시각'} ({v.kind}) 보여 주는 것: {v.shows} / "
                     f"독자가 이해하게 되는 것: {v.reader_understands}")
    lines += ["",
              "판정: 원고가 위 메시지·주장을 실제로 말하는지, 시각 자료가 「독자가 이해하게 되는 것」을 "
              "전하는지 검토자가 판정한다(qc V104는 장·시각 수만 센다). 어긋나면 지적을 "
              "`nature: 답`으로 낸다 — 원고를 기획에 맞추거나 기획 개정을 제안한다. 기획 밖 내용은 "
              "지우라고 하지 않는다(「기획 개정 또는 별첨」)."]
    return "\n".join(lines) + "\n"
