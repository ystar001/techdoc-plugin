"""판본(variant) 제외 규칙 채널 (F62) — 파일 형식 `techdoc-exclude/1`.

일반용 판본처럼 원본에서 일부를 빼는 규칙을 데이터로 받는다. 카드 스키마는 바꾸지 않는다.

    {"schema": "techdoc-exclude/1",
     "cards": ["1.2"],                              # 카드(분할 카드는 부모 id로도) 통째 제외
     "sections": {"2.1": ["sec2"]},                  # 카드 안 절 제외
     "appendix_letters_excluded": ["H"],             # 별첨 글자 접두 제외
     "text_patches": [{"find", "replace", "regex"?, "scope"?}],  # 본문 문장 패치
     "badge": {"label": "일반용", "color_token": "color.theme.accent"}}

무엇을 뺐는지·고쳤는지는 모두 `VariantReport`로 돌려준다(조용한 제외 금지). LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

EXCLUDE_SCHEMA = "techdoc-exclude/1"
_SPLIT_RE = re.compile(r"\.(?:X?L\d+)$")
_LETTER_RE = re.compile(r"^([A-Za-z]+)(?=[-.\d]|$)")
# 문장 패치는 본문 글(제목·절 본문·캡션 등)에만 — 식별자·인용·그림 경로·도표 원본은 건드리지 않는다
_SKIP_KEYS = frozenset({"card_id", "id", "parent_id", "citations", "refs", "references",
                        "path", "mermaid", "src", "url", "image"})


@dataclass
class ExcludeConfig:
    cards: list[str] = field(default_factory=list)
    sections: dict[str, list[str]] = field(default_factory=dict)
    appendix_letters_excluded: list[str] = field(default_factory=list)
    text_patches: list[dict] = field(default_factory=list)
    badge: dict = field(default_factory=dict)


@dataclass
class VariantReport:
    excluded_cards: list[dict] = field(default_factory=list)
    excluded_sections: list[dict] = field(default_factory=list)
    patches: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"excluded_cards": self.excluded_cards,
                "excluded_sections": self.excluded_sections,
                "patches": self.patches, "warnings": self.warnings}

    def lines(self) -> list[str]:
        """사람이 읽는 보고 줄 (CLI 출력용)."""
        out = [f"판본 제외 카드 {e['card_id']}: {e['reason']}" for e in self.excluded_cards]
        out += [f"판본 제외 절 {e['card_id']}#{e['section']}" for e in self.excluded_sections]
        out += [f"판본 문장 패치 {p['find']!r} → {p['replace']!r}: {p['count']}건"
                for p in self.patches]
        return out


def load_exclude_config(path: str | Path) -> ExcludeConfig:
    """`techdoc-exclude/1` JSON 읽기. 형식 오류는 ValueError — 규칙을 조용히 버리지 않는다.

    `schema` 키가 없는 옛 `general_exclude.json`(cards·sections·appendix_letters_excluded)도 받는다.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: 최상위가 객체가 아님")
    schema = data.get("schema", EXCLUDE_SCHEMA)
    if schema != EXCLUDE_SCHEMA:
        raise ValueError(f"{path}: schema {schema!r} — {EXCLUDE_SCHEMA} 만 지원")
    known = {"schema", "cards", "sections", "appendix_letters_excluded", "text_patches", "badge"}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"{path}: 모르는 키 {unknown}")
    where = str(path)

    def _strlist(field: str, v) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ValueError(f"{where}: `{field}`는 문자열 목록이어야 함 (받은 값 {v!r})")
        return list(v)

    cards = _strlist("cards", data.get("cards"))
    letters = _strlist("appendix_letters_excluded", data.get("appendix_letters_excluded"))
    sec = data.get("sections") or {}
    if not isinstance(sec, dict):
        raise ValueError(f"{where}: `sections`는 {{카드 id: [절 키]}} 객체여야 함 (받은 값 {sec!r})")
    sections = {str(k): _strlist(f"sections.{k}", v) for k, v in sec.items()}
    raw_patches = data.get("text_patches") or []
    if not isinstance(raw_patches, list):
        raise ValueError(f"{where}: `text_patches`는 목록이어야 함")
    patches = []
    for i, p in enumerate(raw_patches):
        if not isinstance(p, dict) or not isinstance(p.get("find"), str) or not p["find"]:
            raise ValueError(f"{path}: text_patches[{i}]에 문자열 find 필수")
        if not isinstance(p.get("replace", ""), str):
            raise ValueError(f"{path}: text_patches[{i}].replace는 문자열이어야 함")
        if p.get("scope") is not None and not isinstance(p["scope"], str):
            raise ValueError(f"{path}: text_patches[{i}].scope는 문자열이어야 함")
        if p.get("regex"):
            try:
                re.compile(p["find"]).sub(p.get("replace", ""), "")  # 잘못된 역참조도 읽을 때 잡는다
            except (re.error, IndexError) as e:
                raise ValueError(f"{path}: text_patches[{i}] 정규식·치환 오류: {e}") from e
        patches.append({"find": p["find"], "replace": p.get("replace", ""),
                        "regex": bool(p.get("regex")), "scope": p.get("scope") or ""})
    badge = data.get("badge") or {}
    if not isinstance(badge, dict):
        raise ValueError(f"{where}: `badge`는 {{label, color_token}} 객체여야 함 (받은 값 {badge!r})")
    for k in ("label", "color_token"):
        if k in badge and not isinstance(badge[k], str):
            raise ValueError(f"{where}: badge.{k}는 문자열이어야 함")
    if badge and not badge.get("label"):
        raise ValueError(f"{path}: badge에 label 필수")
    return ExcludeConfig(
        cards=cards, sections=sections, appendix_letters_excluded=letters,
        text_patches=patches, badge=dict(badge))


def _cid(card: dict) -> str:
    return str(card.get("card_id") or card.get("id") or "").strip()


def _parent(cid: str) -> str:
    return _SPLIT_RE.sub("", cid)


def _match(cid: str, ids) -> bool:
    return cid in ids or _parent(cid) in ids


def _patch_text(value, patches: list[tuple[dict, re.Pattern | None]], counts: list[int],
                scopes: list[bool]):
    """문자열 값에 패치를 순서대로 적용하고 건수를 센다. 문자열이 아니면 재귀."""
    if isinstance(value, str):
        for i, (p, rx) in enumerate(patches):
            if not scopes[i]:
                continue
            if rx is not None:
                value, n = rx.subn(p["replace"], value)
            else:
                n = value.count(p["find"])
                value = value.replace(p["find"], p["replace"])
            counts[i] += n
        return value
    if isinstance(value, list):
        return [_patch_text(v, patches, counts, scopes) for v in value]
    if isinstance(value, dict):
        return {k: (v if k in _SKIP_KEYS else _patch_text(v, patches, counts, scopes))
                for k, v in value.items()}
    return value


def apply_variant(cards: list[dict], cfg: ExcludeConfig | None,
                  variant: str = "general") -> tuple[list[dict], VariantReport]:
    """카드 목록 → (판본 카드 목록, 보고). 입력 카드는 바꾸지 않는다(복사본을 돌려준다).

    variant "full"이면 카드를 그대로 두고, 설정이 있었다면 무시했다는 경고만 낸다.
    "general"이면 `formal_section` 카드와 설정 규칙을 적용한다.
    """
    report = VariantReport()
    if variant == "full":
        if cfg is not None:
            report.warnings.append("전체판(full)에는 제외 규칙을 적용하지 않음 — "
                                   "--exclude-config 무시 (--variant general에서 적용)")
        return list(cards), report

    cfg = cfg or ExcludeConfig()
    ids = {_cid(c) for c in cards}
    letters = {x.upper() for x in cfg.appendix_letters_excluded}
    drop = set(cfg.cards)
    for missing in sorted(c for c in drop if not any(_match(i, {c}) for i in ids)):
        report.warnings.append(f"cards 규칙의 카드 {missing!r}가 없음 — 철자·id 확인")
    for missing in sorted(c for c in cfg.sections if not any(_match(i, {c}) for i in ids)):
        report.warnings.append(f"sections 규칙의 카드 {missing!r}가 없음 — 철자·id 확인")

    kept: list[dict] = []
    for card in cards:
        cid = _cid(card)
        reason = ""
        if card.get("formal_section"):
            reason = "formal_section 카드"
        elif _match(cid, drop):
            reason = "cards 규칙"
        else:
            m = _LETTER_RE.match(cid)
            if m and m.group(1).upper() in letters:
                reason = f"별첨 {m.group(1).upper()} (appendix_letters_excluded)"
        if reason:
            report.excluded_cards.append({"card_id": cid, "reason": reason})
            continue
        card = dict(card)
        secs_drop: list[str] = []
        for key, keys in cfg.sections.items():
            if _match(cid, {key}):
                secs_drop += keys
        for field_name in ("sections", "blocks"):
            body = card.get(field_name)
            if isinstance(body, dict) and secs_drop:
                for sk in secs_drop:
                    if sk in body:
                        report.excluded_sections.append({"card_id": cid, "section": sk})
                body = {k: v for k, v in body.items() if k not in secs_drop}
                card[field_name] = body
        kept.append(card)

    ruled = {sk for key, ks in cfg.sections.items() for sk in ks}
    found = {e["section"] for e in report.excluded_sections}
    for sk in sorted(ruled - found):
        report.warnings.append(f"sections 규칙의 절 {sk!r}가 어느 카드에도 없음")

    if cfg.text_patches:
        norm = [{"find": p["find"], "replace": p.get("replace", ""),
                 "regex": bool(p.get("regex")), "scope": p.get("scope") or ""}
                for p in cfg.text_patches]
        compiled = [(p, re.compile(p["find"]) if p["regex"] else None) for p in norm]
        counts = [0] * len(compiled)
        out: list[dict] = []
        for card in kept:
            scopes = [(not p["scope"]) or _match(_cid(card), {p["scope"]}) for p, _ in compiled]
            out.append(_patch_text(card, compiled, counts, scopes))
        kept = out
        for (p, _), n in zip(compiled, counts, strict=True):
            report.patches.append({"find": p["find"], "replace": p["replace"],
                                   "scope": p["scope"], "regex": p["regex"], "count": n})
            if n == 0:
                report.warnings.append(f"text_patches {p['find']!r}: 0건 적용 — 문구·scope 확인")

    nothing = not (report.excluded_cards or report.excluded_sections
                   or any(p["count"] for p in report.patches))
    if nothing:
        report.warnings.append(
            "일반용 판본인데 제외된 것이 없음 — 제외 규칙(--exclude-config)이나 카드의 "
            "formal_section 표시가 없으면 전문가판과 같은 내용이 '일반용'으로 나간다")
    return kept, report
