"""출력 어댑터 — 웹북 HTML 폴더를 출력 모델로 (v1.12-b3, F74 ②).

쪽마다 `<main>`만 읽는다(표지는 `<main class="cover…">`, 본문 쪽은 `<main class="article">`).
`<main>`이 없는 쪽(목차)은 `<body>`. 사이드바·머리·스크립트는 본문이 아니므로 스캔하지 않는다.
결정론적 — 쪽은 상대 경로 순으로 정렬한다.
웹북 폴더에 웹 그림 글자 실측 보고(`figure_report.json`, `render --webbook --measure`)가 있으면 같이
싣는다(v1.12-c5 — 게이트 PLG-FIG-web_min_text, V80 계열의 화면 측).
"""
from __future__ import annotations

import html as _html
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote

from techdoc_core.qc.model import OutputModel, OutputPage

__all__ = ["OutputModel", "OutputPage", "build_output_model", "html_to_text"]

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


def build_output_model(webbook_dir: Path, reachable: bool = False) -> OutputModel:
    """reachable=True면 표지·목차에서 링크로 닿는 쪽만 읽는다(웹북이 다른 산출물과 한 폴더에 있을 때).
    표지(index.html)가 없으면 폴더의 html 전부."""
    root = Path(webbook_dir)
    if not root.is_dir():
        return OutputModel()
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
        t = _TITLE.search(raw)
        pages.append(OutputPage(
            url=rel,
            title=_html.unescape(_TAG.sub("", t.group(1))).strip() if t else "",
            main_html=main,
            main_text=html_to_text(main),
            ids=frozenset(_ID.findall(raw)),
        ))
    return OutputModel(pages=tuple(pages), files=files, figure_report=_figure_report(root))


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
