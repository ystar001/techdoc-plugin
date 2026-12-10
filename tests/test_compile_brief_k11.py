"""k11(+k10·s1) — 단계별 규칙 묶음(brief) compile·전달 영수증·PLG-brief (v1.13 Task 2, 설계 G.2~G.6).

- `compile_brief(output_dir, stage)` — 그 단계의 주입 규칙(`scope.stages ∋ stage` ∧ `achieve`에 inject)과 헌장 K를
  파일 하나로 낸다. 같은 규칙 묶음이면 같은 파일(병렬 writer 셋이 같은 brief) · 원장과 무관한 고정 순서 ·
  단계 블록 예산을 넘으면 자르지 않고 「집행」 S부터 점검만으로 옮김(헌장·M0·M1은 늘 실음).
- 영수증 `brief_receipts.jsonl` — 모르는 brief_id는 종료 1. 게이트 `PLG-brief`는 경고만(막지 않음).
- 지시문 틀의 규칙 자리 `<!-- techdoc:rules stage=… -->`, 복사 문단 정리, principles.md 블록 예산.

고정물 `tests/fixtures/writing_v113/`은 공개 주제어와 지어낸 가상 KeyRef로 만든 합성 자료다(측정에도 쓴다).
"""
from __future__ import annotations

import dataclasses
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from scripts import check_prompts as cp
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import exit_code, run_qc
from techdoc_core.qc.registry import REGISTRY, sample_model
from techdoc_core.rules import charter as ch
from techdoc_core.rules.compile import (
    STAGE_BLOCK_MAX,
    STAGES,
    UnknownBriefError,
    brief_id_of,
    compile_brief,
    load_brief_inputs,
    read_compile_log,
    read_receipts,
    record_receipt,
)
from techdoc_core.rules.loader import load_rule_set
from techdoc_core.rules.status import StatusContext

PLUGIN = Path(__file__).resolve().parents[1]
FIXTURE = PLUGIN / "tests" / "fixtures" / "writing_v113"
CORE = PLUGIN / "bundles" / "core"
PROMPTS = PLUGIN / "prompts"
CARD = {"card_id": "1.1", "sections": {"s1": {"title": "측정 원리", "body": "센서는 흙의 물을 잰다 [REF-001]."}}}


def _out(tmp_path: Path, name: str = "out") -> Path:
    out = tmp_path / name
    shutil.copytree(FIXTURE, out)
    return out


def _body(path: Path) -> str:
    """brief 파일 글에서 brief_id 줄만 뺀 것 — 해시·바이트 비교 대상."""
    return "".join(ln for ln in path.read_text(encoding="utf-8").splitlines(keepends=True)
                   if not ln.startswith("brief_id:"))


def _core_copy(tmp_path: Path, name: str = "core") -> Path:
    dst = tmp_path / name
    shutil.copytree(CORE, dst)
    return dst


def _brief_text(res) -> str:
    return res.path.read_text(encoding="utf-8")


# ── 고정물 ──

def test_k11_fixture_is_synthetic_and_complete():
    """측정용 고정물 — 기획서·KeyRef 4건 이상·빈 cards, 모든 KeyRef가 가상 자료임을 밝힌다."""
    assert (FIXTURE / "plan" / "기획서.md").is_file()
    assert (FIXTURE / "final_outline.json").is_file()
    refs = sorted((FIXTURE / "KeyRef").glob("REF-*.md"))
    assert len(refs) >= 4
    for p in refs:
        assert "가상" in p.read_text(encoding="utf-8"), p.name
    assert not list((FIXTURE / "cards").glob("*_card.json"))
    outline = json.loads((FIXTURE / "final_outline.json").read_text(encoding="utf-8"))
    assert sum("카드 1." in s for sec in outline["sections"] for s in sec["subtopics"]) == 4


# ── compile ──

def test_k11_compile_once_per_run(tmp_path):
    out = _out(tmp_path)
    a = compile_brief(out, "write")
    b = compile_brief(out, "write")
    assert a.path == b.path and a.hash8 == b.hash8 and a.brief_id == b.brief_id
    assert a.path.name == f"write.{a.hash8}.md"
    assert a.path.parent == out / ".techdoc" / "briefs"
    assert re.fullmatch(r"[0-9a-z]{8}", a.brief_id)
    assert brief_id_of(a.path) == a.brief_id
    log = read_compile_log(out)
    assert len(log) == 1
    row = log[0]
    assert {"time", "stage", "perspective", "hash", "brief_id", "injected", "check_only"} <= set(row)
    assert row["brief_id"] == a.brief_id and row["hash"] == a.hash8 and row["stage"] == "write"
    # brief_id는 파일 이름·해시 계산 밖 — 글에는 한 번
    assert _brief_text(a).count(a.brief_id) == 1
    # 관점이 다르면 다른 파일
    r1 = compile_brief(out, "review", perspective="문장")
    assert r1.path.name == f"review.문장.{r1.hash8}.md"


def test_k11_order_independent_of_ledger(tmp_path):
    """규칙 파일 행 순서를 섞어도 brief 글은 같은 바이트(brief_id 줄 제외)."""
    c1 = _core_copy(tmp_path, "c1")
    c2 = _core_copy(tmp_path, "c2")
    rng = random.Random(11)
    for p in sorted((c2 / "rules").glob("*.yaml")):
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        rng.shuffle(data["rules"])
        p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    a = compile_brief(_out(tmp_path, "o1"), "write", layers=[("core", c1)])
    b = compile_brief(_out(tmp_path, "o2"), "write", layers=[("core", c2)])
    assert a.hash8 == b.hash8 and a.injected == b.injected and a.check_only == b.check_only
    assert _body(a.path) == _body(b.path)


def test_k11_write_brief_has_core_rules(tmp_path):
    """write 단계 brief — 도표 설명(QF-007~009)·약어 첫 풀이(QE-103)·요약의 조건 보존(QC-108)·제작 용어(Q5-002)·
    헌장 K와 세 물음 절."""
    res = compile_brief(_out(tmp_path), "write")
    text = _brief_text(res)
    for rid in ("QF-007", "QF-008", "QF-009", "QE-103", "QC-108", "Q5-002"):
        assert rid in res.injected, rid
        assert re.search(rf"^- `\[[^]]+\]` \*\*{re.escape(rid)}\*\* ", text, re.M), rid
    for k in ("K-01", "K-02", "K-03", "K-04", "K-05", "K-06", "K-07", "K-08"):
        assert k in res.injected and f"**{k}**" in text, k
    assert "PR-01" not in res.injected and "G-01" not in res.injected  # 진행·운영 헌장은 작성자에 주입 안 함
    assert "## 세 물음" in text
    for q in ("Q-S1", "Q-E1", "Q-A1"):
        assert q in text, q
    # M1은 나쁜 예 한 줄
    assert re.search(r"\*\*QF-007\*\*.*\n\s+- 나쁜 예: ", text)
    # 문턱 토큰은 값으로(본체 기본 「장」)
    qe = next(ln for ln in text.splitlines() if "**QE-103**" in ln)
    assert "장" in qe and "tok.terms.first_gloss_unit" in qe
    # 점검만 목록 — 단계 범위인데 주입 수단이 없는 규칙
    assert "점검만" in text and res.check_only
    assert not set(res.check_only) & set(res.injected)
    # 머리에 해시·주입 id·점검만 id
    head = text.split("\n## ", 1)[0]
    assert res.hash8 in head and "QF-007" in head
    # 예산 안
    assert not res.over_budget


def test_k11_write_brief_carries_figure_markers(tmp_path):
    """리뷰 Fix 1 — 지운 도표 설명 복사 문단의 표지가 write brief에 닿는다: 셈하기 서두(열·행 개수 세기) ·
    틀 문장 그대로 찍기(「이 표가 답하는 물음은」) · 쓸 것의 정의(그림·표가 답하는 물음과 그 뜻). M0·M1은 나쁜 예를
    모두(최대 3줄), S·MAY는 첫 줄. 단계 블록은 예산 안."""
    res = compile_brief(_out(tmp_path), "write")
    text = _brief_text(res)
    assert "다섯 개의 열과 네 개의 행" in text          # 셈하기 서두
    assert "이 표가 답하는 물음은" in text              # 틀 문장 그대로 찍기
    q8 = text.split("**QF-008**", 1)[1].split("\n- `", 1)[0]
    assert "답하는 물음과 그 뜻" in q8                  # QF-008 줄 아래 정의
    q7 = text.split("**QF-007**", 1)[1].split("\n- `", 1)[0]
    assert q7.count("나쁜 예:") == 3
    block = text.split("## 이 단계 규칙", 1)[1].split("\n## ", 1)[0]
    assert len(block) <= STAGE_BLOCK_MAX and not res.over_budget


def test_k11_write_brief_carries_count_and_caption_repeat(tmp_path):
    """Fix round 2 — 주입 뒤 측정에서 새로 나온 두 꼴(항목 수 세기 서두·캡션 되풀이)이 QF-007 나쁜 예(3줄 안)에."""
    text = _brief_text(compile_brief(_out(tmp_path), "write"))
    q7 = text.split("**QF-007**", 1)[1].split("\n- `", 1)[0]
    assert q7.count("나쁜 예:") == 3
    assert "참여 기관은 두 곳이다" in q7            # 항목 수 세기 서두
    assert "자료에 나온 기관과 역할이다" in q7       # 캡션 되풀이(「표 N은 …이다」)


def test_k11_card_prompts_point_to_brief_near_figures():
    """Fix round 2 — 카드·별첨 지시문의 도표 자리에 brief를 가리키는 한 줄(무엇을 쓰고 무엇을 하지 않나). 규칙
    statement 원문 복사는 금지."""
    statement = "도표를 설명하는 글은 도표의 짜임·읽는 법·값을 글로 옮기지 않는다"
    for name in ("tech_card", "project_card", "product_card", "appendix_tech", "appendix_project"):
        t = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
        assert statement not in t, name
        line = next((ln for ln in t.splitlines() if "brief의 QF-007~009" in ln), "")
        for must in ("답하는 물음과 뜻", "항목 수 세기", "캡션 되풀이", "칸 값 옮기기"):
            assert must in line, (name, must)


# 계산한 값의 근거를 REF 번호를 드러내는 괄호로 적게 하는 지시(「REF-012 값에서 환산」 꼴)
_BARE_REF_INSTRUCTION = re.compile(r"REF-[0-9x]{3,4}\s*값에서")


def test_k11_no_bare_ref_derivation_instruction():
    """Fix round 2 — 유도 표기는 「(두 값에서 셈함) [REF-xxx].」 꼴로 — REF 번호를 괄호 속 낱글로 드러내라는 지시가
    없다(렌더러가 바꾸는 인용 꼴 [REF-xxx]만)."""
    files = [*PROMPTS.glob("*.md"), *(PROMPTS / "_shared").glob("*.md"), *(PROMPTS / "briefs").glob("*.md"),
             *(PLUGIN / "agents").glob("*.md"), *(PLUGIN / "commands").glob("*.md"),
             *(CORE / "rules").glob("*.yaml")]
    hits = [p.name for p in files if _BARE_REF_INSTRUCTION.search(p.read_text(encoding="utf-8"))]
    assert hits == []
    cr = (PROMPTS / "_shared" / "citation_rules.md").read_text(encoding="utf-8")
    assert "셈함) [REF-" in cr


def test_k11_v87_flags_bare_ref_outside_citation():
    """Fix round 2 — V87이 독자 글의 인용 꼴 밖 「REF-숫자」를 알림 지적(경고)으로 잡는다. [REF-xxx]·[REF-001, REF-002]는
    인용 꼴이라 잡지 않는다."""
    from techdoc_core.qc.registry import ADVISORY_KIND

    def run(body: str):
        return REGISTRY["V87"](sample_model(cards={"1.1": {"sections": {"s1": {"title": "값", "body": body}}}}))

    out = run("값은 약 7분의 1이다(REF-003 값에서 계산).\n")
    hits = [f for f in out.findings if "REF-003" in f.msg]
    assert len(hits) == 1 and hits[0].kind == ADVISORY_KIND
    assert not [f for f in run("값은 약 7분의 1이다(두 값에서 셈함) [REF-003].\n").findings if "REF" in f.msg]
    assert not [f for f in run("두 연구가 같은 값을 냈다 [REF-001, REF-002].\n").findings if "REF" in f.msg]
    tree = REGISTRY["V87"](sample_model(tree={"a.md": "값은 REF-012에서 환산했다.\n"}))
    assert [f for f in tree.findings if "REF-012" in f.msg]


@pytest.mark.parametrize("line", [
    "REF-012(제1차 기본계획, 18쪽): 계획은 세 축을 둔다.",            # 출처 설명 — 번호 바로 뒤 괄호
    "    REF-007(Kim 외, 2020년) 제1장: 값은 둘이다.",                 # 들여 쓴 상자 안 같은 꼴
    "REF-023은 두 값을 견주었다.",                                      # 서술형 — 주어 자리
    "두 해의 값을 견주었다(REF-001).",                                  # 괄호를 다 차지한 맨 번호
    "두 해의 값을 견주었다(REF-001, p. 3).",                            # 괄호 안 번호 + 쪽 위치
    "두 해의 값을 견주었다(REF-001; REF-003).",                         # 괄호 안 목록(리뷰 M-1)
    "두 해(REF-001, REF-003)의 값을 견주었다.",                         # 괄호 안 쉼표 목록(리뷰 M-1)
    "REF-001·003은 두 값을 견주었다.",                                  # 줄여 쓴 목록 서술형(리뷰 M-1)
    "REF-001~003은 두 값을 견주었다.",                                  # 범위 서술형(리뷰 M-1)
    "| 수량 | 생산량 감소 | REF-039 |",                                 # 표 근거 칸 — 칸 전체가 번호뿐
    "| 품질 | 등급 하락 | REF-570·REF-1572 |",                          # 표 근거 칸 — 목록
    "| 안보 | 동시 감산 | REF-031, REF-037 |",
])
def test_v87_bare_ref_skips_reader_citation_forms(line):
    """v1.13 판 끝 대표 회귀 — 렌더러(`renderers.cite`)가 독자 표기로 바꾸고 citation_rules가 허용하는 맨 번호 꼴
    (출처 설명·서술형·괄호 안, 목록·범위 포함)은 원고 인용 문법 위반이 아니다. 판정은 렌더러 `_scan`과 같다.
    유도 표기 낱글(「(REF-003 값에서 계산)」·「REF-012에서 환산」)만 잡는다."""
    out = REGISTRY["V87"](sample_model(tree={"a.md": line + "\n"}))
    assert not [f for f in out.findings if "bare_ref" in f.msg]


def test_v87_bare_ref_table_cell_prose_still_flagged():
    """표 칸 안이라도 번호 뒤에 글이 이어지는 유도 표기 낱글은 잡는다(칸 전체가 번호뿐일 때만 인용)."""
    out = REGISTRY["V87"](sample_model(tree={"a.md": "| 값 | 7분의 1(REF-003 값에서 계산) |\n"}))
    assert [f for f in out.findings if "bare_ref" in f.msg]


def test_k11_existing_brief_restores_missing_log(tmp_path):
    """리뷰 Fix 3 — 같은 해시 brief가 있는데 compile_log에 그 id가 없으면(기록이 지워짐) 한 줄 덧붙인다 — 영수증이
    영구히 「모르는 brief_id」가 되지 않게."""
    out = _out(tmp_path)
    a = compile_brief(out, "write")
    (out / ".techdoc" / "compile_log.jsonl").unlink()
    b = compile_brief(out, "write")
    assert b.brief_id == a.brief_id
    log = read_compile_log(out)
    assert [r["brief_id"] for r in log] == [a.brief_id]
    compile_brief(out, "write")
    assert len(read_compile_log(out)) == 1
    record_receipt(out, target="1.1", stage="write", brief_id=a.brief_id)


def test_k11_receipt_stage_must_match_log(tmp_path):
    """리뷰 Fix 5 — 영수증의 단계가 compile 기록의 단계와 다르면 거부(CLI 종료 1)."""
    out = _out(tmp_path)
    res = compile_brief(out, "write")
    with pytest.raises(UnknownBriefError):
        record_receipt(out, target="1.1", stage="review", brief_id=res.brief_id)
    bad = _cli("--receipt", "--run", str(out), "--target", "1.1", "--stage", "enrich", "--brief-id", res.brief_id)
    assert bad.returncode == 1 and "단계" in (bad.stdout + bad.stderr)
    assert read_receipts(out) == []


def _rule(rid: str, level: str, statement: str, *, gate: str = "VX") -> dict:
    row = {
        "id": rid, "title": f"합성 {rid}", "level": level, "statement": statement,
        "rationale": "합성 시험 규칙이다.",
        "scope": {"layer": "core", "areas": ["J"], "stages": ["write"]},
        "core": ["품질"],
        "achieve": [{"means": "inject", "stage": "write"}],
        "check": [{"means": "gate", "ref": gate, "action": "막음"}],
        "effective": {"since": "1.12.0", "grace_until": None},
        "lifecycle": {"status": "active", "since": "1.12.0"},
        "history": [{"date": "2026-12-07", "change": "합성", "origin": ["k11"], "decided_by": "사용자"}],
    }
    if level in ("M0", "M1"):
        row.update({
            "examples": {"bad": [f"{rid} 나쁜 예 문장이다."], "good": [f"{rid} 좋은 예 문장이다."]},
            "exceptions": {"deviation": "record" if level == "M1" else "forbidden", "allowed_when": ""},
            "review_by": {"release": "1.14.0", "trigger": "합성"},
            "tests": ["tests/test_compile_brief_k11.py"],
        })
    return row


def _synthetic_core(tmp_path: Path, rows: list[dict]) -> Path:
    core = tmp_path / "syn_core"
    (core / "rules").mkdir(parents=True)
    for name in ("charter.yaml", "guidance.yaml"):
        shutil.copyfile(CORE / "rules" / name, core / "rules" / name)
    head = {"schema": "techdoc-rule/2", "owner": "합성", "rules": rows}
    (core / "rules" / "J.yaml").write_text(yaml.safe_dump(head, allow_unicode=True, sort_keys=False),
                                           encoding="utf-8")
    return core


_ENFORCED = StatusContext(gate_levels={"VX": "막음", "VW": "경고"},
                          example_blocks=lambda rec, c: True)


def _long(n: int, tag: str) -> str:
    return f"{tag} " + "합성 규칙 문장은 길이를 채우려고 같은 말을 되풀이한다 " * n + "쓰지 않는다."


def test_k11_budget_moves_enforced_S_to_check_only(tmp_path):  # noqa: N802 — 이름은 지시서 그대로
    """단계 블록이 6,000자를 넘으면 「집행」 S부터 점검만으로 옮기고, 헌장·M1은 남기며 글을 자르지 않는다."""
    rows = [_rule("QJ-101", "M1", _long(4, "엠원 하나는")), _rule("QJ-102", "M1", _long(4, "엠원 둘은"))]
    rows += [_rule(f"QJ-2{i:02d}", "S", _long(6, f"권장 {i}번은")) for i in range(40)]
    rows.append(_rule("QJ-301", "S", _long(2, "경고만 권장은"), gate="VW"))  # 집행 아님 — 옮기지 않음
    core = _synthetic_core(tmp_path, rows)
    res = compile_brief(_out(tmp_path), "write", layers=[("core", core)], status_ctx=_ENFORCED)
    text = _brief_text(res)
    assert {"QJ-101", "QJ-102", "QJ-301"} <= set(res.injected)
    assert {f"K-0{i}" for i in range(1, 9)} <= set(res.injected)
    moved = [r for r in res.check_only if r.startswith("QJ-2")]
    assert moved, res.check_only
    assert not res.over_budget
    stage_block = text.split("## 이 단계 규칙", 1)[1].split("\n## ", 1)[0]
    assert len(stage_block) <= STAGE_BLOCK_MAX
    assert re.search(rf"qc가 잡는 규칙 {len(moved)}건: .*{moved[0]}", text)
    # 자르지 않음 — 실은 규칙은 statement 전문, 옮긴 규칙은 글에 statement가 없다(점검만 id)
    by_id = {r["id"]: r for r in rows}
    for rid in res.injected:
        if rid in by_id:
            assert by_id[rid]["statement"] in text, rid
    for rid in moved:
        assert by_id[rid]["statement"] not in text, rid


def test_k11_charter_never_dropped(tmp_path):
    """M1만으로 예산을 넘겨도 헌장 K·M1은 빼지 않고 싣고 over_budget=True."""
    rows = [_rule(f"QJ-1{i:02d}", "M1", _long(24, f"엠원 {i}번은")) for i in range(12)]
    core = _synthetic_core(tmp_path, rows)
    res = compile_brief(_out(tmp_path), "write", layers=[("core", core)], status_ctx=_ENFORCED)
    text = _brief_text(res)
    assert res.over_budget
    for r in rows:
        assert r["id"] in res.injected and r["statement"] in text
    for k in ("K-01", "K-05", "K-08"):
        assert k in res.injected and f"**{k}**" in text
    assert "예산" in text  # 넘침을 알린다(잘라 내지 않음)


def test_k11_deck_spec_stage_gets_dp_rules(tmp_path):
    out = _out(tmp_path)
    spec = compile_brief(out, "deck_spec")
    story = compile_brief(out, "deck_storyboard")
    for res in (spec, story):
        assert {"DP-02", "DP-21"} <= set(res.injected)
        assert "K-02" in res.injected
        assert "## 세 물음" not in _brief_text(res)  # 세 물음 절은 작성·서식 소급·검토 단계만
    assert "QF-013" in spec.injected  # 작성 영향 디자인 규칙(그림 속 수치는 원고 값만)
    assert spec.path != story.path


def test_k11_all_stages_compile(tmp_path):
    out = _out(tmp_path)
    for st in STAGES:
        res = compile_brief(out, st)
        assert res.path.is_file() and res.injected, st
    with pytest.raises(ValueError):
        compile_brief(out, "render")


# ── 영수증 ──

def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "scripts.compile_brief", *args], cwd=PLUGIN,
                          capture_output=True, text=True, encoding="utf-8")


def test_k11_receipt_requires_known_brief_id(tmp_path):
    out = _out(tmp_path)
    r = _cli("--run", str(out), "--stage", "write")
    assert r.returncode == 0, r.stderr
    path = Path(r.stdout.splitlines()[0].strip())
    assert path.is_file() and path.parent == out / ".techdoc" / "briefs"
    bid = brief_id_of(path)
    bad = _cli("--receipt", "--run", str(out), "--target", "1.1", "--stage", "write", "--brief-id", "zzzzzzzz")
    assert bad.returncode == 1
    assert "zzzzzzzz" in (bad.stdout + bad.stderr)
    assert read_receipts(out) == []
    with pytest.raises(UnknownBriefError):
        record_receipt(out, target="1.1", stage="write", brief_id="yyyyyyyy")
    ok = _cli("--receipt", "--run", str(out), "--target", "1.1", "--stage", "write", "--brief-id", bid)
    assert ok.returncode == 0, ok.stderr
    rec = read_receipts(out)
    assert len(rec) == 1 and rec[0]["target"] == "1.1" and rec[0]["brief_id"] == bid
    assert {"target", "stage", "perspective", "brief_id", "hash", "time"} <= set(rec[0])
    assert rec[0]["hash"] == path.name.split(".")[-2]


# ── 게이트 PLG-brief ──

def _qc(out: Path) -> dict:
    specs = {g: s for g, s in load_gate_specs([("core", core_bundle_dir())]).items() if g == "PLG-brief"}
    cfg = default_config(out)
    return run_qc(build_model(out, cfg), specs, {"PLG-brief": REGISTRY["PLG-brief"]}, cfg)


def _row(rep: dict) -> dict:
    return next(r for r in rep["results"] if r["gate"] == "PLG-brief")


def _with_card(out: Path, cid: str = "1.1") -> None:
    (out / "cards" / f"{cid}_card.json").write_text(json.dumps({**CARD, "card_id": cid}, ensure_ascii=False),
                                                   encoding="utf-8")


def test_k11_gate_registered_as_warning():
    spec = load_gate_specs([("core", core_bundle_dir())])["PLG-brief"]
    assert spec.level == "경고" and "cards" in spec.inputs
    assert "PLG-brief" in REGISTRY


def test_k11_missing_receipt_warns_not_blocks(tmp_path):
    """메인 세션이 영수증을 안 남겨도 작성은 진행 — PLG-brief는 경고만(막음 0)."""
    out = _out(tmp_path)
    _with_card(out)
    # 옛 프로젝트(.techdoc 없음) — 대상 없음
    assert _row(_qc(out))["verdict"] == "no-target"
    compile_brief(out, "write")
    rep = _qc(out)
    row = _row(rep)
    assert row["verdict"] == "fail" and row["level"] == "경고"
    assert any("규칙 미전달" in it["msg"] for it in row["items"])
    assert rep["summary"]["blocking_total"] == 0 and exit_code(rep) == 0
    # 영수증을 남기면 통과
    res = compile_brief(out, "write")
    record_receipt(out, target="1.1", stage="write", brief_id=res.brief_id)
    assert _row(_qc(out))["verdict"] == "pass"


def test_k11_bad_receipt_flagged(tmp_path):
    out = _out(tmp_path)
    _with_card(out)
    compile_brief(out, "write")
    side = out / ".techdoc" / "brief_receipts.jsonl"
    side.write_text(json.dumps({"target": "1.1", "stage": "write", "perspective": None,
                                "brief_id": "qqqqqqqq", "hash": "00000000", "time": "x"}) + "\n",
                    encoding="utf-8")
    row = _row(_qc(out))
    assert any("잘못된 영수증" in it["msg"] for it in row["items"])


def test_k11_stale_brief_flagged(tmp_path):
    """규칙 파일 한 줄을 바꾼 뒤 → 「낡은 규칙으로 씀」."""
    core = _core_copy(tmp_path)
    out = _out(tmp_path)
    res = compile_brief(out, "write", layers=[("core", core)])
    record_receipt(out, target="1.1", stage="write", brief_id=res.brief_id)

    def model():
        m = sample_model(root=out, cards={"1.1": CARD})
        return dataclasses.replace(m, layers=[("core", core)], briefs=load_brief_inputs(out))

    assert REGISTRY["PLG-brief"](model()).findings == []
    f = core / "rules" / "F.yaml"
    old = "statement: 도표를 설명하는 글은 도표의 짜임·읽는 법·값을 글로 옮기지 않는다."
    text = f.read_text(encoding="utf-8")
    assert old in text
    f.write_text(text.replace(old, old[:-1] + " — 바꾼 문구."), encoding="utf-8")
    msgs = [x.msg for x in REGISTRY["PLG-brief"](model()).findings]
    assert any("낡은 규칙으로 씀" in m for m in msgs), msgs


# ── autopilot ──

def test_k11_autopilot_wakeups_reuse_brief(tmp_path):
    """v1.14: 러너는 brief를 만들지 않고 각 명령이 compile한다 — wake-up을 건너 같은 단계면 같은 파일·같은 id."""
    from scripts.autopilot import chunks

    assert not hasattr(chunks, "chunk_brief")  # 운영 호출자가 없어 지움(v1.14 Task 11)
    out = _out(tmp_path)
    a = compile_brief(out, "write")
    b = compile_brief(out, "write")
    assert a.path == b.path and a.brief_id == b.brief_id
    assert compile_brief(out, "research").path.name.startswith("research.")
    assert len([r for r in read_compile_log(out) if r["stage"] == "write"]) == 1


# ── 지시문 ──

SLOTS = {"write": ("write", "enrich"), "deck": ("deck_storyboard", "deck_spec"),
         "review": ("review",), "research": ("research",)}
# 복사 문단이 있던 지시문 — QF-007 본문(짜임·읽는 법·값을 글로 옮기지 않는다)이 남지 않는다(id 언급은 허용)
COPIED = ("tech_card", "project_card", "product_card", "appendix_tech", "appendix_project", "enrich_card",
          "design_review", "section_write")
_QF007_BODY = re.compile(r"짜임·읽는 법·값을?\s*(?:\*\*)?\s*(?:글로\s*)?옮기지 않")


def test_k11_prompts_have_rules_slot():
    for name, stages in SLOTS.items():
        t = (PROMPTS / "briefs" / f"{name}.md").read_text(encoding="utf-8")
        sec = t.split("## 관련 규칙 id", 1)[1]
        for st in stages:
            assert re.search(rf"<!-- techdoc:rules stage=[a-z_,]*\b{st}\b", sec), (name, st)
        assert "{brief_path}" in sec and "brief_id" in sec, name
    for name in COPIED:
        t = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
        assert not _QF007_BODY.search(t), name
        if name != "section_write":   # section_write는 처음부터 복사 문단이 없었다
            assert "QF-007" in t and "단계 규칙 묶음(brief)에 있음" in t, name   # 규칙 id 한 줄은 남는다
    for name in ("write",):
        t = (PROMPTS / "briefs" / f"{name}.md").read_text(encoding="utf-8")
        assert not _QF007_BODY.search(t), name
    assert cp.check_rules_slots(PLUGIN) == []


def test_k11_rules_slot_lint_catches_missing(tmp_path):
    (tmp_path / "prompts" / "briefs").mkdir(parents=True)
    (tmp_path / "prompts" / "briefs" / "write.md").write_text("## 관련 규칙 id\n\n- P0-01\n", encoding="utf-8")
    probs = cp.check_rules_slots(tmp_path)
    assert any("write.md" in p and "techdoc:rules" in p for p in probs)


def test_k11_commands_compile_and_record_receipts():
    for cmd, stages in cp.COMPILE_COMMANDS.items():
        t = (PLUGIN / "commands" / f"{cmd}.md").read_text(encoding="utf-8")
        assert "python -m scripts.compile_brief" in t, cmd
        for st in stages:
            assert re.search(rf"--stage {st}\b", t), (cmd, st)
        assert "--receipt" in t, cmd
    assert cp.check_compile_commands(PLUGIN) == []


def test_k11_principles_blocks_within_budget(tmp_path):
    """principles.md — 헌장 블록 ≤ 1,500자 · 참고 블록 ≤ 800자 · P0 블록 없음, P0 id 전부가 단계 묶음 어딘가에 대응."""
    md = (PROMPTS / "_shared" / "principles.md").read_text(encoding="utf-8")

    def block(a: str, b: str) -> str:
        return md.split(a, 1)[1].split(b, 1)[0]

    assert len(block(cp.CHARTER_START, cp.CHARTER_END)) <= ch.CHARTER_BLOCK_MAX
    assert len(block(cp.GUIDANCE_START, cp.GUIDANCE_END)) <= ch.GUIDANCE_BLOCK_MAX
    assert cp.P0_START not in md and cp.P0_END not in md
    out = _out(tmp_path)
    delivered = {rid for st in STAGES for rid in compile_brief(out, st).injected}
    pr_ids = {r.id for r in ch.charter_records(CORE) if ch.part_of(r.id) == "PR"}
    assert pr_ids and all(f"**{p}**" in md for p in pr_ids)  # 진행 헌장은 principles.md에 남음
    rs = load_rule_set([("core", CORE)])
    places = ch.p0_places(rs.records.values())
    p0 = {i.id for i in rs.legacy_principles.items}
    missing = sorted(p for p in p0 if not set(places.get(p, ())) & (delivered | pr_ids))
    assert missing == []
