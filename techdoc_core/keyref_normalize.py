"""KeyRef frontmatter 정규화 — 근거를 조용히 버리지 않는다 (v1.10.2 — F61·F78).

researcher가 자연스럽게 쓰는 변형(`key_numbers`의 dict 원소, 「교차확인필요」 같은
reliability 표현, 숫자 문자열 연도·「미상」 연도, v1.13 k9의 확인 수준·기준 시점·자료 종류 표현)을
스키마가 받는 꼴로 바꾼다. 바꾼 사실은 note로
돌려주어 호출부가 보고한다. 원본 dict는 바꾸지 않는다. LLM 호출 0회.
"""
from __future__ import annotations

import copy
import re
from collections.abc import Iterator
from pathlib import Path
from typing import get_args

import yaml

from techdoc_core.schemas import Category, Reliability, SourceKind, Verified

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
    elif isinstance(year, str) and year.strip().casefold() in NO_YEAR:
        # k9(검증 V-87): 연도 미상 — 칸을 비워(None) 렌더러가 「연도 미상」으로 적는다
        out["year"] = None
        notes.append(f"year '{year}' → 연도 미상(null)")

    _normalize_k9(out, notes)
    return out, notes


# ── v1.13 k9: 확인 수준·기준 시점·자료 종류 (선택 칸 — 없으면 건드리지 않는다) ─────────────────
ALLOWED_VERIFIED: tuple[str, ...] = get_args(Verified)
ALLOWED_SOURCE_KIND: tuple[str, ...] = get_args(SourceKind)
NO_YEAR = frozenset({"", "미상", "연도 미상", "연도미상", "연도 없음", "n.d.", "nd", "none", "null", "unknown"})
VERIFIED_ALIASES: dict[str, str] = {
    "원문확인": "원문", "원문 확인": "원문", "전문": "원문", "full text": "원문", "fulltext": "원문",
    "초록확인": "초록", "abstract": "초록", "요약": "초록",
    "발췌": "발췌만", "keyref": "발췌만", "검색 결과": "발췌만", "snippet": "발췌만",
}
SOURCE_KIND_ALIASES: dict[str, str] = {
    "논문": "학술", "학술논문": "학술", "정부": "정부공공", "공공": "정부공공", "보고서": "기관보고",
    "기업": "산업", "시장": "산업", "언론": "보도", "뉴스": "보도", "지도자료": "협동지도",
}
_AS_OF = re.compile(r"^\s*(\d{4})(?:\s*(?:[-./]|년)\s*(\d{1,2})\s*(?:월)?)?\s*$")


def _normalize_k9(out: dict, notes: list[str]) -> None:
    ver = out.get("verified")
    if isinstance(ver, dict):  # QD-101 예시 꼴 `verified: {level: 원문, locator: 12쪽 표 3}`
        loc = str(ver.get("locator") or "").strip()
        if loc and not str(out.get("locator") or "").strip():
            out["locator"] = loc
        ver = ver.get("level")
        out["verified"] = ver if ver is not None else _DEMOTED
        notes.append("verified {level, locator} → verified·locator 칸")
    if ver is None and "verified" in out:
        out["verified"] = _DEMOTED
        notes.append("verified가 비어 있음(None) → '미확인'")
    elif isinstance(ver, str) and ver not in ALLOWED_VERIFIED:
        alias = VERIFIED_ALIASES.get(ver.strip().casefold())
        out["verified"] = alias or _DEMOTED
        notes.append(f"verified '{ver}' → '{out['verified']}'" + (" (별칭)" if alias else " — 허용값이 아님, 강등"))

    kind = out.get("source_kind")
    if kind is None and "source_kind" in out:
        out["source_kind"] = ""
    elif isinstance(kind, str) and kind not in ALLOWED_SOURCE_KIND:
        alias = SOURCE_KIND_ALIASES.get(kind.strip())
        out["source_kind"] = alias or "기타"
        notes.append(f"source_kind '{kind}' → '{out['source_kind']}'" + (" (별칭)" if alias else ""))

    as_of = out.get("as_of")
    if as_of is None and "as_of" in out:
        out["as_of"] = ""
    elif isinstance(as_of, int):
        out["as_of"] = str(as_of)
    elif isinstance(as_of, str):
        m = _AS_OF.match(as_of)
        if m and m.group(2) and not 1 <= int(m.group(2)) <= 12:
            m = None  # 달이 범위 밖 — 해만 남기지 않고 읽을 수 없는 꼴로 비운다(Fix round 1, 리뷰 Minor 6)
        if m:
            new = m.group(1) + (f"-{int(m.group(2)):02d}" if m.group(2) else "")
            if new != as_of:
                out["as_of"] = new
                notes.append(f"as_of '{as_of}' → '{new}'")
        elif as_of.strip():
            out["as_of"] = ""
            notes.append(f"as_of '{as_of}'는 YYYY·YYYY-MM 꼴이 아님 → 비움(원문 메모는 본문에)")

    if "locator" in out and out["locator"] is None:
        out["locator"] = ""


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


_LEGACY_NAME = re.compile(r"^REF-\d+$")


def iter_keyrefs(keyref_dir, *, legacy_names: bool = False) -> Iterator[tuple[str, Path, dict | None, str]]:
    """`KeyRef/*.md` → (REF id, 경로, frontmatter, 본문) — KeyRef를 찾는 정본 한 곳(v1.14 Task 11b).

    id는 frontmatter `id`다. 파일 이름에 기대지 않는다 — 정본 규약 `<번호>_<출처 줄임>.md`(`keyref_schema.md`
    「파일명 규칙」)도 옛 `REF-001.md`도 같다. `legacy_names=True`면 머리가 없거나 `id`가 없는 옛 `REF-<번호>.md`도
    파일 이름을 id로 받는다(완료 판정·검토 사실 검사처럼 「파일이 있는가」를 보는 쪽). 같은 id는 이름 차례로 처음
    것만, 못 읽는 파일은 건너뛴다. 폴더가 없으면 아무것도 내지 않는다."""
    keyref_dir = Path(keyref_dir)
    if not keyref_dir.is_dir():
        return
    seen: set[str] = set()
    for p in sorted(keyref_dir.glob("*.md")):
        try:
            fm, body = split_keyref(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if fm and fm.get("id"):
            rid = str(fm["id"])
        elif legacy_names and _LEGACY_NAME.match(p.stem):
            rid = p.stem
        else:
            continue
        if rid in seen:
            continue
        seen.add(rid)
        yield rid, p, fm, body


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
