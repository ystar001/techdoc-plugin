"""KeyRef frontmatter 정규화 — 근거를 조용히 버리지 않는다 (v1.10.2 — F61·F78).

researcher가 자연스럽게 쓰는 변형(`key_numbers`의 dict 원소, 「교차확인필요」 같은
reliability 표현, 숫자 문자열 연도)을 스키마가 받는 꼴로 바꾼다. 바꾼 사실은 note로
돌려주어 호출부가 보고한다. 원본 dict는 바꾸지 않는다. LLM 호출 0회.
"""
from __future__ import annotations

import copy
import re
from typing import get_args

import yaml

from techdoc_core.schemas import Category, Reliability

ALLOWED_RELIABILITY: tuple[str, ...] = get_args(Reliability)
ALLOWED_CATEGORY: tuple[str, ...] = get_args(Category)

# 자연어 표현 → 허용값. 허용값도 별칭도 아니면 「미확인」으로 강등 (버리지 않음).
RELIABILITY_ALIASES: dict[str, str] = {
    "교차확인필요": "단일출처",
    "교차 확인 필요": "단일출처",
    "확인필요": "미확인",
    "검증됨": "확인됨",
}
_DEMOTED = "미확인"

# category 자연어 표현 → 허용값. 모르는 값은 「기타」로 (버리지 않음). 실데이터 회귀 37건.
CATEGORY_ALIASES: dict[str, str] = {
    "정부보고서": "정부공공",
    "정부": "정부공공",
    "공공기관": "정부공공",
    "법령·고시": "정부공공",
    "법령": "정부공공",
    "고시": "정부공공",
    "논문": "학술",
    "학술논문": "학술",
    "기업": "기업R&D",
    "연구기관": "전문연구기관",
    "시장보고서": "산업시장",
    "언론": "뉴스",
}
_CATEGORY_FALLBACK = "기타"

# F106: 이보다 긴 excerpt는 보고만 한다(검증 상한 아님 — 데이터는 그대로 통과).
LONG_EXCERPT_CHARS = 2000


def _stringify(item: object) -> str:
    if isinstance(item, dict):
        return "; ".join(f"{k}: {v}" for k, v in item.items())
    return str(item)


def normalize_keyref(data: dict) -> tuple[dict, list[str]]:
    """KeyRef frontmatter → (정규화된 사본, note 목록)."""
    out = copy.deepcopy(data)
    notes: list[str] = []

    kn = out.get("key_numbers")
    if isinstance(kn, list) and any(not isinstance(x, str) for x in kn):
        out["key_numbers"] = [x if isinstance(x, str) else _stringify(x) for x in kn]
        n = sum(1 for x in kn if not isinstance(x, str))
        notes.append(f"key_numbers 비문자열 {n}건을 문자열로 바꿈")

    if "key_numbers" in out and out["key_numbers"] is None:
        out["key_numbers"] = []
        notes.append("key_numbers가 비어 있음(None) → 빈 리스트")

    cat = out.get("category")
    if isinstance(cat, str) and cat not in ALLOWED_CATEGORY:
        if cat in CATEGORY_ALIASES:
            out["category"] = CATEGORY_ALIASES[cat]
            notes.append(f"category '{cat}' → '{out['category']}' (별칭)")
        else:
            out["category"] = _CATEGORY_FALLBACK
            notes.append(f"category '{cat}'는 허용값이 아님 → '{_CATEGORY_FALLBACK}'")

    rel = out.get("reliability")
    if isinstance(rel, str) and rel not in ALLOWED_RELIABILITY:
        if rel in RELIABILITY_ALIASES:
            out["reliability"] = RELIABILITY_ALIASES[rel]
            notes.append(f"reliability '{rel}' → '{out['reliability']}' (별칭)")
        else:
            out["reliability"] = _DEMOTED
            notes.append(f"reliability '{rel}'는 허용값이 아님 → '{_DEMOTED}'로 강등")

    exc = out.get("excerpt")
    if isinstance(exc, str) and len(exc) > LONG_EXCERPT_CHARS:
        # F106: 자르지 않는다 — 보고만 하고 데이터는 그대로 통과
        notes.append(f"excerpt {len(exc):,}자 > {LONG_EXCERPT_CHARS:,}자 — 본문 「{EXCERPT_HEADING}」 "
                     "절로 옮기기를 권함: python -m scripts.keyref_tidy <KeyRef> --apply "
                     "(데이터는 그대로 둠)")

    year = out.get("year")
    if isinstance(year, str) and year.strip().isdigit():
        out["year"] = int(year.strip())
        notes.append(f"year '{year}' → {out['year']}")

    return out, notes


# ── 긴 발췌를 본문으로 (v1.12-f10, F106) ─────────────────────────────────────
# frontmatter `excerpt`가 LONG_EXCERPT_CHARS를 넘으면 본문 맨 앞 `## 발췌` 절로 글자 그대로 옮기고
# frontmatter는 빈 문자열(스키마 그대로 — `excerpt: str = ""`). 절 끝은 표지 주석으로 닫아 발췌 안의
# 「## 」 줄도 그대로 되읽는다. 읽는 쪽은 `keyref_excerpt(fm, body)`로 같은 전문을 얻는다. 자르지 않는다.
EXCERPT_HEADING = "## 발췌"
EXCERPT_END = "<!-- techdoc:excerpt-end -->"
_FM_RE = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)
_TOP_KEY = re.compile(r"^excerpt\s*:")


def _lf(text: str) -> tuple[str, str]:
    """(LF로 맞춘 글, 원래 줄바꿈). CRLF 파일은 쓸 때 되돌린다."""
    nl = "\r\n" if "\r\n" in text[:1024] else "\n"
    return text.replace("\r\n", "\n"), nl


def split_keyref(text: str) -> tuple[dict | None, str]:
    """KeyRef md → (frontmatter dict 또는 None, 본문). 줄바꿈은 LF로 맞춰 돌려준다.

    UTF-8 BOM(`\\ufeff`)은 떼고 본다 — BOM 때문에 frontmatter가 없는 것으로 보지 않는다."""
    text, _nl = _lf(text.removeprefix("﻿"))
    m = _FM_RE.match(text)
    if not m:
        return None, text
    try:
        fm = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None, text
    return (fm if isinstance(fm, dict) else None), text[m.end():]


def body_excerpt(body: str) -> str | None:
    """본문의 `## 발췌` 절 내용(글자 그대로) — 없으면 None.

    keyref_tidy가 쓴 절(끝 표지 있음)은 표지 앞까지 정확히, 사람이 쓴 절(표지 없음)은 다음 `## ` 제목
    앞까지(앞뒤 빈 줄은 뗌)."""
    body, _nl = _lf(body)
    lines = body.split("\n")
    for i, line in enumerate(lines):
        if line.rstrip() != EXCERPT_HEADING:
            continue
        start = sum(len(x) + 1 for x in lines[: i + 1])
        rest = body[start:]
        if rest.startswith("\n"):
            rest = rest[1:]
        end = rest.find("\n\n" + EXCERPT_END)
        if end >= 0:
            return rest[:end]
        if rest.startswith(EXCERPT_END):
            return ""
        nxt = re.search(r"^## ", rest, re.M)
        return (rest[: nxt.start()] if nxt else rest).strip("\n")
    return None


def keyref_excerpt(fm: dict | None, body: str) -> str:
    """읽는 쪽이 쓰는 발췌 전문 — frontmatter `excerpt`, 비었으면 본문 `## 발췌` 절."""
    exc = (fm or {}).get("excerpt")
    if isinstance(exc, str) and exc.strip():
        return exc
    return body_excerpt(body) or ""


def excerpt_section(excerpt: str) -> str:
    """본문 맨 앞에 넣는 절 — 제목 · 빈 줄 · 발췌 글자 그대로 · 빈 줄 · 끝 표지."""
    return f"{EXCERPT_HEADING}\n\n{excerpt}\n\n{EXCERPT_END}\n"


def _blank_excerpt(fm_text: str) -> str | None:
    """frontmatter 글에서 최상위 `excerpt:` 값(이어지는 들여쓴 줄 포함)만 `excerpt: ""`로 — 못 찾으면 None."""
    lines = fm_text.split("\n")
    for i, line in enumerate(lines):
        if not _TOP_KEY.match(line):
            continue
        j = i + 1
        while j < len(lines) and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
            j += 1
        while j > i + 1 and not lines[j - 1].strip():  # 값 뒤 빈 줄은 다음 칸 몫
            j -= 1
        return "\n".join([*lines[:i], 'excerpt: ""', *lines[j:]])
    return None


def plan_excerpt_move(text: str) -> tuple[str, str]:
    """KeyRef 글 → (새 글, 상태). 상태: moved · short(옮길 것 없음) · no_frontmatter ·
    has_section(본문에 이미 `## 발췌` 절 — 건드리지 않음) · unsafe(frontmatter를 그대로 다시 쓸 수 없음)."""
    bom = "﻿" if text.startswith("﻿") else ""  # BOM은 떼고 보고 쓸 때 되붙인다
    norm, nl = _lf(text.removeprefix("﻿"))
    m = _FM_RE.match(norm)
    fm, body = split_keyref(norm)
    if m is None or fm is None:
        return text, "no_frontmatter"
    exc = fm.get("excerpt")
    if not isinstance(exc, str) or len(exc) <= LONG_EXCERPT_CHARS:
        return text, "short"
    if body_excerpt(body) is not None:
        return text, "has_section"
    if EXCERPT_END in exc:
        return text, "unsafe"
    new_fm = _blank_excerpt(m.group(1))
    try:
        ok = new_fm is not None and yaml.safe_load(new_fm) == {**fm, "excerpt": ""}
    except yaml.YAMLError:
        ok = False
    if not ok:
        return text, "unsafe"
    rest = body.lstrip("\n")
    new = f"---\n{new_fm}\n---\n\n{excerpt_section(exc)}" + (f"\n{rest}" if rest else "")
    # 되읽어 같은 전문인지 확인 — 어긋나면 옮기지 않는다
    nfm, nbody = split_keyref(new)
    if nfm != {**fm, "excerpt": ""} or keyref_excerpt(nfm, nbody) != exc:
        return text, "unsafe"
    return bom + (new.replace("\n", "\r\n") if nl == "\r\n" else new), "moved"


def move_long_excerpt(text: str) -> tuple[str, bool]:
    """긴 frontmatter 발췌를 본문 `## 발췌` 절로 글자 그대로 옮긴다 → (글, 옮겼는가). 멱등."""
    new, status = plan_excerpt_move(text)
    return new, status == "moved"
