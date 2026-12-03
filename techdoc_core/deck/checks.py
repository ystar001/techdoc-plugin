"""덱 검사 — 수치 대조·용량 상한·넘침 보고·화면 글 (v1.12-h4, 결정 E23-1 · E25).

qc 게이트 V96(수치 대조)·V97(용량·넘침)·V98(기획 노출·디자인)과 V93·V94·V95의 덱 층이 이 함수들로 덱 IR
(`techdoc-deck/1` 슬라이드 dict)을 읽는다. 발표 생성기의 `numcheck.py`·용량 상한·넘침 경고를 옮겼다.

- **수치 대조**(`check_numbers`): 원본 `numcheck` 그대로 — `SKIP` 키(식별자·그리기 지시 값·발표자 노트 `notes`)를
  건너뛰고 장 글(헤드라인·글머리·표·차트·카드·takeaway …)의 숫자를 원고 숫자와 맞춘다. 대조에서 뺄 장 유형은
  `skip_types`(설정 `numcheck_skip_types`). 한 자리 수는 보지 않는다. 숫자 정규화(쉼표·전각·소수 끝 0·만·억·조)는
  `techdoc_core.textnum`(i4 판 사실 보존과 같은 함수). 원본은 쉼표를 뗀 원고 글에서 **부분 글자**를 찾았으나
  여기서는 원고의 숫자 토큰과 **값**으로 맞춘다 — 「12」가 「123」 속에 있다고 통과시키지 않는다(붙은 꼴 금지).
  원고 「30만」은 30과 300000 둘 다로 받는다.
- **용량 상한**(`capacity_issues`): `spec.check_limits`(원본 3절 표) — 넘치면 장을 나누라는 안내. 자르지 않는다.
- **넘침 보고**(`overflow_report.json`, 덱 폴더): 생성기 넘침 예측(`pred`, PPTX 생성기 `overflow_pred` 경고)·
  웹 실측(`web`, `html_deck.measure_overflow`)·PowerPoint 렌더 실측(`pptx`, `scripts.deck_render_check`)을 출처별로
  싣는다. 출처마다 그때의 덱 IR 지문(`ir_digest`)을 적어 낡은 측정을 가른다.
- **화면 글**(`screen_fields`·`text_lines`): 발표자 노트·식별자·그리기 지시 값을 뺀 글 — V98·V93·V94·V95가 읽는다.
- **강조 자리**(`emphasis_count`, `roles.yaml emphasis_rule` — 강조는 장마다 한 곳, 뜻의 색이 눈에 띄지 않으면 굵기로):
  차트 `highlight`(목록이면 칸마다) · 색 칸(수치 카드·kpis·흐름 단계·층의 색 자리, T9 카드 `tone`, 목록 밖 시각의
  `tone`) 가운데 회색이 아닌 칸 · 굵게 `**…**`. 색 칸 목록이 모두 회색이 아니고 뜻 색이 둘 이상이면 범주 색(KPI 3색·
  단계별 색·대비 장의 두 편)이라 강조로 세지 않는다. 표·매트릭스 칸 글(「risk」)은 색 칸이 아니다(h4 리뷰 1차 M1).

결정적, LLM 0회.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from techdoc_core.deck.spec import HOT_MEANINGS, TONES
from techdoc_core.textnum import digits, iter_numbers

__all__ = ["EMPHASIS_TONES", "IR_SKIP", "OVERFLOW_REPORT", "OVERFLOW_SCHEMA", "OVERFLOW_SOURCES",
           "SKIP", "NumMiss", "capacity_issues", "check_numbers", "emphasis_count", "has_visual",
           "ir_digest", "items_from_build", "items_from_web", "number_values", "plan_word_hits",
           "read_overflow_report", "screen_chars", "screen_fields", "slide_strings", "text_lines",
           "write_overflow_report"]

# 원본 numcheck SKIP 그대로 — notes = 발표자 노트(강사 대본)는 슬라이드 글이 아니다
SKIP = frozenset({"id", "src", "image", "type", "chap", "crumb", "item", "source", "sections", "ratios",
                  "widths", "axis", "fmt", "no", "left_w", "label_w", "chart_w", "height", "row_max",
                  "word_wrap", "highlight", "max", "size", "ref", "years", "mark", "notes", "from",
                  "hidden"})
# 더 뺄 칸 — 기획서 메시지 id(덱 IR)는 슬라이드 글이 아니고, 대표 참조 줄 `refs`(「원고 4.5.6」)는 원본 SKIP의
# source(출처 줄)·ref(메시지 참조)와 같은 원고 위치 표기다(숫자가 사실이 아니라 위치)
IR_SKIP = frozenset({"plan_msg", "refs", "user_type",  # user_type: 사용자 장 유형 표지(모듈·폴더 이름, h6)
                     "emphasis"})  # emphasis: 강조 자리 번호·뜻 이름 — 그리기 지시 값(V-58)


def _walk(o: Any, key: Any = None) -> Iterator[str]:
    if isinstance(o, dict):
        for k, v in o.items():
            if k not in SKIP and k not in IR_SKIP and k is not False:
                yield from _walk(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        yield str(o)
    elif isinstance(o, str):
        yield o


def slide_strings(slide: dict) -> list[str]:
    """수치 대조가 보는 장 글 — 원본 `walk` 그대로(덱 IR의 `body`도 들어가 본다)."""
    return list(_walk(slide))


def _abs(v: str) -> str:
    return v[1:] if v.startswith("-") else v


def number_values(text: str) -> set[str]:
    """원고 글의 숫자 값(부호 뺌) — 만·억·조를 곱한 값과 곱하기 전 값을 둘 다."""
    out: set[str] = set()
    for _raw, tok in iter_numbers(text):
        out.add(_abs(tok.value))
        out.add(_abs(tok.raw))
    return out


@dataclass(frozen=True)
class NumMiss:
    slide_id: str
    n: int  # 장 차례(1부터)
    numbers: tuple[str, ...]  # 원고에 없는 숫자(찾은 꼴 그대로, 정렬)


def check_numbers(slides: Iterable[dict], source_text: str,
                  skip_types: Iterable[str] = ()) -> list[NumMiss]:
    """장마다 원고에 없는 숫자 — 계산값이거나 오기다(사람이 확인한다)."""
    values = number_values(source_text)
    skip = set(skip_types or ())
    out: list[NumMiss] = []
    for n, sl in enumerate(slides, 1):
        if sl.get("type") in skip:
            continue
        miss: set[str] = set()
        for t in slide_strings(sl):
            for raw, tok in iter_numbers(t):
                if digits(raw) <= 1:
                    continue
                if _abs(tok.value) not in values and _abs(tok.raw) not in values:
                    miss.add(raw)
        if miss:
            out.append(NumMiss(str(sl.get("id", "")), n, tuple(sorted(miss))))
    return out


# ── 용량 상한 ──

def capacity_issues(slide: dict) -> list[str]:
    """`spec.check_limits` — 설계 모양 검증에 실패하면 그 까닭 한 줄(조용히 넘기지 않음)."""
    from pydantic import ValidationError

    from techdoc_core.deck.spec import SlideSpec, check_limits

    if slide.get("user_type"):  # 사용자 장 유형(slide_types) — 모양·상한은 그 모듈이 정한다(원본과 같음)
        return []
    fields = SlideSpec.model_fields
    try:
        sp = SlideSpec(**{k: v for k, v in slide.items() if k in fields})
    except (ValidationError, TypeError, ValueError) as e:
        first = " ".join(str(e).split())[:160]
        return [f"[{slide.get('id', '')}] 용량 검사 못 함 — 설계 모양 검증 실패: {first}"]
    return check_limits(sp)


# ── 넘침 보고 ──

OVERFLOW_REPORT = "overflow_report.json"
OVERFLOW_SCHEMA = "techdoc-deck-overflow/1"
OVERFLOW_SOURCES = {"pred": "넘침 예측(글꼴 측정)", "web": "웹 실측(scrollHeight)",
                    "pptx": "PowerPoint 렌더 실측"}


def ir_digest(data: bytes | str | Path) -> str:
    """덱 IR 지문 — deck.json 바이트(또는 그 경로)의 sha256."""
    if isinstance(data, Path):
        data = data.read_bytes()
    if isinstance(data, str):
        data = data.encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def read_overflow_report(deck_dir: str | Path) -> dict | None:
    """넘침 보고 — 없으면 None, 깨졌으면 {"_error": 까닭}."""
    p = Path(deck_dir) / OVERFLOW_REPORT
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_bytes().decode("utf-8"))
    except (OSError, ValueError) as e:
        return {"_error": f"{type(e).__name__}: {e}"}
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        return {"_error": "sources 표가 없음"}
    return data


def write_overflow_report(deck_dir: str | Path, source: str, items: list[dict], *,
                          status: str = "ok", reason: str = "", digest: str = "") -> Path:
    """출처(`pred`·`web`·`pptx`) 하나를 쓴다 — 다른 출처는 그대로 둔다. 정렬된 JSON(결정적)."""
    if source not in OVERFLOW_SOURCES:
        raise ValueError(f"모르는 넘침 출처 {source!r} — {', '.join(OVERFLOW_SOURCES)}")
    d = Path(deck_dir)
    d.mkdir(parents=True, exist_ok=True)
    old = read_overflow_report(d)
    data = old if old and "_error" not in old else {"schema": OVERFLOW_SCHEMA, "sources": {}}
    data["schema"] = OVERFLOW_SCHEMA
    data["sources"][source] = {"status": status, "reason": reason, "ir_digest": digest,
                               "items": list(items)}
    p = d / OVERFLOW_REPORT
    p.write_bytes((json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return p


def items_from_build(warnings: Iterable[dict]) -> list[dict]:
    """PPTX 생성기 `BuildReport.warnings` → 넘침 예측 항목(`overflow_pred`만)."""
    return [{"slide_id": str(w.get("slide_id", "")), "msg": str(w.get("msg", ""))}
            for w in warnings if w.get("kind") == "overflow_pred"]


def items_from_web(measured: Iterable[dict]) -> list[dict]:
    """`html_deck.measure_overflow` 결과 → 넘친 장 항목(넘친 부분과 높이)."""
    out = []
    for m in measured:
        if not m.get("overflow"):
            continue
        parts = [f"{p.get('part')} {p.get('scroll')}>{p.get('client')}px"
                 for p in m.get("parts") or [] if (p.get("scroll") or 0) > (p.get("client") or 0) + 1]
        out.append({"slide_id": str(m.get("id", "")), "n": m.get("n"), "hidden": bool(m.get("hidden")),
                    "msg": "넘침 — " + (", ".join(parts) or "장")})
    return out


# ── 화면 글 (V98·V93·V94·V95) ──

STRUCTURE_TYPES = ("COVER", "TOC", "DIV")
# 화면에 그려지지 않는 칸 — 발표자 노트·식별자·그리기 지시 값(h1d 본보기 시험과 같은 목록 + 원본 SKIP의 치수)
_SCREEN_SKIP = frozenset({"id", "type", "notes", "plan_msg", "hidden", "word_wrap", "mark", "refs",
                          "kind", "src", "tone", "fmt", "widths", "ratios", "highlight", "axis",
                          "logo", "left_w", "label_w", "chart_w", "height", "row_max", "size", "max",
                          "from", "highlight_first", "emphasis"})
_COMMON_ORDER = ("chap", "crumb", "item", "headline", "badge", "takeaway", "source")


def _strip_slots(key: str, value: list) -> list:
    """색 칸 목록(수치 카드·kpis·흐름 단계·층)의 색 이름 칸을 뺀다 — 「주의」·「grey」는 화면 글이 아니라 그리기
    지시 값이다(한국어 뜻 이름을 색 칸에 쓰게 되면서, V-58)."""
    pos = _COLOR_SLOT.get(key)
    if pos is None:
        return value
    return [[*v[:pos], *v[pos + 1:]] if isinstance(v, (list, tuple)) and len(v) > pos
            and isinstance(v[pos], str) and v[pos] in _ALL_TONES else v for v in value]


def _texts(value: Any, key: str = "") -> list[str]:
    if key in _SCREEN_SKIP:
        return []
    if key == "image" and isinstance(value, str):  # 표지 그림 경로
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        return [str(value)]
    if isinstance(value, dict):
        return [t for k, v in value.items() for t in _texts(v, str(k))]
    if isinstance(value, list):
        return [t for v in _strip_slots(key, value) for t in _texts(v, key)]
    return []


_USER_COMMON = frozenset({"id", "type", "crumb", "item", "headline", "source", "takeaway", "badge", "notes",
                          "hidden", "chap", "refs", "mark", "plan_msg", "word_wrap"})


def _body_items(slide: dict) -> list[tuple[str, Any]]:
    """본문 칸 — 사용자 장 유형(slide_types)의 body는 원본 필드 전부라 공통 칸(위에서 이미 셈)은 뺀다."""
    body = slide.get("body") or {}
    if slide.get("user_type"):
        return [(k, v) for k, v in body.items() if k not in _USER_COMMON]
    return list(body.items())


def screen_fields(slide: dict) -> list[tuple[str, str]]:
    """(칸 이름, 화면 글) — 칸 이름은 기획 낱말 사전 `labels.scope`가 쓰는 이름: 공통 칸(headline·crumb·item·
    chap·badge·takeaway·source) · 구조 장 `<유형>.<필드>`(DIV.name·TOC.items·COVER.title1 …) · 본문 장 `body`."""
    out: list[tuple[str, str]] = []
    for k in _COMMON_ORDER:
        v = slide.get(k)
        if v:
            out += [(k, t) for t in _texts(v, k)]
    stype = str(slide.get("type", ""))
    for k, v in _body_items(slide):
        field = f"{stype}.{k}" if stype in STRUCTURE_TYPES else "body"
        out += [(field, t) for t in _texts(v, str(k))]
    return out


def _plain(s: str) -> str:
    return re.sub(r"<br\s*/?>", " ", str(s).replace("**", "")).strip()


def screen_chars(slide: dict) -> int:
    """화면 글 글자 수(빈칸 뺌) — 장 머리 표식(장 알약·절 경로·출처 줄)은 빼고 헤드라인·본문·시사점만."""
    chrome = {"chap", "crumb", "source", "badge"}
    return sum(len(re.sub(r"\s+", "", _plain(t))) for f, t in screen_fields(slide) if f not in chrome)


def plan_word_hits(fields: Iterable[tuple[str, str]], d: dict) -> list[tuple[str, str, str]]:
    """기획 낱말 사전(`deck_plan_words.json`)의 적용 규칙 그대로 — (칸, 화면 글, 맞은 꼴).

    ① 굵게 표식을 걷고 ② exclude(고유 이름)를 먼저 지운 뒤 ③ phrases는 어느 칸이든 부분 일치 ④ patterns(정규식)도
    어느 칸이든 ⑤ labels.items는 labels.scope 칸에서 칸 전체가 그 낱말일 때만."""
    phrases = [str(x) for x in d.get("phrases") or [] if str(x)]
    exclude = [str(x) for x in d.get("exclude") or [] if str(x)]
    patterns = [re.compile(str(p)) for p in d.get("patterns") or [] if str(p)]
    labels = d.get("labels") or {}
    items = {str(x) for x in labels.get("items") or []}
    scope = {str(x) for x in labels.get("scope") or []}
    out: list[tuple[str, str, str]] = []
    for field, text in fields:
        plain = _plain(text)
        for ex in exclude:
            plain = plain.replace(ex, " ")
        out += [(field, text, w) for w in phrases if w in plain]
        out += [(field, text, m.group(0)) for rx in patterns for m in rx.finditer(plain)]
        if field in scope and plain.strip() in items:
            out.append((field, text, plain.strip()))
    return out


# 회색(기존·중립)이 아닌 색 — 원본 이름·뜻 이름·한국어 뜻 이름(spec.TONES 한 벌, V-58)
EMPHASIS_TONES = frozenset(k for k, m in TONES.items() if m in HOT_MEANINGS)
_EMPH_FIELDS = ("headline", "takeaway", "crumb", "item", "badge")


_ALL_TONES = frozenset(TONES)
# 색 칸이 있는 항목 목록 — 칸 자리(원본 설계 규칙): 수치 카드·kpis [이름, 값, 설명, 색] · 흐름 단계 [제목, 본문, 색] ·
# 층 [이름, 본문, 색] · T9 카드 {tone}. 표·매트릭스·타임라인 칸 글은 색 칸이 아니다(「risk」라는 글일 뿐)
_COLOR_SLOT = {"cards": 3, "items": 3, "steps": 2, "layers": 2}


def _slot_color(item: Any, pos: int) -> str | None:
    if isinstance(item, dict):
        t = item.get("tone")
        return t if isinstance(t, str) and t in _ALL_TONES else None
    if isinstance(item, (list, tuple)) and len(item) > pos:
        t = item[pos]
        return t if isinstance(t, str) and t in _ALL_TONES else None
    return None


def _list_emph(items: list, pos: int) -> int:
    """색 칸 목록의 강조 수 — 회색 사이에 칠한 칸·같은 색 여러 칸은 칸마다 강조. 칠한 칸이 모두 회색이 아니고 뜻 색이
    둘 이상이면 범주 색(KPI 3색·단계별 색·대비 장의 두 편)이라 강조가 아니다(roles.yaml emphasis_rule — 강조는 결론 값)."""
    colors = [c for c in (_slot_color(it, pos) for it in items) if c]
    hot = [c for c in colors if c in EMPHASIS_TONES]
    if len(set(hot)) >= 2 and len(hot) == len(colors):
        return 0
    return len(hot)


def _emph(value: Any, key: str = "") -> int:
    """강조 자리 — highlight(목록이면 칸마다) · 색 칸(`_list_emph`) · 홀로 선 시각의 tone · 굵게 `**…**`."""
    if isinstance(value, dict):
        n = 0
        if "highlight" in value:
            h = value["highlight"]
            n = len(h) if isinstance(h, (list, tuple)) else (0 if h is None else 1)
        t = value.get("tone")
        if key != "_item" and isinstance(t, str) and t in EMPHASIS_TONES and "highlight" not in value:
            n += 1  # 목록 밖 시각 하나에 단 tone(highlight가 있으면 tone은 그 막대의 뜻 — 따로 세지 않음)
        return n + sum(_emph(v, str(k)) for k, v in value.items()
                       if k not in ("notes", "highlight", "tone"))
    if isinstance(value, list):
        n = _list_emph(value, _COLOR_SLOT[key]) if key in _COLOR_SLOT else 0
        return n + sum(_emph(v, "_item") for v in value)
    if isinstance(value, str):
        return value.count("**") // 2  # 글은 굵게만 — 색 이름 글은 강조가 아니다
    return 0


def emphasis_count(slide: dict) -> int:
    """장 하나의 강조 자리 수 — 본문 + 헤드라인·시사점·절 경로·항 제목·배지(노트 제외) + 강조 칸 `emphasis`
    (뜻 색이든 굵기만이든 자리 하나, V-58)."""
    return (_emph(slide.get("body") or {}) + sum(_emph(slide.get(k) or "", k) for k in _EMPH_FIELDS)
            + (1 if slide.get("emphasis") else 0))


_VISUAL_KEYS = ("visuals", "side", "chart", "table", "diagram", "matrix", "timeline", "gantt")


def has_visual(slide: dict) -> bool:
    b = slide.get("body") or {}
    return any(b.get(k) for k in _VISUAL_KEYS) or isinstance(b.get("image"), dict)


# 글 줄의 종류(V93·V94) — 문장 칸은 prose, 이름표 칸은 heading, 그 밖의 본문 칸(표·카드·차트 글)은 table
_PROSE_KEYS = frozenset({"headline", "takeaway", "lead", "bullets", "note", "body", "desc", "caption",
                         "subtitle", "text"})
_HEADING_KEYS = frozenset({"chap", "crumb", "item", "badge", "name", "title", "title1", "title2",
                           "kicker", "items", "sections"})


def text_lines(slide: dict) -> list[tuple[str, str, str]]:
    """(칸, 종류, 글 한 줄) — 화면 글을 줄(`\\n`·`<br>`)로 나눈다. 출처 줄은 남의 글 표기라 뺀다."""
    out: list[tuple[str, str, str]] = []

    def add(field: str, key: str, value: Any, kind: str | None = None) -> None:
        if key in _SCREEN_SKIP or (key == "image" and isinstance(value, str)):
            return
        if isinstance(value, dict):
            for k, v in value.items():
                add(field, str(k), v, kind)
            return
        if isinstance(value, list):
            for v in _strip_slots(key, value):
                add(field, key, v, kind)
            return
        if not isinstance(value, str):
            return
        k = kind or ("prose" if key in _PROSE_KEYS else "heading" if key in _HEADING_KEYS else "table")
        for ln in re.split(r"\n|<br\s*/?>", value):
            if ln.strip():
                out.append((field, k, ln.strip()))

    for k in _COMMON_ORDER:
        if k != "source" and slide.get(k):
            add(k, k, slide[k])
    stype = str(slide.get("type", ""))
    for k, v in _body_items(slide):
        # 카드·표·매트릭스·차트 안의 글은 칸 이름과 무관하게 이름표·값(table) — 카드 설명 같은 문장도 짧은 칸 글
        inner = "table" if k in ("cards", "table", "matrix", "chart", "visuals", "side", "timeline",
                                 "gantt", "diagram", "stats") else None
        add(f"{stype}.{k}" if stype in STRUCTURE_TYPES else k, str(k), v, inner)
    return out
