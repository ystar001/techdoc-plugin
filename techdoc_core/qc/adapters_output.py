"""출력 어댑터 — 웹북 HTML 폴더를 출력 모델로 (v1.12-b3, F74 ②).

쪽마다 `<main>`만 읽는다(표지는 `<main class="cover…">`, 본문 쪽은 `<main class="article">`).
`<main>`이 없는 쪽(목차)은 `<body>`. 사이드바·머리·스크립트는 본문이 아니므로 스캔하지 않는다.
결정론적 — 쪽은 상대 경로 순으로 정렬한다.
"""
from __future__ import annotations

import html as _html
import re
from pathlib import Path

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


def build_output_model(webbook_dir: Path, exclude: tuple = ()) -> OutputModel:
    root = Path(webbook_dir)
    if not root.is_dir():
        return OutputModel()
    files = frozenset(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    pages: list[OutputPage] = []
    # exclude: 폴더 접두어(예 "render/") — 웹북이 다른 산출물과 같은 폴더에 있을 때 그것들은 쪽이 아니다
    for rel in sorted(f for f in files if f.lower().endswith((".html", ".htm"))
                      and not f.startswith(exclude)):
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
    return OutputModel(pages=tuple(pages), files=files)
