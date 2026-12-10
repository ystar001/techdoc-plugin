"""검증 V-62 — 작성 산출 꼴은 카드 하나(`cards/<card_id>_card.json` + `writer_state.json` 진행 기록).

옛 standard 원고(`document_draft.json`·`document_final.json`)는 읽기만 한다 — 새로 쓰지 않지만 qc·렌더·notion이
전처럼 읽는다(Review Focus 2). 합성 고정물만 쓴다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY_MARK = "옛 standard 원고"


def _w(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _card(cid: str) -> dict:
    return {"card_id": cid, "parent_id": "", "title": f"합성 카드 {cid}", "type": "tech",
            "sections": {"sec1": {"title": "개요", "body": "합성 본문 문장이다. " * 60}}}


def _cards_folder(tmp_path: Path) -> Path:
    out = tmp_path / "output"
    for cid in ("1.1", "1.2"):
        _w(out / "cards" / f"{cid}_card.json", _card(cid))
    _w(out / "writer_state.json", {"schema_version": "0.1.0", "section_states": {}, "events": []})
    return out


def test_v62_cards_win_over_writer_state(tmp_path):
    from scripts.card_layout import detect_mode
    from scripts.check_quality import run_quality_check

    out = _cards_folder(tmp_path)
    assert detect_mode(out) == "self_model"
    result = run_quality_check(out)
    assert result["mode"] == "self_model"
    assert "document_draft.json" not in str(result.get("error", ""))
    assert result["total_fail"] == 0


def test_v62_writer_state_only_folder_still_fails(tmp_path):
    """원고가 정말 없는 폴더(writer_state.json만)는 여전히 standard → 「원고 없음」 FAIL."""
    from scripts.check_quality import run_quality_check

    out = tmp_path / "output"
    _w(out / "writer_state.json", {"section_states": {}})
    result = run_quality_check(out)
    assert result["mode"] == "standard" and result["total_fail"] == 1


def test_v62_autopilot_disk_scan_sees_cards(tmp_path):
    """autopilot 디스크 스캔(`--resume-from-disk`)은 카드 꼴 폴더에서 작성 단계를 끝난 것으로 본다 (v1.14 단계 여덟).

    작성 완료 = draft_outline.json의 장마다 카드가 있음, 렌더 완료 = render 시작 시각 이후의 새 결과 파일."""
    import time

    from scripts.autopilot import done
    from scripts.autopilot.state import scan_completed_stages

    out = _cards_folder(tmp_path)
    _w(out / "draft_outline.json", {"sections": [{"id": "1"}]})
    state: dict = {}
    assert "write" in scan_completed_stages(out, state)
    # 렌더: 시작 기록(stage_started.render)이 없으면 미완 — IR book.json만으로는 렌더 끝으로 치지 않는다(새 규칙)
    _w(out / "render" / "ir" / "book.json", {"title": "t"})
    assert "render" not in scan_completed_stages(out, state)
    started = time.time() - 5
    state = {"stage_started": {"render": started}}
    assert "render" not in scan_completed_stages(out, state)  # 결과 파일 아직 없음
    # 기획서가 없으면 렌더 기본 형식(html·pdf·docx·md) 결과가 모두 새로 있어야 완료
    for fmt in done.RENDER_OUTPUTS:
        if fmt != "webbook":
            (out / f"report_202612100000.{fmt}").write_text("x", encoding="utf-8")
    assert "render" in scan_completed_stages(out, state)
    # 결과가 시작 시각보다 옛것이면 미완
    state = {"stage_started": {"render": time.time() + 3600}}
    assert "render" not in scan_completed_stages(out, state)


def test_v62_legacy_standard_folder_still_reads(tmp_path, fake_document_final):
    from scripts.card_layout import detect_mode
    from scripts.check_quality import run_quality_check
    from scripts.export_notion import _load_standard_sections
    from techdoc_core.qc.adapters import build_model
    from techdoc_core.qc.config import default_config

    out = tmp_path / "output"
    _w(out / "writer_state.json", {"schema_version": "0.1.0", "section_states": {}})
    _w(out / "document_draft.json", fake_document_final)
    assert detect_mode(out) == "standard"
    result = run_quality_check(out)
    assert result["mode"] == "standard" and "error" not in result
    model = build_model(tmp_path, default_config(tmp_path))  # qc standard 어댑터
    assert {"1.1.1", "2.1.1", "3.1.1"} <= set(model.cards)
    title, sections, _ = _load_standard_sections(out)  # notion 로드
    assert title == fake_document_final["title"] and sections


def test_v62_legacy_final_only_and_writer_state_only(tmp_path):
    from scripts.card_layout import detect_mode

    a = tmp_path / "a"
    _w(a / "document_final.json", {"title": "t", "sections": []})
    assert detect_mode(a) == "standard"
    b = tmp_path / "b"
    _w(b / "writer_state.json", {"section_states": {}})
    assert detect_mode(b) == "standard"  # 옛 동작 — writer_state만 있으면 standard


OUTPUT_DOCS = ("agents/techdoc-writer.md", "commands/techdoc.md", "commands/techdoc-write.md",
               "prompts/briefs/write.md", "prompts/section_write.md")
CARD_FORM = re.compile(r"cards/(?:<[^>\s]+>|\$\{?[A-Z_]+\}?|\{[^}\s]+\})_card\.json")
OLD_FORMS = ("sections/section_", "# TODO", "document_draft.json")


def _paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def _is_legacy(par: str) -> bool:
    head = par.lstrip().lstrip(">-*# ").lstrip("*「 ")
    return head.startswith(LEGACY_MARK)


def test_v62_docs_name_one_output_form():
    for rel in OUTPUT_DOCS:
        t = (ROOT / rel).read_text(encoding="utf-8")
        assert CARD_FORM.search(t), f"{rel}: 산출에 cards/<card_id>_card.json 꼴이 없다"
        for par in _paragraphs(t):
            if _is_legacy(par):
                continue
            for old in OLD_FORMS:
                assert old not in par, f"{rel}: 옛 산출 꼴 「{old}」가 새 산출로 나옴 — {par[:80]!r}"


def test_v62_export_wiki_cards_only_message(tmp_path, capsys):
    from scripts.export_wiki import main

    out = _cards_folder(tmp_path)
    code = main(["--doc", str(out), "--vault", str(tmp_path / "vault"), "--create-vault"])
    assert code == 1
    err = capsys.readouterr().err
    assert "--webbook" in err
    assert not (tmp_path / "vault").exists()  # 쓰기 전에 멈춘다


# ── fix round 1 C1: 카드 최상위 meta(기관·책임자·기간·예산 등)가 모든 형식에 실린다 ──────────────
PROJECT_META = {"institution": "합성 연구소", "pi": "합성 책임자", "period": "2024.01~2025.12",
                "budget": "1억 원", "sponsor": "합성 재단"}
PRODUCT_META = {"model": "합성 모델 X", "maker": "합성 제조사", "country": "합성국"}


def _meta_cards(d: Path) -> Path:
    _w(d / "1.1_card.json", {
        "card_id": "1.1", "parent_id": "", "title": "합성 프로젝트", "type": "project",
        "meta": PROJECT_META,
        "sections": {"sec1": {"title": "프로젝트 배경·목적", "body": "배경 글이다."}}})
    _w(d / "1.2_card.json", {
        "card_id": "1.2", "parent_id": "", "title": "합성 제품", "type": "product",
        "meta": PRODUCT_META,
        "sections": {"sec1": {"title": "배경·개발 동기", "body": "제품 글이다."}}})
    return d


def test_v62_card_meta_rendered_in_card_md():
    from techdoc_core.renderers import markdown_tree as mt

    card = {"card_id": "1.1", "title": "합성", "meta": {**PROJECT_META, "partner": "합성 협력처"},
            "sections": {"sec1": {"title": "배경", "body": "글."}}}
    _t, md = mt.render_group_md("1.1", [card])
    assert "## 개요 정보" in md and md.index("## 개요 정보") < md.index("## 배경")
    assert "- **수행 기관**: 합성 연구소" in md and "- **연구 책임자**: 합성 책임자" in md
    # 모르는 키는 독자 글에 싣지 않고 렌더 보고가 알린다(fix round 2 N2 — 작성용 키가 새지 않게)
    assert "partner" not in md and "합성 협력처" not in md
    assert "meta" in mt.RENDERED_CARD_FIELDS
    rep = mt.card_field_report([card])
    assert rep["unknown"] == {} and rep["meta_unknown"] == {"meta.partner": 1}
    assert any("실리지 않은 meta 키 1개" in ln and "meta.partner" in ln
               for ln in mt.card_field_report_lines(rep))
    # 옛 standard 경로(document_ir)가 sections에 넣은 「개요 정보」와 겹치지 않는다
    legacy = {"card_id": "1.1", "title": "합성", "meta": PROJECT_META,
              "sections": {"meta": {"title": "개요 정보", "body": "- **수행 기관**: 합성 연구소"},
                           "sec1": {"title": "배경", "body": "글."}}}
    assert mt.render_group_md("1.1", [legacy])[1].count("## 개요 정보") == 1
    # meta가 없거나 비면 렌더는 그대로
    base = mt.render_group_md("1.1", [{**card, "meta": None}])[1]
    assert mt.render_group_md("1.1", [{**card, "meta": {}}])[1] == base


def test_v62_split_card_meta_once(tmp_path):
    """분할 조각 여럿에 meta가 있어도 「개요 정보」는 한 번(첫 조각 것), 다르면 렌더 보고가 알린다(N3)."""
    from techdoc_core.renderers import markdown_tree as mt

    def piece(k: int, meta: dict) -> dict:
        return {"card_id": f"A.1.L{k}", "parent_id": "A.1", "title": "[프로젝트 심층분석] 합성",
                "meta": meta, "sections": {"sec1": {"title": f"블록 {k}", "body": "글."}}}

    same = [piece(1, PROJECT_META), piece(2, PROJECT_META)]
    _t, md = mt.render_group_md("A.1", same)
    assert md.count("## 개요 정보") == 1
    assert mt.card_field_report(same)["meta_split"] == {}
    diff = [piece(1, PROJECT_META), piece(2, {**PROJECT_META, "budget": "2억 원"})]
    _t, md = mt.render_group_md("A.1", diff)
    assert md.count("## 개요 정보") == 1 and "1억 원" in md and "2억 원" not in md
    rep = mt.card_field_report(diff)
    assert rep["meta_split"] == {"A.1": 1}
    assert any("첫 조각 것만" in ln for ln in mt.card_field_report_lines(rep))
    # 첫 조각에 meta가 없으면 meta가 있는 다음 조각 것이 실린다(잃지 않음)
    late = [piece(1, {}), piece(2, PROJECT_META)]
    assert mt.render_group_md("A.1", late)[1].count("합성 연구소") == 1


def test_v62_card_meta_in_all_formats(tmp_path):
    """IR·MD·DOCX·단일 HTML·웹북이 같은 장 md를 거쳐 메타 값을 모두 싣는다(책 PDF는 웹북 HTML을 인쇄)."""
    from docx import Document as Docx

    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.render import build_ir_from_cards, load_ir
    from techdoc_core.renderers.docx_export import DocxExporter
    from techdoc_core.renderers.md_export import MarkdownExporter
    from techdoc_core.renderers.single_html import SingleHtmlExporter
    from techdoc_core.renderers.webbook import WebbookExporter
    from tests.test_docx_from_ir import FakeRaster

    cards = _meta_cards(tmp_path / "doc" / "cards")
    needles = [*PROJECT_META.values(), *PRODUCT_META.values()]
    out = tmp_path / "out"
    build_ir_from_cards(cards, out)
    ir_dir = out / "render" / "ir"
    assert all(n in "\n".join(ch.md for ch in load_ir(ir_dir).chapters()) for n in needles)
    md_file = MarkdownExporter().from_ir(ir_dir, out / "a.md")
    assert all(n in Path(md_file).read_text(encoding="utf-8") for n in needles)
    DocxExporter().from_ir(ir_dir, out / "a.docx", rasterizer=FakeRaster())
    text = "\n".join(p.text for p in Docx(str(out / "a.docx")).paragraphs)
    assert all(n in text for n in needles)
    SingleHtmlExporter(load_tokens()).export(load_ir(ir_dir), out / "a.html", rasterizer=FakeRaster())
    assert all(n in (out / "a.html").read_text(encoding="utf-8") for n in needles)
    wb = tmp_path / "wb"
    WebbookExporter().export(cards, wb, title="합성")
    html = "".join(p.read_text(encoding="utf-8") for p in wb.rglob("*.html"))
    assert all(n in html for n in needles)


# ── fix round 1 I2: 별첨도 카드 꼴 — 분할 카드(`A.<n>.L<k>`)로 쓰고 렌더가 별첨 부로 싣는다 ─────────
def test_v62_appendix_split_cards_render_in_appendix_part(tmp_path):
    from techdoc_core.render import build_ir_from_cards

    d = tmp_path / "cards"
    _w(d / "1.1_card.json", _card("1.1"))
    names = [f"합성 별첨 블록 {i}" for i in range(1, 11)]
    for k, chunk in ((1, names[:5]), (2, names[5:])):
        _w(d / f"A.1.L{k}_card.json", {
            "card_id": f"A.1.L{k}", "parent_id": "A.1", "title": "[기술 심층분석] 합성",
            "type": "tech_appendix", "source_card_id": "1.1",
            "sections": {f"sec{i}": {"title": t, "body": f"{t} 본문."}
                         for i, t in enumerate(chunk, 1)}})
    book = build_ir_from_cards(d, tmp_path / "out")
    parts = {p.id: [ch.id for ch in p.chapters] for p in book.parts}
    assert parts.get("appendix") == ["A.1"] and "1.1" in parts.get("body", [])
    md = "\n".join(ch.md for ch in book.chapters())
    assert [md.index(n) for n in names] == sorted(md.index(n) for n in names)  # 블록 차례 그대로


def _units(text: str) -> list[str]:
    """빈 줄로 나눈 덩이 — 코드 블록은 안의 빈 줄과 관계없이 한 덩이."""
    units, cur, fence = [], [], False
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            fence = not fence
        if not ln.strip() and not fence:
            if cur:
                units.append("\n".join(cur))
            cur = []
        else:
            cur.append(ln)
    if cur:
        units.append("\n".join(cur))
    return units


def _legacy_paragraphs_only(text: str, needle: str) -> list[str]:
    """옛 원고 표지 문단과 그 바로 뒤 코드 블록 밖에서 needle이 나온 덩이."""
    bad, prev_legacy = [], False
    for u in _units(text):
        legacy = _is_legacy(u) or (u.lstrip().startswith("```") and prev_legacy)
        if needle in u and not legacy:
            bad.append(u[:80])
        prev_legacy = legacy
    return bad


def test_v62_deepdive_writes_card_form():
    dd = (ROOT / "commands" / "techdoc-deepdive.md").read_text(encoding="utf-8")
    assert re.search(r"cards/(?:\$\{?[A-Z_]+\}?|A\.\d+)\.L1_card\.json", dd), "별첨 카드 꼴 산출 없음"
    assert _legacy_paragraphs_only(dd, "document_draft.json") == []
    td = (ROOT / "commands" / "techdoc.md").read_text(encoding="utf-8")
    phase6 = td.split("### Phase 6", 1)[1].split("### Phase 7", 1)[0]
    assert "_card.json" in phase6
    writer = (ROOT / "agents" / "techdoc-writer.md").read_text(encoding="utf-8")
    appendix_out = writer.split("### Appendix 모드", 1)[1].split("###", 1)[0]
    assert "cards/" in appendix_out and "appendices/appendix_" not in appendix_out


# ── fix round 1 I1: writer가 읽는 지시문이 모두 같은 카드 꼴을 말한다 ──────────────────────────
CARD_PROMPTS = ("prompts/tech_card.md", "prompts/project_card.md", "prompts/product_card.md",
                "prompts/appendix_tech.md", "prompts/appendix_project.md",
                "prompts/section_write.md", "prompts/section_revise.md",
                "prompts/section_analysis.md", "prompts/edit_rules.md")  # fix round 2 N1
OLD_OUTPUT_MARKS = ("JSON with", "block keys", "updated_blocks", "revised_html", "HTML fragment",
                    "카드 HTML", "섹션 HTML", "overview_html", "edited_html")


def _output_section(text: str) -> str:
    m = re.search(r"^## 출력[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1) if m else ""


def test_v62_card_prompts_name_card_form():
    for rel in CARD_PROMPTS:
        t = (ROOT / rel).read_text(encoding="utf-8")
        out = _output_section(t)
        assert "card_id" in out and "sections" in out, f"{rel}: 출력 절이 카드 꼴을 말하지 않음"
        for old in OLD_OUTPUT_MARKS:
            assert old not in t, f"{rel}: 옛 출력 꼴 「{old}」"


def test_v62_prompt_card_examples_match_schema():
    """지시문·에이전트 안 카드 예시 JSON은 카드 스키마(self-model 0.2.0)를 지킨다 — 지시문끼리 어긋남 방지."""
    from techdoc_core.schemas import SelfModelCardSchema

    files = [*(ROOT / "prompts").glob("*.md"), *(ROOT / "prompts" / "_shared").glob("*.md"),
             *(ROOT / "agents").glob("*.md")]
    seen: set[str] = set()
    for p in files:
        for block in re.findall(r"```json\n(.*?)```", p.read_text(encoding="utf-8"), re.S):
            if '"card_id"' not in block or '"sections"' not in block:
                continue
            data = json.loads(block)  # 카드 예시는 그대로 읽히는 JSON이어야 한다
            SelfModelCardSchema.model_validate(data)
            seen.add(p.name)
    # 종합 분석 지시문도 검사 대상(fix round 2 N1)
    assert {"section_write.md", "section_revise.md", "section_analysis.md",
            "card_layout_conventions.md", "techdoc-writer.md"} <= seen
