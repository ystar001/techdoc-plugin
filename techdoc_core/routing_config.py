"""카드 ID → Part 라우팅 config (F21).

자식 프로젝트의 하드코딩 Part 체계를 데이터(config)로 분리한다. config는
순서 있는 규칙 목록: 각 규칙은 {key, pattern(정규식 prefix), dir, label}.
parse_card_id가 card_id를 규칙에 순차 매칭해 (part_key, sort_key)를 반환한다.
F15 트리 생성(후속)이 이 결과로 디렉토리를 구성한다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# 로마 숫자 장 머리(I~XXXIX, I·V·X만 — C·D·L·M은 별첨 글자와 겹쳐 뺀다). 뒤에 점과 숫자가 와야 장 id다
# (`II.10`). 점 없이 홀로 선 `I`·`V`·`X`나 하이픈 꼴 `I-1`은 별첨 꼴 그대로.
_ROMAN = r"(?=[IVX])X{0,3}(?:IX|IV|V?I{0,3})"
_ROMAN_CHAPTER_RE = re.compile(rf"^({_ROMAN})\.(\d)")
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10}

# 범용 기본 config — 본문: 숫자 ID(`1.1`·글자가 낀 `2.1a`·`3.A.1`)·기획서 장 id(`C<n>`, plan_gate
# outline·migrate가 만듦)·로마 숫자 장(`I.1`·`IV.19`, 검증 V-07). 그 밖 영문 머리(`A-1`·`D1.L2`)=별첨.
# 본문 규칙은 하나(Part 순서 목록에 본문이 두 번 서지 않게). 프로젝트별 config로 교체 가능.
DEFAULT_ROUTING = {
    "parts": [
        {"key": "body",
         "pattern": rf"^(?:C\d+(?:\.\d+)*|\d[0-9A-Za-z.]*|{_ROMAN}\.\d+(?:\.\d+)*)$",
         "dir": "Part-본문", "label": "본문"},
        {"key": "appendix", "pattern": r"^[A-Za-z]", "dir": "Part-별첨", "label": "별첨"},
    ]
}

_NUM_RE = re.compile(r"\d+")


def roman_value(text: str) -> int:
    """I·V·X 로마 숫자 → 정수(잘못된 꼴은 앞에서부터 더하고 빼는 값 그대로)."""
    vals = [_ROMAN_VALUES[c] for c in text]
    return sum(-v if i + 1 < len(vals) and v < vals[i + 1] else v for i, v in enumerate(vals))


def roman_chapter(card_id: str) -> str:
    """로마 숫자 장 id의 머리(`II.10.L1` → `II`). 로마 숫자 장이 아니면 빈 글."""
    m = _ROMAN_CHAPTER_RE.match((card_id or "").strip())
    return m.group(1) if m else ""


def load_routing_config(path: str | Path | None = None) -> dict:
    """routing config 로드. path 없으면 DEFAULT_ROUTING.

    각 규칙은 `pattern`·`key` 필수 — 누락 시 load 시점에 ValueError로 거부해
    parse_card_id 런타임 KeyError를 방지한다.
    """
    if path is None:
        return DEFAULT_ROUTING
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    for rule in cfg.get("parts", []):
        if "pattern" not in rule or "key" not in rule:
            raise ValueError(f"routing config 규칙에 pattern·key 필수: {rule}")
    if not isinstance(cfg.get("chapters", {}), dict):
        raise ValueError("routing config `chapters`는 {장 id: 라벨} 객체여야 함")
    return cfg


def chapter_label(config: dict | None, chapter_id: str) -> str:
    """장 층 라벨 (F62④) — config `chapters: {장 id: 라벨}`. 없으면 빈 글.

    장 id는 카드 id의 첫 번호 묶음(`11.2` → `11`, `A-1.4` → `A-1`).
    Part와 카드 사이의 층 이름이며 트리·웹북·IR이 같은 값을 읽는다.
    """
    chapters = (config or {}).get("chapters") or {}
    return str(chapters.get(chapter_id) or "")


def _sort_key(card_id: str) -> tuple:
    """card_id의 숫자 부분으로 자연 정렬 키 생성. 로마 숫자 장(`IV.19`)은 머리를 값으로 읽는다(V-07)."""
    head = roman_chapter(card_id)
    if head:
        rest = card_id.strip()[len(head):]
        return (roman_value(head), *(int(n) for n in _NUM_RE.findall(rest)))
    return tuple(int(n) for n in _NUM_RE.findall(card_id)) or (0,)


def parse_card_id(card_id: str, config: dict = DEFAULT_ROUTING) -> tuple[str, tuple]:
    """card_id → (part_key, sort_key). 매칭 규칙 없으면 ('misc', ...)."""
    cid = card_id.strip()
    for rule in config.get("parts", []):
        if re.match(rule["pattern"], cid):
            return rule["key"], _sort_key(cid)
    return "misc", _sort_key(cid)
