"""F115 — V87 TechDoc 표준 계획 문서 인용을 문서 종류 기본 꼴로 (v1.12-f14).

본체(분야 무관 문서)에는 두지 않는다 — 「PRD」 같은 일반어 오탐을 피하려고. 기본 문서 종류
`tech_report`(플러그인 프로젝트의 기본)와 책 꼴 `methodology` 묶음이 `extra.leak.plan_docs`를 싣는다.
"""
from pathlib import Path

import pytest

import techdoc_core.qc.gates  # noqa: F401
from techdoc_core.qc.config import load_config
from techdoc_core.qc.registry import REGISTRY, sample_model

PLUGIN = Path(__file__).resolve().parents[1]
STANDARD = ["PRD.md", "progress.md", "writing_plan.md", "toc/toc.md", "checkpoints/"]


def _kind_extra(tmp_path: Path, kind: str) -> dict:
    (tmp_path / "techdoc.project.yaml").write_text(f"kind: {kind}\n", encoding="utf-8")
    return load_config(tmp_path).extra


def _v87(text: str, extra: dict | None = None):
    return REGISTRY["V87"](sample_model(tree={"a.md": text}, extra=extra or {})).findings


@pytest.mark.parametrize("kind", ["tech_report", "methodology"])
def test_f115_prd_section_ref_flagged_in_tech_report(tmp_path, kind):
    """문서 종류 기본으로 「PRD §n」·「PRD REQ-n」이 잡힌다 — 설정 없이."""
    extra = _kind_extra(tmp_path, kind)
    text = "요구는 둘이다(PRD §1.2). 우선순위는 PRD REQ-003을 따른다.\n"
    out = _v87(text, extra)
    assert [f.msg.split(" — ")[0] for f in out] == ["plan_doc: 계획 문서 인용 「PRD §1.2」",
                                                    "plan_doc: 계획 문서 인용 「PRD REQ-003」"]
    # 본체(문서 종류 묶음 없음)는 그대로 — 「PRD」 일반어 오탐을 피한다
    assert _v87(text) == []


def test_f115_plan_doc_names_flagged(tmp_path):
    """표준 계획 문서 이름(파일·폴더)이 독자 글에 나오면 지적, 「PRD」 낱말만으로는 아님."""
    extra = _kind_extra(tmp_path, "tech_report")
    assert extra["leak"]["plan_docs"] == STANDARD
    for name in STANDARD:
        out = _v87(f"자세한 것은 {name}에 적었다.\n", extra)
        assert len(out) == 1 and name in out[0].msg, name
    for ok in ("PRD는 제품 요구 문서의 줄임말이다.\n", "진행(progress) 상황은 표와 같다.\n",
               "체크포인트(checkpoints)를 둔다.\n", "목차는 toc 형식으로 낸다.\n"):
        assert _v87(ok, extra) == [], ok
    # 코드·링크 주소 안은 독자에게 보이지 않는다
    assert _v87("`PRD.md` · [계획](checkpoints/a.md)\n", extra) == []


def test_f115_project_plan_docs_via_file_patterns(tmp_path):
    """프로젝트 고유 계획 문서는 `extra.leak.file_patterns` — 문서 종류 기본(plan_docs)은 그대로 남는다."""
    (tmp_path / "techdoc.project.yaml").write_text(
        "extra:\n  leak:\n    file_patterns: [case_plan.md, tool_selection.md]\n", encoding="utf-8")
    extra = load_config(tmp_path).extra
    assert extra["leak"]["plan_docs"] == STANDARD
    out = _v87("계획은 case_plan.md와 PRD §2에 있다.\n", extra)
    assert sorted(f.msg.split(":")[0] for f in out) == ["filename", "plan_doc"]


def test_f115_command_doc_has_example():
    doc = (PLUGIN / "commands" / "techdoc-qc.md").read_text(encoding="utf-8")
    assert "PRD §" in doc and "checkpoints/" in doc
    i = doc.index("file_patterns: [")
    assert "case_plan.md" in doc[i:i + 200]
