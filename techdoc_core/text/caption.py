"""캡션 줄 판정 — 렌더러(캡션 태깅)와 qc(V95)가 같은 규칙을 쓴다 (v1.12-c5, F71③·R6-2).

캡션은 「종류 + 번호」로 시작하는 제목 한 줄이다. 마크다운(`**그림 1-1.** 제목`·`*그림 1-1. 제목*`)과
HTML(`<strong>그림 1-1.</strong> 제목`) 두 꼴을 받는다.

- 굵게·기울임으로 연 줄: 강조 안이 「종류 번호」로 시작하고, 닫힌 뒤가 비었거나 「빈칸 + 제목」(마침표로
  끝나지 않음)이어야 한다. 번호 뒤 마침표는 없어도 된다(로마 숫자 문서 「**표 I.1-1 제목**」, F82).
  「**그림 1**에서 보듯 …」(닫힌 뒤가 바로 조사)·「*그림 2* 참고하라는 문장이다.」(문장)은 본문이다.
- 맨 글 줄: 「종류 번호.」 뒤 빈칸과 제목(마침표로 끝나지 않음) — 「표 3-2는 …」은 본문이다.
"""

from __future__ import annotations

import re

KINDS = r"(그림|표|차트|사진|다이어그램)"
_HEAD = re.compile(rf"^\s*{KINDS}\s*([\dA-Za-z][0-9A-Za-z.\-]*?)\.?(?=\s|$)")
_PLAIN = re.compile(rf"^{KINDS}\s([\dA-Za-z][0-9A-Za-z.\-]*?)\.\s+(\S.*)$", re.S)
_HTML_EMPH = ((re.compile(r"</?strong>", re.I), "**"), (re.compile(r"</?em>", re.I), "*"))


def _md_form(line: str) -> str:
    s = line.strip()
    for rx, mark in _HTML_EMPH:
        s = rx.sub(mark, s)
    return s


def _title_ok(rest: str) -> bool:
    return not rest.rstrip().endswith(".")


def caption_head(line: str) -> tuple[str, str] | None:
    """캡션 줄이면 (종류, 번호), 아니면 None."""
    s = _md_form(line)
    for mark in ("**", "*", "_"):
        if not s.startswith(mark):
            continue
        end = s.find(mark, len(mark))
        if end < 0:
            return None
        inner, rest = s[len(mark) : end], s[end + len(mark) :]
        m = _HEAD.match(inner)
        if not m:
            return None
        if rest.strip() and not (rest[0].isspace() and _title_ok(rest)):
            return None
        return m.group(1), m.group(2)
    m = _PLAIN.match(s)
    if m and _title_ok(m.group(3)):
        return m.group(1), m.group(2)
    return None


def is_caption_line(line: str) -> bool:
    return caption_head(line) is not None
