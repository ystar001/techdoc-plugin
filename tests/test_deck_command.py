"""`/techdoc-deck` 명령·콘티·설계 지시문·중립 본보기·콘티 승인 관문 (v1.12-h5, 결정 E23-1·E25, 요구 R2).

- 명령 문서: 첫 실행 블록이 기획 게이트(`plan_gate check --stage deck`), 단계 ①~⑦, 콘티 승인 관문(② 다음)·시안 확인 ③에서 멈춤.
- 콘티 승인(E25): 콘티 파일(`render/deck/storyboard_*.md`) 묶음 해시 앞 8자를 사용자가 직접 입력해야 도장
  (`render/deck/storyboard_approval.json`)을 찍는다. 토큰은 기계용 출력에 없다. 콘티를 고치면 낡음 → ④·⑤ 거부.
- 지시문: 콘티는 기획서 덱 절의 흐름(`plan.deck.how.flow`)·쓰임새(`usages.yaml`)를 입력으로 받는다. 예시는 중립.
- 본보기 `bundles/core/deck/samples.yaml`: 유형 14종, 빌드 경고 0·V97 막음 0.
"""
from __future__ import annotations

import json
import re
import shutil
import warnings
from pathlib import Path

import pytest
import yaml

import scripts.check_prompts as cp

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CMD = PLUGIN / "commands" / "techdoc-deck.md"
APPROVE_CMD = PLUGIN / "commands" / "techdoc-deck-approve.md"
SB_PROMPT = PLUGIN / "prompts" / "deck_storyboard.md"
SPEC_PROMPT = PLUGIN / "prompts" / "deck_spec.md"
BRIEF = PLUGIN / "prompts" / "briefs" / "deck.md"
DECK_BUNDLE = PLUGIN / "bundles" / "core" / "deck"
SAMPLES = DECK_BUNDLE / "samples.yaml"
BOUNDARY_WORDS = REPO / ".boundary_words.txt"

HEAD = ("| 장 | 유형 | 메시지 | 헤드라인 | 역할 | 시선 순서 | 강조 | 색 | 드러내는 순서 | 시각 | 근거 | 시간(분) |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|\n")
ROWS = [
    "| s-01 | T8 | M1 | 지금 검색은 문서 절반을 놓친다 | 물음 | 헤드라인, 막대, 출처 | 놓친 문서 막대 | - | - "
    "| 방식별 재현율 막대 | C1 | 4 |",
    "| s-02 | T9 | M2 | 뜻으로 찾으면 바꿔 말해도 찾는다 | 근거 수치 | 헤드라인, 두 결과 | 같은 문서 표시 | - | - "
    "| 두 질문의 결과 | C2 | 5 |",
    "| s-03 | T8 | M3 | 혼합 검색이 가장 균형이 좋다 | 근거 수치 | 헤드라인, 균형점 | 혼합 검색 점 | - "
    "| 비용 축 → 정확도 축 → 균형점 | 방식별 정확도와 비용 | C2 | 5 |",
    "| s-04 | T1 | M4 | 문서 정리부터 시작해야 한다 | 요청 | 헤드라인, 첫 단계 | 문서 정리 단계 | - | - | - | C3 | 6 |",
]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _board(rows: list[str] | None = None) -> str:
    return "# 콘티 — 시험\n\n" + HEAD + "\n".join(ROWS if rows is None else rows) + "\n"


def _deck_dir(out: Path) -> Path:
    return out / "render" / "deck"


def _write_board(out: Path, text: str | None = None, name: str = "storyboard_01.md") -> Path:
    d = _deck_dir(out)
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_bytes((text if text is not None else _board()).encode("utf-8"))
    return p


def _write_spec(out: Path) -> Path:
    d = _deck_dir(out)
    (d / "deck.yaml").write_text("title: 시험 덱\nspecs: [spec_01.yaml]\n", encoding="utf-8")
    (d / "spec_01.yaml").write_text(
        "slides:\n  - {id: s-01, type: T1, headline: 지금 검색은 문서 절반을 놓친다, plan_msg: M1, "
        "bullets: [가]}\n", encoding="utf-8")
    return d / "deck.yaml"


def _token(out: Path) -> str:
    from techdoc_core.deck.storyboard import bundle_sha256

    return bundle_sha256(_deck_dir(out))[0][:8]


def _sb(argv: list[str], capsys) -> tuple[int, str]:
    from scripts.deck_storyboard import main

    code = main(argv)
    cap = capsys.readouterr()
    return code, cap.out + cap.err


def _approve_api(out: Path):
    from techdoc_core.deck.storyboard import approve_storyboard

    return approve_storyboard(out, typed=_token(out), quote="이 콘티대로 진행해 주세요")


def _build(out: Path, capsys, formats: str = "pptx") -> tuple[int, str]:
    from scripts.deck_build import main

    code = main(["--doc", str(out), "--config", str(_deck_dir(out) / "deck.yaml"), "--formats", formats,
                 "--date", "2026-01-15"])
    cap = capsys.readouterr()
    return code, cap.out + cap.err


# ── 명령 문서 ──

def test_r_plan_deck_command_gate_first():
    t = _read(CMD)
    first = cp._FENCE.search(t.replace("\r\n", "\n"))
    assert first and cp.GATE_CMD in first.group(1) and "--stage deck" in first.group(1)
    assert cp.GATED_COMMANDS.get("techdoc-deck") == "deck"
    assert [p for p in cp.check_plan_gate(PLUGIN) if "techdoc-deck" in p] == []


def test_deck_command_frontmatter_and_steps():
    t = _read(CMD)
    assert t.startswith("---\n")
    front = t.split("\n---\n", 1)[0]
    for key in ("description:", "allowed-tools:", "argument-hint:"):
        assert key in front, key
    assert "disable-model-invocation" not in front  # 덱 만들기는 모델이 부를 수 있다(승인만 사용자 전용)
    # --edition은 v1.12 명령 표면에서 뺐다(수준별 판은 다음 판, 최종 리뷰 I3 — 아래 시험)
    for flag in ("--doc", "--step", "--formats", "--theme", "--theme-file", "--config"):
        assert flag in front, flag
    # 단계 ⓪~⑦ 차례대로
    prime = chr(0x2032)  # 콘티 승인 관문 머리 「② + 프라임」
    marks = ["⓪", "①", "②", f"②{prime}", "③", "④", "⑤", "⑥", "⑦"]
    heads = [ln for ln in t.splitlines() if ln.startswith("## ")]
    pos = [next((i for i, h in enumerate(heads) if h.startswith(f"## {m} ")), -1) for m in marks]
    assert -1 not in pos and pos == sorted(pos), list(zip(marks, pos, strict=True))
    # 확인 게이트 문구 — 콘티 승인 관문과 시안 확인에서 멈춘다
    assert t.count("**멈춘다**") >= 2
    assert "/techdoc-deck-approve" in t and "시안" in t
    for step in ("outline", "storyboard", "spec", "build", "check", "review"):
        assert f"--step {step}" in t, step
    # 스크립트·지시문·검사 연결
    for s in ("scripts.deck_outline", "prompts/deck_storyboard.md", "scripts.deck_storyboard check",
              "prompts/deck_spec.md", "bundles/core/deck/samples.yaml", "scripts.deck_build",
              "scripts.deck_render_check", "prompts/design_review.md", "원고_확인사항.md"):
        assert s in t, s
    for gid in ("V96", "V97", "V98", "V93", "V94", "V95"):
        assert gid in t, gid
    # ⑦ 디자인 검토는 h7 캡처 단계를 이름으로 가리킨다
    sec7 = t.split("## ⑦ ", 1)[1]
    assert "qc_capture" in sec7 and "다섯 물음" in sec7 and "--recurring" in sec7
    # 도판은 병렬로 맡기지 않는다(원본 원칙 유지)
    assert "병렬" in t and "도판" in t
    # 브리프 조립 절
    assert [p for p in cp.check_assembly(PLUGIN) if "techdoc-deck" in p] == []


def test_e25_deck_approve_command_user_only():
    t = _read(APPROVE_CMD)
    front = t.split("\n---\n", 1)[0]
    assert "disable-model-invocation: true" in front
    assert "P0-14" in t
    assert "<<'TECHDOC_QUOTE'" in t and "--quote-stdin" in t
    assert "^[0-9a-f]{8}$" in t
    # 승인 하위 명령 글자는 승인 명령 문서에만
    assert cp.check_approve_scope(PLUGIN) == []
    assert cp.DECK_APPROVE_RE.search(t)
    assert not cp.DECK_APPROVE_RE.search(_read(CMD))
    # 리뷰 1차 I1 — 토큰을 보이는 show-token도 사용자 전용 명령에만(모델이 부르는 명령·지시문·에이전트 0)
    assert cp.DECK_SHOW_TOKEN_RE.search(t)
    cmd = _read(CMD)
    assert not cp.DECK_SHOW_TOKEN_RE.search(cmd) and "show-token" not in cmd
    assert "deck_storyboard show --doc" in cmd
    for g in ("commands/*.md", "agents/*.md", "prompts/**/*.md"):
        for p in PLUGIN.glob(g):
            if p.name != APPROVE_CMD.name:
                assert not cp.DECK_SHOW_TOKEN_RE.search(_read(p)), p.name
    # 범위 검사가 실제로 잡는다
    import shutil as _sh

    def _fake(root: Path, name: str, text: str) -> None:
        (root / "commands").mkdir(parents=True, exist_ok=True)
        (root / "commands" / name).write_text(text, encoding="utf-8")

    import tempfile

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _fake(root, "techdoc-deck.md", "python -m scripts.deck_storyboard show-token --doc x\n")
        assert any("show-token" in p for p in cp.check_approve_scope(root))
        _sh.rmtree(root / "commands")
        _fake(root, "techdoc-deck-approve.md", "python -m scripts.deck_storyboard show-token --doc x\n")
        assert cp.check_approve_scope(root) == []


def test_i3_deck_edition_not_offered_in_v112():
    """v1.12 최종 리뷰 I3 — 수준별 판 명령이 없는 판에서 덱 명령이 판 경로(없는 명령)로 보내지 않는다.

    (이전 시험 test_r2_deck_from_edition_flag_documented는 i 단계가 v1.13으로 옮겨져(결정 E30) 바꿈.)"""
    t = _read(CMD)
    front = t.split("\n---\n", 1)[0]
    assert "--edition" not in front
    assert "/techdoc-edition" not in t
    sec = t.split("## ① ", 1)[1].split("\n## ", 1)[0]
    assert "scripts.deck_outline" in sec and "--edition" not in sec
    assert "다음 판에서 제공 예정" in t
    assert "요구 R2" in t
    # 실린 명령·지시문·에이전트 어디에도 없는 명령을 가리키지 않는다
    for g in ("commands/*.md", "agents/*.md", "prompts/**/*.md", "bundles/**/*.md"):
        for p in PLUGIN.glob(g):
            assert "/techdoc-edition" not in _read(p), p.name


# ── 지시문 ──

def test_deck_prompts_have_principles_include():
    for p in (SB_PROMPT, SPEC_PROMPT, BRIEF, CMD, APPROVE_CMD):
        assert cp.has_include(_read(p)), p.name
    assert {SB_PROMPT, SPEC_PROMPT} <= set(cp.p0_targets(PLUGIN))
    assert cp.main([]) == 0
    brief = _read(BRIEF)
    assert "prompts/deck_storyboard.md" in brief and "prompts/deck_spec.md" in brief
    assert "아직 없음" not in brief


def test_r_plan_storyboard_prompt_uses_plan_flow():
    t = _read(SB_PROMPT)
    assert "plan.deck.how.flow" in t and "plan_flow" in t and "plan_msg" in t
    assert "흐름에 없는 메시지를 새로 만들지 않는다" in t and "기획서 개정" in t
    # 콘티 표 칸 — 승인 관문이 읽는 칸과 같다
    from techdoc_core.deck.storyboard import REQUIRED_COLUMNS

    for col in REQUIRED_COLUMNS:
        assert f"| {col} |" in t or f"| {col}" in t, col
    # 무대 뒤 원칙 — 기획 낱말은 노트에만
    assert "무대 뒤" in t and "발표자 노트" in t and "deck_plan_words.json" in t
    # 원고 오류는 덱에서 고치지 않는다
    assert "원고_확인사항.md" in t
    # 도판은 병렬로 맡기지 않는다
    assert "병렬" in t and "도판" in t


def test_e25_storyboard_prompt_uses_usage_profile():
    t = _read(SB_PROMPT)
    assert "bundles/core/deck/usages.yaml" in t
    for key in ("usage", "structure", "evidence", "visual"):
        assert key in t, key
    assert "roles.yaml" in t and "principles.yaml" in t
    # 도입은 물음으로, 연결은 다음 물음으로, 끝맺음은 첫 물음의 답으로
    for q in ("도입은 물음", "다음 물음", "첫 물음의 답"):
        assert q in t, q
    # 승인 대기 본보기를 흉내 내라고 하지 않는다
    assert "deck_exemplars" not in t or "승인 대기" in t


def test_deck_spec_prompt_ports_schema():
    t = _read(SPEC_PROMPT)
    from techdoc_core.deck.spec import SLIDE_TYPES

    for ty in SLIDE_TYPES:
        assert ty in t, ty
    assert "bundles/core/deck/samples.yaml" in t and "badge" in t and "source" in t
    assert "넘치면 나눈다" in t and "(이어서)" in t
    assert "scripts.deck_build" in t and "V96" in t
    assert "numcheck" not in t  # 원본 스크립트 이름 대신 플러그인 qc


def test_deck_prompts_neutral_examples():
    if not BOUNDARY_WORDS.is_file():
        pytest.skip("공개 경계 낱말 목록 없음(공개 미러) — private 레포에서만 검사")
    from scripts.check_public_boundary import _read_lines

    words = _read_lines(BOUNDARY_WORDS)
    for f in (SB_PROMPT, SPEC_PROMPT, BRIEF, CMD, APPROVE_CMD, SAMPLES, DECK_BUNDLE / "samples_figure.svg"):
        text = _read(f)
        assert not [w for w in words if w in text], f.name


# ── 본보기 ──

def _samples() -> dict:
    return yaml.safe_load(_read(SAMPLES))


def test_deck_samples_cover_all_types():
    from techdoc_core.deck.spec import SLIDE_TYPES, load_spec

    data = _samples()
    assert data["slides"]
    types = [s["type"] for s in data["slides"]]
    assert set(types) == set(SLIDE_TYPES), set(SLIDE_TYPES) - set(types)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # 모르는 필드·용량 상한 넘음 0
        specs = load_spec(SAMPLES)
    assert len(specs) == len(types)
    # 승인 대기 본보기는 참조만 — 필수 본보기로 쓰지 않는다
    raw = _read(SAMPLES)
    assert "승인 대기" in raw
    from techdoc_core.deck.spec import BODY_TYPES

    for sp in specs:
        if sp.type in BODY_TYPES:
            assert sp.source, sp.id  # 본문 장마다 출처


def test_deck_samples_build_clean(tmp_path):
    pytest.importorskip("pptx")
    from PIL import Image

    from scripts.deck_build import load_deck
    from techdoc_core.deck.checks import ir_digest, items_from_build, write_overflow_report
    from techdoc_core.deck.ir import deck_ir_bytes, write_deck_ir
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    out = tmp_path / "output"
    d = _deck_dir(out)
    d.mkdir(parents=True)
    shutil.copy2(SAMPLES, d / "samples.yaml")
    shutil.copy2(DECK_BUNDLE / "samples_figure.svg", d / "samples_figure.svg")
    svg = _read(d / "samples_figure.svg")
    w, h = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups()
    png = d / "samples_figure.png"  # 대체 PNG를 SVG보다 새것으로(브라우저 렌더를 타지 않게)
    Image.new("RGBA", (int(float(w)), int(float(h))), (0, 0, 0, 0)).save(png)
    import os

    st = (d / "samples_figure.svg").stat()
    os.utime(png, (st.st_atime + 10, st.st_mtime + 10))
    (d / "deck.yaml").write_text("title: 본보기\nspecs: [samples.yaml]\n", encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        config, ir, tokens = load_deck(d / "deck.yaml")
    assert [str(w.message) for w in caught] == []
    try:
        builder = PptxDeckBuilder(tokens, base_dir=config.base_dir, date="2026-01-15")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    rep = builder.build(ir, d / "samples.pptx")
    assert rep.warnings == [], rep.warnings
    # V97 — 넘침 예측 보고를 실어 qc를 돌려도 막음 0
    p = write_deck_ir(ir, out)
    write_overflow_report(d, "pred", items_from_build(rep.warnings), digest=ir_digest(deck_ir_bytes(ir)))
    assert p.is_file()
    (tmp_path / "techdoc.project.yaml").write_text("schema: techdoc-project/1\n", encoding="utf-8")
    (out / "cards").mkdir(parents=True)
    (out / "cards" / "1.1_card.json").write_text(
        json.dumps({"sections": {"s1": {"title": "본문", "body": "측정을 적는다."}}}, ensure_ascii=False),
        encoding="utf-8")
    import techdoc_core.qc.gates  # noqa: F401
    from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
    from techdoc_core.qc.adapters import build_model
    from techdoc_core.qc.config import load_config
    from techdoc_core.qc.engine import run_qc
    from techdoc_core.qc.registry import REGISTRY

    cfg = load_config(tmp_path)
    model = build_model(tmp_path, cfg)
    specs = {"V97": load_gate_specs([("core", core_bundle_dir())])["V97"]}
    row = run_qc(model, specs, {"V97": REGISTRY["V97"]}, cfg)["results"][0]
    assert row["verdict"] == "pass", row  # 대상 있음(덱 IR)·지적 0
    assert row["items"] == [], row  # 용량 경고도 0


# ── 콘티 승인 관문 (E25) ──

@pytest.fixture
def deck_out(tmp_path, approved_plan):
    out = approved_plan(tmp_path / "out")
    _write_board(out)
    _write_spec(out)
    return out


def test_e25_storyboard_approval_required_before_spec(deck_out, capsys):
    out = deck_out
    # 승인 없음 → ④ 앞 검사 거부, ⑤ 빌드 거부(아무것도 쓰지 않음)
    code, text = _sb(["check", "--doc", str(out)], capsys)
    assert code == 1 and "not_approved" in text
    code, text = _build(out, capsys)
    assert code == 5 and "콘티" in text
    assert not list(_deck_dir(out).glob("*.pptx")) and not (_deck_dir(out) / "deck.json").exists()
    # 사용자가 토큰을 직접 넣어 승인 → 통과
    stamp = _approve_api(out)
    assert stamp.typed == _token(out)
    assert (_deck_dir(out) / "storyboard_approval.json").is_file()
    code, text = _sb(["check", "--doc", str(out)], capsys)
    assert code == 0, text
    code, text = _build(out, capsys)
    assert code in (0, 6), text  # 6 = 덱 글꼴 없는 기계
    # 기획서에 덱 형식이 없으면(웹 덱) 기획 게이트가 먼저 막는다
    code, text = _build(out, capsys, formats="web")
    assert code == 5


def test_e25_storyboard_edit_makes_stale(deck_out, capsys):
    out = deck_out
    _approve_api(out)
    from techdoc_core.deck.storyboard import approve_storyboard, check_storyboard

    assert check_storyboard(out).ok
    # 고치면 낡음
    _write_board(out, _board([ROWS[0].replace("4 |", "3 |"), *ROWS[1:]]))
    r = check_storyboard(out)
    assert not r.ok and r.reason == "stale"
    code, _ = _sb(["check", "--doc", str(out)], capsys)
    assert code == 1
    assert _build(out, capsys)[0] == 5
    # 고친 콘티를 다시 승인(옛 도장은 보관) → 통과. 파일이 하나 더 생겨도 낡음(묶음 해시)
    _approve_api(out)
    assert check_storyboard(out).ok
    assert list((_deck_dir(out) / "storyboard_history").glob("storyboard_approval-*.json"))
    _write_board(out, _board([ROWS[0].replace("s-01", "s-09")]), name="storyboard_02.md")
    assert check_storyboard(out).reason == "stale"
    # 같은 판을 두 번 승인하지 않는다
    (_deck_dir(out) / "storyboard_02.md").unlink()
    from techdoc_core.deck.storyboard import StoryboardApprovalError

    with pytest.raises(StoryboardApprovalError) as e:
        approve_storyboard(out, typed=_token(out), quote="또")
    assert e.value.reason == "already_approved"


def test_e25_storyboard_approve_conditions(deck_out):
    from techdoc_core.deck.storyboard import StoryboardApprovalError, approve_storyboard

    out = deck_out
    for kw, reason in (({"typed": "00000000", "quote": "좋다"}, "typed"),
                       ({"typed": _token(out), "quote": "  "}, "quote"),
                       ({"typed": _token(out), "quote": "좋다", "mode": "위임"}, "mode")):
        with pytest.raises(StoryboardApprovalError) as e:
            approve_storyboard(out, **kw)
        assert e.value.reason == reason
    assert not (_deck_dir(out) / "storyboard_approval.json").exists()
    # 흐름에 없는 메시지를 새로 만들면 막음 · 흐름 메시지를 빠뜨려도 막음
    _write_board(out, _board([*ROWS, ROWS[0].replace("s-01", "s-05").replace("| M1 |", "| M9 |")]))
    with pytest.raises(StoryboardApprovalError) as e:
        approve_storyboard(out, typed=_token(out), quote="좋다")
    assert e.value.reason == "incomplete" and "M9" in str(e.value)
    _write_board(out, _board(ROWS[:3]))
    with pytest.raises(StoryboardApprovalError) as e:
        approve_storyboard(out, typed=_token(out), quote="좋다")
    assert e.value.reason == "incomplete" and "M4" in str(e.value)
    # 칸이 빠진 콘티도 막음
    _write_board(out, _board().replace("| 시선 순서 ", "| 눈길 "))
    with pytest.raises(StoryboardApprovalError) as e:
        approve_storyboard(out, typed=_token(out), quote="좋다")
    assert e.value.reason == "incomplete" and "시선 순서" in str(e.value)


def test_e25_storyboard_plan_revision_makes_stale(deck_out):
    from techdoc_core.deck.storyboard import check_storyboard

    out = deck_out
    _approve_api(out)
    md = out / "plan" / "기획서.md"
    md.write_bytes(md.read_bytes().replace("- 톤: 조용하고 단정한".encode(), "- 톤: 조용하고 반듯한".encode()))
    r = check_storyboard(out)
    assert not r.ok and r.reason == "plan"  # 기획서가 낡으면 기획 게이트가 먼저 막는다


def test_e25_storyboard_token_not_in_machine_output(deck_out, capsys):
    out = deck_out
    tok = _token(out)
    texts = []
    for argv in (["check", "--doc", str(out)], ["check", "--doc", str(out), "--json"],
                 ["status", "--doc", str(out)], ["status", "--doc", str(out), "--json"]):
        texts.append(_sb(argv, capsys)[1])
    texts.append(_build(out, capsys)[1])
    from techdoc_core.deck.storyboard import check_storyboard

    texts.append(json.dumps(check_storyboard(out).to_dict(), ensure_ascii=False))
    assert not [t for t in texts if tok in t]
    # 사람이 보는 요약에만 — 콘티 표 전체와 함께
    code, shown = _sb(["show-token", "--doc", str(out)], capsys)
    assert code == 0 and tok in shown
    for row in ROWS:
        assert row.split("|")[4].strip() in shown  # 헤드라인
    assert "/techdoc-deck-approve" in shown
    # CLI 승인: 토큰 꼴이 틀리면 아무것도 쓰지 않음
    code, _ = _sb(["approve", "--doc", str(out), "--typed", "XYZ", "--quote", "좋다"], capsys)
    assert code == 1 and not (_deck_dir(out) / "storyboard_approval.json").exists()
    code, _ = _sb(["approve", "--doc", str(out), "--typed", tok, "--quote", "이 콘티대로"], capsys)
    assert code == 0
    stamp = json.loads((_deck_dir(out) / "storyboard_approval.json").read_text(encoding="utf-8"))
    assert stamp["by"] == "user" and stamp["mode"] == "직접" and stamp["quote"] == "이 콘티대로"


def test_e25_storyboard_external_source_still_needs_approval(tmp_path, capsys):
    """기획서 없는 외부 원고 변환도 콘티 승인은 거친다(덱 단계의 관문)."""
    out = tmp_path / "ext"
    (tmp_path / "techdoc.project.yaml").write_text("schema: techdoc-project/1\n", encoding="utf-8")
    _write_board(out, _board([ROWS[0].replace("| M1 |", "| - |")]))
    _write_spec(out)
    code, text = _sb(["check", "--doc", str(out)], capsys)
    assert code == 1 and "not_approved" in text
    assert _build(out, capsys, formats="web")[0] == 5
    _approve_api(out)
    code, text = _build(out, capsys, formats="web")
    assert code == 0, text
    assert (_deck_dir(out) / "web" / "index.html").is_file()
    assert (_deck_dir(out) / "deck.json").is_file()


def test_e25_deck_build_without_storyboard_folder_unchanged(tmp_path, capsys):
    """껍데기(스킬) 사용 — 콘티 파일이 없는 설정 폴더는 예전대로 빌드한다(h6 호환)."""
    pytest.importorskip("pptx")
    d = tmp_path / "shell"
    d.mkdir()
    (d / "deck.yaml").write_text("title: t\nspecs: [s.yaml]\n", encoding="utf-8")
    (d / "s.yaml").write_text("slides:\n  - {id: a, type: T1, headline: 한 줄, bullets: [가]}\n",
                              encoding="utf-8")
    from scripts.deck_build import main

    code = main(["--config", str(d / "deck.yaml"), "--out", str(d / "o.pptx"), "--date", "2026-01-15"])
    capsys.readouterr()
    assert code in (0, 6)
    # 콘티가 있으면 같은 폴더 빌드도 승인을 본다
    (d / "storyboard_01.md").write_text(_board(), encoding="utf-8")
    code = main(["--config", str(d / "deck.yaml"), "--out", str(d / "o2.pptx"), "--date", "2026-01-15"])
    assert code == 5 and not (d / "o2.pptx").exists()


# ── doctor ──

def test_doctor_deck_item(monkeypatch):
    from scripts import doctor

    r = doctor.DoctorResult()
    doctor.check_deck(r)
    assert [c["name"] for c in r.checks] == ["deck (pptx·Pillow·fonts)"]
    c = r.checks[0]
    assert c["status"] in ("OK", "WARN")  # 선택 기능 — 실패로 세지 않는다
    assert "PowerPoint" in c["detail"] or "PowerPoint" in c["fix"]
    # python-pptx가 없으면 경고 + 설치 안내
    import builtins

    real = builtins.__import__

    def fake(name, *a, **kw):
        if name == "pptx":
            raise ImportError("no pptx")
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake)
    r2 = doctor.DoctorResult()
    doctor.check_deck(r2)
    assert r2.checks[0]["status"] == "WARN" and "[deck]" in r2.checks[0]["fix"]


# ── 리뷰 1차 ──

def test_e25_storyboard_show_without_token(deck_out, capsys):
    """I1 — 모델이 부르는 /techdoc-deck은 토큰 없는 `show`로 콘티 표 전체를 보인다."""
    out = deck_out
    tok = _token(out)
    code, shown = _sb(["show", "--doc", str(out)], capsys)
    assert code == 0 and tok not in shown
    for row in ROWS:
        assert row.split("|")[4].strip() in shown
    assert "/techdoc-deck-approve" in shown and "승인 토큰:" not in shown


def test_e25_show_token_hides_token_when_blocked(deck_out, capsys):
    """M5 — 막힌 콘티(콘티 막음·기획 게이트 막음)에는 토큰 대신 막힌 까닭을 보인다."""
    out = deck_out
    _write_board(out, _board(ROWS[:3]))  # 흐름 메시지 M4 누락 = incomplete
    tok = _token(out)
    code, shown = _sb(["show-token", "--doc", str(out)], capsys)
    assert code == 1 and tok not in shown and "M4" in shown
    _write_board(out)
    md = out / "plan" / "기획서.md"
    md.write_bytes(md.read_bytes().replace("- 톤: 조용하고 단정한".encode(), "- 톤: 조용하고 반듯한".encode()))
    tok = _token(out)
    code, shown = _sb(["show-token", "--doc", str(out)], capsys)
    assert code == 5 and tok not in shown and "기획" in shown


def test_r_plan_web_alias_only_in_deck_stage(tmp_path, approved_plan):
    """M1 — 형식 이름 web은 덱 단계에서만 web_deck. 렌더 단계 판정은 전과 같다(모르는 형식)."""
    from techdoc_core.plan.gate import FORMAT_MEDIA, check_gate, plan_media_for

    out = approved_plan(tmp_path / "out")
    assert "web" not in FORMAT_MEDIA and plan_media_for("web") is None
    r = check_gate(out, "render", formats=("web",))
    assert not r.ok and "모르는 형식 'web'" in r.detail
    d = check_gate(out, "deck", formats=("web",))  # 기획서 3절에 web_deck 없음 → 매체 없음으로 막음
    assert not d.ok and "모르는 형식" not in d.detail and "web_deck" in d.detail
    assert check_gate(out, "deck", formats=("pptx",)).ok


@pytest.mark.parametrize("usage", ["briefing", "lecture", "seminar", "handout"])
def test_deck_samples_v98_clean_every_usage(usage):
    """M2 — 본보기는 따라 쓰는 기준: 쓰임새 4종 밀도 안내로 V98 0건."""
    from techdoc_core.deck.ir import _slide
    from techdoc_core.deck.spec import load_spec
    from techdoc_core.qc.gates.deck import v98_issues

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        slides = [_slide(s, False) for s in load_spec(SAMPLES)]
    assert v98_issues(slides, usage=[usage]) == []


def test_deck_build_web_without_doc_writes_nothing(tmp_path, capsys):
    """M4 — 형식 검사는 빌드 앞: --doc 없이 web이면 PPTX도 쓰지 않고 종료 4."""
    d = tmp_path / "shell"
    d.mkdir()
    (d / "deck.yaml").write_text("title: t\nspecs: [s.yaml]\n", encoding="utf-8")
    (d / "s.yaml").write_text("slides:\n  - {id: a, type: T1, headline: 한 줄, bullets: [가]}\n",
                              encoding="utf-8")
    from scripts.deck_build import main

    code = main(["--config", str(d / "deck.yaml"), "--out", str(d / "o.pptx"), "--formats", "pptx,web",
                 "--date", "2026-01-15"])
    capsys.readouterr()
    assert code == 4
    assert sorted(p.name for p in d.iterdir()) == ["deck.yaml", "s.yaml"]


def test_deck_build_draft_goes_to_separate_folder(tmp_path, capsys):
    """M8 — 시안(③)은 render/deck/draft/에 쓴다. 정식 빌드(⑤)의 deck.json·웹 덱·넘침 보고를 덮지 않는다."""
    out = tmp_path / "ext"
    (tmp_path / "techdoc.project.yaml").write_text("schema: techdoc-project/1\n", encoding="utf-8")
    _write_board(out, _board([ROWS[0].replace("| M1 |", "| - |")]))
    _write_spec(out)
    _approve_api(out)
    from scripts.deck_build import main

    code = main(["--doc", str(out), "--config", str(_deck_dir(out) / "deck.yaml"), "--formats", "web",
                 "--draft", "--date", "2026-01-15"])
    text = capsys.readouterr().out
    assert code == 0, text
    draft = _deck_dir(out) / "draft"
    assert (draft / "web" / "index.html").is_file() and (draft / "deck.json").is_file()
    assert not (_deck_dir(out) / "deck.json").exists()
    assert not (_deck_dir(out) / "web").exists()
    assert not (_deck_dir(out) / "overflow_report.json").exists()
    # 시안도 같은 관문을 거친다 — 승인 없는 콘티는 시안도 막음
    _write_board(out, _board([ROWS[0].replace("| M1 |", "| - |").replace("4 |", "2 |")]))
    code = main(["--doc", str(out), "--config", str(_deck_dir(out) / "deck.yaml"), "--formats", "web",
                 "--draft", "--date", "2026-01-15"])
    capsys.readouterr()
    assert code == 5


def test_p0_16_follows_p0_15():
    """M7 — 본체 principles.yaml에서 P0-16은 P0-15 바로 뒤, sync-p0은 바뀜 없음."""
    ids = [it["id"] for it in yaml.safe_load(_read(PLUGIN / "bundles" / "core" / "principles.yaml"))["items"]]
    assert ids.index("P0-16") == ids.index("P0-15") + 1
    assert cp.p0_in_sync(PLUGIN)
