"""v1.14 Task 6 — 제작 낱말 원인 고침: 섹션 요약 제목·장 제목으로 부르기·V87 제작 말·V95 가리키기만."""
import re
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.qc.registry import ADVISORY_KIND, PILOT_KIND, REGISTRY, sample_model

PLUGIN = Path(__file__).resolve().parents[1]


def _v87(text):
    return REGISTRY["V87"](sample_model(tree={"a.md": text})).findings


def _prod(text):
    return [f for f in _v87(text) if f.msg.startswith("prod_word:")]


def test_v87_prod_words():
    assert len(_prod("이번 자료에서 보듯 값이 오른다.\n")) == 1
    assert len(_prod("C2장에서 다룬 방법을 쓴다.\n")) == 1
    assert len(_prod("A1장과 같다.\n")) == 1
    assert len(_prod("섹션 요약\n")) == 1
    assert len(_prod("본조사에서 확인했다.\n")) == 1
    assert len(_prod("기획에서 정한 대로 한다.\n")) == 1
    assert len(_prod("기획 때 정한 대로 한다.\n")) == 1
    # 기관·사업 이름은 제외 — 낱말 머리에서도 통한다
    assert _prod("국가기획원은 1960년대에 세워졌다.\n") == []
    assert _prod("기획재정부는 예산을 맡는다.\n") == []
    assert _prod("농업기획단이 사업을 맡았다.\n") == []
    assert _prod("3장에서 다룬 방법을 쓴다.\n") == []


def test_v87_prod_word_is_advisory():
    fs = _prod("이번 자료에서 보듯 값이 오른다.\n")
    assert fs[0].kind == ADVISORY_KIND


def _v95(body):
    model = sample_model(cards={"1.1": {"sections": {"s1": {"title": "본문", "body": body}}}})
    return REGISTRY["V95"](model).findings


TBL = "| 방식 | 효율 |\n|---|---|\n| A | 1 |\n| B | 2 |\n"


def test_v95_pointer_only():
    fs = _v95(TBL + "\n**표 2.** 방식별 효율\n\n방식별 효율은 표 2와 같다.")
    assert len(fs) == 1
    fs = _v95(TBL + "\n**표 2.** 방식별 효율\n\n조사 결과는 표 2에 정리했다.")
    assert len(fs) == 1 and fs[0].kind == ADVISORY_KIND
    assert _v95(TBL + "\n**표 2.** 방식별 효율\n\n표 2에서 보듯 방식 B가 두 배 빠르므로 B를 고른다.") == []
    # 가리키면서 판단도 담은 문장은 0
    assert _v95(TBL + "\n**표 2.** 방식별 효율\n\n방식별 효율은 표 2와 같으므로 B를 고른다.") == []


FLOW = ("```mermaid\nflowchart LR\n  A[수집] --> B[정제] --> C[분석] --> D[보고]\n```\n\n"
        "**그림 1.** 처리 흐름\n\n")


def test_v95_flowchart_relisted_trial():
    body = FLOW + "1. 수집 단계에서 자료를 모은다.\n2. 정제 단계에서 오류를 거른다.\n3. 분석 단계에서 값을 낸다.\n4. 보고 단계에서 알린다."
    fs = _v95(body)
    assert len(fs) == 1 and fs[0].kind == PILOT_KIND


def test_v95_flowchart_list_with_other_content_is_clean():
    body = FLOW + "1. 첫 일을 한다.\n2. 둘째 일을 한다.\n3. 셋째 일을 한다.\n4. 넷째 일을 한다."
    assert _v95(body) == []
    short = FLOW + "1. 수집 단계에서 자료를 모은다.\n2. 정제 단계에서 오류를 거른다."
    assert _v95(short) == []


def test_md_export_heading():
    from techdoc_core.renderers.md_export import MarkdownExporter

    md = MarkdownExporter()._html_to_markdown('<div class="section-summary"><p>핵심 한 줄</p></div>')
    assert "> **이 장에서 기억할 것**" in md and "섹션 요약" not in md


def test_prompts_no_section_summary_title():
    for rel in ("prompts/section_analysis.md", "prompts/section_write.md", "agents/techdoc-writer.md"):
        text = (PLUGIN / rel).read_text(encoding="utf-8")
        stripped = text.replace("section-summary", "")
        assert "섹션 요약" not in re.sub(r"이전 섹션 요약", "", stripped), rel
        assert "이 장에서 기억할 것" in text, rel
        assert "번호 대신 제목" in text, rel


def test_v87_prod_word_boundaries_review():
    """Task 6 리뷰 I1·Minor — 장 id 뒤 경계, 일반 뜻 「기획에서」, 「이번 자료집」·「본조사업」 오탐."""
    for ok in ("A1장비는 새것이다.", "M3장치를 쓴다.", "Z1장력을 잰다.",
               "정책 기획에서 정했다.", "사업 기획에서 정했다.",
               "이번 자료집을 낸다.", "본조사업을 맡는다."):
        assert _prod(ok + "\n") == [], ok
    for bad in ("C2장에서 다룬다.", "A1장과 같다.", "B3장의 값이다.", "앞은 C2장.",
                "기획에서 정한 대로 한다.", "이번 자료에서 보듯", "본조사에서 확인했다."):
        assert len(_prod(bad + "\n")) == 1, bad


def test_v87_prod_word_double_josa():
    """Task 6 리뷰 2회차 — 겹 조사(에서는·에서도)도 세 갈래 모두 잡는다."""
    for bad in ("C2장에서는 다룬다.", "C2장에서도 다룬다.", "이번 자료에서는 보듯", "본조사에서도 확인했다.",
                "기획에서는 정한 대로 한다."):
        assert len(_prod(bad + "\n")) == 1, bad
    assert _prod("A1장비는 새것이다.\n") == []
