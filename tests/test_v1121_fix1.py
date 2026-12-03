"""v1.12.1 Task 5~7 묶음 리뷰 Minor 1~6 고침 (fix round 1). 합성 입력·임시 폴더만."""
from __future__ import annotations

import json
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]


# Minor 1 — raw 칸(결론·핵심요약)도 원천 해시에
def test_v1121_m1_source_hash_includes_raw_fields():
    from techdoc_core.models import Document
    from techdoc_core.render.document_ir import assemble_ir_from_document

    def raw(conc: str, one: str) -> dict:
        return {"title": "책", "sections": [], "tech_cards": [{
            "id": "1.1.1", "name": "센서", "blocks": {"overview": "개요다."},
            "conclusion": [conc], "quick_summary": {"one_sentence": one}}]}

    def h(r: dict) -> str:
        return assemble_ir_from_document(Document.from_dict(r), raw=r).source_hash

    base = h(raw("결론 가", "한 줄 가"))
    assert base == h(raw("결론 가", "한 줄 가"))  # 결정적
    assert base != h(raw("결론 나", "한 줄 가"))
    assert base != h(raw("결론 가", "한 줄 나"))


# Minor 2 — standard 모드인데 writer_state.json이 없을 때
def test_v1121_m2_standard_without_writer_state(tmp_path):
    from scripts.card_layout import card_id_problem

    out = tmp_path / "old"
    out.mkdir()
    (out / "document_final.json").write_text(json.dumps({
        "tech_cards": [{"id": "1.1.1"}], "project_cards": [{"id": "1.2.1"}],
        "tech_appendices": [{"id": "A.1"}]}), encoding="utf-8")
    msg = card_id_problem(out, "9.9.9")
    assert "1.1.1" in msg and "1.2.1" in msg and "A.1" in msg
    assert "카드가 없다" not in msg
    assert card_id_problem(out, "1.1.1") is None
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "document_draft.json").write_text("{}", encoding="utf-8")
    msg = card_id_problem(empty, "1.1")
    assert "writer_state.json" in msg and "<" not in msg


# Minor 3 — 제목의 큰따옴표·같은 이름의 파일
def test_v1121_m3_new_project_title_quote_and_file(tmp_path, capsys):
    from scripts import new_project as np_cli

    proj = tmp_path / "따옴표"
    assert np_cli.main([str(proj), "--title", '노지 "관수" 보고서']) == 4
    assert not proj.exists()
    assert "큰따옴표" in capsys.readouterr().err
    f = tmp_path / "파일"
    f.write_text("x", encoding="utf-8")
    assert np_cli.main([str(f)]) == 1
    err = capsys.readouterr().err
    assert "같은 이름의 파일이 있음" in err
    assert f.read_text(encoding="utf-8") == "x"


# Minor 4 — 명령 문서 예시는 변수 꼴(「제목」이 글자 그대로 넘어가지 않게)
def test_v1121_m4_new_command_example_uses_variables():
    doc = (PLUGIN / "commands" / "techdoc-new.md").read_text(encoding="utf-8")
    block = re.search(r"```bash\n(.*?)```", doc, re.S).group(1)
    assert '--title "제목"' not in block and "--kind tech_report" not in block
    assert '"$TITLE"' in block and '"$NEW_DIR"' in block


# Minor 5 — 깨진 상태 JSON
def test_v1121_m5_autopilot_status_broken_state(tmp_path, capsys):
    from scripts.autopilot import control

    out = tmp_path / "output"
    out.mkdir()
    (out / "autopilot_state.json").write_text("{깨짐", encoding="utf-8")
    assert control.main(["status", "--doc", str(out)]) == 1
    err = capsys.readouterr().err
    assert "autopilot_state.json" in err and "Traceback" not in err


# Minor 6 — 지수 꼴 원고 글자는 옛 꼴
def test_v1121_m6_exponent_label_uses_old_format():
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.charts import render_chart_block

    svg = render_chart_block('{"type":"bar","categories":["가","나"],"values":[1.5e2, 112.0]}', load_tokens())
    vals = re.findall(r'class="ch-val"[^>]*>([^<]*)<', svg)
    assert vals == ["150", "112.0"], vals
