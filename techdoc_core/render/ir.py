"""중간 표현 IR — 장 md + `book.json`(구조 메타) + 그림 manifest (D5.1·G13).

만드는 길은 둘이고 둘 다 같은 IR을 낸다.

- 카드 → IR: `build_ir_from_cards` — `markdown_tree`의 버킷·부모 병합·장 md 생성을 재사용
- 편집된 md → IR: `build_ir_from_md` — `--tree` 결과(또는 그 꼴로 편집한 md 폴더, F51 md 왕복)

출력(`<out>/render/ir/`)::

    book.json          {schema, title, parts[{id,label,chapters[{id,label,file,sections}]}],
                        refs_used[], front_matter{}, figures[], source_hash}
    md/<NN>_<장 id>.md 정규화된 원고 — 원고 표기 `[REF-xxx]`는 그대로(독자 표기 변환은 렌더 단계)
    figs/manifest.json [{id, caption, kind: mermaid|chart|image, source, svg?, min_text_pt?}]

정렬은 routing config의 Part 순서 → 그 밖은 자연 정렬(`2 < 10`). 로마 숫자 값 정렬은
설정(`numbering.section: roman` 또는 routing rule `numbering: "roman"`)이 있을 때만 — 추정하지 않는다.
결정성(G13): 정렬된 키·`\\n` 줄끝·UTF-8, 시각·랜덤 id 없음, 파일 목록은 경로로 정렬해 쓴다.
`source_hash`는 입력 파일 (상대 경로, 내용)을 경로순으로 이은 sha256이다.

LLM 호출 0회·결정론적.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from markdown.extensions.toc import slugify_unicode

from techdoc_core.ordering import (
    chapter_heading,
    natural_key,
    ordered_part_keys,
    roman_part,
    sort_ids,
)
from techdoc_core.renderers.markdown_tree import (
    MarkdownTreeExporter,
    bucket_cards,
    card_id_of,
    group_by_parent,
    load_card,
    render_group_md,
    safe_dirname,
    series_key_of,
)
from techdoc_core.routing_config import DEFAULT_ROUTING, chapter_label
from techdoc_core.text.fence import fence_open, is_fence_close

if TYPE_CHECKING:
    from techdoc_core.qc.config import ProjectConfig

IR_SCHEMA = "techdoc-ir/1"
IR_SUBDIR = Path("render") / "ir"

# ── 모델 ─────────────────────────────────────────────────────────
@dataclass
class IRSection:
    id: str
    title: str
    anchor: str

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "anchor": self.anchor}


@dataclass
class IRChapter:
    id: str
    label: str
    file: str
    sections: list[IRSection] = field(default_factory=list)
    md: str = ""  # 장 md 본문 — book.json에는 넣지 않고 `file`로 쓴다
    # md 경로에서 온 장의 원래 상대 경로(`Part-A/s/1.1.md`) — 웹북 쪽 주소를 원래 트리대로 둔다.
    # book.json에는 넣지 않는다(IR 형식 불변). 카드 경로는 빈 글.
    source: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "label": self.label, "file": self.file,
                "sections": [s.to_dict() for s in self.sections]}


@dataclass
class IRPart:
    id: str
    label: str
    chapters: list[IRChapter] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"id": self.id, "label": self.label,
                "chapters": [c.to_dict() for c in self.chapters]}


@dataclass
class IRFigure:
    id: str
    chapter: str
    caption: str
    kind: str  # mermaid | chart | image
    source: str
    svg: str | None = None
    min_text_pt: float | None = None

    def manifest_entry(self) -> dict:
        d = {"id": self.id, "caption": self.caption, "kind": self.kind, "source": self.source}
        if self.svg is not None:
            d["svg"] = self.svg
        if self.min_text_pt is not None:
            d["min_text_pt"] = self.min_text_pt
        return d


@dataclass
class IRBook:
    title: str
    parts: list[IRPart]
    refs_used: list[str]
    front_matter: dict
    figures: list[IRFigure]
    source_hash: str
    # 장 md가 가리키는 그림 파일 — `figs/<이름>` → 원본 경로(v1.12-d4 리뷰 1차). `write`가 `figs/`에
    # 복사하고 `load_ir`는 그 폴더에서 채운다. book.json·manifest 꼴은 그대로.
    assets: dict[str, Path] = field(default_factory=dict)

    def chapters(self) -> list[IRChapter]:
        return [c for p in self.parts for c in p.chapters]

    def chapter_md(self, chapter_id: str) -> str:
        for c in self.chapters():
            if c.id == chapter_id:
                return c.md
        raise KeyError(chapter_id)

    def to_dict(self) -> dict:
        return {
            "schema": IR_SCHEMA,
            "title": self.title,
            "parts": [p.to_dict() for p in self.parts],
            "refs_used": list(self.refs_used),
            "front_matter": dict(self.front_matter),
            "figures": [{"id": f.id, "chapter": f.chapter} for f in self.figures],
            "source_hash": self.source_hash,
        }

    def manifest(self) -> list[dict]:
        return [f.manifest_entry() for f in self.figures]

    def write(self, out_dir: Path | str) -> Path:
        """`<out_dir>/render/ir/`에 쓴다. 그 폴더는 통째로 다시 만든다(묵은 장 파일 방지)."""
        ir_dir = Path(out_dir) / IR_SUBDIR
        if ir_dir.exists():
            shutil.rmtree(ir_dir)
        (ir_dir / "md").mkdir(parents=True)
        (ir_dir / "figs").mkdir()
        _write_json(ir_dir / "book.json", self.to_dict())
        for ch in self.chapters():
            _write_text(ir_dir / ch.file, ch.md)
        _write_json(ir_dir / "figs" / "manifest.json", self.manifest())
        for name in sorted(self.assets):
            shutil.copyfile(self.assets[name], ir_dir / "figs" / name)
        return ir_dir


def _write_text(path: Path, text: str) -> None:
    path.write_bytes(_normalize_newlines(text).encode("utf-8"))


def _write_json(path: Path, data) -> None:
    _write_text(path, json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def _normalize_newlines(text: str) -> str:
    return text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")


def load_ir(ir_dir: Path | str) -> IRBook:
    """`render/ir/` 폴더 → IRBook (장 md·그림 manifest 포함)."""
    ir_dir = Path(ir_dir)
    data = json.loads((ir_dir / "book.json").read_text(encoding="utf-8"))
    if data.get("schema") != IR_SCHEMA:
        raise ValueError(f"IR 스키마가 다름: {data.get('schema')!r} (기대 {IR_SCHEMA})")
    parts = []
    for p in data["parts"]:
        chapters = []
        for c in p["chapters"]:
            md = (ir_dir / c["file"]).read_bytes().decode("utf-8")
            chapters.append(IRChapter(c["id"], c["label"], c["file"],
                                      [IRSection(**s) for s in c["sections"]], md))
        parts.append(IRPart(p["id"], p["label"], chapters))
    manifest = {m["id"]: m for m in
                json.loads((ir_dir / "figs" / "manifest.json").read_text(encoding="utf-8"))}
    figures = []
    for f in data["figures"]:
        m = manifest.get(f["id"], {})
        figures.append(IRFigure(f["id"], f["chapter"], m.get("caption", ""), m.get("kind", ""),
                                m.get("source", ""), m.get("svg"), m.get("min_text_pt")))
    assets = {p.name: p for p in sorted((ir_dir / "figs").iterdir(), key=lambda x: x.name)
              if p.is_file() and p.name != "manifest.json"}
    return IRBook(data["title"], parts, data["refs_used"], data["front_matter"], figures,
                  data["source_hash"], assets)


# ── md 해석 (두 경로 공통) ───────────────────────────────────────
_CAPTION_ESCAPE_RE = re.compile(r"\\([\\*_])")  # 렌더러가 캡션에 단 `\*`·`\_`·`\\` 풀기
_IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+"[^"]*")?\s*\)')
_ITALIC_CAPTION_RE = re.compile(r"^\*([^*].*?)\*$")
_REF_RE = re.compile(r"(?<![\w-])REF-(\d+)(?:\s*[~∼]\s*(?:REF-)?(\d+))?")  # noqa: RUF001
_FIG_FENCE_KINDS = {"mermaid": "mermaid", "chart": "chart"}
_MAX_REF_RANGE = 500  # 오타(REF-001~999)로 수백 건이 생기지 않게 — 그 이상이면 양 끝만


def _sections(chapter_id: str, md: str) -> list[IRSection]:
    """코드 펜스 밖 `## ` 헤딩 → 절. anchor는 유니코드 slug(중복은 `_n`)."""
    out: list[IRSection] = []
    seen: dict[str, int] = {}
    fence = 0  # 열린 펜스의 백틱 수(0 = 펜스 밖)
    for line in md.splitlines():
        if fence:
            if is_fence_close(line, fence):
                fence = 0
            continue
        opened = fence_open(line)
        if opened:
            fence = opened[0]
            continue
        if not line.startswith("## "):
            continue
        title = line[3:].strip()
        base = slugify_unicode(title, "-") or "section"
        n = seen.get(base, 0)
        seen[base] = n + 1
        anchor = base if n == 0 else f"{base}_{n}"
        out.append(IRSection(f"{chapter_id}.s{len(out) + 1}", title, anchor))
    return out


def _figures(chapter_id: str, md: str) -> list[IRFigure]:
    """md의 그림: ```mermaid·```chart 펜스(바로 뒤 `*캡션*` 줄) · `![캡션](경로)` 이미지."""
    lines = md.splitlines()
    figs: list[IRFigure] = []
    i = 0
    while i < len(lines):
        opened = fence_open(lines[i])
        if opened:
            width, lang = opened[0], opened[1].lower()
            j = i + 1
            while j < len(lines) and not is_fence_close(lines[j], width):
                j += 1
            if lang in _FIG_FENCE_KINDS:
                source = "\n".join(lines[i + 1:j]).strip("\n")
                k = j + 1
                while k < len(lines) and not lines[k].strip():
                    k += 1
                cap = _ITALIC_CAPTION_RE.match(lines[k].strip()) if k < len(lines) else None
                figs.append(IRFigure(f"{chapter_id}-fig{len(figs) + 1}", chapter_id,
                                     _CAPTION_ESCAPE_RE.sub(r"\1", cap.group(1).strip())
                                     if cap else "",
                                     _FIG_FENCE_KINDS[lang], source))
            i = j + 1
            continue
        for im in _IMAGE_RE.finditer(lines[i]):
            figs.append(IRFigure(f"{chapter_id}-fig{len(figs) + 1}", chapter_id,
                                 im.group(1).strip(), "image", im.group(2)))
        i += 1
    return figs


_HTML_IMG_RE = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")', re.I)
_NOT_LOCAL = re.compile(r"(?i)^(?:[a-z][a-z0-9+.-]+:|#|figs/)")  # 주소·앵커·이미 IR 그림


def _asset_name(path: Path) -> str:
    """그림 파일 → IR 이름 `<내용 해시 12자>_<파일 이름>` (같은 그림은 한 번, 결정적)."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return f"{digest}_{re.sub(r'[^0-9A-Za-z가-힣._-]', '_', path.name)}"


def _localize_images(md: str, bases: list[Path], assets: dict[str, Path]) -> str:
    """md 그림 상대 경로(`![](x.png)`·`<img src>`)를 찾은 첫 기준 폴더에서 읽어 IR `figs/<이름>`으로.

    코드 펜스 안은 그대로. 못 찾은 경로는 바꾸지 않는다(내용 보존 — 렌더가 표지를 단다).
    """
    def resolve(src: str) -> str | None:
        raw = src.strip()
        cand = Path(raw.replace("\\", "/"))
        if not cand.is_absolute() and _NOT_LOCAL.match(raw):
            return None
        hits = [cand] if cand.is_absolute() else [b / cand for b in bases]
        for f in hits:
            if f.is_file():
                name = _asset_name(f)
                assets.setdefault(name, f)
                return f"figs/{name}"
        return None

    def swap(m: re.Match, group: int) -> str:
        new = resolve(m.group(group))
        if new is None:
            return m.group(0)
        s, a, b = m.group(0), m.start(group) - m.start(), m.end(group) - m.start()
        return s[:a] + new + s[b:]

    out: list[str] = []
    fence = 0
    for line in md.split("\n"):
        if fence:
            if is_fence_close(line, fence):
                fence = 0
            out.append(line)
            continue
        opened = fence_open(line)
        if opened:
            fence = opened[0]
            out.append(line)
            continue
        line = _IMAGE_RE.sub(lambda m: swap(m, 2), line)
        out.append(_HTML_IMG_RE.sub(lambda m: swap(m, 2), line))
    return "\n".join(out)


def _refs_used(mds: list[str]) -> list[str]:
    """원고에 쓰인 REF id — `REF-205~208` 범위는 펼친다. 자연 정렬."""
    found: set[str] = set()
    for md in mds:
        for m in _REF_RE.finditer(md):
            start = m.group(1)
            found.add(f"REF-{start}")
            if m.group(2):
                a, b = int(start), int(m.group(2))
                if a < b <= a + _MAX_REF_RANGE:
                    width = len(start)
                    found.update(f"REF-{n:0{width}d}" for n in range(a + 1, b + 1))
                else:
                    found.add(f"REF-{m.group(2)}")
    return sorted(found, key=natural_key)


# ── 원천 해시 ────────────────────────────────────────────────────
def _source_hash(entries: list[tuple[str, bytes]]) -> str:
    h = hashlib.sha256()
    for name, data in sorted(entries, key=lambda e: e[0]):
        h.update(name.encode("utf-8") + b"\0")
        h.update(str(len(data)).encode("ascii") + b"\0")
        h.update(data)
    return "sha256:" + h.hexdigest()


def _common_inputs(routing_config: dict | None, refs: Path | None) -> list[tuple[str, bytes]]:
    entries: list[tuple[str, bytes]] = []
    if routing_config is not None:
        entries.append(("routing_config.json",
                        json.dumps(routing_config, ensure_ascii=False, sort_keys=True)
                        .encode("utf-8")))
    if refs is not None:
        refs = Path(refs)
        if refs.is_dir():
            for p in sorted(refs.iterdir(), key=lambda x: x.name):
                if p.is_file():
                    entries.append((f"refs/{p.name}", p.read_bytes()))
        elif refs.is_file():
            entries.append((f"refs/{refs.name}", refs.read_bytes()))
    return entries


# ── 조립 ─────────────────────────────────────────────────────────
def _assemble(parts_in: dict[str, dict[str, str]], config: dict, *, title: str,
              front_matter: dict, source_hash: str, forced_roman: bool,
              sources: dict[tuple[str, str], str] | None = None,
              bases: dict[tuple[str, str], list[Path]] | None = None,
              default_bases: list[Path] | None = None) -> IRBook:
    """parts_in: part_key → {장 id: 장 md}. 정렬·파일 이름·절·그림·REF를 한 곳에서 정한다.

    sources: (part_key, 장 id) → 원래 md 상대 경로 (md 경로만, `IRChapter.source`).
    bases·default_bases: 장 md의 그림 상대 경로를 찾을 폴더(장별 → 기본). 찾은 그림은 `figs/`로
        옮겨 IR이 혼자 선다(v1.12-d4 리뷰 1차) — 어느 출력도 원래 입력 폴더를 다시 찾지 않는다.
    """
    assets: dict[str, Path] = {}
    tree = MarkdownTreeExporter(config)
    order = ordered_part_keys(set(parts_in), config)
    sequence = [(pk, cid) for pk in order
                for cid in sort_ids(list(parts_in[pk]), roman_part(pk, config, forced_roman))]
    width = max(2, len(str(len(sequence))))
    parts: dict[str, IRPart] = {}
    figures: list[IRFigure] = []
    for n, (pk, cid) in enumerate(sequence, start=1):
        md = _normalize_newlines(parts_in[pk][cid])
        where = (bases or {}).get((pk, cid)) or default_bases or []
        if where:
            md = _localize_images(md, [Path(b) for b in where], assets)
        hid, label = chapter_heading(md)
        if not label and hid and hid != cid:  # `# 머리말` 꼴 헤딩 — 장 id는 파일 이름, 헤딩 글은 제목
            label = hid
        ch = IRChapter(cid, label, f"md/{n:0{width}d}_{safe_dirname(cid)}.md",
                       _sections(cid, md), md, (sources or {}).get((pk, cid), ""))
        parts.setdefault(pk, IRPart(pk, tree._part_label(pk))).chapters.append(ch)
        figures.extend(_figures(cid, md))
    part_list = [parts[pk] for pk in order]
    labels = {}  # 장 층 라벨(F62④) — config `chapters`에 있고 실제 쓰인 장만. 없으면 book.json 불변.
    for _pk, cid in sequence:
        key = series_key_of(cid, 1)
        if chapter_label(config, key):
            labels[key] = chapter_label(config, key)
    if labels:
        front_matter = {**front_matter, "chapter_labels": labels}
    refs = _refs_used([c.md for p in part_list for c in p.chapters])
    return IRBook(title, part_list, refs, front_matter, figures, source_hash, assets)


def _project_meta(project: ProjectConfig | None) -> tuple[str, dict, bool, list]:
    """설정 → (제목, 앞붙이, 로마 숫자 강제, 원천 해시 항목)."""
    if project is None:
        return "", {}, False, []
    title, entries = "", []
    outline = project.paths.outline
    if outline and Path(outline).is_file():
        raw = Path(outline).read_bytes()
        entries.append(("outline/final_outline.json", raw))
        try:
            title = str(json.loads(raw.decode("utf-8")).get("title") or "")
        except (ValueError, AttributeError):
            title = ""
    roman = (project.numbering or {}).get("section") == "roman"
    return title, {"kind": project.kind}, roman, entries


def assemble_ir_from_cards(cards_dir: Path, *, routing_config=None, refs: Path | None = None,
                           project: ProjectConfig | None = None,
                           cards: dict[str, dict] | None = None) -> IRBook:
    """카드 JSON 폴더 → IRBook (디스크에 쓰지 않음 — 웹북 렌더가 메모리에서 쓴다, v1.12-b6).

    cards: card_id → 카드 dict. 주면 그 id의 카드 파일만 그 dict 내용으로 쓴다 — 판본 제외·문장
        패치(`render.variant.apply_variant`)를 IR을 만들기 **전에** 적용하는 통로(F62). 원천 해시에는
        고친 내용이 들어간다(같은 입력·같은 규칙 → 같은 해시).
    """
    cards_dir = Path(cards_dir)
    config = routing_config or DEFAULT_ROUTING
    files = sorted(cards_dir.glob("*_card.json"), key=lambda p: p.name)
    if cards is not None:
        files = [f for f in files if card_id_of(f) in cards]
    parts_in: dict[str, dict[str, str]] = {}
    for pk, pfiles in bucket_cards(files, config).items():
        for pid, group in group_by_parent(pfiles).items():
            loaded = [cards[card_id_of(g)] if cards is not None else load_card(g) for g in group]
            # 도표·그림(F22)·정형 블록(F32)은 render_group_md가 싣는다 — `--tree` md와 같은 md(F83①)
            _, md = render_group_md(pid, loaded)
            parts_in.setdefault(pk, {})[pid] = md
    title, front, roman, proj_entries = _project_meta(project)
    if cards is None:
        entries = [(f"cards/{f.name}", f.read_bytes()) for f in files]
    else:
        entries = [(f"cards/{f.name}",
                    json.dumps(cards[card_id_of(f)], ensure_ascii=False, sort_keys=True)
                    .encode("utf-8")) for f in files]
    entries += _common_inputs(routing_config, refs) + proj_entries
    return _assemble(parts_in, config, title=title, front_matter=front,
                     source_hash=_source_hash(entries), forced_roman=roman,
                     default_bases=[cards_dir])


def build_ir_from_cards(cards_dir: Path, out_dir: Path, *, routing_config=None,
                        refs: Path | None = None,
                        project: ProjectConfig | None = None) -> IRBook:
    """카드 JSON 폴더(`*_card.json`) → IR. `<out_dir>/render/ir/`에 쓰고 IRBook을 돌려준다."""
    book = assemble_ir_from_cards(cards_dir, routing_config=routing_config, refs=refs,
                                  project=project)
    book.write(out_dir)
    return book


def _part_key_for_dir(dirname: str, config: dict) -> str:
    tree = MarkdownTreeExporter(config)
    for rule in config.get("parts", []):
        if tree._part_dir_name(rule["key"]) == dirname:
            return rule["key"]
    if dirname.startswith("Part-"):
        return dirname[len("Part-"):]
    return dirname


def build_ir_from_md(md_dir: Path, out_dir: Path, *, routing_config=None,
                     refs=None, project: ProjectConfig | None = None) -> IRBook:
    """편집된 md 폴더(`--tree` 꼴: Part/시리즈/<장>.md, INDEX.md 제외) → IR.

    Part는 첫 폴더 이름을 routing config `dir`에 맞춰 찾고, 장 id는 첫 `# <id> — <제목>`
    헤딩에서(없으면 파일 이름 `<id>. <제목>`에서) 읽는다. 순서는 파일 순서가 아니라 자연 정렬.
    같은 Part에 같은 장 id의 md가 둘이면 내용을 버리지 않고 ValueError로 멈춘다.
    project는 카드 경로와 같은 방식으로 제목·앞붙이·번호 꼴을 채운다.
    """
    book = assemble_ir_from_md(md_dir, routing_config=routing_config, refs=refs, project=project)
    book.write(out_dir)
    return book


def _md_chapter_id(md: str, stem: str) -> str:
    """md 장 id — 헤딩이 `# <id> — <제목>` 꼴이면 그 id, 아니면(`# 머리말`) 파일 이름 `<id>. <제목>`의 id.

    둘 다 없으면 헤딩 글자 → 파일 이름. 제목 글자를 id로 삼으면 부 안 순서가 제목 글자순이 된다(c7 P1).
    """
    hid, htitle = chapter_heading(md)
    stem_id = stem.split(". ", 1)[0] if ". " in stem else ""
    if hid and htitle:
        return hid
    return stem_id or hid or stem


def assemble_ir_from_md(md_dir: Path, *, routing_config=None, refs=None,
                        project: ProjectConfig | None = None) -> IRBook:
    """편집된 md 폴더 → IRBook (디스크에 쓰지 않음). 규칙은 `build_ir_from_md`와 같고, 장마다
    원래 상대 경로를 `IRChapter.source`에 둔다(웹북 쪽 주소용, book.json에는 없음)."""
    md_dir = Path(md_dir)
    config = routing_config or DEFAULT_ROUTING
    files = sorted((p for p in md_dir.rglob("*.md") if p.is_file() and p.name != "INDEX.md"),
                   key=lambda p: p.relative_to(md_dir).as_posix())
    parts_in: dict[str, dict[str, str]] = {}
    origin: dict[tuple[str, str], str] = {}
    entries: list[tuple[str, bytes]] = []
    for f in files:
        rel = f.relative_to(md_dir)
        raw = f.read_bytes()
        entries.append((f"md/{rel.as_posix()}", raw))
        md = _normalize_newlines(raw.decode("utf-8"))
        cid = _md_chapter_id(md, f.stem)
        pk = _part_key_for_dir(rel.parts[0], config) if len(rel.parts) > 1 else "body"
        if (pk, cid) in origin:
            raise ValueError(
                f"장 id 중복: Part '{pk}'에 장 '{cid}'의 md가 둘 있다 — "
                f"{origin[(pk, cid)]} · {rel.as_posix()} (하나를 지우거나 헤딩 id를 고칠 것)")
        origin[(pk, cid)] = rel.as_posix()
        parts_in.setdefault(pk, {})[cid] = md
    title, front, roman, proj_entries = _project_meta(project)
    entries += _common_inputs(routing_config, Path(refs) if refs is not None else None)
    entries += proj_entries
    bases = {key: [md_dir / Path(rel).parent, md_dir] for key, rel in origin.items()}
    return _assemble(parts_in, config, title=title, front_matter=front,
                     source_hash=_source_hash(entries), forced_roman=roman, sources=origin,
                     bases=bases)
