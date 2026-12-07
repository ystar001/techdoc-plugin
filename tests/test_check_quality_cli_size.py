"""CLI `check_quality`의 분량표 (v1.12 f6, 결정 D-2 · E18 1).

설정 없는 CLI는 카드 분량을 절대 값으로 FAIL 내지 않는다(하한 경고만, 글을 늘리라고 강요하지 않음).
시리즈 값(S 14,000 등 + 절반 미만 FAIL)은 시리즈 설정 `extra.check_quality`로 되살린다.

E35(v1.13): 분량은 어느 설정에서나 기록(INFO)만이다 — 시리즈 값은 측정 기준으로만 쓰이고 FAIL·경고는 없다.
"""
from __future__ import annotations

import json
import sys

import pytest

from tests.test_legacy_wrapper_contract import (
    EXPECTED_CQ,
    EXPECTED_CQ_SERIES,
    _cq_run,
    _write,
)

SERIES_YAML = (
    "kind: tech_report\n"
    "extra:\n"
    "  check_quality:\n"
    "    size_thresholds: {S: 14000, L1: 7000, L2: 10000, L3: 5000, P0: 5000, \"?\": 8000}\n"
    "    size_fail_ratio: 0.5\n"
)


def _card(root, cid, n):
    _write(root / "output" / "cards" / f"{cid}_card.json",
           {"schema_version": "0.2.0", "sections": {"s1": {"body": "가" * n}}})
    return root / "output"


def test_cli_default_no_absolute_size_fail(tmp_path):
    """설정 없는 CLI — 아주 짧은 카드도 기록(INFO)만, 하한 위 5,000자는 지적 없음.

    E35(v1.13): 옛 값 — 1.1 상태 WARNING(하한 미만 경고). 지금은 PASS + 분량 기록 한 줄.
    """
    from scripts import check_quality

    _card(tmp_path, "1.1", 100)       # 측정 기준(800) 미만 → 기록
    _card(tmp_path, "1.2", 5000)      # 시리즈 표라면 기록됐을 분량 → 지적 없음
    res = check_quality.run_quality_check(tmp_path / "output")
    by = {c["path"].rsplit("\\", 1)[-1].rsplit("/", 1)[-1]: c for c in res["cards"]}
    assert res["total_fail"] == 0
    assert by["1.1_card.json"]["status"] == "PASS"
    assert [i["severity"] for i in by["1.1_card.json"]["issues"]] == ["INFO"]
    assert not [i for i in by["1.2_card.json"]["issues"] if "metric" not in i]


@pytest.mark.parametrize("name", [n for n in EXPECTED_CQ if n.startswith("self_model")])
def test_cli_series_config_restores_v1102_contract(tmp_path, name):
    """시리즈 설정(size_thresholds + size_fail_ratio)을 주어도 분량은 기록만(E35) — 지문 고정.

    옛 계약(v1.10.2와 같은 결과)은 EXPECTED_CQ_SERIES 주석에 옛 값으로 남겼다.
    """
    _write(tmp_path / "techdoc.project.yaml", SERIES_YAML)
    assert _cq_run(tmp_path, name) == EXPECTED_CQ_SERIES[name]


def test_cli_series_config_applies_to_self_model_only_keys(tmp_path):
    """size_fail_ratio만 없는 시리즈 설정 — 측정 기준은 시리즈 값, 판정은 없음(기록만).

    E35(v1.13): 옛 값 — 분량 지적 WARNING. 지금은 기록(INFO) — 상태에 남는 경고는 서식 지적뿐.
    """
    from scripts import check_quality

    _write(tmp_path / "techdoc.project.yaml",
           "kind: tech_report\nextra:\n  check_quality:\n    size_thresholds: {S: 14000}\n")
    _card(tmp_path, "1.1", 3000)
    res = check_quality.run_quality_check(tmp_path / "output")
    assert res["total_fail"] == 0
    size = [i for i in res["cards"][0]["issues"] if "metric" not in i]  # 서식 지적(시각 밀도)은 따로
    assert [i["severity"] for i in size] == ["INFO"] and "14000" in size[0]["msg"]


def test_autopilot_quality_fail_still_triggers_on_real_fail(tmp_path, monkeypatch, capsys):
    """분량 FAIL이 사라져도 진짜 FAIL(깨진 카드 JSON)은 total_fail → quality_fail 트리거 + 종료 코드 2."""
    from scripts import check_quality
    from scripts.autopilot import triggers

    out = _card(tmp_path, "1.1", 5000)
    _write(out / "cards" / "broken_card.json", "{ 깨진 JSON")
    res = check_quality.run_quality_check(out)
    assert res["total_fail"] == 1
    assert triggers.check_quality_fail(res, max_warnings=99) == "quality_fail"
    report = tmp_path / "q.json"
    monkeypatch.setattr(sys, "argv", ["check_quality", "-i", str(out), "-o", str(report)])
    assert check_quality.main() == 2
    assert json.loads(report.read_text(encoding="utf-8"))["total_fail"] == 1
    capsys.readouterr()


def test_cli_size_policy_read_from_kind_config(tmp_path):
    """techdoc.project.yaml이 있으면 CLI도 문서 종류 묶음 값을 쓴다 — 파일이 깨졌으면 범용 기본."""
    from scripts import check_quality

    _write(tmp_path / "techdoc.project.yaml", "kind: [깨진")
    _card(tmp_path, "1.1", 100)
    res = check_quality.run_quality_check(tmp_path / "output")
    assert res["total_fail"] == 0
