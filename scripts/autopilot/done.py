"""자율 모드 단계 여덟과 산출물로 본 완료 조건 (v1.14, 설계 10.3) — 한 곳.

완료는 세션의 「했다」가 아니라 디스크 산출물로만 판정한다. `stage_done`이 단계마다 (완료?, 까닭 한 줄)을 돌려주고,
디스크 재개(`state.scan_completed_stages`)도 같은 함수를 쓴다. LLM 호출 0회.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from collections.abc import Callable
from pathlib import Path

STAGE_ORDER = ("outline", "research", "write", "review", "deepdive", "edit", "quality", "render")

# 옛 단계 이름 → 새 단계 (옛 autopilot_state.json 읽기용)
LEGACY_STAGES = {
    "research_A": "research", "research_B": "research", "research_C": "research",
    "merge_research": "research",
    "write_A": "write", "write_B": "write", "write_C": "write",
}

_OK = (True, "")


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _stage_value(state: dict, stage: str) -> str:
    return str((state.get("stages") or {}).get(stage, "pending"))


def _config(state: dict) -> dict:
    return state.get("config") or {}


def _done_by_state(state: dict, stage: str) -> tuple[bool, str]:
    v = _stage_value(state, stage)
    if v in ("completed", "skipped"):
        return _OK
    return False, f"{stage} 단계가 아직 끝났다고 기록되지 않음(상태 {v})"


# ── 단계별 판정 ──

def _outline_done(out: Path, state: dict) -> tuple[bool, str]:
    if _done_by_state(state, "outline")[0]:
        return _OK
    # 디스크 재개: 기획서에서 파생한 목차 파일이 있으면 러너가 이미 한 것
    if (out / "draft_outline.json").is_file():
        return _OK
    return False, "draft_outline.json 없음"


def _research_done(out: Path, state: dict) -> tuple[bool, str]:
    data = _read_json(out / "reference_list.json")
    refs = data.get("refs") if isinstance(data, dict) else None
    ids = [str(r.get("id")) for r in refs or [] if isinstance(r, dict) and r.get("id")]
    if not ids:
        return False, "reference_list.json이 없거나 REF가 0건"
    # KeyRef는 frontmatter `id`로 찾는다 — 정본 이름 `<번호>_<출처 줄임>.md`, 옛 `REF-001.md`도 받음(Task 11b)
    from techdoc_core.keyref_normalize import iter_keyrefs

    found = {rid: p.name for rid, p, *_ in iter_keyrefs(out / "KeyRef", legacy_names=True)}
    missing = [i for i in ids if i not in found]
    if missing:
        return False, f"KeyRef 파일 없음 {len(missing)}건: " + ", ".join(missing[:5])
    # 참고문헌에서 빠진 KeyRef(깨진 머리·검증 실패, 또는 KeyRef를 더한 뒤 build_reflist를 다시 안 돌림) —
    # build_reflist 종료 2와 같은 뜻. `--allow-skip`으로 일부러 뺀 것은 `_meta.allow_skip` 기록으로 받는다
    meta = data.get("_meta") if isinstance(data.get("_meta"), dict) else {}
    dropped = {str(f) for f in meta.get("skipped_files") or []}
    dropped |= {name for rid, name in found.items() if rid not in set(ids)}
    if dropped and not meta.get("allow_skip"):
        return False, (f"참고문헌에서 빠진 KeyRef {len(dropped)}건: " + ", ".join(sorted(dropped)[:5])
                       + " — KeyRef를 고친 뒤 build_reflist를 다시 돌리거나, 일부러 뺀다면 --allow-skip")
    return _OK


def _outline_chapter_ids(out: Path) -> list[str] | None:
    data = _read_json(out / "draft_outline.json")
    if not isinstance(data, dict):
        return None
    return [str(s.get("id")) for s in data.get("sections") or [] if isinstance(s, dict) and s.get("id")]


def _busy_cards(out: Path) -> list[str]:
    data = _read_json(out / "writer_state.json")
    if not isinstance(data, dict):
        return []
    busy: list[str] = []
    for sec in (data.get("section_states") or {}).values():
        items = list((sec or {}).get("cards") or [])
        for k in ("overview", "analysis_block"):
            if isinstance((sec or {}).get(k), dict):
                items.append(sec[k])
        busy += [str(c.get("id")) for c in items
                 if isinstance(c, dict) and c.get("status") in ("writing", "in_progress")]
    busy += [str(a.get("id")) for a in data.get("appendices") or []
             if isinstance(a, dict) and a.get("status") in ("writing", "in_progress")]
    return busy


def _write_done(out: Path, state: dict) -> tuple[bool, str]:
    chapters = _outline_chapter_ids(out)
    if chapters is None:
        return False, "draft_outline.json을 읽지 못함"
    if not chapters:
        return False, "draft_outline.json에 장이 없음"
    cards_dir = out / "cards"
    missing: list[str] = []
    for ch in chapters:
        files = sorted(cards_dir.glob(f"{ch}.*_card.json")) if cards_dir.is_dir() else []
        if not files:
            missing.append(ch)
            continue
        overview = cards_dir / f"{ch}_card.json"  # 장 개요 카드(writer 규약) — 있으면 읽혀야 함
        if overview.is_file():
            files.append(overview)
        for f in files:
            if _read_json(f) is None:
                return False, f"카드 {f.name[: -len('_card.json')]}을 JSON으로 읽지 못함"
    if missing:
        return False, "카드가 없는 장: " + ", ".join(missing)
    busy = _busy_cards(out)
    if busy:
        return False, "작성 중으로 남은 카드: " + ", ".join(busy[:5])
    return _OK


def _review_done(out: Path, state: dict) -> tuple[bool, str]:
    domain = _config(state).get("domain")
    if not domain:
        return True, "건너뜀 — 도메인 없음"
    from techdoc_core.review_paths import find_domain_review

    path = find_domain_review(out, str(domain))
    if path is None:
        return False, f"검토 JSON 없음(domain_review_{domain}.json)"
    from scripts import review_rules

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = review_rules.check_review_json(path, out, stage="review")
    if code != 0:
        first = next((ln for ln in buf.getvalue().splitlines() if ln.strip()), "")
        return False, f"검토 JSON 꼴 검사 통과 못함(코드 {code}) {first}".strip()
    return _OK


def _deepdive_wanted(state: dict) -> bool:
    cfg = _config(state)
    return bool(cfg.get("deep_dive_auto") or cfg.get("deep_dive") or state.get("deepdive_targets"))


def _deepdive_targets(out: Path, state: dict) -> list[str]:
    raw = [str(t) for t in state.get("deepdive_targets") or []]
    if not raw:
        data = _read_json(out / "writer_state.json")
        raw = [str(a.get("id")) for a in (data or {}).get("appendices") or []
               if isinstance(a, dict) and a.get("id")] if isinstance(data, dict) else []
        return raw
    appendices = (_read_json(out / "writer_state.json") or {}).get("appendices") or []
    by_src = {str(a.get("source_card_id")): str(a.get("id")) for a in appendices
              if isinstance(a, dict) and a.get("id")}
    return [t if re.match(r"^A\.\d+$", t) else by_src.get(t, t) for t in raw]


def _deepdive_done(out: Path, state: dict) -> tuple[bool, str]:
    if not _deepdive_wanted(state):
        return True, "건너뜀 — 별첨 요청 없음"
    targets = _deepdive_targets(out, state)
    if not targets:
        return False, "별첨 대상 카드를 알 수 없음(deepdive_targets·writer_state.appendices 없음)"
    missing = [t for t in targets if not (out / "cards" / f"{t}.L1_card.json").is_file()]
    if missing:
        return False, "별첨 카드 없음: " + ", ".join(missing)
    # 별첨 조사(6라운드)가 KeyRef를 더했으면 참고문헌도 다시 만들어야 한다 — research 판정과 같은 대조(Task 11c)
    ok, why = _research_done(out, state)
    if not ok:
        return False, f"{REFLIST_MISMATCH} — {why}"
    return _OK


# deepdive 미완 까닭 머리 — 러너가 이것을 보면 build_reflist를 직접 돌린다(Task 11c 리뷰)
REFLIST_MISMATCH = "별첨 뒤 참고문헌이 KeyRef와 맞지 않음"

QC_REPORT = "qc_report.json"  # `/techdoc-qc`(`scripts.qc`) 보고 이름 — 카드 폴더의 부모에 쓴다
_BLOCKING_LEVELS = ("막음", "구조")


def _card_id(loc: str) -> str:
    """qc 지적 위치 「C1.2 도표: …」·「C1.2|sec2」 → 카드 id(첫 낱말)."""
    return re.split(r"[\s|:]", str(loc).strip(), maxsplit=1)[0].removesuffix("_card.json")


def _quality_guidance(root: Path, out: Path, data: dict, rows: list[dict]) -> str:
    """막음을 고칠 안내 — 게이트별 카드 위치 앞 몇 개, `/techdoc-rewrite` 꼴 한 줄, 교정기 dry-run 줄(적용은 사용자)."""
    parts: list[str] = []
    for r in rows:
        locs = list(dict.fromkeys(_card_id(it.get("loc", "")) for it in r.get("items") or []
                                  if isinstance(it, dict) and it.get("loc")))
        if locs:
            more = f" 외 {len(locs) - 3}" if len(locs) > 3 else ""
            parts.append(f"{r.get('gate')} 위치 {', '.join(locs[:3])}{more}")
    first = next(((r, it) for r in rows for it in r.get("items") or [] if isinstance(it, dict) and it.get("loc")),
                 None)
    if first:
        r, it = first
        msg = " ".join(str(it.get("msg") or r.get("title") or "").split()).replace('"', "'")[:120]
        parts.append(f'해당 카드를 /techdoc-rewrite {_card_id(it["loc"])} --instruction "{r.get("gate")}: {msg}" '
                     f'-o "{out}" 처럼 고친 뒤 /techdoc-qc')
    gates = {str(r.get("gate")) for r in rows}
    fixers = sorted({f for sug in data.get("fix_suggestions") or [] if isinstance(sug, dict)
                     and str(sug.get("gate")) in gates for f in sug.get("fixers") or []})
    if fixers:
        parts.append(f'교정기 제안: cd "${{CLAUDE_PLUGIN_ROOT}}" && python -m scripts.qc_fix "{root}" --fixers {",".join(fixers)} (기본 dry-run — '
                     "적용은 사용자 몫)")
    return " · ".join(parts)


def _quality_done(out: Path, state: dict) -> tuple[bool, str]:
    """qc 엔진 결과가 있고 막음 0이며 마지막 카드 변경·quality 단계 시작보다 새로움(v1.14 Task 11c — check_quality
    트리거만 보던 것을 바꿈). 설정 루트는 기획 게이트와 같은 `gate.config_root`(출력 폴더, 없으면 부모) — 보고 위치는
    `scripts.qc`와 같은 설정 읽기(`load_config(<설정 루트>).paths.cards`의 부모)."""
    from techdoc_core.plan.gate import config_root
    from techdoc_core.qc.config import ConfigError, load_config

    root = config_root(out)
    try:
        cards_dir = load_config(root).paths.cards
    except ConfigError as e:
        return False, f"qc 설정을 읽지 못함: {' '.join(str(e).split())}"
    # 설정이 부모(프로젝트 루트)에 있으면 qc가 고른 출력 폴더가 자율 모드 출력과 다를 수 있다 — 다른 폴더의 보고로
    # 완료를 정하지 않는다
    if root != out and cards_dir.parent.resolve() != out.resolve():
        return False, (f"qc가 다른 출력 폴더를 봄: {cards_dir.parent} (자율 모드 출력 {out}) — "
                       f"{root}의 techdoc.project.yaml paths.cards를 이 출력 폴더의 카드 폴더로 맞춘다")
    path = cards_dir.parent / QC_REPORT
    data = _read_json(path) if path.is_file() else None
    if not isinstance(data, dict) or not isinstance(data.get("summary"), dict):
        return False, f"{QC_REPORT} 없음 — /techdoc-qc를 돌린다"
    mtime = path.stat().st_mtime
    started = (state.get("stage_started") or {}).get("quality")
    if started is not None and mtime < float(started):
        return False, f"{QC_REPORT}가 quality 단계 시작 전 것 — /techdoc-qc를 다시 돌린다"
    cards = list(cards_dir.glob("*.json")) if cards_dir.is_dir() else []
    newest = max((f.stat().st_mtime for f in cards), default=0.0)
    if mtime < newest:
        return False, f"{QC_REPORT}가 마지막 카드 변경보다 오래됨 — 카드를 고친 뒤 /techdoc-qc를 다시 돌린다"
    blocking = int(data["summary"].get("blocking_total") or 0)
    if blocking:
        rows = [r for r in data.get("results") or []
                if isinstance(r, dict) and r.get("verdict") == "fail" and r.get("level") in _BLOCKING_LEVELS]
        gates = [f"{r.get('gate')} {r.get('count')}건" if r.get("count") else f"{r.get('gate')} 대상 없음"
                 for r in rows]
        guide = _quality_guidance(root, out, data, rows)
        return False, f"qc 막음 {blocking}건: " + ", ".join(gates) + (f" — {guide}" if guide else "")
    return _OK


def _edit_done(out: Path, state: dict) -> tuple[bool, str]:
    from techdoc_core.edit import preserve

    st = preserve.edit_status(out)
    if st == "done":
        return _OK
    return False, f"편집 검토가 끝나지 않음(상태 {st})"


def _stamped(out: Path, ext: str) -> list[Path]:
    """`scripts/render.py` 이름 꼴 `<제목>_<12자리 시각>.<ext>`만 — README 같은 다른 파일을 결과로 세지 않는다."""
    pat = re.compile(rf"_\d{{12}}\.{ext}$")
    return sorted(f for f in out.glob(f"*.{ext}") if pat.search(f.name))


RENDER_REPORT = "render_report.json"  # `scripts/render.py` 결과 요약(`<출력>/render/`)

# 렌더 형식 → 결과 파일들 (`scripts/render.py`가 쓰는 이름). 파일 이름에 시각이 붙는 형식은 출력 폴더 바로 아래를 훑는다.
RENDER_OUTPUTS: dict[str, Callable[[Path], list[Path]]] = {
    "webbook": lambda out: [out / "render" / "webbook" / "index.html"],
    "html": lambda out: _stamped(out, "html"),
    "pdf": lambda out: _stamped(out, "pdf"),
    "docx": lambda out: _stamped(out, "docx"),
    "md": lambda out: _stamped(out, "md"),
}


def _render_done(out: Path, state: dict) -> tuple[bool, str]:
    started = (state.get("stage_started") or {}).get("render")
    if started is None:
        return False, "render 단계 시작 기록(stage_started.render)이 없어 결과의 새로움을 알 수 없음"
    from techdoc_core.plan import gate

    formats = gate.plan_render_formats(out)
    if formats is None:
        formats = gate.DEFAULT_RENDER_FORMATS
    for fmt in formats:
        lister = RENDER_OUTPUTS.get(fmt)
        if lister is None:
            return False, f"형식 {fmt}의 결과 파일 이름을 모름"
        files = [f for f in lister(out) if f.is_file()]
        if not files:
            return False, f"형식 {fmt}의 결과 파일 없음"
        if not any(f.stat().st_mtime >= float(started) for f in files):
            return False, f"형식 {fmt}의 결과가 render 단계 시작 전 것뿐"
    # 결과 파일이 있어도 그림이 빠졌으면 미완 — 렌더가 남긴 요약(이번 단계 것만)의 missing_figures(측정 3)
    report = out / "render" / RENDER_REPORT
    data = _read_json(report) if report.is_file() and report.stat().st_mtime >= float(started) else None
    missing = [str(m) for m in (data or {}).get("missing_figures") or []] if isinstance(data, dict) else []
    if missing:
        return False, (f"그림 파일 없음 {len(missing)}건: " + ", ".join(missing[:5])
                       + " — 카드 figures path는 출력 폴더 기준, 그림을 그리거나 경로를 고친 뒤 다시 렌더")
    return _OK


_CHECKS: dict[str, Callable[[Path, dict], tuple[bool, str]]] = {
    "outline": _outline_done,
    "research": _research_done,
    "write": _write_done,
    "review": _review_done,
    "deepdive": _deepdive_done,
    "edit": _edit_done,
    "quality": _quality_done,
    "render": _render_done,
}


def stage_done(out_dir: Path, stage: str, state: dict) -> tuple[bool, str]:
    """(완료?, 아니면 까닭 한 줄). 건너뛰는 단계(검토 도메인 없음·별첨 요청 없음)는 (True, 「건너뜀 …」)."""
    stage = LEGACY_STAGES.get(stage, stage)
    check = _CHECKS.get(stage)
    if check is None:
        return False, f"모르는 단계: {stage}"
    return check(Path(out_dir), state or {})
