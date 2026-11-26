"""기존 프로젝트 이전 — 기획서 없는 기존 출력 폴더에서 기획서 **골격**을 만든다 (v1.12-p6, 결정 E24, 노트 6.4).

`migrate(out_dir)`는 `draft_outline.json`·`reference_list.json`·`writer_state.json`(없으면 `document_final.json`)에서
사실만 옮긴다 — 제목 · 장 구성(섹션 → 장, subtopics → 장 메모) · 조사 현황(REF 수·카테고리) · 기존 산출 형식
(출력 폴더에 있는 파일). 목적·독자·메시지·범위·근거·시각 계획·디자인 방향 같은 **판단 칸은 비워 둔다**
(추정 금지, P0-01) → 완전성 검사(V101~V103)가 막고, `/techdoc-plan --from-existing`이 인터뷰로 채운다.

- 기존 카드·KeyRef·원고 JSON은 읽기만 한다(바이트 그대로). 쓰는 파일은 `plan/기획서.md` 하나.
- `plan/`이 이미 있으면(기획 흔적이 없어도 — 사용자 폴더일 수 있음) 아무것도 쓰지 않고 거부한다.
- 같은 입력 → 같은 바이트(시각·순서 의존 없음). LLM 0회. 승인을 하지 않는다 — 승인은 사용자의 승인 명령만.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from techdoc_core.plan.gate import CARDS_DIR, MANUSCRIPT_MARKERS, PLAN_DIR, PLAN_FILE

__all__ = ["MigrateError", "check_migratable", "migrate", "skeleton_text"]

TEMPLATE = Path(__file__).resolve().parents[2] / "bundles" / "core" / "plan" / "plan_template.md"
# 출력 폴더의 기존 산출 파일 → 기획서 3절 매체(`gate.FORMAT_MEDIA`와 같은 이름). docx·md는 책 원고의
# 편집용 사본이라 매체를 정하지 않는다(어느 책 매체인지 파일만으로 알 수 없음 — 짐작하지 않음).
_SUFFIX_MEDIA = ((".html", "webbook"), (".pdf", "pdf"), (".pptx", "pptx"))
_DECK_MEDIA = ("web_deck", "pptx")
_FORMAT_HEAD = "| 형식 | 수준 | 방식 |\n|---|---|---|\n|  |  |  |\n"


class MigrateError(ValueError):
    """이전 거부. `reason` = `plan_exists`(plan/이 이미 있음) | `no_manuscript`(옮길 기존 원고 없음)."""

    def __init__(self, reason: str, message: str):
        self.reason = reason
        super().__init__(message)


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _one_line(s) -> str:
    return " ".join(str(s or "").split())


def _has_manuscript(out: Path) -> bool:
    if any((out / m).is_file() for m in MANUSCRIPT_MARKERS):
        return True
    cards = out / CARDS_DIR
    return cards.is_dir() and any(cards.glob("*_card.json"))


def _chapters(outline: dict, final: dict) -> list[tuple[str, str, list[str]]]:
    """(옛 섹션 id, 제목, subtopics) — draft_outline 우선, 없으면 document_final 섹션."""
    out: list[tuple[str, str, list[str]]] = []
    if isinstance(outline.get("sections"), list):
        for s in outline["sections"]:
            if isinstance(s, dict):
                subs = [_one_line(x) for x in s.get("subtopics") or [] if _one_line(x)]
                out.append((_one_line(s.get("id")), _one_line(s.get("title")), subs))
    elif isinstance(final.get("sections"), list):
        for s in final["sections"]:
            if isinstance(s, dict):
                out.append((_one_line(s.get("section_id") or s.get("id")), _one_line(s.get("title")), []))
    return [c for c in out if c[1]]


def _research_line(refs: dict) -> str:
    items = refs.get("references")
    if not isinstance(items, list):
        return "> 조사 현황(기존 reference_list.json): 없음"
    counts: dict[str, int] = {}
    for r in items:
        cat = _one_line(r.get("category")) if isinstance(r, dict) else ""
        counts[cat or "분류 없음"] = counts.get(cat or "분류 없음", 0) + 1
    cats = " · ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    return f"> 조사 현황(기존 reference_list.json): REF {len(items)}건" + (f" — {cats}" if cats else "")


def _manuscript_line(ws: dict, out: Path) -> str:
    states = ws.get("section_states")
    cards = 0
    if isinstance(states, dict):
        for s in states.values():
            if isinstance(s, dict) and isinstance(s.get("cards"), list):
                cards += len(s["cards"])
    files = len(list((out / CARDS_DIR).glob("*_card.json"))) if (out / CARDS_DIR).is_dir() else 0
    apps = ws.get("appendices")
    n_apps = len(apps) if isinstance(apps, list) else 0
    parts = []
    if isinstance(states, dict):
        parts.append(f"writer_state.json 섹션 {len(states)} · 카드 {cards}장 · 별첨 {n_apps}개")
    parts.append(f"cards/ 카드 파일 {files}개")
    return "> 기존 원고: " + " · ".join(parts) + " — 그대로 둔다(승인 뒤 사후 대조 V104가 기획과 어긋난 장을 보고)."


def _media(out: Path) -> list[str]:
    have = {p.suffix.lower() for p in out.iterdir() if p.is_file()}
    media = [m for suf, m in _SUFFIX_MEDIA if suf in have]
    if (out / "webbook").is_dir() and "webbook" not in media:
        media.insert(0, "webbook")
    return media


def _drop_section(text: str, number: int) -> str:
    """`## <number>. …` 절을 다음 `## ` 앞까지(또는 끝까지) 지운다."""
    m = re.search(rf"^## {number}\. .*?(?=^## |\Z)", text, flags=re.M | re.S)
    return text if m is None else text[:m.start()] + text[m.end():]


def skeleton_text(out_dir) -> str:
    """기획서 골격 글(쓰지 않음). 사실 칸만 채우고 판단 칸은 틀의 빈 칸 그대로."""
    out = Path(out_dir)
    outline = _read(out / "draft_outline.json")
    final = _read(out / "document_final.json")
    ws = _read(out / "writer_state.json")
    refs = _read(out / "reference_list.json")
    title = (_one_line(outline.get("title")) or _one_line(ws.get("title"))
             or _one_line(final.get("title")) or out.resolve().name)
    media = _media(out)

    text = TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
    text = text.replace("# 문서 제목\n", f"# {title}\n", 1)
    note = ("> 기존 원고에서 옮긴 기획서 골격(`python -m scripts.plan_gate migrate`) — 제목·장·장 메모·"
            "조사 현황·기존 형식만 옮겼다.\n"
            "> 목적·독자·메시지·범위·근거·시각 계획·디자인 방향은 비워 두었다(추정 금지). "
            "`/techdoc-plan --from-existing`이 인터뷰로 채운다.\n"
            f"{_manuscript_line(ws, out)}\n\n")
    text = text.replace("\n## 1. 목적\n", "\n" + note + "## 1. 목적\n", 1)
    if media:
        rows = "".join(f"| {m} |  |  |\n" for m in media)
        text = text.replace(_FORMAT_HEAD, "| 형식 | 수준 | 방식 |\n|---|---|---|\n" + rows, 1)

    chapters = []
    for i, (old_id, ch_title, subs) in enumerate(_chapters(outline, final), start=1):
        memo = f"> 기존 목차 섹션 {old_id}" if old_id else "> 기존 목차 섹션"
        if subs:
            memo += " — 장 메모(subtopics): " + " · ".join(subs)
        chapters.append(
            f"### C{i}. {ch_title}\n\n{memo}\n\n- 메시지:\n- 주장:\n\n"
            "| 필요한 근거 | 질문 | 출처 유형 |\n|---|---|---|\n|  |  |  |\n\n"
            "| id | 종류 | 보여 주는 것 | 독자가 이해하게 되는 것 | 자료 출처 |\n"
            "|---|---|---|---|---|\n|  |  |  |  |  |\n\n")
    text = text.replace("\n## 7. 조사 계획\n", "\n" + "".join(chapters) + "## 7. 조사 계획\n", 1)
    text = text.replace("\n## 7. 조사 계획\n\n", f"\n## 7. 조사 계획\n\n{_research_line(refs)}\n", 1)
    text = _drop_section(text, 15)
    if not any(m in _DECK_MEDIA for m in media):
        text = _drop_section(text, 14)
    return text.rstrip("\n") + "\n"


def check_migratable(out_dir) -> None:
    """이전할 수 있는가 — 아니면 `MigrateError`(아무것도 쓰지 않음). CLI가 확인(--yes)을 묻기 전에 부른다."""
    out = Path(out_dir)
    plan_dir = out / PLAN_DIR
    if plan_dir.exists():
        raise MigrateError("plan_exists", f"{plan_dir}이 이미 있음 — 덮어쓰지 않음(기획 중이면 "
                                          "/techdoc-plan --from-existing으로 이어서 채운다)")
    if not out.is_dir() or not _has_manuscript(out):
        raise MigrateError("no_manuscript", f"{out}에 옮길 기존 원고가 없음(writer_state.json·"
                                            "draft_outline.json·document_final.json·cards/*_card.json) — "
                                            "새 문서는 /techdoc-plan \"<제목>\"")


def migrate(out_dir) -> Path:
    """기획서 골격 `<out>/plan/기획서.md`를 만들고 그 경로를 돌려준다. 거부면 `MigrateError`(아무것도 안 씀).

    골격이 생기면 그 폴더는 「기획 중」이라 승인 전까지 렌더·내보내기도 막힌다(`gate.MIGRATE_WARNING`) —
    CLI는 이 알림을 보이고 `--yes`가 있을 때만 부른다."""
    out = Path(out_dir)
    check_migratable(out)
    plan_dir = out / PLAN_DIR
    text = skeleton_text(out)
    plan_dir.mkdir(parents=True, exist_ok=False)
    md = plan_dir / PLAN_FILE
    with md.open("xb") as f:
        f.write(text.encode("utf-8"))
    return md
