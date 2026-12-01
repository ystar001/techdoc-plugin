"""최상위 헌장·참고·정의 문단 — 읽기와 생성 블록 (v1.12-k6, 설계 B.2·C.1~C.4·G.3·G.5·부록 1, 결정 E28).

- 헌장 `bundles/core/rules/charter.yaml`: 산출물 헌장 K(작성·조사·검토·파생 단계에 늘) · 진행 헌장 PR(메인 세션·
  명령·autopilot) · 운영 헌장 G(규칙·검사기·지시문 관리 — 주입하지 않음). 크기 상한 K ≤ 8 · PR ≤ 5 · G ≤ 6.
- 참고 `bundles/core/rules/guidance.yaml`: 등급 I(규범 아님) — 핵심 규칙 셋·세 물음.
- **정의 문단**(`DEFINITION`)과 **효력 순서**(`EFFECT_ORDER`)는 규칙 파일 머리 주석·헌장 블록 머리에 그대로 싣는다(B.2).
  공개 경계 낱말(괄호 속 등급 코드 일부)과 겹치지 않게 등급 코드는 「(등급 M1)」 꼴로 적는다.
- `prompts/_shared/principles.md`의 생성 블록 셋 — 헌장 블록(정의 문단 + 효력 순서 + K statement) · 진행 블록(PR) ·
  참고 블록(guidance) — 을 이 모듈이 만들고 `scripts.check_prompts --sync-charter`(= `--sync-p0`)가 다시 쓴다.
- 옛 P0 id는 새 규칙의 `alias`다(부록 1). `p0_places`는 P0 → 새 자리, `p0_levels`는 P0 → 가장 엄한 등급.

결정적, LLM 0회.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from techdoc_core.rules.schema import RuleRecord, computed_polarity

__all__ = ["CHARTER_BLOCK_MAX", "CHARTER_FILE", "DEFINITION", "EFFECT_ORDER", "GUIDANCE_BLOCK_MAX",
           "GUIDANCE_FILE", "LEVEL_LABEL", "PART_LIMITS", "charter_records", "guidance_records", "label",
           "leading_comment", "p0_levels", "p0_places", "part_of", "render_charter_block",
           "render_guidance_block", "render_pr_block"]

CHARTER_FILE = "charter.yaml"
GUIDANCE_FILE = "guidance.yaml"
PART_LIMITS = {"K": 8, "PR": 5, "G": 6}
CHARTER_BLOCK_MAX = 1500   # 시작값 — 출처 없음(G.5, S32 「지시 파일 짧게」 참고)
GUIDANCE_BLOCK_MAX = 800   # 시작값 — 출처 없음(G.5)

DEFINITION = (
    "이 규칙 묶음에서 규범의 힘은 각 규칙의 `level` 칸만이 정한다. 「반드시(고정)」(등급 M0)은 어떤 층·문서·"
    "사용자 결정으로도 벗어날 수 없고, 바꾸려면 헌장을 개정한다. 「반드시」(등급 M1)는 사용자가 승인한 예외 기록이 "
    "있을 때만 벗어날 수 있다. 「권장」(등급 S)은 벗어날 수 있으며 qc 보고의 경고가 그 기록이다. 「해도 된다」"
    "(등급 MAY)는 선택이다. 「참고」(등급 I)는 규범이 아니다. 규칙이 적용되지 않는 경우는 각 규칙의 "
    "`allowed_when`(범위 밖)에 적혀 있고, 그것은 벗어남이 아니다. 규칙의 `statement`만 규범이며 "
    "`rationale`·`examples`·주석은 규범이 아니다.")
EFFECT_ORDER = (
    "효력 순서. 무엇이 참인가: 원문(KeyRef가 가리키는 원문·초록) > 검토자 확인 > 작성자 기억. 무엇을 해야 하나: "
    "M0 > 사용자 결정(M1 예외 기록·S 층 덮기 — 기록된 것만 효력) > M1 > 프로젝트 층 S > 상위 층 S > 검토자 제안 > "
    "작성자 판단. 원문은 사실 판단에서만 위에 있으며 행위의 허용(반출·승인 등)을 넓히지 않는다.")

LEVEL_LABEL = {"M0": "[반드시·고정]", "M1": "[반드시]", "S": "[권장]", "MAY": "[해도 된다]", "I": "(참고)"}
_LEVEL_RANK = {"M0": 0, "M1": 1, "S": 2, "MAY": 3, "I": 4}
_PART_RE = {"K": re.compile(r"K-\d{2}"), "PR": re.compile(r"PR-\d{2}"), "G": re.compile(r"G-\d{2}")}
_PART_ORDER = {"K": 0, "PR": 1, "G": 2}
_P0_ALIAS = re.compile(r"P0-\d{2}")


def part_of(rule_id: str) -> str | None:
    """헌장 부 — K·PR·G, 헌장이 아니면 None."""
    for name, rx in _PART_RE.items():
        if rx.fullmatch(rule_id or ""):
            return name
    return None


def label(rec: RuleRecord) -> str:
    """출력 표지(B.1). 금지형 권장은 `[권장·금지]`(std-20)."""
    if rec.level == "S" and computed_polarity(rec) == "must_not":
        return "[권장·금지]"
    return LEVEL_LABEL[rec.level]


def _natural(rule_id: str) -> tuple:
    part = part_of(rule_id)
    head = (0, _PART_ORDER[part]) if part else (1, 0)
    return (*head, *(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", rule_id)))


def _read(core_dir: Path, name: str) -> list[RuleRecord]:
    from techdoc_core.rules.loader import RULES_DIR, read_rule_file

    path = Path(core_dir) / RULES_DIR / name
    if not path.is_file():
        return []
    rows = [RuleRecord(**row) for row in read_rule_file(path) if not row.get("override")]
    return sorted(rows, key=lambda r: _natural(r.id))


def charter_records(core_dir: Path) -> list[RuleRecord]:
    """헌장 17조 — K → PR → G, 번호 순."""
    return _read(core_dir, CHARTER_FILE)


def guidance_records(core_dir: Path) -> list[RuleRecord]:
    return _read(core_dir, GUIDANCE_FILE)


def leading_comment(text: str) -> str:
    """YAML 파일 머리 주석(`# …` 줄들)의 글 — 첫 주석 아닌 줄 앞까지, `#`·한 칸을 뗀 줄들."""
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if not line.startswith("#"):
            break
        out.append(line[1:].removeprefix(" "))
    return "\n".join(out)


def _line(rec: RuleRecord) -> str:
    return f"- `{label(rec)}` **{rec.id}** {rec.statement.strip()}"


def render_charter_block(records: Iterable[RuleRecord]) -> str:
    """헌장 블록 본문(표지 사이) — 정의 문단 + 효력 순서 + 산출물 헌장 K statement(G.3·G.5)."""
    ks = [r for r in records if part_of(r.id) == "K"]
    lines = ["", DEFINITION, "", EFFECT_ORDER, "",
             "**산출물 헌장 K** — 작성·조사·검토·파생 단계에 늘 따른다.", ""]
    lines += [_line(r) for r in ks]
    return "\n".join(lines) + "\n\n"


def render_pr_block(records: Iterable[RuleRecord]) -> str:
    """진행 블록 본문 — 진행 헌장 PR statement(메인 세션·명령·autopilot)."""
    prs = [r for r in records if part_of(r.id) == "PR"]
    lines = ["", "**진행 헌장 PR** — 메인 세션·명령·autopilot이 따른다(작성 서브에이전트가 스스로 할 수 없는 "
             "단계 진입·배포).", ""]
    lines += [_line(r) for r in prs]
    return "\n".join(lines) + "\n\n"


def render_guidance_block(records: Iterable[RuleRecord]) -> str:
    """참고 블록 본문 — 등급 I statement와 까닭 한 줄(규범 아님)."""
    lines = [""]
    for r in records:
        tail = f" {r.rationale.strip()}" if r.rationale.strip() else ""
        lines.append(f"- `{label(r)}` **{r.id}** {r.statement.strip()}{tail}")
    return "\n".join(lines) + "\n\n"


def p0_places(records: Iterable[RuleRecord]) -> dict[str, list[str]]:
    """옛 P0 id → 그 id를 alias로 가진 새 규칙 id(헌장 K·PR·G 먼저, 그다음 번호 순)."""
    out: dict[str, list[str]] = {}
    for r in records:
        for a in r.alias:
            if _P0_ALIAS.fullmatch(a):
                out.setdefault(a, []).append(r.id)
    return {k: sorted(v, key=_natural) for k, v in sorted(out.items())}


def p0_levels(records: Iterable[RuleRecord]) -> dict[str, str]:
    """옛 P0 id → alias로 가리키는 기록 가운데 가장 엄한 등급(M0 > M1 > S > MAY > I)."""
    out: dict[str, str] = {}
    for r in records:
        for a in r.alias:
            if _P0_ALIAS.fullmatch(a) and (a not in out or _LEVEL_RANK[r.level] < _LEVEL_RANK[out[a]]):
                out[a] = r.level
    return out
