"""문서 메타(날짜·지은이) — 책 PDF·DOCX 문서 정보 칸 (검증 V-13).

날짜는 입력에서만 온다(결정성 G13 — 벽시계·파일 시각 금지, 가짜 고정값 금지):

1. 환경 변수 `SOURCE_DATE_EPOCH`(초) — 재현 빌드 관례
2. 표지 설계(`--cover`)의 `date`(「2026」·「2026. 11」·「2026-11-25」·「2026년 3월」 꼴)
3. 승인된 기획서 도장 `plan/approval.json`의 `at`(사용자가 승인한 시각)
4. 셋 다 없으면 **날짜 없음** — 문서 정보에 날짜 칸을 두지 않는다

지은이는 표지 설계의 `authors`, 없으면 `institutions`(「 · 」로 이음). 없으면 빈 글(칸을 두지 않음).
LLM 0회.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_DATE_RE = re.compile(r"(\d{4})(?:\s*[.\-/년]\s*(\d{1,2}))?(?:\s*[.\-/월]\s*(\d{1,2}))?")


@dataclass(frozen=True)
class DocMeta:
    author: str = ""
    date: datetime | None = None
    date_source: str = ""  # SOURCE_DATE_EPOCH | cover | plan | ""

    def line(self) -> str:
        """렌더 보고 한 줄."""
        when = (f"{self.date.date().isoformat()}({self.date_source})" if self.date
                else "없음(입력에 발행일 없음 — 표지 date 또는 SOURCE_DATE_EPOCH로 지정)")
        return f"문서 정보: 날짜 {when} · 지은이 {self.author or '없음(표지 authors·institutions로 지정)'}"


def source_date_epoch() -> datetime | None:
    """`SOURCE_DATE_EPOCH`(정수 초)가 있으면 그 시각(UTC)."""
    sde = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    return datetime.fromtimestamp(int(sde), tz=timezone.utc) if sde.isdigit() else None


def parse_date_text(text) -> datetime | None:
    """표지 날짜 글 → 날짜(UTC 0시). 해만 있으면 1월 1일, 달까지면 1일. 읽지 못하면 None."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        text = str(int(text))
    if not isinstance(text, str):
        return None
    m = _DATE_RE.search(text)
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1)
    try:
        return datetime(year, month, day, tzinfo=timezone.utc)
    except ValueError:
        return None


def _plan_date(doc_dir: Path) -> datetime | None:
    try:
        data = json.loads((Path(doc_dir) / "plan" / "approval.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    at = data.get("at") if isinstance(data, dict) else None
    if not isinstance(at, str):
        return None
    try:
        dt = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _names(value) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()]


def resolve_doc_meta(*, cover: dict | None = None, doc_dir: Path | str | None = None) -> DocMeta:
    """표지 설계(dict)·문서 폴더(기획서 승인 도장) → 문서 메타. 위 모듈 설명의 순서."""
    cover = cover or {}
    author = " · ".join(_names(cover.get("authors")) or _names(cover.get("institutions")))
    sde = source_date_epoch()
    if sde is not None:
        return DocMeta(author, sde, "SOURCE_DATE_EPOCH")
    when = parse_date_text(cover.get("date"))
    if when is not None:
        return DocMeta(author, when, "cover")
    if doc_dir is not None:
        when = _plan_date(Path(doc_dir))
        if when is not None:
            return DocMeta(author, when, "plan")
    return DocMeta(author)


__all__ = ["DocMeta", "parse_date_text", "resolve_doc_meta", "source_date_epoch"]
