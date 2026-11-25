"""같은 틀 되풀이 게이트 V88 (v1.11-b Task 7 — 신규, F88).

원리로 정의한 게이트라 합성 fixture로만 시험한다(E17).
"""
import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.engine import run_selftests
from techdoc_core.qc.gates.repeat import chapter_of, heading_head
from techdoc_core.qc.registry import REGISTRY, sample_model


def _frame(head, n, sep=" — ", level="##"):
    return "".join(f"{level} {i}. {head}{sep}항목 {i}\n\n본문.\n\n" for i in range(1, n + 1))


def _f(tree, **kw):
    return REGISTRY["V88"](sample_model(tree=tree, **kw)).findings


def test_v88_registered_with_samples_and_spec():
    assert len(REGISTRY["V88"].samples) >= 2
    assert run_selftests({"V88": REGISTRY["V88"]}) == []
    spec = load_gate_specs([("core", core_bundle_dir())])["V88"]
    assert spec.layer == "본체" and spec.level == "경고"


def test_v88_counts_heads_over_three():
    assert _f({"3장/3.1. 가.md": _frame("무엇을 정하나", 3)}) == []
    out = _f({"3장/3.1. 가.md": _frame("무엇을 정하나", 5)})
    assert [f.loc for f in out] == ["3장/3.1. 가.md:13", "3장/3.1. 가.md:17"]
    assert "무엇을 정하나" in out[0].msg


def test_v88_heads_across_files_in_same_chapter():
    tree = {"3장/3.1. 가.md": _frame("어떻게 확인", 2), "3장/3.2. 나.md": _frame("어떻게 확인", 2, sep=": ")}
    out = _f(tree)
    assert [f.loc.split(":")[0] for f in out] == ["3장/3.2. 나.md"]


def test_v88_heads_without_separator_counted():
    text = "".join(f"## {i}. 한계와 요구\n\n본문.\n\n" for i in range(1, 5))
    assert len(_f({"3장/a.md": text})) == 1
    # 머리가 다르면 세지 않는다
    text = "".join(f"## {i}. 한계 {i}\n\n본문.\n\n" for i in range(1, 6))
    assert _f({"3장/a.md": text}) == []


def test_v88_allowlist():
    tree = {"3장/a.md": _frame("사례", 6)}
    assert len(_f(tree)) == 3
    assert _f(tree, extra={"repeat": {"allow_heads": ["사례"]}}) == []


def test_v88_per_chapter_not_global():
    tree = {f"{c}장/a.md": _frame("무엇을 정하나", 3) for c in (1, 2, 3)}
    assert _f(tree) == []
    # 폴더가 없는 원고는 절 파일 이름의 장 번호로 묶는다
    flat = {"1.1. 가.md": _frame("틀", 2), "1.2. 나.md": _frame("틀", 2), "2.1. 다.md": _frame("틀", 3)}
    assert len(_f(flat)) == 1


def test_v88_level_four_and_fenced_headings_ignored():
    text = _frame("틀", 3) + "#### 틀 — 넷\n\n```\n## 틀 — 다섯\n```\n"
    assert _f({"3장/a.md": text}) == []


def test_v88_max_repeats_config():
    tree = {"3장/a.md": _frame("틀", 3)}
    assert len(_f(tree, extra={"repeat": {"max_repeats": 2}})) == 1


def test_heading_head_strips_number_marks_anchor():
    assert heading_head("3.2.1 **무엇을 정하나** — 범위 {#x}") == "무엇을 정하나"
    assert heading_head("II.6.13 무엇을 정하나: 범위", "roman") == "무엇을 정하나"
    assert heading_head("2.A.7. 사례", "letter_middle") == "사례"
    assert heading_head("(1) 배경") == "배경"
    assert heading_head("3D 모델링") == "3D 모델링"


def test_chapter_of():
    assert chapter_of("제1부/제2장_노지/2.1. 정의.md") == "제1부/제2장_노지"
    assert chapter_of("2.1. 정의.md") == "장 2"
    assert chapter_of("II.6. 정의.md", "roman") == "장 II"
    assert chapter_of("INDEX.md") == "INDEX.md"


# ── F113 장 안 틀 되풀이 (v1.12-f12) ──

SIX = ["무엇을 정하나", "왜 필요한가", "어떻게 하나", "무엇을 재나", "어디까지인가", "다음은 무엇인가"]


def _split_frame(times, heads=SIX):
    """분할 L1~Ln 마다 같은 6머리 표제 틀 — 머리 하나는 장 안 n번(기준 3회를 넘지 않음)."""
    out = ""
    for t in range(1, times + 1):
        out += f"## L{t} 분할\n\n" + "".join(f"### {h}\n\n본문 {t}.\n\n" for h in heads)
    return out


def test_f113_frame_repeated_within_chapter():
    """F113: 머리 6개 틀이 한 장 안 3번(L1~L3) — 머리 하나 횟수(3회)로는 못 잡던 것을 잡는다."""
    out = _f({"3장/3.1. 가.md": _split_frame(3)})
    assert len(out) == 1
    assert "장 「3장」 안에서 3번" in out[0].msg and "무엇을 정하나" in out[0].msg
    # 두 번만 되풀이돼도 기본 2번 기준
    assert len(_f({"3장/3.1. 가.md": _split_frame(2)})) == 1
    # 기준을 3으로 올리면 두 번은 지나간다, 0이면 끔(시리즈 층이 원본 판정으로 되돌림)
    tree = {"3장/3.1. 가.md": _split_frame(2)}
    assert _f(tree, extra={"repeat": {"frame_repeats_in_chapter": 3}}) == []
    assert _f({"3장/3.1. 가.md": _split_frame(3)},
              extra={"repeat": {"frame_repeats_in_chapter": 0}}) == []


def test_f113_allow_heads_respected():
    """허용 머리(allow_heads·block_heads)는 틀 차례에서 빠진다 — 남은 머리가 frame_heads 미만이면 틀 아님."""
    tree = {"3장/3.1. 가.md": _split_frame(3)}
    assert _f(tree, extra={"repeat": {"allow_heads": SIX[:4]}}) == []
    assert _f(tree, extra={"repeat": {"block_heads": SIX}}) == []
    # 머리 일부만 허용하면 남은 3머리 틀은 여전히 잡는다
    assert len(_f(tree, extra={"repeat": {"allow_heads": SIX[:3]}})) == 1


def test_f113_single_occurrence_ok():
    """틀이 장 안에 한 번뿐이거나, 장마다 한 번씩(장 3개, 가로지름 기준 4장 미만)이면 지적 없음."""
    assert _f({"3장/3.1. 가.md": _split_frame(1)}) == []
    tree = {f"{c}장/a.md": _split_frame(1) for c in (1, 2, 3)}
    assert _f(tree) == []
    # 다른 장에 한 번씩 나온 틀은 장 안 되풀이가 아니다
    tree = {"1장/a.md": _split_frame(1), "2장/a.md": _split_frame(1)}
    assert _f(tree) == []


def test_f113_within_and_cross_chapter_not_double_counted():
    """같은 장의 같은 틀을 장 안·장을 가로지름 두 번 세지 않는다(F111) — 장마다 지적 하나."""
    tree = {f"{c}장/a.md": _split_frame(3) for c in range(1, 6)}
    out = _f(tree)
    assert len(out) == 5
    assert len({f.loc.split(":")[0] for f in out}) == 5
    assert all("안에서 3번" in f.msg for f in out)
    # 장 안 판정을 끄면 장을 가로지르는 틀이 장마다 하나(v1.11 동작 그대로)
    off = _f(tree, extra={"repeat": {"frame_repeats_in_chapter": 0}})
    assert len(off) == 5 and all("개 장에 걸쳐" in f.msg for f in off)


def test_f113_frame_repeats_config_shape():
    import pytest

    from techdoc_core.qc.config import ConfigError, validate_extra

    validate_extra({"repeat": {"frame_repeats_in_chapter": 0}})
    with pytest.raises(ConfigError):
        validate_extra({"repeat": {"frame_repeats_in_chapter": -1}})
    with pytest.raises(ConfigError):
        validate_extra({"repeat": {"frame_repeats_in_chapter": 1}})
