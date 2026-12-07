"""결정 E35 — 분량은 품질 기준이 아니다 (v1.13 Task 1).

① 분량 게이트 넷(`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`)은
   「기록만」이다. 지적은 확인 목록(`records`)에만 실리고 판정·건수에 들지 않는다. 문서 종류·시리즈·프로젝트
   설정이 수준을 올려도 무시하고 알림 한 줄을 낸다(설정 오류 종료 4가 아니다 — 옛 설정 파일이 깨지지 않게).
   CLI(`verify_cards`·`check_quality`)는 분량을 「기록」 줄로 싣고 종료 코드에서 뺀다. autopilot
   `quality_fail`은 분량만으로 멈추지 않는다. 분량 셈에 표 안 글이 든다(측정 정확도).
② 작성 지시문은 글자 수 목표 대신 품질 세 물음(충분한가·쉬운가·이해를 돕는 방법을 썼나)으로 쓴다.
   「자르지 않는다」·「넘치면 별첨으로 옮긴다」는 그대로다. 물음 정본은 `bundles/core/quality_questions.yaml`.

시험 고정물은 모두 새로 지은 합성 카드다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.config import default_config, layer_dirs, load_config, load_quality_questions
from techdoc_core.qc.engine import exit_code, run_qc
from techdoc_core.qc.registry import REGISTRY, sample_model

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
SIZE_GATES = ("PLG-CQ-section_length", "PLG-CQ-undersized_cards", "PLG-CQ-self_model_length",
              "VC-C")
QUESTIONS = PLUGIN / "bundles" / "core" / "quality_questions.yaml"


def _short_cards() -> dict[str, dict]:
    """분량만 모자란 카드 — 끝맺음·인용 수는 멀쩡하다."""
    return {"1.1": {"sections": {"s1": {"title": "정의", "body": "관수 시점은 토양 수분으로 정한다."}}},
            "1.2.L2": {"sections": {"s1": {"title": "원리", "body": "가" * 300 + "다."}}}}


def _standard_short() -> dict:
    """standard 원고 — 짧은 절 하나와 짧은 기술 카드 하나(분량만 모자람)."""
    return {"doc": {"sections": [{"section_id": "1.1", "html_content": "<h2>1.1</h2><p>짧다</p>"}],
                    "tech_cards": [{"id": "1.1.1", "name": "t", "overview": "개요"}]}}


def _models():
    """self-model 카드 문서와 standard 원고 문서(렌더 트리 한 장 — 원고 있음으로 보이게)."""
    return (sample_model(cards=_short_cards()),
            sample_model(standard=_standard_short(), tree={"1.md": "# 1.1\n\n짧다\n"}))


def _run(model, cfg=None, specs=None):
    specs = specs or load_gate_specs([("core", core_bundle_dir())])
    sub = {g: specs[g] for g in SIZE_GATES}
    return run_qc(model, sub, dict(REGISTRY), cfg or default_config(Path(".")))


def _rows(rep) -> dict[str, dict]:
    return {r["gate"]: r for r in rep["results"]}


# ── ① 분량 게이트는 기록만 ──

def test_e35_size_gates_are_record_only():
    specs = load_gate_specs([("core", core_bundle_dir())])
    for gid in SIZE_GATES:
        assert specs[gid].level == "기록만", gid
        assert specs[gid].measure == "size", gid
    for model in _models():
        rep = _run(model)
        s = rep["summary"]
        assert s["fail"] == 0
        assert s["blocking_total"] == s["warning_total"] == s["record_total"] == 0
        assert exit_code(rep) == 0
        got = [r for r in rep["results"] if r.get("records")]
        assert got, "분량 지적이 확인 목록에 실려야 한다"
        for r in rep["results"]:
            assert r["level"] == "기록만" and r["items"] == [] and r["count"] == 0, r["gate"]
            assert all(it["level"] == "기록만" for it in r.get("records", []))
        assert s["record_items"] == sum(len(r.get("records", [])) for r in rep["results"])


def _raised_project(tmp_path: Path) -> Path:
    """문서 종류(kind_dir)·시리즈 층 명세·프로젝트 gates.level이 분량 게이트 수준을 올린 프로젝트."""
    kind = tmp_path / "kinds" / "mine"
    kind.mkdir(parents=True)
    (kind / "kind.yaml").write_text(
        "schema: techdoc-kind/1\n"
        "gates: {level: {PLG-CQ-self_model_length: 막음, V27: 막음}, off: []}\n"
        "extra: {}\nexpects: {}\n", encoding="utf-8")
    series = tmp_path / "series"
    series.mkdir()
    (series / "gates.yaml").write_text(
        "- {id: PLG-CQ-section_length, title: 시리즈 분량, layer: 시리즈, level: 막음, inputs: [cards],"
        " override: true}\n", encoding="utf-8")
    (tmp_path / "techdoc.project.yaml").write_text(
        "kind: methodology\nkind_dir: kinds/mine\nseries: series\n"
        "gates: {level: {VC-C: 막음, PLG-CQ-undersized_cards: 경고, PLG-CQ-section_length: 기록만}}\n",
        encoding="utf-8")
    return tmp_path


NOTICES = ("E35: 분량 게이트 VC-C는 기록만 — 설정 값 막음 무시",
           "E35: 분량 게이트 PLG-CQ-undersized_cards는 기록만 — 설정 값 경고 무시",
           "E35: 분량 게이트 PLG-CQ-self_model_length는 기록만 — 설정 값 막음 무시")
SERIES_NOTICE = "E35: 분량 게이트 PLG-CQ-section_length는 기록만 — 설정 값 막음 무시"


def test_e35_size_level_cannot_be_raised(tmp_path, capsys):
    _raised_project(tmp_path)
    cfg = load_config(tmp_path)  # 설정 오류(종료 4)가 아니다
    assert capsys.readouterr().err == ""  # 표준 오류는 CLI 한 곳에서(리뷰 Minor 2)
    for n in NOTICES:
        assert n in cfg.warnings
    assert not any("PLG-CQ-section_length는 기록만 — 설정 값 기록만" in w for w in cfg.warnings)
    assert cfg.level_overrides.get("V27") == "막음"  # 분량 밖 게이트의 덮기는 그대로
    for gid in SIZE_GATES:
        assert cfg.level_overrides.get(gid, "기록만") == "기록만", gid
    assert sum("E35:" in w for w in cfg.warnings) == 3

    specs = load_gate_specs(layer_dirs(cfg))
    assert specs["PLG-CQ-section_length"].level == "막음"  # 시리즈 층이 올렸어도
    for model in _models():
        rep = _run(model, cfg, specs)
        rows = _rows(rep)
        for gid in SIZE_GATES:
            assert rows[gid]["level"] == "기록만", gid
        assert rep["summary"]["blocking_total"] == rep["summary"]["warning_total"] == 0
        assert exit_code(rep) == 0
        assert rep["warnings"].count(SERIES_NOTICE) == 1
        assert all(rep["warnings"].count(n) == 1 for n in NOTICES)


def test_e35_size_notice_once_per_gate_value(tmp_path, capsys):
    """(게이트, 값) 쌍마다 표준 오류 한 줄 — qc CLI·check_quality CLI 모두(리뷰 Minor 2)."""
    from scripts import check_quality
    from scripts.qc import main as qc_main

    root = _raised_project(tmp_path)
    _short_output(root)
    capsys.readouterr()
    qc_main([str(root), "--json", str(root / "qc.json")])
    err = capsys.readouterr().err.splitlines()
    for n in (*NOTICES, SERIES_NOTICE):
        assert err.count(n) == 1, n
    assert sum(line.startswith("E35:") for line in err) == 4

    import sys as _sys
    argv = _sys.argv
    _sys.argv = ["check_quality", "-i", str(root / "output"), "-o", str(root / "q.json")]
    try:
        assert check_quality.main() == 0
    finally:
        _sys.argv = argv
    err = capsys.readouterr().err.splitlines()
    for n in NOTICES:
        assert err.count(n) == 1, n
    assert sum(line.startswith("E35:") for line in err) == 3


def _short_output(root: Path) -> Path:
    out = root / "output"
    cards = out / "cards"
    cards.mkdir(parents=True)
    for cid, card in _short_cards().items():
        (cards / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False),
                                                encoding="utf-8")
    return out


def test_e35_cli_exit_ignores_size(tmp_path, monkeypatch, capsys):
    from scripts import check_quality, verify_cards

    out = _short_output(tmp_path)
    monkeypatch.setattr(sys, "argv", ["verify_cards", str(out / "cards")])
    assert verify_cards.main() == 0
    text = capsys.readouterr().out
    assert "기록" in text and "FAIL: 0" in text
    assert re.search(r"기록\s+.*\d+자", text)

    # 시리즈 설정이 「절반 미만 FAIL」(size_fail_ratio)을 적어도 분량은 기록만
    (tmp_path / "techdoc.project.yaml").write_text(
        "kind: tech_report\nextra:\n  check_quality:\n"
        "    size_thresholds: {S: 14000, L2: 10000}\n    size_fail_ratio: 0.5\n", encoding="utf-8")
    report = tmp_path / "q.json"
    monkeypatch.setattr(sys, "argv", ["check_quality", "-i", str(out), "-o", str(report)])
    assert check_quality.main() == 0
    text = capsys.readouterr().out
    assert "기록" in text
    res = json.loads(report.read_text(encoding="utf-8"))
    assert res["total_fail"] == 0 and res["total_warning"] == 0
    assert all(c["status"] == "PASS" for c in res["cards"])
    sizes = [i for c in res["cards"] for i in c["issues"] if "metric" not in i]
    assert sizes and all(i["severity"] == "INFO" for i in sizes)


def test_e35_autopilot_not_halted_by_size(tmp_path):
    from scripts import check_quality
    from scripts.autopilot import triggers

    res = check_quality.run_quality_check(_short_output(tmp_path))
    assert res["total_fail"] == 0 and res["total_warning"] == 0
    assert triggers.check_quality_fail(res, max_warnings=0) is None
    # standard 원고의 분량 지표도 FAIL·WARNING이 아니다
    from techdoc_core.models import Document
    from techdoc_core.qc.legacy.doc_metrics import measure_document

    std = measure_document(Document.from_dict(_standard_short()["doc"]))
    size = [i for i in std["issues"] if i["metric"] in ("section_length", "undersized_tech_cards")]
    assert {i["metric"] for i in size} == {"section_length", "undersized_tech_cards"}
    assert all(i["severity"] == "INFO" for i in size)


def test_e35_table_text_counted():
    from techdoc_core.qc.legacy.card_checks import collect_body_chars
    from techdoc_core.qc.legacy.doc_metrics import _collect_body_chars

    plain = {"sections": {"s1": {"title": "비교", "body": "본문" * 60}}}
    table = {"header": ["항목", "값"], "rows": [["관수량", "12"], ["배수량", "7"]]}
    cells = sum(len(x) for x in ["항목", "값", "관수량", "12", "배수량", "7"])
    with_table = {"sections": {"s1": {"title": "비교", "body": "본문" * 60, "table": table}}}
    with_block = {"blocks": [{"body": "본문" * 60}, {"type": "table", **table}]}
    assert collect_body_chars(with_table)[0] == collect_body_chars(plain)[0] + cells
    assert collect_body_chars(with_block)[0] == collect_body_chars(plain)[0] + cells
    assert _collect_body_chars(with_table) == _collect_body_chars(plain) + cells
    assert _collect_body_chars(with_block) == _collect_body_chars(plain) + cells
    # 마크다운 표는 본문 글이라 원래 든다
    md = {"sections": {"s1": {"body": "본문\n\n| 항목 | 값 |\n|---|---|\n| 관수량 | 12 |\n"}}}
    assert collect_body_chars(md)[0] > len("본문")


# ── ② 작성 지시문 ──

WRITER_FILES = ("agents/techdoc-writer.md", "prompts/card_length_rules.md", "prompts/tech_card.md",
                "prompts/project_card.md", "prompts/product_card.md", "prompts/section_write.md",
                "prompts/section_analysis.md", "prompts/section_revise.md",
                "prompts/appendix_tech.md", "prompts/appendix_project.md", "prompts/briefs/write.md",
                # writer에게 일을 넘기는 명령 문서(리뷰 Fix round 1 — Important 1)
                "commands/techdoc.md", "commands/techdoc-write.md", "commands/techdoc-deepdive.md",
                "commands/techdoc-rewrite.md", "commands/techdoc-autopilot.md",
                "commands/techdoc-enrich.md", "commands/techdoc-resume.md")
_CHAR_TARGET = (
    re.compile(r"\d[\d,]*k?\s*~\s*\d[\d,]*k?\s*자"),     # 「n~m자」
    re.compile(r"\d[\d,]*k\s*~\s*\d[\d,]*k"),             # 「20k~25k」
    re.compile(r"목표 분량"),
    re.compile(r'"chars"\s*:\s*"\d+\s*/\s*\d+"'),         # 진행 기록 「"chars": "n/m"」
    re.compile(r"^#{2,4} .*\(\d[\d,]*\s*자", re.M),       # 블록 제목의 글자 목표 「### ① … (300자)」
    re.compile(r"총 분량\s*[≥>]"),                        # 점검표 「총 분량 ≥ n자」
    re.compile(r"\d+k자 이상"),                           # 별첨 「15k자 이상」
    re.compile(r"분량:\s*\d"),                            # 보고 예시는 「분량(기록): …」 꼴
)
# 허용 — 글자 수 목표가 아닌 것
ALLOWED = (
    "(20~160자, 한 문장 110자 이내)",  # 핵심요약 한 줄 명제의 형식 한계(qc structure.summary_limits)
)


def test_e35_no_char_targets_in_writer_prompts():
    hits = []
    for rel in WRITER_FILES:
        text = (PLUGIN / rel).read_text(encoding="utf-8")
        for allowed in ALLOWED:
            text = text.replace(allowed, "")
        for rx in _CHAR_TARGET:
            hits += [f"{rel}: {m.group(0)!r}" for m in rx.finditer(text)]
    assert hits == []


def test_e35_writer_prompts_keep_no_cut_and_ask_three_questions():
    rules = (PLUGIN / "prompts" / "card_length_rules.md").read_text(encoding="utf-8")
    assert "# 카드 분량 — 품질 세 물음" in rules
    assert "자르지 않는다" in rules and "별첨으로 옮" in rules
    for q in ("충분한가", "쉬운가", "이해를 돕는 방법"):
        assert q in rules, q
    for rel in ("agents/techdoc-writer.md", "prompts/briefs/write.md"):
        text = (PLUGIN / rel).read_text(encoding="utf-8")
        assert "세 물음" in text, rel
    assert "분량은 하한만 본다" not in (PLUGIN / "prompts/briefs/write.md").read_text(encoding="utf-8")


# ── 물음 정본 ──

def test_e35_questions_file_schema():
    data = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    assert data["schema"] == "techdoc-quality-questions/1"
    core = data["core"]
    assert [q["id"] for q in core[:3]] == ["Q-S1", "Q-E1", "Q-A1"]
    assert [q["group"] for q in core[:3]] == ["충분성", "쉬움", "이해보조"]
    groups = {"충분성", "쉬움", "이해보조", "정확성", "범위"}
    reg = data["kinds"]["regulation"]
    assert len(reg) == 6
    ids = [q["id"] for q in core + reg]
    assert len(ids) == len(set(ids))
    for q in core + reg:
        assert set(q) == {"id", "group", "question", "observe"}, q
        assert q["group"] in groups, q
        assert q["question"].strip() and q["observe"].strip(), q
    assert {q["group"] for q in core} == groups
    text = QUESTIONS.read_text(encoding="utf-8")
    assert "읽는 법을 설명" not in text
    fig = [q for q in core if "그림" in q["question"] and "표" in q["question"]
           and "물음" in q["question"]]
    assert fig and "뜻" in fig[0]["question"]
    # 관찰 조건으로 다듬은 말 — 「표준 표현」·「알맞은 곳」은 그대로 두지 않는다
    for q in core + reg:
        assert "표준 표현" not in q["observe"] and "알맞은 곳" not in q["observe"], q


def test_e35_load_quality_questions_core_and_kind(tmp_path):
    core = load_quality_questions(None)
    assert [q["id"] for q in core[:3]] == ["Q-S1", "Q-E1", "Q-A1"]
    tech = load_quality_questions(default_config(tmp_path))  # tech_report — 확장 없음
    assert tech == core
    cfg = default_config(tmp_path)
    cfg.kind = "regulation"
    reg = load_quality_questions(cfg)
    assert reg[: len(core)] == core and len(reg) == len(core) + 6
    reg[0]["question"] = "바꿈"  # 사본을 돌려준다
    assert load_quality_questions(None)[0]["question"] != "바꿈"


def test_e35_no_boundary_words_in_questions():
    text = QUESTIONS.read_text(encoding="utf-8")
    for marker in ("BV-", "PRC-", "운영 매뉴얼", "§"):
        assert marker not in text, marker
    assert not re.search(r"\d+\.\d+\s*절", text)  # 절 번호
    words_file = REPO / ".boundary_words.txt"
    if not words_file.is_file():
        pytest.skip("공개 경계 낱말 목록 없음(공개 미러) — private 레포에서만 검사")
    from scripts.check_public_boundary import _read_lines

    hits = [w for w in _read_lines(words_file) if w in text]
    assert hits == []


# ── 진행 기록 ──

def test_e35_monitor_reads_both_chars_forms(tmp_path, capsys):
    from scripts import monitor

    state = {
        "section_states": {"1.1": {"cards": [
            {"id": "1.1.1", "status": "completed", "chars": 2847},
            {"id": "1.1.2", "status": "writing", "chars": "1200/2500"},
            {"id": "1.1.3", "status": "writing", "chars": "900"},
        ]}},
        "appendices": [{"id": "A.1", "status": "writing", "chars": "3000/6000"}],
        "events": [{"ts": "2026-12-07T10:00:00Z", "section": "1.1", "card": "1.1.2",
                    "state": "writing", "chars": "1200/2500"},
                   {"ts": "2026-12-07T10:01:00Z", "section": "1.1", "card": "1.1.3",
                    "state": "writing", "chars": "900"},
                   {"ts": "2026-12-07T10:02:00Z", "section": "1.1", "card": "1.1.1",
                    "state": "completed", "chars": 2847}],
    }
    p = tmp_path / "writer_state.json"
    p.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    assert monitor.show_snapshot(p) == 0
    out = capsys.readouterr().out
    assert str(2847 + 1200 + 900) in out
    assert "3000" in out and "/6000" not in out and "/2500" not in out
    assert monitor.chars_value("1200/2500") == 1200
    assert monitor.chars_value(1200) == 1200
    assert monitor.chars_value("900") == 900
    assert monitor.chars_value(None) == 0 and monitor.chars_value("") == 0
