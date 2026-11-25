"""검토 관점별 사람 검토 규칙 — reviewer 호출 때 지시문 자리에 넣을 목록 (v1.12-f8, F104 ③).

규칙의 `enforce: [{review: …, level: 사람}]`를 설계 D9 관점(분야·현장·정책·문장·디자인·일관성)으로
묶어, 한 관점의 규칙 id와 한 줄 제목을 낸다. 층 겹침은 qc와 같다 — 본체(공개 규칙 묶음) → 문서 종류
→ 분야 → 시리즈 → 프로젝트(`<project>/.techdoc/rules.yaml`), `--project`가 없으면 본체만.

메인 세션은 이 출력을 reviewer 지시문의 `<!-- techdoc:review-rules -->` 자리에 넣어 부른다
(`commands/techdoc-review.md`). reviewer는 지적마다 해당 규칙 id를 단다.

사용법:
    python -m scripts.review_rules --perspective tech [--project <root>]
    python -m scripts.review_rules --perspective design --project <root>
    python -m scripts.review_rules --unassigned [--project <root>]   # 「검토 관점 없음」 목록

관점 이름: tech·market(→ 분야) · policy · consistency · design · domain·field·prose ·
한국어 관점 이름. 종료 코드: 0 · 2 인자·관점 오류 · 4 설정·묶음 오류. LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping
from pathlib import Path

from scripts._cli_utf8 import ensure_utf8_streams
from techdoc_core.bundles.loader import BundleError, core_bundle_dir, load_rule_specs
from techdoc_core.bundles.review import (
    PERSPECTIVE_PROMPTS,
    PERSPECTIVES,
    REVIEW_RULES_MARK,
    group_review_rules,
    resolve_perspective,
    unassigned_perspectives,
)


def load_specs(project: Path | None) -> Mapping:
    """규칙 명세 — 프로젝트가 있으면 qc와 같은 층 목록, 없으면 본체만."""
    if project is None:
        return load_rule_specs([("core", core_bundle_dir())])
    from techdoc_core.qc.config import layer_dirs, load_config

    return load_rule_specs(layer_dirs(load_config(Path(project))))


def render_rules(perspective: str, specs: Mapping) -> str:
    """한 관점의 규칙 목록(지시문 자리에 넣는 글)."""
    key = resolve_perspective(perspective)
    rows = group_review_rules(specs).get(key, [])
    prompts = "·".join(PERSPECTIVE_PROMPTS[key]) or "없음(검토 관점 없음)"
    lines = [f"<!-- {REVIEW_RULES_MARK[5:-4]} 관점 {key} -->",
             f"### 이 관점의 사람 검토 규칙 — {PERSPECTIVES[key]}({key}) · {len(rows)}건",
             f"지시문: {prompts}. 지적에는 해당 규칙 id를 단다(`rules: [id]`).", ""]
    lines += [f"- {rid} {title}" for rid, title in rows] or ["- (이 관점의 검토 규칙 없음)"]
    return "\n".join(lines) + "\n"


def render_unassigned(specs: Mapping) -> str:
    """reviewer 지시문이 없는 관점과 관점을 가르지 못한 검토 연결."""
    groups = group_review_rules(specs)
    un = unassigned_perspectives(groups)
    lines = ["## 검토 관점 없음 — reviewer 지시문이 아직 없는 관점 (D9 관점 여섯 완성은 v2.0)", ""]
    for key, rows in un.items():
        lines.append(f"- {PERSPECTIVES[key]}({key}) · {len(rows)}건"
                     + (": " + ", ".join(rid for rid, _t in rows) if rows else ""))
    loose = groups.get("", [])
    if loose:
        lines += ["", f"## 관점 미분류 — 검토자 이름으로 가르지 못한 연결 · {len(loose)}건", ""]
        lines += [f"- {rid} {title}" for rid, title in loose]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="검토 관점별 사람 검토 규칙 목록")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--perspective", help="관점(tech·market·policy·consistency·design·…)")
    g.add_argument("--unassigned", action="store_true", help="「검토 관점 없음」 목록")
    ap.add_argument("--project", help="프로젝트 루트(techdoc.project.yaml) — 아래 층 규칙도 겹침")
    args = ap.parse_args(argv)
    try:
        specs = load_specs(Path(args.project) if args.project else None)
    except (BundleError, ValueError) as e:  # ConfigError는 ValueError 하위
        print(f"[ERR] 규칙 묶음·설정을 읽지 못함: {e}", file=sys.stderr)
        return 4
    if args.unassigned:
        sys.stdout.write(render_unassigned(specs))
        return 0
    try:
        sys.stdout.write(render_rules(args.perspective, specs))
    except ValueError as e:
        print(f"[ERR] {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
