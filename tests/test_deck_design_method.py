"""덱 디자인 방법 — 출처 있는 원칙·역할 패턴·의미색·쓰임새 4종 본보기 (v1.12-h1d, 결정 E25·요구 R4).

- `bundles/core/deck/principles.yaml`: 원칙 10~20개, 항목마다 출처 요약(출처 없는 원칙은 넣지 않는다).
- `bundles/core/deck/roles.yaml`: 장의 역할마다 시선 순서(≥2)·강조 자리 하나·글 밀도 안내·장 유형(T1~T11·구조 장) 연결,
  기획서 「색의 뜻」 이름(제안·기존·위험·참고·중립) → `deck.meaning.*` 지도.
- `bundles/core/tokens_deck.yaml`의 `deck.meaning.*`: 테마 의미색 **참조**(hex를 되풀이하지 않음).
- `bundles/core/dicts/deck_plan_words.json`: 화면에 나오면 안 되는 기획 낱말 사전(「기획은 무대 뒤에」 — h4 V98이 읽는다).
- `tests/fixtures/deck_exemplars/<쓰임새>/`: 기획서 다섯 칸 → 콘티 → 설계 YAML. 빌드·사용자 승인은 h3·h7 뒤 —
  여기서는 설계 수준만 본다. 승인 전에는 본보기(samples)로 쓰지 않는다.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest
import yaml

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.deck.spec import SLIDE_TYPES, load_deck_config, load_specs
from techdoc_core.design.tokens import load_tokens, themes_dir
from techdoc_core.plan import PlanParseWarning, parse_plan_md
from techdoc_core.qc.dicts import load_dict
from techdoc_core.qc.registry import ADVISORY_KIND, REGISTRY, sample_model

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CORE = PLUGIN / "bundles" / "core"
DECK = CORE / "deck"
EXEMPLARS = PLUGIN / "tests" / "fixtures" / "deck_exemplars"
USAGES = ("briefing", "lecture", "seminar", "handout")
MEANINGS = {"제안": "proposal", "주의": "caution", "기존": "current", "위험": "risk", "참고": "reference",
            "중립": "neutral"}  # 주의: 검증 F4 V-58
REQUIRED_ROLES = {"물음", "핵심 주장", "근거 수치", "근거 그림", "대비", "과정", "전환", "요약", "요청", "질문 대비"}
BOUNDARY_WORDS = REPO / ".boundary_words.txt"


def _yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _principles() -> list[dict]:
    return _yaml(DECK / "principles.yaml")["principles"]


def _roles() -> dict:
    return _yaml(DECK / "roles.yaml")


def _role_names() -> set[str]:
    out: set[str] = set()
    for r in _roles()["roles"]:
        out.add(r["label"])
        out.update(r.get("aliases") or [])
    return out


# ── 원칙 ──

def test_e25_principles_have_sources():
    raw = _yaml(DECK / "principles.yaml")
    assert raw["schema"] == "techdoc-deck-principles/1"
    items = raw["principles"]
    assert 10 <= len(items) <= 20, len(items)
    ids = [p["id"] for p in items]
    assert len(ids) == len(set(ids))
    for p in items:
        assert re.fullmatch(r"DP-\d{2}", p["id"]), p["id"]
        for key in ("text", "why"):
            assert isinstance(p[key], str) and p[key].strip(), (p["id"], key)
        src = p["source"]
        assert isinstance(src, list) and src and all(isinstance(s, str) and s.strip() for s in src), p["id"]
        basis = p["basis"]  # 리뷰 1차 M3 — 근거 성격은 목록(연구·실무가 함께인 원칙이 있다)
        assert isinstance(basis, list) and basis, p["id"]
        assert set(basis) <= {"연구", "실무", "표준", "결정"}, p["id"]
        assert len(basis) == len(set(basis)), p["id"]
    # 안내만 — 상한 칸이 없다(P0-02)
    flat = (DECK / "principles.yaml").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(max|limit)\s*:", flat, re.M)


def test_e25_principles_note_lists_every_id():
    """비공개 조사 노트에 공개 원칙 id가 모두 출처와 함께 있다(공개 미러에서는 건너뜀)."""
    note = REPO / "docs" / "superpowers" / "notes" / "2026-11-26-deck-design-principles.md"
    if not note.is_file():
        pytest.skip("비공개 조사 노트(공개 미러에는 없음)")
    text = note.read_text(encoding="utf-8")
    for p in _principles():
        row = next((ln for ln in text.splitlines() if ln.startswith(f"| {p['id']} |")), "")
        assert row and re.search(r"S\d+|결정 E\d+", row), p["id"]
        # 리뷰 1차 M3 — 노트의 「근거 성격」 칸과 공개 yaml의 basis가 같다(차례까지)
        note_basis = row.strip().strip("|").split("|")[-1].strip().split("·")
        assert note_basis == p["basis"], (p["id"], note_basis, p["basis"])
    assert text.count("https://") >= 10


# ── 역할 패턴 ──

def test_e25_roles_map_to_slide_types():
    raw = _roles()
    assert raw["schema"] == "techdoc-deck-roles/1"
    labels = [r["label"] for r in raw["roles"]]
    assert set(labels) >= REQUIRED_ROLES, REQUIRED_ROLES - set(labels)
    pids = {p["id"] for p in _principles()}
    seen: set[str] = set()
    for r in raw["roles"]:
        name = r["label"]
        assert re.fullmatch(r"[a-z_]+", r["id"]), name
        assert r["types"] and set(r["types"]) <= set(SLIDE_TYPES), (name, r["types"])
        assert len(r["eye_order"]) >= 2, name
        for key in ("use", "emphasis", "density"):
            assert isinstance(r[key], str) and r[key].strip(), (name, key)
        assert r["principles"] and set(r["principles"]) <= pids, name
        for n in [name, *(r.get("aliases") or [])]:
            assert n not in seen, f"역할 이름 겹침: {n}"
            seen.add(n)
    assert not re.search(r"^\s*(max|limit)\s*:", (DECK / "roles.yaml").read_text(encoding="utf-8"), re.M)
    # 리뷰 1차 I1 — 강조와 색은 따로: 강조는 그 장의 결론 값 한 곳, 색은 그 값의 뜻(색 지도)을 따른다
    rule = raw["emphasis_rule"]
    assert "색 지도" in rule and "굵기" in rule and "위치" in rule
    for r in raw["roles"]:
        assert "의미색 제안)" not in r["emphasis"] or r["id"] == "contrast", r["id"]
    # 원칙이 쓰이지 않고 놀지 않는다 — 역할이나 검토 물음이 원칙을 가리킨다
    used = {p for r in raw["roles"] for p in r["principles"]} | {
        p for q in raw["review_questions"] for p in q["principles"]}
    assert used == pids, pids - used


def test_e25_design_review_five_questions():
    text = (PLUGIN / "prompts" / "design_review.md").read_text(encoding="utf-8")
    assert text.startswith("<!-- techdoc:include principles -->")
    sec = text.split("## 덱 — 다섯 물음", 1)[1].split("\n## ", 1)[0]
    for q in ("3초", "시선 순서", "한 뜻", "기획", "다음 물음"):
        assert q in sec, q
    assert "roles.yaml" in sec and "principles.yaml" in sec and "반대" in sec
    qs = _roles()["review_questions"]
    assert len(qs) == 5 and all(q["text"] in sec for q in qs)


# ── 의미색 ──

def test_e25_meaning_tokens_reference_theme(tmp_path):
    rows = {r["name"]: r for r in _yaml(CORE / "tokens_deck.yaml")["tokens"]
            if r["name"].startswith("deck.meaning.")}
    # 뜻마다 선·글 색과 옅은 면 한 쌍(검증 F4 V-58)
    assert set(rows) == {f"deck.meaning.{v}{s}" for v in MEANINGS.values() for s in ("", "_soft")}
    ref = re.compile(r"^\{((?:deck\.color|color\.theme)\.[\w-]+)\}$")
    targets = {}
    for name, r in rows.items():
        m = ref.match(str(r["value"]))
        assert m, f"{name}: 테마 의미색 참조가 아님 ({r['value']!r})"
        targets[name] = m.group(1)
    assert _roles()["meanings"] == MEANINGS
    themes = sorted(p.stem for p in (themes_dir() / "deck").glob("*.yaml"))
    assert len(themes) == 4
    for t in themes:
        tok = load_tokens(theme=t, media="deck")
        for name, target in targets.items():
            assert tok.get(name) == tok.get(target), (t, name)
        # 강조(제안)와 비교 대상(기존·중립)은 다른 색
        assert tok.get("deck.meaning.proposal") not in (tok.get("deck.meaning.current"),
                                                        tok.get("deck.meaning.neutral")), t
    assert not any(n.startswith("deck.meaning.") for n in load_tokens().names())
    # 원본 꼴 테마 파일로 의미색을 덮으면 뜻 이름도 따라간다
    from techdoc_core.deck.spec import load_legacy_theme

    f = tmp_path / "sample-theme.yaml"
    f.write_text('name: 표본\ncolors:\n  green: "123456"\n  red: "654321"\n', encoding="utf-8")
    tok = load_legacy_theme(f)
    assert tok.get("deck.meaning.proposal") == "#123456"
    assert tok.get("deck.meaning.risk") == "#654321"
    assert tok.get("deck.meaning.reference") == load_tokens(media="deck").get("deck.color.info")


# ── 본보기 ──

def _plan(usage: str):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PlanParseWarning)
        return parse_plan_md((EXEMPLARS / usage / "기획서.md").read_bytes().decode("utf-8"))


def _specs(usage: str):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cfg = load_deck_config(EXEMPLARS / usage / "deck.yaml")
        return cfg, load_specs(cfg)


def _storyboard(usage: str) -> list[dict]:
    lines = [ln for ln in (EXEMPLARS / usage / "storyboard.md").read_text(encoding="utf-8").splitlines()
             if ln.startswith("|")]
    head = [c.strip() for c in lines[0].strip().strip("|").split("|")]
    assert re.fullmatch(r"\|[\s|:-]+\|", lines[1].strip())
    return [dict(zip(head, [c.strip() for c in ln.strip().strip("|").split("|")], strict=True))
            for ln in lines[2:]]


@pytest.mark.parametrize("usage", USAGES)
def test_e25_exemplars_plans_pass_gates(usage):
    plan = _plan(usage)
    assert plan.kind == "deck" and plan.deck is not None
    assert plan.deck.how.usage == [usage]
    m = sample_model()
    m.plan = plan
    for gid in ("V101", "V102", "V103"):
        out = REGISTRY[gid](m)
        blocks = [f for f in out.findings if f.kind != ADVISORY_KIND]
        assert blocks == [], (usage, gid, blocks)
    roles = _role_names()
    for s in plan.deck.well.slides:
        assert s.role in roles, (usage, s.role)
        assert len(s.eye_order) >= 2, (usage, s.flow_idx)
    assert {c.token for c in plan.deck.well.deck.color_map} <= set(MEANINGS), usage


@pytest.mark.parametrize("usage", USAGES)
def test_e25_exemplars_specs_follow_storyboard(usage):
    cfg, specs = _specs(usage)
    assert cfg.specs and cfg.theme in ("light", "green", "premium", "slate")
    board = _storyboard(usage)
    assert [r["장"] for r in board] == [s.id for s in specs], usage
    roles = _role_names()
    plan = _plan(usage)
    msgs = {m.id for m in plan.messages}
    for r, s in zip(board, specs, strict=True):
        assert r["유형"] == s.type, (usage, s.id)
        assert r["역할"] in roles, (usage, s.id, r["역할"])
        assert len([x for x in r["시선 순서"].split(",") if x.strip()]) >= 2, (usage, s.id)
        assert r["강조"], (usage, s.id)
        if s.type.startswith("T"):
            assert r["헤드라인"] == s.headline, (usage, s.id)
    # 흐름의 메시지가 모두 슬라이드에 실리고, 기획서에 없는 메시지를 새로 만들지 않는다
    tagged = {s.plan_msg for s in specs if s.plan_msg}
    assert tagged <= msgs and {it.message_id for it in plan.deck.how.flow} <= tagged, usage


_SKIP_KEYS = {"id", "type", "notes", "plan_msg", "hidden", "word_wrap", "mark", "refs",
              "kind", "src", "tone", "fmt", "widths", "ratios", "highlight", "axis"}


def _screen_texts(value, key: str = "") -> list[str]:
    """화면에 그려질 글 — 발표자 노트·식별자·그리기 지시 값은 뺀다."""
    if key in _SKIP_KEYS:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for k, v in value.items() for t in _screen_texts(v, str(k))]
    if isinstance(value, list):
        return [t for v in value for t in _screen_texts(v, key)]
    return []


def _slide_fields(sp) -> list[tuple[str, str]]:
    """(칸 이름, 화면 글) — 칸 이름은 사전 labels.scope가 쓰는 이름(공통 칸·`DIV.name`·`TOC.items`·`body`)."""
    out = [(k, t) for k, v in sp.model_dump(exclude={"body"}).items() for t in _screen_texts(v, k)]
    for k, v in sp.body.items():
        field = f"{sp.type}.{k}" if sp.type in ("COVER", "TOC", "DIV") else "body"
        out += [(field, t) for t in _screen_texts(v, k)]
    return out


def _plan_word_hits(fields: list[tuple[str, str]], d: dict) -> list[str]:
    """h4 V98이 지킬 적용 규칙(사전 `_note`)대로 — exclude를 걷고 phrases·patterns는 모든 칸, labels는 scope 칸에서
    칸 전체가 그 낱말일 때만."""
    hits: list[str] = []
    labels = d["labels"]
    for field, t in fields:
        plain = t.replace("**", "").strip()
        for ex in d["exclude"]:
            plain = plain.replace(ex, " ")
        hits += [w for w in d["phrases"] if w in plain]
        hits += [m.group(0) for p in d["patterns"] for m in re.finditer(p, plain)]
        if field in labels["scope"]:
            hits += [lb for lb in labels["items"] if plain == lb]
    return hits


def test_e25_plan_words_dict_shape():
    d = load_dict("deck_plan_words.json", [])
    assert d["_note"] and "V98" in d["_note"] and "scope" in d["_note"]
    for key in ("phrases", "exclude", "patterns"):
        assert d[key] and all(isinstance(x, str) and x for x in d[key]), key
    for pat in d["patterns"]:
        re.compile(pat)
    assert d["labels"]["items"] and d["labels"]["scope"]
    assert "body" not in d["labels"]["scope"]  # 표 머리·카드 글은 이름표 검사 밖
    # 진짜 노출은 잡는다 — 자기 선언·기획 낱말·메시지 id·이름표만 단 간지
    for field, text in (("headline", "본 발표의 목적은 도입 결정이다"), ("body", "핵심 메시지 M2를 받치는 수치"),
                        ("headline", "이번 발표에서는 세 가지를 본다"), ("body", "비용이 든다 (" + "M2)"),  # 괄호 꼬리표 — 글자 그대로 쓰면 공개 경계 낱말과 겹친다
                        ("DIV.name", "결과"), ("headline", "결론")):
        assert _plan_word_hits([(field, text)], d), (field, text)
    # 거짓 양성은 잡지 않는다(리뷰 1차 I2) — 고유 이름·내용 낱말·평범한 표 머리·용지 이름
    for field, text in (("body", "기획재정부 발표 자료를 인용했다"), ("body", "문자 메시지 알림을 보낸다"),
                        ("body", "시나리오 비교"), ("body", "방법"), ("body", "결과"), ("body", "한계"),
                        ("body", "A4 용지 한 장"), ("headline", "결론이 바뀌지 않는다"),
                        ("body", "M2 칩을 쓴 노트북"), ("body", "용지 크기(A4)"),
                        ("headline", "결과가 달라졌다"), ("TOC.items", "새는 곳 찾기")):
        assert not _plan_word_hits([(field, text)], d), (field, text)


@pytest.mark.parametrize("usage", USAGES)
def test_e25_exemplars_no_plan_words_on_slides(usage):
    d = load_dict("deck_plan_words.json", [])
    cfg, specs = _specs(usage)
    cover = [("cover", t) for t in [*_screen_texts(cfg.cover), cfg.title]]
    for sp in specs:
        hits = _plan_word_hits(_slide_fields(sp), d)
        assert hits == [], (usage, sp.id, hits)
    assert _plan_word_hits(cover, d) == [], usage
    # 기획 의도는 발표자 노트에 둘 수 있다(노트는 검사 밖) — 발표용 본보기는 노트가 있다
    if usage != "handout":
        assert all(sp.notes for sp in specs if sp.type.startswith("T")), usage


# ── 색 지도 대조 (리뷰 1차 I1) ──

# 설계 파일 색 이름 → 그 색이 뜻할 수 있는 기획서 「색의 뜻」 이름(roles.yaml meanings).
# 회색은 기존(지금 방식)과 중립(그 밖) 모두 — 둘 다 회색 계열이다(deck.meaning.current·neutral).
# accent는 뜻 없는 장식색이라 어떤 뜻도 아니다(검증 F4 fix 1 I3 — 뜻 없이 칠한 강조 막대를 「제안」으로 통과시키지 않게)
_TONE_MEANS = {"green": {"제안"}, "accent": set(), "grey": {"기존", "중립"}, "neutral": {"기존", "중립"},
               "red": {"위험"}, "risk": {"위험"}, "blue": {"참고"}, "info": {"참고"},
               "amber": {"주의"}, "caution": {"주의"},  # 주의: 검증 F4 V-58
               **{k: {k} for k in MEANINGS}}  # 한국어 뜻 이름을 색 칸에 그대로 써도 된다


def _plain(s) -> str:
    return str(s).replace("**", "").strip()


def _toned(sp) -> list[tuple[str, str, str]]:
    """(이름표, 색, 값) — 색이 칠해지는 요소: 수치 카드·kpis·도식 단계·층의 색 칸, 차트 highlight(강조색)."""
    out: list[tuple[str, str, str]] = []
    b = sp.body

    def chart(v: dict) -> None:
        if isinstance(v, dict) and "highlight" in v:
            out.append((_plain(v["categories"][v["highlight"]]), v.get("tone") or "accent", ""))
        if isinstance(v, dict) and v.get("kind") == "kpis":
            out.extend((_plain(c[0]), c[3], _plain(c[1])) for c in v.get("items") or [] if len(c) > 3)

    for c in b.get("cards") or []:
        if isinstance(c, list) and len(c) > 3 and c[3]:
            out.append((_plain(c[0]), c[3], _plain(c[1])))
        elif isinstance(c, dict) and c.get("tone"):
            out.append((_plain(c.get("title", "")), c["tone"], ""))
    d = b.get("diagram") or {}
    for st in (d.get("steps") or []) + (d.get("layers") or []):
        if len(st) > 2 and st[2]:
            out.append((_plain(st[0]), st[2], ""))
    for v in [*(b.get("visuals") or []), b.get("side"), b.get("chart")]:
        chart(v)
    return out


def _declared(cell: str) -> dict[str, str]:
    """콘티 「색」 칸 `뜻=이름표; 뜻=이름표` → {이름표: 뜻}. `-`이면 빈 dict."""
    if cell.strip() in ("", "-"):
        return {}
    out: dict[str, str] = {}
    for part in cell.split(";"):
        mean, _, label = part.partition("=")
        out[label.strip()] = mean.strip()
    return out


def _color_problems(specs, colors: dict[str, str], color_map: set[str]) -> list[str]:
    """칠한 색 ↔ 콘티 「색」 칸 ↔ 기획서 색 지도 대조. `colors`는 {장 id: 「색」 칸}."""
    out: list[str] = []
    by_label: dict[str, tuple[str, str]] = {}
    by_value: dict[str, tuple[str, str]] = {}
    for sp in specs:
        decl = _declared(colors.get(sp.id, "-"))
        toned = _toned(sp)
        if set(decl) != {lb for lb, _t, _v in toned}:
            out.append(f"{sp.id}: 콘티 색 칸 {sorted(decl)} ≠ 칠한 요소 {[t[0] for t in toned]}")
            continue
        for label, tone, value in toned:
            mean = decl[label]
            if mean not in color_map:
                out.append(f"{sp.id}: 「{mean}」이 기획서 색 지도에 없음")
            if mean not in _TONE_MEANS.get(tone, set()):
                out.append(f"{sp.id}: {label} 색 {tone}은 「{mean}」의 색이 아님")
            for key, seen in ((label, by_label), (value, by_value)):
                if key:
                    first = seen.setdefault(key, (mean, sp.id))
                    if first[0] != mean:
                        out.append(f"{key}: {first[1]}에서는 「{first[0]}」, {sp.id}에서는 「{mean}」")
    return out


@pytest.mark.parametrize("usage", USAGES)
def test_e25_exemplars_colors_follow_color_map(usage):
    """칠한 색이 기획서 색 지도의 뜻과 맞고(DP-06), 같은 대상·같은 값은 덱 내내 한 뜻이다."""
    color_map = {c.token for c in _plan(usage).deck.well.deck.color_map}
    _cfg, specs = _specs(usage)
    colors = {r["장"]: r["색"] for r in _storyboard(usage)}
    assert _color_problems(specs, colors, color_map) == [], usage


def test_e25_color_check_catches_mismatch():
    """대조가 실제로 잡는다 — 같은 「지금 31%」를 한 장은 기존(회색), 다음 장은 제안색으로 칠하면 실패."""
    from techdoc_core.deck.spec import SlideSpec

    a = SlideSpec(id="x1", type="T3", headline="가", body={"cards": [["지금", "31%", "설명", "grey"]]})
    b = SlideSpec(id="x2", type="T3", headline="나", body={"cards": [["빈 예약", "31%", "설명", "green"]]})
    cmap = {"제안", "기존"}
    assert _color_problems([a], {"x1": "기존=지금"}, cmap) == []
    probs = _color_problems([a, b], {"x1": "기존=지금", "x2": "제안=빈 예약"}, cmap)
    assert any("31%" in p for p in probs), probs  # 같은 값에 뜻이 둘
    assert _color_problems([b], {"x2": "기존=빈 예약"}, cmap)  # 제안색인데 「기존」
    assert _color_problems([a], {"x1": "위험=지금"}, cmap)  # 색 지도에 없는 뜻·색 어긋남
    assert _color_problems([a], {}, cmap)  # 칠했는데 콘티에 뜻이 없음


_EMPH_TONES = {"green", "accent", "red", "risk", "blue", "info", "amber", "caution"}


def _emphasis(value, key: str = "") -> int:
    """강조 자리 수 — 차트 `highlight`·회색이 아닌 색 칸·굵게 `**…**`(색은 뜻을 따르므로 강조색이 제안만은 아니다)."""
    if isinstance(value, dict):
        n = 1 if "highlight" in value else 0
        return n + sum(_emphasis(v, str(k)) for k, v in value.items() if k not in ("notes", "highlight"))
    if isinstance(value, list):
        return sum(_emphasis(v, key) for v in value)
    if isinstance(value, str):
        if key in ("tone",) or value in _EMPH_TONES:
            return int(value in _EMPH_TONES)
        return value.count("**") // 2
    return 0


@pytest.mark.parametrize("usage", USAGES)
def test_e25_exemplars_one_emphasis_per_slide(usage):
    _cfg, specs = _specs(usage)
    counts = {}
    for sp in specs:
        n = _emphasis(sp.body) + sum(_emphasis(getattr(sp, k) or "", k)
                                     for k in ("headline", "takeaway", "crumb", "item", "badge"))
        assert n <= 1, (usage, sp.id, n)
        counts[sp.id] = n
    body = [sp.id for sp in specs if sp.type.startswith("T")]
    assert sum(counts[i] for i in body) >= len(body) // 2, (usage, counts)


# ── 본보기 빌드 (h4 리뷰 1차 — h5·h7이 이 빌드에 기댄다) ──

@pytest.mark.parametrize("usage", USAGES)
def test_e25_exemplars_build_pptx_and_web(usage, tmp_path):
    """본보기 4종이 PPTX와 웹 덱 모두로 빌드된다 — 생성 실패 0, 넘침 예측·그림 없음 경고 0."""
    pytest.importorskip("pptx")
    from scripts.deck_build import load_deck
    from techdoc_core.deck.html_deck import HtmlDeckExporter
    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        config, ir, tokens = load_deck(EXEMPLARS / usage / "deck.yaml")
        try:
            builder = PptxDeckBuilder(tokens, base_dir=config.base_dir, date="2026-11-26")
        except FontMissingError as e:
            pytest.skip(f"덱 글꼴 없음: {e}")
        rep = builder.build(ir, tmp_path / f"{usage}.pptx")
    assert rep.slides == len(ir.slides)
    bad = [w for w in rep.warnings if w["kind"] in ("overflow_pred", "missing_image", "capacity")]
    assert bad == [], bad
    index = HtmlDeckExporter(tokens, base_dir=config.base_dir, date="2026-11-26").export(ir, tmp_path / "web")
    assert index.is_file() and index.read_text(encoding="utf-8").count('<section class="slide') == len(ir.slides)


def test_t9_card_items_must_be_label_number():
    """T9 카드 `items`는 [이름표, 수] 막대 목록(원본 규칙) — 값이 글이면 설계 파일 오류(생성기에서 터지지 않게)."""
    from techdoc_core.deck.spec import DeckSpecError, SlideSpec

    ok = {"cards": [{"title": "가", "items": [["유지율", 72]]}, {"title": "나", "bullets": ["글"]}]}
    SlideSpec(id="a", type="T9", headline="h", body=ok)
    bad = {"cards": [{"title": "가", "items": [["늦게 오면", "방이 비어 있다"]]}, {"title": "나", "bullets": ["글"]}]}
    with pytest.raises((DeckSpecError, ValueError)):
        SlideSpec(id="a", type="T9", headline="h", body=bad)


def test_e25_emphasis_counter_samples():
    assert _emphasis({"chart": {"kind": "column", "highlight": 0}}) == 1
    assert _emphasis({"cards": [["가", "1", "설명", "green"], ["나", "2", "설명", "grey"]]}) == 1
    assert _emphasis({"bullets": ["**하나**와 **둘**"]}) == 2


# ── 공개 경계 ──

def test_e25_no_private_words():
    if not BOUNDARY_WORDS.is_file():
        pytest.skip("공개 경계 낱말 목록 없음(공개 미러) — private 레포에서만 검사")
    from scripts.check_public_boundary import _read_lines, scan

    words = _read_lines(BOUNDARY_WORDS)
    for root in (DECK, EXEMPLARS):
        assert scan(root, words, set()) == [], root
    for f in (CORE / "tokens_deck.yaml", CORE / "dicts" / "deck_plan_words.json",
              PLUGIN / "prompts" / "design_review.md"):
        text = f.read_text(encoding="utf-8")
        assert not [w for w in words if w in text], f.name
