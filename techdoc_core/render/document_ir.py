"""`document_final.json`(Document) → 중간 표현 IR (v1.12-d4, 설계 Q6).

단일파일 기본 경로(`render -i document_final.json`)가 IR을 거치게 하는 어댑터. 카드 경로
(`assemble_ir_from_cards`)와 같은 장 md 함수(`render_group_md`)·같은 조립(`_assemble`)을 쓴다.

- 절 개요(`DocumentSection.html_content`) → 장 하나(`# <절 id> — <제목>` + 본문)
- 카드(기술·프로젝트·제품) → 카드 경로와 같은 장 md. 블록 헤딩은 옛 렌더러와 같은 한국어 라벨
- 별첨(기술·프로젝트) → 별첨 Part의 장. 블록·메타·도표·수식(옛 경로가 버리던 것)도 싣는다

블록 내용이 HTML 조각이면 md 안의 HTML 블록으로 그대로 간다(markdown이 통과시킨다). 글은 지우지 않는다.
LLM 호출 0회·결정론적 — 원천 해시는 Document JSON(키 정렬)에서.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from techdoc_core.render.ir import IRBook, _assemble, _common_inputs, _project_meta, _source_hash
from techdoc_core.renderers.card_renderer import (
    BLOCK_LABELS_PRODUCT,
    BLOCK_LABELS_PROJECT,
    BLOCK_LABELS_PROJECT_APPENDIX,
    BLOCK_LABELS_TECH,
    BLOCK_LABELS_TECH_APPENDIX,
)
from techdoc_core.renderers.markdown_tree import parent_of, render_group_md
from techdoc_core.routing_config import DEFAULT_ROUTING, _sort_key, parse_card_id

if TYPE_CHECKING:
    from techdoc_core.models import Document
    from techdoc_core.qc.config import ProjectConfig


def _blocks(obj, labels: dict[str, str]) -> dict:
    """모델 블록 필드 → 카드 `sections`(절 제목 = 라벨). 빈 블록은 뺀다."""
    out = {}
    for key, label in labels.items():
        body = str(getattr(obj, key, "") or "").strip()
        if body:
            out[key] = {"title": label, "body": body}
    return out


def _meta_section(pairs: list[tuple[str, str]]) -> dict | None:
    rows = [f"- **{k}**: {v}" for k, v in pairs if str(v or "").strip()]
    return {"title": "개요 정보", "body": "\n".join(rows)} if rows else None


def _with_meta(sections: dict, meta: dict | None) -> dict:
    return {"meta": meta, **sections} if meta else sections


def _equations_md(equations: list) -> str:
    """별첨 수식 목록 → `$$…$$` 블록(+ 캡션 줄). 옛 경로는 싣지 않던 것 — 글을 버리지 않는다."""
    out = []
    for eq in equations or []:
        if not isinstance(eq, dict):
            continue
        tex = str(eq.get("latex") or eq.get("tex") or eq.get("expression") or "").strip()
        if not tex:
            continue
        out.append(f"$${tex}$$")
        cap = str(eq.get("caption") or eq.get("description") or "").strip()
        if cap:
            out.append(f"*{cap}*")
    return "\n\n".join(out)


# 원고 JSON 카드에 있어도 Document 모델이 읽지 않는 칸 가운데 카드 경로처럼 싣는 것(F1 V-04와 같은 규칙)
CARRIED_RAW_FIELDS = ("conclusion", "quick_summary")
_CARD_LISTS = ("tech_cards", "project_cards", "product_cards", "tech_appendices", "project_appendices")
# 렌더가 쓰는 칸(블록·메타·그림) + 식별·점검 칸 — 보고에서 「안 실은 칸」으로 세지 않는다. 모델이 읽어도
# 렌더가 쓰지 않는 칸(별첨 `org_chart`·`timeline_chart` 등)은 센다(조용한 누락 금지)
_MODEL_FIELDS = {"id", "name", "name_en", "importance", "blocks", "ref_ids", "self_check", "figures",
                 "diagrams", "meta", "source_card_id", "model", "maker", "country", "equations", "type",
                 *CARRIED_RAW_FIELDS}


def _raw_cards(raw: dict | None) -> dict[str, dict]:
    """원고 JSON(document_final·draft) → {카드 id: 원래 카드 dict}."""
    out: dict[str, dict] = {}
    for key in _CARD_LISTS:
        for c in (raw or {}).get(key) or []:
            if isinstance(c, dict) and c.get("id"):
                out[str(c["id"])] = c
    return out


def document_field_report(raw: dict) -> dict[str, dict[str, int]]:
    """standard 원고 JSON에서 렌더에 실리지 않는 카드 칸 집계 — 카드 경로 `card_field_report`와 같은 꼴
    (`unknown`: 칸 → 카드 수, `quick_summary.*` 하위 포함). 렌더 보고가 「경고: 렌더에 실리지 않은 칸」으로 낸다."""
    from techdoc_core.renderers.markdown_tree import RENDERED_CARD_FIELDS, _present

    unknown: dict[str, int] = {}
    for c in _raw_cards(raw).values():
        for k, v in c.items():
            if k not in _MODEL_FIELDS and _present(v):
                unknown[k] = unknown.get(k, 0) + 1
        q = c.get("quick_summary")
        if isinstance(q, dict):
            for k, v in q.items():
                name = f"quick_summary.{k}"
                if name not in RENDERED_CARD_FIELDS and _present(v):
                    unknown[name] = unknown.get(name, 0) + 1
    return {"notes": {}, "unknown": dict(sorted(unknown.items())), "meta_unknown": {}, "meta_split": {}}


def document_cards(doc: Document, raw: dict | None = None) -> dict[str, dict]:
    """Document → {카드 id: 카드 dict}(카드 JSON과 같은 꼴 — `sections`·`figures`·`diagrams`).

    raw: 같은 원고의 JSON(dict). 주면 모델이 읽지 않는 `conclusion`·`quick_summary`(한 줄 정리·요점 등)를
    카드 경로와 같게 싣는다(검증 V-04 규칙을 standard 경로에도). 없으면 옛 결과 그대로."""
    cards = _document_cards(doc)
    for cid, rc in _raw_cards(raw).items():
        if cid in cards:
            cards[cid].update({k: rc[k] for k in CARRIED_RAW_FIELDS if rc.get(k)})
    return cards


def _document_cards(doc: Document) -> dict[str, dict]:
    cards: dict[str, dict] = {}
    for c in doc.tech_cards:
        cards[c.id] = {"card_id": c.id, "title": c.name, "sections": _blocks(c, BLOCK_LABELS_TECH),
                       "figures": c.figures, "diagrams": c.diagrams}
    for c in doc.project_cards:
        meta = _meta_section([("수행 기관", c.institution), ("연구 책임자", c.pi),
                              ("기간", c.period), ("예산", c.budget), ("자금원", c.sponsor)])
        cards[c.id] = {"card_id": c.id, "title": c.name,
                       "sections": _with_meta(_blocks(c, BLOCK_LABELS_PROJECT), meta),
                       "figures": c.figures, "diagrams": c.diagrams}
    for c in doc.product_cards:
        maker = f"{c.maker} ({c.country})" if c.maker and c.country else c.maker
        meta = _meta_section([("모델", c.model), ("제조사", maker)])
        cards[c.id] = {"card_id": c.id, "title": c.name,
                       "sections": _with_meta(_blocks(c, BLOCK_LABELS_PRODUCT), meta),
                       "figures": c.figures, "diagrams": c.diagrams}
    for a in doc.tech_appendices:
        secs = _blocks(a, BLOCK_LABELS_TECH_APPENDIX)
        eq = _equations_md(a.equations)
        if eq:
            secs["equations"] = {"title": "수식", "body": eq}
        cards[a.id] = {"card_id": a.id, "title": f"[기술 심층분석] {a.name}",
                       "sections": _with_meta(secs, _meta_section([("본문 카드", a.source_card_id)])),
                       "diagrams": a.diagrams}
    for a in doc.project_appendices:
        meta = _meta_section([("본문 카드", a.source_card_id), ("수행 기관", a.institution),
                              ("연구 책임자", a.pi), ("기간", a.period), ("예산", a.budget),
                              ("자금원", a.sponsor)])
        cards[a.id] = {"card_id": a.id, "title": f"[프로젝트 심층분석] {a.name}",
                       "sections": _with_meta(_blocks(a, BLOCK_LABELS_PROJECT_APPENDIX), meta),
                       "diagrams": a.diagrams}
    return cards


def _section_md(sid: str, title: str, html: str) -> str:
    head = f"# {sid} — {title}".rstrip(" —")
    return f"{head}\n\n{html.strip()}\n"


def assemble_ir_from_document(doc: Document, *, routing_config=None, refs: Path | None = None,
                              project: ProjectConfig | None = None,
                              base_dirs: list[Path] | None = None, raw: dict | None = None) -> IRBook:
    """Document → IRBook (디스크에 쓰지 않음). 제목은 설정 개요 → Document 제목 순.
    raw: 원고 JSON — 주면 결론·핵심요약 칸도 싣는다(`document_cards`)."""
    config = routing_config or DEFAULT_ROUTING
    cards = document_cards(doc, raw)
    parts_in: dict[str, dict[str, str]] = {}
    groups: dict[tuple[str, str], list[tuple[tuple, dict]]] = {}
    for cid, card in cards.items():
        pid = parent_of(cid)
        pk, _ = parse_card_id(pid, config)
        groups.setdefault((pk, pid), []).append((_sort_key(cid), card))
    for (pk, pid), group in groups.items():
        loaded = [c for _, c in sorted(group, key=lambda x: (x[0], x[1]["card_id"]))]
        _, md = render_group_md(pid, loaded)
        parts_in.setdefault(pk, {})[pid] = md
    for sec in doc.sections:
        if not (sec.html_content or "").strip():
            continue
        sid = sec.section_id or sec.title
        pk, _ = parse_card_id(parent_of(sid), config)
        bucket = parts_in.setdefault(pk, {})
        if sid in bucket:  # 같은 id의 카드가 있으면 개요를 그 장 앞에 — 어느 쪽도 버리지 않는다
            bucket[sid] = _section_md(sid, sec.title, sec.html_content) + "\n" + bucket[sid]
        else:
            bucket[sid] = _section_md(sid, sec.title, sec.html_content)
    title, front, roman, proj_entries = _project_meta(project)
    entries = [("document.json", json.dumps(doc.to_dict(), ensure_ascii=False, sort_keys=True)
                .encode("utf-8"))]
    carried = {cid: {k: rc[k] for k in CARRIED_RAW_FIELDS if rc.get(k)}
               for cid, rc in _raw_cards(raw).items()}
    carried = {cid: v for cid, v in carried.items() if v}
    if carried:  # 모델 밖에서 싣는 칸(결론·핵심요약)도 원천 — 바뀌면 해시가 바뀐다(리뷰 Minor 1)
        entries.append(("document.carried.json", json.dumps(carried, ensure_ascii=False, sort_keys=True)
                        .encode("utf-8")))
    entries += _common_inputs(routing_config, refs) + proj_entries
    return _assemble(parts_in, config, title=title or doc.title, front_matter=front,
                     source_hash=_source_hash(entries), forced_roman=roman,
                     default_bases=[Path(b) for b in (base_dirs or [])])


def build_ir_from_document(doc: Document, out_dir: Path, *, routing_config=None,
                           refs: Path | None = None, project: ProjectConfig | None = None,
                           base_dirs: list[Path] | None = None, raw: dict | None = None) -> IRBook:
    """Document → IR. `<out_dir>/render/ir/`에 쓰고 IRBook을 돌려준다.

    base_dirs: 블록·카드 그림 상대 경로를 찾을 폴더(입력 폴더·`cards/` 등) — 찾은 그림은 IR `figs/`로.
    raw: 원고 JSON(결론·핵심요약 칸을 싣는다)."""
    book = assemble_ir_from_document(doc, routing_config=routing_config, refs=refs,
                                     project=project, base_dirs=base_dirs, raw=raw)
    book.write(out_dir)
    return book
