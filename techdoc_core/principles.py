"""원칙·P0 최우선 규칙 — techdoc-principles/1 (F103, 설계 D16, 요구 R1-1).

본체 정본은 `bundles/core/principles.yaml`. 층은 본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트
(`techdoc_core.qc.config.layer_dirs`)이고 각 층 디렉터리의 `principles.yaml`을 겹친다.

- 아래 층은 항목을 **더하기만** 한다(새 id는 층 머리글자 P0-K01·D01·S01·P01). 위 층 id를 다시 적거나(`off: true`로) 끄려면
  `override: true` + `why`가 있어야 한다 — 없으면 오류.
- `words`는 지시문 낱말 덮어쓰기(예: `practitioner` — 셋째 물음의 「그 분야의 실무자」). 아래 층이 이긴다.
- 렌더(`render_p0_block`)는 결정적이다: 「반드시 하지 말 것」 → 「반드시 할 것」, 각 묶음 안은 id 정렬.

LLM 호출 0회. 승격(반복 실수 → P0)은 사람이 yaml에 항목을 더하고 `check_prompts --sync-p0`를 돌린다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

SCHEMA = "techdoc-principles/1"
PRINCIPLES_FILE = "principles.yaml"
PRACTITIONER_DEFAULT = "그 분야의 실무자"
DEFAULT_WORDS = {"practitioner": PRACTITIONER_DEFAULT}
# 출처 꼴: findings 번호 · 요구 Rn(-n) · 결정 En(-n) · qc 규칙 id(게이트 V94·V41W·VC-C·PLG-*·문체 TR-01·
# 규칙 Q1-006). P0 id(P0-01)·임시 꼴(요구 R-data)은 출처가 아니다. 모든 게이트 id가 맞아야 한다 —
# `qc --recurring` 승격 초안이 게이트 id를 그대로 출처로 단다(v1.12-f2-3)
SOURCE_RE = re.compile(
    r"findings F\d+|요구 R\d+(?:-\d+)?|결정 E\d+(?:-\d+)?|V\d+[A-Z]?|VC-[A-Z]|PLG-[A-Za-z0-9_-]+"
    r"|[A-Z]{2,3}-\d{2,}|Q\d+-\d+")
# 아래 층의 새 id는 층 머리글자를 단다(P0-D01) — 본체가 뒤에 P0-NN을 더해도 부딪히지 않게
LAYER_PREFIX = {"kind": "K", "domain": "D", "series": "S", "project": "P"}
ID_RE = re.compile(r"P0-([KDSP]?)(\d{2,})")
_PREFIX_ORDER = {"": 0, "K": 1, "D": 2, "S": 3, "P": 4}
KIND_TITLE = {"must_not": "반드시 하지 말 것", "must": "반드시 할 것"}
AREA_TITLE = {"content": "내용", "design": "디자인", "style": "문체", "process": "절차"}


class PrinciplesError(ValueError):
    """principles.yaml 형식·층 겹침 오류."""


class P0Item(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["must_not", "must"] | None = None
    area: Literal["content", "design", "style", "process"] | None = None
    text: str = ""
    why: str = ""
    source: list[str] = []
    since: str = ""
    override: bool = False
    off: bool = False
    layer: str = "core"


@dataclass
class Principles:
    items: list[P0Item] = field(default_factory=list)
    words: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_WORDS))
    dropped: list[P0Item] = field(default_factory=list)  # override로 끈 항목(끈 층 기록)
    sources: list[Path] = field(default_factory=list)


def _check_full(item: P0Item, where: str) -> None:
    if not ID_RE.fullmatch(item.id):
        raise PrinciplesError(f"{where}: id는 P0-NN(본체)·P0-<K|D|S|P>NN(아래 층) 꼴이어야 함")
    missing = [k for k in ("kind", "area", "text", "why", "since") if not getattr(item, k)]
    if missing or not item.source:
        raise PrinciplesError(f"{where}: 빠진 필드 {missing + ([] if item.source else ['source'])}")
    if "\n" in item.text.strip():
        raise PrinciplesError(f"{where}: text는 한 줄이어야 함")
    bad = [s for s in item.source if not SOURCE_RE.fullmatch(s)]
    if bad:
        raise PrinciplesError(f"{where}: source 꼴이 아님 {bad} — 「findings FNN」·qc 규칙 id·"
                              "「요구 Rn」·「결정 En」")


def read_principles_file(path: Path, layer: str) -> tuple[list[P0Item], dict[str, str]]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise PrinciplesError(f"{path}: YAML 오류 — {e}") from e
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise PrinciplesError(f"{path}: schema는 {SCHEMA}여야 함")
    words = data.get("words") or {}
    if not isinstance(words, dict) or not all(isinstance(v, str) for v in words.values()):
        raise PrinciplesError(f"{path}: words는 낱말 이름 → 글자 표여야 함")
    rows = data.get("items") or []
    if not isinstance(rows, list):
        raise PrinciplesError(f"{path}: items는 목록이어야 함")
    items = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise PrinciplesError(f"{path}: items[{i}]: 표(dict)여야 함")
        try:
            # 층은 위치가 정한다(파일에 적은 layer는 무시)
            items.append(P0Item(**{**row, "since": str(row.get("since", "")), "layer": layer}))
        except ValidationError as e:
            raise PrinciplesError(f"{path}: items[{i}]({row.get('id', '?')}): {e}") from e
    return items, {str(k): v for k, v in words.items()}


def merge_layers(layers: list[tuple[str, Path]]) -> Principles:
    """층 순서대로 겹친다. 위 층 id를 다시 적거나 끄려면 override: true + why."""
    out = Principles()
    by_id: dict[str, P0Item] = {}
    dropped: dict[str, P0Item] = {}
    for layer, path in layers:
        if layer != "core" and layer not in LAYER_PREFIX:
            raise PrinciplesError(f"{path}: 알 수 없는 층 {layer!r}")
        items, words = read_principles_file(path, layer)
        out.sources.append(Path(path))
        out.words.update(words)
        for item in items:
            where = f"{path}: {item.id}"
            prev = by_id.get(item.id)
            if prev is None:
                if item.off:
                    raise PrinciplesError(f"{where}: 끌 항목 {item.id}가 위 층에 없음")
                if item.id in dropped:
                    # 위 층이 끈 항목을 다시 켜는 것도 덮어쓰기다
                    if not item.override or not item.why:
                        raise PrinciplesError(
                            f"{where}: {dropped[item.id].layer} 층이 끈 P0 — 다시 켜려면 override: true + why")
                    _check_full(item, where)
                    by_id[item.id] = item
                    del dropped[item.id]
                    out.dropped = [d for d in out.dropped if d.id != item.id]
                    continue
                if item.override:
                    raise PrinciplesError(f"{where}: 새 항목에 override: true — 덮어쓸 위 층 항목이 없음"
                                          "(id 오타인지 확인)")
                m = ID_RE.fullmatch(item.id)
                want = LAYER_PREFIX.get(layer, "")
                if m is not None and m.group(1) != want:
                    head = f"P0-{want}NN" if want else "P0-NN"
                    raise PrinciplesError(f"{where}: {layer} 층의 새 id는 층 머리글자 꼴 {head}여야 함")
                _check_full(item, where)
                by_id[item.id] = item
                continue
            if not item.override:
                raise PrinciplesError(f"{where}: {prev.layer} 층이 이미 정의한 P0 — 바꾸거나 끄려면 "
                                      "override: true + why")
            if not item.why:
                raise PrinciplesError(f"{where}: override에는 why(까닭)가 있어야 함")
            if item.off:
                del by_id[item.id]
                dropped[item.id] = item
                out.dropped.append(item)
                continue
            merged = prev.model_copy(update={k: v for k, v in item.model_dump().items()
                                             if k in item.model_fields_set or k == "layer"})
            _check_full(merged, where)
            by_id[item.id] = merged
    out.items = list(by_id.values())
    return out


def load_principles(config=None, *, core_dir: Path | None = None) -> Principles:
    """설정 층(`layer_dirs`)을 겹쳐 읽는다. config가 없으면 본체만."""
    if config is None:
        from techdoc_core.bundles.loader import core_bundle_dir

        base = Path(core_dir) if core_dir is not None else core_bundle_dir()
        return merge_layers([("core", base / PRINCIPLES_FILE)])
    from techdoc_core.qc.config import layer_dirs

    layers = []
    for layer, directory in layer_dirs(config):
        if layer == "core" and core_dir is not None:
            directory = core_dir
        if directory is not None and (Path(directory) / PRINCIPLES_FILE).is_file():
            layers.append((layer, Path(directory) / PRINCIPLES_FILE))
    return merge_layers(layers)


def render_p0_block(items: list[P0Item], places: dict[str, list[str]] | None = None) -> str:
    """P0 블록 본문(표지 사이) — 결정적: 금지 → 필수, 묶음 안은 본체 → K·D·S·P 층, 번호 순.

    `places`(옛 P0 id → 새 규칙 id, v1.12-k6 부록 1 — `rules.charter.p0_places`)가 있으면 줄마다 「→ 새 자리」."""
    places = places or {}

    def key(i: P0Item) -> tuple[int, int, str]:
        m = ID_RE.fullmatch(i.id)
        if m is None:
            return (9, 0, i.id)
        return (_PREFIX_ORDER[m.group(1)], int(m.group(2)), i.id)

    lines: list[str] = []
    for kind in ("must_not", "must"):
        lines += ["", f"### {KIND_TITLE[kind]}", ""]
        for i in sorted((i for i in items if i.kind == kind), key=key):
            src = " · ".join(i.source)
            where = f" → 새 자리 {'·'.join(places[i.id])}" if places.get(i.id) else ""
            lines.append(f"- **{i.id}** [{AREA_TITLE[i.area]}] {i.text.strip()}{where} — 출처: {src}")
    return "\n".join(lines) + "\n\n"


def apply_words(text: str, words: dict[str, str]) -> str:
    """본체 기본 낱말을 층이 정한 낱말로 바꾼다(지금은 practitioner 하나)."""
    want = words.get("practitioner", PRACTITIONER_DEFAULT)
    if want != PRACTITIONER_DEFAULT:
        text = text.replace(PRACTITIONER_DEFAULT, want)
    return text


def replace_block(md: str, start: str, end: str, body: str) -> str:
    if start not in md or end not in md or md.index(start) > md.index(end):
        raise PrinciplesError(f"principles.md에 {start} … {end} 표지가 없음")
    head, rest = md.split(start, 1)
    _, tail = rest.split(end, 1)
    return head + start + "\n" + body.lstrip("\n").rstrip("\n") + "\n" + end + tail


def render_principles(md: str, principles: Principles,
                      start: str = "<!-- techdoc:p0-start -->",
                      end: str = "<!-- techdoc:p0-end -->",
                      places: dict[str, list[str]] | None = None) -> str:
    """principles.md 글에 층을 겹친 P0 블록과 낱말을 넣은 글(프로젝트용 출력).

    v1.13 k11부터 principles.md에는 P0 블록이 없다(단계 규칙 묶음 brief로 옮김). 표지가 없으면 아래 층이 더한
    항목(본체 밖)만 글 끝 절로 덧붙인다 — 본체 P0은 새 규칙 기록(alias)으로 brief에 실린다."""
    if start not in md or end not in md:
        extra = [i for i in principles.items if i.layer != "core"]
        if extra:
            md = (md.rstrip("\n") + "\n\n## 아래 층이 더한 최우선 규칙 (옛 P0 꼴)\n"
                  + render_p0_block(extra, places).rstrip("\n") + "\n")
        return apply_words(md, principles.words)
    body = "\n" + render_p0_block(principles.items, places)
    return apply_words(replace_block(md, start, end, body), principles.words)
