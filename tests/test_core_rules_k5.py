"""본체 규칙 정본 이전(v1.12-k5, 설계 A.2~A.4·D.6·E·J.2 k5, 결정 E28).

본체 규칙의 정본은 생성물 `bundles/core/rules.yaml`에서 손 정본 `bundles/core/rules/<영역>.yaml`(규칙 기록 꼴
techdoc-rule/2)로 옮겼다. 여기서는 공개 쪽 계약을 본다 — 생성물 없음·생성 거부, id 297 보존, 비공개 칸 없음,
M1 후보(trial)의 꼴, 옛 꼴 보기의 왕복. 시리즈 원문·의미 대조·비춤 사본은 비공개 `regression/`의 시험이 본다.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from techdoc_core.bundles.loader import core_bundle_dir, load_rule_specs
from techdoc_core.bundles.review import PUBLIC_REVIEWER
from techdoc_core.rules.legacy_view import (
    LegacyViewError,
    core_rows,
    enforce_to_means,
    means_to_enforce,
    read_records,
)
from techdoc_core.rules.loader import load_rule_set
from techdoc_core.rules.schema import RULE_SCHEMA, RuleRecord

PLUGIN = Path(__file__).resolve().parents[1]
RULES_DIR = core_bundle_dir() / "rules"
IDS_FILE = Path(__file__).resolve().parent / "data" / "core_rule_ids_k5.txt"
AREA_FILES = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "W")
GENERATED_MARK = "생성물, 손으로 고치지 않는다"
# 공개 history.origin에 쓸 수 있는 참조(설계 A.3) — 플러그인 결정 E# · findings F# · 위반 VL-# · 뜻 없는 외부 참조
ORIGIN = re.compile(r"^(?:E\d+|F\d+|VL-\d{4}(?:\d{4}-\d{3})?|series:#\d+)$")
M1_LIMIT = 60


@pytest.fixture(scope="module")
def records() -> list[RuleRecord]:
    return read_records(core_bundle_dir())


def test_stale_core_rules_yaml_ignored_with_warning_m3(tmp_path, monkeypatch):
    """v1.12 최종 리뷰 M3 — 제자리 갱신이 본체 폴더에 옛 `rules.yaml`을 남겨도 로더가 같은 id로 멈추지 않는다.
    정본 `rules/`가 있으면 옛 파일을 경고와 함께 읽지 않는다. 아래 층(본체 폴더가 아님)의 두 꼴 겹침은 그대로 오류."""
    import shutil
    import warnings as _w

    from techdoc_core.bundles import loader as bl

    core = tmp_path / "plugin" / "bundles" / "core"
    shutil.copytree(RULES_DIR, core / "rules")
    (core / "rules.yaml").write_text(yaml.safe_dump(core_rows(), allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(bl, "core_bundle_dir", lambda: core)
    with _w.catch_warnings(record=True) as caught:
        _w.simplefilter("always")
        specs = load_rule_specs([("core", core)])
    assert specs and any("옛" in str(w.message) and "rules.yaml" in str(w.message) for w in caught)
    with _w.catch_warnings():
        _w.simplefilter("ignore")
        rs = load_rule_set([("core", core)], version="1.12.0")
    assert rs.legacy_rules == {} and len(rs.records) >= 297
    assert any("읽지 않음" in w for w in rs.warnings)
    # 본체 폴더가 아닌 층은 예전처럼 겹침 오류(조용히 무시하지 않음)
    monkeypatch.setattr(bl, "core_bundle_dir", lambda: tmp_path / "elsewhere")
    with pytest.raises(bl.BundleError):
        load_rule_specs([("core", core)])


def _area_files() -> list[Path]:
    return sorted(p for p in RULES_DIR.glob("*.yaml") if p.stem in AREA_FILES)


def test_core_rules_not_generated(tmp_path):
    """A.4 ①·VL-0001 시정: 생성물 공개판이 없고, 영역 파일은 손 정본이며, 다시 만드는 길(--public-out)은 거부한다."""
    assert not (core_bundle_dir() / "rules.yaml").exists()
    files = _area_files()
    assert files, "영역 파일 없음"
    for p in files:
        text = p.read_text(encoding="utf-8")
        assert GENERATED_MARK not in text and "손 정본" in text, p.name
        assert (yaml.safe_load(text) or {}).get("schema") == RULE_SCHEMA, p.name
    rs = load_rule_set([("core", core_bundle_dir())], version="1.12.0")
    assert rs.legacy_rules == {} and len(rs.records) >= 297
    assert not [w for w in rs.warnings if "rules.yaml" in w]
    src = tmp_path / "ledger.yaml"
    src.write_text("[]\n", encoding="utf-8")
    out = tmp_path / "public.yaml"
    r = subprocess.run([sys.executable, "-m", "scripts.bundle_split", str(src), "--out", str(tmp_path / "o"),
                        "--public-out", str(out)], cwd=PLUGIN, capture_output=True, text=True,
                       encoding="utf-8", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 2 and "거부" in r.stderr
    assert not out.exists()


def test_generated_files_match_source():
    """VL-0001 재현 시험(설계 A.4 ③): 플러그인 안의 생성물은 플러그인 안 원천에서 다시 만들어져야 하고 지금 그 결과와
    같아야 한다. 고칠 길이 비공개 원천에만 있는 생성물(옛 rules.yaml)은 없어야 한다."""
    registered = {"prompts/_shared/principles.md"}   # P0 블록 — principles.yaml → check_prompts --sync-p0
    marked = sorted(p.relative_to(PLUGIN).as_posix()
                    for sub in ("bundles", "prompts", "agents", "commands")
                    for p in (PLUGIN / sub).rglob("*") if p.suffix in (".yaml", ".md", ".json")
                    and GENERATED_MARK in p.read_text(encoding="utf-8", errors="ignore"))
    assert set(marked) <= registered, marked
    from scripts import check_prompts

    assert check_prompts.p0_in_sync(PLUGIN)


def test_all_297_ids_preserved(records):
    """J.2 k5 받아들임: 옛 공개판 id 297이 모두 남는다(폐지는 retired.yaml로 옮길 뿐 지우지 않는다)."""
    want = IDS_FILE.read_text(encoding="utf-8")
    want_ids = {t for line in want.splitlines() if not line.startswith("#") for t in line.split()}
    assert len(want_ids) == 297
    have = [r.id for r in records]
    assert len(have) == len(set(have))
    retired = set()
    rf = RULES_DIR / "retired.yaml"
    if rf.is_file():
        retired = {str(r["id"]) for r in (yaml.safe_load(rf.read_text(encoding="utf-8")) or {}).get("rules") or []}
    assert want_ids <= set(have) | retired
    # 옛 꼴 보기(load_rule_specs)로도 같은 id가 읽힌다 — review_rules·교정기 대응이 쓰는 길
    assert want_ids <= set(load_rule_specs([("core", core_bundle_dir())])) | retired


def test_no_private_fields_public(records):
    """A.3·E: 공개 규칙 기록에는 시리즈 내부 칸(편별 status·문구 바꿈 표시·출처·결정 세부·옛 조항 번호·의미 대조)이 없다."""
    allowed_head = {"schema", "owner", "changes", "rules"}
    allowed_row = set(RuleRecord.model_fields)
    for p in _area_files():
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        assert set(data) <= allowed_head, p.name
        for row in data["rules"]:
            assert set(row) <= allowed_row, (p.name, row["id"], set(row) - allowed_row)
            assert not {"status", "edition", "source", "decided", "note", "equivalence", "provenance",
                        "basis"} & set(row), row["id"]
    for rec in records:
        assert rec.enforcement.status is None, rec.id          # 집행 상태는 계산값(B.3)
        # 시리즈 조항 번호는 provenance에만 — 공개 alias는 옛 P0 번호뿐(k6 부록 1)
        assert all(re.fullmatch(r"P0-\d{2}", a) for a in rec.alias), rec.id
        assert rec.scope.layer == "core"
        for h in rec.history:
            assert all(ORIGIN.match(o) for o in h.origin), (rec.id, h.origin)
        for m in rec.check:
            extra = set(m.model_dump()) - set(type(m).model_fields)
            assert extra <= {"reviewer", "tool", "pending"}, (rec.id, extra)
            d = m.model_dump()
            if d.get("tool"):
                assert d["tool"] in ("검사기", "교정기", "생성기") and not m.ref, rec.id  # 세부 도구 이름 비공개
            if d.get("reviewer"):
                assert d["reviewer"] in PUBLIC_REVIEWER.values(), rec.id
    rows = core_rows()
    assert all(r["status"] == "" for r in rows) and not [r for r in rows if "edition" in r]


# 비공개 시리즈 결정 번호 꼴 — 공개 쪽은 사용자 결정(E#)·설계 절 번호·공개 규칙 id만 쓴다(k6 리뷰 1차).
# 결정 번호와 규칙의 연결은 비공개 regression/bundles/charter_provenance.yaml·provenance.yaml에 둔다.
# 이 시험 파일은 걸리는 꼴 보기를 담아 훑기에서 뺀다.
SERIES_DECISION_ID = re.compile(
    r"D-B\d{2}|A-ㄷ\d|D-(?:FIRST|HEADLINE)|(?<![A-Za-z0-9.-])F-[1-9](?![0-9A-Za-z.-])"
    r"|(?:시리즈|결정|ref[\"']?\s*:)\s*[\"']?D[1-9](?![0-9A-Za-z.])")
_PUBLIC_TEXT = (".py", ".md", ".yaml", ".yml", ".json", ".txt", ".toml")


def test_no_series_decision_ids_public():
    """설계 E(provenance 비공개)·A.3 — 플러그인(공개 미러 대상) 어디에도 시리즈 결정 번호가 없다."""
    caught = ("시리즈 결정 D3대로", "ref: D3,", '"ref": "D3"', "'ref': 'D3'", "사용자 일괄 수락(F-1)",
              "시리즈 F-2(", "D-FIRST", "A-ㄷ2")
    assert all(SERIES_DECISION_ID.search(s) for s in caught)
    passed = ("설계 D3.5", "설계 D9", "F-10", "PLG-F-12", "결정 E28", "findings F103")
    assert not [s for s in passed if SERIES_DECISION_ID.search(s)]
    hits = []
    for p in PLUGIN.rglob("*"):
        rel = p.relative_to(PLUGIN).as_posix()
        if not p.is_file() or p.suffix not in _PUBLIC_TEXT or rel.startswith(("tests/fixtures/", "dist/")) \
                or rel == "tests/test_core_rules_k5.py" \
                or "/." in f"/{rel}" or "__pycache__" in rel:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        hits += [(rel, m.group(0)) for m in SERIES_DECISION_ID.finditer(text)]
    assert hits == []


def test_m1_trial_records_complete(records):
    """D.6: 본체 영역 M1은 상한 60 이하(헌장 밖), 사용자 일괄 수락 전 후보는 trial + decided_by agent,
    설계가 이름을 댄 M1(D.5·D.7, k6)은 active. M1 꼴(E절)을 갖춘다."""
    from techdoc_core.rules.charter import part_of

    m1 = [r for r in records if r.level == "M1"]
    assert 0 < len([r for r in m1 if part_of(r.id) is None]) <= M1_LIMIT
    assert not [r.id for r in records if r.level == "M0" and part_of(r.id) is None]   # M0은 헌장뿐(k6)
    for r in m1:
        if r.lifecycle.status == "trial":       # k5 후보(agent) 또는 설계가 시범으로 이름을 댄 것(promote_when)
            assert any(h.decided_by == "agent" for h in r.history) or r.lifecycle.promote_when, r.id
        else:
            assert r.lifecycle.status == "active", r.id
            assert any(h.decided_by == "사용자" and h.method == "설계 승인(k6)" for h in r.history), r.id
        assert r.examples and r.examples.bad and r.examples.good, r.id
        assert r.exceptions and r.exceptions.deviation == "record", r.id
        assert r.review_by and r.tests, r.id
        assert (r.achieve and r.check) or r.enforcement.plan is not None, r.id
        for t in r.tests:
            assert (PLUGIN / t.split("::")[0]).is_file(), (r.id, t)
    # S는 active — 물러난 규칙(deprecated)은 대체 규칙이 있어야 한다(G-01 ⑤, k6 Q7-030b → QF-007)
    for r in records:
        if r.level == "S" and r.lifecycle.status != "active":
            assert r.lifecycle.status == "deprecated" and r.lifecycle.replaced_by, r.id


def test_legacy_view_roundtrip_all_entry_kinds():
    """옛 enforce 항목 네 꼴(게이트·검토·도구·교정기)이 규칙 기록 수단으로 갔다가 같은 차례로 돌아온다."""
    enforce = [{"gate": "V2", "level": "막음"},
               {"review": "조정자", "level": "사람", "perspective": "consistency"},
               {"tool": "교정기", "level": "기록만", "pending": "본체 교정기 없음"},
               {"tool": "생성기", "level": "구조"}, {"tool": "검사기", "level": "경고"},
               {"fixer": "FX-terms"}]
    achieve, check = enforce_to_means(enforce)
    assert [m["means"] for m in check] == ["gate", "review", "fixer", "template", "gate"]
    assert achieve == [{"means": "fixer", "ref": "FX-terms"}]
    assert means_to_enforce(achieve, check) == enforce
    with pytest.raises(LegacyViewError):
        enforce_to_means([{"gate": "V2", "level": "막음", "note": "x"}])
    with pytest.raises(LegacyViewError):
        enforce_to_means([{"review": "조정자", "level": "막음", "perspective": "consistency"}])


def test_legacy_view_carries_design_judgment(records):
    """출력·디자인 판정(design_class)은 옛 꼴 보기에서 basis(= rationale)로 되비친다."""
    rows = {r["id"]: r for r in core_rows()}
    judged = [r for r in records if r.design_class and r.id in rows]   # 새 접두 id(k6 QG-)는 옛 꼴 보기에 없음
    assert len(judged) > 30
    for r in judged:
        assert rows[r.id]["design_class"] == r.design_class and rows[r.id]["basis"] == r.rationale
