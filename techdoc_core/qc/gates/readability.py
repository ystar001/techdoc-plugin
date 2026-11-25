"""가독성 게이트 — 무시각 글 덩어리·핵심요약 존재·핵심요약 속 REF·끊긴 표 (v1.12-c5, F71⑤).

자식 프로젝트가 따로 쓰던 가독성 점검(시각 밀도·무시각 글 덩어리·핵심요약·표 결함)을 qc로 옮긴다.
지표 5종 중 이미 있는 게이트가 재는 것은 새로 만들지 않고 대응만 둔다(F111 — 같은 결함을 두 게이트가
세지 않는다). 대응은 `READABILITY_INDICATORS`:

- 시각 밀도 → `PLG-FG-visual_density`(format_gate F50). 기본 기준(4,000자당 1개)은 그대로 두고,
  `extra.readability.min_visual_per_1000`을 실으면 천 자당 기준으로 판정한다(`visual_density_issue`
  — 표·mermaid·차트·이미지·상자를 센다). 천 자당 1.0 같은 값은 한 시리즈의 관례라 본체 기본이 아니다(E17).
- 무시각 글 덩어리 → `PLG-RD-text_wall`(새 게이트, 기본 1,000자 `extra.readability.max_text_run`)
- 핵심요약 존재 → `PLG-RD-quick_summary_missing`(새 게이트). methodology는 V21이 같은 것을 세므로 문서
  종류 묶음이 끈다.
- 핵심요약 속 REF → `PLG-RD-quick_summary_ref`(새 게이트 — V21은 REF를 보지 않는다)
- 표 결함 → V15(표 뒤 빈 줄)·V91(렌더 뒤 원시 파이프) + `PLG-RD-table_split`(행 사이 빈 줄로 끊긴 표 —
  웹북은 렌더 때 이어 붙이지만 원고 결함으로 알린다)

수준은 모두 본체 「경고」(E18 ④ — 가독성은 품질 규칙이지만 처음 쓰는 문서를 멈추지 않는다). 문서 종류·
시리즈 설정(`gates.level`)이 올린다. 분량을 자르라는 지적은 없다 — 글 덩어리는 표·그림·상자로 나누라는 안내다.
"""
from __future__ import annotations

import re

from techdoc_core.card_id import parse_card_id_parts
from techdoc_core.qc.card_text import card_level_fields, sections_of
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import Finding, GateOutput, Sample, gate, sample_model

READABILITY_INDICATORS: dict[str, tuple[str, ...]] = {
    "visual_density": ("PLG-FG-visual_density",),
    "text_wall": ("PLG-RD-text_wall",),
    "quick_summary_present": ("PLG-RD-quick_summary_missing",),
    "quick_summary_no_ref": ("PLG-RD-quick_summary_ref",),
    "table_defects": ("V15", "V91", "PLG-RD-table_split"),
}

DEFAULT_MAX_TEXT_RUN = 1000  # 표·그림·상자 없이 이어지는 글의 상한(자) — 넘으면 나누라는 경고

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_ROW = re.compile(r"^\s*\|.*\|\s*$")
_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$")
_IMG = re.compile(r"^\s*!\[[^\]]*\]\([^)]*\)")
_CALLOUT = re.compile(r"^(\s*)!!!\s+\S+")
# 카드 블록이 HTML 조각(standard 모드)일 때의 시각 요소
_HTML_VISUAL = re.compile(r"<(table|figure|pre|svg)\b.*?</\1\s*>|<img\b[^>]*>", re.S | re.I)
_TAG = re.compile(r"<[A-Za-z/!][^>]*>")
_REF = re.compile(r"REF-\d{3,4}")


def _cfg(model: DocModel) -> dict:
    v = (model.extra or {}).get("readability")
    return v if isinstance(v, dict) else {}


def _card(body: str, **kw) -> dict:
    return {"sections": {"s1": {"title": "본문", "body": body}}, **kw}


# ── 측정 ────────────────────────────────────────────────────────────────

def text_runs(body: str) -> list[tuple[int, str]]:
    """시각 요소(펜스 도표·코드·표·이미지·상자·HTML 표·그림)로 나눈 글 덩어리 → [(글자 수, 첫머리)].

    글자 수는 HTML 태그를 뺀 글자, 빈 줄은 덩어리를 끊지 않는다(문단 여럿이 이어진 벽도 벽이다).
    """
    body = _HTML_VISUAL.sub("\n\x00\n", body or "")
    runs: list[tuple[int, str]] = []
    cur, head = 0, ""
    fence: str | None = None
    box_indent: int | None = None

    def cut():
        nonlocal cur, head
        if cur:
            runs.append((cur, head))
        cur, head = 0, ""

    for ln in body.split("\n"):
        fm = _FENCE.match(ln)
        if fence is not None:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence):
                fence = None
            continue
        if fm:
            cut()
            fence = fm.group(1)
            continue
        if box_indent is not None:
            if not ln.strip() or len(ln) - len(ln.lstrip()) > box_indent:
                continue
            box_indent = None
        cm = _CALLOUT.match(ln)
        if cm:
            cut()
            box_indent = len(cm.group(1))
            continue
        if "\x00" in ln or _ROW.match(ln) or _IMG.match(ln):
            cut()
            continue
        text = _TAG.sub("", ln).strip()
        if text:
            if not head:
                head = text[:20]
            cur += len(text)
    cut()
    return runs


def count_visuals(body: str) -> int:
    """시각 요소 수 — 표·mermaid·차트·이미지·상자(F71 원본 계수에 이미지·HTML 시각 요소를 더함)."""
    body = body or ""
    tables = len(re.findall(r"(?m)^\s*\|.+\|\s*\n\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$", body))
    fences = len(re.findall(r"(?m)^\s*`{3,}\s*(?:mermaid|chart)\b", body))
    images = len(re.findall(r"!\[[^\]]*\]\([^)]+\)", body))
    boxes = len(re.findall(r"(?m)^\s*!!!\s+\S+", body))
    html = len(_HTML_VISUAL.findall(body))
    return tables + fences + images + boxes + html


def visual_density_issue(body: str, per_1000: float) -> str | None:
    """천 자당 시각 요소 하한 판정 — 천 자 미만 글은 보지 않는다. 지적 글 또는 None."""
    chars = len(_TAG.sub("", body or ""))
    if chars < 1000:
        return None
    vis = count_visuals(body)
    density = vis / (chars / 1000)
    if density + 1e-9 >= per_1000:
        return None
    return (f"본문 {chars}자에 시각 요소(표·그림·차트·상자) {vis}개 — 천 자당 {density:.2f}개"
            f"(기준 {per_1000:g}개 이상), 가독성을 위해 표·그림·차트·상자를 더한다")


def _body_card(cid: str, card: dict, model: DocModel) -> bool:
    """핵심요약을 두는 카드 — 본문·별첨 카드이고 섹션(블록) 글이 있는 것. 앞붙이(0.x)는 두지 않는다."""
    kind = parse_card_id_parts(cid.split("~")[0], model.numbering).kind
    return kind in ("body", "appendix") and any(b.strip() for _k, _t, b in sections_of(card))


# ── 게이트 ──────────────────────────────────────────────────────────────

@gate("PLG-RD-text_wall", samples=[
    Sample(sample_model(cards={"1.1": _card("가" * 1200)}), expect=1),
    Sample(sample_model(cards={"1.1": _card("가" * 600 + "\n\n| a | b |\n|---|---|\n\n" + "나" * 600)}),
           expect=0),
])
def text_wall(model: DocModel) -> GateOutput:
    """표·그림·차트·상자 없이 이어지는 글 덩어리가 상한(기본 1,000자)을 넘는다 — 나눠 시각 요소를 넣는다."""
    limit = int(_cfg(model).get("max_text_run") or DEFAULT_MAX_TEXT_RUN)
    out: list[Finding] = []
    for cid, card in model.cards.items():
        for key, _title, body in sections_of(card):
            for n, head in text_runs(body):
                if n > limit:
                    out.append(Finding(f"{cid}|{key}: 글 덩어리",
                                       f"{cid}·{key} 시각 요소 없이 이어진 글 {n}자(> {limit}) — "
                                       f"「{head}…」 표·그림·상자로 나눈다"))
    return GateOutput(len(model.cards), out)


@gate("PLG-RD-quick_summary_missing", samples=[
    Sample(sample_model(cards={"1.1": _card("본문이다.")}), expect=1),
    Sample(sample_model(cards={"1.1": _card("본문이다.", quick_summary={
        "summary": "토양 수분 센서는 관수량을 18% 줄였다."})}), expect=0),
])
def quick_summary_missing(model: DocModel) -> GateOutput:
    """본문·별첨 카드에 핵심요약(`quick_summary`)이 없다 — 앞붙이(0.x)는 요약을 두지 않는다."""
    out: list[Finding] = []
    targets = 0
    for cid, card in model.cards.items():
        if not _body_card(cid, card, model):
            continue
        targets += 1
        if not any(k == "quick_summary" for k, _t, _b in card_level_fields(card)):
            out.append(Finding(f"{cid}|-: 핵심요약", f"{cid} 핵심요약(quick_summary)이 없다"))
    return GateOutput(targets, out)


@gate("PLG-RD-quick_summary_ref", samples=[
    Sample(sample_model(cards={"1.1": _card("x", quick_summary={"summary": "18% 줄였다 [REF-012]."})}),
           expect=1),
    Sample(sample_model(cards={"1.1": _card("x", quick_summary="18% 줄였다.")}), expect=0),
])
def quick_summary_ref(model: DocModel) -> GateOutput:
    """핵심요약 안 REF 토큰 — 요약은 독자가 먼저 읽는 요점이라 근거 표기는 본문이 단다."""
    out: list[Finding] = []
    targets = 0
    for cid, card in model.cards.items():
        qs = [b for k, _t, b in card_level_fields(card) if k == "quick_summary"]
        if not qs:
            continue
        targets += 1
        refs = sorted(set(_REF.findall("\n".join(qs))))
        if refs:
            out.append(Finding(f"{cid}|-: 핵심요약",
                               f"{cid} 핵심요약에 근거 번호 {', '.join(refs[:5])} — 본문으로 옮긴다"))
    return GateOutput(targets, out)


def table_splits(body: str) -> list[tuple[int, str]]:
    """빈 줄로 끊긴 표 — (줄 번호, 끊긴 뒤 행). 빈 줄 뒤 행이 새 표의 머리행(다음 줄이 구분선)이면 아님."""
    lines = (body or "").split("\n")
    out: list[tuple[int, str]] = []
    fence: str | None = None
    for i, ln in enumerate(lines):
        fm = _FENCE.match(ln)
        if fence is not None:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence):
                fence = None
            continue
        if fm:
            fence = fm.group(1)
            continue
        if not _ROW.match(ln):
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j == i + 1 or j >= len(lines) or not _ROW.match(lines[j]):
            continue
        new_table = (not _SEP.match(lines[j]) and j + 1 < len(lines) and _SEP.match(lines[j + 1]))
        if not new_table:
            out.append((j + 1, lines[j].strip()[:40]))
    return out


@gate("PLG-RD-table_split", samples=[
    Sample(sample_model(cards={"1.1": _card("| a | b |\n\n|---|---|\n| 1 | 2 |")}), expect=1),
    Sample(sample_model(cards={"1.1": _card("| a | b |\n|---|---|\n| 1 | 2 |")}), expect=0),
])
def table_split(model: DocModel) -> GateOutput:
    """표 행 사이 빈 줄 — 마크다운이 표를 둘로 끊어 머리행·구분선이 원시 파이프 글로 남는다."""
    out: list[Finding] = []
    for cid, card in model.cards.items():
        for key, _title, body in sections_of(card):
            for line, row in table_splits(body):
                out.append(Finding(f"{cid}|{key}: 표 끊김",
                                   f"{cid}·{key} {line}번째 줄 표가 빈 줄로 끊김 — 「{row}」"))
    return GateOutput(len(model.cards), out)
