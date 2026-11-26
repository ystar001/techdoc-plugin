"""출력 어댑터 — 웹북 HTML 폴더를 출력 모델로 (v1.12-b3, F74 ②).

쪽마다 `<main>`만 읽는다(표지는 `<main class="cover…">`, 본문 쪽은 `<main class="article">`).
`<main>`이 없는 쪽(목차)은 `<body>`. 사이드바·머리·스크립트는 본문이 아니므로 스캔하지 않는다.
결정론적 — 쪽은 상대 경로 순으로 정렬한다.
웹북 폴더에 웹 그림 글자 실측 보고(`figure_report.json`, `render --webbook --measure`)가 있으면 같이
싣는다(v1.12-c5 — 게이트 PLG-FIG-web_min_text, V80 계열의 화면 측).
웹북 밖 출력 글도 싣는다(v1.12-e3, F94 — V93·V94): 표지 설계 파일(`cover.json`)의 글 필드와
추가 출력 글(`extra.terms.extra_texts` 글롭 — 텍스트로 내보낸 글). 웹북이 없어도 실린다.
덱은 `build_deck_model`이 덱 IR(`<out>/render/deck/deck.json`)을 직접 읽는다(v1.12-h4 — V96·V97·V98, V93~V95 덱 층).
"""
from __future__ import annotations

import html as _html
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote

from techdoc_core.qc.model import DeckOutput, OutputModel, OutputPage, TreeFile

__all__ = ["DeckOutput", "OutputModel", "OutputPage", "build_deck_model", "build_output_model",
           "glob_extra_texts", "html_to_text", "read_cover_texts"]

_MAIN = re.compile(r"<main\b[^>]*>(.*)</main>", re.S | re.I)
_BODY = re.compile(r"<body\b[^>]*>(.*)</body>", re.S | re.I)
_TITLE = re.compile(r"<title\b[^>]*>(.*?)</title>", re.S | re.I)
_ID = re.compile(r"""\b(?:id|name)\s*=\s*["']([^"']+)["']""", re.I)
_DROP = re.compile(r"<(script|style)\b.*?</\1\s*>", re.S | re.I)
_BREAK = re.compile(r"<br\s*/?>|</(?:p|li|tr|div|h[1-6]|pre|blockquote|section|figure|table)\s*>",
                    re.I)
# `<` 뒤가 글자·`/`·`!`일 때만 태그 — 수식의 `d < 1.0`은 글이다(브라우저도 그렇게 읽는다)
_TAG = re.compile(r"<[A-Za-z/!][^>]*>")


def html_to_text(fragment: str) -> str:
    """태그를 걷고 엔티티를 푼 글 — 줄바꿈(br·블록 끝)은 개행으로."""
    s = _DROP.sub("", fragment)
    s = _BREAK.sub("\n", s)
    return _html.unescape(_TAG.sub("", s)).strip()


# ── 본문 밖 블록 (v1.12-e3, V93·V94) ──
# 탐색(nav·aside·footer·경로·쪽 넘김)·쪽 안 목차(toc-rail)·남의 글(절 끝 인용 목록 cite-list·참고문헌 목록
# ref-list/references·발췌 ref-excerpt). 중첩 div가 있어 같은 태그 깊이를 세며 들어낸다. 클래스 낱말은
# 앞뒤가 글자·붙임표가 아닐 것(references-intro는 아님), 속성 이름은 정확히 class(data-class는 아님).
NONBODY_CLASSES = ("toc-rail", "toc-sticky", "breadcrumb", "pager", "page-foot", "cite-list",
                   "cite-list-items", "ref-list", "references", "ref-excerpt")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_NONBODY_OPEN = re.compile(
    r"<(nav|aside|footer)\b[^>]*?(/?)>"
    r"|<(div|details|ol|ul|section)\b[^>]*?(?<![\w-])class\s*=\s*[\"'][^\"']*?(?<![\w-])(?:"
    + "|".join(NONBODY_CLASSES) + r")(?![\w-])[^\"']*[\"'][^>]*?(/?)>", re.I)


def drop_nonbody(html: str, warnings: list[str] | None = None, where: str = "") -> str:
    """본문 밖 블록을 짝 닫는 태그까지 들어낸다. 주석은 먼저 걷는다. 스스로 닫는 태그(`<div …/>`)는 그 태그만.
    짝 닫는 태그가 없으면(깨진 HTML) 글을 쪽 끝까지 지우지 않고 **여는 태그만** 빼고 `warnings`에 한 줄."""
    html = _COMMENT.sub("", html)
    out: list[str] = []
    i = 0
    while True:
        m = _NONBODY_OPEN.search(html, i)
        if m is None:
            out.append(html[i:])
            return "".join(out)
        out.append(html[i:m.start()])
        tag = (m.group(1) or m.group(3)).lower()
        if m.group(2) or m.group(4):  # <div class="toc-rail"/> — 내용 없음
            out.append("\n")
            i = m.end()
            continue
        rx = re.compile(rf"<(/?){tag}\b[^>]*?(/?)>", re.I)
        depth, j = 1, m.end()
        while depth:
            t = rx.search(html, j)
            if t is None:
                break
            if not t.group(2):  # 스스로 닫는 같은 태그는 깊이를 바꾸지 않는다
                depth += -1 if t.group(1) else 1
            j = t.end()
        if depth:
            if warnings is not None:
                warnings.append(f"웹북 {where}: 본문 밖 블록 {m.group(0)[:60]}의 닫는 태그 없음 — "
                                "여는 태그만 빼고 뒤 글은 본문으로 읽음(V93·V94)")
            out.append("\n")
            i = m.end()
            continue
        out.append("\n")
        i = j


_HREF = re.compile(r"""\bhref\s*=\s*["']([^"']*)["']""", re.I)
_ROOTS = ("index.html", "contents.html")


def _reachable(root: Path, files: frozenset) -> set:
    """웹북 자기 쪽 — 표지·목차에서 (사이드바·본문 링크로) 닿는 html. 같은 폴더의 단일파일 보고서·
    wiki·notion·dist 등 다른 산출물 html은 웹북 링크가 가리키지 않으므로 빠진다."""
    seen: set = set()
    todo = [r for r in _ROOTS if r in files]
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        seen.add(rel)
        try:
            raw = (root / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for href in _HREF.findall(_DROP.sub("", raw)):
            href = _html.unescape(href).strip()
            if not href or re.match(r"^(?:[a-z][a-z0-9+.\-]*:|//|#)", href, re.I):
                continue
            path = unquote(href.partition("#")[0].partition("?")[0])
            if not path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), path))
            if target in files and target.lower().endswith((".html", ".htm")):
                todo.append(target)
    return seen


# 표지 설계(`webbook_cover.SPEC_KEYS`)에서 독자에게 보이는 글 필드 — 순서 고정(결정성)
COVER_TEXT_KEYS = ("title", "eyebrow", "subtitle", "tagline", "authors", "institutions", "date",
                   "edition", "version")


def read_cover_texts(path: Path | None, errors: list[str] | None = None) -> tuple[tuple[str, str], ...]:
    """표지 설계 파일(JSON·YAML)의 글 필드 [(필드, 글)] — 목록 값은 항목마다(`authors[0]`).
    path가 None이면 빈 튜플. 지정한 파일이 없거나 깨졌으면 빈 튜플 + `errors`에 한 줄(조용히 건너뛰지 않음)."""
    if path is None:
        return ()
    if not Path(path).is_file():
        if errors is not None:
            errors.append(f"표지 설계 파일이 없음 — {path} (V93·V94 표지 글 대조 못 함)")
        return ()
    try:
        text = Path(path).read_text(encoding="utf-8")
        if Path(path).suffix.lower() in (".yaml", ".yml"):
            import yaml

            data = yaml.safe_load(text) or {}
        else:
            data = json.loads(text)
    except Exception as e:  # JSON·YAML·인코딩 오류 모두 같은 안내
        if errors is not None:
            errors.append(f"표지 설계 파일을 읽지 못함 — {path}: {type(e).__name__} (V93·V94 표지 글 대조 못 함)")
        return ()
    if not isinstance(data, dict):
        if errors is not None:
            errors.append(f"표지 설계 파일이 표(dict)가 아님 — {path}")
        return ()
    out: list[tuple[str, str]] = []
    for k in COVER_TEXT_KEYS:
        v = data.get(k)
        if isinstance(v, str) and v.strip():
            out.append((k, v))
        elif isinstance(v, list):
            out += [(f"{k}[{i}]", str(x)) for i, x in enumerate(v) if str(x).strip()]
    return tuple(out)


def glob_extra_texts(root: Path, patterns) -> tuple[TreeFile, ...]:
    """프로젝트 루트 기준 글롭들에 걸린 글 파일 — 상대 경로 순(결정성), 같은 파일은 한 번."""
    seen: dict[str, Path] = {}
    for pat in patterns or ():
        for p in Path(root).glob(str(pat)):
            if p.is_file():
                rel = p.relative_to(root).as_posix() if p.is_relative_to(root) else p.as_posix()
                seen.setdefault(rel, p)
    out = []
    for rel in sorted(seen):
        try:
            out.append(TreeFile(rel, seen[rel].read_text(encoding="utf-8")))
        except (UnicodeDecodeError, OSError):
            continue
    return tuple(out)


def build_output_model(webbook_dir: Path | None, reachable: bool = False, *,
                       cover: Path | None = None, extra_texts: tuple = (),
                       errors: list[str] | None = None) -> OutputModel:
    """reachable=True면 표지·목차에서 링크로 닿는 쪽만 읽는다(웹북이 다른 산출물과 한 폴더에 있을 때).
    표지(index.html)가 없으면 폴더의 html 전부. `cover`(표지 설계 파일)·`extra_texts`(TreeFile)는
    웹북이 없어도 싣는다(V93·V94, F94). 표지 설계 파일 오류는 `errors`에."""
    cover_texts = read_cover_texts(cover, errors)
    cover_name = Path(cover).name if cover is not None else "cover.json"
    root = Path(webbook_dir) if webbook_dir is not None else None
    if root is None or not root.is_dir():
        return OutputModel(cover_texts=cover_texts, cover_name=cover_name,
                           extra_texts=tuple(extra_texts))
    files = frozenset(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    pages: list[OutputPage] = []
    only = _reachable(root, files) if reachable and "index.html" in files else None
    for rel in sorted(f for f in files if f.lower().endswith((".html", ".htm"))
                      and (only is None or f in only)):
        try:
            raw = (root / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        m = _MAIN.search(raw) or _BODY.search(raw)
        main = _DROP.sub("", m.group(1) if m else raw)  # script·style은 본문이 아니다
        if errors is not None:  # 깨진 본문 밖 블록 경고만(들어내기는 게이트가 다시 한다)
            drop_nonbody(main, errors, rel)
        t = _TITLE.search(raw)
        pages.append(OutputPage(
            url=rel,
            title=_html.unescape(_TAG.sub("", t.group(1))).strip() if t else "",
            main_html=main,
            main_text=html_to_text(main),
            ids=frozenset(_ID.findall(raw)),
        ))
    return OutputModel(pages=tuple(pages), files=files, figure_report=_figure_report(root),
                       cover_texts=cover_texts, cover_name=cover_name,
                       extra_texts=tuple(extra_texts))


# ── 덱 출력 (v1.12-h4, E23-1 — V96·V97·V98, V93~V95 덱 층) ──

DECK_IR_NAME = "deck.json"


def _read_text(p: Path, errors: list[str], show: str) -> str | None:
    try:
        return p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        errors.append(f"덱 원고 {show} — {type(e).__name__}")
        return None


def _ir_book_sources(out_dir: Path, edition: str | None,
                     errors: list[str]) -> tuple[list[str], list[str]] | None:
    """TechDoc 덱의 원고 — 그 판의 책 IR md(`render/ir/book.json`의 장 파일, 판이면
    `editions/<판>/<장 파일 상대 경로>` — `plan.trace.edition_md_path`, 판 md가 없는 장은 원본 md). 책 IR이 없으면 None."""
    from techdoc_core.plan.trace import IR_DIR, edition_md_path

    ir_dir = out_dir / IR_DIR
    book = ir_dir / "book.json"
    if not book.is_file():
        return None
    try:
        data = json.loads(book.read_bytes().decode("utf-8"))
        files = [str(c["file"]) for p in data.get("parts") or [] for c in p.get("chapters") or []]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        errors.append(f"{IR_DIR.as_posix()}/book.json — {type(e).__name__} (V96 원고 못 읽음)")
        return [], []
    texts, shown = [], []
    for f in files:
        p = ir_dir / f
        if edition:
            ep = edition_md_path(out_dir, edition, f)
            if ep.is_file():
                p = ep
        rel = p.relative_to(out_dir).as_posix() if p.is_relative_to(out_dir) else p.as_posix()
        t = _read_text(p, errors, rel)
        if t is not None:
            texts.append(t)
            shown.append(rel)
    return texts, shown


def _glob_sources(sources: dict, bases: list[Path], errors: list[str]) -> tuple[list[str], list[str]]:
    """설정 원고 경로·글롭(덱 IR `sources` 또는 deck.yaml) — 경로마다 처음 파일이 있는 기준 폴더에서 푼다."""
    import glob as _glob

    texts, shown = [], []
    for key in sources:
        for pat in sources[key] if isinstance(sources[key], list) else [sources[key]]:
            hits: list[Path] = []
            for base in bases:
                full = pat if Path(pat).is_absolute() else str(base / pat)
                hits = [Path(h) for h in sorted(_glob.glob(full, recursive=True)) if Path(h).is_file()]
                if hits:
                    break
            if not hits:
                errors.append(f"덱 원고 없음 — {key}: {pat} (V96 대조에서 빠짐)")
            for h in hits:
                t = _read_text(h, errors, h.name)
                if t is not None:
                    texts.append(t)
                    shown.append(Path(pat).as_posix() if not _glob.has_magic(pat) else h.name)
    return texts, shown


def build_deck_model(deck_dir: Path | None, *, out_dir: Path | None = None,
                     config: Path | None = None, errors: list[str] | None = None) -> OutputModel:
    """덱 폴더(`<out>/render/deck`)의 덱 IR → 덱 출력만 실은 출력 모델(`OutputModel.deck`).

    - 슬라이드: `deck.json`. 없고 설정 `config`(deck.yaml — 껍데기 사용)가 있으면 설계 파일에서 덱 IR을 만든다.
      둘 다 없으면 `deck` None(대상 없음).
    - 수치 대조 원고: `out_dir`에 책 IR이 있으면 **그 판의 IR md**(TechDoc 덱), 없으면 설정 `sources` 글롭
      (deck.yaml 폴더 기준, 덱 IR만 있으면 IR이 적은 기준 `sources_base` — 없는 옛 IR은 덱 폴더·출력 폴더 차례).
      못 찾은 원고는 `errors`에 한 줄(끝에서 한 번만 싣는다).
    - 넘침 보고 `overflow_report.json`(덱 폴더)과 지금 덱 IR 지문을 싣는다(V97)."""
    from techdoc_core.deck.checks import ir_digest, read_overflow_report

    errs: list[str] = []
    deck_dir = Path(deck_dir) if deck_dir is not None else None
    ir_path = deck_dir / DECK_IR_NAME if deck_dir is not None else None
    data: dict | None = None
    digest = ""
    cfg = None
    if config is not None and Path(config).is_file():
        import warnings

        from techdoc_core.deck.spec import DeckSpecError, load_deck_config

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                cfg = load_deck_config(config)
        except DeckSpecError as e:
            errs.append(f"덱 설정 {Path(config).name} — {e}")
    elif config is not None:
        errs.append(f"덱 설정 파일이 없음 — {config}")
    if ir_path is not None and ir_path.is_file():
        try:
            raw = ir_path.read_bytes()
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("slides"), list):
                raise ValueError("slides 목록이 없음")
            digest = ir_digest(raw)
        except (OSError, ValueError) as e:
            errs.append(f"덱 IR {DECK_IR_NAME} — {type(e).__name__}: {e}")
            data = None
        where = DECK_IR_NAME
    elif cfg is not None:
        import warnings

        from techdoc_core.deck.ir import build_deck_ir, deck_ir_bytes, set_sources_base
        from techdoc_core.deck.spec import DeckSpecError, load_specs

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ir = build_deck_ir(cfg, load_specs(cfg))
            if deck_dir is not None:  # deck_build --report-dir가 잰 지문과 같은 바이트
                set_sources_base(ir, deck_dir)
            data = ir.to_dict()
            digest = ir_digest(deck_ir_bytes(ir))
        except (DeckSpecError, OSError) as e:
            errs.append(f"덱 설계 파일 — {e}")
        where = Path(config).name
    if data is None:
        if errors is not None:
            errors.extend(errs)
        return OutputModel()
    slides = tuple(s for s in data["slides"] if isinstance(s, dict))
    found = _ir_book_sources(Path(out_dir), data.get("edition"), errs) if out_dir is not None else None
    if found is not None:
        kind = "IR md"
        texts, shown = found
    elif cfg is not None:
        from techdoc_core.deck.ir import resolve_sources

        kind = "sources"
        texts, shown = _glob_sources(resolve_sources(cfg), [cfg.base_dir], errs)
    else:
        kind = "sources"
        base = data.get("sources_base")
        if isinstance(base, str) and deck_dir is not None:
            bases = [deck_dir / base]  # IR이 적은 기준(설정 폴더) 하나 — 덱 IR 폴더에서 본 상대 경로
        else:  # 기준을 싣지 않은 옛 IR — 덱 폴더, 그다음 출력 폴더에서 차례로 찾는다
            bases = [b for b in (deck_dir, Path(out_dir) if out_dir is not None else None) if b is not None]
        texts, shown = _glob_sources(data.get("sources") or {}, bases, errs)
    skip = data.get("numcheck_skip_types") or (cfg.numcheck_skip_types if cfg is not None else [])
    if errors is not None:
        errors.extend(errs)
    deck = DeckOutput(
        path=where, slides=slides,
        source_text="\n".join(texts) if shown else None,
        source_files=tuple(shown), source_kind=kind, skip_types=tuple(str(t) for t in skip),
        overflow=read_overflow_report(deck_dir) if deck_dir is not None else None,
        ir_digest=digest, errors=tuple(errs))
    return OutputModel(deck=deck)


def _figure_report(root: Path) -> dict | None:
    """웹 그림 글자 실측 보고(figure_report.json) — 없으면 None, 깨졌으면 {"_error": 까닭}."""
    from techdoc_core.render.measure import REPORT_NAME

    path = root / REPORT_NAME
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        return {"_error": f"{type(e).__name__}: {e}"}
    return data if isinstance(data, dict) else {"_error": "보고서가 표(dict)가 아님"}
