"""반복 실수 후보 집계 `qc --recurring` (v1.12-f2-3, 요구 R1-3 · R1-1 「반복 실수 포함」).

여러 qc_report.json(문서 여럿·판 여럿·회차 여럿)에서 같은 규칙 지적이 되풀이되면 P0 후보로 모은다.
보고만 한다 — principles.yaml은 사람이 고친다.
"""
import hashlib
import json
from pathlib import Path

import pytest

from scripts.qc import main as qc_main
from techdoc_core.bundles.loader import core_bundle_dir
from techdoc_core.principles import P0Item, _check_full
from techdoc_core.qc.config import ConfigError, load_config
from techdoc_core.qc.recurring import aggregate, write_report


def _report(path: Path, root: str, fails: dict[str, list[str]], *, edition: str | None = None,
            passes: tuple[str, ...] = (), msg: str = "TR-01 번역투") -> Path:
    rows = []
    for gid, locs in fails.items():
        rows.append({"gate": gid, "title": f"{gid} 검사", "rules": [], "core": ["쉬운 말"],
                     "level": "경고", "verdict": "fail", "reason": "", "targets_read": 3,
                     "count": len(locs),
                     "items": [{"loc": loc, "msg": f"{msg} 「{i}」"} for i, loc in enumerate(locs)]})
    for gid in passes:
        rows.append({"gate": gid, "title": f"{gid} 검사", "rules": [], "core": ["품질"],
                     "level": "막음", "verdict": "pass", "reason": "", "targets_read": 3,
                     "count": 0, "items": []})
    rep = {"schema": "techdoc-qc/1", "root": root, "kind": "tech_report", "results": rows}
    if edition:
        rep["edition"] = edition
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    return path


def _four(tmp_path):
    return [
        _report(tmp_path / "a" / "qc_report.json", "/w/docA", {"V94": ["1.1:s", "1.2:s"], "V8": ["x"]}),
        _report(tmp_path / "b" / "qc_report.json", "/w/docB", {"V94": ["2.1:s"]}),
        _report(tmp_path / "c" / "qc_report.json", "/w/docC", {"V94": ["3.1:s"]}),
        _report(tmp_path / "d" / "qc_report.json", "/w/docD", {}, passes=("V94", "V8")),
    ]


def test_r1_3_recurring_aggregates_across_docs(tmp_path):
    rep = aggregate(_four(tmp_path))
    ids = {c["rule_id"]: c for c in rep.to_dict()["candidates"] + rep.to_dict()["already_p0"]}
    assert "V94" in ids and "V8" not in ids
    v94 = ids["V94"]
    assert v94["docs"] == 3 and v94["hits"] == 4 and v94["editions"] == 1
    assert 1 <= len(v94["sample_locs"]) <= 5
    assert any("docA" in s and "1.1:s" in s for s in v94["sample_locs"])
    assert v94["sub_rules"] == {"TR-01": 4}


def test_r1_3_recurring_across_editions(tmp_path):
    # V77 — 본체 P0 출처에 없는 게이트(V93·V94는 이미 P0라 「이미 P0」 묶음으로 간다)
    reps = [_report(tmp_path / "e" / "qc_report.json", "/w/docA", {"V77": ["1.1:s"]}, edition="expert"),
            _report(tmp_path / "g" / "qc_report.json", "/w/docA", {"V77": ["1.1:s"]}, edition="general")]
    c = {x["rule_id"]: x for x in aggregate(reps).to_dict()["candidates"]}
    assert c["V77"]["docs"] == 1 and c["V77"]["editions"] == 2
    # 같은 파일을 두 번 넘겨도 한 번으로 센다
    assert aggregate([reps[0], reps[0]]).to_dict()["candidates"] == []


def test_r1_3_unnamed_reports_fold_to_one_edition(tmp_path):
    # 리뷰 I1 — 한 문서 · 이름 없는 보고 2개 → 후보 아님(같은 문서를 다시 돌린 것은 판이 아니다)
    runs = [_report(tmp_path / "r1" / "qc_report.json", "/w/docA", {"V77": ["1.1:s"]}),
            _report(tmp_path / "r2" / "qc_report.json", "/w/docA", {"V77": ["1.1:s", "1.2:s"]})]
    d = aggregate(runs).to_dict()
    assert d["candidates"] == [] and d["size_rules"] == [] and d["already_p0"] == []
    # 판 문턱을 1로 낮추면 보인다 — 판 1 · 보고 2(회차는 보여 주기만)
    c = aggregate(runs, min_editions=1).to_dict()["candidates"][0]
    assert c["editions"] == 1 and c["runs"] == 2
    # 내용이 같은 보고(같은 문서·같은 판·같은 결과)는 다른 파일이어도 한 번 — 건수가 겹치지 않는다
    dup = _report(tmp_path / "r3" / "qc_report.json", "/w/docA", {"V77": ["1.1:s"]})
    c2 = aggregate([runs[0], dup], min_editions=1).to_dict()["candidates"][0]
    assert c2["runs"] == 1 and c2["hits"] == 1


def test_r1_3_size_gates_grouped_not_promoted(tmp_path):
    # 리뷰 I2 — 분량 게이트(명세 measure: size)는 P0 승격 대상이 아니다(P0-02·E18)
    from techdoc_core.bundles.loader import load_gate_specs

    specs = load_gate_specs([("core", core_bundle_dir())])
    size = {g for g, s in specs.items() if s.measure == "size"}
    assert {"VC-C", "PLG-CQ-self_model_length", "PLG-RD-text_wall"} <= size
    assert "V94" not in size and "PLG-FG-visual_density" not in size
    reps = [_report(tmp_path / x / "qc_report.json", f"/w/doc{x}", {"VC-C": ["1.1"], "V77": ["a"]})
            for x in "abc"]
    d = aggregate(reps).to_dict()
    assert [r["rule_id"] for r in d["size_rules"]] == ["VC-C"]
    assert "VC-C" not in {r["rule_id"] for r in d["candidates"] + d["already_p0"]}
    row = d["size_rules"][0]
    assert row["size_rule"] is True
    assert "자르거나 메우지 않는다" in row["p0_draft"]["text"]
    _check_full(P0Item(**row["p0_draft"]), "size")
    assert {r["rule_id"]: r for r in d["candidates"]}["V77"]["size_rule"] is False
    md = write_report(aggregate(reps), tmp_path / "o")[1].read_text(encoding="utf-8")
    assert "분량 게이트 — P0 승격 대상 아님" in md
    # 리뷰 M3 — 초안 문구는 자리표시임을 밝힌다
    assert "자리표시 — 작성자가 따를 행동 문장으로 고쳐 쓴다" in md


def test_r1_3_doc_name_collision(tmp_path):
    # 리뷰 M4 — 루트 끝 이름이 같으면(…/output) 가르는 경로까지 늘려 쓰고 경고한다
    reps = [_report(tmp_path / x / "qc_report.json", f"/w/{x}/output", {"V77": ["a"]}) for x in "abc"]
    d = aggregate(reps).to_dict()
    c = d["candidates"][0]
    assert c["docs"] == 3 and c["doc_names"] == ["a/output", "b/output", "c/output"]
    assert any("output" in w for w in d["warnings"])


def test_r1_3_already_p0_rule_granularity(tmp_path):
    # 리뷰 M5 — 세부 규칙 TR-01만 출처로 단 P0는 같은 게이트의 다른 세부 규칙(TR-02)을 가리지 않는다
    from techdoc_core.principles import Principles

    p = Principles(items=[P0Item(id="P0-90", kind="must_not", area="style", text="x", why="y",
                                 source=["TR-01"], since="1.12.0")])
    mixed = [_report(tmp_path / x / "qc_report.json", f"/w/doc{x}", {"V77": ["a"]},
                     msg="TR-02 명사 나열" if x == "c" else "TR-01 번역투") for x in "abc"]
    d = aggregate(mixed, principles=p).to_dict()
    c = {r["rule_id"]: r for r in d["candidates"]}["V77"]
    assert c["already_p0"] is False and c["p0_sub_rules"] == {"TR-01": ["P0-90"]}
    only = [_report(tmp_path / f"o{x}" / "qc_report.json", f"/w/doc{x}", {"V77": ["a"]},
                    msg="TR-01 번역투") for x in "abc"]
    d2 = aggregate(only, principles=p).to_dict()
    assert [r["rule_id"] for r in d2["already_p0"]] == ["V77"]


def test_r1_3_threshold_from_config(tmp_path):
    reps = _four(tmp_path)[:2]  # V94가 두 문서 — 기본 min_docs 3에는 못 미친다
    d0 = aggregate(reps).to_dict()
    assert "V94" not in {c["rule_id"] for c in d0["candidates"] + d0["already_p0"]}
    assert d0["thresholds"] == {"min_docs": 3, "min_editions": 2, "from": "기본값"}
    root = tmp_path / "proj"
    root.mkdir()
    (root / "techdoc.project.yaml").write_text(
        "extra:\n  recurring:\n    min_docs: 2\n    min_editions: 5\n", encoding="utf-8")
    out = tmp_path / "out" / "recurring_report.json"
    assert qc_main([str(root), "--recurring", *map(str, reps), "--json", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["thresholds"]["min_docs"] == 2 and data["thresholds"]["min_editions"] == 5
    assert "extra.recurring" in data["thresholds"]["from"]
    assert "V94" in {c["rule_id"] for c in data["candidates"] + data["already_p0"]}
    assert (out.parent / "recurring_report.md").is_file()
    # 설정 형식 검사 — 0은 받지 않는다
    (root / "techdoc.project.yaml").write_text("extra:\n  recurring:\n    min_docs: 0\n",
                                                encoding="utf-8")
    with pytest.raises(ConfigError, match=r"recurring\.min_docs"):
        load_config(root)


def test_r1_3_existing_p0_marked(tmp_path):
    reps = [*_four(tmp_path),
            _report(tmp_path / "e" / "qc_report.json", "/w/docE", {"V77": ["a"]}),
            _report(tmp_path / "f" / "qc_report.json", "/w/docF", {"V77": ["b"]}),
            _report(tmp_path / "g" / "qc_report.json", "/w/docG", {"V77": ["c"]})]
    d = aggregate(reps).to_dict()
    p0 = {c["rule_id"]: c for c in d["already_p0"]}
    cand = {c["rule_id"]: c for c in d["candidates"]}
    # V94는 본체 P0-03의 출처 — 「이미 P0, 그래도 되풀이됨」으로 따로
    assert "V94" in p0 and "V94" not in cand
    assert p0["V94"]["already_p0"] is True and "P0-03" in p0["V94"]["p0_ids"]
    assert cand["V77"]["already_p0"] is False
    md = write_report(aggregate(reps), tmp_path / "o")[1].read_text(encoding="utf-8")
    assert "이미 P0" in md and "V94" in md and "V77" in md
    # P0 초안은 principles.yaml 형식 검사를 그대로 통과하는 꼴이다(사람이 문구만 고친다)
    draft = cand["V77"]["p0_draft"]
    assert "V77" in draft["source"]
    _check_full(P0Item(**draft), "draft")


def test_r1_3_every_gate_id_is_valid_p0_source():
    # 시리즈 측정에서 VC-C(verify_cards 흡수 게이트) 초안이 출처 꼴 검사에 걸렸다 — 모든 게이트 id는
    # 승격 때 source 에 그대로 쓸 수 있어야 한다
    import techdoc_core.qc.gates  # noqa: F401
    from techdoc_core.principles import SOURCE_RE
    from techdoc_core.qc.registry import REGISTRY

    assert [g for g in sorted(REGISTRY) if not SOURCE_RE.fullmatch(g)] == []
    assert not SOURCE_RE.fullmatch("P0-01")  # P0 id는 여전히 출처가 아니다


def test_r1_3_no_auto_promotion(tmp_path, capsys):
    pfile = core_bundle_dir() / "principles.yaml"
    before = hashlib.sha256(pfile.read_bytes()).hexdigest()
    root = tmp_path / "proj"
    root.mkdir()
    reps = _four(tmp_path)
    assert qc_main([str(root), "--recurring", *map(str, reps)]) == 0
    assert hashlib.sha256(pfile.read_bytes()).hexdigest() == before
    out = capsys.readouterr().out
    assert "check_prompts --sync-p0" in out and "principles.yaml" in out
    assert (root / "recurring_report.json").is_file()
    assert not (root / "principles.yaml").exists()


def test_r1_3_no_reports_exit_2(tmp_path):
    assert qc_main([str(tmp_path), "--recurring"]) == 2


def test_r1_3_finds_reports_under_root(tmp_path):
    _four(tmp_path)
    assert qc_main([str(tmp_path), "--recurring"]) == 0
    data = json.loads((tmp_path / "recurring_report.json").read_text(encoding="utf-8"))
    assert len(data["inputs"]) == 4


def test_r1_3_order_independent(tmp_path):
    reps = _four(tmp_path)
    a = json.dumps(aggregate(reps).to_dict(), ensure_ascii=False, sort_keys=True)
    b = json.dumps(aggregate(list(reversed(reps))).to_dict(), ensure_ascii=False, sort_keys=True)
    assert a == b
    o1, o2 = write_report(aggregate(reps), tmp_path / "o1"), write_report(
        aggregate(reps[::-1]), tmp_path / "o2")
    assert o1[0].read_bytes() == o2[0].read_bytes() and o1[1].read_bytes() == o2[1].read_bytes()
