"""독자 용어 목록(v1.14) — 편집 단계가 쓴 `edit/reader_terms.json`을 용어 대장 아래 층으로 겹친다.

기획서 8절 용어표(승인된 말)가 늘 이긴다. 목록은 독자가 낯설어할 말을 더할 뿐이다 — 대장을 바꾸지 않는다.
LLM 호출 없음."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from techdoc_core.edit import READER_TERMS_FILE
from techdoc_core.terms import Term, TermBook

READER_LAYER = "reader"


class ReaderTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    term: str = Field(..., min_length=1)
    meaning: str = Field(..., min_length=1)
    variants: list[str] = Field(default_factory=list)  # 같은 뜻으로 섞여 쓰이기 쉬운 다른 말(확인 목록용)
    source: Literal["plan", "keyref", "general"]


def load_reader_terms(out_dir: Path) -> tuple[list[ReaderTerm], list[str]]:
    """(항목, 알림). 파일이 없으면 `([], [])`, 꼴이 깨지면 항목 없이 알림 하나."""
    path = Path(out_dir) / READER_TERMS_FILE
    if not path.is_file():
        return [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("terms"), list):
            raise ValueError('최상위는 {"terms": [...]} 꼴이어야 함')
        return [ReaderTerm.model_validate(r) for r in data["terms"]], []
    except (OSError, ValueError, ValidationError) as e:  # JSONDecodeError는 ValueError
        return [], [f"독자 용어 목록을 읽지 못함 — {path.name}: {str(e).splitlines()[0]}"]


def merge_reader_terms(book: TermBook | None,
                       rows: list[ReaderTerm]) -> tuple[TermBook | None, list[str]]:
    """대장 아래에 목록을 더한다. 대장 행이 이기고(같은 핵심어는 건너뜀), 대장의 버린 말과 부딪치는 항목은 버린다."""
    if not rows:
        return book, []
    out = TermBook(terms=dict(book.terms) if book else {}, units=list(book.units) if book else [],
                   sources=list(book.sources) if book else [],
                   reader_variants={k: list(v) for k, v in (book.reader_variants if book else {}).items()})
    ledger = set(book.terms) if book else set()  # 충돌은 대장 항목과만 본다(목록 순서에 좌우되지 않게)
    rejected = out.rejected_index()
    notes: list[str] = []
    added = False
    for row in rows:
        if row.term in out.terms:
            continue  # 대장 행이 이긴다
        if row.term in rejected:
            notes.append(f"독자 용어 「{row.term}」 — 대장이 버린 말(핵심어 「{rejected[row.term]}」)이라 뺌")
            continue
        clash = next((v for v in row.variants if v in ledger), None)
        if clash is not None:
            notes.append(f"독자 용어 「{row.term}」 — 다른 말 「{clash}」이 대장 핵심어라 뺌")
            continue
        out.terms[row.term] = Term(term=row.term, meaning=row.meaning, layer=READER_LAYER, rejected=[])
        if row.variants:
            out.reader_variants[row.term] = list(row.variants)
        added = True
    return (out if added or book is not None else book), notes
