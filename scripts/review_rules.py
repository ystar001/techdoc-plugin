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
    python -m scripts.review_rules --plan-brief <장·카드 id> --doc <out>   # 기획서 발췌(v1.12-p7)
    python -m scripts.review_rules --check-facts <out>/domain_review_<도메인>.json --doc <out> [--stage review]
    python -m scripts.review_rules --check-review <out>/domain_review_<도메인>.json --doc <out>   # 절마다 세 물음(v1.13)

`--check-review`(v1.13 q4, E35 ③)는 검토 JSON의 `sections[]`(절마다 `target`·`perspective`·`questions`)를 본다 —
세 물음(Q-S1·Q-E1·Q-A1) 셋이 다 있는지, 답이 예·부분·아니오인지, 「부분」·「아니오」에 `where`가 있는지, 관점이
일곱(분야·현장·정책·문장·디자인·일관성·독자) 가운데 하나인지, 그리고 `--check-facts`와 같은 사실 추가 검사.
어기면 종료 1과 줄마다 까닭.

`--check-facts`(v1.12-k6, 설계 C.5 ⑥·QD-107)는 검토 지적 가운데 사실을 더하라는 것(`adds_fact: true`)이
`checked`(원문·초록)·`locator`·인용 REF를 갖췄고 더하는 수치가 그 REF 발췌에 있는지 본다. 파생 단계
(`--stage enrich·edition·deck·design`) 검토의 사실 추가는 막는다(K-02). 막으면 종료 1.

`--plan-brief`는 승인된 기획서(`<out>/plan/기획서.md`)에서 그 장의 메시지·주장·근거·시각 계획을 뽑아
검토 지시문의 `<!-- techdoc:plan-brief -->` 자리에 넣을 글을 낸다(결정 E24 ⑧ — 메시지가 실제로 말해졌는지는
reviewer가 판정, `nature: 답`). 카드 id(`C2.1`)는 그 위 장(`C2`)으로 찾는다. 기획서가 없으면(기존 원고)
「기획서 없음 — 기획 대조 생략」을 내고 0.

관점 이름: tech·market(→ 분야) · policy · consistency · design · domain·field·prose ·
한국어 관점 이름. 종료 코드: 0 · 2 인자·관점·장 오류 · 4 설정·묶음·기획서 읽기 오류. LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import json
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
from techdoc_core.rules.review_facts import (
    STAGES,
    check_review,
    check_review_shape,
    unjudged_sections,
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


def render_plan_brief(doc: Path, target: str) -> tuple[int, str]:
    """(종료 코드, 출력 글) — 기획서 발췌. 기획서 없음은 0과 생략 안내."""
    from techdoc_core.plan.trace import plan_brief
    from techdoc_core.qc.adapters_plan import load_plan

    plan, err = load_plan(doc)
    if err:
        return 4, f"[ERR] {err}\n"
    if plan is None:
        return 0, ("<!-- techdoc:plan-brief 없음 -->\n"
                   "기획서 없음 — 기획 대조 생략(기존 원고). 지시문 체크리스트로만 검토한다.\n")
    try:
        return 0, plan_brief(plan, target)
    except KeyError:
        ids = ", ".join(c.id for c in plan.chapters if c.id) or "없음"
        return 2, f"[ERR] 기획서에 장 {target!r}이 없음 — 기획 장: {ids}\n"


def _read_review(review_json: Path, doc: Path | None, flag: str) -> tuple[int, dict | None]:
    if doc is None:
        print(f"[ERR] {flag}는 --doc <출력 폴더>(KeyRef/가 있는 곳)가 필요함", file=sys.stderr)
        return 2, None
    try:
        review = json.loads(review_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERR] 검토 JSON을 읽지 못함: {e}", file=sys.stderr)
        return 4, None
    if not isinstance(review, dict):
        print("[ERR] 검토 JSON 최상위는 표(dict)여야 함", file=sys.stderr)
        return 4, None
    return 0, review


def check_review_json(review_json: Path, doc: Path | None, stage: str) -> int:
    """검토 JSON 꼴 검사(v1.13 q4) — 절마다 세 물음·where·관점 + 사실 추가 규칙. 0 통과 · 1 막음 · 2 · 4."""
    code, review = _read_review(review_json, doc, "--check-review")
    if review is None:
        return code
    problems = check_review_shape(review, doc=doc, stage=stage)
    for p in problems:
        print(f"[막음] {p.message}")
    missing = unjudged_sections(review, doc=doc)
    if missing:  # 막지 않음 — 검토 범위가 부분이면 정상
        shown = ", ".join(missing[:10]) + (" …" if len(missing) > 10 else "")
        print(f"[정보] 판정이 실리지 않은 원고 절 {len(missing)}개(검토 범위 밖이면 정상): {shown}")
    if problems:
        print(f"검토 JSON 꼴 검사 막음: {len(problems)}건 — reviewer에게 빠진 세 물음 판정·where·관점을 채우게 하고, "
              "사실 추가 지적은 checked·locator·REF 발췌를 채우거나 지운다(막힌 지적은 writer에 넘기지 않는다)")
        return 1
    print(f"검토 JSON 꼴 검사 통과({stage}) — 절 {len(review.get('sections') or [])}개")
    return 0


def check_facts(review_json: Path, doc: Path | None, stage: str) -> int:
    """검토 JSON의 사실 추가 지적 검사 — 0 통과 · 1 막음(지적을 writer에 넘기지 않는다) · 2 인자 · 4 읽기 오류."""
    code, review = _read_review(review_json, doc, "--check-facts")
    if review is None:
        return code
    problems = check_review(review, doc=doc, stage=stage)
    for p in problems:
        print(f"[막음] {p.message}")
    if problems:
        print(f"사실 추가 검사 막음: {len(problems)}건 — 이 지적들은 writer에 넘기지 않고 reviewer에게 "
              "checked·locator·REF 발췌를 채우게 하거나 지운다")
        return 1
    print(f"사실 추가 검사 통과({stage})")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="검토 관점별 사람 검토 규칙 목록 · 기획서 발췌")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--perspective", help="관점(tech·market·policy·consistency·design·…)")
    g.add_argument("--unassigned", action="store_true", help="「검토 관점 없음」 목록")
    g.add_argument("--plan-brief", metavar="CHAPTER",
                   help="기획서에서 이 장(또는 카드 id의 위 장)의 메시지·주장·시각 계획 발췌")
    g.add_argument("--check-facts", metavar="REVIEW_JSON",
                   help="검토 지적의 사실 추가 검사(QD-107·K-02) — adds_fact·checked·locator·REF 발췌 대조")
    g.add_argument("--check-review", metavar="REVIEW_JSON",
                   help="검토 JSON 꼴 검사(v1.13) — 절마다 세 물음·「부분」「아니오」의 where·관점 + 사실 추가 검사")
    ap.add_argument("--project", help="프로젝트 루트(techdoc.project.yaml) — 아래 층 규칙도 겹침")
    ap.add_argument("--doc", help="--plan-brief·--check-facts와 함께: 출력 폴더"
                                  "(plan/기획서.md·KeyRef/가 있는 곳)")
    ap.add_argument("--stage", default="review", choices=STAGES,
                    help="--check-facts와 함께: 검토 단계(review = 내용 보완, "
                         "enrich·edition·deck·design = 파생 — 사실 추가 지시 없음)")
    args = ap.parse_args(argv)
    if args.check_review is not None:
        return check_review_json(Path(args.check_review), Path(args.doc) if args.doc else None, args.stage)
    if args.check_facts is not None:
        return check_facts(Path(args.check_facts), Path(args.doc) if args.doc else None, args.stage)
    if args.plan_brief is not None:
        if not args.doc:
            print("[ERR] --plan-brief는 --doc <출력 폴더>가 필요함", file=sys.stderr)
            return 2
        code, text = render_plan_brief(Path(args.doc), args.plan_brief)
        (sys.stdout if code == 0 else sys.stderr).write(text)
        return code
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
