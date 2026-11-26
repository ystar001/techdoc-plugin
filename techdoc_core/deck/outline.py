"""책 IR → 결정적 덱 뼈대 `deck_outline.json` (v1.12-h1, 결정 E23-1).

콘티(LLM, `/techdoc-deck`)의 입력이자 진단 단계의 수치다. 판단은 하지 않고 IR에서 셀 수 있는 것만 싣는다::

    {schema: techdoc-deck-outline/1, title, edition, ir_source_hash, plan, plan_flow[],
     divs[{level: part|chapter, part_id, chapter_id?, no, name, sections[[절 id, 제목]]}],
     body_candidates[{chapter_id, section_id, title, anchor, chars, tables, figures}],
     tables[{id, chapter_id, section_id, caption, rows, cols, assign}],
     figures[{id, chapter_id, section_id, kind, caption, min_text_pt, assign}],
     assign_options[본편 가공, 부록 원표, 원고 참조], numbers{장 id: [{text, count}]},
     sources{장 id: [md 경로]}, warnings[]}

- 부·장 → DIV 후보(부가 둘 이상일 때만 부 간지 후보도), 절(`## `) → 본문 장 후보(앵커·글자 수 — 코드 펜스
  속 글자와 표 구분선은 세지 않음). 절이 없는 장은 장 전체를 후보 하나로.
- 표·그림의 `assign`(본편 가공 / 부록 원표 / 원고 참조)은 비워 둔다 — 콘티가 정한다.
- 숫자 목록: 장 md에서 수치(단위 포함)를 처음 나온 차례로, 같은 글은 횟수로. 코드·REF 번호·헤딩 번호·
  표·그림 캡션 번호(「표 1.1」)는 수치가 아니라 뺀다.
- `--edition L`: 장 md를 `editions/<L>/<IR 장 파일 상대 경로>`(= `editions/<L>/md/<…>`)에서 읽는다(구조는 원본 IR). 판 md가 없는 장은
  원본 md로 두고 `warnings`에 적는다.

결정적(IR 순서·정렬된 JSON 키·시각 없음). LLM 호출 0회.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from techdoc_core.plan.trace import DECK_IR, EDITIONS_DIR, IR_DIR, edition_md_path
from techdoc_core.render.ir import IRBook, _figures, load_ir
from techdoc_core.text.fence import fence_open, is_fence_close

__all__ = ["ASSIGN_OPTIONS", "OUTLINE_FILE", "OUTLINE_SCHEMA", "build_outline", "chapter_numbers",
           "outline_bytes", "outline_path", "write_outline"]

OUTLINE_SCHEMA = "techdoc-deck-outline/1"
OUTLINE_FILE = "deck_outline.json"
ASSIGN_OPTIONS = ["본편 가공", "부록 원표", "원고 참조"]

_MD_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
_HTML_TABLE = re.compile(r"<table\b", re.I)
_ITALIC = re.compile(r"^\*([^*].*?)\*$")
_TABLE_CAPTION = re.compile(r"^(?:표|Table)\s*[\dA-Za-z]")
# 수치가 아닌 번호 — 헤딩 앞 번호, 표·그림 캡션 번호, REF 번호
_HEADING_NO = re.compile(r"^#{1,6}\s+(?:제\s*)?\d+(?:\.\d+)*\s*[장절부편]?\.?\s*")
_CAPTION_NO = re.compile(r"(?:표|그림|도식|Table|Figure|Fig\.)\s*\d+(?:[.\-]\d+)*")
_REF = re.compile(r"REF-\d+(?:\s*[~∼]\s*(?:REF-)?\d+)?")  # noqa: RUF001
_LINK_TARGET = re.compile(r"\]\([^)]*\)")
_HTML_TAG = re.compile(r"<[^>]+>")
_INLINE_CODE = re.compile(r"`[^`]*`")
_UNIT_LATIN = r"%p|%|km|cm|mm|kg|ha|m|g|t"
_UNIT_KO = r"시간|배|원|만|억|조|명|개|건|년|월|일|분|초|㎞|㎡|℃|°C"
_NUMBER = re.compile(
    r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
    rf"(?:\s?(?:{_UNIT_LATIN})(?![A-Za-z])|(?:{_UNIT_KO}))?")


def outline_path(out_dir: str | Path) -> Path:
    return Path(out_dir) / DECK_IR.parent / OUTLINE_FILE


def _split(md: str) -> tuple[list[str], list[list[str]]]:
    """장 md → (첫 절 앞 줄들, 절마다 줄들 — 첫 줄이 `## ` 헤딩). 코드 펜스 안의 `## `는 나누지 않는다
    (IR `_sections`와 같은 규칙이라 절 차례가 IR 절과 맞는다)."""
    pre: list[str] = []
    secs: list[list[str]] = []
    fence = 0
    for line in md.splitlines():
        if fence:
            if is_fence_close(line, fence):
                fence = 0
        else:
            opened = fence_open(line)
            if opened:
                fence = opened[0]
            elif line.startswith("## "):
                secs.append([line])
                continue
        (secs[-1] if secs else pre).append(line)
    return pre, secs


def _prose_lines(lines: list[str]) -> list[str]:
    """코드 펜스(여는·닫는 줄 포함)를 뺀 줄."""
    out: list[str] = []
    fence = 0
    for line in lines:
        if fence:
            if is_fence_close(line, fence):
                fence = 0
            continue
        opened = fence_open(line)
        if opened:
            fence = opened[0]
            continue
        out.append(line)
    return out


def _chars(lines: list[str]) -> int:
    n = 0
    for line in _prose_lines(lines):
        if _MD_TABLE_SEP.match(line) or line.startswith("# "):
            continue
        n += len(re.sub(r"\s|\*\*|\|", "", line))
    return n


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _tables(lines: list[str]) -> list[dict[str, Any]]:
    """md 표(구분선 있는 파이프 표)·HTML 표 → [{caption, rows, cols}] (차례대로)."""
    prose = _prose_lines(lines)
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(prose):
        line = prose[i]
        if i > 0 and _MD_TABLE_SEP.match(line) and "|" in prose[i - 1]:
            header = prose[i - 1]
            j = i + 1
            while j < len(prose) and "|" in prose[j] and prose[j].strip():
                j += 1
            caption = ""
            k = i - 2
            while k >= 0 and not prose[k].strip():
                k -= 1
            before = prose[k].strip() if k >= 0 else ""
            after = prose[j].strip() if j < len(prose) else ""
            for cand in (before, after):  # 표 위 캡션을 먼저, 없으면 표 아래 캡션
                m = _ITALIC.match(cand)
                text = m.group(1).strip() if m else (cand if cand is before else "")
                if _TABLE_CAPTION.match(text):
                    caption = text
                    break
            out.append({"caption": caption, "rows": j - i - 1, "cols": len(_cells(header))})
            i = j
            continue
        for _ in _HTML_TABLE.finditer(line):
            out.append({"caption": "", "rows": None, "cols": None})
        i += 1
    return out


def chapter_numbers(md: str) -> list[dict[str, Any]]:
    """장 md의 수치 → [{text, count}] (처음 나온 차례). 코드·REF·헤딩 번호·캡션 번호는 뺀다."""
    counts: dict[str, int] = {}
    for line in _prose_lines(md.splitlines()):
        if _MD_TABLE_SEP.match(line):
            continue
        s = _HEADING_NO.sub("", line)
        for rx in (_INLINE_CODE, _LINK_TARGET, _HTML_TAG, _REF, _CAPTION_NO):
            s = rx.sub(" ", s)
        for m in _NUMBER.finditer(s):
            text = re.sub(r"\s+", "", m.group(0))
            counts[text] = counts.get(text, 0) + 1
    return [{"text": t, "count": c} for t, c in counts.items()]


def _edition_md(out: Path, edition: str, ir_file: str) -> Path:
    return edition_md_path(out, edition, ir_file)  # IR 장 파일 상대 경로 전체(md/<…>) — 덱 수치 대조와 같은 함수


def build_outline(out_dir: str | Path, *, edition: str | None = None,
                  plan_flow: list[dict] | None = None, plan: str | None = None) -> dict[str, Any]:
    """`<out>/render/ir/` → 덱 뼈대(dict). IR이 없으면 FileNotFoundError, 판 폴더가 없어도 FileNotFoundError."""
    out = Path(out_dir)
    ir_dir = out / IR_DIR
    if not (ir_dir / "book.json").is_file():
        raise FileNotFoundError(f"책 IR 없음: {ir_dir / 'book.json'} — 먼저 /techdoc-render --ir")
    if edition is not None and not (out / EDITIONS_DIR / edition / "md").is_dir():
        raise FileNotFoundError(f"판 폴더 없음: {out / EDITIONS_DIR / edition / 'md'}")
    book: IRBook = load_ir(ir_dir)
    warnings_: list[str] = []
    divs: list[dict[str, Any]] = []
    body: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []
    figures: list[dict[str, Any]] = []
    numbers: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, list[str]] = {}
    multi_part = len(book.parts) > 1
    figs_by_ch: dict[str, list] = {}
    for f in book.figures:
        figs_by_ch.setdefault(f.chapter, []).append(f)
    no = 0
    for part in book.parts:
        if multi_part:
            divs.append({"level": "part", "part_id": part.id, "no": len(
                [d for d in divs if d["level"] == "part"]) + 1, "name": part.label,
                "sections": [[c.id, c.label] for c in part.chapters]})
        for ch in part.chapters:
            no += 1
            md, src = ch.md, f"{IR_DIR.as_posix()}/{ch.file}"
            if edition is not None:
                ep = _edition_md(out, edition, ch.file)
                if ep.is_file():
                    md = ep.read_bytes().decode("utf-8")
                    src = ep.relative_to(out).as_posix()
                else:
                    warnings_.append(f"{ch.id}: 판 {edition} md 없음 — 원본 md로 둠 ({ch.file})")
            sources[ch.id] = [src]
            divs.append({"level": "chapter", "part_id": part.id, "chapter_id": ch.id, "no": no,
                         "name": ch.label, "sections": [[s.id, s.title] for s in ch.sections]})
            pre, secs = _split(md)
            ir_secs = list(ch.sections)
            if edition is None and len(secs) != len(ir_secs):
                warnings_.append(f"{ch.id}: md 절 {len(secs)}개 ≠ IR 절 {len(ir_secs)}개 — 차례로 맞춤")
            chunks: list[tuple[str | None, str, str, list[str]]] = []
            if secs:
                if any(ln.strip() and not ln.startswith("# ") for ln in pre):
                    chunks.append((None, "", "", pre))  # 첫 절 앞 글(표·그림 자리 셈용)
                for k, lines in enumerate(secs):
                    s = ir_secs[k] if k < len(ir_secs) else None
                    title = s.title if s else lines[0][3:].strip()
                    chunks.append((s.id if s else f"{ch.id}.s{k + 1}", title,
                                   s.anchor if s else "", lines))
            else:
                chunks.append((None, ch.label, "", pre))
            ch_figs = figs_by_ch.get(ch.id, [])
            fi = ti = 0
            for sid, title, anchor, lines in chunks:
                n_fig = len(_figures(ch.id, "\n".join(lines)))
                sec_tables = _tables(lines)
                for t in sec_tables:
                    ti += 1
                    tables.append({"id": f"{ch.id}-tab{ti}", "chapter_id": ch.id, "section_id": sid,
                                   **t, "assign": ""})
                for f in ch_figs[fi:fi + n_fig]:
                    figures.append({"id": f.id, "chapter_id": ch.id, "section_id": sid,
                                    "kind": f.kind, "caption": f.caption,
                                    "min_text_pt": f.min_text_pt, "assign": ""})
                fi += n_fig
                if sid is None and secs:
                    continue  # 첫 절 앞 글은 본문 후보로 세우지 않는다(장 간지 몫)
                body.append({"chapter_id": ch.id, "section_id": sid, "title": title,
                             "anchor": anchor, "chars": _chars(lines[1:] if secs else lines),
                             "tables": len(sec_tables), "figures": n_fig})
            for f in ch_figs[fi:]:  # md에서 자리를 못 찾은 IR 그림 — 장에만 단다
                figures.append({"id": f.id, "chapter_id": ch.id, "section_id": None,
                                "kind": f.kind, "caption": f.caption,
                                "min_text_pt": f.min_text_pt, "assign": ""})
            numbers[ch.id] = chapter_numbers(md)
    return {
        "schema": OUTLINE_SCHEMA,
        "title": book.title,
        "edition": edition,
        "ir_source_hash": book.source_hash,
        "plan": plan,
        "plan_flow": list(plan_flow or []),
        "divs": divs,
        "body_candidates": body,
        "tables": tables,
        "figures": figures,
        "assign_options": list(ASSIGN_OPTIONS),
        "numbers": numbers,
        "sources": sources,
        "warnings": warnings_,
    }


def outline_bytes(outline: dict[str, Any]) -> bytes:
    return (json.dumps(outline, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_outline(out_dir: str | Path, outline: dict[str, Any], path: str | Path | None = None) -> Path:
    p = Path(path) if path is not None else outline_path(out_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(outline_bytes(outline))
    return p
