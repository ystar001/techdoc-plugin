"""사람 검토 규칙의 관점 — reviewer 호출에 규칙을 넣는 길 (v1.12-f8, F104 ③ · 설계 D9·D17).

규칙 대장의 `enforce: [{review: <검토자>, level: 사람}]`는 사람(또는 reviewer subagent)이 집행한다.
설계 D9의 관점 여섯(분야·현장·정책·문장·디자인·일관성)으로 묶어, 그 관점의 reviewer를 부를 때
규칙 id와 한 줄 제목을 지시문 자리 `<!-- techdoc:review-rules -->`에 넣는다(`scripts.review_rules`).

- 공개 본체 규칙은 review 항목에 `perspective`를 싣는다(v1.11-c~k4 생성물 `bundles/core/rules.yaml`에는
  `bundle_split`이 이 모듈의 `review_perspective`로 달았고, v1.12-k5부터 정본 `bundles/core/rules/<영역>.yaml`의
  `check: {means: review, ref: perspective:<관점>}`이 옛 꼴 보기로 같은 항목이 된다).
- 아래 층(문서 종류·분야·시리즈·프로젝트) 규칙에 `perspective`가 없으면 검토자 이름으로 가른다.
- 관점마다 지시문이 있다 — 분야는 tech·market, 정책은 policy, 일관성은 consistency, 디자인은
  `design_review.md`(요구 R4). 문장·현장은 아직 reviewer가 없어 「검토 관점 없음」으로 보고한다
  (관점 여섯 완성은 v2.0 D9).

LLM 호출 0회.
"""
from __future__ import annotations

from collections.abc import Mapping

REVIEW_RULES_MARK = "<!-- techdoc:review-rules -->"

# 관점 키 → 한국어 이름(설계 D9 순서)
PERSPECTIVES: dict[str, str] = {
    "domain": "분야",
    "field": "현장",
    "policy": "정책",
    "prose": "문장",
    "design": "디자인",
    "consistency": "일관성",
}

# 관점 → 그 관점의 reviewer 지시문(prompts/). 빈 튜플이면 아직 reviewer가 없다.
PERSPECTIVE_PROMPTS: dict[str, tuple[str, ...]] = {
    "domain": ("review_tech.md", "review_market.md"),
    "field": (),
    "policy": ("review_policy.md",),
    "prose": (),
    "design": ("design_review.md",),
    "consistency": ("review_consistency.md",),
}

# 편집 검토(v1.14, 설계 4.2) — `/techdoc-review --domain prose`는 사람 검토 규칙의 관점이 아니라 편집 결함 다섯을
# 보는 전용 갈래다. 지시문은 따로 두고, `PERSPECTIVE_PROMPTS["prose"]`는 빈 채로 둔다 — 문장 관점의 사람 검토 규칙은
# 편집 검토에 맡기지 않고 계속 「검토 관점 없음」으로 보고한다(그 가운데 문단을 없애라는 규칙이 「줄이지 않는다」와 부딪힘).
EDIT_PERSPECTIVE = "prose"
EDIT_REVIEW_PROMPT = "review_prose.md"

# 공개판에 싣는 검토자 이름 — 관점마다 하나(대장의 세부 검토자 이름은 비공개 대장에 남는다)
PUBLIC_REVIEWER: dict[str, str] = {
    "domain": "분야 전문가",
    "field": "현장 실무자",
    "policy": "정책 전문가",
    "prose": "문장·독자 검토",
    "design": "디자인 검토자",
    "consistency": "조정자",
}

# CLI·reviewer 도메인 이름 → 관점 키. 지금 reviewer 도메인(tech·market·policy·consistency)과
# 한국어 관점 이름을 모두 받는다.
PERSPECTIVE_ALIASES: dict[str, str] = {
    **{k: k for k in PERSPECTIVES},
    **{v: k for k, v in PERSPECTIVES.items()},
    "tech": "domain",
    "market": "domain",
    # v1.13 q4 — 검토 관점 「독자」로 불러도 사람 검토 규칙은 문장·독자 묶음(prose)에서 낸다(규칙 묶기는 여섯 그대로)
    "독자": "prose",
    "reader": "prose",
}
# 검토자가 절마다 판정할 때 쓰는 관점 일곱(v1.13 q4) — 설계 D9 여섯 + 독자
READER_PERSPECTIVE = "독자"

# 검토자 이름 → 관점. 앞에서부터 처음 맞는 낱말이 이긴다(「독립 디자인 검토자 + 조정자」는 디자인).
_LABEL_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("policy", ("정책",)),
    ("design", ("디자인", "디자이너", "표지", "인쇄", "시각화")),
    ("prose", ("독자", "문장", "절 설계")),
    ("field", ("현장",)),
    ("consistency", ("조정자", "편 사이", "구조 검토", "품질점검", "제작자", "사람 검토")),
    ("domain", ("전문가", "내용 검토", "원고 검토", "덱 검토")),
)


def resolve_perspective(name: str) -> str:
    """CLI 관점 이름(tech·market·policy·consistency·design·domain·…·한국어) → 관점 키.

    모르는 이름은 ValueError — 조용히 다른 관점으로 넘기지 않는다."""
    key = PERSPECTIVE_ALIASES.get(str(name).strip())
    if key is None:
        known = "·".join(sorted(PERSPECTIVE_ALIASES))
        raise ValueError(f"모르는 검토 관점: {name!r} (받는 이름: {known})")
    return key


def review_perspective(label: str) -> str | None:
    """대장의 검토자 이름(`분야 전문가(원문 대조)`·`조정자`·…) → 관점 키. 가를 수 없으면 None.

    괄호 속은 검토 방법 메모라 이름 머리로 먼저 가른다(「조정자(배포본을 열어 … 인쇄 허용)」는 일관성).
    정책만은 괄호 속에서도 본다(「분야 전문가(정책)」). 사용자 확인·수락은 관점이 아니라 None."""
    text = str(label or "")
    if "정책" in text:
        return "policy"
    for part in (text.split("(")[0], text):
        for key, words in _LABEL_RULES:
            if any(w in part for w in words):
                return key
    return None


def review_entries(rule) -> list[dict]:
    """규칙(RuleSpec 또는 dict)의 review 집행 항목 — 각 항목에 관점(`perspective`)을 채운 사본."""
    enforce = rule.get("enforce") if isinstance(rule, Mapping) else getattr(rule, "enforce", [])
    out: list[dict] = []
    for e in enforce or []:
        if not isinstance(e, Mapping) or not e.get("review"):
            continue
        p = str(e.get("perspective") or "") or review_perspective(str(e["review"])) or ""
        out.append({**e, "perspective": p})
    return out


def public_review_entries(rule: Mapping) -> list[dict]:
    """대장 행 → 공개판 review 항목 `{review, level, perspective}` — 관점마다 하나.

    검토자 이름은 관점의 일반 이름(`PUBLIC_REVIEWER`)으로 싣는다. 가를 수 없는 이름은 싣지 않고
    호출부(`bundle_split`)가 보고한다."""
    out: list[dict] = []
    seen: set[str] = set()
    for e in review_entries(rule):
        p = e["perspective"]
        if not p or p in seen:
            continue
        seen.add(p)
        out.append({"review": PUBLIC_REVIEWER[p], "level": str(e.get("level") or "사람"),
                    "perspective": p})
    return out


def group_review_rules(specs: Mapping) -> dict[str, list[tuple[str, str]]]:
    """{규칙 id: 규칙} → {관점 키: [(id, 제목)]}. 관점이 없는 항목은 키 `""`(미분류).

    한 규칙이 같은 관점에 두 번 걸려도 한 번만. 순서는 id 순(결정적)."""
    groups: dict[str, list[tuple[str, str]]] = {k: [] for k in PERSPECTIVES}
    for rid in sorted(specs):
        rule = specs[rid]
        title = rule.get("title") if isinstance(rule, Mapping) else getattr(rule, "title", "")
        for p in dict.fromkeys(e["perspective"] for e in review_entries(rule)):
            groups.setdefault(p, []).append((rid, str(title or "")))
    return groups


def unassigned_perspectives(groups: Mapping[str, list]) -> dict[str, list[tuple[str, str]]]:
    """reviewer 지시문이 없는 관점 → 그 관점의 규칙(「검토 관점 없음」 목록). 규칙이 없어도 싣는다."""
    return {p: list(groups.get(p, [])) for p in PERSPECTIVES if not PERSPECTIVE_PROMPTS[p]}
