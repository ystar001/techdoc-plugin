"""집행 상태 계산·등급별 허용 상태·경과 (v1.12-k4, 설계 B.3·B.5·F.2).

집행 상태는 사람이 적지 않는다 — 규칙 기록의 수단(`achieve`·`check`)이 **실재하는지**와
**효능**(L18 — 그 규칙의 bad 예가 실제로 막히는가)으로 계산한다. `enforcement.status`·`check[].action`
같은 선언은 믿지 않는다: 게이트의 실제 수준은 게이트 레지스트리(`gates.yaml`)에서 읽는다.

실재·효능을 재는 장치(L2 매달린 참조 · L15 관점 지시문 대조 · L18 예시 기반 시험)는 k8에서 들어온다.
그 전까지는 `StatusContext`에 넣은 값만 믿고, 넣지 않은 것은 「확인하지 못함」으로 센다(낮게 계산).
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from techdoc_core.rules.schema import Means, RuleRecord, parse_version

STATUSES = ("집행", "사람(막음 판정)", "사람(채점·문턱)", "결정된 경고", "경고만", "사람(권고)",
            "부분", "미집행")
_ALL = frozenset(STATUSES)
# B.3 — 등급마다 `enforcement.plan` 없이 허용되는 상태
ALLOWED_WITHOUT_PLAN: dict[str, frozenset[str]] = {
    "M0": frozenset({"집행", "사람(막음 판정)"}),
    "M1": frozenset({"집행", "사람(막음 판정)", "사람(채점·문턱)", "결정된 경고"}),
    "S": _ALL,
    "MAY": _ALL,
    "I": _ALL,
}
_PLUGIN_ROOT = Path(__file__).resolve().parents[2]


def _never(*_args) -> bool:
    return False


def _unmeasured(*_args) -> bool | None:
    return None


@dataclass
class StatusContext:
    """계산에 쓰는 바깥 사실 — 무엇이 실재하고 무엇이 효능이 있는가.

    - `gate_levels`: 게이트 id → 레지스트리 수준(막음·경고·…). 없는 게이트 ref는 매달린 참조.
    - `known_refs`: 게이트가 아닌 수단 이름(교정기 `FX-terms`·절차 문 `plan_gate`·실측 `pdf_release`) 중 실재하는 것.
      경로 꼴 ref(`prompts/x.md#자리`)는 플러그인 폴더에서 파일이 있는지 본다.
    - `review_has_rule(ref, rule_id)`: 관점 지시문에 그 규칙 id가 실제로 있나(L15). 기본 — 확인 못 함.
    - `example_blocks(rule, check)`: 규칙의 bad 예가 그 check에서 막히고 good이 통과하나(L18).
      True·False·None(미측정). 기본 — 미측정.
    - `token_defined(name)`: rubric 문턱 토큰이 정의돼 있나(L3). 기본 — 확인 못 함(거짓).
    """

    gate_levels: Mapping[str, str] = field(default_factory=dict)
    known_refs: Collection[str] = field(default_factory=frozenset)
    review_has_rule: Callable[[str, str], bool] = _never
    example_blocks: Callable[[RuleRecord, Means], bool | None] = _unmeasured
    token_defined: Callable[[str], bool] = _never
    plugin_root: Path = _PLUGIN_ROOT


def _is_path_ref(ref: str) -> bool:
    head = ref.split("#", 1)[0]
    return "/" in head or head.endswith((".py", ".md", ".yaml", ".json"))


def _real(m: Means, rec: RuleRecord, ctx: StatusContext) -> bool:
    """수단이 실재하나 — 매달린 ref는 없는 것으로 센다(F.2 미집행 행)."""
    if m.means == "inject":
        return bool(m.stage or m.ref)
    if not m.ref:
        return False
    if m.means == "gate":
        return m.ref in ctx.gate_levels
    if m.means == "review":
        return bool(ctx.review_has_rule(m.ref, rec.id))
    if _is_path_ref(m.ref):
        return (ctx.plugin_root / m.ref.split("#", 1)[0]).exists()
    return m.ref in ctx.known_refs


def _blocking(m: Means, ctx: StatusContext) -> bool:
    """막는 수단인가 — 막음 gate·measure(게이트는 레지스트리 수준), template·procedure·자동 fixer."""
    if m.means == "gate":
        return ctx.gate_levels.get(m.ref) == "막음"
    if m.means == "measure":
        # 잠정: 실측 수단(pdf_release·qc_capture …)은 아직 수준을 적은 레지스트리가 없어 선언한 action을
        # 읽는다. k8이 실측 레지스트리(또는 L18 실행 결과)를 꽂으면 게이트처럼 거기서 수준을 읽는다.
        # 그 전에도 「집행」은 L18(example_blocks)이 참이어야 나오므로 선언만으로 집행이 되지는 않는다.
        return m.action == "막음"
    if m.means in ("template", "procedure"):
        return True
    if m.means == "fixer":
        return m.auto
    return False


def compute_status(rec: RuleRecord, ctx: StatusContext | None = None) -> str:
    """F.2 표의 집행 상태 하나. 선언 칸(`enforcement.status`·게이트 check의 `action`)은 보지 않는다."""
    ctx = ctx or StatusContext()
    achieve = [a for a in rec.achieve if _real(a, rec, ctx)]
    checks = [c for c in rec.check if _real(c, rec, ctx)]
    if not achieve and not checks:
        return "미집행"
    if not checks:
        return "부분"  # 만드는 쪽만
    strong = [c for c in checks if _blocking(c, ctx)]
    if strong:
        if not achieve:
            return "부분"  # 재는 쪽만
        return "집행" if any(ctx.example_blocks(rec, c) is True for c in strong) else "부분"
    reviews = [c for c in checks if c.means == "review"]
    if any(c.blocking for c in reviews):
        return "사람(막음 판정)"
    if any(c.kind == "rubric" and c.threshold and ctx.token_defined(c.threshold) for c in reviews):
        return "사람(채점·문턱)"
    if any(c.means in ("gate", "measure", "fixer") for c in checks):
        return "결정된 경고" if rec.enforcement.decided is not None else "경고만"
    if reviews:
        return "사람(권고)"
    return "부분"


def allowed_without_plan(level: str) -> set[str]:
    return set(ALLOWED_WITHOUT_PLAN[level])


def status_problems(rec: RuleRecord, status: str, version: str) -> list[str]:
    """B.3 — 등급에 허용되지 않는 상태인데 plan이 없거나, plan의 due가 현재 판 이하이면 문제(L5)."""
    if status in ALLOWED_WITHOUT_PLAN[rec.level]:
        return []
    plan = rec.enforcement.plan
    if plan is None:
        return [f"{rec.id}: {rec.level}에 허용되지 않는 상태 「{status}」 — enforcement.plan {{task, due}} 필요"]
    if parse_version(version) >= parse_version(plan.due):
        return [f"{rec.id}: 상태 「{status}」의 plan due {plan.due} ≤ 현재 판 {version} (task {plan.task})"]
    return []


def is_effective(rec: RuleRecord, version: str) -> bool:
    return parse_version(version) >= parse_version(rec.effective.since)


def is_transitional(rec: RuleRecord, version: str) -> bool:
    """B.5 — M0·M1이고 `grace_until` 전이면 그 산출물 위반은 경과 중(원장 `transitional: true`)."""
    grace = rec.effective.grace_until
    if rec.level not in ("M0", "M1") or grace is None:
        return False
    return is_effective(rec, version) and parse_version(version) < parse_version(grace)
