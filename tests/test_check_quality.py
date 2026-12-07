"""Plan E — check_quality self-model 모드 지원 (F5) tests.

기존 measure_document(standard 모드)는 별도 통합 테스트로 검증되며,
본 테스트는 v1.1.3에 추가된 self-model 모드 진입점·라우팅에 집중한다.
"""

from __future__ import annotations

import json
from pathlib import Path


def _write_self_model_card(cards_dir: Path, card_id: str, body_text: str) -> None:
    cards_dir.mkdir(parents=True, exist_ok=True)
    (cards_dir / f"{card_id}_card.json").write_text(
        json.dumps({
            "id": card_id,
            "name": "T",
            "sections": {
                "sec1_definition_scope": {"body": body_text},
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )


def test_undefined_abbreviation_detected():
    # 풀이 없이 처음 등장한 약어 → 미정의로 카운트
    from scripts.check_quality import check_abbreviation_consistency

    n = check_abbreviation_consistency("본문에서 XYZ 기술을 쓴다.", defined=set())
    assert n >= 1


def test_defined_abbreviation_not_flagged():
    from scripts.check_quality import check_abbreviation_consistency

    n = check_abbreviation_consistency("사물인터넷(IoT) 기반. 이후 IoT 재등장.", defined={"IOT"})
    assert n == 0


def test_terminology_consistency_uses_glossary():
    # glossary 용어가 본문에 일관 사용되는지 — 변형 발견 시 카운트
    from scripts.check_quality import check_terminology_consistency

    miss = check_terminology_consistency("데이타 처리", glossary={"데이터": "data"})
    assert miss >= 1


def test_run_quality_check_unknown_mode(tmp_path):
    from scripts.check_quality import run_quality_check

    result = run_quality_check(tmp_path)
    assert result["mode"] == "unknown"
    assert result.get("total_fail", 0) == 0


def test_run_quality_check_self_model_pass(tmp_path):
    from scripts.check_quality import run_quality_check

    _write_self_model_card(tmp_path / "cards", "1.1", "내용 " * 8000)  # 16k자
    result = run_quality_check(tmp_path)
    assert result["mode"] == "self_model"
    assert result["phase_a"]["total_cards"] == 1
    assert result["total_fail"] == 0


def test_run_quality_check_self_model_short_body_warns_by_default(tmp_path):
    """E35(v1.13): 짧은 본문은 기록(INFO)만 — FAIL·경고 없음.

    옛 값(v1.12-f6, E18 1): 설정 없는 CLI는 짧은 본문을 경고 — total_warning >= 1.
    """
    from scripts.check_quality import run_quality_check

    _write_self_model_card(tmp_path / "cards", "1.1", "짧음")
    result = run_quality_check(tmp_path)
    assert result["mode"] == "self_model"
    assert result["total_fail"] == 0 and result["total_warning"] == 0
    assert [i["severity"] for i in result["cards"][0]["issues"]] == ["INFO"]


def test_run_quality_check_self_model_fail_on_short_body_with_series_config(tmp_path):
    """E35(v1.13): 시리즈 설정(size_fail_ratio)이 있어도 분량은 기록(INFO)만 — FAIL 없음.

    옛 값(v1.10.2 계약): 임계 절반 미만은 FAIL — total_fail >= 1.
    """
    from scripts.check_quality import run_quality_check

    out = tmp_path / "output"
    _write_self_model_card(out / "cards", "1.1", "짧음")
    from tests.test_check_quality_cli_size import SERIES_YAML

    (tmp_path / "techdoc.project.yaml").write_text(SERIES_YAML, encoding="utf-8")
    result = run_quality_check(out)
    assert result["total_fail"] == 0
    msgs = [i["msg"] for i in result["cards"][0]["issues"] if i["severity"] == "INFO"]
    assert msgs and "절반 미만" in msgs[0]


def test_run_quality_check_self_model_detects_variant_body_keys(tmp_path):
    """F1 변형: body 대신 narrative/content 사용해도 char count 합산."""
    from scripts.check_quality import run_quality_check

    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "5.6.L2_card.json").write_text(json.dumps({
        "id": "5.6.L2",
        "sections": {
            "sec3_trends": {"narrative": "동향 본문 " * 3000},  # narrative 변형
            "sec5_limits": {"content": "한계 본문 " * 3000},    # content 변형
        },
    }, ensure_ascii=False), encoding="utf-8")

    result = run_quality_check(tmp_path)
    # 합산이 정상 동작하면 6000+ chars로 L2 임계(10000) 근처
    cards_result = result.get("cards", [])
    assert cards_result
    assert cards_result[0]["chars"] > 5000


def test_check_quality_cli_dir_mode_writes_report(tmp_path):
    """CLI: -i <directory> → self_model 자동 판별 + quality_report.json 저장."""
    import sys as _sys

    from scripts.check_quality import main as cq_main

    _write_self_model_card(tmp_path / "cards", "2.1", "충분한 본문 " * 5000)

    argv_backup = list(_sys.argv)
    try:
        _sys.argv = [
            "check_quality", "-i", str(tmp_path),
            "-o", str(tmp_path / "quality_report.json"),
        ]
        rc = cq_main()
    finally:
        _sys.argv = argv_backup

    report_path = tmp_path / "quality_report.json"
    assert report_path.exists()
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["mode"] == "self_model"
    # 충분히 긴 본문이면 PASS, exit 0
    assert rc == 0


# ── 서식 게이트 (format_gate 통합, F27·F28·F30) ──────────────────────────────

FIX = Path(__file__).parent / "fixtures" / "cards"


def test_collect_body_text_str_direct():
    from scripts.check_quality import _collect_body_text

    assert _collect_body_text("본문 그대로") == "본문 그대로"


def test_collect_body_text_title_body_dict_excludes_title():
    from scripts.check_quality import _collect_body_text

    node = {"title": "§1 정의·범위", "body": "본문 내용"}
    assert _collect_body_text(node) == "본문 내용"


def test_collect_body_text_variant_keys_and_blocks():
    from scripts.check_quality import _collect_body_text

    assert _collect_body_text({"narrative": "N"}) == "N"
    assert _collect_body_text({"content": "C"}) == "C"
    assert _collect_body_text({"blocks": [{"body": "B1"}, {"body": "B2"}]}) == "B1\nB2"


def test_self_model_card_merges_format_metrics():
    from scripts.check_quality import _check_self_model_card

    r = _check_self_model_card(FIX / "format_dirty.json")
    assert "format" in r
    fmt_issues = [i for i in r["issues"] if "metric" in i]
    metrics = {i["metric"] for i in fmt_issues}
    assert "inline_hierarchy" in metrics
    assert "redundant_summary" in metrics
    # 기본 모드: 서식 이슈는 전부 WARNING (사이즈 축과 무관하게 format은 비차단)
    assert all(i["severity"] == "WARNING" for i in fmt_issues)


def test_self_model_card_strict_fails_structural():
    from scripts.check_quality import _check_self_model_card

    r = _check_self_model_card(FIX / "format_dirty.json", strict=True)
    assert any(
        i["severity"] == "FAIL" and i.get("metric") == "inline_hierarchy"
        for i in r["issues"]
    )
    assert r["status"] == "FAIL"


def test_self_model_card_clean_passes_format():
    from scripts.check_quality import _check_self_model_card

    r = _check_self_model_card(FIX / "format_clean.json")
    assert all(i.get("metric") != "inline_hierarchy" for i in r["issues"])
    assert r["format"]["inline_hierarchy"] == 0


def test_self_model_card_baseline_regression_warns():
    from scripts.check_quality import _check_self_model_card

    r = _check_self_model_card(
        FIX / "format_baseline_after.json",
        baseline_path=FIX / "format_baseline_before.json",
    )
    assert r["format"]["ref_loss"] == 1
    assert any(i.get("metric") == "ref_loss" for i in r["issues"])


def test_self_model_card_missing_baseline_warns_gracefully():
    from scripts.check_quality import _check_self_model_card

    r = _check_self_model_card(
        FIX / "format_clean.json",
        baseline_path=FIX / "does_not_exist.json",
    )
    # baseline 누락은 graceful WARN (FAIL로 escalate하지 않음 — 사이즈 축과 분리)
    baseline_issues = [i for i in r["issues"] if i.get("metric") == "baseline"]
    assert baseline_issues
    assert all(i["severity"] == "WARNING" for i in baseline_issues)


def _mk_cards_dir(tmp_path, *fixture_names):
    cards = tmp_path / "cards"
    cards.mkdir()
    for name in fixture_names:
        src = (FIX / name).read_text(encoding="utf-8")
        dest = name.replace("format_", "").replace(".json", "_card.json")
        (cards / dest).write_text(src, encoding="utf-8")
    return tmp_path


def test_measure_self_model_aggregates_format_counts(tmp_path):
    from scripts.check_quality import measure_self_model

    out = _mk_cards_dir(tmp_path, "format_dirty.json", "format_clean.json")
    r = measure_self_model(out)
    assert r["phase_a"]["format_warn_cards"] >= 1
    assert r["phase_a"]["format_fail_cards"] == 0  # 기본 WARNING


def test_measure_self_model_strict_counts_fail(tmp_path):
    from scripts.check_quality import measure_self_model

    out = _mk_cards_dir(tmp_path, "format_dirty.json")
    r = measure_self_model(out, strict=True)
    assert r["phase_a"]["format_fail_cards"] == 1
    assert r["total_fail"] >= 1


# ── 캡션 정합 게이트 (F42) ──────────────────────────────────────────────────


def test_check_captions_distinguishes_def_and_ref():
    from scripts.check_quality import check_captions

    text = "표 10-1. 관수 파라미터\n본문에서 표 10-1 참조.\n표 10-2. 토양 수분"
    r = check_captions(text)
    assert r["duplicate"] == []       # 표 10-1은 정의 1회·참조 1회 → 중복 아님
    assert r["gap"] == []
    assert r["dangling_ref"] == []


def test_check_captions_flags_duplicate_gap_dangling():
    from scripts.check_quality import check_captions

    text = (
        "표 10-1. 첫 표\n"
        "표 10-1. 중복 정의\n"      # duplicate
        "표 10-4. 결번 뒤 표\n"      # gap: 10-2, 10-3 누락
        "본문은 표 10-9 참조.\n"     # dangling: 정의 없음
    )
    r = check_captions(text)
    assert r["duplicate"] == ["표 10-1"]
    assert r["gap"] == ["표 10-2", "표 10-3"]
    assert r["dangling_ref"] == ["표 10-9"]


def test_measure_self_model_reports_caption_issues(tmp_path):
    from scripts.check_quality import measure_self_model

    _write_self_model_card(tmp_path / "cards", "1.1",
                           "표 10-1. 첫 표\n표 10-1. 중복\n표 10-4. 결번 뒤")
    r = measure_self_model(tmp_path)
    cap = r["phase_a"]["caption_issues"]
    assert "표 10-1" in cap["duplicate"]
    assert {"표 10-2", "표 10-3"} <= set(cap["gap"])
    # 캡션 이슈가 warning 총계에 반영되고 _body_text는 리포트에서 제거됨
    assert r["total_warning"] >= 3
    assert all("_body_text" not in c for c in r["cards"])


def test_run_quality_check_threads_args(tmp_path):
    from scripts.check_quality import run_quality_check

    out = _mk_cards_dir(tmp_path, "format_dirty.json")
    r = run_quality_check(out, strict=True)
    assert r["mode"] == "self_model"
    assert r["total_fail"] >= 1


def test_run_quality_check_backward_compatible(tmp_path):
    from scripts.check_quality import run_quality_check

    # 인자 없이 호출 → 기존 키 보존 + JSON 직렬화 안전(회귀 지표 null 포함)
    out = _mk_cards_dir(tmp_path, "format_clean.json")
    r = run_quality_check(out)
    assert r["mode"] == "self_model"
    assert "cards" in r and "overall" in r
    json.dumps(r, ensure_ascii=False)
