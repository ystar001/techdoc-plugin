"""standard 카드 분량 하한 — 판정과 문구가 같은 유효 설정 값을 쓴다 (v1.12-f4, v1.11-c 리뷰)."""
import json

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import load_gate_specs
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import layer_dirs, load_config
from techdoc_core.qc.engine import run_qc
from techdoc_core.qc.registry import REGISTRY, sample_model


def _doc(n_chars: int) -> dict:
    return {"sections": [{"section_id": "1.1", "html_content": "<p>개요</p>"}],
            "tech_cards": [{"id": "1.1.1", "name": "t", "blocks": {"overview": "가" * n_chars}}]}


def _run(model):
    return REGISTRY["PLG-CQ-undersized_cards"](model)


# E35(v1.13): 분량은 기록만 — 문구가 「최소 N자」(옛 값)에서 「측정 기준 N자 미만」으로 바뀌었다(기준 값은 그대로).
def test_undersized_message_matches_effective_floor():
    m = sample_model(standard={"doc": _doc(700)}, extra={"check_quality": {"card_min_chars": 800}})
    out = _run(m)
    assert len(out.findings) == 1
    assert "측정 기준 800자" in out.findings[0].msg and "1500" not in out.findings[0].msg
    m = sample_model(standard={"doc": _doc(700)}, extra={"check_quality": {"card_min_chars": 2000}})
    assert "측정 기준 2000자" in _run(m).findings[0].msg


def test_effective_floor_decides_not_constants():
    """1,000자 카드: 기준 800이면 기록 없음, 설정이 없으면(CLI 기본) 1500 상수 그대로 기록."""
    ok = sample_model(standard={"doc": _doc(1000)}, extra={"check_quality": {"card_min_chars": 800}})
    assert _run(ok).findings == []
    legacy = sample_model(standard={"doc": _doc(1000)})
    out = _run(legacy)
    assert len(out.findings) == 1 and "측정 기준 1500자" in out.findings[0].msg


def test_kind_floor_800_used_in_qc(tmp_path):
    out = tmp_path / "output"
    out.mkdir()
    (out / "document_draft.json").write_text(json.dumps(_doc(1000), ensure_ascii=False),
                                             encoding="utf-8")
    cfg = load_config(tmp_path)
    assert cfg.extra["check_quality"]["card_min_chars"] == 800
    report = run_qc(build_model(tmp_path, cfg), load_gate_specs(layer_dirs(cfg)),
                    dict(REGISTRY), cfg)
    row = next(r for r in report["results"] if r["gate"] == "PLG-CQ-undersized_cards")
    assert row["count"] == 0


def test_cli_default_floor_unchanged():
    from scripts.check_quality import measure_document
    from techdoc_core.models import Document

    res = measure_document(Document.from_dict(_doc(1000)))
    issue = next(i for i in res["issues"] if i["metric"] == "undersized_tech_cards")
    assert "측정 기준 1500자" in issue["action"] and issue["severity"] == "INFO"  # E35 — 옛 값 FAIL
