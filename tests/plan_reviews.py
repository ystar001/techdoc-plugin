"""시험용 — 기획서 12절 검토 기록과 같은 관점별 검토 파일 `plan/reviews/<관점>.json`을 쓴다 (v1.12-p5 리뷰 1차 I3).

실제 흐름에서는 reviewer 기획 모드가 이 파일을 쓰고 메인 세션이 12절로 옮긴다. 시험은 12절 표를 읽어 같은 값의
파일을 만든다(지적 없음 · 판 = 지금 기획서 판). 게이트를 비켜 가는 길이 아니다 — 게이트는 이 파일과 12절을
대조하고, 어긋나면 막는다.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

from techdoc_core.plan import PlanParseWarning, parse_plan_md

REVIEW_SCHEMA = "techdoc-plan-review/1"


def write_reviews(out_dir, *, revision: int | None = None, findings: dict | None = None) -> list[Path]:
    """12절 행마다 검토 파일 하나. `findings`는 {관점: [finding …]}(없으면 빈 목록)."""
    out = Path(out_dir)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        plan = parse_plan_md((out / "plan" / "기획서.md").read_bytes().decode("utf-8"))
    rev = plan.revision if revision is None else revision
    d = out / "plan" / "reviews"
    d.mkdir(parents=True, exist_ok=True)
    written = []
    for r in plan.reviews:
        name = r.perspective.strip()
        if not name:
            continue
        data = {"schema": REVIEW_SCHEMA, "perspective": name, "plan_revision": rev,
                "verdict": r.verdict.strip(), "findings": (findings or {}).get(name, []),
                "must_open": r.must_open}
        p = d / f"{name}.json"
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(p)
    return written
