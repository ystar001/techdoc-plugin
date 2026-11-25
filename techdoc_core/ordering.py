"""장·부 정렬과 장 헤딩 읽기 — IR·md 트리·웹북 공통 (D5.1·F83③).

- `natural_key`: 숫자는 값으로(`2 < 10`), 로마 숫자 값 정렬은 설정이 켤 때만(추정하지 않음)
- `roman_part`: 설정 `numbering.section: roman` 또는 routing rule `numbering: "roman"`
- `ordered_part_keys`: routing config Part 순서 우선, 그 밖은 자연 정렬
- `chapter_heading`: md 첫 `# <id> — <제목>` 헤딩 → (id, 제목)

`techdoc_core.render.ir`·`renderers.webbook`이 여기서 가져온다(하위 층, 상향 의존 없음).
LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"\d+|[A-Za-z]+")
_ROMAN_RE = re.compile(r"^M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})$")
_ROMAN_VAL = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def is_roman(tok: str) -> bool:
    return bool(tok) and bool(_ROMAN_RE.match(tok))


def roman_value(tok: str) -> int:
    """로마 숫자 → 값 (`IX` → 9). 유효성은 호출자가 `is_roman`으로 본다."""
    total = 0
    for i, ch in enumerate(tok):
        v = _ROMAN_VAL[ch]
        nxt = _ROMAN_VAL[tok[i + 1]] if i + 1 < len(tok) else 0
        total += -v if v < nxt else v
    return total


def natural_key(cid: str, roman: bool = False) -> tuple:
    """id → 자연 정렬 키. 숫자는 값으로(`2 < 10`), roman이면 로마 숫자 마디도 값으로.

    roman이 거짓이면 글자 마디는 글자 그대로 비교한다(별첨 `A`·`C`·`D`를 숫자로 읽지 않음).
    """
    key: list[tuple] = []
    for tok in _TOKEN_RE.findall(cid or ""):
        if tok.isdigit():
            key.append((0, int(tok), ""))
        elif roman and is_roman(tok):
            key.append((0, roman_value(tok), ""))
        else:
            key.append((1, 0, tok))
    return (tuple(key), cid or "")


def roman_part(part_key: str, config: dict, project_roman: bool = False) -> bool:
    """로마 숫자 값 정렬은 설정으로만 켠다 — 추정하지 않는다(CI·CC·MD 같은 약어 오판 방지).

    켜는 곳: 설정 `numbering.section: roman`(project) 또는 routing rule `numbering: "roman"`.
    """
    if project_roman:
        return True
    for rule in config.get("parts", []):
        if rule.get("key") == part_key:
            return rule.get("numbering") == "roman"
    return False


def sort_ids(ids: list[str], roman: bool = False) -> list[str]:
    return sorted(ids, key=lambda c: natural_key(c, roman))


def ordered_part_keys(keys: set[str], config: dict) -> list[str]:
    """config Part 순서 우선, 나머지는 자연 정렬."""
    ordered = [r["key"] for r in config.get("parts", []) if r.get("key") in keys]
    rest = sorted((k for k in keys if k not in ordered), key=natural_key)
    return ordered + rest


def chapter_heading(md: str) -> tuple[str, str]:
    """첫 `# ` 헤딩 → (id, 제목). `# <id> — <제목>` 꼴, 제목이 없으면 (id, "")."""
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("# "):
            text = s[2:].strip()
            if " — " in text:
                cid, title = text.split(" — ", 1)
                return cid.strip(), title.strip()
            return text, ""
    return "", ""
