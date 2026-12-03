"""덱 IR `techdoc-deck/1` — 덱 렌더러 둘(PPTX·웹)과 qc 어댑터의 공통 입력 (v1.12-h1, 결정 E23-1).

출력 `<out>/render/deck/deck.json` (경로는 `techdoc_core.plan.trace.DECK_IR` — V104가 같은 곳을 읽는다)::

    {schema: techdoc-deck/1, title, version, label, org, theme, theme_file?, edition?,
     options{word_wrap, show_source, editable}, cover{kicker, title1, title2, motif_labels, …},
     slides[{id, type, crumb, item?, headline, source, takeaway?, badge?, notes?, hidden, word_wrap,
             chap?, refs?, mark?, plan_msg?, emphasis?, body{…유형별}}],
     sources{키: [원고 md 경로]}, source_hash, numcheck_skip_types?}

- `numcheck_skip_types`: 설정의 수치 대조(qc V96)에서 뺄 장 유형 — 있을 때만 싣는다(v1.12-h4).
- `slide_types`(v1.12-h6): 설정의 사용자 장 유형 모듈 경로(설정 폴더 기준, 있을 때만). 그 유형의 장은
  `user_type{module, spec_dir}`을 달고 `body`에 원본 필드를 그대로 싣는다 — PPTX 생성기가 모듈 함수에 넘기고,
  웹 덱은 「PPTX 전용 장」 표지로 낸다(`techdoc_core.deck.legacy_api`). 선택 칸이라 없는 IR 바이트는 그대로.
- `sources_base`: `sources` 상대 경로의 기준(설정 폴더)을 덱 IR 폴더에서 본 상대 경로 — `write_deck_ir`가 출처가
  있을 때만 싣는다(v1.12-h4 리뷰 1차 M3, 선택 칸이라 출처 없는 IR 바이트는 그대로).

- `options`: 덱 단위 설정 — 어절 줄바꿈·출처 줄 표시·편집 가능 도판. `cover`: 설정의 표지 값 그대로.
- 슬라이드 `word_wrap`은 「슬라이드 > 설계 파일 options > 설정」 순으로 합친 값(모든 장에 있다).
- `sources`: 설정 `sources`의 경로·글롭을 설정 파일 폴더 기준으로 풀어 정렬한 상대 경로(키도 자연 정렬).
  절대 경로도 설정 폴더 기준 상대 경로로 바꿔 싣는다(기계 경로가 IR에 들어가지 않게, G13).
  0건 글롭은 글롭 글 그대로 남겨 `missing`으로 센다.
- `source_hash`: (키, 경로, 파일 내용 sha256)을 순서대로 이은 sha256 — 원고가 바뀌면 바뀐다.
  없는 파일은 `missing`으로 넣는다(조용히 빼지 않음).
- 결정성(G13): 시각·랜덤 id 없음, JSON 키 정렬, `\\n` 줄끝, UTF-8. 카드·KeyRef 스키마와 무관한 렌더 산출물이다.

LLM 호출 0회.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from techdoc_core.deck.spec import DeckConfig, SlideSpec
from techdoc_core.ordering import natural_key
from techdoc_core.plan.trace import DECK_IR

__all__ = ["DECK_SCHEMA", "DeckIR", "build_deck_ir", "deck_ir_bytes", "resolve_sources",
           "set_sources_base", "write_deck_ir"]

DECK_SCHEMA = "techdoc-deck/1"
_OPTIONAL = ("item", "takeaway", "badge", "notes", "chap", "refs", "mark", "plan_msg", "user_type",
             "emphasis")  # emphasis: 강조 칸(검증 F4 V-58) — 있을 때만 싣는다(없는 IR 바이트는 그대로)


@dataclass
class DeckIR:
    title: str
    version: str
    label: str
    org: str
    theme: str
    slides: list[dict[str, Any]] = field(default_factory=list)
    sources: dict[str, list[str]] = field(default_factory=dict)
    source_hash: str = ""
    theme_file: str | None = None
    edition: str | None = None
    options: dict[str, bool] = field(default_factory=dict)
    cover: dict[str, Any] = field(default_factory=dict)
    numcheck_skip_types: list[str] = field(default_factory=list)  # qc V96이 뺄 장 유형(있을 때만 싣는다)
    # `sources` 상대 경로의 기준(설정 폴더)을 덱 IR 폴더에서 본 상대 경로 — 쓸 때 정한다(`set_sources_base`).
    # 원고 출처가 있을 때만 싣는다(선택 칸 — 출처 없는 IR 바이트는 그대로)
    sources_base: str | None = None
    slide_types: list[str] = field(default_factory=list)  # 사용자 장 유형 모듈(설정 폴더 기준, 있을 때만 싣는다)
    base_dir: Path | None = field(default=None, repr=False, compare=False)  # 설정 폴더(싣지 않음)
    # 불러온 사용자 장 유형(`legacy_api.LegacyAPI`) — `deck_build.load_deck`이 달고 생성기가 쓴다(싣지 않음)
    user_types: Any = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"schema": DECK_SCHEMA, "title": self.title, "version": self.version,
                             "label": self.label, "org": self.org, "theme": self.theme,
                             "options": self.options, "cover": self.cover,
                             "slides": self.slides, "sources": self.sources,
                             "source_hash": self.source_hash}
        if self.theme_file is not None:
            d["theme_file"] = self.theme_file
        if self.edition is not None:
            d["edition"] = self.edition
        if self.numcheck_skip_types:
            d["numcheck_skip_types"] = list(self.numcheck_skip_types)
        if self.sources_base is not None:
            d["sources_base"] = self.sources_base
        if self.slide_types:
            d["slide_types"] = list(self.slide_types)
        return d


def _slide(sp: SlideSpec, word_wrap: bool) -> dict[str, Any]:
    d: dict[str, Any] = {"id": sp.id, "type": sp.type, "crumb": sp.crumb, "headline": sp.headline,
                         "source": sp.source, "hidden": sp.hidden,
                         "word_wrap": word_wrap if sp.word_wrap is None else sp.word_wrap,
                         "body": sp.body}
    for k in _OPTIONAL:
        v = getattr(sp, k)
        if v is not None:
            d[k] = v
    return d


def _rel(p: Path, base: Path) -> str:
    """설정 폴더 기준 상대 경로(posix). 다른 드라이브라 상대로 못 만들면 절대 경로 그대로."""
    try:
        return Path(os.path.relpath(Path(p).resolve(), Path(base).resolve())).as_posix()
    except ValueError:
        return Path(p).as_posix()


def resolve_sources(config: DeckConfig) -> dict[str, list[str]]:
    """설정 `sources` → {키: [설정 폴더 기준 상대 경로]} — 글롭은 풀어 정렬, 키는 자연 정렬.

    설정 폴더 이름의 글롭 문자(`[`·`*`)는 이스케이프한다. 0건 글롭은 글 그대로 남긴다(missing).
    """
    base = config.base_dir
    out: dict[str, list[str]] = {}
    for key in sorted(config.sources, key=natural_key):
        paths: list[str] = []
        for pat in config.sources[key]:
            absolute = Path(pat).is_absolute()
            if glob.has_magic(pat):
                search = pat if absolute else os.path.join(glob.escape(str(base)), pat)
                hits = sorted(_rel(Path(h), base) for h in glob.glob(search))
                paths.extend(hits or [_rel(Path(pat), base) if absolute else Path(pat).as_posix()])
            else:
                paths.append(_rel(Path(pat), base) if absolute else Path(pat).as_posix())
        out[key] = sorted(dict.fromkeys(paths))
    return out


def _source_hash(sources: dict[str, list[str]], base: Path) -> str:
    h = hashlib.sha256()
    for key in sources:
        for rel in sources[key]:
            p = base / rel
            digest = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "missing"
            h.update(f"{key}\t{rel}\t{digest}\n".encode())
    return "sha256:" + h.hexdigest()


def build_deck_ir(config: DeckConfig, specs: list[SlideSpec]) -> DeckIR:
    """설정 + 설계 파일 장들 → 덱 IR. 장 순서는 받은 순서(설정 `specs` 순서) 그대로."""
    sources = resolve_sources(config)
    return DeckIR(title=config.title, version=config.version, label=config.label, org=config.org,
                  theme=config.theme, slides=[_slide(s, config.word_wrap) for s in specs],
                  sources=sources, source_hash=_source_hash(sources, config.base_dir),
                  theme_file=config.theme_file, edition=config.edition,
                  options={"word_wrap": config.word_wrap, "show_source": config.show_source,
                           "editable": config.editable},
                  cover=dict(config.cover),
                  numcheck_skip_types=list(config.numcheck_skip_types),
                  slide_types=[str(p) for p in config.slide_types],
                  base_dir=config.base_dir)


def set_sources_base(ir: DeckIR, deck_dir: str | Path) -> DeckIR:
    """`sources` 기준(설정 폴더)을 덱 IR 폴더 `deck_dir`에서 본 상대 경로로 싣는다 — qc V96이 같은 기준으로 푼다.
    출처가 없거나 설정 폴더를 모르거나 다른 드라이브라 상대 경로를 못 만들면 싣지 않는다(기계 경로 금지, G13)."""
    if not ir.sources or ir.base_dir is None:
        return ir
    try:
        ir.sources_base = Path(os.path.relpath(Path(ir.base_dir).resolve(),
                                               Path(deck_dir).resolve())).as_posix()
    except ValueError:
        ir.sources_base = None
    return ir


def deck_ir_bytes(ir: DeckIR) -> bytes:
    return (json.dumps(ir.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_deck_ir(ir: DeckIR, out_dir: str | Path) -> Path:
    """`<out_dir>/render/deck/deck.json`에 쓴다(`trace.DECK_IR`)."""
    p = Path(out_dir) / DECK_IR
    p.parent.mkdir(parents=True, exist_ok=True)
    set_sources_base(ir, p.parent)
    p.write_bytes(deck_ir_bytes(ir))
    return p
