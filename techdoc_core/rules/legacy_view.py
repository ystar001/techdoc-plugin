"""옛 꼴 보기 — 규칙 기록(`techdoc-rule/2`) ↔ 옛 규칙 명세 행(RuleSpec) (v1.12-k5, 설계 A.2·J.2 k5).

k5에서 본체 규칙의 정본은 생성물 `bundles/core/rules.yaml`에서 손 정본 `bundles/core/rules/<영역>.yaml`
(규칙 기록 꼴)로 옮겼다. 옛 행을 읽던 곳(`bundles.loader.load_rule_specs` → `review_rules`·교정기 대응·
lint 실측)은 그대로 두고, 이 모듈이 규칙 기록을 옛 행으로 비춰 준다 — 게이트 동작은 바뀌지 않는다.

옛 `enforce` 항목과 규칙 기록 수단의 대응(왕복 손실 없음, 순서 보존):

| 옛 항목 | 규칙 기록 |
|---|---|
| `{gate, level}` | `check: {means: gate, ref, action}` |
| `{review, level: 사람, perspective}` | `check: {means: review, ref: perspective:<관점>, reviewer}` |
| `{tool: 검사기·교정기·생성기, level[, pending]}` | `check: {means: gate·fixer·template, tool, action[, pending]}` — 세부 도구 이름은 비공개라 `ref` 없음 |
| `{fixer}` | `achieve: {means: fixer, ref}` |

`tool` 항목은 F.2 집행 계산이 「check에 template·자동 fixer」를 받는 자리라 check에 둔다. 옛 공개판은
항목을 게이트 → 검토 → 도구 → 교정기 차례로 냈으므로(`bundle_split.public_rule`) check 차례 뒤에 achieve를
붙이면 원래 차례가 그대로 나온다.

공개 `status`(시리즈 편별 적용 상태)·`edition`(문구 바꿈 표시)은 걷어 비공개 provenance로 옮겼다. 옛 행의
`status`는 빈 값이다. `design_class`가 있는 규칙(출력·디자인 판정, v1.12-a1)은 옛 `basis`를 `rationale`로 비춘다.

LLM 호출 0회.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from techdoc_core.rules.schema import LEGACY_RULE_ID_PATTERN, Means, RuleRecord

__all__ = ["LegacyViewError", "core_rows", "enforce_to_means", "means_to_enforce",
           "record_to_row", "rows_from_records"]

LAYER_KO = {"core": "본체", "kind": "문서종류", "domain": "분야", "series": "시리즈", "project": "프로젝트"}
TOOL_MEANS = {"검사기": "gate", "교정기": "fixer", "생성기": "template"}
HUMAN_LEVEL = "사람"
PERSPECTIVE_REF = "perspective:"
_LEGACY_ID = re.compile(LEGACY_RULE_ID_PATTERN)
_GATE_KEYS = {"gate", "level"}
_REVIEW_KEYS = {"review", "level", "perspective"}
_TOOL_KEYS = {"tool", "level", "pending"}


class LegacyViewError(ValueError):
    """옛 enforce 항목을 규칙 기록 수단으로 옮길 수 없음(모르는 꼴)."""


def enforce_to_means(enforce: Iterable[Mapping]) -> tuple[list[dict], list[dict]]:
    """옛 `enforce` → (achieve, check) — 위 표의 대응. 모르는 꼴이면 LegacyViewError."""
    achieve: list[dict] = []
    check: list[dict] = []
    for e in enforce or []:
        keys = set(e)
        if "gate" in e and keys <= _GATE_KEYS:
            m = {"means": "gate", "ref": str(e["gate"])}
            if e.get("level"):
                m["action"] = str(e["level"])
            check.append(m)
        elif "review" in e and keys <= _REVIEW_KEYS:
            if e.get("level") != HUMAN_LEVEL:
                raise LegacyViewError(f"검토 항목의 level은 「{HUMAN_LEVEL}」이어야 함: {dict(e)}")
            m = {"means": "review", "ref": f"{PERSPECTIVE_REF}{e['perspective']}" if e.get("perspective")
                 else "", "reviewer": str(e["review"])}
            check.append(m)
        elif "tool" in e and keys <= _TOOL_KEYS:
            kind = str(e["tool"])
            if kind not in TOOL_MEANS:
                raise LegacyViewError(f"모르는 도구 종류 {kind!r} — 받는 것: {sorted(TOOL_MEANS)}")
            m = {"means": TOOL_MEANS[kind], "tool": kind}
            if e.get("level"):
                m["action"] = str(e["level"])
            if e.get("pending"):
                m["pending"] = str(e["pending"])
            check.append(m)
        elif keys == {"fixer"}:
            achieve.append({"means": "fixer", "ref": str(e["fixer"])})
        else:
            raise LegacyViewError(f"모르는 enforce 항목 꼴: {dict(e)}")
    return achieve, check


def _as_dict(m: Means | Mapping) -> dict:
    return m.model_dump() if isinstance(m, Means) else dict(m)


def means_to_enforce(achieve: Iterable[Means | Mapping], check: Iterable[Means | Mapping]) -> list[dict]:
    """(achieve, check) → 옛 `enforce`. 옛 꼴에 짝이 없는 수단(inject·measure·procedure 등)은 비추지 않는다."""
    out: list[dict] = []
    for raw in check or []:
        d = _as_dict(raw)
        means, ref, action = d.get("means"), str(d.get("ref") or ""), d.get("action")
        if d.get("tool"):
            e = {"tool": str(d["tool"]), "level": str(action or "")}
            if d.get("pending"):
                e["pending"] = str(d["pending"])
            out.append(e)
        elif means == "review" and d.get("reviewer"):
            persp = ref[len(PERSPECTIVE_REF):] if ref.startswith(PERSPECTIVE_REF) else ""
            out.append({"review": str(d["reviewer"]), "level": HUMAN_LEVEL, "perspective": persp})
        elif means == "gate" and ref:
            out.append({"gate": ref, "level": str(action or "")})
    for raw in achieve or []:
        d = _as_dict(raw)
        if d.get("means") == "fixer" and d.get("ref"):
            out.append({"fixer": str(d["ref"])})
    return out


def record_to_row(rec: RuleRecord) -> dict:
    """규칙 기록 → 옛 행(RuleSpec 필드). area는 시리즈 Q 대응(`legacy_area`), 없으면 영역 코드."""
    area = rec.legacy_area or (rec.scope.areas[0] if rec.scope.areas else "")
    row = {"id": rec.id, "title": rec.title, "rule": rec.statement, "core": list(rec.core),
           "area": area, "layer": LAYER_KO[rec.scope.layer], "status": "",
           "enforce": means_to_enforce(rec.achieve, rec.check)}
    if rec.design_class:
        row["design_class"] = rec.design_class
        row["basis"] = rec.rationale
    return row


def _natural(rule_id: str) -> tuple:
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", rule_id))


def rows_from_records(records: Iterable[RuleRecord]) -> list[dict]:
    """옛 id 꼴 규칙 기록만 옛 행으로(id 자연 순서). 참고(I) 등급과 새 접두 id(K-·QA-·…)는 옛 꼴에 자리가 없다."""
    recs = [r for r in records if r.level != "I" and _LEGACY_ID.match(r.id)]
    return [record_to_row(r) for r in sorted(recs, key=lambda r: _natural(r.id))]


def read_records(directory: Path) -> list[RuleRecord]:
    """층 폴더 `rules/*.yaml`(새 꼴)의 덮기 아닌 행 → RuleRecord 목록. 꼴 오류는 RuleLoadError."""
    from pydantic import ValidationError

    from techdoc_core.rules.exceptions import RuleLoadError
    from techdoc_core.rules.loader import RULES_DIR, read_rule_file

    out: list[RuleRecord] = []
    rdir = Path(directory) / RULES_DIR
    if not rdir.is_dir():
        return out
    for path in sorted(rdir.glob("*.yaml")):
        for i, row in enumerate(read_rule_file(path)):
            if row.get("override"):
                continue
            try:
                out.append(RuleRecord(**row))
            except (ValidationError, TypeError) as e:
                raise RuleLoadError(f"{path}[{i}] {row.get('id', '?')}: 기록 꼴 — {e}") from e
    return out


def core_rows(directory: Path | None = None) -> list[dict]:
    """본체 층 규칙을 옛 행 목록으로 — 옛 `bundles/core/rules.yaml`을 읽던 시험·도구의 자리."""
    if directory is None:
        from techdoc_core.bundles.loader import core_bundle_dir

        directory = core_bundle_dir()
    return rows_from_records(read_records(Path(directory)))
