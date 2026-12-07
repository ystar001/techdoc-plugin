"""기획 승인 도장·낡음·개정 — `plan_gate` (v1.12-p3, 결정 E24).

설계 노트 `docs/superpowers/notes/2026-11-25-planning-first-design.md` 4절 ⑤⑥⑦·5절·6.2·6.3·6.5.
- 승인: V101~V103 막음 0 · 필수 관점 검토 기록·「반드시」 미해결 0 · 입력 8자 = 해시 앞 8자 · 문구 있음 ·
  방식 「직접」만(위임·일괄 없음). 도장은 명시적 승인 명령 경로만 찍는다(에이전트·autopilot 경로 없음).
- 낡음: 지금 해시 ≠ 승인 해시 · parse(기획서.md) ≠ plan.json · derived.json 파일 해시 불일치.
- 개정: 승인판을 history/rev<N>/에 보관, 판 +1, 영향 보고(정렬·결정적), writer_state 무변경.
- 외부 원고 변환(D-4): 게이트 밖이지만 「기획 없음」이 아니라 `plan: external`로 명시.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts import plan_gate as cli
from techdoc_core.plan import parse_plan_md, plan_sha256
from techdoc_core.plan.gate import (
    APPROVAL_SCHEMA,
    PlanApprovalError,
    approve,
    check_gate,
    compute_impact,
    revise,
)
from tests.plan_reviews import write_reviews

PLUGIN = Path(__file__).resolve().parents[1]
FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"


@pytest.fixture(autouse=True)
def _fixed_time(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1764000000")


def _out(tmp_path: Path, text: str | None = None) -> Path:
    out = tmp_path / "out"
    (out / "plan").mkdir(parents=True)
    text = text if text is not None else FIXTURE.read_bytes().decode("utf-8")
    (out / "plan" / "기획서.md").write_bytes(text.encode("utf-8"))  # 줄끝 그대로(LF)
    write_reviews(out)  # 12절과 같은 관점별 검토 파일(p5 리뷰 1차 I3)
    return out


def _md(out: Path) -> Path:
    return out / "plan" / "기획서.md"


def _edit(out: Path, old: str, new: str) -> None:
    p = _md(out)
    text = p.read_bytes().decode("utf-8")
    assert old in text, old
    p.write_bytes(text.replace(old, new, 1).encode("utf-8"))


def _typed(out: Path) -> str:
    return plan_sha256(_md(out))[:8]


def _approve(out: Path, **kw):
    kw.setdefault("typed", _typed(out))
    kw.setdefault("quote", "이 기획대로 진행해 주세요")
    return approve(out, **kw)


def _reason(excinfo) -> str:
    return excinfo.value.reason


# ── 승인 조건 ──

def test_r_plan_approve_requires_complete(tmp_path):
    out = _out(tmp_path)
    _edit(out, "- 목적: 사내 문서 검색 시스템을 새로 들일지 판단할 근거를 한 권으로 모은다.", "- 목적:")
    with pytest.raises(PlanApprovalError) as e:
        _approve(out)
    assert _reason(e) == "incomplete"
    assert "V101" in str(e.value)
    assert not (out / "plan" / "approval.json").exists()


def test_r_plan_approve_complete_writes_stamp(tmp_path):
    out = _out(tmp_path)
    ap = _approve(out)
    data = json.loads((out / "plan" / "approval.json").read_text(encoding="utf-8"))
    sha = plan_sha256(_md(out))
    assert data["schema"] == APPROVAL_SCHEMA == "techdoc-plan-approval/1"
    assert data["plan_sha256"] == sha and data["typed"] == sha[:8]
    assert data["by"] == "user" and data["mode"] == "직접"
    assert data["revision"] == 1 and data["quote"] == "이 기획대로 진행해 주세요"
    assert data["at"].startswith("2025-")  # SOURCE_DATE_EPOCH
    assert ap.plan_sha256 == sha
    # 승인판 사본과 plan.json(파생)
    assert (out / "plan" / "history" / "rev1" / "기획서.md").read_bytes() == _md(out).read_bytes()
    assert (out / "plan" / "plan.json").is_file()
    assert check_gate(out, "research").ok


def test_r_plan_unanswered_question_blocks_approval(tmp_path):
    out = _out(tmp_path)
    _edit(out, "| 발표 시간은 몇 분인가 | 20분 |", "| 발표 시간은 몇 분인가 |  |")
    with pytest.raises(PlanApprovalError) as e:
        _approve(out)
    assert _reason(e) == "incomplete"
    assert not (out / "plan" / "approval.json").exists()


@pytest.mark.parametrize("old,new", [
    ("| 편집자 | 통과 | 0 |", "| 편집자 | 통과 | 2 |"),       # 「반드시」 미해결
    ("| 편집자 | 통과 | 0 |", "| 편집자 | 통과 | ? |"),       # 읽지 못한 수(None) ≠ 0
    ("| 청중 | 통과 | 0 |\n", ""),                           # 덱 형식인데 청중 관점 없음
    ("| 독자 | 통과 | 0 |\n", ""),                           # 필수 관점 없음
])
def test_r_plan_approve_requires_reviews_no_must_open(tmp_path, old, new):
    out = _out(tmp_path)
    _edit(out, old, new)
    with pytest.raises(PlanApprovalError) as e:
        _approve(out)
    assert _reason(e) == "reviews"
    assert not (out / "plan" / "approval.json").exists()


@pytest.mark.parametrize("typed", ["", "0000000", "deadbeef", "x" * 8])
def test_r_plan_approve_wrong_typed_hash_refused(tmp_path, typed):
    out = _out(tmp_path)
    if typed == "deadbeef" and _typed(out) == "deadbeef":  # pragma: no cover — 우연 일치 방지
        typed = "deadbee0"
    with pytest.raises(PlanApprovalError) as e:
        _approve(out, typed=typed)
    assert _reason(e) == "typed"
    assert not (out / "plan" / "approval.json").exists()


def test_r_plan_approve_empty_quote_refused(tmp_path):
    out = _out(tmp_path)
    with pytest.raises(PlanApprovalError) as e:
        _approve(out, quote="   ")
    assert _reason(e) == "quote"


@pytest.mark.parametrize("mode", ["위임", "일괄", "auto", ""])
def test_r_plan_approve_mode_only_direct(tmp_path, mode):
    out = _out(tmp_path)
    with pytest.raises(PlanApprovalError) as e:
        _approve(out, mode=mode)
    assert _reason(e) == "mode"
    assert not (out / "plan" / "approval.json").exists()


def test_r_plan_approve_only_from_explicit_command():
    """도장은 사람이 부르는 승인 명령 경로만 찍는다 — 에이전트·autopilot·다른 명령·지시문에 승인 호출이 없다."""
    allowed = {PLUGIN / "scripts" / "plan_gate.py",
               PLUGIN / "techdoc_core" / "plan" / "gate.py",
               PLUGIN / "commands" / "techdoc-plan-approve.md"}
    pat = re.compile(r"plan_gate\s+approve|plan_gate\.py\s+approve|plan\.gate\s+import[^\n]*\bapprove\b"
                     r"|\bapprove\s*\(")
    hits = []
    for sub in ("commands", "agents", "prompts", "scripts", "techdoc_core", "bundles"):
        for p in sorted((PLUGIN / sub).rglob("*")):
            if p.suffix not in (".py", ".md", ".yaml", ".yml", ".json") or p in allowed:
                continue
            if pat.search(p.read_text(encoding="utf-8", errors="replace")):
                hits.append(str(p.relative_to(PLUGIN)))
    assert hits == []


def test_r_plan_approve_cli_needs_typed_and_quote(tmp_path, capsys):
    out = _out(tmp_path)
    assert cli.main(["approve", "--doc", str(out), "--quote", "좋다"]) == 4  # --typed 없음
    assert cli.main(["approve", "--doc", str(out), "--typed", _typed(out)]) == 4  # --quote 없음
    assert not (out / "plan" / "approval.json").exists()
    assert cli.main(["approve", "--doc", str(out), "--typed", _typed(out), "--quote", "좋다"]) == 0


def test_r_plan_reapprove_without_revise_refused(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    with pytest.raises(PlanApprovalError) as e:
        _approve(out)
    assert _reason(e) == "already_approved"
    _edit(out, "- 톤: 차분하고 믿음직한", "- 톤: 차분하고 든든한")
    with pytest.raises(PlanApprovalError) as e:
        _approve(out)
    assert _reason(e) == "stale"  # 승인 뒤 고친 판은 개정(revise)을 거쳐야 다시 승인


# ── 낡음 ──

def test_r_plan_edit_after_approval_is_stale(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    assert check_gate(out, "write").ok
    _edit(out, "M4: 도입은", "M4: 도입은 ")  # 한 글자(줄 가운데 공백)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "stale")
    assert "/techdoc-plan --revise" in r.next_command


def test_r_plan_trailing_space_and_crlf_not_stale(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    p = _md(out)
    p.write_bytes(p.read_bytes().replace(b"\n", b"  \r\n"))
    assert check_gate(out, "write").ok


def test_r_plan_json_tamper_is_stale(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    pj = out / "plan" / "plan.json"
    data = json.loads(pj.read_text(encoding="utf-8"))
    data["messages"][0]["text"] = "바꿔 친 메시지"
    pj.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    r = check_gate(out, "research")
    assert (r.ok, r.reason) == (False, "stale")
    assert "plan.json" in r.detail
    # plan.json이 없어도 낡음(파생이 사라짐)
    pj.unlink()
    assert check_gate(out, "research").reason == "stale"
    # parse로 다시 만들면 승인된 기획서와 같아 통과
    assert cli.main(["parse", "--doc", str(out)]) == 0
    assert check_gate(out, "research").ok


def test_r_plan_derived_hash_mismatch_is_stale(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    outline = out / "draft_outline.json"
    outline.write_text('{"sections": []}', encoding="utf-8")
    import hashlib
    sha = hashlib.sha256(outline.read_bytes()).hexdigest()
    (out / "plan" / "derived.json").write_text(json.dumps(
        {"schema": "techdoc-plan-derived/1", "plan_sha256": plan_sha256(_md(out)),
         "files": {"draft_outline.json": sha}}), encoding="utf-8")
    assert check_gate(out, "research").ok
    outline.write_text('{"sections": [1]}', encoding="utf-8")  # 손으로 고친 목차
    r = check_gate(out, "research")
    assert (r.ok, r.reason) == (False, "stale")
    assert "draft_outline.json" in r.detail


# ── 개정 ──

def _change_m2_and_c2(out: Path) -> None:
    _edit(out, "M2: 의미 검색은 질문을 바꿔 말해도 같은 문서를 찾는다.",
          "M2: 의미 검색은 질문을 바꿔 말해도 대부분 같은 문서를 찾는다.")
    _edit(out, "| C3-V1 | table | 도입 단계별 할 일과 기간 |", "| C3-V1 | table | 도입 단계별 할 일과 인력 |")


def test_r_plan_revise_keeps_history_and_reports_impact(tmp_path):
    out = _out(tmp_path)
    ws = out / "writer_state.json"
    ws.write_text('{"cards": {"C1": {"status": "done"}}}', encoding="utf-8")
    approved = _md(out).read_bytes()
    _approve(out)
    _change_m2_and_c2(out)
    imp = revise(out, why="비용 자료 범위 조정")
    rev1 = out / "plan" / "history" / "rev1"
    assert (rev1 / "기획서.md").read_bytes() == approved
    assert json.loads((rev1 / "approval.json").read_text(encoding="utf-8"))["revision"] == 1
    data = json.loads((rev1 / "impact.json").read_text(encoding="utf-8"))
    assert data["changed_messages"] == ["M2"]
    assert data["changed_chapters"] == ["C3"]
    assert data["changed_visuals"] == ["C3-V1"]
    assert data["chapters_to_rewrite"] == ["C2", "C3"]  # M2를 맡은 C2 + 바뀐 C3
    assert data["deck_changed"] is False and data["editions_changed"] == []
    assert data["why"] == "비용 자료 범위 조정"
    assert imp.chapters_to_rewrite == ["C2", "C3"]
    # 승인 도장은 history로 옮겨지고, 기획서 판은 2가 된다
    assert not (out / "plan" / "approval.json").exists()
    assert "| 2 |" in _md(out).read_text(encoding="utf-8")
    assert ws.read_text(encoding="utf-8") == '{"cards": {"C1": {"status": "done"}}}'
    r = check_gate(out, "write")  # 판이 올라 옛 판 검토는 낡음 — 관점마다 다시 검토(p5 리뷰 1차 I3)
    assert (r.ok, r.reason) == (False, "incomplete") and "stale review" in r.detail
    write_reviews(out)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "not_approved")


def test_r_plan_revise_requires_approval_and_why(tmp_path):
    out = _out(tmp_path)
    with pytest.raises(PlanApprovalError) as e:
        revise(out, why="x")
    assert _reason(e) == "not_approved"
    _approve(out)
    with pytest.raises(PlanApprovalError) as e:
        revise(out, why=" ")
    assert _reason(e) == "why"


def test_r_plan_revise_then_reapprove_passes(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    _change_m2_and_c2(out)
    revise(out, why="비용 자료 범위 조정")
    write_reviews(out)  # 새 판을 관점마다 다시 검토
    ap = _approve(out)
    assert ap.revision == 2
    r = check_gate(out, "write")
    assert r.ok and r.reason == "ok" and r.plan == "approved"
    assert (out / "plan" / "history" / "rev2" / "기획서.md").is_file()
    assert (out / "plan" / "history" / "rev1" / "impact.json").is_file()


def test_r_plan_impact_deterministic(tmp_path):
    a = _out(tmp_path / "a")
    b = _out(tmp_path / "b")
    for out in (a, b):
        _approve(out)
        _change_m2_and_c2(out)
        _edit(out, "- 깊이: 빼지 않고 쉬운 말로 풀어 쓴다", "- 깊이: 빼지 않고 풀어 쓴다")
        _edit(out, "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |",  # 덱 절 ③ 흐름(E25)
              "| 정리부터 해야 한다 | M4 | A3 | C3 | 6 |")
        revise(out, why="같은 개정")
    ia = (a / "plan" / "history" / "rev1" / "impact.json").read_bytes()
    ib = (b / "plan" / "history" / "rev1" / "impact.json").read_bytes()
    assert ia == ib
    data = json.loads(ia)
    assert data["deck_changed"] is True and data["editions_changed"] == ["general"]
    assert list(data) == sorted(data)
    # 같은 두 판 → 같은 보고, 목록은 정렬
    old = parse_plan_md(FIXTURE.read_text(encoding="utf-8"))
    new = parse_plan_md(_md(a).read_text(encoding="utf-8"))
    assert compute_impact(old, new) == compute_impact(old, new)
    for key in ("changed_messages", "changed_chapters", "changed_visuals", "chapters_to_rewrite"):
        assert data[key] == sorted(data[key])


# ── 단계 요건 ──

def _book_only(out: Path) -> None:
    text = _md(out).read_text(encoding="utf-8")
    text = text.replace("- 종류: book+deck", "- 종류: book")
    text = text.replace("| pptx | general | 배포본 |\n", "")
    text = text.replace("| 청중 | 통과 | 0 |\n", "")
    text = text[:text.index("## 14. 덱 기획")] + text[text.index("## 15. 판 기획"):]
    text = text.replace("## 15. 판 기획", "## 14. 판 기획")
    _md(out).write_text(text, encoding="utf-8")


def test_r_plan_stage_requirements(tmp_path):
    out = _out(tmp_path)
    _approve(out)
    assert check_gate(out, "deck").ok
    assert check_gate(out, "edition", level="general").ok
    r = check_gate(out, "edition", level="summary")
    assert (r.ok, r.reason) == (False, "stage_requirement") and "summary" in r.detail
    assert check_gate(out, "edition").reason == "stage_requirement"  # 수준 없음
    assert check_gate(out, "render", formats=("webbook", "pdf")).ok
    r = check_gate(out, "render", formats=("webbook", "web_deck"))
    assert (r.ok, r.reason) == (False, "stage_requirement") and "web_deck" in r.detail
    # 덱 절 없는 책 기획 → 덱 단계 거부
    book = _out(tmp_path / "book")
    _book_only(book)
    _approve(book)
    assert check_gate(book, "research").ok
    r = check_gate(book, "deck")
    assert (r.ok, r.reason) == (False, "stage_requirement")
    assert "/techdoc-plan --revise" in r.next_command


def test_r_plan_unknown_stage_is_error(tmp_path):
    out = _out(tmp_path)
    with pytest.raises(ValueError):
        check_gate(out, "publish")


def test_r_plan_gate_reasons_before_approval(tmp_path):
    empty = tmp_path / "empty"
    (empty / "plan").mkdir(parents=True)
    (empty / "writer_state.json").write_text("{}", encoding="utf-8")
    r = check_gate(empty, "write")
    assert (r.ok, r.reason) == (False, "no_plan")
    assert "--from-existing" in r.next_command
    out = _out(tmp_path)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "not_approved")
    assert "/techdoc-plan-approve" in r.next_command
    assert _typed(out) not in r.next_command  # 리뷰 1차 I2 — 기계용 출력에 승인 토큰 없음
    _edit(out, "- 톤: 차분하고 믿음직한", "- 톤: 미정")
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "incomplete")


# ── 외부 원고 변환(D-4) ──

def test_r_plan_external_conversion_is_explicit_state(tmp_path):
    ext = tmp_path / "series_cards"
    ext.mkdir()
    (ext / "A01.json").write_text("{}", encoding="utf-8")
    r = check_gate(ext, "render", formats=("webbook",))
    assert r.ok and r.reason == "external" and r.plan == "external"
    assert r.to_dict()["plan"] == "external"
    # 작업 단계는 외부 판정을 쓰지 않는다 — 기획 없음
    assert check_gate(ext, "research").reason == "no_plan"
    # 기획 흔적 없는 기존 원고(writer_state·draft_outline)는 외부가 아니라 legacy(변환만 통과 — p4 리뷰 1차),
    # 기획 흔적이 있는 plan/이 생기면 게이트 적용
    for marker in ("writer_state.json", "draft_outline.json"):
        d = tmp_path / marker.replace(".", "_")
        d.mkdir()
        (d / marker).write_text("{}", encoding="utf-8")
        assert check_gate(d, "render", formats=("webbook",)).reason == "legacy"
        (d / "plan" / "reviews").mkdir(parents=True)
        assert check_gate(d, "render", formats=("webbook",)).reason == "no_plan"


# ── CLI ──

def test_r_plan_check_exit_codes(tmp_path, capsys):
    missing = tmp_path / "proj"
    (missing / "plan").mkdir(parents=True)
    assert cli.main(["check", "--doc", str(missing), "--stage", "write"]) == 2
    out = _out(tmp_path)
    assert cli.main(["check", "--doc", str(out), "--stage", "write"]) == 1
    capsys.readouterr()
    assert cli.main(["check", "--doc", str(out), "--stage", "write", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "not_approved"
    assert cli.main(["approve", "--doc", str(out), "--typed", _typed(out), "--quote", "진행"]) == 0
    capsys.readouterr()
    assert cli.main(["check", "--doc", str(out), "--stage", "write"]) == 0
    assert cli.main(["check", "--doc", str(out), "--stage", "render", "--formats", "web_deck"]) == 1
    _edit(out, "M4: 도입은", "M4: 도입은 ")
    capsys.readouterr()
    assert cli.main(["check", "--doc", str(out), "--stage", "write"]) == 1
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert len(lines) == 2 and "stale" in lines[0] and lines[1].startswith("다음:")
    assert cli.main(["status", "--doc", str(out)]) == 1
    assert cli.main(["check", "--doc", str(out), "--stage", "nope"]) == 4
    (out / "techdoc.project.yaml").write_text("kind: [", encoding="utf-8")
    assert cli.main(["check", "--doc", str(out), "--stage", "write"]) == 4
    assert cli.main(["parse", "--doc", str(missing)]) == 2


def test_r_plan_revise_keeps_crlf_line_endings(tmp_path):
    out = _out(tmp_path)
    p = _md(out)
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
    _approve(out)
    revise(out, why="줄끝 확인")
    raw = p.read_bytes()
    assert b"| 2 |" in raw and raw.count(b"\n") == raw.count(b"\r\n")


# ── 리뷰 1차 ──

def _stamp(out: Path, **over) -> None:
    sha = plan_sha256(_md(out))
    data = {"schema": APPROVAL_SCHEMA, "revision": 1, "plan_sha256": sha, "typed": sha[:8],
            "by": "user", "mode": "직접", "at": "2025-11-24T16:00:00Z", "quote": "좋다"}
    data.update(over)
    (out / "plan" / "approval.json").write_text(json.dumps(data, ensure_ascii=False),
                                                encoding="utf-8")
    cli.main(["parse", "--doc", str(out)])


def test_r_plan_handwritten_stamp_never_overrides_completeness(tmp_path):
    """I1 — 손으로 쓴 도장이 있어도 V101~V103 막음이면 막는다(재현: 빈 목적 + 최소 approval.json)."""
    out = _out(tmp_path)
    _edit(out, "- 목적: 사내 문서 검색 시스템을 새로 들일지 판단할 근거를 한 권으로 모은다.", "- 목적:")
    _stamp(out)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "incomplete")
    # 검토 「반드시」 미해결도 도장이 덮지 못한다
    rv = _out(tmp_path / "rv")
    _edit(rv, "| 편집자 | 통과 | 0 |", "| 편집자 | 통과 | 1 |")
    _stamp(rv)
    assert check_gate(rv, "write").reason == "incomplete"


@pytest.mark.parametrize("over", [
    {"typed": "00000000"}, {"quote": ""}, {"quote": "  "}, {"at": "어제"}, {"at": ""},
    {"by": "agent"}, {"mode": "위임"}, {"revision": "1"}, {"schema": "x"},
])
def test_r_plan_handwritten_stamp_fields_validated(tmp_path, over):
    """I1 — 도장 칸(typed = 해시 앞 8자·문구·ISO 시각·by·mode·판) 검사. 틀리면 승인 없음으로."""
    out = _out(tmp_path)
    _stamp(out, **over)
    r = check_gate(out, "write")
    assert (r.ok, r.reason) == (False, "not_approved")
    assert "승인 도장" in r.detail


def test_r_plan_token_not_in_machine_output(tmp_path, capsys):
    """I2 — 승인 토큰(해시 앞 8자)은 기계용 next_command·JSON·check/status/parse 출력에 없다.
    사람에게 보이는 `show-token`만 토큰을 보인다."""
    out = _out(tmp_path)
    tok = _typed(out)
    r = check_gate(out, "write")
    assert tok not in json.dumps(r.to_dict(), ensure_ascii=False)
    for argv in (["check", "--doc", str(out), "--stage", "write"],
                 ["check", "--doc", str(out), "--stage", "write", "--json"],
                 ["status", "--doc", str(out)], ["status", "--doc", str(out), "--json"],
                 ["parse", "--doc", str(out)], ["parse", "--doc", str(out), "--json"]):
        capsys.readouterr()
        cli.main(argv)
        cap = capsys.readouterr()
        assert tok not in cap.out + cap.err, argv
    capsys.readouterr()
    assert cli.main(["show-token", "--doc", str(out)]) == 0
    shown = capsys.readouterr().out
    assert tok in shown and "사내 문서 검색 시스템 기술보고서" in shown


def test_r_plan_p0_agent_never_runs_approve():
    """I2 — P0 본체에 「승인 명령(approve)을 에이전트가 직접 실행하지 않는다」(출처 결정 E24)."""
    import yaml
    text = "승인 명령(approve)을 에이전트가 직접 실행하지 않는다"
    data = yaml.safe_load((PLUGIN / "bundles" / "core" / "principles.yaml").read_text(encoding="utf-8"))
    hits = [i for i in data["items"] if text in i["text"]]
    assert len(hits) == 1 and hits[0]["kind"] == "must_not" and "결정 E24" in hits[0]["source"]
    md = (PLUGIN / "prompts" / "_shared" / "principles.md").read_text(encoding="utf-8")
    # v1.13 k11: P0 블록 대신 새 자리 PR-01(진행 헌장)이 principles.md 진행 블록에
    assert "**PR-01** 에이전트는 사용자 전용 승인 명령" in md


def _derived(out: Path, files: dict, sha="__plan__") -> None:
    (out / "plan" / "derived.json").write_text(json.dumps(
        {"schema": "techdoc-plan-derived/1",
         "plan_sha256": plan_sha256(_md(out)) if sha == "__plan__" else sha, "files": files}),
        encoding="utf-8")


def test_r_plan_derived_missing_or_unbound_is_stale(tmp_path):
    """I3 — 파생 목차가 있는데 derived.json이 없거나, 목록에 없거나, plan_sha256이 비면 낡음."""
    import hashlib
    out = _out(tmp_path)
    _approve(out)
    outline = out / "draft_outline.json"
    outline.write_text('{"sections": []}', encoding="utf-8")
    sha = hashlib.sha256(outline.read_bytes()).hexdigest()
    r = check_gate(out, "research")
    assert (r.ok, r.reason) == (False, "stale") and "draft_outline.json" in r.detail
    _derived(out, {"draft_outline.json": sha}, sha=None)
    assert check_gate(out, "research").reason == "stale"
    _derived(out, {})
    assert check_gate(out, "research").reason == "stale"
    _derived(out, {"draft_outline.json": sha})
    assert check_gate(out, "research").ok


def test_r_plan_project_walk_up(tmp_path):
    """I4 — 위로 프로젝트 경계(techdoc.project.yaml·.git)까지 흔적과 기획서를 찾는다."""
    out = _out(tmp_path / "p1")
    part = out / "cards" / "PartA"
    part.mkdir(parents=True)
    (out / "writer_state.json").write_text("{}", encoding="utf-8")
    # 기획서는 있으나 승인 전 → 카드 하위 폴더에서도 같은 기획서를 찾는다(외부 아님)
    r = check_gate(part, "render", formats=("webbook",))
    assert (r.ok, r.reason) == (False, "not_approved")
    _approve(out)
    r = check_gate(out / "cards", "render", formats=("webbook",))
    assert r.ok and r.plan == "approved" and Path(r.doc) == out
    # 기획서 없는 프로젝트(조상에 writer_state) 깊은 폴더 → legacy(변환)·막음(내용)
    legacy = tmp_path / "p2" / "out"
    deep = legacy / "cards" / "PartA"
    deep.mkdir(parents=True)
    (legacy / "writer_state.json").write_text("{}", encoding="utf-8")
    # 리뷰 1차(p4): 변환은 legacy로 통과, 내용 단계는 막음
    assert check_gate(deep, "render", formats=("webbook",)).reason == "legacy"
    assert check_gate(deep, "write").reason == "no_plan"
    # 경계 위의 흔적은 보지 않는다
    outer = tmp_path / "p3"
    proj = outer / "proj"
    (proj / "cards").mkdir(parents=True)
    (outer / "writer_state.json").write_text("{}", encoding="utf-8")
    (proj / "techdoc.project.yaml").write_text("kind: tech_report\n", encoding="utf-8")
    assert check_gate(proj / "cards", "render", formats=("webbook",)).reason == "external"
    # 명시 루트 — 그 위로 올라가지 않음
    (outer / "x" / "c").mkdir(parents=True)
    assert check_gate(outer / "x" / "c", "render", formats=("webbook",)).reason == "legacy"
    assert check_gate(outer / "x" / "c", "render", formats=("webbook",),
                      project=outer / "x").reason == "external"
    # 흔적이 어디에도 없는 복사본 카드 폴더는 외부
    copy = tmp_path / "p4" / "copied" / "cards"
    copy.mkdir(parents=True)
    assert check_gate(copy, "render", formats=("webbook",)).plan == "external"


def test_r_plan_render_formats_required_and_mapped(tmp_path):
    """I5 — 렌더는 형식이 필수, 렌더 형식 이름 → 기획서 매체 표 하나(FORMAT_MEDIA)."""
    from techdoc_core.plan.gate import FORMAT_MEDIA, plan_media_for
    out = _out(tmp_path)
    _approve(out)
    r = check_gate(out, "render")
    assert (r.ok, r.reason) == (False, "stage_requirement")
    assert check_gate(out, "render", formats=("html", "pdf")).ok
    assert check_gate(out, "render", formats=("docx", "md")).ok  # 책 매체가 있으면
    assert check_gate(out, "deck", formats=("pptx",)).ok
    r = check_gate(out, "deck", formats=("web-deck",))
    assert r.reason == "stage_requirement" and "web_deck" in r.detail
    assert check_gate(out, "render", formats=("xyz",)).reason == "stage_requirement"
    assert plan_media_for("html") == ("webbook",) and plan_media_for("web-deck") == ("web_deck",)
    assert set(FORMAT_MEDIA["docx"]) == {"webbook", "pdf"}


def test_r_plan_edition_expert_is_original(tmp_path):
    """M6 — expert는 원본: 2절 수준에 expert가 있으면 통과, 없으면 「판 단계 대상 아님」."""
    out = _out(tmp_path)
    _approve(out)
    assert check_gate(out, "edition", level="expert").ok
    gen = _out(tmp_path / "g")
    _edit(gen, "| 정보시스템 담당자 | 검색 엔진 운영 경험 | expert |\n", "")
    _edit(gen, "| webbook | expert, general | 원본 |", "| webbook | general | 원본 |")
    _edit(gen, "| pdf | expert | 원본, 배포본 |", "| pdf | general | 원본, 배포본 |")
    _approve(gen)
    r = check_gate(gen, "edition", level="expert")
    assert r.reason == "stage_requirement" and "원본" in r.detail


def test_r_plan_corrupt_stamp_is_not_dead_end(tmp_path):
    """M7 — 읽지 못하는 도장은 승인 없음 + 경고, 다시 승인하면 옛 파일을 history로 비켜 둔다."""
    out = _out(tmp_path)
    (out / "plan" / "approval.json").write_text("{깨짐", encoding="utf-8")
    r = check_gate(out, "write")
    assert r.reason == "not_approved" and "읽지 못" in r.detail
    ap = _approve(out)
    assert ap.notes and "비켜" in ap.notes[0]
    assert "notes" not in json.loads((out / "plan" / "approval.json").read_text(encoding="utf-8"))
    assert list((out / "plan" / "history").glob("corrupt-approval-*.json"))
    assert check_gate(out, "write").ok


def test_r_plan_hash_single_trailing_newline(tmp_path):
    """M8 — 파일 끝 줄바꿈 하나 있고 없음은 같은 해시(편집기 차이), 빈 줄을 더하면 다른 해시."""
    out = _out(tmp_path)
    _approve(out)
    p = _md(out)
    raw = p.read_bytes()
    assert raw.endswith(b"\n")
    p.write_bytes(raw.rstrip(b"\n"))
    assert check_gate(out, "write").ok
    p.write_bytes(raw + b"\n")
    assert check_gate(out, "write").reason == "stale"
