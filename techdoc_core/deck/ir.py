"""덱 IR `techdoc-deck/1` — 덱 렌더러 둘(PPTX·웹)과 qc 어댑터의 공통 입력 (v1.12-h1, 결정 E23-1).

출력 `<out>/render/deck/deck.json` (경로는 `techdoc_core.plan.trace.DECK_IR` — V104가 같은 곳을 읽는다)::

    {schema: techdoc-deck/1, title, version, label, org, theme, theme_file?, edition?,
     slides[{id, type, crumb, item?, headline, source, takeaway?, badge?, notes?, hidden,
             chap?, refs?, mark?, plan_msg?, word_wrap?, body{…유형별}}],
     sources{키: [원고 md 경로]}, source_hash}

- `sources`: 설정 `sources`의 경로·글롭을 설정 파일 폴더 기준으로 풀어 정렬한 상대 경로(키도 자연 정렬).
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
           "write_deck_ir"]

DECK_SCHEMA = "techdoc-deck/1"
_OPTIONAL = ("item", "takeaway", "badge", "notes", "chap", "refs", "mark", "plan_msg", "word_wrap")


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

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"schema": DECK_SCHEMA, "title": self.title, "version": self.version,
                             "label": self.label, "org": self.org, "theme": self.theme,
                             "slides": self.slides, "sources": self.sources,
                             "source_hash": self.source_hash}
        if self.theme_file is not None:
            d["theme_file"] = self.theme_file
        if self.edition is not None:
            d["edition"] = self.edition
        return d


def _slide(sp: SlideSpec) -> dict[str, Any]:
    d: dict[str, Any] = {"id": sp.id, "type": sp.type, "crumb": sp.crumb, "headline": sp.headline,
                         "source": sp.source, "hidden": sp.hidden, "body": sp.body}
    for k in _OPTIONAL:
        v = getattr(sp, k)
        if v is not None:
            d[k] = v
    return d


def _rel(p: Path, base: Path) -> str:
    return Path(os.path.relpath(p, base)).as_posix()


def resolve_sources(config: DeckConfig) -> dict[str, list[str]]:
    """설정 `sources` → {키: [설정 폴더 기준 상대 경로]} — 글롭은 풀어 정렬, 키는 자연 정렬."""
    base = config.base_dir
    out: dict[str, list[str]] = {}
    for key in sorted(config.sources, key=natural_key):
        paths: list[str] = []
        for pat in config.sources[key]:
            if glob.has_magic(pat):
                hits = sorted(_rel(Path(h), base) for h in glob.glob(str(base / pat)))
                paths.extend(hits)
            else:
                paths.append(Path(pat).as_posix())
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
                  theme=config.theme, slides=[_slide(s) for s in specs], sources=sources,
                  source_hash=_source_hash(sources, config.base_dir),
                  theme_file=config.theme_file, edition=config.edition)


def deck_ir_bytes(ir: DeckIR) -> bytes:
    return (json.dumps(ir.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_deck_ir(ir: DeckIR, out_dir: str | Path) -> Path:
    """`<out_dir>/render/deck/deck.json`에 쓴다(`trace.DECK_IR`)."""
    p = Path(out_dir) / DECK_IR
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(deck_ir_bytes(ir))
    return p
