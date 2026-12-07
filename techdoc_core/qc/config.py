"""프로젝트 설정 `techdoc.project.yaml` (v1.11 — 설계 D1·D3.2).

층 선택(kind·domain·series)·번호 꼴·경로·게이트 끄기/면제/수준 덮어쓰기·게이트별 추가 설정을
한 파일에서 받는다. 파일이 없으면 플러그인 출력 관례의 기본값으로 돈다(하위 호환).

**겹침 순서**(v1.11-c, E18): 본체 기본 → 문서 종류 묶음(`kind.yaml`) → 프로젝트 파일. 뒤가 이긴다.
- 표(dict)는 키마다 재귀로 겹친다(`extra`·`gates.level`·`expects`) — 프로젝트가 적은 키만 바뀐다.
- 그 밖(문자열·수·목록 — `gates.off`, `extra.*`의 목록)은 **통째로 교체**한다. 목록을 이어 붙이지
  않는다: 프로젝트가 목록을 적으면 그 목록이 전부다.
- 문서 종류 묶음 위치: 플러그인 `bundles/kinds/<kind>/`(공개 종류), 프로젝트 `kind_dir:`(비공개 종류).
  묶음이 없으면 본체 기본으로 돌고 `warnings`에 한 줄 남긴다.
- 분량 게이트(본체 `measure: size` + 「기록만」, 결정 E35)의 수준 덮기는 무시하고 알린다(`size_record_gates`).

품질 물음(E35)은 `load_quality_questions` — 본체 `quality_questions.yaml` + 문서 종류 확장.
"""
from __future__ import annotations

import copy
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import get_args

import yaml

from techdoc_core.bundles.loader import (
    core_bundle_dir,
    kinds_bundle_dir,
    load_gate_specs,
    read_kind_bundle,
)
from techdoc_core.bundles.schema import GateSpec, Level

CONFIG_NAME = "techdoc.project.yaml"


class ConfigError(ValueError):
    """설정 파일 오류 — qc CLI는 종료 코드 4로 알린다(막음 실패 1과 구별). ValueError 하위라 기존 처리와 호환.

    `file`이 있으면 오류가 난 파일(문서 종류 묶음 등) — 없으면 프로젝트 설정 파일 탓.
    """

    def __init__(self, message: str, file: Path | None = None):
        super().__init__(message)
        self.file = file

SECTION_STYLES = ("arabic", "roman", "letter_middle")
NARRATIONS = ("서술형", "개조식")
# 문서 종류 이름(설계 D7) — 오타를 잡으려는 목록. 플러그인 디자인 종류(design_templates/ 폴더 이름,
# 시험으로 고정) + methodology. 이 밖의 종류는 프로젝트 `kind_dir`(비공개 묶음)를 적으면 모르는 종류로
# 보지 않는다. 묶음이 아직 없는 종류도 이름은 정해져 있다.
KNOWN_KINDS = ("tech_report", "policy_report", "business_plan", "research_report",
               "education_material", "methodology")
_LEVELS = get_args(Level)

# ── extra.* 형식 — 게이트가 읽는 키만(모르는 키는 그대로 둔다) ──
_STR_LIST = "문자열 목록"
_STR = "문자열"
_POS_INT = "1 이상 정수"
_OFF_OR_2 = "0(끔) 또는 2 이상 정수"
_INT_MAP = "{이름: 0 이상 정수} 표"
_DICT = "표(dict)"
_BOOL = "참·거짓"
_POS_NUM = "0보다 큰 수"
EXTRA_SHAPES: dict[str, dict[str, str]] = {
    "citation": {"internal_files": _STR_LIST, "nonprimary_ok": _DICT,
                 "card_ref_list_pattern": _STR, "group_authors_ok": _STR_LIST,
                 "group_author_fields": _STR_LIST},
    "math": {"currency_rule": _STR},
    "code_namespace": {"pattern": _STR, "allow": _STR_LIST},
    "leak": {"file_patterns": _STR_LIST, "allow": _STR_LIST, "card_fields": _STR_LIST,
             "plan_docs": _STR_LIST},
    # size_fail_ratio — CLI check_quality 전용(시리즈 계약): 임계에 이 비율을 곱한 값 미만이면 FAIL. 없으면 FAIL 없음
    "check_quality": {"size_thresholds": _INT_MAP, "card_min_chars": _POS_INT,
                      "size_fail_ratio": _POS_NUM},
    "verify_cards": {"thresholds": _INT_MAP},
    "terms": {"abbr_rule_sentence": _STR, "extra_texts": _STR_LIST, "cover": _STR},
    # 덱(v1.12-h4 — V96·V97·V98): 덱 폴더(기본 <out>/render/deck)·껍데기 설정 deck.yaml·쓰임새(기획서가 없을 때 V98 밀도 안내)
    "deck": {"dir": _STR, "config": _STR, "usage": _STR_LIST},
    # V94 규칙별 수준 덮어쓰기 {규칙 id: 경고|막음|기록만|시범} — 문서 종류가 NC-02를 경고로 올린다(e3 리뷰)
    "style": {"levels": _DICT},
    "repeat": {"allow_heads": _STR_LIST, "block_heads": _STR_LIST, "max_repeats": _POS_INT,
               "frame_heads": _POS_INT, "frame_chapters": _POS_INT,
               "frame_repeats_in_chapter": _OFF_OR_2},
    "prose": {"meta_words": _STR_LIST, "guide_words": _STR_LIST,
              "overview_prefixes": _STR_LIST, "markers": _DICT,
              "selfref_nouns": _STR_LIST, "selfref_verbs": _STR_LIST,
              "selfref_clause_verbs": _STR_LIST},
    "caption": {"skip_table_titles": _STR_LIST, "standard_table_words": _STR_LIST,
                "chart_axis_types": _STR_LIST, "chart_axis_keys": _DICT},
    "structure": {"peer_doc_names": _STR_LIST, "peer_prefix": _STR_LIST, "qs_jargon": _STR_LIST,
                  "intro_exempt_titles": _STR_LIST, "folder_names": _STR_LIST,
                  "appendix_letters": _STR, "conclusion_titles": _STR_LIST,
                  "conclusion_split_groups": _BOOL, "summary_retired_fields": _STR_LIST,
                  "summary_fields": _STR_LIST,
                  "summary_limits": _INT_MAP},
    # 가독성(v1.12-c5, F71⑤) — 무시각 글 덩어리 상한·천 자당 시각 요소 하한(설정할 때만)
    "readability": {"max_text_run": _POS_INT, "min_visual_per_1000": _POS_NUM},
    # 반복 실수 후보(`qc --recurring`, v1.12-f2-3 요구 R1-3) — 서로 다른 문서 수·한 문서의 판·회차 수
    "recurring": {"min_docs": _POS_INT, "min_editions": _POS_INT},
}


@dataclass
class Paths:
    cards: Path
    render_tree: Path
    references: Path
    draft: Path  # md 직접 저작 원고 — 있으면 산문 게이트가 렌더 트리 대신 본다(시리즈 규칙)
    outline: Path  # final_outline.json — 문서 구조 선언(아직 안 쓴 별첨도 실재로, V2)
    image_license: Path  # 이미지 라이선스 대장(V7)
    webbook: Path | None = None  # 웹북 출력 폴더(V91) — None이면 output/webbook → output 순으로 찾음


@dataclass
class ProjectConfig:
    root: Path
    paths: Paths
    kind: str = "tech_report"
    kind_dir: Path | None = None  # 비공개 문서 종류 묶음 — 없으면 플러그인 bundles/kinds/<kind>
    domain: Path | None = None
    series: Path | None = None
    numbering: dict = field(default_factory=lambda: {"section": "arabic", "appendix": "letter"})
    gates_off: list[str] = field(default_factory=list)
    exempt: dict[str, dict] = field(default_factory=dict)  # "<cid>|<sec>" → {gates, why}
    level_overrides: dict[str, str] = field(default_factory=dict)
    expects: dict[str, str] = field(default_factory=dict)  # 게이트 id → ">=1"(문서 종류 묶음)
    extra: dict = field(default_factory=dict)
    design_theme: str | None = None  # `design.theme` — 웹북·인쇄 테마(없으면 light)
    design_tokens: Path | None = None  # `design.tokens` — 프로젝트 층 토큰 파일(v1.12-a2)
    render_markdown_attr_list: bool = False  # `render.markdown.attr_list` — 웹북 md2html opt-in(F68)
    # `render.citation` — 독자 인용 표기: author_year(기본, APA 저자-연도) | ref_number(옛 번호 꼴, F89)
    render_citation: str = "author_year"
    # `render.release_dirs` — 원본·배포본 폴더 이름(원본, 배포본). 기본 한국어(v1.12-d2, F90)
    render_release_dirs: tuple[str, str] = ("원본", "배포본")
    # `render.fields` — 프로젝트 렌더러가 기본 렌더러(`RENDERED_CARD_FIELDS`)보다 더 싣는 카드 칸(F117).
    # 실리지 않는 칸의 V21·V87 지적은 기록만. 하위 칸은 `quick_summary.summary` 꼴
    render_fields: list[str] = field(default_factory=list)
    # `terms:`·`style:` — 프로젝트 층 용어 대장·문체 목록 파일(설계 D6, v1.12-e1). 층 겹침은 techdoc_core.terms
    terms: Path | None = None
    style: Path | None = None
    # `narration` — 서술 형식 서술형(기본)·개조식(CLAUDE.md 「택1」). 개조식이면 명사형 종결 문체 규칙을 끈다
    narration: str = "서술형"
    warnings: list[str] = field(default_factory=list)
    # 설정에 paths가 없을 때 출력 폴더를 찾아본 곳(차례대로) — 「입력 없음」 안내에 싣는다(검증 F3 V-19)
    output_searched: list[Path] = field(default_factory=list)


# 출력 폴더 표지 — 이 가운데 하나라도 있으면 그 폴더를 원고 출력 폴더로 본다(이름 `output`과 상관없이, V-19)
_OUTPUT_SIGNS = ("plan/기획서.md", "writer_state.json", "document_draft.json", "document_final.json",
                 "final_outline.json", "draft_outline.json", "render/tree")


PLUGIN_ROOT = Path(__file__).resolve().parents[2]  # techdoc_core/qc/config.py → 플러그인 루트


def plugin_output_problem(path, *, plugin_root: Path | None = None) -> str | None:
    """사용자 출력·문서 폴더가 플러그인 설치 폴더 아래로 풀리면 그 까닭과 다음 할 일(한 줄), 아니면 None.

    플러그인 폴더는 `/techdoc-update`가 통째로 바꾸므로 그 안의 기획서·원고는 사라질 수 있다(검증 F3 리뷰 I-2 —
    명령이 플러그인 폴더에서 돌 때 상대 경로나 빈 `CLAUDE_PROJECT_DIR`이 이리로 풀린다). 플러그인의 `tests/`
    (동봉 시험 자료)는 예외."""
    root = (plugin_root or PLUGIN_ROOT).resolve()
    p = Path(path).resolve()
    if p != root and root not in p.parents:
        return None
    if p == root / "tests" or (root / "tests") in p.parents:
        return None
    return (f"출력 폴더가 플러그인 설치 폴더 안 — {p} (플러그인 갱신 때 지워질 수 있다). 사용자 프로젝트 폴더의 "
            "절대 경로로 다시 준다(예: --doc \"<프로젝트 폴더>/output\" — 상대 경로·빈 CLAUDE_PROJECT_DIR이 "
            "플러그인 폴더로 풀린 것)")


def _looks_like_output(d: Path) -> bool:
    if any((d / s).exists() for s in _OUTPUT_SIGNS):
        return True
    cards = d / "cards"
    return cards.is_dir() and any(cards.glob("*_card.json"))


def find_output_dir(root: Path) -> tuple[Path, list[Path], list[Path]]:
    """(출력 폴더, 찾아본 곳, 후보가 여럿일 때 그 목록). 차례: `<root>/output` → `<root>` 자신 →
    `<root>` 바로 아래 폴더 가운데 표지가 있는 것 하나. 못 찾거나 여럿이면 `<root>/output`(옛 기본)."""
    root = Path(root)
    default = root / "output"
    tried = [default, root]
    for d in (default, root):
        if d.is_dir() and _looks_like_output(d):
            return d, tried, []
    subs: list[Path] = []
    if root.is_dir():
        for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
            if d == default:
                continue
            tried.append(d)
            if _looks_like_output(d):
                subs.append(d)
    if len(subs) == 1:
        return subs[0], tried, []
    return default, tried, subs


def _default_paths(root: Path, out: Path | None = None) -> Paths:
    out = out if out is not None else root / "output"
    return Paths(cards=out / "cards", render_tree=out / "render" / "tree",
                 references=out / "reference_list.json", draft=out / "draft",
                 outline=out / "final_outline.json",
                 image_license=out / "assets" / "images" / "LICENSE.tsv",
                 webbook=None)  # 지정이 없으면 어댑터가 찾는다(adapters.find_webbook)


def default_config(root: Path) -> ProjectConfig:
    """본체 기본만 — 문서 종류 묶음을 겹치지 않은 설정(겹친 것은 load_config). 출력 폴더는 find_output_dir."""
    out, tried, _ = find_output_dir(Path(root))
    return ProjectConfig(root=Path(root), paths=_default_paths(Path(root), out), output_searched=tried)


def _opt_path(root: Path, value) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return p if p.is_absolute() else (root / p)


def deep_merge(base: dict, over: Mapping) -> dict:
    """표는 키마다 재귀로 겹치고, 그 밖(값·목록)은 over가 통째로 이긴다. base는 바꾸지 않는다."""
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, Mapping) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def kind_dir(cfg: ProjectConfig) -> Path:
    """문서 종류 묶음 디렉토리 — 프로젝트 `kind_dir`가 있으면 그것, 없으면 플러그인 묶음."""
    return cfg.kind_dir if cfg.kind_dir is not None else kinds_bundle_dir() / cfg.kind


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _shape_ok(shape: str, v) -> bool:
    if shape == _STR_LIST:
        return isinstance(v, list) and all(isinstance(x, str) for x in v)
    if shape == _STR:
        return isinstance(v, str)
    if shape == _POS_INT:
        return _is_int(v) and v >= 1
    if shape == _OFF_OR_2:
        return _is_int(v) and (v == 0 or v >= 2)
    if shape == _INT_MAP:
        return isinstance(v, dict) and all(_is_int(x) and x >= 0 for x in v.values())
    if shape == _BOOL:
        return isinstance(v, bool)
    if shape == _POS_NUM:
        return isinstance(v, int | float) and not isinstance(v, bool) and v > 0
    return isinstance(v, dict)


def validate_extra(extra) -> None:
    """게이트가 읽는 `extra.*` 키의 형을 본다 — 틀리면 키 이름을 담은 ValueError.

    예: `repeat.allow_heads: "결론"`(문자열 — 목록이어야 함), `repeat.max_repeats: 0`(1 이상이어야
    함 — 예전에는 조용히 기본 3이 됐다), `check_quality.size_thresholds: {S: "많이"}`.
    """
    if not isinstance(extra, dict):
        raise ConfigError(f"extra는 표(dict)여야 함: {type(extra).__name__}")
    for group, keys in EXTRA_SHAPES.items():
        if group not in extra or extra[group] is None:
            continue
        g = extra[group]
        if not isinstance(g, dict):
            raise ConfigError(f"extra.{group}는 표(dict)여야 함: {g!r}")
        for key, shape in keys.items():
            if key in g and g[key] is not None and not _shape_ok(shape, g[key]):
                raise ConfigError(f"extra.{group}.{key}는 {shape}여야 함: {g[key]!r}")


def _read_kind(cfg: ProjectConfig) -> dict | None:
    """문서 종류 묶음 읽기 — 없으면 None과 경고 한 줄(모르는 kind는 그 경고로 갈음)."""
    directory = kind_dir(cfg)
    bundle = read_kind_bundle(directory) if directory.is_dir() else None
    if bundle is None and (cfg.kind in KNOWN_KINDS or cfg.kind_dir is not None):
        cfg.warnings.append(f"문서 종류 묶음이 없음 — 본체 기본으로 돈다: {cfg.kind} ({directory})")
    return bundle


def _levels(raw, where: str) -> dict[str, str]:
    levels = {str(k): str(v) for k, v in (raw or {}).items()}
    bad = {k: v for k, v in levels.items() if v not in _LEVELS}
    if bad:
        raise ConfigError(f"{where} 값은 {_LEVELS} 중 하나: {bad}")
    return levels


def load_config(root: Path, path: Path | None = None) -> ProjectConfig:
    """설정 읽기 — 본체 기본 → 문서 종류 묶음 → 프로젝트 파일(뒤가 이김, 모듈 설명의 겹침 규칙).

    path가 없으면 root/techdoc.project.yaml, 그것도 없으면 본체 기본 + 문서 종류 묶음.
    """
    root = Path(root)
    cfg_path = Path(path) if path else root / CONFIG_NAME
    data = {}
    if cfg_path.is_file():
        try:
            data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        except (yaml.YAMLError, UnicodeDecodeError) as exc:
            reason = " ".join(str(exc).split())
            raise ConfigError(f"{cfg_path.name}를 읽지 못함: {reason}") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"{cfg_path.name}의 최상위는 표(dict)여야 함: {type(data).__name__}")
    cfg = default_config(root)
    cfg.kind = str(data.get("kind", cfg.kind))
    cfg.kind_dir = _opt_path(root, data.get("kind_dir"))
    cfg.domain = _opt_path(root, data.get("domain"))
    cfg.series = _opt_path(root, data.get("series"))
    cfg.terms = _opt_path(root, data.get("terms"))
    cfg.style = _opt_path(root, data.get("style"))
    cfg.narration = str(data.get("narration") or cfg.narration)
    if cfg.narration not in NARRATIONS:
        raise ConfigError(f"narration은 {'·'.join(NARRATIONS)} 중 하나여야 함: {cfg.narration!r}")
    design = data.get("design") or {}
    if not isinstance(design, dict):
        raise ConfigError(f"design은 표(dict)여야 함: {design!r}")
    cfg.design_theme = str(design["theme"]) if design.get("theme") else None
    cfg.design_tokens = _opt_path(root, design.get("tokens"))

    render = data.get("render") or {}
    md_opts = (render.get("markdown") or {}) if isinstance(render, dict) else None
    if not isinstance(md_opts, dict):
        raise ConfigError(f"render.markdown은 표(dict)여야 함: {render!r}")
    attr = md_opts.get("attr_list", False)
    if not isinstance(attr, bool):
        raise ConfigError(f"render.markdown.attr_list는 참·거짓이어야 함: {attr!r}")
    cfg.render_markdown_attr_list = attr
    citation = render.get("citation", "author_year") if isinstance(render, dict) else "author_year"
    if citation not in ("author_year", "ref_number"):
        raise ConfigError(f"render.citation은 author_year·ref_number 중 하나여야 함: {citation!r}")
    cfg.render_citation = citation
    rel = render.get("release_dirs") if isinstance(render, dict) else None
    if rel is not None:
        if not isinstance(rel, dict) or set(rel) - {"original", "distribution"}:
            raise ConfigError(f"render.release_dirs는 original·distribution 표여야 함: {rel!r}")
        names = (str(rel.get("original") or cfg.render_release_dirs[0]),
                 str(rel.get("distribution") or cfg.render_release_dirs[1]))
        if names[0] == names[1] or any(n in (".", "..") or "/" in n or "\\" in n for n in names):
            raise ConfigError(f"render.release_dirs 폴더 이름이 같거나 경로 꼴임: {names!r}")
        cfg.render_release_dirs = names
    fields = render.get("fields") if isinstance(render, dict) else None
    if fields is not None:
        if not isinstance(fields, list) or not all(isinstance(f, str) and f.strip() for f in fields):
            raise ConfigError(f"render.fields는 카드 칸 이름 목록이어야 함: {fields!r}")
        cfg.render_fields = [f.strip() for f in fields]

    numbering = {**cfg.numbering, **(data.get("numbering") or {})}
    if numbering["section"] not in SECTION_STYLES:
        raise ConfigError(f"numbering.section은 {SECTION_STYLES} 중 하나: {numbering['section']!r}")
    cfg.numbering = numbering

    paths = data.get("paths") or {}
    for key in ("cards", "render_tree", "references", "draft", "outline", "image_license", "webbook"):
        if paths.get(key):
            setattr(cfg.paths, key, _opt_path(root, paths[key]))
    if not paths.get("cards"):
        picked, _, many = find_output_dir(root)
        if not many and picked != root / "output":  # 이름 output이 아닌 곳을 골랐으면 알린다(리뷰 M-2)
            cfg.warnings.append(f"출력 폴더를 자동으로 찾음 — {picked} (다르면 그 폴더를 직접 주거나 "
                                f"{CONFIG_NAME}의 paths:로 정한다)")
        if many:
            cfg.warnings.append("출력 폴더 후보가 여럿 — " + " · ".join(str(d) for d in many)
                                + f" — 하나를 직접 주거나 {CONFIG_NAME}의 paths:로 정한다")
    else:
        cfg.output_searched = []

    if cfg.kind not in KNOWN_KINDS and cfg.kind_dir is None:
        cfg.warnings.append(f"모르는 문서 종류 kind: {cfg.kind} (알려진 것: {', '.join(KNOWN_KINDS)})")
    kind = _read_kind(cfg) or {"level": {}, "off": [], "extra": {}, "expects": {}}

    gates = data.get("gates") or {}
    # YAML 1.1(PyYAML)은 키 `off`를 불리언 False로 읽는다 — 두 꼴 모두 받는다
    has_off = "off" in gates or False in gates
    off = gates.get("off", gates.get(False)) if has_off else kind["off"]
    cfg.gates_off = [str(g) for g in off or []]  # 목록 — 프로젝트가 적으면 통째로 교체
    exempt = gates.get("exempt") or {}
    bad_keys = [k for k in exempt if not isinstance(k, str)]
    if bad_keys:
        # YAML은 1.10·1.1을 숫자 1.1 하나로 접는다 — 카드 id는 따옴표로 감싸야 한다
        raise ConfigError(f"gates.exempt의 카드 id는 따옴표로 감싸야 함(\"1.10|sec2\"): {bad_keys}")
    cfg.exempt = {}
    for key, val in exempt.items():
        # 원본 형식: "<카드id>|<섹션키>" 또는 "<카드id>": {gates: [...], why: "사유"}
        if not isinstance(val, dict) or not str(val.get("why") or "").strip():
            raise ConfigError(f"gates.exempt[{key}]: 면제 사유(why) 필요 — 면제는 침묵이 아니라 기록")
        cfg.exempt[key] = {"gates": [str(g) for g in val.get("gates") or []],
                           "why": str(val["why"])}
    cfg.level_overrides = drop_size_level_overrides(
        {**_levels(kind["level"], "문서 종류 묶음 gates.level"),
         **_levels(gates.get("level"), "gates.level")}, cfg.warnings)
    cfg.expects = {**kind["expects"],
                   **{str(k): str(v) for k, v in (data.get("expects") or {}).items()}}
    project_extra = data.get("extra") or {}
    try:
        validate_extra(kind["extra"])
    except ConfigError as exc:
        raise ConfigError(str(exc), kind_dir(cfg) / "kind.yaml") from exc
    validate_extra(project_extra)
    cfg.extra = deep_merge(kind["extra"], project_extra)
    for name in ("domain", "series"):
        p = getattr(cfg, name)
        if p is not None and not p.is_dir():
            cfg.warnings.append(f"{name} 묶음 경로가 없음 — 그 층 게이트가 빠짐: {p}")
    return cfg


def validate_gate_ids(cfg: ProjectConfig, known: set[str] | Mapping[str, GateSpec]) -> None:
    """설정이 부르는 게이트 id 중 모르는 것을 cfg.warnings에 더한다(조용한 무시 금지).

    `known`이 {id: GateSpec}이면 면제가 먹지 않는 게이트(`exemptable: false`)에 적은 면제도 경고한다.
    """
    seen: list[str] = []
    named = [*cfg.gates_off, *cfg.level_overrides, *cfg.expects]
    for ent in cfg.exempt.values():
        named.extend(ent["gates"])
    for gid in named:
        if gid not in known and gid not in seen:
            seen.append(gid)
            cfg.warnings.append(f"모르는 게이트 id: {gid}")
    if not isinstance(known, Mapping):
        return
    for key, ent in cfg.exempt.items():
        for gid in ent["gates"]:
            spec = known.get(gid)
            if spec is not None and not getattr(spec, "exemptable", True):
                cfg.warnings.append(f"면제가 먹지 않는 게이트(exemptable: false)에 적은 면제: "
                                    f"{gid} @ {key} — 이 지적은 그대로 남는다")


def load_rules(cfg: ProjectConfig, *, version: str | None = None, doc_final: bool = False):
    """규칙 층 읽기(v1.12-k4, 설계 D.1·E) — 새 꼴 `techdoc-rule/2`·옛 `rules.yaml`·`principles.yaml`·
    예외 기록(층 폴더 `exceptions.yaml`, 프로젝트 몫은 `<root>/.techdoc/`)·오탐 판정·정정 대장(카드 폴더의
    부모 `.techdoc/`). 읽기만 한다 — 게이트 동작은 그대로(qc 엔진은 이 결과를 쓰지 않는다).
    """
    from techdoc_core.rules.loader import load_rule_set

    return load_rule_set(layer_dirs(cfg), output_dir=cfg.paths.cards.parent, version=version,
                         doc_final=doc_final)


# ── 결정 E35 — 분량은 품질 기준이 아니다 ──
# 본체 게이트 명세에서 `measure: size`이고 수준이 「기록만」인 게이트(분량 게이트 넷)는 어느 층도 수준을 올릴 수
# 없다. 설정 오류(종료 4)로 다루지 않고 무시 + 알림 한 줄 — 옛 설정 파일(분량을 막음·경고로 올린 문서 종류·
# 시리즈 설정)이 깨지지 않게. 본체 수준이 「기록만」이 아닌 분량 게이트(PLG-RD-text_wall — 이해 보조 대리
# 지표)는 고정하지 않는다.
SIZE_LEVEL = "기록만"
QUALITY_QUESTIONS_NAME = "quality_questions.yaml"


_SIZE_CACHE: dict[str, frozenset[str]] = {}


def size_record_gates() -> frozenset[str]:
    """본체 분량 게이트 가운데 수준을 「기록만」으로 고정하는 것(E35) — 본체 명세에서 한 번 읽는다."""
    core = str(core_bundle_dir())
    if core not in _SIZE_CACHE:
        specs = load_gate_specs([("core", Path(core))])
        _SIZE_CACHE[core] = frozenset(g for g, s in specs.items()
                                      if s.measure == "size" and s.level == SIZE_LEVEL)
    return _SIZE_CACHE[core]


def size_level_notice(gid: str, value: str) -> str:
    return f"E35: 분량 게이트 {gid}는 {SIZE_LEVEL} — 설정 값 {value} 무시"


def add_notice(warnings: list[str], msg: str) -> None:
    """알림을 `warnings`에 한 번만 싣는다 — (게이트, 값) 쌍마다 한 줄(E35)."""
    if msg not in warnings:
        warnings.append(msg)


def drop_size_level_overrides(levels: dict[str, str], warnings: list[str] | None = None
                              ) -> dict[str, str]:
    """수준 덮기에서 분량 게이트의 「기록만」 아닌 값을 빼고 `warnings`에 한 줄씩 싣는다(E35).

    표준 오류 출력은 하지 않는다 — CLI 한 곳(`print_size_notices`)이 (게이트, 값) 쌍마다 한 번 찍는다.
    """
    pinned = size_record_gates()
    out: dict[str, str] = {}
    for gid, value in levels.items():
        if gid in pinned and value != SIZE_LEVEL:
            if warnings is not None:
                add_notice(warnings, size_level_notice(gid, value))
            continue
        out[gid] = value
    return out


def size_notices(warnings) -> list[str]:
    """`warnings` 가운데 E35 분량 알림 — 겹친 줄은 한 번만, 처음 나온 차례대로."""
    seen: list[str] = []
    for w in warnings or []:
        if str(w).startswith("E35: 분량 게이트 ") and w not in seen:
            seen.append(w)
    return seen


def print_size_notices(warnings, stream=None) -> int:
    """E35 분량 알림을 표준 오류에 (게이트, 값) 쌍마다 한 줄씩 — CLI가 끝에 한 번 부른다. 찍은 줄 수."""
    lines = size_notices(warnings)
    for line in lines:
        print(line, file=stream or sys.stderr)
    return len(lines)


def load_quality_questions(config: ProjectConfig | None) -> list[dict]:
    """품질 물음(E35) — 본체 `core` + 프로젝트 문서 종류의 확장(`kinds.<kind>`). 사본을 돌려준다.

    물음 정본은 `bundles/core/quality_questions.yaml`(`schema: techdoc-quality-questions/1`) — 항목
    `{id, group, question, observe}`. 맨 앞 셋이 세 물음(충분한가·쉬운가·이해를 돕는 방법을 썼나).
    """
    path = core_bundle_dir() / QUALITY_QUESTIONS_NAME
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = [dict(q) for q in data.get("core") or []]
    if config is not None:
        out += [dict(q) for q in (data.get("kinds") or {}).get(config.kind) or []]
    return out


def layer_dirs(cfg: ProjectConfig) -> list[tuple[str, Path | None]]:
    """load_gate_specs 입력 — 본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트."""
    core = core_bundle_dir()
    kdir = kind_dir(cfg)
    project_dir = cfg.root / ".techdoc"
    return [
        ("core", core),
        ("kind", kdir if kdir.is_dir() else None),
        ("domain", cfg.domain),
        ("series", cfg.series),
        ("project", project_dir if project_dir.is_dir() else None),
    ]
