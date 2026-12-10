"""입력 어댑터 — 카드·렌더 트리·참고문헌을 DocModel로 (v1.11).

경로는 설정(paths)에서 온다. 시리즈 규칙: `_`로 시작하는 폴더의 카드는 빼고,
렌더 트리에서 이름에 「참고문헌」이 든 md는 reference_md로 따로, `_`로 시작하는 파일은 뺀다.
참고문헌 md가 없으면 `render/*_full.md`의 「# 참고문헌」 절을 쓴다. draft는 따로 읽는다.
self-model 카드(`cards/*_card.json`)가 없으면 standard 모드 산출물(document_draft.json 등)의
tech/project/product 카드를 읽는다(v1.11-c).
"""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

from techdoc_core.qc.adapters_plan import load_plan
from techdoc_core.qc.config import ProjectConfig, layer_dirs
from techdoc_core.qc.model import DocModel, TreeFile

CARD_JSON_ERROR = "카드 JSON을 읽지 못함"  # VC-A가 load_errors에서 이 문구로 카드 읽기 실패를 센다


def _load_cards(cards_dir: Path, errors: list[str]) -> dict[str, dict]:
    cards: dict[str, dict] = {}
    if not cards_dir.is_dir():
        return cards
    for p in sorted(cards_dir.rglob("*_card.json")):
        rel_parts = p.relative_to(cards_dir).parts[:-1]
        if any(part.startswith("_") for part in rel_parts):
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            errors.append(f"{p.name}: {CARD_JSON_ERROR} — {e}")
            continue
        if isinstance(data, dict):
            cards[p.stem.removesuffix("_card")] = data
    return cards


# ── standard 모드 (v1.11-c) ──
# 플러그인 기본 산출물: writer_state.json + document_draft.json(또는 document_final.json,
# sections/section_*.json). 카드는 tech/project/product 목록, 본문은 blocks dict(7/7/6).
_STD_CARD_LISTS = (("tech_cards", "tech"), ("project_cards", "project"),
                   ("product_cards", "product"),
                   # 별첨(심층분석) — 렌더에 실리는 글이라 카드와 같이 읽는다. id는 "A.1" 꼴
                   ("tech_appendices", "tech_appendix"), ("project_appendices", "project_appendix"))
# blocks dict가 없고 블록이 카드 최상위에 펼쳐진 꼴(옛 산출물)에서 모을 키 — models.py의 7/7/6
_STD_BLOCK_KEYS = {
    "tech": ("overview", "principle", "components", "performance", "pros_cons",
             "differentiation", "references"),
    "project": ("background", "organization", "methodology", "results", "implications",
                "followup", "references"),
    "product": ("background", "features", "specifications", "deployment", "market",
                "references"),
    # 별첨 10·11블록 — models.TechAppendix·ProjectAppendix 필드
    "tech_appendix": ("overview", "theory", "algorithms", "architecture", "benchmark",
                      "implementations", "timeline", "limitations", "future", "references"),
    "project_appendix": ("chronicle", "structure", "phases", "experiment", "datasets",
                         "results_deep", "followup", "comparison", "industry", "researchers",
                         "references"),
}
# 작성기가 선언한 인용 대상 목록 — 본문 인용이 아니므로 V8의 「쓰인 REF」에 넣지 않는다
_STD_DROP = ("ref_ids",)


def _std_card(raw: dict, kind: str) -> dict:
    card = {k: v for k, v in raw.items() if k not in _STD_DROP}
    blocks = card.get("blocks")
    if isinstance(blocks, str):  # 통짜 본문 — 블록 하나로 읽는다
        card["blocks"] = {"body": blocks}
    elif not isinstance(blocks, (dict, list)):  # 블록이 카드 최상위에 펼쳐진 옛 꼴
        keys = _STD_BLOCK_KEYS.get(kind, ())
        card["blocks"] = {k: card.pop(k) for k in keys if k in card}
    return card


def _std_doc_cards(doc: dict, cards: dict[str, dict], label: str, errors: list[str]) -> None:
    """Document dict(또는 섹션 파일) 하나에서 카드·절 글을 cards에 더한다."""
    for sec in doc.get("sections") or []:
        # 절 개요·종합분석(html_content)도 렌더에 실리는 글 — 카드 수준 필드(section_overview)로
        if not isinstance(sec, dict) or not str(sec.get("html_content", "")).strip():
            continue
        sid = str(sec.get("section_id") or sec.get("id") or f"section-{len(cards) + 1}")
        cards.setdefault(sid, {"title": sec.get("title", ""),
                               "section_overview": sec["html_content"]})
    for list_key, kind in _STD_CARD_LISTS:
        for i, raw in enumerate(doc.get(list_key) or [], 1):
            if not isinstance(raw, dict):
                errors.append(f"{label}: {list_key}[{i}]가 카드(dict)가 아님 — 건너뜀")
                continue
            cid = str(raw.get("id") or "")
            if not cid:
                cid = f"{kind}-{i}"
                errors.append(f"{label}: {list_key}[{i}]에 id가 없음 — 위치 기반 id {cid}로 읽음")
            if cid in cards:  # 다른 종류 카드와 번호가 겹치면 종류를 붙여 둘 다 남긴다
                cid = f"{cid}~{kind}"
            cards[cid] = _std_card(raw, kind)


def _read_json(p: Path, errors: list[str]) -> dict | None:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        errors.append(f"{p.name}: JSON을 읽지 못함 — {e}")
        return None
    return data if isinstance(data, dict) else None


def _std_sources(out_dir: Path) -> list[Path]:
    """draft·final 후보 — final 먼저, draft 다음(수정 시각은 선택에 쓰지 않는다).

    시각은 git·복사·zip에서 달라져 판정이 비결정이 된다. check_quality·export_notion과 같은
    규칙: final이 있고 읽히며 카드가 있으면 final, 아니면 draft.
    """
    return [out_dir / n for n in ("document_final.json", "document_draft.json")
            if (out_dir / n).is_file()]


def _load_standard_cards(out_dir: Path, errors: list[str]) -> tuple[dict[str, dict], dict | None]:
    """document_draft.json·document_final.json(final 우선) → sections/section_*.json 중 카드가 나오는 첫 것.

    파일이 깨졌거나 UTF-8이 아니면 그 파일만 건너뛰고 errors에 남긴다. 카드가 0장인 문서는
    다음 후보로 넘어가고, 후보가 모두 비면 읽힌 첫 문서를 그대로 돌려준다.
    둘째 값은 읽은 Document 원본(섹션 파일이면 목록을 이어 붙인 것) — PLG-CQ 게이트가 쓴다.
    """
    first_empty: dict | None = None
    # 둘 다 읽어 깨진 파일은 쓰이지 않더라도 보고한다
    sources = _std_sources(out_dir)
    docs = [(p, _read_json(p, errors)) for p in sources]
    for p, doc in docs:
        if doc is None:
            continue
        cards: dict[str, dict] = {}
        _std_doc_cards(doc, cards, p.name, errors)
        if cards:
            if p.name == "document_final.json" and len(sources) == 2 and (
                    sources[1].stat().st_mtime > p.stat().st_mtime):
                errors.append("document_draft.json이 document_final.json보다 최신 — "
                              "재승격 필요(선택에는 쓰지 않고 final을 읽음)")
            return cards, doc
        first_empty = first_empty or doc
    cards = {}
    merged: dict | None = None
    for p in sorted((out_dir / "sections").glob("section_*.json")):
        doc = _read_json(p, errors)
        if doc is not None:
            _std_doc_cards(doc, cards, f"sections/{p.name}", errors)
            merged = merged or {"title": doc.get("title", "")}
            for key in ("sections", "tech_cards", "project_cards", "product_cards",
                        "tech_appendices", "project_appendices"):
                if isinstance(doc.get(key), list):
                    merged.setdefault(key, []).extend(doc[key])
    if not cards and first_empty is not None:
        return cards, first_empty
    return cards, merged


def _standard_inputs(out_dir: Path, ref_path: Path, doc: dict) -> dict:
    """standard 모드 원본 묶음 — 문서·참고문헌 목록 원본·용어집(check_quality가 읽던 것과 같은 파일)."""
    from techdoc_core.qc.legacy.doc_metrics import load_glossary

    reflist = None
    if ref_path.is_file():
        with contextlib.suppress(json.JSONDecodeError, UnicodeDecodeError):
            data = json.loads(ref_path.read_text(encoding="utf-8"))
            reflist = data if isinstance(data, dict) else None
    return {"doc": doc, "reference_list": reflist, "glossary": load_glossary(out_dir)}


def _read_md(p: Path, label: str, errors: list[str]) -> str | None:
    """UTF-8이 아닌 md는 건너뛰고 보고한다(실행 전체가 죽지 않게)."""
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        errors.append(f"{label}: UTF-8이 아니라 건너뜀 — {e.reason}")
        return None


def _load_tree(tree_dir: Path, errors: list[str]) -> tuple[list[TreeFile], list[TreeFile]]:
    tree: list[TreeFile] = []
    refs: list[TreeFile] = []
    if not tree_dir.is_dir():
        return tree, refs
    for p in sorted(tree_dir.rglob("*.md")):
        rel = p.relative_to(tree_dir).as_posix()
        name = p.name
        if name.startswith("_"):
            continue
        text = _read_md(p, rel, errors)
        if text is None:
            continue
        tf = TreeFile(rel=rel, text=text)
        (refs if "참고문헌" in name else tree).append(tf)
    if not refs:
        for full in sorted(tree_dir.parent.glob("*_full.md")):
            text = _read_md(full, full.name, errors) or ""
            k = text.find("\n# 참고문헌")
            if k >= 0:
                refs.append(TreeFile(rel=f"{full.name} 참고문헌", text=text[k:]))
    return tree, refs


_DRAFT_SKIP = ("_superseded", "_merged", "_archive")


def _load_draft(draft_dir: Path, errors: list[str]) -> list[TreeFile]:
    if not draft_dir.is_dir():
        return []
    out: list[TreeFile] = []
    for p in sorted(draft_dir.glob("*.md")):
        if p.name.startswith(_DRAFT_SKIP):
            continue
        text = _read_md(p, f"draft/{p.name}", errors)
        if text is not None:
            out.append(TreeFile(rel=p.name, text=text))
    return out


def _load_references(path: Path, errors: list[str]) -> list[dict]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"{path.name}: 참고문헌 목록을 읽지 못함 — {e}")
        return []
    refs = data.get("refs") if isinstance(data, dict) else None
    return [r for r in refs or [] if isinstance(r, dict)]


def _load_outline(path: Path, errors: list[str]) -> dict:
    """final_outline.json — 원본처럼 읽지 못하면 빈 것으로(별첨 선언이 없을 뿐)."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        errors.append(f"{path.name}: 문서 구조 선언을 읽지 못함 — {e}")
        return {}
    return data if isinstance(data, dict) else {}


def _load_license(path: Path, errors: list[str]) -> str | None:
    """이미지 라이선스 대장(V7) — 없으면 None(이미지가 있으면 V7이 전부 잡는다, 원본과 같음)."""
    if not path.is_file():
        return None
    return _read_md(path, path.name, errors)


def find_webbook(cfg: ProjectConfig) -> tuple[Path | None, bool]:
    """V91이 볼 웹북 폴더 — `paths.webbook` 지정이 있으면 그것, 없으면 output/webbook, 그다음 output
    (표지 index.html이 있는 곳). 렌더 직후 스캔과 같은 폴더를 본다. (폴더, 링크로 닿는 쪽만 읽을지) —
    `render --webbook` 기본 출력은 `output/` 바로 아래라 단일파일 보고서·wiki 등과 섞이므로 닿는 쪽만."""
    if cfg.paths.webbook is not None:
        return cfg.paths.webbook, False
    out = cfg.paths.cards.parent
    if (out / "webbook" / "index.html").is_file():
        return out / "webbook", False
    if (out / "index.html").is_file():
        return out, True
    return None, False


def find_cover_spec(cfg: ProjectConfig) -> Path | None:
    """표지 설계 파일 — `extra.terms.cover`(프로젝트 루트 기준) 지정이 있으면 그것, 없으면 문서 폴더의
    `cover.json`(`/techdoc-render --webbook`이 Claude에게 쓰게 하는 자리)."""
    given = ((cfg.extra or {}).get("terms") or {}).get("cover")
    if given:
        p = Path(given)
        return p if p.is_absolute() else cfg.root / p
    p = cfg.paths.cards.parent / "cover.json"
    return p if p.is_file() else None


def find_deck(cfg: ProjectConfig) -> tuple[Path | None, Path | None]:
    """덱 폴더와 덱 설정 — `extra.deck.dir`·`extra.deck.config`(프로젝트 루트 기준) 지정이 있으면 그것,
    없으면 `<out>/render/deck`(덱 IR `deck.json`이 있을 때만). (덱 폴더, deck.yaml 또는 None)."""
    from techdoc_core.plan.trace import DECK_IR

    given = (cfg.extra or {}).get("deck") or {}

    def opt(key: str) -> Path | None:
        v = given.get(key)
        if not v:
            return None
        p = Path(v)
        return p if p.is_absolute() else cfg.root / p

    deck_dir, config = opt("dir"), opt("config")
    if deck_dir is None:
        default = cfg.paths.cards.parent / DECK_IR
        if default.is_file():
            deck_dir = default.parent
        elif config is not None:
            deck_dir = config.parent
    return deck_dir, config


def _load_output(cfg: ProjectConfig, errors: list[str] | None = None):
    """웹북 쪽·표지 설계 글·추가 출력 글·덱 중 하나라도 있으면 출력 모델, 없으면 None(V91 대상 0)."""
    import dataclasses

    from techdoc_core.qc.adapters_output import (
        build_deck_model,
        build_output_model,
        glob_extra_texts,
    )

    webbook, reachable = find_webbook(cfg)
    extras = glob_extra_texts(cfg.root, ((cfg.extra or {}).get("terms") or {}).get("extra_texts"))
    model = build_output_model(webbook, reachable, cover=find_cover_spec(cfg), extra_texts=extras,
                               errors=errors)
    deck_dir, deck_cfg = find_deck(cfg)
    if deck_dir is not None or deck_cfg is not None:
        deck = build_deck_model(deck_dir, out_dir=cfg.paths.cards.parent, config=deck_cfg,
                                errors=errors).deck
        if deck is not None:
            model = dataclasses.replace(model, deck=deck)
    return model if (model.pages or model.cover_texts or model.extra_texts or model.deck) else None


def _load_terms(cfg: ProjectConfig, plan=None):
    """(용어 대장 또는 None, 문체 규칙 목록, 오류, 알림) — 대장이 비면 None(V93·V109 대상 없음).

    기획서가 있으면 8절 용어표(용어·뜻·버릴 동의어)를 층 대장(terms.yaml)에 더한다 — 같은 핵심어는 기획서 행이
    이긴다(검증 V-76). 그 아래에 독자 용어 목록(`edit/reader_terms.json`, v1.14)을 겹친다 — 알림은 오류와 따로
    돌려준다(오류는 V93·V109를 끈다). V93·V109가 이 한 대장을 읽는다."""
    from techdoc_core.terms import TermsError, load_style, load_terms, plan_term_book

    errors: list[str] = []
    book = None
    rules = None
    try:
        book = load_terms(cfg)
    except TermsError as e:
        errors.append(f"용어 대장을 읽지 못함 — {e}")
    plan_terms = getattr(getattr(plan, "style", None), "terms", None) or []
    if plan_terms and not errors:
        from techdoc_core.qc.adapters_plan import PLAN_DIR, PLAN_FILE

        try:
            book = plan_term_book(plan_terms, book, cfg.paths.cards.parent / PLAN_DIR / PLAN_FILE)
        except TermsError as e:
            errors.append(f"용어 대장을 읽지 못함 — 기획서 8절 용어표: {e}")
    notes: list[str] = []
    if not errors:
        from techdoc_core.edit.reader_terms import load_reader_terms, merge_reader_terms

        rows, notes = load_reader_terms(cfg.paths.cards.parent)
        book, merge_notes = merge_reader_terms(book, rows)
        notes += merge_notes
    if book is not None and not book.terms and not book.units:
        book = None
    try:
        rules = load_style(cfg)
    except TermsError as e:
        errors.append(f"문체 금지 목록을 읽지 못함 — {e}")
    return book, rules, errors, notes


def build_model(root: Path, cfg: ProjectConfig) -> DocModel:
    errors: list[str] = []
    tree, ref_md = _load_tree(cfg.paths.render_tree, errors)
    cards = _load_cards(cfg.paths.cards, errors)
    standard = None
    if not cards:  # self-model 카드가 없으면 standard 모드 산출물(카드 폴더의 부모)에서
        out_dir = cfg.paths.cards.parent
        cards, raw_doc = _load_standard_cards(out_dir, errors)
        if raw_doc is not None:
            standard = _standard_inputs(out_dir, cfg.paths.references, raw_doc)
    plan, plan_error = load_plan(cfg.paths.cards.parent)
    termbook, style_rules, terms_errors, terms_notes = _load_terms(cfg, plan)   # 기획서 8절 용어표도(검증 V-76)
    trace = None
    if plan is not None:  # 사후 대조(V104) — 기획서 없는 기존 원고(legacy)는 대상 없음
        from techdoc_core.plan.trace import load_trace_inputs

        trace = load_trace_inputs(cfg.paths.cards.parent)
    from techdoc_core.qc.gates.edit import load_edit_inputs
    from techdoc_core.qc.gates.evidence import load_keyref_views, views_from_references
    from techdoc_core.rules.compile import load_brief_inputs

    references = _load_references(cfg.paths.references, errors)
    keyrefs = None
    for d in dict.fromkeys((cfg.paths.references.parent, cfg.paths.cards.parent)):
        keyrefs = load_keyref_views(d / "KeyRef")
        if keyrefs:
            break
    if keyrefs is None:  # KeyRef 폴더가 없으면 참고문헌 목록의 발췌(build_reflist가 채운 전문)로
        keyrefs = views_from_references(references)
    return DocModel(
        root=Path(root),
        kind=cfg.kind,
        cards=cards,
        tree=tree,
        draft=_load_draft(cfg.paths.draft, errors),
        references=references,
        reference_md=ref_md,
        outline=_load_outline(cfg.paths.outline, errors),
        numbering=dict(cfg.numbering),
        exempt=dict(cfg.exempt),
        image_license=_load_license(cfg.paths.image_license, errors),
        extra=dict(cfg.extra),
        load_errors=errors,
        layers=layer_dirs(cfg),
        standard=standard,
        output=_load_output(cfg, errors),
        termbook=termbook,
        style_rules=style_rules,
        terms_errors=terms_errors,
        terms_notes=terms_notes,
        render_fields=tuple(cfg.render_fields),
        plan=plan,
        plan_error=plan_error,
        plan_trace=trace,
        briefs=load_brief_inputs(cfg.paths.cards.parent),
        edit=load_edit_inputs(cfg.paths.cards.parent, cards, cfg.paths.cards),
        keyrefs=keyrefs,
    )
