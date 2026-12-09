"""사후 대조 V104 기획 이행 대조 · 검토 지시문의 기획 발췌 자리 (v1.12-p7, 결정 E24, 노트 4절 ⑧).

V104(본체 경고)는 승인된 기획서와 결과물(IR `render/ir/`·덱 IR `render/deck/deck.json`·판 manifest
`editions/<수준>/edition_manifest.json`)을 **구조로만** 맞춘다 — 장 id·슬라이드 `plan_msg`·판 수준.
메시지가 실제로 말해졌는지는 판정하지 않는다(검토 지시문의 `<!-- techdoc:plan-brief -->` 자리 → reviewer).
기획서 없음(legacy)·결과물 없음은 `no-target`. 기획 밖 내용은 자르라고 하지 않고 「기획 개정 또는 별첨」 알림.
"""
from __future__ import annotations

import json
import shutil
import sys
import warnings
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.plan import PlanParseWarning, parse_plan_md
from techdoc_core.plan.trace import (
    PLAN_BRIEF_MARK,
    PLAN_BRIEF_PROMPTS,
    load_trace_inputs,
    plan_brief,
    trace_plan,
)
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import run_qc, run_selftests
from techdoc_core.qc.recurring import aggregate
from techdoc_core.qc.registry import ADVISORY_KIND, RECORD_KIND, REGISTRY
from techdoc_core.render.ir import IRBook, IRChapter, IRFigure, IRPart

PLUGIN = Path(__file__).resolve().parents[1]
PLAN_FULL = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"
DEMO = PLUGIN / "tests" / "fixtures" / "demo"

TABLE = "| 가 | 나 |\n|---|---|\n| 1 | 2 |\n"


def _out(tmp_path: Path, plan: bool = True) -> Path:
    out = tmp_path / "output"
    (out / "plan").mkdir(parents=True)
    if plan:
        shutil.copyfile(PLAN_FULL, out / "plan" / "기획서.md")
    return out


def _ir(out: Path, chapters: dict[str, str], figures: list[tuple[str, str, str]] = (),
        part: tuple[str, str] = ("A", "본편")) -> None:
    """chapters: {장 id: md}, figures: [(그림 id, 장 id, kind)]."""
    chs = [IRChapter(cid, f"장 {cid}", f"md/{i:02d}_{cid}.md", [], md)
           for i, (cid, md) in enumerate(chapters.items(), 1)]
    figs = [IRFigure(fid, cid, f"{fid} 설명", kind, "src") for fid, cid, kind in figures]
    IRBook("시험 문서", [IRPart(part[0], part[1], chs)], [], {}, figs, "sha256:0").write(out)


def _full_ir(out: Path) -> None:
    """plan_full 계획(C1 그림 2 · C2 그림 2 · C3 그림 1)을 다 채운 IR."""
    _ir(out, {"C1": "# C1\n\n" + TABLE, "C1.1": "# C1.1\n\n본문.\n",
              "C2": "# C2\n\n```mermaid\nflowchart LR\n  a-->b\n```\n", "C3": "# C3\n\n" + TABLE},
        [("fig-1", "C1.1", "chart"), ("fig-2", "C2", "mermaid"), ("fig-3", "C2", "chart")])


def _model(tmp_path: Path):
    return build_model(tmp_path, default_config(tmp_path))


def _row(model, gid: str = "V104") -> dict:
    specs = {g: s for g, s in load_gate_specs([("core", core_bundle_dir())]).items() if g == gid}
    rep = run_qc(model, specs, {gid: REGISTRY[gid]}, default_config(model.root))
    return next(r for r in rep["results"] if r["gate"] == gid)


# ── 명세 ──

def test_r_plan_v104_spec_is_core_warning():
    specs = load_gate_specs([("core", core_bundle_dir())])
    s = specs["V104"]
    assert (s.layer, s.level) == ("본체", "경고")
    assert "plan" in s.inputs and "ir" in s.inputs
    assert len(specs) == 113  # v1.14 T5: PLG-edit · v1.12-p7: V104 · h4: V96~V98 · v1.13 k11: PLG-brief · k9: V107·V108 · T4: V109·V110
    assert run_selftests({"V104": REGISTRY["V104"]}) == []


# ── 기획 장이 IR에 없음 ──

def test_r_plan_v104_missing_chapter(tmp_path):
    out = _out(tmp_path)
    _ir(out, {"C1": "# C1\n\n" + TABLE * 2, "C2.1": "# C2.1\n\n" + TABLE * 2})
    row = _row(_model(tmp_path))
    assert row["verdict"] == "fail" and row["level"] == "경고"
    missing = [i for i in row["items"] if "결과물(IR)에 없음" in i["msg"]]
    assert len(missing) == 1 and missing[0]["loc"].endswith("/C3")
    assert "C3" in missing[0]["msg"] and "도입 순서" in missing[0]["msg"]
    # C2는 카드 장 C2.1로 맞춘다(장 id 아래 점 경로) — 없음으로 세지 않는다
    assert not any(i["loc"].endswith("/C2") and "없음" in i["msg"] for i in row["items"])


def test_r_plan_v104_title_match_when_ids_differ(tmp_path):
    """장 id가 다르면 같은 제목(공백 무시)의 장으로 맞춘다 — 결정적, 유사도 없음."""
    out = _out(tmp_path)
    chs = [IRChapter("1", "지금 검색이 놓치는 것", "md/01_1.md", [], "# 1\n\n" + TABLE * 2)]
    IRBook("t", [IRPart("A", "본편", chs)], [], {}, [], "sha256:0").write(out)
    res = trace_plan(_model(tmp_path).plan, load_trace_inputs(out))
    c1 = next(c for c in res.chapters if c.plan_id == "C1")
    assert c1.ir_ids == ["1"] and c1.matched_by == "title"


# ── 계획 시각 수 > 실제 ──

def test_r_plan_v104_fewer_visuals_than_planned_warns(tmp_path):
    out = _out(tmp_path)
    _full_ir(out)
    shutil.rmtree(out / "render")
    _ir(out, {"C1": "# C1\n\n" + TABLE, "C2": "# C2\n\n" + TABLE * 2, "C3": "# C3\n\n" + TABLE})
    row = _row(_model(tmp_path))
    fewer = [i for i in row["items"] if "시각 자료" in i["msg"]]
    assert len(fewer) == 1 and fewer[0]["loc"].endswith("/C1")
    assert "계획 2" in fewer[0]["msg"] and "실제 1" in fewer[0]["msg"]
    assert row["level"] == "경고" and row["verdict"] == "fail"
    # 측정 값(장별 계획/실제)은 보고에 남는다 — 확인 목록(건수 밖)
    recs = {r["loc"].rsplit("/", 1)[-1]: r["msg"] for r in row.get("records", [])}
    assert set(recs) == {"C1", "C2", "C3"}
    assert "계획 2" in recs["C2"] and "실제 2" in recs["C2"] and "표 2" in recs["C2"]


def test_r_plan_v104_planned_visuals_met_passes(tmp_path):
    out = _out(tmp_path)
    _full_ir(out)
    row = _row(_model(tmp_path))
    assert row["verdict"] == "pass", row["items"]
    assert row["count"] == 0 and len(row["records"]) == 3
    c2 = next(r["msg"] for r in row["records"] if r["loc"].endswith("/C2"))
    assert "도식 1" in c2 and "그림 1" in c2  # mermaid 펜스는 IR 그림으로 한 번만 센다


def test_r_plan_v104_outside_plan_is_advisory_not_cut(tmp_path):
    """기획에 없는 장은 자르라고 하지 않는다 — 「기획 개정 또는 별첨」 알림. 별첨 부의 장은 알리지 않는다."""
    out = _out(tmp_path)
    _full_ir(out)
    book_chs = {"C1": "# C1\n\n" + TABLE, "C1.1": "x", "C2": "# C2\n\n" + TABLE * 2,
                "C3": "# C3\n\n" + TABLE, "X9": "# X9\n\n덧붙인 장.\n"}
    shutil.rmtree(out / "render")
    _ir(out, book_chs, [("fig-1", "C1.1", "chart")])
    row = _row(_model(tmp_path))
    extra = [i for i in row["items"] if i["loc"].endswith("X9")]
    assert len(extra) == 1 and extra[0]["kind"] == ADVISORY_KIND
    assert "기획 밖 내용 — 기획 개정 또는 별첨" in extra[0]["msg"]
    assert not any(w in extra[0]["msg"] for w in ("삭제", "지우", "줄이"))
    shutil.rmtree(out / "render")
    _ir(out, {"X9": "# X9\n"}, part=("appendix", "별첨"))
    res = trace_plan(_model(tmp_path).plan, load_trace_inputs(out))
    assert not any("X9" in i.loc for i in res.issues)


# ── 덱 흐름 ──

def _deck(out: Path, plan_msgs: list[str | None], hidden: tuple[int, ...] = ()) -> None:
    slides = [{"id": f"s{i}", "type": "T1", "headline": f"장 {i}", "hidden": i in hidden,
               **({"plan_msg": m} if m else {})} for i, m in enumerate(plan_msgs, 1)]
    p = out / "render" / "deck" / "deck.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"schema": "techdoc-deck/1", "title": "덱", "slides": slides},
                            ensure_ascii=False), encoding="utf-8")


def test_r_plan_v104_deck_flow_unmatched(tmp_path):
    out = _out(tmp_path)
    _full_ir(out)
    _deck(out, [None, "M1", "M2", "M4", "M9", "M3"], hidden=(6,))
    row = _row(_model(tmp_path))
    flow = [i for i in row["items"] if "대응 장 없음" in i["msg"]]
    assert len(flow) == 1 and "M3" in flow[0]["msg"] and "혼합 검색" in flow[0]["msg"]
    assert "숨김" in flow[0]["msg"]  # 숨긴 장에만 있으면 대응으로 보지 않고 그렇게 알린다
    outside = [i for i in row["items"] if "M9" in i["msg"]]
    assert len(outside) == 1 and outside[0]["kind"] == ADVISORY_KIND
    assert "기획 밖 내용" in outside[0]["msg"]
    _deck(out, [None, "M1", "M2", "M3", "M4"])
    assert _row(_model(tmp_path))["verdict"] == "pass"


# ── 판 수준 ──

def test_r_plan_v104_edition_level_unplanned(tmp_path):
    out = _out(tmp_path)
    _full_ir(out)
    for lv in ("general", "summary"):
        p = out / "editions" / lv / "edition_manifest.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"schema": "techdoc-edition/1", "level": lv, "chapters": {}}),
                     encoding="utf-8")
    row = _row(_model(tmp_path))
    ed = [i for i in row["items"] if "판" in i["loc"]]
    assert len(ed) == 1 and "summary" in ed[0]["msg"] and "판 기획" in ed[0]["msg"]


# ── 대상 없음 ──

def test_r_plan_v104_no_ir_no_target(tmp_path):
    out = _out(tmp_path)
    (out / "cards").mkdir()
    (out / "cards" / "C1.1_card.json").write_text(json.dumps(
        {"card_id": "C1.1", "sections": {"s1": {"title": "본문", "body": "글."}}}, ensure_ascii=False),
        encoding="utf-8")
    row = _row(_model(tmp_path))
    assert row["verdict"] == "no-target" and row["count"] == 0
    # 기존 원고(legacy, 기획서 없음)는 IR이 있어도 대상 없음 — 막지도 경고하지도 않는다
    legacy = tmp_path / "legacy"
    lout = _out(legacy, plan=False)
    shutil.rmtree(lout / "plan")
    _ir(lout, {"1": "# 1\n"})
    (lout / "cards").mkdir()
    shutil.copyfile(out / "cards" / "C1.1_card.json", lout / "cards" / "1.1_card.json")
    lrow = _row(_model(legacy))
    assert lrow["verdict"] == "no-target" and lrow["count"] == 0


def test_r_plan_v104_demo_fixture_clean(tmp_path, monkeypatch, capsys):
    """데모 동봉 원고를 데모 명령대로 렌더하면 V104 지적 0(장 C1·C2, 계획 시각 각 1 = 실제)."""
    out = tmp_path / "output"
    shutil.copytree(DEMO, out)
    from scripts import render

    monkeypatch.setattr(sys, "argv", ["render", "-i", str(out / "document_final.json"),
                                      "--refs", str(out / "reference_list.json"),
                                      "-o", str(out), "--formats", "md"])
    assert render.main() == 0
    capsys.readouterr()
    row = _row(_model(tmp_path))
    assert row["verdict"] == "pass" and row["items"] == [], row["items"]
    assert {r["loc"].rsplit("/", 1)[-1] for r in row["records"]} == {"C1", "C2"}
    # 기획에서 파생한 장(C1·C2)은 본문 부에 선다 — 별첨이 아니다(리뷰 1차 I1)
    book = json.loads((out / "render" / "ir" / "book.json").read_text(encoding="utf-8"))
    assert [(p["id"], p["label"]) for p in book["parts"]] == [("body", "본문")]
    # 기획에 없는 장 C9를 더하면 「기획 밖 내용」 알림이 난다(별첨 부로 숨지 않음)
    from techdoc_core.render.ir import load_ir

    ir = load_ir(out / "render" / "ir")
    ir.parts[0].chapters.append(IRChapter("C9", "덧붙인 장", "md/99_C9.md", [], "# C9\n"))
    ir.write(out)
    extra = [i for i in _row(_model(tmp_path))["items"] if i["loc"] == "IR:C9"]
    assert len(extra) == 1 and extra[0]["kind"] == ADVISORY_KIND
    assert "기획 밖 내용 — 기획 개정 또는 별첨" in extra[0]["msg"]


def test_r_plan_v104_deterministic(tmp_path):
    out = _out(tmp_path)
    _full_ir(out)
    _deck(out, ["M1", "M9"])
    a, b = _row(_model(tmp_path)), _row(_model(tmp_path))
    assert json.dumps(a, ensure_ascii=False, sort_keys=True) == \
        json.dumps(b, ensure_ascii=False, sort_keys=True)
    assert all(i.get("kind") in ("", None, ADVISORY_KIND) for i in a["items"])
    assert RECORD_KIND  # 측정은 확인 목록(records)으로만


# ── 반복 실수 후보 ──

def test_r_plan_v104_feeds_recurring(tmp_path):
    """V104 지적은 규칙 id 그대로 `qc --recurring` 입력이 된다 — 연결 코드 없이(합성 보고 3개 → 후보)."""
    reports = []
    for name in ("docA", "docB", "docC"):
        root = tmp_path / name
        out = _out(root)
        _ir(out, {"C1": "# C1\n", "C2": "# C2\n"})
        specs = {g: s for g, s in load_gate_specs([("core", core_bundle_dir())]).items()
                 if g == "V104"}
        rep = run_qc(_model(root), specs, {"V104": REGISTRY["V104"]}, default_config(root))
        p = tmp_path / "reports" / name / "qc_report.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        reports.append(p)
    data = aggregate(reports).to_dict()
    cand = {c["rule_id"]: c for c in data["candidates"]}
    assert "V104" in cand, data
    assert cand["V104"]["docs"] == 3


# ── 검토 지시문의 기획 발췌 자리 ──

def test_r_plan_review_prompts_have_plan_brief_slot(tmp_path):
    from scripts.check_prompts import check

    assert set(PLAN_BRIEF_PROMPTS) == {"review_tech.md", "review_market.md", "review_policy.md",
                                       "review_consistency.md", "design_review.md"}
    for name in PLAN_BRIEF_PROMPTS:
        text = (PLUGIN / "prompts" / name).read_text(encoding="utf-8")
        assert text.count(PLAN_BRIEF_MARK) == 1, name
        assert "--plan-brief" in text and "nature: 답" in text, name
    cmd = (PLUGIN / "commands" / "techdoc-review.md").read_text(encoding="utf-8")
    assert "scripts.review_rules --plan-brief" in cmd and PLAN_BRIEF_MARK in cmd
    assert check(PLUGIN) == []
    # 자리를 지우면 check_prompts가 잡는다
    root = tmp_path / "plugin"
    shutil.copytree(PLUGIN / "prompts", root / "prompts")
    shutil.copytree(PLUGIN / "commands", root / "commands")
    p = root / "prompts" / "review_policy.md"
    p.write_text(p.read_text(encoding="utf-8").replace(PLAN_BRIEF_MARK, ""), encoding="utf-8")
    from scripts.check_prompts import check_plan_brief_slots

    probs = check_plan_brief_slots(root)
    assert len(probs) == 1 and "review_policy.md" in probs[0]


def test_r_plan_review_rules_plan_brief_output(tmp_path, capsys):
    from scripts.review_rules import main

    out = _out(tmp_path)
    assert main(["--plan-brief", "C2.1", "--doc", str(out)]) == 0  # 카드 id → 장 C2
    text = capsys.readouterr().out
    assert text.startswith("<!-- techdoc:plan-brief 장 C2 -->")
    plan = _plan()
    for mid in plan.chapters[1].message_ids:
        msg = next(m.text for m in plan.messages if m.id == mid)
        assert msg in text
    assert plan.chapters[1].claim in text
    for v in plan.chapters[1].visuals:
        assert v.shows in text and v.reader_understands in text
    assert "nature: 답" in text
    assert plan_brief(plan, "C2.1") == text
    # 없는 장은 종료 2, 기획서 없음(legacy)은 대조 생략 안내로 0
    assert main(["--plan-brief", "C9", "--doc", str(out)]) == 2
    capsys.readouterr()
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    assert main(["--plan-brief", "C1", "--doc", str(legacy)]) == 0
    assert "기획서 없음" in capsys.readouterr().out


def _plan():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md(PLAN_FULL.read_text(encoding="utf-8"))
