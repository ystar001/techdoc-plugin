"""규칙 문구 lint — L10·L11·L12 (v1.12-k6, 설계 B.8 W1·W5~W7·F.3).

- **L10**(W5): statement에 힘 낱말·잴 수 없는 낱말을 쓰지 않는다.
- **L11**(W6): rationale·examples에 규범어(「해야 한다·하지 말·금지·반드시」)를 쓰지 않는다 — 규범은 statement뿐(B.2).
- **L12**(W7·W1 근사): statement 길이 40~120자(빈칸 포함, 시작값 — 출처 없음) · 종결 「~한다 / ~하지 않는다」
  두 꼴(마지막 음절 앞 글자가 받침 ㄴ이거나 「는」) · 의무를 잇는 「그리고·또한·—」 없음.

헌장은 실패, 다른 규칙은 경고로 쓴다(F.3 — 래칫·집행 전환은 k8 `check_rules`). 결정적, LLM 0회.
"""
from __future__ import annotations

from techdoc_core.rules.schema import RuleRecord

__all__ = ["FORCE_WORDS", "NORMATIVE_WORDS", "STATEMENT_MAX", "STATEMENT_MIN", "ending_ok",
           "lint_info", "lint_statement"]

FORCE_WORDS = ("반드시", "절대", "꼭", "되도록", "가급적", "적절히", "충분히", "좋은", "맞는")
NORMATIVE_WORDS = ("해야 한다", "하지 말", "금지", "반드시")
OBLIGATION_JOINERS = ("그리고", "또한", "—")
STATEMENT_MIN, STATEMENT_MAX = 40, 120
_HANGUL_BASE, _JONG_N = 0xAC00, 4   # 받침 ㄴ의 종성 번호


def _has_n_final(ch: str) -> bool:
    code = ord(ch) - _HANGUL_BASE
    return 0 <= code < 11172 and code % 28 == _JONG_N


def ending_ok(statement: str) -> bool:
    """종결이 「~한다 / ~하지 않는다」 꼴인가 — 「다」 앞 글자가 받침 ㄴ(한·쓴·밝힌·된)이거나 「는」(넘는·않는)."""
    s = statement.strip().rstrip(".。").rstrip()
    if len(s) < 2 or not s.endswith("다"):
        return False
    before = s[-2]
    return before == "는" or _has_n_final(before)


def lint_statement(rec: RuleRecord) -> list[str]:
    """L10·L12 — statement 문제 목록(없으면 빈 목록)."""
    s = rec.statement.strip()
    out = [f"L10 {rec.id}: statement에 힘·잴 수 없는 낱말 「{w}」" for w in FORCE_WORDS if w in s]
    n = len(s)
    if not STATEMENT_MIN <= n <= STATEMENT_MAX:
        out.append(f"L12 {rec.id}: statement 길이 {n}자 — {STATEMENT_MIN}~{STATEMENT_MAX}자")
    if not ending_ok(s):
        out.append(f"L12 {rec.id}: statement 종결이 「~한다 / ~하지 않는다」 꼴이 아님")
    out += [f"L12 {rec.id}: 한 의무 — 「{j}」로 의무를 잇지 않는다(W1)" for j in OBLIGATION_JOINERS if j in s]
    return out


def lint_info(rec: RuleRecord) -> list[str]:
    """L11 — rationale·examples 안 규범어 목록(정보 칸은 규범이 아니다)."""
    texts = [("rationale", rec.rationale)]
    if rec.examples is not None:
        texts += [("examples.bad", t) for t in rec.examples.bad]
        texts += [("examples.good", t) for t in rec.examples.good]
    return [f"L11 {rec.id}: {where}에 규범어 「{w}」" for where, t in texts for w in NORMATIVE_WORDS if w in t]
