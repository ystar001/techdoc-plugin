"""qc 기획서 어댑터 — `<out>/plan/기획서.md` → `PlanDoc` (v1.12-p2, 결정 E24).

정본은 사람이 고치는 `기획서.md`라 `plan.json`(파생)이 아니라 정본을 결정적 파서로 다시 읽는다 —
둘이 어긋나도 완전성 검사는 사람이 본 글을 본다(낡음 판정은 `plan_gate`의 몫). LLM 0회.
"""
from __future__ import annotations

import warnings
from pathlib import Path

from techdoc_core.plan import PlanDoc, PlanParseWarning, parse_plan_md

PLAN_DIR = "plan"
PLAN_FILE = "기획서.md"

__all__ = ["PLAN_DIR", "PLAN_FILE", "build_plan_model", "load_plan", "plan_md_path"]


def plan_md_path(out_dir: str | Path) -> Path:
    return Path(out_dir) / PLAN_DIR / PLAN_FILE


def build_plan_model(out_dir: str | Path) -> PlanDoc | None:
    """기획서가 없으면 None(대상 없음). 읽지 못하면 파서 예외(`PlanParseError` 등 ValueError)를 그대로 낸다.

    파서 알림은 `PlanDoc.parse_warnings`에 빠짐없이 남으므로 파이썬 경고로는 내지 않는다(V101이 보인다)."""
    path = plan_md_path(out_dir)
    if not path.is_file():
        return None
    text = path.read_bytes().decode("utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md(text)


def load_plan(out_dir: str | Path) -> tuple[PlanDoc | None, str | None]:
    """(기획서, 읽지 못한 까닭) — 어댑터가 문서 모델에 싣는 꼴. 없으면 (None, None)."""
    try:
        return build_plan_model(out_dir), None
    except (ValueError, OSError) as e:  # PlanParseError·pydantic 검증 오류·UnicodeDecodeError 모두 ValueError
        return None, f"{PLAN_DIR}/{PLAN_FILE}을 읽지 못함 — {type(e).__name__}: {e}"
