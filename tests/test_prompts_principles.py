"""F103·요구 R1-1 — 원칙 주입·P0 최우선 규칙·지시문 틀·include lint (설계 D16).

- 모든 agent·명령·지시문 머리에 include 표지(`<!-- techdoc:include principles -->`)
- `bundles/core/principles.yaml`(techdoc-principles/1) → `prompts/_shared/principles.md` P0 블록 동기
- 아래 층은 더하기만, 본체 P0을 바꾸거나 끄려면 override: true + why
- 지시문 틀 `prompts/briefs/<단계>.md` — 목표·입력·산출·끝 기준·관련 규칙 id
"""
from __future__ import annotations

import hashlib
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from scripts import check_prompts as cp
from techdoc_core import principles as pr

PLUGIN = Path(__file__).resolve().parent.parent
PROMPTS = PLUGIN / "prompts"
CORE_YAML = PLUGIN / "bundles" / "core" / "principles.yaml"
PRINCIPLES_MD = PROMPTS / "_shared" / "principles.md"
BRIEF_STAGES = ("plan", "outline", "research", "write", "review", "render", "deck", "edition")
# 작성·검토·다시 쓰기 지시문(브리프 「주입 대상」) — h·i의 deck_*·edition_*는 생기면 같이 걸린다
WRITER_REVIEWER_GLOBS = ("*_card.md", "appendix_*.md", "section_*.md", "review_*.md",
                         "design_review.md", "enrich_card.md", "deck_*.md", "edition_*.md")
# 에이전트 출력 JSON 계약(f2-1 이전 값) — 원칙 주입은 머리 표지·참조 줄만 더하고 출력 형식은 그대로
AGENT_JSON_SHA = {
    "techdoc-researcher": (2, "3ee22dfb6c70f42ddba6564881c49e03341cc0d33fcd67e32e4096e28a30fcbd"),
    # v1.12-k6(설계 C.5 ⑥·QD-107): 지적에 adds_fact·checked·locator를 단 꼴로 바꿈(의도한 계약 변경)
    # v1.13 Task 4(q4, E35 ③): 출력 JSON에 절마다 세 물음 칸 `sections[]`(target·perspective·questions·issues)를
    # 더함(기존 칸 그대로 — 의도한 계약 변경). 옛 값 aa21ef4da490be9967de481ea627e75f6e15f7c2bc3f659fc2eff5563b33befa
    "techdoc-reviewer": (2, "59d6ae1bae1230c003cbd2be2b2b91e27f3b3d3c051cc04ea355ef2716e766e3"),
    # v1.12.1(검증 V-62): 산출 예시를 카드 꼴(card_id·sections·ref_ids)로 바꿈 — 작성 산출 정본을 카드 하나로
    # 정한 의도한 계약 변경(카드 스키마 자체는 그대로 — self-model 0.2.0)
    # E35(v1.13): 진행 기록 예시의 `"chars": "1200/2500"`·`"0/2500"`·`"0/6000"`(쓴 것/목표)을 쓴 글자 수만
    # (`"1200"`·`"0"`)으로 — 글자 수 목표를 없앤 의도한 변경(writer_state 스키마 `chars: str`은 그대로).
    # 옛 값 5c2f663e9be5952280a7167298b99696b88c39d1e68493c69a0ff7e9de09dfb5
    "techdoc-writer": (3, "f25999122c36d30480b889bc7d775f1668f9ab6c5c4a12244bf48a0b24e3bc7d"),
}
# 본체 문구에 들어가면 안 되는 분야 낱말 예(공개 경계 낱말 파일과 함께 본다)
DOMAIN_WORDS = ("농업", "농업인", "농가", "작물", "재배", "축산", "스마트팜")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _core_items() -> list[dict]:
    return yaml.safe_load(_read(CORE_YAML))["items"]


# ── F103 ──────────────────────────────────────────────────────────────


def test_f103_all_prompts_have_include():
    """F103 ③ — agent·명령·지시문(틀 포함) 모두 머리에 include 표지, 빠지면 check_prompts 실패."""
    files = cp.target_files(PLUGIN)
    names = {p.relative_to(PLUGIN).as_posix() for p in files}
    assert "agents/techdoc-writer.md" in names and "commands/techdoc.md" in names
    assert "prompts/tech_card.md" in names and "prompts/briefs/write.md" in names
    assert not any(n.startswith("prompts/_shared/") for n in names)
    assert cp.missing_include(PLUGIN) == []
    for p in files:
        assert cp.has_include(_read(p)), p


def test_f103_missing_include_fails_lint(tmp_path):
    """F103 ③ — 표지가 없거나 머리가 아닌 자리에 있으면 검사 종료 1, --fix-includes가 머리에 넣는다(멱등)."""
    for d in ("agents", "commands", "prompts/briefs", "prompts/_shared"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "agents" / "a.md").write_text("---\nname: a\n---\n\n본문\n", encoding="utf-8")
    (tmp_path / "commands" / "c.md").write_text(
        "# 명령\n\n" + cp.INCLUDE_BLOCK + "\n", encoding="utf-8")  # 머리가 아님
    (tmp_path / "prompts" / "p.md").write_text(cp.INCLUDE_BLOCK + "\n# 지시문\n", encoding="utf-8")
    missing = [p.relative_to(tmp_path).as_posix() for p in cp.missing_include(tmp_path)]
    assert missing == ["agents/a.md", "commands/c.md"]
    cp.fix_includes(tmp_path)
    assert cp.missing_include(tmp_path) == []
    a = _read(tmp_path / "agents" / "a.md")
    assert a.startswith("---\nname: a\n---\n" + cp.INCLUDE_BLOCK)  # 앞머리(frontmatter) 뒤
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.md")}
    cp.fix_includes(tmp_path)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.md")} == before


def test_f103_principles_no_domain_words():
    """F103 — 본체 원칙·P0·지시문 틀에 분야·시리즈 낱말 0(셋째 물음은 「그 분야의 실무자」)."""
    texts = {p: _read(p) for p in [PRINCIPLES_MD, CORE_YAML, *sorted((PROMPTS / "briefs").glob("*.md"))]}
    words = list(DOMAIN_WORDS)
    words_file = PLUGIN.parent / ".boundary_words.txt"
    if words_file.exists():
        words += [w.strip() for w in _read(words_file).splitlines()
                  if w.strip() and not w.startswith("#")]
    for p, t in texts.items():
        assert [w for w in words if w in t] == [], p
    md = _read(PRINCIPLES_MD)
    assert pr.PRACTITIONER_DEFAULT == "그 분야의 실무자" and pr.PRACTITIONER_DEFAULT in md
    # 핵심 규칙 셋·세 물음은 참고 블록(guidance.yaml QA-120·QA-121), 판단 순서는 효력 순서(설계 B.2, k6 C.5 ③)
    for key in ("품질", "일관성", "쉬운 말", "중복 줄이기는 품질 아래"):
        assert key in md, key
    from techdoc_core.rules.charter import EFFECT_ORDER

    assert EFFECT_ORDER in md and "원문 > 확정 규칙 > 사용자 결정" not in md
    for q in ("지금", "미래"):
        assert q in md


def test_f103_domain_words_override_practitioner(tmp_path):
    """F103 — 분야 묶음 `words.practitioner`가 셋째 물음·P0 문구의 낱말을 덮어쓴다(본체 파일은 그대로)."""
    dom = tmp_path / "domain"
    dom.mkdir()
    (dom / "principles.yaml").write_text(
        "schema: techdoc-principles/1\nwords:\n  practitioner: 현장 기술자\n", encoding="utf-8")
    p = pr.merge_layers([("core", CORE_YAML), ("domain", dom / "principles.yaml")])
    assert p.words["practitioner"] == "현장 기술자"
    out = pr.render_principles(_read(PRINCIPLES_MD), p)
    assert "현장 기술자" in out and pr.PRACTITIONER_DEFAULT not in out
    assert pr.PRACTITIONER_DEFAULT in _read(PRINCIPLES_MD)


def test_f103_briefs_fields():
    """F103 ② — 단계별 지시문 틀: 목표·입력·산출·끝 기준·관련 규칙 id 자리 + include 표지.
    v1.13 k11: 작성·덱·검토·조사 틀의 규칙 자리는 단계 규칙 묶음(`<!-- techdoc:rules stage=… -->`), 나머지는 P0 id."""
    for stage in BRIEF_STAGES:
        p = PROMPTS / "briefs" / f"{stage}.md"
        t = _read(p)
        assert cp.has_include(t), p
        for field in cp.BRIEF_FIELDS:
            assert re.search(rf"^## {re.escape(field)}\s*$", t, re.M), (stage, field)
        rules = t.split("## 관련 규칙 id", 1)[1]
        if stage in cp.RULES_SLOT_BRIEFS:
            assert cp.RULES_SLOT in rules and "{brief_path}" in rules, stage
        else:
            assert re.search(r"P0-\d\d", rules), stage  # 관련 P0 id
    assert cp.check_briefs(PLUGIN) == []


def test_f103_agent_output_schema_unchanged():
    """F103 회귀 조건 — writer·reviewer·researcher 출력 JSON 블록은 f2-1 앞과 바이트 같음."""
    for name, (n, sha) in AGENT_JSON_SHA.items():
        t = _read(PLUGIN / "agents" / f"{name}.md")
        blocks = re.findall(r"```json\n(.*?)```", t, re.S)
        assert len(blocks) == n, name
        assert hashlib.sha256("\n---\n".join(blocks).encode()).hexdigest() == sha, name
        assert "_shared/principles.md" in t, name  # 주입은 참조 한 줄로(복사 아님)


# ── 요구 R1-1 (P0) ─────────────────────────────────────────────────────


def test_r1_p0_items_have_kind_and_source():
    """R1-1 — P0 항목마다 kind·area·한 줄 text·why·출처·since, 금지·필수 둘 다 있음."""
    data = yaml.safe_load(_read(CORE_YAML))
    assert data["schema"] == pr.SCHEMA
    items = pr.merge_layers([("core", CORE_YAML)]).items
    assert len(items) == len(data["items"]) and len(items) <= 20  # 짧은 목록
    assert {i.kind for i in items} == {"must_not", "must"}
    for i in items:
        assert re.fullmatch(r"P0-\d{2,}", i.id)
        assert i.text and "\n" not in i.text and i.why and i.since
        assert i.source and all(pr.SOURCE_RE.fullmatch(s) for s in i.source), i.id
    texts = " ".join(i.text for i in items)
    # 브리프 첫 목록 — 반복 실수(V93·V94·V95)는 qc 규칙 id를 출처로
    srcs = {s for i in items for s in i.source}
    assert {"V93", "V94", "V95", "요구 R1-1", "요구 R5", "요구 R6-1", "요구 R6-2"} <= srcs
    for key in ("자르", "번역투", "[REF-xxx]", "평서문", "실무자", "밖으로"):
        assert key in texts, key


def test_r1_p0_data_boundary_is_p0_must_not():
    """R1-1 — 데이터 외부 반출 금지(사용자 요청 2026-11-25)는 P0 「반드시 하지 말 것」이고 세부 파일을 가리킨다."""
    items = pr.merge_layers([("core", CORE_YAML)]).items
    hit = [i for i in items if "data_boundary.md" in i.text]
    assert len(hit) == 1 and hit[0].kind == "must_not"
    md = _read(PRINCIPLES_MD)
    assert "_shared/data_boundary.md" in md


def test_r1_p0_block_in_sync_with_yaml():
    """R1-1 → v1.13 k11 — principles.md에는 P0 블록이 없다(단계 규칙 묶음 brief로 옮김). 본체 P0은 모두 새 규칙의
    alias로 대응하고, check_prompts는 새 꼴에서 종료 0."""
    md = _read(PRINCIPLES_MD)
    assert cp.P0_START not in md and cp.P0_END not in md
    assert cp.p0_in_sync(PLUGIN)
    from techdoc_core.rules import charter as ch
    from techdoc_core.rules.legacy_view import read_records

    places = ch.p0_places(read_records(CORE_YAML.parent))
    assert {i.id for i in pr.merge_layers([("core", CORE_YAML)]).items} <= set(places)
    r = subprocess.run([sys.executable, "-m", "scripts.check_prompts"], cwd=PLUGIN,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr


def test_r1_p0_out_of_sync_fails(tmp_path):
    """R1-1 → v1.13 k11 — 새 꼴 principles.md는 principles.yaml 문구와 무관(바꿔도 통과). 옛 P0 표지가 남은 글은
    검사 실패, --sync-p0은 P0 블록을 되살리지 않는다."""
    root = _mini_root(tmp_path)
    y = root / "bundles" / "core" / "principles.yaml"
    data = yaml.safe_load(_read(y))
    data["items"][0]["text"] = "바뀐 문구."
    y.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    md = root / "prompts" / "_shared" / "principles.md"
    assert cp.p0_in_sync(root) and cp.main(["--root", str(root)]) == 0
    assert cp.main(["--root", str(root), "--sync-p0"]) == 0
    assert cp.P0_START not in _read(md) and "바뀐 문구." not in _read(md)
    md.write_text(_read(md) + f"\n{cp.P0_START}\n- **P0-01** 옛 블록\n{cp.P0_END}\n", encoding="utf-8")
    assert cp.main(["--root", str(root)]) == 1
    assert any("옛 P0 블록" in p for p in cp.check(root))


def test_r1_p0_injected_in_all_writer_reviewer_prompts():
    """R1-1 — 작성·검토·다시 쓰기 지시문과 writer·reviewer·researcher 에이전트 모두 P0을 받는다."""
    files = sorted({p for g in WRITER_REVIEWER_GLOBS for p in PROMPTS.glob(g)})
    names = {p.name for p in files}
    assert {"tech_card.md", "project_card.md", "product_card.md", "appendix_tech.md",
            "appendix_project.md", "section_write.md", "section_revise.md", "section_analysis.md",
            "review_tech.md", "review_consistency.md", "design_review.md", "enrich_card.md"} <= names
    for p in files:
        t = _read(p)
        assert cp.has_include(t) and "_shared/principles.md" in t, p
    assert cp.p0_targets(PLUGIN) == files
    for name in ("techdoc-writer", "techdoc-reviewer", "techdoc-researcher"):
        t = _read(PLUGIN / "agents" / f"{name}.md")
        assert cp.has_include(t), name
        # 핵심 참조 목록 첫 줄이 원칙 파일(데이터 경계 참조는 그대로 남음)
        refs = t.split("## 핵심 참조 문서", 1)[1]
        first = next(ln for ln in refs.splitlines() if ln.startswith("- "))
        assert "_shared/principles.md" in first, name
        assert "_shared/data_boundary.md" in t, name


def test_r1_p0_lower_layer_cannot_drop_without_override(tmp_path):
    """R1-1 — 아래 층은 더하기만. 본체 P0을 다시 적거나 끄려면 override: true + why."""
    base = {"kind": "must", "area": "style", "text": "더한 규칙.", "why": "이유",
            "source": ["findings F103"], "since": "1.12.0"}

    layer = _layer_writer(tmp_path)
    core = ("core", CORE_YAML)
    n_core = len(pr.merge_layers([core]).items)
    # 더하기 — 통과(아래 층 id는 층 머리글자: 분야 D)
    added = pr.merge_layers([core, layer("domain", [{**base, "id": "P0-D01"}])])
    assert len(added.items) == n_core + 1 and added.items[-1].layer == "domain"
    # 끄기만 적음(override 없음) — 거부
    with pytest.raises(pr.PrinciplesError, match="override"):
        pr.merge_layers([core, layer("series", [{"id": "P0-01", "off": True}])])
    # 바꿔 적기(override 없음) — 거부
    with pytest.raises(pr.PrinciplesError, match="override"):
        pr.merge_layers([core, layer("kind", [{**base, "id": "P0-01"}])])
    # override 있으나 why 없음 — 거부
    with pytest.raises(pr.PrinciplesError, match="why"):
        pr.merge_layers([core, layer("project", [{"id": "P0-01", "off": True, "override": True}])])
    # override + why — 끔
    dropped = pr.merge_layers([core, layer("project", [
        {"id": "P0-01", "off": True, "override": True, "why": "이 프로젝트는 원문 대역집이라 따로 검증"}])])
    assert "P0-01" not in {i.id for i in dropped.items}
    assert [d.id for d in dropped.dropped] == ["P0-01"]
    # 없는 항목을 끄면 오류(오타로 아무것도 안 꺼지는 일 막음)
    with pytest.raises(pr.PrinciplesError, match="P0-77"):
        pr.merge_layers([core, layer("project", [
            {"id": "P0-77", "off": True, "override": True, "why": "x"}])])


def _layer_writer(tmp_path: Path):
    def layer(name: str, items: list[dict], sub: str = "") -> tuple[str, Path]:
        p = tmp_path / (sub or name) / "principles.yaml"
        p.parent.mkdir(exist_ok=True)
        p.write_text(yaml.safe_dump({"schema": pr.SCHEMA, "items": items}, allow_unicode=True),
                     encoding="utf-8")
        return name, p
    return layer


_BASE = {"kind": "must", "area": "style", "text": "더한 규칙.", "why": "이유",
         "source": ["findings F103"], "since": "1.12.0"}


def test_r1_p0_lower_layer_id_prefix(tmp_path):
    """R1-1 리뷰 I2 — 아래 층 새 id는 층 머리글자(K·D·S·P)를 단다. 본체가 뒤에 P0-14를 더해도 안 부딪힘."""
    layer = _layer_writer(tmp_path)
    core = ("core", CORE_YAML)
    assert pr.LAYER_PREFIX == {"kind": "K", "domain": "D", "series": "S", "project": "P"}
    for name, good in (("kind", "P0-K01"), ("domain", "P0-D01"), ("series", "P0-S01"),
                       ("project", "P0-P01")):
        ids = {i.id for i in pr.merge_layers([core, layer(name, [{**_BASE, "id": good}])]).items}
        assert good in ids
        with pytest.raises(pr.PrinciplesError, match="머리글자"):
            pr.merge_layers([core, layer(name, [{**_BASE, "id": "P0-90"}])])
    # 다른 층 머리글자도 거부(분야 층이 P0-P01을 쓰면 프로젝트 층과 부딪힘)
    with pytest.raises(pr.PrinciplesError, match="머리글자"):
        pr.merge_layers([core, layer("domain", [{**_BASE, "id": "P0-P01"}])])
    # 본체는 머리글자 없는 P0-NN만
    with pytest.raises(pr.PrinciplesError):
        pr.merge_layers([layer("core", [{**_BASE, "id": "P0-D01"}], sub="c2")])
    # 본체에 P0-14가 생겨도 분야 P0-D01과 안 부딪힘
    core14 = layer("core", [{**_BASE, "id": "P0-14"}], sub="core14")
    both = pr.merge_layers([core14, layer("domain", [{**_BASE, "id": "P0-D01"}])])
    assert {i.id for i in both.items} == {"P0-14", "P0-D01"}


def test_r1_p0_override_new_id_and_readd_dropped(tmp_path):
    """R1-1 리뷰 M2 — 새 id에 override: true는 오류, 아래 층이 끈 id를 override 없이 다시 더하면 오류."""
    layer = _layer_writer(tmp_path)
    core = ("core", CORE_YAML)
    with pytest.raises(pr.PrinciplesError, match="새 항목"):
        pr.merge_layers([core, layer("domain", [{**_BASE, "id": "P0-D01", "override": True}])])
    off = layer("series", [{"id": "P0-01", "off": True, "override": True, "why": "시리즈 사정"}])
    with pytest.raises(pr.PrinciplesError, match="끈"):
        pr.merge_layers([core, off, layer("project", [{**_BASE, "id": "P0-01"}])])
    back = pr.merge_layers([core, off, layer("project", [
        {**_BASE, "id": "P0-01", "override": True, "why": "이 프로젝트는 다시 켬"}])])
    assert "P0-01" in {i.id for i in back.items}


def test_r1_p0_source_re_strict():
    """R1-1 리뷰 M3 — 출처 꼴은 좁게: P0 id·임시 꼴은 출처가 아님."""
    ok = ("findings F103", "요구 R0", "요구 R1-1", "요구 R6-2", "결정 E18", "결정 E23-1",
          "V94", "PLG-RD-table_split", "TR-01", "NC-02", "Q1-006")
    bad = ("P0-01", "P0-D01", "요구 R-data", "결정 Eabc", "findings 103", "V", "요구 R1-x", "아무말")
    for s in ok:
        assert pr.SOURCE_RE.fullmatch(s), s
    for s in bad:
        assert not pr.SOURCE_RE.fullmatch(s), s


def test_r1_p0_review_fixes_text():
    """R1-1 리뷰 M1·M4·M5·M6 — P0-08 출처 요구 R0, P0-12 행동 문장, 작성 틀에 P0-12, 사용자 override 안내."""
    items = {i.id: i for i in pr.merge_layers([("core", CORE_YAML)]).items}
    assert items["P0-08"].source == ["요구 R0"]
    assert "P0-02" in items["P0-12"].text and "기한" in items["P0-12"].text
    # v1.13 k11: 작성 틀은 P0 id 대신 단계 규칙 묶음 자리 — P0-12의 새 자리(K-03)는 brief 헌장에 늘 실린다
    rules = _read(PROMPTS / "briefs" / "write.md").split("## 관련 규칙 id", 1)[1]
    assert "<!-- techdoc:rules stage=write" in rules
    md = _read(PRINCIPLES_MD)
    assert re.search(r"사용자가 P0[을를] 바꾸려면 프로젝트 층.*override.*why", md)
    req = PLUGIN.parent / "docs" / "superpowers" / "notes" / "2026-11-25-user-requirements.md"
    if req.exists():  # 비공개 레포 문서(공개 미러에는 없음)
        assert re.search(r"^\| R0 \| 데이터 외부 반출 금지", _read(req), re.M)


# 서브에이전트를 부르는 명령 → 쓰는 지시문 틀(리뷰 I1)
ASSEMBLY = {"techdoc-write": ("write",), "techdoc-rewrite": ("write",), "techdoc-enrich": ("write",),
            "techdoc-deepdive": ("research", "write"), "techdoc-research": ("research",),
            "techdoc-review": ("review",), "techdoc-outline": ("outline",),
            "techdoc-plan": ("plan",),
            "techdoc": ("outline", "research", "write", "review"),
            "techdoc-deck": ("deck",)}  # v1.12-h5


def test_f103_commands_assemble_brief():
    """F103 리뷰 I1 — 서브에이전트를 부르는 명령은 층을 겹친 원칙 출력과 맞는 지시문 틀로 브리프를 조립한다."""
    assert cp.ASSEMBLY_COMMANDS == ASSEMBLY
    for cmd, stages in ASSEMBLY.items():
        t = _read(PLUGIN / "commands" / f"{cmd}.md")
        assert cp.ASSEMBLY_MARK in t, cmd
        sec = t.split(cp.ASSEMBLY_MARK, 1)[1]
        assert "python -m scripts.check_prompts --project <project_root> --print" in sec, cmd
        for st in stages:
            assert f"prompts/briefs/{st}.md" in sec, (cmd, st)
    assert cp.check_assembly(PLUGIN) == []
    auto = _read(PLUGIN / "commands" / "techdoc-autopilot.md")
    assert "check_prompts --project" in auto  # autopilot은 위 명령을 부르므로 그 조립을 거친다는 안내


def test_f103_assembly_lint_catches_missing(tmp_path):
    """F103 리뷰 I1 — 조립 절이 빠진 명령은 검사 실패."""
    (tmp_path / "commands").mkdir()
    (tmp_path / "commands" / "techdoc-write.md").write_text("# 쓰기\n", encoding="utf-8")
    probs = cp.check_assembly(tmp_path)
    assert any("techdoc-write.md" in p for p in probs)


def test_r1_p0_deterministic_sync(tmp_path):
    """R1-1 — sync는 결정적: 두 번 돌려도 같은 바이트, yaml 항목 순서를 섞어도 같은 글. P0 줄 렌더(아래 층 항목을
    --print 끝 절로 낼 때 쓰는 render_p0_block)도 순서와 무관(금지 → 필수, id 정렬)."""
    root = _mini_root(tmp_path)
    md = root / "prompts" / "_shared" / "principles.md"
    cp.sync_p0(root)
    first = md.read_bytes()
    cp.sync_p0(root)
    assert md.read_bytes() == first
    y = root / "bundles" / "core" / "principles.yaml"
    items = pr.merge_layers([("core", y)]).items
    block = pr.render_p0_block(items)
    data = yaml.safe_load(_read(y))
    random.Random(7).shuffle(data["items"])
    y.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    cp.sync_p0(root)
    assert md.read_bytes() == first
    assert pr.render_p0_block(pr.merge_layers([("core", y)]).items) == block
    ids = re.findall(r"\*\*(P0-\d+)\*\*", block)
    nots = [i.id for i in sorted(items, key=lambda i: i.id) if i.kind == "must_not"]
    assert ids[: len(nots)] == nots


def test_r1_project_print_merges_layers(tmp_path):
    """R1-1·F103 — `--project` 출력은 층을 겹친 P0(아래 층 더한 항목)과 분야 낱말을 반영한다."""
    proj = tmp_path / "proj"
    (proj / ".techdoc").mkdir(parents=True)
    (proj / ".techdoc" / "principles.yaml").write_text(yaml.safe_dump({
        "schema": pr.SCHEMA, "words": {"practitioner": "현장 기술자"},
        "items": [{"id": "P0-P01", "kind": "must_not", "area": "process", "text": "프로젝트 금지 한 줄.",
                   "why": "이유", "source": ["결정 E99"], "since": "1.12.0"}]},
        allow_unicode=True), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "scripts.check_prompts", "--project", str(proj), "--print"],
                       cwd=PLUGIN, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "**P0-P01**" in r.stdout and "프로젝트 금지 한 줄." in r.stdout
    assert "현장 기술자" in r.stdout and pr.PRACTITIONER_DEFAULT not in r.stdout


def _mini_root(tmp_path: Path) -> Path:
    root = tmp_path / "plugin"
    (root / "bundles" / "core").mkdir(parents=True)
    (root / "prompts" / "_shared").mkdir(parents=True)
    (root / "bundles" / "core" / "principles.yaml").write_bytes(CORE_YAML.read_bytes())
    (root / "prompts" / "_shared" / "principles.md").write_bytes(PRINCIPLES_MD.read_bytes())
    return root
