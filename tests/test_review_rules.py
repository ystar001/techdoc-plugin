"""사람 검토 규칙을 관점별로 reviewer 호출에 — v1.12-f8 (F104 ③ 부분 대응 · 요구 R4 디자인 관점).

규칙의 `enforce: review` 항목을 설계 D9 관점 여섯으로 묶고(`techdoc_core.bundles.review`),
`scripts.review_rules --perspective <p>`가 그 관점의 규칙 id·한 줄을 낸다. reviewer 지시문은
`<!-- techdoc:review-rules -->` 자리에서 받는다. 문장·현장은 아직 reviewer가 없어 「검토 관점 없음」.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts import review_rules
from scripts.bundle_split import public_rule
from techdoc_core.bundles.loader import core_bundle_dir, load_rule_specs
from techdoc_core.bundles.review import (
    PERSPECTIVE_PROMPTS,
    REVIEW_RULES_MARK,
    group_review_rules,
    resolve_perspective,
    review_perspective,
    unassigned_perspectives,
)
from techdoc_core.rules.legacy_view import core_rows

PLUGIN = Path(__file__).resolve().parents[1]
PROMPTS = PLUGIN / "prompts"


def _core():
    return load_rule_specs([("core", core_bundle_dir())])


def _cli(*args: str, cwd: Path = PLUGIN) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "scripts.review_rules", *args], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8",
                          env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})


def test_f104_review_rules_grouped_by_perspective():
    """F104 ③ — 공개 본체 review 규칙은 관점을 싣고, 관점별로 묶인다."""
    rows = core_rows()  # v1.12-k5: 본체 규칙 정본의 옛 꼴 보기
    reviews = [e for r in rows for e in r["enforce"] if "review" in e]
    assert len(reviews) > 30
    assert all(e.get("perspective") in PERSPECTIVE_PROMPTS for e in reviews)
    groups = group_review_rules(_core())
    ids = {p: {rid for rid, _t in v} for p, v in groups.items()}
    assert "Q1-006" in ids["domain"]          # 분야 전문가(원문 대조) — 출처를 지어내지 않음
    assert "W-143" in ids["design"]           # 독립 디자인 검토자
    assert "Q4-005" in ids["consistency"]     # 조정자 — 같은 말을 두 번 하지 않음
    assert "Q2-016" in ids["prose"]           # 독자 관점 검토
    assert ids.get("", set()) == set()        # 공개 본체에 미분류 없음
    out = _cli("--perspective", "tech")
    assert out.returncode == 0, out.stderr
    assert "- Q1-006 " in out.stdout and "W-143" not in out.stdout
    # tech·market은 같은 분야 관점
    assert _cli("--perspective", "market").stdout == out.stdout


def test_f104_review_perspective_from_label():
    assert review_perspective("분야 전문가(원문 대조)") == "domain"
    assert review_perspective("분야 전문가(정책)") == "policy"
    assert review_perspective("독립 디자인 검토자 + 조정자") == "design"
    assert review_perspective("조정자(배포본을 열어 인쇄 허용 확인)") == "consistency"
    assert review_perspective("독자 관점 검토") == "prose"
    assert review_perspective("사용자 확인") is None
    assert resolve_perspective("tech") == "domain" and resolve_perspective("디자인") == "design"


def test_f104_public_rule_keeps_review_with_perspective():
    """bundle_split 공개판 — review 항목은 관점과 일반 검토자 이름으로(세부 이름은 비공개 대장에)."""
    row = public_rule({"id": "Q1-001", "title": "t", "rule": "r", "core": ["품질"], "area": "Q1",
                       "layer": "본체", "status": "적용됨",
                       "enforce": [{"gate": "V1", "level": "막음"},
                                   {"review": "분야 전문가(원문 대조)", "level": "사람"},
                                   {"review": "덱 검토", "level": "사람"},
                                   {"review": "사용자 확인", "level": "사람"},
                                   {"tool": "x.py", "level": "구조"}]})
    assert row["enforce"] == [{"gate": "V1", "level": "막음"},
                              {"review": "분야 전문가", "level": "사람", "perspective": "domain"},
                              {"tool": "검사기", "level": "구조"}]  # 도구는 종류만(F104 ④)


def test_f104_layers_overlap_project_rules(tmp_path):
    """층 겹침 — 프로젝트 층 규칙(관점 없이 검토자 이름만)도 이름으로 갈라 함께 낸다."""
    (tmp_path / ".techdoc").mkdir()
    (tmp_path / ".techdoc" / "rules.yaml").write_text(
        "- {id: Q1-900, title: 프로젝트 고유 검토 규칙, rule: r, core: [품질], area: Q1,"
        " layer: 프로젝트, status: 적용됨, enforce: [{review: 분야 전문가, level: 사람}]}\n",
        encoding="utf-8")
    out = _cli("--perspective", "domain", "--project", str(tmp_path))
    assert out.returncode == 0, out.stderr
    assert "- Q1-900 프로젝트 고유 검토 규칙" in out.stdout and "- Q1-006 " in out.stdout
    assert "Q1-900" not in _cli("--perspective", "domain").stdout


def test_f104_reviewer_prompts_have_include():
    for name in ("review_tech.md", "review_market.md", "review_policy.md",
                 "review_consistency.md", "design_review.md"):
        assert REVIEW_RULES_MARK in (PROMPTS / name).read_text(encoding="utf-8"), name
    cmd = (PLUGIN / "commands" / "techdoc-review.md").read_text(encoding="utf-8")
    assert "scripts.review_rules" in cmd and REVIEW_RULES_MARK in cmd
    agent = (PLUGIN / "agents" / "techdoc-reviewer.md").read_text(encoding="utf-8")
    assert "design_review.md" in agent and REVIEW_RULES_MARK in agent


def test_f104_unassigned_perspective_reported():
    """문장·현장은 reviewer가 아직 없다 — 「검토 관점 없음」 목록으로 보고(D9 여섯 완성은 v2.0)."""
    un = unassigned_perspectives(group_review_rules(_core()))
    assert set(un) == {"prose", "field"}
    assert un["prose"]  # 독자 관점 검토 규칙이 여기 남는다
    out = _cli("--unassigned")
    assert out.returncode == 0, out.stderr
    assert "검토 관점 없음" in out.stdout and "문장" in out.stdout and "현장" in out.stdout
    assert "디자인" not in out.stdout.split("검토 관점 없음", 1)[1]


def test_f104_unknown_perspective_rejected():
    out = _cli("--perspective", "nope")
    assert out.returncode == 2 and "모르는 검토 관점" in out.stderr


def test_r4_design_perspective_maps_to_design_review_prompt():
    assert PERSPECTIVE_PROMPTS["design"] == ("design_review.md",)
    assert (PROMPTS / "design_review.md").is_file()
    text = review_rules.render_rules("design", _core())
    assert "W-143" in text and "design_review.md" in text
    assert "Q1-006" not in text


def test_r4_design_review_checklist_sections():
    """요구 R4 — 디자인 전문가 체크리스트: 표지·쪽·슬라이드·판별 네 절, 지적은 D9 finding 꼴."""
    text = (PROMPTS / "design_review.md").read_text(encoding="utf-8")
    heads = [ln[3:].strip() for ln in text.splitlines() if ln.startswith("## ")]
    for want in ("표지", "쪽", "슬라이드", "판별"):
        assert any(h.startswith(want) for h in heads), (want, heads)
    assert "nature: 디자인" in text and "severity" in text
    assert "_shared/data_boundary.md" in text
    for probe in ("12pt", "캡션", "한 장 한 메시지", "글자 하한", "판 배지"):
        assert probe in text, probe


def test_r4_design_review_uses_tokens_and_routes_findings():
    """리뷰 1차 — 새 숫자 대신 토큰 이름, 빠진 점검(쪽 안 대비·행간·격자·해상도), 디자인 지적의 길."""
    text = (PROMPTS / "design_review.md").read_text(encoding="utf-8")
    assert "35~45" not in text
    for probe in ("web.layout.content_max_w", "print.page.text_width", "print.leading.body",
                  "쪽 안 글자 대비", "격자", "해상도"):
        assert probe in text, probe
    tokens = (core_bundle_dir() / "tokens.yaml").read_text(encoding="utf-8")
    import re
    for name in set(re.findall(r"`((?:web|print|contrast)\.[a-z_.]+[a-z_])`", text)):
        assert f"name: {name}" in tokens, name  # 지시문이 부르는 토큰은 정본에 있다
    cmd = (PLUGIN / "commands" / "techdoc-review.md").read_text(encoding="utf-8")
    assert "디자인 도메인 지적의 길" in cmd
    for probe in ("토큰", "렌더러", "표지 설계", "revision_instruction", "suggestion"):
        assert probe in cmd.split("디자인 도메인 지적의 길", 1)[1].split("### 5.")[0], probe
