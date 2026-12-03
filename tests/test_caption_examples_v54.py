"""검증 V-54·V-77 — 지시문 캡션 예시는 qc가 읽는 꼴, 캡션 번호는 범위 표기 오검출이 아니다.

V-54: 지시문 예시(「그림 3-2 관수 제어 흐름」, 번호 뒤 마침표 없음)대로 쓰면 qc V6이 캡션을 못 찾아 막고, V12는
번호를 카드마다 1부터 본다. `check_prompts`의 `caption_examples` 검사가 지시문·에이전트·명령 문서의 캡션 예시를
`is_caption_line`·V6 캡션 판독·V12 번호 체계(`<카드 id>-<카드 안 순번>`)로 본다.
V-77: V94 NT-02(범위는 물결표)가 「표 1.1-1」「그림 2.4-1」 같은 도표 번호를 범위로 잡지 않는다.
"""
from __future__ import annotations

from pathlib import Path

from scripts import check_prompts as cp
from techdoc_core.text.caption import is_caption_line

ROOT = Path(__file__).resolve().parents[1]


def test_v54_all_prompt_caption_examples_are_caption_lines():
    found = []
    for p in cp.caption_example_files(ROOT):
        for line_no, ex, origin in cp.caption_examples(p.read_text(encoding="utf-8")):
            found.append((p.name, line_no, ex))
            assert origin in ("md", "json")
            assert is_caption_line(ex), f"{p.name}:{line_no} 캡션 예시가 캡션 줄이 아님: {ex!r}"
    assert any(n == "card_layout_conventions.md" for n, _, _ in found), "정본 캡션 예시가 없다"
    assert cp.check_caption_examples(ROOT) == []


def _mini_root(tmp_path: Path, body: str) -> Path:
    (tmp_path / "prompts").mkdir(parents=True)
    (tmp_path / "prompts" / "x.md").write_text(cp.INCLUDE_BLOCK + "\n# 지시문\n\n" + body + "\n",
                                               encoding="utf-8")
    return tmp_path


def test_v54_check_prompts_flags_bad_example(tmp_path, capsys):
    root = _mini_root(tmp_path, '- 번호는 캡션 앞에(예: `"caption": "그림 3-2 관수 제어 흐름"`).')
    assert cp.main(["--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "caption_examples" in out and "그림 3-2" in out


def test_v54_check_prompts_flags_md_example_without_period_and_bad_number(tmp_path, capsys):
    body = "예시:\n\n```markdown\n**표 3-2** 관측 항목\n\n**그림 1.1-1.** 관수 제어 흐름\n```\n"
    root = _mini_root(tmp_path, body)
    problems = cp.check_caption_examples(root)
    assert len(problems) == 1 and "표 3-2" in problems[0]


def test_v54_off_canon_bracket_and_colon_examples_flagged(tmp_path):
    """정본 밖 꼴(대괄호·꺾쇠·쌍점)도 예시로 잡혀 지적된다 — fix round 1 Minor 2."""
    body = "꼴: `[그림 1.2] 관수 흐름` · `<표 1> 관측 항목` · `그림 1.1-1: 관수 흐름`"
    problems = cp.check_caption_examples(_mini_root(tmp_path, body))
    assert len(problems) == 3 and all(cp.CAPTION_EXAMPLES in p for p in problems)


def test_v54_canonical_examples_pass(tmp_path):
    body = ("정본: `**표 1.1-1.** 관측 항목과 주기` · JSON `\"caption\": \"그림 1.1-1. 관수 제어 흐름\"`\n\n"
            "본문 참조 `표 1.1-1에서 보듯` 은 캡션 예시가 아니다.")
    root = _mini_root(tmp_path, body)
    assert cp.check_caption_examples(root) == []
    assert cp.main(["--root", str(root)]) == 0


def _v94_hits(body: str) -> list[str]:
    from techdoc_core.qc.gates.terms import v94_style_prohibitions
    from techdoc_core.qc.registry import sample_model

    model = sample_model(cards={"1.1": {"sections": {"s": {"body": body}}}})
    return [f.msg for f in v94_style_prohibitions(model).findings if "NT-02" in f.msg]


def test_v77_caption_number_not_range():
    body = ("**표 1.1-1.** 개요 항목\n\n"
            "**그림 2.4-1.** 원격 제어 흐름\n\n"
            "표 1.1-1 개요를 먼저 보고 그림 2.4-1 원격 제어 흐름과 그림 2-2 자료를 견준다.\n\n"
            "그림 II.8-1 자료와 표 A.1-3 개선안을 함께 본다.\n")
    assert _v94_hits(body) == []
    real = "자료는 2019-2021년에 모았다.\n\n분량은 2,500-3,500자로 쓴다.\n"
    assert len(_v94_hits(real)) == 2
    # 도표 개수 범위(번호 뒤 빈칸 없음)는 진짜 범위다 — fix round 1 Minor 1
    assert len(_v94_hits("카드마다 그림 2-3개를 둔다.\n\n표 3-5개를 만든다.\n")) == 2
