"""검토 산출물 파일 이름 (v1.14, V-108) — 도메인마다 따로 쓰고, 옛 이름도 읽는다. LLM 호출 0회."""
from __future__ import annotations

import json
from pathlib import Path

REVISION_LOG = "revision_log.jsonl"
_LEGACY_REVISION_LOG = "revision_log.json"
_LEGACY_REVIEW = "domain_review.json"


def domain_review_path(out_dir: Path | str, domain: str) -> Path:
    return Path(out_dir) / f"domain_review_{domain}.json"


def find_domain_review(out_dir: Path | str, domain: str) -> Path | None:
    """새 이름(`domain_review_<도메인>.json`), 없으면 옛 `domain_review.json`, 둘 다 없으면 None."""
    for p in (domain_review_path(out_dir, domain), Path(out_dir) / _LEGACY_REVIEW):
        if p.is_file():
            return p
    return None


def revision_log_files(out_dir: Path | str) -> list[Path]:
    """있는 변경 이력 파일 — 옛 `revision_log.json`(있으면) 다음 새 `revision_log.jsonl`."""
    return [p for p in (Path(out_dir) / _LEGACY_REVISION_LOG, Path(out_dir) / REVISION_LOG)
            if p.is_file()]


def read_revision_log(out_dir: Path | str) -> list[dict]:
    """변경 이력 항목 전부. 한 줄에 JSON 하나(jsonl)와 옛 꼴(JSON 목록·객체 하나) 모두 받는다."""
    out: list[dict] = []
    for p in revision_log_files(out_dir):
        text = p.read_text(encoding="utf-8").strip()
        if not text:
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, list):
            out += [e for e in data if isinstance(e, dict)]
        elif isinstance(data, dict):
            out.append(data)
        else:
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(e, dict):
                    out.append(e)
    return out
