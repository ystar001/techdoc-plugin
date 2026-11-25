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

from techdoc_core.formal_blocks import render_formal_blocks
from techdoc_core.renderers.markdown_tree import (
    MarkdownTreeExporter,
    bucket_cards,
    group_by_parent,
    load_card,
    render_group_md,
    safe_dirname,
)
from techdoc_core.routing_config import DEFAULT_ROUTING

if TYPE_CHECKING:
    from techdoc_core.qc.config import ProjectConfig

IR_SCHEMA = "techdoc-ir/1"
IR_SUBDIR = Path("render") / "ir"

# ── 자연 정렬 ────────────────────────────────────────────────────
_TOKEN_RE = re.compile(r"\d+|[A-Za-z]+")
_ROMAN_RE = re.compile(r"^M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})$")
_ROMAN_VAL = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _is_roman(tok: str) -> bool:
    return bool(tok) and bool(_ROMAN_RE.match(tok))


def roman_value(tok: str) -> int:
    """로마 숫자 → 값 (`IX` → 9). 유효성은 호출자가 `_is_roman`으로 본다."""
    total = 0
    for i, ch in enumerate(tok):
        v = _ROMAN_VAL[ch]
        nxt = _ROMAN_VAL[tok[i + 1]] if i + 1 < len(tok) else 0
        total += -v if v < nxt else v
    return total


def natural_key(cid: str, roman: bool = False) -> tuple:
    """id → 자연 정렬 키. 숫자는 값으로(`2 < 10`), roman이면 로마 숫자 마디도 값으로.

    roman이 거짓이면 글자 마디는 글자 그대로 비교한다(별첨 `A`·`C`·`D`를 숫자로 읽지 않음).
    """
    key: list[tuple] = []
    for tok in _TOKEN_RE.findall(cid or ""):
        if tok.isdigit():
            key.append((0, int(tok), ""))
        elif roman and _is_roman(tok):
            key.append((0, roman_value(tok), ""))
        else:
            key.append((1, 0, tok))
    return (tuple(key), cid or "")


def _roman_part(part_key: str, config: dict, project_roman: bool) -> bool:
    """로마 숫자 값 정렬은 설정으로만 켠다 — 추정하지 않는다(CI·CC·MD 같은 약어 오판 방지).

    켜는 곳: 설정 `numbering.section: roman`(project) 또는 routing rule `numbering: "roman"`.
    """
    if project_roman:
        return True
    for rule in config.get("parts", []):
        if rule.get("key") == part_key:
            return rule.get("numbering") == "roman"
    return False


def _sort_ids(ids: list[str], roman: bool = False) -> list[str]:
    return sorted(ids, key=lambda c: natural_key(c, roman))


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
    return IRBook(data["title"], parts, data["refs_used"], data["front_matter"], figures,
                  data["source_hash"])


# ── md 해석 (두 경로 공통) ───────────────────────────────────────
_FENCE_RE = re.compile(r"^\s*```\s*([\w-]*)")
_IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+"[^"]*")?\s*\)')
_ITALIC_CAPTION_RE = re.compile(r"^\*([^*].*?)\*$")
_REF_RE = re.compile(r"(?<![\w-])REF-(\d+)(?:\s*[~∼]\s*(?:REF-)?(\d+))?")  # noqa: RUF001
_FIG_FENCE_KINDS = {"mermaid": "mermaid", "chart": "chart"}
_MAX_REF_RANGE = 500  # 오타(REF-001~999)로 수백 건이 생기지 않게 — 그 이상이면 양 끝만


def _heading(md: str) -> tuple[str, str]:
    """첫 `# ` 헤딩 → (id, 제목). `# <id> — <제목>` 꼴, 제목이 없으면 (id, "")."""
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("# "):
            text = s[2:].strip()
            if " — " in text:
                cid, title = text.split(" — ", 1)
                return cid.strip(), title.strip()
            return text, ""
    return "", ""


def _sections(chapter_id: str, md: str) -> list[IRSection]:
    """코드 펜스 밖 `## ` 헤딩 → 절. anchor는 유니코드 slug(중복은 `_n`)."""
    out: list[IRSection] = []
    seen: dict[str, int] = {}
    in_fence = False
    for line in md.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence or not line.startswith("## "):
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
        m = _FENCE_RE.match(lines[i])
        if m:
            lang = m.group(1).lower()
            j = i + 1
            while j < len(lines) and not _FENCE_RE.match(lines[j]):
                j += 1
            if lang in _FIG_FENCE_KINDS:
                source = "\n".join(lines[i + 1:j]).strip("\n")
                k = j + 1
                while k < len(lines) and not lines[k].strip():
                    k += 1
                cap = _ITALIC_CAPTION_RE.match(lines[k].strip()) if k < len(lines) else None
                figs.append(IRFigure(f"{chapter_id}-fig{len(figs) + 1}", chapter_id,
                                     cap.group(1).strip() if cap else "",
                                     _FIG_FENCE_KINDS[lang], source))
            i = j + 1
            continue
        for im in _IMAGE_RE.finditer(lines[i]):
            figs.append(IRFigure(f"{chapter_id}-fig{len(figs) + 1}", chapter_id,
                                 im.group(1).strip(), "image", im.group(2)))
        i += 1
    return figs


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
def _ordered_part_keys(keys: set[str], config: dict) -> list[str]:
    """config Part 순서 우선, 나머지는 자연 정렬."""
    ordered = [r["key"] for r in config.get("parts", []) if r.get("key") in keys]
    rest = sorted((k for k in keys if k not in ordered), key=natural_key)
    return ordered + rest


def _assemble(parts_in: dict[str, dict[str, str]], config: dict, *, title: str,
              front_matter: dict, source_hash: str, forced_roman: bool) -> IRBook:
    """parts_in: part_key → {장 id: 장 md}. 정렬·파일 이름·절·그림·REF를 한 곳에서 정한다."""
    tree = MarkdownTreeExporter(config)
    order = _ordered_part_keys(set(parts_in), config)
    sequence = [(pk, cid) for pk in order
                for cid in _sort_ids(list(parts_in[pk]), _roman_part(pk, config, forced_roman))]
    width = max(2, len(str(len(sequence))))
    parts: dict[str, IRPart] = {}
    figures: list[IRFigure] = []
    for n, (pk, cid) in enumerate(sequence, start=1):
        md = _normalize_newlines(parts_in[pk][cid])
        _, label = _heading(md)
        ch = IRChapter(cid, label, f"md/{n:0{width}d}_{safe_dirname(cid)}.md",
                       _sections(cid, md), md)
        parts.setdefault(pk, IRPart(pk, tree._part_label(pk))).chapters.append(ch)
        figures.extend(_figures(cid, md))
    part_list = [parts[pk] for pk in order]
    refs = _refs_used([c.md for p in part_list for c in p.chapters])
    return IRBook(title, part_list, refs, front_matter, figures, source_hash)


def _card_visuals_md(cards: list[dict]) -> str:
    """카드 `figures`(`{path, caption}`)·`diagrams`(`{mermaid, caption}`, F22) → md 블록.

    `--tree` md는 이 필드를 싣지 않으므로, 카드 경로 IR은 장 끝에 덧붙여 잃지 않는다.
    """
    blocks: list[str] = []
    for card in cards:
        for fig in card.get("figures") or []:
            if isinstance(fig, dict) and fig.get("path"):
                blocks.append(f"![{fig.get('caption', '')}]({fig['path']})")
        for dia in card.get("diagrams") or []:
            if isinstance(dia, dict) and dia.get("mermaid"):
                block = f"```mermaid\n{dia['mermaid'].strip()}\n```"
                if dia.get("caption"):
                    block += f"\n\n*{dia['caption']}*"
                blocks.append(block)
    return "\n\n".join(blocks)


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


def build_ir_from_cards(cards_dir: Path, out_dir: Path, *, routing_config=None,
                        refs: Path | None = None,
                        project: ProjectConfig | None = None) -> IRBook:
    """카드 JSON 폴더(`*_card.json`) → IR. `<out_dir>/render/ir/`에 쓰고 IRBook을 돌려준다."""
    cards_dir = Path(cards_dir)
    config = routing_config or DEFAULT_ROUTING
    files = sorted(cards_dir.glob("*_card.json"), key=lambda p: p.name)
    parts_in: dict[str, dict[str, str]] = {}
    for pk, pfiles in bucket_cards(files, config).items():
        for pid, group in group_by_parent(pfiles).items():
            cards = [load_card(g) for g in group]
            _, md = render_group_md(pid, cards)
            formal = render_formal_blocks(cards[0])  # F32 — 웹북 export와 같은 자리(본문 뒤)
            if formal:
                md = md.rstrip() + "\n\n" + formal + "\n"
            visuals = _card_visuals_md(cards)
            if visuals:
                md = md.rstrip("\n") + "\n\n" + visuals + "\n"
            parts_in.setdefault(pk, {})[pid] = md
    title, front, roman, proj_entries = _project_meta(project)
    entries = [(f"cards/{f.name}", f.read_bytes()) for f in files]
    entries += _common_inputs(routing_config, refs) + proj_entries
    book = _assemble(parts_in, config, title=title, front_matter=front,
                     source_hash=_source_hash(entries), forced_roman=roman)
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
        cid = _heading(md)[0] or f.stem.split(". ", 1)[0]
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
    book = _assemble(parts_in, config, title=title, front_matter=front,
                     source_hash=_source_hash(entries), forced_roman=roman)
    book.write(out_dir)
    return book
