"""단락 break 유틸 (F10, F65).

자식 render_md.py의 순수 단락 처리 로직을 흡수한다 — 키워드 기반 break +
길이 ceiling. 메타 단락 제거(_is_meta_paragraph)는 Plan H 담당이므로 제외한다.
길이 규범·키워드 break는 **산문 전용**이다 — 표·코드(펜스·들여쓴)·인용·목록(이어쓰기
포함)·수식·HTML 블록은 빈 줄이 끼어 있어도 바이트 그대로 보존한다(F65).

MD 출력 전용. 멱등(이미 분리된 단락은 무변경)하며 LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import re

# 단락 시작 키워드(접속사·문단 도입구) 앞에서 break 삽입.
_PARAGRAPH_BREAK_HEAD = re.compile(
    r"([.!?])\s+(?="
    r"본 [§\w가-힣]|"
    r"본\s|"
    r"한편[,\s]|"
    r"또한[,\s]|"
    r"이러한 |"
    r"이는 |"
    r"이에 |"
    r"그러나 |"
    r"다만 |"
    r"반면 |"
    r"더불어 |"
    r"요약하면|"
    r"결론적|"
    r"\([a-z]\)\s|"
    r"\([ivx]+\)\s|"
    r"\(\d+\)\s|"
    r"\(가-힣\)\s|"
    r"PRD §|"
    r"§\d|"
    r"§[가-힣]"
    r")"
)

# 한국 학술 톤 — 한 단락이 너무 길지 않도록 강제 break 길이.
MAX_PARAGRAPH_CHARS = 800

_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LIST_ITEM = re.compile(r"^ {0,3}(?:[-*+]|\d+[.)])\s")
_HTML_BLOCK = re.compile(
    r"^ {0,3}(?:<!--|</?(?:div|table|thead|tbody|tr|td|th|pre|ul|ol|li|details|summary|"
    r"section|article|aside|figure|figcaption|blockquote|p|h[1-6]|hr|br|center|script|style)"
    r"(?=[\s>/]|$))",
    re.IGNORECASE,
)
_HTML_RAW_END = {"<!--": "-->", "<pre": "</pre>", "<script": "</script>", "<style": "</style>"}


def _is_indented(line: str, n: int = 4) -> bool:
    return line.startswith("\t") or line.startswith(" " * n)


def _next_nonblank(lines: list[str], i: int) -> int | None:
    while i < len(lines):
        if lines[i].strip():
            return i
        i += 1
    return None


def _split_blocks(text: str) -> list[tuple[bool, str]]:
    """(보호 여부, 원문) 블록 목록. 보호 블록은 내부 빈 줄·들여쓰기를 그대로 둔다."""
    lines = text.split("\n")
    blocks: list[tuple[bool, str]] = []
    prose: list[str] = []

    def flush() -> None:
        if prose:
            blocks.append((False, "\n".join(prose)))
            prose.clear()

    def emit(start: int, end: int) -> None:  # lines[start:end] 보호 블록
        flush()
        blocks.append((True, "\n".join(lines[start:end])))

    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            flush()
            i += 1
            continue
        m = _FENCE_OPEN.match(line)
        if m:  # 코드 펜스 — 같은 문자·같거나 긴 길이로 닫힐 때까지(안쪽 다른 펜스 무시)
            ch, ln = m.group(1)[0], len(m.group(1))
            close = re.compile(rf"^ {{0,3}}{re.escape(ch)}{{{ln},}}\s*$")
            j = i + 1
            while j < n and not close.match(lines[j]):
                j += 1
            emit(i, min(j + 1, n))
            i = j + 1
            continue
        if s.startswith("$$"):  # 수식 블록
            j = i + 1
            if s.count("$$") < 2:
                while j < n and "$$" not in lines[j]:
                    j += 1
                j += 1
            emit(i, min(j, n))
            i = j
            continue
        if s.startswith("|") or s.startswith(">"):  # 표·인용 — 같은 기호로 이어지는 줄
            lead = s[0]
            j = i
            while j < n and lines[j].strip().startswith(lead):
                j += 1
            emit(i, j)
            i = j
            continue
        if _LIST_ITEM.match(line):  # 목록 — 들여쓴 이어쓰기·빈 줄 낀 이어쓰기 포함
            j = i + 1
            while j < n:
                if lines[j].strip():
                    # 들여쓴 이어쓰기·다음 항목·빈 줄 없는 게으른 이어쓰기
                    if (
                        _is_indented(lines[j], 2)
                        or _LIST_ITEM.match(lines[j])
                        or lines[j - 1].strip()
                    ):
                        j += 1
                        continue
                    break
                k = _next_nonblank(lines, j)
                if k is not None and (_is_indented(lines[k], 2) or _LIST_ITEM.match(lines[k])):
                    j = k
                    continue
                break
            emit(i, j)
            i = j
            continue
        if not prose and _is_indented(line):  # 들여쓴 코드 블록(4칸/탭) — 빈 줄 포함
            j = i + 1
            while j < n:
                if lines[j].strip():
                    if not _is_indented(lines[j]):
                        break
                    j += 1
                    continue
                k = _next_nonblank(lines, j)
                if k is not None and _is_indented(lines[k]):
                    j = k
                    continue
                break
            emit(i, j)
            i = j
            continue
        hm = _HTML_BLOCK.match(line)
        if hm:  # 블록 HTML — 주석·pre 등은 닫힘까지, 나머지는 빈 줄까지
            tag = hm.group(0).strip().lower()
            end_tok = _HTML_RAW_END.get(tag)
            j = i
            if end_tok:
                while j < n and end_tok not in lines[j].lower():
                    j += 1
                j += 1
            else:
                while j < n and lines[j].strip():
                    j += 1
            emit(i, min(j, n))
            i = j
            continue
        prose.append(line)
        i += 1
    flush()
    return blocks


def _is_protected_block(block: str) -> bool:
    """표·코드(펜스·들여쓴)·인용·목록·수식·HTML 블록이 하나라도 있으면 True (F65)."""
    return any(protected for protected, _ in _split_blocks(block))


def _break_prose(paragraph: str, max_chars: int) -> str:
    if len(paragraph) <= max_chars:
        return paragraph
    out = []
    buf = ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        if not sentence:
            continue
        if buf and len(buf) + len(sentence) + 1 > max_chars:
            out.append(buf.strip())
            buf = sentence
        else:
            buf = (buf + " " + sentence).strip() if buf else sentence
    if buf:
        out.append(buf.strip())
    return "\n\n".join(out)


def enforce_length(paragraph: str, max_chars: int = MAX_PARAGRAPH_CHARS) -> str:
    """한 단락이 max_chars 초과 시 마침표/물음표/느낌표 후 강제 break. 산문 전용(F65)."""
    if len(paragraph) <= max_chars or _is_protected_block(paragraph):
        return paragraph
    return _break_prose(paragraph, max_chars)


def format_paragraphs(text: str) -> str:
    """단락 break 적용 — 키워드 우선 + 길이 ceiling. 산문에만, 멱등."""
    if not text:
        return text
    keyword_break = "\n\n" not in text
    out: list[str] = []
    for protected, body in _split_blocks(text):
        if protected:
            out.append(body)
            continue
        if keyword_break:
            body = _PARAGRAPH_BREAK_HEAD.sub(r"\1\n\n", body)
        for p in body.split("\n\n"):
            p = p.strip()
            if p:
                out.append(_break_prose(p, MAX_PARAGRAPH_CHARS))
    return "\n\n".join(out)
