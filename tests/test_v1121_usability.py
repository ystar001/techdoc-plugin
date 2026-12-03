"""v1.12.1 Task 5 — 작은 다듬기 ㄱ(안내·도구). 합성 입력만.

- V-21 없는 카드 id → 있는 id(앞 10개)·다음 명령을 한국어로
- V-24 qc V8 막음에 지적 줄(REF id·위치)·고칠 길, 표 게이트 ID 칸 폭, `tech_card_block_fill` 위치
- V-25 기획 승인 전 덱 show-token → 「기획 승인이 먼저」 + 승인 안내 줄
- V-27 데모 품질 단계 풀이 줄
- V-28 「사용자 답(YYYY-MM-DD)」 줄은 출처 표지(읽지 않은 줄 알림 없음)
- V-37 MD 참고문헌에도 「발췌:」 줄(자르지 않음)
- V-85 쿼리스트링만 다른 URL은 같은 URL이 아님
- V-86 기획 단계 qc 보고가 본 qc 보고에 덮이지 않음
- V-87 KeyRef 스키마 예시 판 = SCHEMA_VERSION
- F3 재검토 사소 1·2·4
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path

from techdoc_core.constants import SCHEMA_VERSION

PLUGIN = Path(__file__).resolve().parents[1]


# ── V-21 ──

def _card(out: Path, cid: str) -> None:
    (out / "cards").mkdir(parents=True, exist_ok=True)
    (out / "cards" / f"{cid}_card.json").write_text(json.dumps(
        {"card_id": cid, "sections": {"s1": {"title": "본문", "body": "글."}}}, ensure_ascii=False),
        encoding="utf-8")


def test_v21_unknown_card_id_lists_ids(tmp_path, capsys):
    from scripts import card_layout

    out = tmp_path / "output"
    ids = [f"1.{i}" for i in range(1, 13)]  # 12장 — 앞 10개만 보인다
    for cid in ids:
        _card(out, cid)
    assert card_layout.card_id_problem(out, "1.3") is None
    msg = card_layout.card_id_problem(out, "9.9.9")
    assert msg.startswith("카드 9.9.9 없음 — 있는 id: ")
    assert "1.1, 1.2, 1.3" in msg and "1.10" in msg and "1.12" not in msg  # 자연 순서 앞 10개
    assert "외 2개" in msg
    assert "다음: /techdoc-rewrite 1.1" in msg
    assert "<" not in msg and "not found" not in msg
    # CLI — 종료 1, 같은 문구를 stderr로
    assert card_layout.main(["check-id", "--doc", str(out), "9.9.9"]) == 1
    err = capsys.readouterr().err
    assert "카드 9.9.9 없음" in err
    assert card_layout.main(["check-id", "--doc", str(out), "1.2"]) == 0
    # 옛 standard 원고(writer_state.json만) — 섹션 카드·별첨 id에서
    old = tmp_path / "old"
    old.mkdir()
    (old / "writer_state.json").write_text(json.dumps({
        "section_states": {"1": {"cards": [{"id": "1.1.1", "type": "tech", "status": "done"}]}},
        "appendices": [{"id": "A.1", "source_card_id": "1.1.1"}]}), encoding="utf-8")
    msg = card_layout.card_id_problem(old, "9.9.9")
    assert "1.1.1" in msg and "A.1" in msg
    assert card_layout.card_id_problem(old, "A.1") is None


# ── V-24 ──

def test_v24_v8_block_has_lines():
    import techdoc_core.qc.gates  # noqa: F401
    from techdoc_core.qc.registry import REGISTRY, sample_model

    m = sample_model(cards={"2.1": {"sections": {"s": {"body": "근거[REF-002]. 또[REF-001]."}}}},
                     references=[{"id": "REF-001"}, {"id": "REF-003"}])
    out = REGISTRY["V8"](m)
    miss = [f for f in out.findings if f.kind != "orphan"]
    assert len(miss) == 1
    f = miss[0]
    assert f.loc == "REF-002"  # 위치 키는 그대로(면제 설정 호환)
    assert "카드 2.1" in f.msg and "고칠 길" in f.msg
    orphan = next(f for f in out.findings if f.kind == "orphan")
    assert orphan.loc == "REF-003" and "고칠 길" in orphan.msg


def test_v24_long_gate_id_column():
    import techdoc_core.qc.gates  # noqa: F401
    from techdoc_core.qc.engine import format_report
    from techdoc_core.qc.gates.legacy_quality import _std_sample
    from techdoc_core.qc.registry import REGISTRY

    long_id = "PLG-CQ-tech_card_block_fill"
    rep = {"root": "r", "kind": "tech_report", "plugin": "x", "warnings": [],
           "results": [
               {"gate": "V8", "title": "참고문헌 대조", "targets_read": 3, "count": 0,
                "verdict": "pass", "level": "막음", "reason": "", "items": []},
               {"gate": long_id, "title": "기술 카드 블록 충족", "targets_read": 1, "count": 1,
                "verdict": "fail", "level": "경고", "reason": "", "items": [
                    {"loc": "문서", "msg": "m"}]}],
           "summary": {"blocking_total": 0, "warning_total": 1, "record_total": 0, "pilot_total": 0,
                       "pass": 1, "fail": 1, "no-target": 0, "skip": 0}}
    text = format_report(rep)
    row = next(ln for ln in text.splitlines() if ln.startswith(long_id) and "기술 카드" in ln)
    assert re.match(re.escape(long_id) + r"\s{2,}기술 카드", row), row  # 이름과 붙지 않음
    head = next(ln for ln in text.splitlines() if ln.startswith("ID"))
    v8 = next(ln for ln in text.splitlines() if ln.startswith("V8 "))
    assert head.index("검사") == row.index("기술 카드") == v8.index("참고문헌")  # 칸이 줄마다 같은 자리
    # tech_card_block_fill 지적에 어느 카드인지(위치)
    model = _std_sample(doc={"tech_cards": [{"id": "1.1.1", "name": "t", "overview": "개요"},
                                            {"id": "1.1.2", "name": "u", "overview": "개요"}]})
    items = REGISTRY[long_id](model).findings
    assert items and "1.1.1" in items[0].msg and "1.1.2" in items[0].msg


# ── V-25 ──

def test_v25_show_token_before_plan_approval(tmp_path, capsys):
    from scripts import deck_storyboard
    from techdoc_core.plan.gate import approve_next_command
    from tests.test_plan_gate import _out

    out = _out(tmp_path)  # 기획서는 있으나 승인 전, 콘티 없음
    capsys.readouterr()
    code = deck_storyboard.main(["show-token", "--doc", str(out)])
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert code != 0
    assert "콘티 없음" not in text
    assert "기획 승인이 먼저" in text
    assert f"다음: {approve_next_command('plan', out)}" in text
    assert not re.search(r"승인 토큰: [0-9a-f]{8}", text)


# ── V-27 ──

def test_v27_demo_doc_explains_low_scores():
    text = (PLUGIN / "commands" / "techdoc-demo.md").read_text(encoding="utf-8")
    step = text[text.index("### 3. 품질 검증"):text.index("### 4. 렌더링")]
    assert "데모 원고는 짧아 지표가 낮은 것이 정상" in step
    assert "exit" not in step  # 종료 코드를 바꾸지 않는다


# ── V-28 ──

def test_v28_user_answer_line_accepted():
    from techdoc_core.plan import PlanParseWarning, parse_plan_md

    fixture = (PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md").read_bytes().decode("utf-8")
    head = "## 1. 목적"
    assert head in fixture
    i = fixture.index("\n## ", fixture.index(head) + 1)
    text = (fixture[:i] + "\n사용자 답(2026-12-03)\n- 사용자 답(2026-12-03) — 명령 인자\n"
            "사용자 답(2026-12-03): 「그대로 진행」\n" + fixture[i:])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        plan = parse_plan_md(text)
        base = parse_plan_md(fixture)
    notes = [n for n in plan.parse_warnings if "사용자 답" in n.message]
    assert notes == [], notes
    assert len(plan.parse_warnings) == len(base.parse_warnings)


# ── V-37 ──

def test_v37_md_references_include_excerpt():
    from techdoc_core.renderers.cite import CiteIndex

    long_excerpt = "토양 수분은 깊이별로 다르다. " * 40 + "끝 문장."
    refs = [{"id": "REF-001", "authors": ["Kim, C."], "year": 2020, "title": "Soil sensing",
             "source": "J", "url": "https://example.org/a", "excerpt": long_excerpt},
            {"id": "REF-002", "authors": ["Lee, D."], "year": 2021, "title": "No excerpt",
             "source": "J"}]
    md = CiteIndex(refs).references_md(["REF-001", "REF-002"])
    lines = md.splitlines()
    ex = [ln for ln in lines if "발췌:" in ln]
    assert len(ex) == 1
    assert ex[0].strip().startswith("- 발췌:")
    assert long_excerpt.strip() in md.replace("\n    ", " ")  # 자르지 않음
    assert md.count("발췌:") == 1  # 발췌 없는 항목에는 줄 없음


# ── V-85 ──

def _ref(d: Path, rid: str, url: str, title: str) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rid}.md").write_text(f"---\nid: {rid}\nurl: {url}\ntitle: {title}\n---\n본문\n",
                                 encoding="utf-8")


def test_v85_query_string_differs_not_duplicate(tmp_path):
    from scripts.dedupe_keyref import find_candidates

    kr = tmp_path / "KeyRef"
    _ref(kr, "REF-001", "https://press.example.go.kr/view.do?id=101", "가 기관 보도자료 하나")
    _ref(kr, "REF-002", "https://press.example.go.kr/view.do?id=202", "나 기술 시범 사업 결과")
    _ref(kr, "REF-003", "https://www.example.org/paper?utm_source=x", "다 논문 원문 쪽 하나")
    _ref(kr, "REF-004", "http://example.org/paper/", "라 같은 논문 다른 표기")
    pairs = {(c["canonical"], c["alias"]): c["reason"] for c in find_candidates(kr)}
    assert ("REF-001", "REF-002") not in pairs
    assert pairs.get(("REF-003", "REF-004")) == "url"  # 추적 인자·표기 차이는 여전히 같은 URL


# ── V-86 ──

def test_v86_plan_report_not_overwritten(tmp_path, capsys):
    from scripts import qc

    root = tmp_path
    out = root / "output"
    (out / "plan").mkdir(parents=True)
    fixture = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"
    (out / "plan" / "기획서.md").write_bytes(fixture.read_bytes())
    qc.main([str(root)])
    plan_rep = out / "qc_report.plan.json"
    assert plan_rep.is_file()
    first = json.loads(plan_rep.read_text(encoding="utf-8"))
    assert first.get("plan_stage") is True
    assert not (out / "qc_report.json").exists()
    _card(out, "1.1")
    capsys.readouterr()
    qc.main([str(root)])
    assert (out / "qc_report.json").is_file()
    main_rep = json.loads((out / "qc_report.json").read_text(encoding="utf-8"))
    assert not main_rep.get("plan_stage")
    assert json.loads(plan_rep.read_text(encoding="utf-8")) == first  # 앞 단계 보고 그대로


# ── V-87 ──

def test_v87_keyref_example_schema_version_matches():
    text = (PLUGIN / "prompts" / "keyref_schema.md").read_text(encoding="utf-8")
    vers = re.findall(r'schema_version:\s*"([^"]+)"', text)
    assert vers and set(vers) == {SCHEMA_VERSION}
    # researcher 에이전트의 KeyRef YAML 예시도 같은 판(다른 JSON 예시는 별도 스키마라 보지 않는다)
    agent = (PLUGIN / "agents" / "techdoc-researcher.md").read_text(encoding="utf-8")
    block = agent[agent.index("### 5. KeyRef YAML 저장"):]
    assert re.search(r'schema_version:\s*"([^"]+)"', block).group(1) == SCHEMA_VERSION


# ── F3 재검토 사소 ──

def test_f3m1_autopilot_stop_refuses_plugin_dir(tmp_path, capsys):
    from scripts.autopilot import control

    bad = PLUGIN / "output"
    existed = bad.exists()
    assert control.main(["stop", "--doc", str(bad)]) == 4
    assert not (bad / "autopilot.stop").exists()
    assert bad.exists() == existed  # 폴더도 만들지 않음
    assert control.main(["status", "--doc", str(bad)]) == 4
    err = capsys.readouterr().err
    assert "플러그인 설치 폴더" in err
    # 사용자 폴더면 stop 파일을 만들고, status는 상태 없음(종료 1)
    good = tmp_path / "output"
    good.mkdir()
    assert control.main(["stop", "--doc", str(good)]) == 0
    assert (good / "autopilot.stop").is_file()
    assert control.main(["status", "--doc", str(good)]) == 1
    # 명령 문서가 이 스크립트를 부른다(직접 touch·인라인 파이썬 없음)
    for name in ("techdoc-autopilot-stop.md", "techdoc-autopilot-status.md"):
        doc = (PLUGIN / "commands" / name).read_text(encoding="utf-8")
        assert "python -m scripts.autopilot.control" in doc
        assert "touch " not in doc and "$PWD" not in doc


def test_f3m2_backslash_path_preserved():
    from techdoc_core.plan.gate import parse_approve_args

    tok, doc, _ = parse_approve_args(r'1a2b3c4d --doc "C:\work\proj\output\\"')
    assert tok == "1a2b3c4d" and doc == "C:\\work\\proj\\output\\\\"
    tok, doc, _ = parse_approve_args(r'--doc \\server\share\out 1a2b3c4d')
    assert tok == "1a2b3c4d" and doc == r"\\server\share\out"
    tok, doc, _ = parse_approve_args(r"1a2b3c4d --doc 'D:\a b\out'")
    assert doc == r"D:\a b\out"
    tok, doc, _ = parse_approve_args('--doc "/home/u/my docs/out"')
    assert tok is None and doc == "/home/u/my docs/out"


def test_f3m4_selftest_not_refused(capsys):
    from scripts import qc

    assert qc.main([str(PLUGIN), "--selftest"]) == 0
    assert qc.main([str(PLUGIN)]) == 4  # 게이트 실행은 그대로 거부
