"""config 기반 markdown 트리 디렉토리 빌더 (F15 + F17).

카드 JSON 디렉토리를 `routing_config`(F21)로 Part/시리즈로 분류해 디렉토리 트리 +
계층 INDEX 파일을 생성한다. 단일 컨텐츠 시리즈 폴더의 INDEX는 생략한다(F17).

자식 프로젝트 `render_md.py`의 `write_tree`(~490줄)를 schema-agnostic·config-driven
으로 일반화한 것이다. 도메인 명칭(카테고리·시리즈 라벨)은 routing_config의 선택적
필드에서 받고, 없으면 card_id 기반 generic 이름으로 폴백한다.

재사용:
  - routing_config.parse_card_id (F21) — part 버킷팅
  - renderers.paragraph.format_paragraphs (F10) — 본문 단락
  - renderers.section_heading.section_key_to_heading (F12) — 섹션 헤딩

LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.formal_blocks import render_formal_blocks
from techdoc_core.ordering import natural_key
from techdoc_core.renderers.cite import cited_ids as cite_cited_ids
from techdoc_core.renderers.cite import expand_item as cite_expand_item
from techdoc_core.renderers.cite import item_pattern as cite_item_pattern
from techdoc_core.renderers.cite import strip_code as cite_strip_code
from techdoc_core.renderers.paragraph import format_paragraphs
from techdoc_core.renderers.section_heading import section_key_to_heading
from techdoc_core.routing_config import (
    DEFAULT_ROUTING,
    _sort_key,
    chapter_label,
    parse_card_id,
    roman_chapter,
)
from techdoc_core.text.fence import fence_for, fence_open, is_fence_close

# split marker(L1/L2/L3·XL1~XL5) 정리 — parent_id 도출용.
_SPLIT_MARKER_RE = re.compile(r"\.(?:L|XL)\d+$")
# 분할 미주(— 분할 1/2 · (분할 2/2) · — §N ... · (L1) 등) 정리 — 부모 제목용.
_PARENT_TITLE_CLEANERS = (
    re.compile(r"\s*[—–-]\s*분할\s*\d+/\d+\s*$"),  # noqa: RUF001
    re.compile(r"\s*\(\s*분할\s*\d+/\d+\s*\)\s*$"),
    re.compile(r"\s*[—–-]\s*§\d+\s.*$"),  # noqa: RUF001
    re.compile(r"\s*[—–-]\s*[§]?\d+(?:[~∼]\s*[§]?\d+)?\s*$"),  # noqa: RUF001
    re.compile(r"\s*\(\s*[§]?\d+(?:[~∼]\s*[§]?\d+)?\s*\)\s*$"),  # noqa: RUF001
    re.compile(r"\s*\(\s*L\d+(?:,\s*\d+\s*p)?\s*\)\s*$"),
    re.compile(r"\s*\(\s*XL\d+(?:,\s*\d+\s*p)?\s*\)\s*$"),
    re.compile(r"\s*[—–-]\s*L\d+\s*$"),  # noqa: RUF001
    re.compile(r"\s*[—–-]\s*XL\d+\s*$"),  # noqa: RUF001
)
_FORBIDDEN_CHARS_RE = re.compile(r'[<>:"/\\|?*]')
# 렌더러가 실제로 독자 글에 싣는 카드 칸(F117) — 제목·본문(sections/blocks)·시각 필드·정형 블록·참고문헌·
# 핵심요약 상자·결론. qc가 같은 상수로 「독자가 보는 칸인가」를 가른다(V21·V87 — 실리지 않는 칸의 지적은
# 기록만). 렌더러가 칸을 더 싣게 되면 여기에 더한다. 프로젝트 렌더러가 더 싣는 칸은 설정 `render.fields`.
RENDERED_CARD_FIELDS: tuple[str, ...] = (
    "title", "name", "sections", "blocks", "figures", "diagrams", "formal_blocks",
    "references_used", "refs_used",
    # 카드 맨 위 핵심요약 상자(`quick_summary_box`) — 한 줄 정리·목표·핵심 질문·요약·요점(검증 V-08:
    # 옛 원고의 한 줄 정리·요점도 독자 내용이라 싣는다 — 문서 규약이 폐지한 칸이면 qc V21이 따로 지적)
    "quick_summary.one_sentence", "quick_summary.goal", "quick_summary.questions",
    "quick_summary.summary", "quick_summary.key_points",
    # 카드 끝 「결론」 절(검증 V-04 — 문자열은 문단, 목록은 항목)
    "conclusion",
    # 카드 맨 앞 「개요 정보」 절 — 프로젝트·제품·별첨 메타(기관·책임자·기간·예산·자금원·모델·제조사,
    # 검증 V-62 fix round 1 C1). 옛 standard 경로(`document_ir._meta_section`)와 같은 라벨
    "meta",
)
# 카드 `meta` 키 → 독자 라벨(옛 standard 경로 `document_ir`와 같은 말). 모르는 키는 독자 글에
# 싣지 않고(작성용 키가 새지 않게) 렌더 보고가 「실리지 않은 meta 키」로 알린다(card_field_report)
CARD_META_LABELS: dict[str, str] = {
    "institution": "수행 기관", "pi": "연구 책임자", "period": "기간", "budget": "예산",
    "sponsor": "자금원", "model": "모델", "maker": "제조사", "country": "국가",
    "source_card_id": "본문 카드",
}
CARD_META_TITLE = "개요 정보"

# 렌더하지 않는 칸 — 명시 목록(검증 V-04). 둘 밖의 칸에 글이 있으면 렌더 보고가 「실리지 않은 칸」으로 센다.
# ① 식별·제어·점검 칸: 독자 글이 아니다(세지 않음).
CARD_META_FIELDS: tuple[str, ...] = (
    "schema_version", "card_id", "id", "parent_id", "section_id", "split_id", "split_of",
    "size_grade", "target_pages", "target_word_count_range", "style", "importance", "status",
    "card_type", "type", "kind", "domain", "self_check", "citations", "deep_dive", "attempts",
    "chars", "updated_at", "created_at",
    # 플러그인 자체 모델(models.py)의 식별·연결 칸
    "ref_ids", "name_en", "source_card_id",
)
# ② 작성 메모 칸: 글이지만 작성기·검토기를 위한 메모라 렌더하지 않는다(결정 — 보고에 「뺀 작성 메모」로 센다).
# 이 렌더러는 설정 `render.fields`를 읽지 않는다 — 그 설정은 메모 칸을 싣는 시리즈 자체 렌더러를 쓸 때만
# 적는다(적으면 qc가 그 칸을 독자 칸으로 판정한다).
CARD_NOTE_FIELDS: tuple[str, ...] = (
    "scope_note", "split_summary", "split_scope", "split_continuation_note", "analysis_tags",
    "key_entities", "writer_note", "review_note", "revision_instruction",
)

QUICK_SUMMARY_TITLE = "핵심요약"
CONCLUSION_TITLE = "결론"
# 렌더러가 카드 칸에서 만드는 구조 표제 — 저자가 되풀이한 틀이 아니어서 qc V88(같은 틀 되풀이)이 늘 허용한다
RENDERER_HEADINGS: tuple[str, ...] = (CONCLUSION_TITLE,)


def _box_lines(text: str) -> list[str]:
    return [("    " + ln) if ln.strip() else "" for ln in str(text).strip().split("\n")]


def quick_summary_box(card: dict) -> str:
    """카드 `quick_summary` → 카드 맨 위 상자 md(`!!! 핵심 "핵심요약"`). 없거나 비면 빈 문자열.

    옛 꼴 `{"summary": …}`(또는 문자열)은 요약 글, 목표 꼴 `{"goal", "questions"}`는 「이 절의 목표」와
    핵심 질문 목록. 옛 원고의 한 줄 정리 `one_sentence`는 상자 첫 줄, 요점 `key_points`는 요약 뒤 목록
    (검증 V-08). 트리·IR·웹북·PDF·DOCX가 모두 이 md를 거친다(한 곳). 자르지 않는다."""
    q = card.get("quick_summary")
    lines: list[str] = []
    if isinstance(q, str):
        lines = _box_lines(q) if q.strip() else []
    elif isinstance(q, dict):
        one = str(q.get("one_sentence") or "").strip()
        goal = str(q.get("goal") or "").strip()
        qs = _str_items(q.get("questions"))
        summ = str(q.get("summary") or "").strip()
        points = _str_items(q.get("key_points"))
        if one:
            lines += _box_lines(one)
        if goal:
            lines += ([""] if lines else []) + _box_lines(f"**이 절의 목표** {goal}")
        if qs:
            lines += ([""] if lines else []) + ["    **핵심 질문**", ""]
            lines += _list_lines(qs, "    ")
        if summ:
            lines += ([""] if lines else []) + _box_lines(summ)
        if points:
            lines += ([""] if lines else []) + ["    **요점**", ""]
            lines += _list_lines(points, "    ")
    if not lines:
        return ""
    return "\n".join([f'!!! 핵심 "{QUICK_SUMMARY_TITLE}"', *lines]) + "\n"


def _item_text(x) -> str:
    """목록 항목 하나 → 글. 사전은 `text`·`body`·`summary` 칸, 그 밖 꼴은 JSON 글(버리지 않음)."""
    if isinstance(x, dict):
        for k in ("text", "body", "summary"):
            if isinstance(x.get(k), str) and x[k].strip():
                return x[k].strip()
        return json.dumps(x, ensure_ascii=False, sort_keys=True)
    return str(x).strip()


def _str_items(value) -> list[str]:
    """목록 칸 → 빈 항목을 뺀 글 목록(문자열 하나면 한 항목). 항목 안 줄바꿈은 그대로 둔다."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [t for t in (_item_text(x) for x in value) if t]


def _list_lines(items: list[str], indent: str = "") -> list[str]:
    """항목 → md 목록 줄. 여러 줄 항목은 이어지는 줄을 항목 안으로 들여 쓴다(꼴 보존, Minor 4)."""
    out: list[str] = []
    for item in items:
        first, *rest = item.split("\n")
        out.append(f"{indent}- {first.strip()}")
        out += [f"{indent}  {ln.rstrip()}" if ln.strip() else "" for ln in rest]
    return out


def conclusion_md(card: dict) -> str:
    """카드 `conclusion` → 「결론」 절 본문 md(검증 V-04). 목록은 항목, 문자열은 문단. 없거나 비면 빈 글."""
    conc = card.get("conclusion")
    if isinstance(conc, list):
        return "\n".join(_list_lines(_str_items(conc)))
    if isinstance(conc, str) and conc.strip():
        return format_paragraphs(conc.strip())
    return ""


def _present(v) -> bool:
    """글이 있는 칸인가 — 문자열·목록·사전만(숫자·참거짓은 독자 글이 아니라 세지 않음, Minor 3)."""
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, dict)):
        return bool(v)
    return False


def card_field_report(cards) -> dict[str, dict[str, int]]:
    """렌더가 싣지 않는 칸 집계(검증 V-04 — 조용한 누락 금지).

    `notes`: 작성 메모 칸(`CARD_NOTE_FIELDS`)에 글이 있는 카드 수. `unknown`: 실리는 칸·메타 칸·메모 칸
    어디에도 없는 칸(최상위, `quick_summary.*` 하위, `blocks` 메타 키)에 글이 있는 카드 수.
    """
    rendered = set(RENDERED_CARD_FIELDS)
    known = rendered | set(CARD_META_FIELDS) | set(CARD_NOTE_FIELDS) | {"quick_summary"}
    notes: dict[str, int] = {}
    unknown: dict[str, int] = {}
    meta_unknown: dict[str, int] = {}
    first_meta: dict[str, dict] = {}  # 분할 묶음(parent_id)별 meta가 있는 첫 조각의 meta
    meta_split: dict[str, int] = {}
    for src in cards:
        card = load_card(src)
        meta = card.get("meta")
        if isinstance(meta, dict) and meta:
            for k, v in meta.items():  # 「개요 정보」에 싣지 않는 키(검증 V-62 fix round 2 N2)
                if str(k) not in CARD_META_LABELS and _present(v):
                    meta_unknown[f"meta.{k}"] = meta_unknown.get(f"meta.{k}", 0) + 1
            parent = str(card.get("parent_id") or "").strip()
            if parent:  # 분할 조각 — 「개요 정보」는 첫 조각 것만 실린다(N3)
                if parent not in first_meta:
                    first_meta[parent] = meta
                elif meta != first_meta[parent]:
                    meta_split[parent] = meta_split.get(parent, 0) + 1
        for key, val in card.items():
            if not _present(val):
                continue
            if key in CARD_NOTE_FIELDS:
                notes[key] = notes.get(key, 0) + 1
            elif key not in known:
                unknown[key] = unknown.get(key, 0) + 1
        q = card.get("quick_summary")
        if isinstance(q, dict):
            for k, v in q.items():
                name = f"quick_summary.{k}"
                if _present(v) and name not in rendered:
                    unknown[name] = unknown.get(name, 0) + 1
        blocks = card.get("blocks")
        if not (isinstance(card.get("sections"), dict) and card["sections"]) and isinstance(blocks, dict):
            for k, v in blocks.items():
                if k in _BLOCKS_META_KEYS and _present(v):
                    name = f"blocks.{k}"
                    notes[name] = notes.get(name, 0) + 1
    return {"notes": dict(sorted(notes.items())), "unknown": dict(sorted(unknown.items())),
            "meta_unknown": dict(sorted(meta_unknown.items())),
            "meta_split": dict(sorted(meta_split.items()))}


def card_field_report_lines(report: dict[str, dict[str, int]]) -> list[str]:
    """`card_field_report` → 보고 줄. 메모 칸은 「알림」, 모르는 칸은 「경고」(stderr 몫)."""
    out: list[str] = []
    if report.get("notes"):
        out.append("알림: 렌더에서 뺀 작성 메모 칸(목록 고정 — markdown_tree.CARD_NOTE_FIELDS): "
                   + " · ".join(f"{k} {n}장" for k, n in report["notes"].items()))
    if report.get("unknown"):
        out.append(f"경고: 렌더에 실리지 않은 칸 {len(report['unknown'])}종 — "
                   + " · ".join(f"{k} {n}장" for k, n in report["unknown"].items())
                   + " (독자 글이면 실리는 칸으로 옮기거나 렌더러에 칸을 더할 것)")
    if report.get("meta_unknown"):
        out.append(f"알림: 렌더에 실리지 않은 meta 키 {len(report['meta_unknown'])}개 — "
                   + " · ".join(f"{k} {n}장" for k, n in report["meta_unknown"].items())
                   + " (「개요 정보」는 markdown_tree.CARD_META_LABELS 키만 싣는다 — 독자 글이면 본문 절로)")
    if report.get("meta_split"):
        out.append("알림: 분할 카드 뒤 조각의 meta가 첫 조각과 다름 — 「개요 정보」는 첫 조각 것만 실림: "
                   + " · ".join(f"{k} {n}장" for k, n in report["meta_split"].items()))
    return out

_BLOCKS_META_KEYS = {
    "document_guide", "doc_guide", "guide", "document_anchor",
    "meta", "meta_info", "header", "preface", "overview_anchor",
}


# ── card_id·parent 헬퍼 ──────────────────────────────────────────
def card_id_of(source: Path | dict | str) -> str:
    """파일 경로·카드 dict·문자열에서 card_id 추출.

    파일명 `<card_id>_card.json` 또는 dict의 `card_id`/`id` 키를 사용한다.
    """
    if isinstance(source, Path):
        name = source.name
        if name.endswith("_card.json"):
            return name[: -len("_card.json")]
        return source.stem
    if isinstance(source, dict):
        return (source.get("card_id") or source.get("id") or "").strip()
    return str(source).strip()


def parent_of(card_id: str) -> str:
    """card_id → 부모 카드 ID (split marker 제거).

    예: '1.4.L2' → '1.4', '11.1.XL3' → '11.1', 'A-14.1.L1' → 'A-14.1',
        '1.1' → '1.1' (split 없음).
    """
    return _SPLIT_MARKER_RE.sub("", (card_id or "").strip())


def safe_dirname(name: str) -> str:
    """OS 안전 디렉토리/파일 이름. 한글 그대로 + Windows 금지문자 치환."""
    return _FORBIDDEN_CHARS_RE.sub("_", name or "").strip()


def _clean_parent_title(title: str) -> str:
    """split 카드 title에서 운영 메타 미주 제거 → 부모 제목."""
    if not title:
        return title
    t = title
    for rx in _PARENT_TITLE_CLEANERS:
        t = rx.sub("", t)
    return t.strip()


def bucket_cards(
    files: list[Path], config: dict = DEFAULT_ROUTING
) -> dict[str, list[Path]]:
    """카드 파일을 part_key별로 분류 (parse_card_id 재사용, F21).

    각 버킷 내부는 card_id sort_key로 정렬한다.
    """
    buckets: dict[str, list[tuple[tuple, Path]]] = {}
    for f in files:
        cid = card_id_of(f)
        # parent_of로 라우팅 — split 카드(2.1.L1)도 부모(2.1) 기준으로 Part 분류해야
        # anchored body 패턴(^\d+...$)이 .L1 suffix로 미스매치되어 misc로 빠지지 않는다.
        part_key, sort_key = parse_card_id(parent_of(cid), config)
        buckets.setdefault(part_key, []).append((sort_key, f))
    return {k: [f for _, f in sorted(v)] for k, v in buckets.items()}


def group_by_parent(files: list[Path]) -> dict[str, list[Path]]:
    """parent_id별 그룹 (split 카드 병합). 그룹 내부는 card_id sort_key 정렬.

    삽입 순서는 parent 첫 등장 순서를 보존한다.
    """
    groups: dict[str, list[tuple[tuple, Path]]] = {}
    order: list[str] = []
    for f in files:
        cid = card_id_of(f)
        pid = parent_of(cid)
        if pid not in groups:
            groups[pid] = []
            order.append(pid)
        groups[pid].append((_sort_key(cid), f))
    return {pid: [f for _, f in sorted(groups[pid])] for pid in order}


# ── 카드 로드·본문 추출 ──────────────────────────────────────────
def load_card(source: Path | dict) -> dict:
    """카드 source(파일 경로 또는 이미 로드된 dict) → dict."""
    if isinstance(source, dict):
        return source
    return json.loads(Path(source).read_text(encoding="utf-8"))


def card_sections_or_blocks(card: dict):
    """카드 본문 단위 (key, value) iterable. sections 우선·blocks fallback.

    self-model 0.2.0은 `sections[*]`, 일부 카드는 `blocks` 키를 쓴다.
    blocks의 메타 키(document_guide 등)는 본문에서 제외한다.
    """
    sections = card.get("sections")
    if isinstance(sections, dict) and sections:
        yield from sections.items()
        return
    blocks = card.get("blocks")
    if isinstance(blocks, dict) and blocks:
        for k, v in blocks.items():
            if k in _BLOCKS_META_KEYS:
                continue
            yield k, v
        return


def _extract_section(value) -> tuple[str, str]:
    """sections[key] 값 → (title, body)."""
    if isinstance(value, str):
        return "", value
    if isinstance(value, dict):
        title = value.get("title", "")
        body = value.get("body", "")
        if not body:
            parts = [v for k, v in value.items() if k != "title" and isinstance(v, str)]
            body = "\n\n".join(parts)
        return title, body
    return "", str(value)


def _card_title(card: dict, card_id: str) -> str:
    """카드 표시 제목 — card 'title'/'name' 우선, 없으면 card_id."""
    return (card.get("title") or card.get("name") or card_id or "").strip()


# ── 카드 시각 필드(F22) → md 블록 (F83①) ─────────────────────────
# 캡션 번호 꼴 — v1.11 V89 게이트와 같은 규칙(종류 + 숫자가 든 번호 토큰)
_CAPTION_NUM_RE = re.compile(rf"({CAPTION_KINDS})\s*([\dA-Za-z][0-9A-Za-z.\-]*)")
_SEC_NUM_RE = re.compile(r"^sec(\d+)")


def _caption_number(text) -> tuple[str, str] | None:
    """캡션·id에서 첫 「종류 + 번호」 → (종류, 번호). 번호 끝의 `.`·`-`는 문장부호로 본다."""
    if not isinstance(text, str):
        return None
    for m in _CAPTION_NUM_RE.finditer(text.replace("**", "")):
        num = m.group(2).rstrip(".-")
        if re.search(r"\d", num):
            return m.group(1), num
    return None


def visual_caption(item: dict) -> str:
    """시각 항목 캡션 — `id`에 번호가 있는데 캡션에 없으면 id를 앞에 붙인다(V89와 같은 규칙)."""
    cap = str(item.get("caption") or "").strip()
    ident = str(item.get("id") or "").strip()
    if ident and _caption_number(cap) is None:
        return f"{ident} {cap}".strip()
    return cap


_MD_EMPHASIS_RE = re.compile(r"([\\*_])")
# 원본(그림 경로·mermaid 본문)이 빈 항목의 표식 — 캡션은 지우지 않고 이 줄을 붙인다(내용 보존)
MISSING_SOURCE_NOTE = {"figures": "(그림 원본 없음 — 카드 `path`가 비어 있음)",
                       "diagrams": "(도표 원본 없음 — 카드 `mermaid`가 비어 있음)"}


def _caption_line(cap: str) -> str:
    """`*캡션*` 줄 — 캡션 안의 `\\`·`*`·`_`는 이스케이프해 강조로 읽히지 않게 한다."""
    escaped = _MD_EMPHASIS_RE.sub(r"\\\1", cap)
    return "*" + escaped + "*"


def _visual_block(field: str, item: dict) -> str:
    """시각 항목 → md. 원본이 비면 캡션 줄 + 「원본 없음」 표식(조용히 사라지지 않음)."""
    cap = visual_caption(item)
    source = str(item.get("path" if field == "figures" else "mermaid") or "").strip()
    if not source:
        return "\n\n".join(x for x in (_caption_line(cap) if cap else "",
                                       MISSING_SOURCE_NOTE[field]) if x)
    if field == "figures":
        alt = cap.replace("[", "").replace("]", "")
        block = f"![{alt}]({source})"
    else:
        fence = fence_for(source)  # 본문에 ```가 있으면 더 긴 펜스로
        block = f"{fence}mermaid\n{source}\n{fence}"
    return block + (f"\n\n{_caption_line(cap)}" if cap else "")


def _card_visuals(card: dict) -> list[tuple[tuple[str, str] | None, str]]:
    """카드 `figures`→`diagrams` 순서의 (캡션 번호, md 블록).

    원본이 빈 항목도 캡션이 있으면 남긴다(표식과 함께). 원본·캡션·id가 모두 비면 실을 것이 없다.
    """
    out: list[tuple[tuple[str, str] | None, str]] = []
    for field, need in (("figures", "path"), ("diagrams", "mermaid")):
        items = card.get(field)
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            if not (str(item.get(need) or "").strip() or visual_caption(item)):
                continue
            out.append((_caption_number(visual_caption(item)), _visual_block(field, item)))
    return out


def _paragraphs(text: str) -> list[str]:
    """빈 줄로 나눈 문단 — 코드 펜스 안의 빈 줄에서는 나누지 않는다."""
    paras: list[str] = []
    cur: list[str] = []
    fence = 0  # 열린 펜스의 백틱 수(0 = 펜스 밖)
    for line in text.split("\n"):
        if fence:
            if is_fence_close(line, fence):
                fence = 0
        else:
            opened = fence_open(line)
            if opened:
                fence = opened[0]
        if not line.strip() and not fence:
            if cur:
                paras.append("\n".join(cur))
                cur = []
            continue
        cur.append(line)
    if cur:
        paras.append("\n".join(cur))
    return paras


def _mentions(para: str, number: tuple[str, str]) -> bool:
    if fence_open(para.splitlines()[0]):
        return False
    kind, num = number
    rx = rf"{re.escape(kind)}\s*{re.escape(num)}(?![0-9]|[.\-][0-9A-Za-z])"
    return re.search(rx, para.replace("**", "")) is not None


def _meta_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "·".join(s for s in (_meta_value(x) for x in v) if s)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip()


def card_meta_md(card: dict) -> str:
    """카드 최상위 `meta`(dict) → 「- **라벨**: 값」 목록(검증 V-62 fix round 1 C1). 빈 값은 뺀다.

    옛 standard 경로가 `sections.meta`로 이미 「개요 정보」를 넣은 카드는 겹치지 않게 빈 글을 돌려준다.
    """
    meta = card.get("meta")
    secs = card.get("sections")
    if not isinstance(meta, dict) or not meta or (isinstance(secs, dict) and "meta" in secs):
        return ""
    rows = []
    for k, v in meta.items():  # 알려진 키만 한국어 이름으로 — 모르는 키는 싣지 않고 렌더 보고가 알린다
        label = CARD_META_LABELS.get(str(k))
        val = _meta_value(v)
        if label and val:
            rows.append(f"- **{label}**: {val}")
    return "\n".join(rows)


def _card_body(card: dict) -> tuple[list[tuple[str, str, str]], list[str]]:
    """카드 → ([(키, 절 제목, 본문 md)], 카드 끝 시각 블록).

    도표·그림은 캡션 번호가 처음 나오는 문단 바로 뒤에, 언급이 없으면 카드 끝에 둔다(F83①).
    끼울 것이 없는 절의 본문은 `format_paragraphs` 결과 그대로(바이트 불변).
    카드 최상위 `meta`는 맨 앞 「개요 정보」 절로 싣는다(검증 V-62 fix round 1 C1).
    """
    sections: list[tuple[str, str, str]] = []
    meta_md = card_meta_md(card)
    if meta_md:
        sections.append(("meta", CARD_META_TITLE, meta_md))
    for key, val in card_sections_or_blocks(card):
        sec_title, body = _extract_section(val)
        formatted = format_paragraphs((body or "").strip())
        if formatted.strip():
            sections.append((key, (sec_title or "").strip(), formatted))
    paras = [_paragraphs(text) for _, _, text in sections]
    inserts: dict[tuple[int, int], list[str]] = {}
    tail: list[str] = []
    for number, block in _card_visuals(card):
        spot = None
        if number is not None:
            spot = next(((si, pi) for si, ps in enumerate(paras)
                         for pi, p in enumerate(ps) if _mentions(p, number)), None)
        if spot is None:
            tail.append(block)
        else:
            inserts.setdefault(spot, []).append(block)
    out: list[tuple[str, str, str]] = []
    for si, (key, title, text) in enumerate(sections):
        if any(s == si for s, _ in inserts):
            chunks: list[str] = []
            for pi, p in enumerate(paras[si]):
                chunks.append(p)
                chunks.extend(inserts.get((si, pi), []))
            text = "\n\n".join(chunks)
        out.append((key, title, text))
    return out, tail


# ── 카드 → markdown 렌더링 ──────────────────────────────────────
def render_card_md(card: dict, heading_level: int = 1, card_id: str | None = None) -> str:
    """단일 카드 → markdown. 각 .md는 `# <card_id> — <title>` 으로 시작.

    절 헤딩은 카드 절 `title` 원문, 없으면 section_key_to_heading(F12) 기본 헤딩(F83②).
    body는 format_paragraphs(F10)로 단락 정리하고, 카드 `diagrams`·`figures`(F22)는
    첫 언급 문단 뒤 또는 카드 끝(참고문헌 줄 앞)에 싣는다(F83①).
    """
    cid = (card_id or card_id_of(card) or "?").strip()
    title = _card_title(card, cid)
    h1 = "#" * heading_level
    h2 = "#" * (heading_level + 1)

    out = [f"{h1} {cid} — {title}".rstrip(" —"), ""]
    box = quick_summary_box(card)  # 핵심요약 상자(검증 V-08 — 한 줄 정리·요점 포함)
    if box:
        out += [box.rstrip("\n"), ""]
    sections, tail = _card_body(card)
    for key, sec_title, text in sections:
        out.append(f"{h2} {section_key_to_heading(key, card_title=sec_title)}")
        out.append("")
        out.append(text)
        out.append("")
    for block in tail:
        out.append(block)
        out.append("")
    conc = conclusion_md(card)
    if conc:  # 카드 끝 「결론」 절(검증 V-04) — 참고문헌 줄 앞
        out += [f"{h2} {CONCLUSION_TITLE}", "", conc, ""]

    ref_line = _ref_line(out)
    if ref_line:
        out += [ref_line, ""]
    return "\n".join(out).rstrip() + "\n"


def render_merged_md(parent_id: str, cards: list[dict | Path], heading_level: int = 1) -> str:
    """여러 split 카드(L1·L2·L3 …)를 한 .md로 병합.

    부모 제목은 첫 카드 title을 _clean_parent_title로 정리(분할 미주 제거).
    절 헤딩은 카드 절 `title` 원문 그대로, 제목이 없는 절만 `<원래 번호>. <기본 헤딩>` —
    원래 번호는 절 키(`secN` → N, 없으면 카드 안 순번)이고 분할을 이어 매기지 않는다(F83②).
    각 분할 카드의 도표·그림은 그 카드 몫 안(첫 언급 뒤 또는 그 카드 끝)에 둔다. 참고문헌은 통합한다.
    """
    h1 = "#" * heading_level
    h2 = "#" * (heading_level + 1)

    first = load_card(cards[0])
    parent_title = _clean_parent_title(_card_title(first, parent_id))
    out = [f"{h1} {parent_id} — {parent_title}".rstrip(" —"), ""]

    meta_shown = False
    for c in cards:
        card = load_card(c)
        # 「개요 정보」는 분할 묶음에 한 번 — meta가 있는 첫 조각 것만(다른 조각 meta가 다르면 렌더 보고가 알림)
        if card_meta_md(card):
            if meta_shown:
                card = {**card, "meta": None}
            meta_shown = True
        box = quick_summary_box(card)  # 분할 조각마다 제 요약을 그 조각 앞에
        if box:
            out += [box.rstrip("\n"), ""]
        sections, tail = _card_body(card)
        for pos, (key, sec_title, text) in enumerate(sections, start=1):
            if sec_title:
                heading = sec_title
            else:
                m = _SEC_NUM_RE.match(key)
                num = int(m.group(1)) if m else pos
                base = re.sub(r"^\d+\.\s*", "", section_key_to_heading(key, key))
                heading = f"{num}. {base}"
            out.append(f"{h2} {heading}")
            out.append("")
            out.append(text)
            out.append("")
        for block in tail:
            out.append(block)
            out.append("")
        conc = conclusion_md(card)
        if conc:  # 분할 조각마다 제 결론을 그 조각 끝에(검증 V-04)
            out += [f"{h2} {CONCLUSION_TITLE}", "", conc, ""]

    ref_line = _ref_line(out)  # 분할 묶음 전체 본문의 인용을 한 줄로(검증 V-93)
    if ref_line:
        out += [ref_line, ""]
    return "\n".join(out).rstrip() + "\n"


def render_group_md(parent_id: str, group: list[dict | Path]) -> tuple[str, str]:
    """부모 한 그룹(단독 카드 또는 분할 카드들) → (부모 제목, md).

    `--tree`의 부모당 1파일·웹북 카드 경로·IR(`techdoc_core.render.ir`)의 장 md가 같은 함수를
    쓴다. 첫 카드의 정형 블록(F32)은 본문 뒤에 붙인다 — 세 경로가 같은 md를 낸다(F83①).
    """
    cards = [load_card(g) for g in group]
    if len(cards) == 1:
        title = _card_title(cards[0], parent_id)
        md = render_card_md(cards[0], heading_level=1, card_id=parent_id)
    else:
        title = _clean_parent_title(_card_title(cards[0], parent_id))
        md = render_merged_md(parent_id, cards, heading_level=1)
    formal = render_formal_blocks(cards[0])
    if formal:
        md = md.rstrip() + "\n\n" + formal + "\n"
    return title, md


# 사용자 자료 인용 `USER-REF-…` — 렌더(cite)는 번호 그대로 싣는다. 항목 문법은 cite와 같다(범위·줄여 쓴 목록)
_USER_REF_RE = re.compile(rf"(?<![A-Za-z0-9_#=\"'/:\-])USER-({cite_item_pattern()})(?![A-Za-z0-9_])")


def cited_ref_ids(texts: list[str]) -> list[str]:
    """글에 인용된 REF id — 독자 렌더(`renderers.cite`)와 같은 인용 문법. 자연 정렬(중복 없음).

    범위 `REF-205~208`·줄여 쓴 목록 `REF-136·144`는 펼치고(뒤 번호는 적힌 그대로), `USER-REF-…`도 센다
    (`REF-` 뒤에 둔다). 코드 펜스(mermaid 원문)·인라인 코드·그림 경로·다른 문서 번호(「편:REF-162」)는 인용이
    아니다. 카드 끝 「인용 참고문헌」 줄(검증 V-93)·IR `refs_used`·qc V13 말미 목록 대조가 같은 함수를 쓴다.
    """
    found: set[str] = set()
    for text in texts:
        found.update(cite_cited_ids(text or ""))
        plain = cite_strip_code(text or "")
        for m in _USER_REF_RE.finditer(plain):
            found.update(f"USER-{rid}" for rid in cite_expand_item(m.group(1)))
    return sorted(found, key=natural_key)


def _ref_line(lines: list[str]) -> str:
    """카드 md 줄들 → 「인용 참고문헌 (N건).」 줄(검증 V-93). 인용이 없으면 빈 글.

    목록은 렌더가 실은 독자 글(요약 상자·절 본문·개요 정보·캡션·결론)이 실제로 인용한 REF 전부다.
    `references_used`(작성자가 고른 핵심 출처)에만 있고 본문에 없는 id는 「인용」이 아니므로 넣지 않는다.
    """
    refs = cited_ref_ids(["\n".join(lines)])
    return f"**인용 참고문헌 ({len(refs)}건).** {', '.join(refs)}" if refs else ""


# ── 파일명·시리즈 키 ────────────────────────────────────────────
def make_filename(card_id: str, title: str, max_title_len: int = 80) -> str:
    """카드 식별자 + 제목 → 안전한 파일명 (확장자 제외).

    예) '1.1', '노지 용수·관개' → '1.1. 노지 용수·관개'.
    title이 길면 ' (' · ' — ' 앞에서 자르거나 max_title_len에서 절단한다.
    """
    if not title:
        return card_id
    short = title
    for sep in (" (", " — "):
        if sep in short:
            head = short.split(sep, 1)[0].strip()
            if 4 <= len(head) <= max_title_len:
                short = head
                break
    if len(short) > max_title_len:
        short = short[:max_title_len].rstrip() + "…"
    short = safe_dirname(short).rstrip(".")
    return f"{card_id}. {short}"


def series_key_of(card_id: str, depth: int = 1) -> str:
    """card_id → 시리즈 그룹 키.

    숫자 컴포넌트 앞 `depth`개 + (있으면) 영문 prefix로 시리즈를 구성한다.
    예: depth=1 → '1.1'·'1.2' → '1', depth=2 → 'A-1.4.L1' → 'A-1.4'.
    숫자가 없으면(예: 'A-1') prefix 전체를 키로 사용한다. 로마 숫자 장은 머리가 첫 마디다(검증 V-07):
    depth=1 → 'II.10' → 'II', depth=2 → 'II.10.L2' → 'II.10'.
    """
    cid = parent_of(card_id.strip())
    head = roman_chapter(cid)
    if head:
        parts = [head, *re.findall(r"\d+", cid[len(head):])]
        return ".".join(parts[:max(depth, 1)])
    m = re.match(r"^([A-Za-z]+-?)?(.*)$", cid)
    prefix = m.group(1) or ""
    rest = m.group(2) or ""
    nums = re.findall(r"\d+", rest)
    if not nums:
        return cid
    head = ".".join(nums[:depth])
    return f"{prefix}{head}" if prefix else head


# ── 트리 빌더 (F15 + F17) ────────────────────────────────────────
class MarkdownTreeExporter:
    """카드 JSON 디렉토리 → Part/시리즈 트리 + 계층 INDEX (F15 + F17).

    routing_config(F21)로 part 버킷팅, split 카드는 parent_id로 병합한다.
    도메인 명칭은 routing_config의 선택적 필드(part rule의 `label`,
    `series_labels`, `series_depth`)에서 받고, 없으면 part_key/card_id 기반
    generic 이름으로 폴백한다.
    """

    def __init__(self, routing_config: dict = DEFAULT_ROUTING) -> None:
        self.config = routing_config

    def _rule_for(self, part_key: str) -> dict:
        for rule in self.config.get("parts", []):
            if rule.get("key") == part_key:
                return rule
        return {}

    def _part_dir_name(self, part_key: str) -> str:
        rule = self._rule_for(part_key)
        return safe_dirname(rule.get("dir") or f"Part-{part_key}")

    def _part_label(self, part_key: str) -> str:
        rule = self._rule_for(part_key)
        return rule.get("label") or part_key

    def _series_label(self, part_key: str, skey: str) -> str:
        """시리즈 라벨 — config series_labels 매핑 우선, 없으면 skey 그대로."""
        rule = self._rule_for(part_key)
        labels = rule.get("series_labels") or {}
        hint = labels.get(skey) or chapter_label(self.config, skey)  # 장 층 라벨(F62④) 폴백
        return f"{skey} {hint}" if hint else skey

    def _series_depth(self, part_key: str) -> int:
        return int(self._rule_for(part_key).get("series_depth", 1))

    def export(
        self, cards_dir: Path | str, output_dir: Path | str,
        emit_series_index: bool = False,
    ) -> dict:
        """cards_dir의 `*_card.json` → output_dir 트리. 통계 dict 반환."""
        cards_dir = Path(cards_dir)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        files = sorted(cards_dir.glob("*_card.json"))
        buckets = bucket_cards(files, self.config)

        stats: dict[str, int] = {}
        # part_key -> [(skey, series_label, dirname|None, entries)]
        tree: dict[str, list[tuple]] = {}

        for part_key in self._ordered_parts(buckets):
            part_dir = output_dir / self._part_dir_name(part_key)
            part_dir.mkdir(exist_ok=True)
            depth = self._series_depth(part_key)

            # 시리즈별 그룹 (삽입 순서 보존)
            series: dict[str, list[Path]] = {}
            for f in buckets[part_key]:
                skey = series_key_of(card_id_of(f), depth)
                series.setdefault(skey, []).append(f)

            part_entries: list[tuple] = []
            count = 0
            for skey, sfiles in series.items():
                label = self._series_label(part_key, skey)
                s_dir = part_dir / safe_dirname(label)
                s_dir.mkdir(exist_ok=True)
                entries = self._emit_series(s_dir, sfiles)
                count += len(entries)
                # F17: 시리즈 폴더 INDEX는 2+ 컨텐츠 파일일 때만
                if emit_series_index and len(entries) > 1:
                    self._write_series_index(s_dir, label, entries)
                part_entries.append((skey, label, s_dir.name, entries))

            stats[part_key] = count
            self._write_part_index(part_dir, self._part_label(part_key), part_entries)
            tree[part_key] = part_entries

        self._write_cover_index(output_dir, stats, tree)
        return stats

    def _ordered_parts(self, buckets: dict[str, list[Path]]) -> list[str]:
        """config part 순서 우선, 나머지(misc 등)는 뒤에 알파벳 순."""
        ordered = [r["key"] for r in self.config.get("parts", []) if r.get("key") in buckets]
        rest = sorted(k for k in buckets if k not in ordered)
        return ordered + rest

    def _emit_series(self, s_dir: Path, sfiles: list[Path]) -> list[tuple]:
        """시리즈 폴더에 부모당 1파일 생성 → entries [(pid, title, fname)]."""
        entries: list[tuple] = []
        for pid, group in group_by_parent(sfiles).items():
            title, md = render_group_md(pid, group)
            fname = make_filename(pid, title) + ".md"
            (s_dir / fname).write_text(md, encoding="utf-8")
            entries.append((pid, title, fname))
        return entries

    @staticmethod
    def _write_series_index(s_dir: Path, label: str, entries: list[tuple]) -> None:
        lines = [f"# {label}", "", "| 카드 | 제목 |", "|---|---|"]
        for pid, title, fname in entries:
            lines.append(f"| [{pid}]({fname}) | {title} |")
        (s_dir / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    @staticmethod
    def _write_part_index(part_dir: Path, label: str, part_entries: list[tuple]) -> None:
        lines = [f"# {label}", ""]
        for _skey, slabel, dirname, entries in part_entries:
            lines.append(f"## {slabel} · {len(entries)} 문서")
            lines.append("")
            for pid, title, fname in entries:
                lines.append(f"- [{pid} — {title}]({dirname}/{fname})")
            lines.append("")
        (part_dir / "INDEX.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    def _write_cover_index(
        self, output_dir: Path, stats: dict[str, int], tree: dict[str, list[tuple]]
    ) -> None:
        from datetime import date

        total_files = sum(stats.values())
        cover = [
            "# 보고서 트리",
            "",
            "| 항목 | 값 |",
            "|---|---|",
            f"| 발행일 | {date.today().isoformat()} |",
            f"| 총 산출 문서 | **{total_files}건** |",
        ]
        for part_key, entries in tree.items():
            cover.append(f"| {self._part_label(part_key)} | {len(entries)} 시리즈 |")
        cover += ["| 형식 | Markdown · 트리 구조 |", "", "---", "", "# 목차", ""]

        for part_key, part_entries in tree.items():
            part_dirname = self._part_dir_name(part_key)
            cover.append(f"## {self._part_label(part_key)}")
            cover.append("")
            for _skey, slabel, dirname, entries in part_entries:
                cover.append(f"- **{slabel}**")
                for pid, title, fname in entries:
                    cover.append(f"  - [{pid} — {title}]({part_dirname}/{dirname}/{fname})")
            cover.append("")
        (output_dir / "INDEX.md").write_text("\n".join(cover).rstrip() + "\n", encoding="utf-8")
