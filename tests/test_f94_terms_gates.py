"""V93 용어 대장 대조 · V94 문체 금지 — 원고와 웹북·표지·추가 출력 글 (v1.12-e3, F94·PD-03·PD-06, 요구 R5).

F94 기대: 「게이트가 원고·웹북·덱·표지 글을 대장과 대조」. 덱 글은 이 판에서 `extra.terms.extra_texts`
(텍스트로 내보낸 덱 글)로 대조한다 — 덱 출력 모델 직접 읽기는 h4(닫힌 카드의 후속).
"""
import json
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import default_config, load_config
from techdoc_core.qc.engine import format_report, run_qc, run_selftests
from techdoc_core.qc.registry import REGISTRY, sample_model
from techdoc_core.terms import load_style, read_style_file

STYLE = core_bundle_dir() / "style.yaml"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _card_file(root: Path, cid: str, body: str, title: str = "본문") -> None:
    _write(root / "output" / "cards" / f"{cid}_card.json",
           json.dumps({"sections": {"s1": {"title": title, "body": body}}}, ensure_ascii=False))


TERMS = ("schema: techdoc-terms/1\nterms:\n"
         "  - {term: 절, meaning: 장 아래 번호 단위, rejected: [섹션]}\n"
         "  - {term: 승인, meaning: 사람이 확정함, rejected: [{word: 결정, only_in_sense: 사람 확정}]}\n"
         "  - {term: E1, meaning: 무작위 대조 시험 근거, kind: code}\n"
         "units:\n  - {canonical: °C, variants: [도씨, ℃]}\n")


def _project(tmp_path: Path, extra: str = "", terms: str | None = TERMS) -> Path:
    _write(tmp_path / "techdoc.project.yaml",
           "schema: techdoc-project/1\n" + ("terms: terms.yaml\n" if terms else "") + extra)
    if terms:
        _write(tmp_path / "terms.yaml", terms)
    return tmp_path


def _webbook(root: Path, pages: dict[str, str]) -> Path:
    wb = root / "output" / "webbook"
    for name, main in pages.items():
        _write(wb / name, f"<html><head><title>{name}</title></head><body>"
                          f"<nav>섹션 사이드바</nav><main class=\"article\">{main}</main></body></html>")
    return wb


def _run(root: Path, gid: str) -> dict:
    cfg = load_config(root)
    model = build_model(root, cfg)
    specs = {gid: load_gate_specs([("core", core_bundle_dir())])[gid]}
    rep = run_qc(model, specs, {gid: REGISTRY[gid]}, cfg)
    return rep["results"][0]


def _locs(row: dict) -> list[str]:
    return [it["loc"] for it in row["items"]]


# ── V93 용어 대장 대조 ──

def test_f94_rejected_synonym_in_manuscript(tmp_path):
    """F94: 원고에 버린 말 → V93 경고, loc에 층(원고) 표시, 지적 글에 핵심어."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "이 섹션에서는 측정을 다룬다.\n\n```\n섹션 = 코드 안은 보지 않음\n```\n")
    row = _run(root, "V93")
    assert row["level"] == "경고"
    assert row["verdict"] == "fail" and row["count"] == 1, row["items"]
    it = row["items"][0]
    assert it["loc"].startswith("1.1|s1:1") and "원고" in it["loc"]
    assert "섹션" in it["msg"] and "절" in it["msg"]


def test_f94_rejected_synonym_in_webbook_only(tmp_path):
    """F94: 원고엔 없고 출력물에만(표지 글·localize 치환 결과) — 웹북 층으로 잡는다. 사이드바는 보지 않는다."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "이 절에서는 측정을 다룬다.")
    _webbook(root, {
        "index.html": "<h1>측정 안내</h1><p class=\"tagline\">섹션마다 한 가지 측정</p>",
        "p/1-1.html": "<h2>1.1 측정</h2><p>이 절에서는 측정을 다룬다.</p><p>다음 섹션으로 간다.</p>",
    })
    row = _run(root, "V93")
    locs = _locs(row)
    assert row["count"] == 2, row["items"]
    assert all(loc.startswith("웹북:") for loc in locs)
    assert any("index.html" in loc for loc in locs) and any("p/1-1.html" in loc for loc in locs)


def test_f94_same_text_in_manuscript_and_webbook_counted_once(tmp_path):
    """같은 글이 원고와 웹북에 다 있으면 원고 한 번만(F111 — 같은 결함을 두 번 세지 않는다)."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "이 섹션에서는 측정을 다룬다.")
    _webbook(root, {"index.html": "<h1>표지</h1>",
                    "p/1-1.html": "<p>이 <strong>섹션</strong>에서는 측정을 다룬다.</p>"})
    row = _run(root, "V93")
    assert row["count"] == 1 and "원고" in row["items"][0]["loc"]


def test_f94_cover_json_text_checked(tmp_path):
    """F94: 표지 설계(cover.json)의 글 — 렌더 전에도 대조한다."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "이 절에서는 측정을 다룬다.")
    _write(root / "output" / "cover.json",
           json.dumps({"title": "측정 안내", "tagline": "섹션마다 한 가지 측정"}, ensure_ascii=False))
    row = _run(root, "V93")
    assert row["count"] == 1, row["items"]
    assert row["items"][0]["loc"].startswith("표지:cover.json")


def test_f94_only_in_sense_is_record_only(tmp_path):
    """PD-06: only_in_sense 항목은 「기록만」 확인 목록 — 경고 건수에 들지 않는다."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "위원회가 결정을 내렸다.")
    cfg = load_config(root)
    specs = {"V93": load_gate_specs([("core", core_bundle_dir())])["V93"]}
    rep = run_qc(build_model(root, cfg), specs, {"V93": REGISTRY["V93"]}, cfg)
    row = rep["results"][0]
    assert row["count"] == 0 and row["verdict"] == "pass"
    assert len(row["records"]) == 1 and "결정" in row["records"][0]["msg"]
    assert "사람 확정" in row["records"][0]["msg"]
    assert rep["summary"]["warning_total"] == 0
    # 확인 목록 항목은 「기록만 수준 게이트의 fail 건수」(record_total)와 따로 센다 — e3 리뷰
    assert rep["summary"]["record_items"] == 1 and rep["summary"]["record_total"] == 0
    assert "기록만" in format_report(rep)


def test_f94_extra_texts_checked(tmp_path):
    """F94 덱 글: 텍스트로 내보낸 덱 글을 extra.terms.extra_texts 글롭으로 대조(추가 층)."""
    root = _project(tmp_path, "extra:\n  terms:\n    extra_texts: [deck/*.txt]\n")
    _card_file(root, "1.1", "이 절에서는 측정을 다룬다.")
    _write(root / "deck" / "slides.txt", "1쪽 측정 개요\n이 섹션의 요점\n")
    _write(root / "deck" / "notes.md", "섹션 — md는 글롭 밖\n")
    row = _run(root, "V93")
    assert _locs(row) == ["추가:deck/slides.txt:2"], row["items"]


def test_f94_code_term_other_meaning_and_units(tmp_path):
    """V93: kind code는 대장 뜻과 다른 정의(V90 원리), 단위는 정본 꼴 대조."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "| E1 | 비용 항목 |\n|---|---|\n\n- E1: 무작위 대조\n\n기온은 25도씨였다.")
    row = _run(root, "V93")
    msgs = [it["msg"] for it in row["items"]]
    assert row["count"] == 2, msgs
    assert any("E1" in m and "비용 항목" in m for m in msgs)
    assert any("도씨" in m and "°C" in m for m in msgs)


def test_terms_absent_is_no_target(tmp_path):
    """F94: 대장이 없으면 V93 대상 없음(실패 아님), 문서 종류가 expects로 요구하면 실패."""
    root = _project(tmp_path, terms=None)
    _card_file(root, "1.1", "이 섹션에서는 측정을 다룬다.")
    assert _run(root, "V93")["verdict"] == "no-target"
    cfg = load_config(root)
    cfg.expects = {"V93": ">=1"}
    specs = {"V93": load_gate_specs([("core", core_bundle_dir())])["V93"]}
    rep = run_qc(build_model(root, cfg), specs, {"V93": REGISTRY["V93"]}, cfg)
    assert rep["results"][0]["verdict"] == "fail"


def test_f94_v90_leaves_ledger_code_terms_to_v93(tmp_path):
    """F111: 대장의 code 핵심어는 V93이 센다 — V90이 같은 토큰을 다시 세지 않는다."""
    root = _project(tmp_path)
    _card_file(root, "8.3", "| E1 | 무작위 대조 |")
    _card_file(root, "19.1", "| E1 | 비용 항목 |")
    assert _run(root, "V90")["count"] == 0
    assert _run(root, "V93")["count"] == 1


# ── V94 문체 금지 목록 ──

def test_v94_style_rule_hit(tmp_path):
    """V94: style.yaml 대조 — 지적 글에 규칙 id·묶음 이름·replace_hint. 원고·웹북 모두 같은 판정."""
    root = _project(tmp_path, terms=None)
    _card_file(root, "1.1", "설계에 있어서 중요한 점은 안전이다.")
    _webbook(root, {"index.html": "<h1>표지</h1>",
                    "p/a.html": "<p>설계에 있어서 중요한 점은 안전이다.</p>"
                                "<p>결과가 정리되어진다.</p>"})
    row = _run(root, "V94")
    assert row["level"] == "경고" and row["count"] == 2, row["items"]
    first, second = row["items"]
    assert "원고" in first["loc"] and "TR-01" in first["msg"] and "translationese" in first["msg"]
    assert "~에서" in first["msg"]  # replace_hint
    assert second["loc"].startswith("웹북:p/a.html") and "TR-05" in second["msg"]


def test_r5_translationese_patterns():
    """R5 ⓐ: 번역투 꼴마다 위반 1·통과 1 — 「집을 가지다」 소유 뜻은 통과."""
    cases = {
        "TR-01": ("자동화에 있어서 핵심은 신뢰다.", "그는 집에 있어서 전화를 받았다."),
        "TR-02": ("측정함에 있어 오차를 줄인다.", "측정할 때 오차를 줄인다."),
        "TR-03": ("자료를 모으는 데 있어서 시간이 든다.", "자료를 모으는 데 시간이 든다."),
        "TR-04": ("이 방법은 세 가지 장점을 가지고 있다.", "그는 집을 가지고 있다."),
        "TR-05": ("결과가 정리되어진다.", "결과가 정리된다."),
        "TR-06": ("이 방법은 연구진에 의해 개발되었다.", "연구진이 이 방법을 개발했다."),
        "TR-07": ("두 값을 비교하는 것이 가능하다.", "두 값을 비교할 수 있다."),
        "TR-08": ("이 작업은 많은 시간을 필요로 한다.", "이 작업에는 시간이 필요하다."),
        "TR-09": ("이는 실패에 다름 아니다.", "이 둘은 다르지 않다."),
        "TR-10": ("오차는 측정 방식으로부터 기인한다.", "오차는 측정 방식에서 비롯된다."),
        "TR-11": ("설문을 통해 자료를 모으고 분석을 통해 결과를 얻었다.", "설문으로 자료를 모았다."),
    }
    for rid, (bad, good) in cases.items():
        hit = REGISTRY["V94"](sample_model(cards={"1.1": {"sections": {"s": {"body": bad}}}}))
        ok = REGISTRY["V94"](sample_model(cards={"1.1": {"sections": {"s": {"body": good}}}}))
        assert [f for f in hit.findings if rid in f.msg], (rid, bad)
        assert not ok.findings, (rid, good, ok.findings)


def test_r5_tr01_adnominal_subject_misses_fixed():
    """R5 TR-01(e1 리뷰 이월): 「~하는 과정에 있어서」「~가 가진 한계에 있어서」를 잡고,
    서술어 「있다」 문장(출장 중에 있어·모두 서울에 있어서)은 놓아 준다."""
    rule = {r.id: r for r in read_style_file(STYLE, "core")}["TR-01"]
    assert rule.find("이 방법을 적용하는 과정에 있어서 비용이 든다.")
    assert rule.find("이 방법이 가진 한계에 있어서 가장 큰 것은 비용이다.")
    assert not rule.find("연구진은 현재 해외 출장 중에 있어 답을 못 했다.")
    assert not rule.find("두 기관 모두 서울에 있어서 만나기 쉽다.")


def test_r5_noun_chain_flagged():
    """R5 ⓑ: 「시스템의 구조의 변화의 원인」 — 묶음 이름 noun_chain과 replace_hint."""
    out = REGISTRY["V94"](sample_model(cards={"1.1": {"sections": {"s": {
        "body": "시스템의 구조의 변화의 원인을 찾는다."}}}}))
    assert len(out.findings) == 1
    msg = out.findings[0].msg
    assert "NC-01" in msg and "noun_chain" in msg and "동사로 풀어" in msg


def test_r5_style_skips_tables_code_quotes_terms(tmp_path):
    """R5: 표·코드(펜스·인라인·들여쓰기)·인용·대장 핵심어·표제(NC-02)·참고문헌 쪽의 꼴 — 오탐 표본 20문 0건."""
    body = "\n".join([
        "| 설계에 있어서 | 결과가 정리되어진다 |",                       # 1 표
        "|---|---|",
        "| 두 값을 비교하는 것이 가능하다 | 시간을 필요로 한다 |",         # 2 표
        "",
        "```",
        "설계에 있어서 중요한 점",                                      # 3 펜스
        "결과가 정리되어진다.",                                         # 4 펜스
        "```",
        "",
        "~~~text",
        "이 작업은 많은 시간을 필요로 한다.",                            # 5 물결 펜스
        "~~~",
        "",
        "본문은 `설계에 있어서`라는 꼴을 예로 든다.",                     # 6 인라인 코드
        "명령 `측정함에 있어`를 보라.",                                  # 7 인라인 코드
        "",
        "    결과가 정리되어진다.",                                      # 8 들여쓰기 코드
        "    두 값을 비교하는 것이 가능하다.",                            # 9 들여쓰기 코드
        "",
        "> 설계에 있어서 중요한 점은 안전이다.",                          # 10 인용
        "> 이는 실패에 다름 아니다.",                                    # 11 인용
        "",
        "## 공공 데이터 품질 관리 체계 구축 방안",                         # 12 표제(NC-02)
        "",
        "**그림 1-1.** 공공 데이터 품질 관리 체계 구축 흐름",              # 13 캡션(NC-02)
        "",
        "시스템의 구조의 변화의 원인 분석기는 도구 이름이다.",             # 14 대장 핵심어
        "",
        "$$x_{설계에 있어서}$$",                                          # 15 수식
        "",
        "인용 [REF-001]은 `오차는 측정 방식으로부터 기인한다` 원문이다.",  # 16 인라인 코드
        "",
        "| 연구진에 의해 개발되었다 |",                                    # 17 표
        "",
        "```mermaid",
        "flowchart LR",
        "A[설문을 통해 모으고 분석을 통해 얻음] --> B",                    # 18 도표
        "```",
    ])
    root = _project(tmp_path, terms=("schema: techdoc-terms/1\nterms:\n"
                                     "  - {term: 시스템의 구조의 변화의 원인 분석기, meaning: 도구}\n"))
    _card_file(root, "1.1", body)
    _webbook(root, {"index.html": "<h1>표지</h1>",
                    "references.html": "<p>설계에 있어서의 원칙 (2020).</p>",      # 19 참고문헌 쪽
                    "p/a.html": "<pre><code>결과가 정리되어진다.</code></pre>"     # 20 코드
                                "<blockquote><p>이는 실패에 다름 아니다.</p></blockquote>"
                                "<table><tr><td>시간을 필요로 한다</td></tr></table>"})
    row = _run(root, "V94")
    assert row["count"] == 0, row["items"]
    assert row["targets_read"] > 0


def test_f94_v94_loanword_left_to_v93_when_ledger_rejects(tmp_path):
    """F111: 대장이 버린 말로 적은 낱말(데이타)은 V93만 센다 — V94 LW-01과 두 번 세지 않는다."""
    root = _project(tmp_path, terms=("schema: techdoc-terms/1\nterms:\n"
                                     "  - {term: 데이터, meaning: 자료, rejected: [데이타]}\n"))
    _card_file(root, "1.1", "데이타를 모은다.")
    assert _run(root, "V93")["count"] == 1
    assert _run(root, "V94")["count"] == 0


def test_f94_v94_project_style_layer_and_narration(tmp_path):
    """V94는 load_style 층을 따른다 — 프로젝트 style.yaml 규칙 추가, 개조식이면 NC-04 끔."""
    root = _project(tmp_path, "style: my_style.yaml\nnarration: 개조식\n", terms=None)
    _write(root / "my_style.yaml",
           "schema: techdoc-style/1\nrules:\n"
           "  - {id: PRJ-01, group: project, name: 금지어, pattern: 끝판왕, replace_hint: 「최고」로}\n")
    _card_file(root, "1.1", "이 장치는 끝판왕이다.\n\n측정 방법을 정리함.")
    row = _run(root, "V94")
    assert [("PRJ-01" in it["msg"]) for it in row["items"]] == [True], row["items"]


def test_v93_v94_selftests_and_specs():
    """게이트 표본 자기검사·명세(본체·경고·입력)·게이트 수 103(p2 V101~V103 포함)."""
    assert not run_selftests({g: REGISTRY[g] for g in ("V93", "V94")})
    specs = load_gate_specs([("core", core_bundle_dir())])
    for gid in ("V93", "V94"):
        s = specs[gid]
        assert s.layer == "본체" and s.level == "경고"
        assert {"cards", "tree", "output"} <= set(s.inputs)
    assert len(specs) == 113  # v1.14 T5: PLG-edit · v1.12-p2: V101~V103 · p7: V104 · h4: V96~V98 · v1.13 k11: PLG-brief · k9: V107·V108 · T4: V109·V110
    assert load_style(default_config(Path(".")))  # 본체 문체 목록은 늘 있다


# ── e3 리뷰 1차 ──

_RAIL = ('<div class="toc-rail"><div class="toc-sticky"><div class="toc-head">이 페이지</div>'
         '<a href="#1">설계에 있어서 원칙</a><div class="toc-actions"><button>인쇄</button></div>'
         '</div></div>')
_CITES = ('<details class="cite-list"><summary>이 절에서 인용한 문헌 (1건)</summary>'
          '<ol class="cite-list-items"><li><a class="cite-entry" href="r.html#REF-1">Kim (2020). '
          '결과가 정리되어진다는 보고</a></li></ol></details>')


def test_f94_webbook_skips_toc_rail_cite_lists_and_reference_pages(tmp_path):
    """e3 리뷰 1: 웹북 층은 남의 글(절 끝 인용 목록·참고문헌 목록·참고문헌 쪽)·쪽 안 목차·탐색 줄을 보지 않는다."""
    root = _project(tmp_path, terms=None)
    _card_file(root, "1.1", "측정 방법을 다룬다.")
    _webbook(root, {
        "index.html": "<h1>표지</h1>",
        "p/a.html": ('<div class="breadcrumb"><a>표지</a><span>설계에 있어서 장</span></div>'
                     "<p>측정 방법을 다룬다.</p>" + _CITES +
                     '<nav class="pager"><a>이 작업은 많은 시간을 필요로 한다</a></nav>'
                     '<footer class="page-foot">두 값을 비교하는 것이 가능하다</footer>' + _RAIL),
        "참고문헌/index.html": '<h1>참고문헌</h1><ol class="ref-list"><li>Lee (2021). 설계에 있어서의 원칙.</li></ol>',
        "r.html": '<ul class="references"><li class="ref-entry">Park (2019). 결과가 정리되어진다.</li></ul>',
    })
    row = _run(root, "V94")
    assert row["count"] == 0 and not row.get("records"), row


def test_f94_v93_webbook_table_cells_checked(tmp_path):
    """e3 리뷰 3: V93은 렌더된 표에만 생긴 버린 말도 본다(V94만 표를 건너뜀)."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "이 절에서는 측정을 다룬다.")
    _webbook(root, {"index.html": "<h1>표지</h1>",
                    "p/a.html": "<table><tr><th>구분</th></tr><tr><td>섹션 번호</td></tr></table>"})
    row = _run(root, "V93")
    assert row["count"] == 1 and row["items"][0]["loc"].startswith("웹북:p/a.html")


def test_f94_v93_dedup_ignores_citation_rendering(tmp_path):
    """e3 리뷰 3: 원고 [REF-001]이 웹북에서 저자·연도로 렌더돼도 같은 결함은 한 번."""
    root = _project(tmp_path)
    _card_file(root, "1.1", "이 섹션은 [REF-001] 중요하다.\n\n다음 섹션 [REF-002]에서 본다.")
    _webbook(root, {"index.html": "<h1>표지</h1>",
                    "p/a.html": '<p>이 섹션은 <a class="ref cite" href="r.html#ref-1">(Kim, 2020)</a> 중요하다.</p>'
                                "<p>다음 섹션 (Lee &amp; Park, 2021)에서 본다.</p>"})
    row = _run(root, "V93")
    assert row["count"] == 2 and all("원고" in loc for loc in _locs(row)), row["items"]


def test_f94_cover_spec_errors_reported(tmp_path):
    """e3 리뷰 3: 표지 설계 파일이 깨졌거나 지정 경로에 없으면 load_errors 경고(조용히 건너뛰지 않음)."""
    root = _project(tmp_path, "extra:\n  terms:\n    cover: nowhere/cover.json\n")
    _card_file(root, "1.1", "측정을 다룬다.")
    model = build_model(root, load_config(root))
    assert any("nowhere/cover.json" in e.replace("\\", "/") for e in model.load_errors)
    root2 = _project(tmp_path / "b")
    _card_file(root2, "1.1", "측정을 다룬다.")
    _write(root2 / "output" / "cover.json", "{깨진")
    model2 = build_model(root2, load_config(root2))
    assert any("cover.json" in e for e in model2.load_errors)


def test_r5_nc02_core_pilot_kind_raises_to_warning(tmp_path):
    """e3 리뷰 2·3: NC-02는 어디서나 시범(확인 목록·합계 밖) — 보류 표본 정밀도 67%(컨트롤러 판정)라
    tech_report·methodology도 올리지 않는다. 올리는 장치(extra.style.levels)는 남긴다(정밀도 85% 이상일 때)."""
    rule = {r.id: r for r in read_style_file(STYLE, "core")}["NC-02"]
    assert rule.level == "시범"
    body = "공공 데이터 품질 관리 체계 구축 방안을 제시한다."
    model = sample_model(cards={"1.1": {"sections": {"s": {"body": body}}}})
    specs = {"V94": load_gate_specs([("core", core_bundle_dir())])["V94"]}
    rep = run_qc(model, specs, {"V94": REGISTRY["V94"]}, default_config(tmp_path))
    row = rep["results"][0]
    assert row["count"] == 0 and row["records"][0]["level"] == "시범"
    assert rep["summary"]["pilot_items"] == 1 and rep["summary"]["warning_total"] == 0
    for kind in ("tech_report", "methodology"):
        root = _project(tmp_path / kind, f"kind: {kind}\n", terms=None)
        _card_file(root, "1.1", body)
        row = _run(root, "V94")
        assert row["count"] == 0 and row["records"][0]["level"] == "시범", kind
    # 장치는 남는다 — 프로젝트가 명시하면 경고로
    root = _project(tmp_path / "raise", "extra:\n  style:\n    levels: {NC-02: 경고}\n", terms=None)
    _card_file(root, "1.1", body)
    assert _run(root, "V94")["count"] == 1


def test_r5_nc02_cheap_breakers_round2():
    """e3 리뷰 3: 보류 표본의 싼 오탐 꼴 — 부사 「오히려」, 수사 「여덟」, 「-워」 어미."""
    rule = {r.id: r for r in read_style_file(STYLE, "core")}["NC-02"]
    for s in ("남는 것은 오히려 작업 가능 시간 확대 같은 편익이다.",
              "사업 층위 확장 필드 여덟 개를 둔다.",
              "값을 직접 재기 어려워 물순환 모델 잔차로 추정한다."):
        assert not rule.find(s), (s, rule.find(s))


def test_f94_webbook_admonition_title_and_caption_paragraphs_skipped(tmp_path):
    """e3 리뷰 3-1: 웹북 상자 제목(p.admonition-title)은 표제, 「**표 N.** …」 문단은 캡션 — NC-02는 원고처럼 건너뜀."""
    root = _project(tmp_path, "extra:\n  style:\n    levels: {NC-02: 경고}\n", terms=None)
    _card_file(root, "1.1", "측정 방법을 다룬다.")
    _webbook(root, {"index.html": "<h1>표지</h1>",
                    "p/a.html": '<div class="admonition note"><p class="admonition-title">'
                                "공공 데이터 품질 관리 체계 구축 방안</p><p>측정 방법을 다룬다.</p></div>"
                                "<p><strong>표 3-1.</strong> 공공 데이터 품질 관리 체계 구축 방안</p>"
                                "<p><strong>그림 2.</strong> 공공 자료 품질 관리 체계 구축 흐름</p>"})
    row = _run(root, "V94")
    assert row["count"] == 0 and not row.get("records"), row


def _nonbody_project(tmp_path, page_html: str):
    root = _project(tmp_path, terms=None)
    _card_file(root, "1.1", "측정 방법을 다룬다.")
    _webbook(root, {"index.html": "<h1>표지</h1>", "p/a.html": page_html})
    return root


def test_f94_nonbody_malformed_html_keeps_body_text(tmp_path):
    """e3 리뷰 3-2(내용 보존): 깨진 HTML에서 본문 밖 블록 걷기가 쪽 끝까지 글을 지우지 않는다."""
    tail = "<p>결과가 정리되어진다.</p>"   # 본문 글 — V94 TR-05 1건이어야 함
    cases = {
        "unclosed": '<div class="pager"><a>앞</a>' + tail,
        "self_closing": '<div class="toc-rail"/>' + tail,
        "comment": "<!-- <div class=\"toc-rail\"> -->" + tail,
        "class_boundary": '<div class="references-intro">' + tail + "</div>",
        "data_class": '<div data-class="pager">' + tail + "</div>",
    }
    for name, html in cases.items():
        root = _nonbody_project(tmp_path / name, html)
        row = _run(root, "V94")
        assert row["count"] == 1 and "TR-05" in row["items"][0]["msg"], (name, row["items"])
    # 짝 없는 본문 밖 블록은 여는 태그만 빼고 실행 경고
    model = build_model(tmp_path / "unclosed", load_config(tmp_path / "unclosed"))
    assert any("p/a.html" in e and "닫는 태그" in e for e in model.load_errors), model.load_errors


def test_f94_author_year_mask_only_real_citations(tmp_path):
    """e3 리뷰 3-3: 저자-연도 꼴만 가린다 — 「(데이타 수집 단계, 2020)」「(2부 A4, 2021)」 안의 버린 말은 V93이 잡는다."""
    root = _project(tmp_path, terms=("schema: techdoc-terms/1\nterms:\n"
                                     "  - {term: 데이터, meaning: 자료, rejected: [데이타, 섹션]}\n"))
    _card_file(root, "1.1", "\n\n".join([
        "자료를 모은다 (데이타 수집 단계, 2020).",
        "부록을 본다 (2부 섹션 A4, 2021).",
        "선행 연구가 있다 (Kim et al., 2020; 김철수 외, 2021).",
        "선행 연구가 있다 (Lee & Park, 2019a).",
    ]))
    locs = _locs(_run(root, "V93"))
    assert len(locs) == 2 and locs[0].startswith("1.1|s1:1") and locs[1].startswith("1.1|s1:3"), locs
    from techdoc_core.qc.gates.terms import _AUTHOR_YEAR
    for cite in ("(Kim et al., 2020; 김철수 외, 2021)", "(Lee & Park, 2019a)", "(FAO, 2020)",
                 "(농촌진흥청, 2021)", "(Smith, n.d.)"):
        assert _AUTHOR_YEAR.fullmatch(cite), cite
    for plain in ("(데이타 수집 단계, 2020)", "(2부 A4, 2021)", "(표 3, 2020)"):
        assert not _AUTHOR_YEAR.search(plain), plain


def test_r5_nc02_part_of_speech_false_positives_gone():
    """e3 리뷰 2: 리뷰어 표본의 품사 오탐 6꼴(모두·아니라·숫자 뒤 년대·후반/이래·증폭시켜·다룬·아래) — 지적 0,
    진짜 명사 나열은 그대로."""
    rule = {r.id: r for r in read_style_file(STYLE, "core")}["NC-02"]
    fps = ["표본 모두 판단 근거 종류를 적는다.",
           "지역별이 아니라 한국 품목별 분광 보정식을 쓴다.",
           "1990년대 후반 이래 위성 기반 관측이 늘었다.",
           "신호를 증폭시켜 격자 단위 기상 데이터 생산에 쓴다.",
           "앞 절에서 다룬 이질 무인기 작업 분배 문제를 본다.",
           "구조 안정성 가정 아래 파종 시기를 정한다."]
    for s in fps:
        assert not rule.find(s), (s, rule.find(s))
    assert rule.find("공공 데이터 품질 관리 체계 구축 방안을 제시한다.")


def test_r5_nc02_masks_bold_and_reference_titles():
    """e3 리뷰 2③: 고유 이름 후보 — 굵게 쓴 말·참고문헌 제목은 가리고 명사 나열을 본다."""
    def run(body, refs=None):
        m = sample_model(cards={"1.1": {"sections": {"s": {"body": body}}}}, references=refs,
                         extra={"style": {"levels": {"NC-02": "경고"}}})
        return [f for f in REGISTRY["V94"](m).findings if "NC-02" in f.msg]

    assert run("공공 데이터 품질 관리 체계 구축 방안을 제시한다.")
    assert not run("**공공 데이터 품질 관리 체계 구축 방안**을 제시한다.")
    assert not run("공공 데이터 품질 관리 체계 구축 방안을 제시한다.",
                   refs=[{"ref_id": "REF-001", "title": "공공 데이터 품질 관리 체계 구축 방안"}])


def test_r5_tr04_spaced_gajyeo_oda_is_verb():
    """e3 리뷰 3: 「효과를 가져 온다」(띄어 쓴 가져오다)는 소유 동사가 아니다."""
    rule = {r.id: r for r in read_style_file(STYLE, "core")}["TR-04"]
    assert not rule.find("새 제도는 큰 효과를 가져 온다.")
    assert not rule.find("새 제도는 큰 효과를 가져 왔다.")
    assert rule.find("이 방법은 큰 장점을 가져 비용이 준다.")


def test_tokens_deck_note_follows_e23():
    """e3 리뷰 3: 토큰 정본의 덱 안내가 E23-1(덱 흡수, v1.12-h)을 따른다."""
    text = (core_bundle_dir() / "tokens.yaml").read_text(encoding="utf-8")
    assert "message-deck 몫" not in text and "E23-1" in text
