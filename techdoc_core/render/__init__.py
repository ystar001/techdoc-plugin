"""렌더 공통 층 — 중간 표현 IR(D5.1). 웹북·PDF·DOCX·MD 렌더러가 같은 IR을 읽는다."""
from techdoc_core.render.ir import (
    IR_SCHEMA,
    IRBook,
    IRChapter,
    IRFigure,
    IRPart,
    IRSection,
    assemble_ir_from_cards,
    assemble_ir_from_md,
    build_ir_from_cards,
    build_ir_from_md,
    load_ir,
)

__all__ = [
    "IR_SCHEMA",
    "IRBook",
    "IRChapter",
    "IRFigure",
    "IRPart",
    "IRSection",
    "assemble_ir_from_cards",
    "assemble_ir_from_md",
    "build_ir_from_cards",
    "build_ir_from_md",
    "load_ir",
]
