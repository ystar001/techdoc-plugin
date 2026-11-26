"""덱 게이트 — V96 덱 수치 대조 · V97 덱 용량·넘침 · V98 기획 노출·디자인 기계 검사 (v1.12-h4, E23-1·E25).

입력은 출력 모델의 덱(`OutputModel.deck` = `DeckOutput`, 어댑터 `build_deck_model`) — 덱 IR 슬라이드 dict·수치 대조
원고 글·넘침 보고. 덱이 없으면 셋 다 대상 없음(no-target). 지적 위치는 `덱:<장 id>`(칸이 있으면 `덱:<장 id>:<칸>`).

- **V96 덱 수치 대조**(본체 경고): 장 글(헤드라인·글머리·표·차트·카드·takeaway)의 숫자가 원고(TechDoc 덱 = 그 판의
  책 IR md, 껍데기 = 설정 `sources` 글롭)에 없으면 지적. 원본 numcheck의 SKIP 키·`numcheck_skip_types`·발표자 노트
  제외 그대로, 숫자 정규화는 `techdoc_core.textnum`(i4 판 사실 보존과 같은 함수). 원고를 못 찾으면 그 사실을 알린다.
- **V97 덱 용량·넘침**(본체 막음): ⓐ 용량 상한(`spec.check_limits` — 헤드라인 40자·글머리 5개·표 8행 5열 …) 넘음은
  알림 지적(`advisory`) — 넘치면 나눈다(P0-02), 자르지 않는다. 알림만 있으면 엔진이 경고로 낮춘다.
  ⓑ 넘침 예측(생성기 글꼴 측정)·실측(웹 scrollHeight·PowerPoint 렌더)의 넘침은 **막음** — 그려진 글이 상자 밖이면
  결함이다. 측정이 지금 덱 IR과 다르면(낡은 측정) 그 출처의 지적은 알림으로 낮추고 다시 재라고 알린다.
  건너뛴 측정(PowerPoint 없음 등)은 확인 목록(기록만)에.
- **V98 기획 노출·디자인**(본체 경고, 결정 E25 「기획은 무대 뒤에」): 화면 글(발표자 노트 제외)의 기획 낱말·
  메시지 id(사전 `dicts/deck_plan_words.json`, 적용 규칙은 그 `_note`) · 자기 선언 문장(V24·V56 꼴, F114 사전
  `meta_self_reference.json`) · 구조 이름표만 단 목차·간지 → 「내용으로 바꿔 쓰기」 · 장마다 강조 2곳 이상(차트
  highlight 칸마다·색 칸의 회색 아닌 칸(범주 색 묶음은 빼고)·굵게 — `roles.yaml emphasis_rule` 「강조는 장마다 한 곳」,
  셈은 `deck.checks.emphasis_count`) · 쓰임새 글 밀도 안내
  넘음(`usages.yaml` density_level → `gate_limits.json` V98 — 상한 아님, 나누기 안내. 숨김 장·구조 장 제외).

LLM 0회.
"""
from __future__ import annotations

import re
from functools import lru_cache

from techdoc_core.deck.checks import (
    OVERFLOW_REPORT,
    OVERFLOW_SOURCES,
    STRUCTURE_TYPES,
    capacity_issues,
    check_numbers,
    emphasis_count,
    plan_word_hits,
    screen_chars,
    screen_fields,
)
from techdoc_core.qc.dicts import layers_key, load_dict
from techdoc_core.qc.model import DeckOutput, DocModel, OutputModel
from techdoc_core.qc.registry import (
    ADVISORY_KIND,
    RECORD_KIND,
    Finding,
    GateOutput,
    Sample,
    gate,
    sample_model,
)

__all__ = ["v96_deck_numbers", "v97_deck_capacity", "v98_deck_design", "v98_issues"]


def _deck(model: DocModel) -> DeckOutput | None:
    return model.output.deck if model.output is not None else None


def _sid(slide: dict) -> str:
    return str(slide.get("id", ""))


# ═══ V96 덱 수치 대조 ═══

def _sample_deck(slides: list[dict], source: str | None = "값은 345이다.", overflow=None,
                 digest: str = "") -> DocModel:
    deck = DeckOutput(path="deck.json", slides=tuple(slides), source_text=source,
                      source_files=("C1.md",) if source is not None else (), source_kind="IR md",
                      overflow=overflow, ir_digest=digest)
    return sample_model(output=OutputModel(deck=deck))


def _s(sid: str, stype: str = "T1", headline: str = "결론", body: dict | None = None, **kw) -> dict:
    return {"id": sid, "type": stype, "headline": headline, "body": body or {"bullets": ["가"]}, **kw}


@gate("V96", samples=[
    Sample(_sample_deck([_s("a", headline="345와 678")]), 1),
    Sample(_sample_deck([_s("a", headline="345", notes="노트의 999")]), 0),
])
def v96_deck_numbers(model: DocModel) -> GateOutput:
    d = _deck(model)
    if d is None:
        return GateOutput(0)
    skip = set(d.skip_types)
    targets = sum(1 for s in d.slides if s.get("type") not in skip)
    out: list[Finding] = [Finding(f"덱:{d.path}", f"{e} — 원고를 확인한다", ADVISORY_KIND)
                          for e in d.errors if "원고" in e]
    if d.source_text is None:
        out.append(Finding(f"덱:{d.path}", "수치 대조 원고를 찾지 못함 — 덱 숫자를 대조하지 못했다(TechDoc 덱은 "
                                          "책 IR `render/ir/`, 껍데기는 설정 sources)"))
        return GateOutput(targets, out)
    for m in check_numbers(d.slides, d.source_text, skip):
        out.append(Finding(f"덱:{m.slide_id}",
                           f"원고({d.source_kind})에 없는 숫자 {', '.join(m.numbers)} — 계산값이거나 오기다. "
                           "원고 값을 그대로 쓰거나, 계산값이면 원고에 근거를 둔다"))
    return GateOutput(targets, out)


# ═══ V97 덱 용량·넘침 ═══

_SPLIT = "넘치면 나눈다 — 자르지 말고 장을 나누거나 부록·원고 참조로 돌린다"
_DEFECT = "그려진 글이 상자 밖 = 결함 — 장을 나누거나 글을 옮긴다(글자를 줄여 맞추지 않는다)"


def _overflow_findings(d: DeckOutput) -> list[Finding]:
    rep = d.overflow
    if not rep:
        return []
    if "_error" in rep:
        return [Finding(f"덱:{OVERFLOW_REPORT}", f"넘침 보고를 읽지 못함 — {rep['_error']} (다시 잰다)",
                        ADVISORY_KIND)]
    out: list[Finding] = []
    order = list(OVERFLOW_SOURCES)
    for src in sorted(rep["sources"], key=lambda s: (order.index(s) if s in order else 99, s)):
        ent = rep["sources"][src] if isinstance(rep["sources"][src], dict) else {}
        label = OVERFLOW_SOURCES.get(src, src)
        status = str(ent.get("status", "ok"))
        if status != "ok":
            out.append(Finding(f"덱:{OVERFLOW_REPORT}", f"{label} {status} — {ent.get('reason', '')}".rstrip(" —"),
                               RECORD_KIND))
            continue
        stale = bool(d.ir_digest and ent.get("ir_digest") and ent["ir_digest"] != d.ir_digest)
        if stale:
            out.append(Finding(f"덱:{OVERFLOW_REPORT}",
                               f"{label} 측정이 지금 덱 IR과 다름(낡은 측정) — 다시 잰다", ADVISORY_KIND))
        for it in ent.get("items") or []:
            if not isinstance(it, dict):
                continue
            tail = " (낡은 측정)" if stale else ""
            hidden = " · 숨김 장" if it.get("hidden") else ""
            out.append(Finding(f"덱:{it.get('slide_id', '')}",
                               f"{label} 넘침{hidden} — {it.get('msg', '')}{tail}. {_DEFECT}",
                               ADVISORY_KIND if stale else ""))
    return out


_LONG = [f"글머리 {c}" for c in "가나다라마바"]


@gate("V97", samples=[
    Sample(_sample_deck([_s("a", stype="T2", body={"bullets": _LONG})]), 1),
    Sample(_sample_deck([_s("a")], overflow={"sources": {"web": {
        "status": "ok", "items": [{"slide_id": "a", "msg": "body 900>600px"}]}}}), 1),
    Sample(_sample_deck([_s("a")]), 0),
])
def v97_deck_capacity(model: DocModel) -> GateOutput:
    d = _deck(model)
    if d is None:
        return GateOutput(0)
    out: list[Finding] = []
    for s in d.slides:
        for msg in capacity_issues(s):
            out.append(Finding(f"덱:{_sid(s)}", f"용량 상한 넘음 {msg} — {_SPLIT}", ADVISORY_KIND))
    out += _overflow_findings(d)
    return GateOutput(len(d.slides), out)


# ═══ V98 기획 노출·디자인 기계 검사 (E25) ═══

_REWRITE = "내용으로 바꿔 쓰기(물음·결론으로) — 기획은 무대 뒤에, 의도는 발표자 노트에"


@lru_cache(maxsize=16)
def _words(layers: tuple = ()) -> dict:
    d = load_dict("deck_plan_words.json", list(layers))
    return d if isinstance(d, dict) else {}


@lru_cache(maxsize=16)
def _density_limits(layers: tuple = ()) -> dict[str, int]:
    d = load_dict("gate_limits.json", list(layers))
    v = (d.get("V98") or {}).get("density_chars") if isinstance(d, dict) else None
    return {str(k): int(n) for k, n in (v or {}).items()}


def _selfdecl(model: DocModel) -> list[re.Pattern]:
    """자기 선언 꼴 — V24 자칭 서술(사전 meta_self_reference.json, F114)과 V56 자기 선언(사전 self_declaration)."""
    from techdoc_core.qc.gates.sentences import _meta, _self_decl

    return [rx for label, rx in _meta(model) if label == "자칭 서술"] + [_self_decl(layers_key(model))]


def _usage_limit(usage, limits: dict[str, int]) -> tuple[int | None, str]:
    """쓰임새 → (글자 수 안내, 이름). 여럿이면 가장 넉넉한 안내(밀도 높은 쪽)."""
    from techdoc_core.plan import load_deck_usages

    table = load_deck_usages()
    best: tuple[int | None, str] = (None, "")
    for u in usage or ():
        info = table.get(str(u)) or {}
        n = limits.get(str(info.get("density_level", "")))
        if n is not None and (best[0] is None or n > best[0]):
            best = (n, f"{info.get('label', u)} · 밀도 {info.get('density_level')}")
    return best


def v98_issues(slides, *, usage=(), model: DocModel | None = None) -> list[tuple[str, str]]:
    """[(위치, 글)] — 기획 노출·자기 선언·구조 이름표·강조 2곳 이상·밀도 안내 넘음. 노트는 보지 않는다."""
    model = model or sample_model()
    key = layers_key(model)
    words = _words(key)
    selfdecl = _selfdecl(model)
    limit, ulabel = _usage_limit(usage, _density_limits(key))
    out: list[tuple[str, str]] = []
    for s in slides:
        sid = _sid(s)
        fields = screen_fields(s)
        for field, _text, hit in plan_word_hits(fields, words):
            out.append((f"덱:{sid}:{field}", f"기획 노출 「{hit}」 — {_REWRITE}"))
        for field, text in fields:
            plain = text.replace("**", "")
            for rx in selfdecl:
                for m in rx.finditer(plain):
                    out.append((f"덱:{sid}:{field}", f"자기 선언 「{m.group(0)[:40]}」 — {_REWRITE}"))
        n = emphasis_count(s)
        if n >= 2:
            out.append((f"덱:{sid}", f"강조 {n}곳 — 장마다 강조는 한 곳(그 장의 결론 값). 나머지는 중립색·보통 "
                                     "굵기로 두고, 둘 다 결론이면 장을 나눈다"))
        if limit is not None and not s.get("hidden") and s.get("type") not in STRUCTURE_TYPES:
            chars = screen_chars(s)
            if chars > limit:
                out.append((f"덱:{sid}", f"글 밀도 {chars}자 — 쓰임새({ulabel}) 안내 {limit}자 넘음(상한 아님). "
                                         "장을 나누거나 설명은 발표자 노트·부록으로"))
    return out


def _usage(model: DocModel) -> list[str]:
    plan = model.plan
    deck = getattr(plan, "deck", None) if plan is not None else None
    if deck is not None and deck.how.usage:
        return list(deck.how.usage)
    return [str(u) for u in ((model.extra or {}).get("deck") or {}).get("usage") or []]


@gate("V98", samples=[
    Sample(_sample_deck([_s("a", headline="본 발표의 목적은 도입 결정이다")]), 1),
    Sample(_sample_deck([_s("a", headline="빈 회의실이 돌아온다", notes="본 발표는 결정을 청한다")]), 0),
])
def v98_deck_design(model: DocModel) -> GateOutput:
    d = _deck(model)
    if d is None:
        return GateOutput(0)
    items = v98_issues(d.slides, usage=_usage(model), model=model)
    return GateOutput(len(d.slides), [Finding(loc, msg) for loc, msg in items])
