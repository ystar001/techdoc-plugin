"""Plan H (F16) — KeyRef·카드에서 약어·용어 자동 추출.

자식 OpenFieldCrops/scripts/extract_glossary.py 를 plugin 맥락으로 적응 이식.
정규식·페어 추출 로직은 LLM 호출 0회·결정론적이다.

오케스트레이션:
  extract_from_output(output_dir) -> dict[str, str]   # outline.glossary 용 flat dict
  inject_into_outline(outline_path, glossary)          # 빈 glossary 슬롯 채움
  main(argv) -> int                                    # CLI (--output <dir>)

산출(선택):
  <output>/glossary.json
  <output>/abbreviations.json
  <output>/glossary_review.md
"""

from __future__ import annotations

import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Windows cp949 콘솔 안전화
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# 카드 본문 추출 (self-model 0.2.0 sections[*].body + standard blocks 모두 robust)
# ---------------------------------------------------------------------------

_BODY_KEYS = ("body", "narrative", "content")  # 본문 카드 3 변형


def extract_card_text(card: dict) -> str:
    """카드의 모든 본문 텍스트를 한 문자열로 모은다. schema 변형 무관.

    지원 layout:
      - self-model 0.2.0:  {"sections": {"sec1": {"body": ...}}} 또는 {"sec1": "본문"}
      - standard:          {"blocks": {...}} / sections[*].blocks (list of dicts)
    """
    chunks: list[str] = []

    def _drain_section(sec_value) -> None:
        # sec_value 가 str 직접인 경우
        if isinstance(sec_value, str):
            if sec_value.strip():
                chunks.append(sec_value)
            return
        if not isinstance(sec_value, dict):
            return
        for key in _BODY_KEYS:
            value = sec_value.get(key)
            if isinstance(value, str) and value.strip():
                chunks.append(value)
        # blocks 변형 (list of dicts) — 텍스트 필드 평탄화
        blocks = sec_value.get("blocks")
        if isinstance(blocks, list):
            for block in blocks:
                if isinstance(block, dict):
                    for v in block.values():
                        if isinstance(v, str) and v.strip():
                            chunks.append(v)

    secs = card.get("sections")
    if isinstance(secs, dict):
        for sec_value in secs.values():
            _drain_section(sec_value)

    # standard layout: card-level blocks dict (e.g. {"blocks": {"overview": "..."}})
    blocks = card.get("blocks")
    if isinstance(blocks, dict):
        for v in blocks.values():
            if isinstance(v, str) and v.strip():
                chunks.append(v)
            elif isinstance(v, dict):
                _drain_section(v)
    elif isinstance(blocks, list):
        for block in blocks:
            if isinstance(block, dict):
                for v in block.values():
                    if isinstance(v, str) and v.strip():
                        chunks.append(v)

    return "\n".join(chunks)


# ---------------------------------------------------------------------------
# 영문 약어 추출·풀이 페어 — techdoc_core.qc.legacy.abbr로 옮김(v1.11-c), 이름은 그대로 내보냄
# ---------------------------------------------------------------------------

from techdoc_core.qc.legacy.abbr import (  # noqa: E402, F401
    _ABBR_BLACKLIST,
    _ABBR_GROUP,
    _ABBR_RE,
    _ABBR_TOKEN_RE,
    _KO_PARTICLE_RE,
    _PAIR_RE_E_ABBR,
    _PAIR_RE_K_ABBR,
    _PAIR_RE_KE_ABBR,
    _looks_like_abbr,
    _strip_particle,
    find_abbreviations,
    find_explanation_pairs,
)

# ---------------------------------------------------------------------------
# reference_list / KeyRef institution 필드에서 기관명·풀이 추출
# ---------------------------------------------------------------------------

# institution 필드는 보통 "미국 농무부 자연자원보전국 (USDA NRCS)" 형식
_INST_RE = re.compile(r"^(.+?)\s*\(([A-Z][A-Z0-9 \-]+)\)\s*$")


def extract_institution_pairs(refs: list[dict]) -> list[dict]:
    """reference_list.json 또는 KeyRef frontmatter의 institution 필드에서 풀이 페어 추출."""
    pairs: list[dict] = []
    for ref in refs:
        inst = (ref.get("institution") or "").strip()
        if not inst:
            continue
        m = _INST_RE.match(inst)
        if not m:
            continue
        korean_or_english = m.group(1).strip()
        abbr_field = m.group(2).strip()
        # "USDA NRCS" 같이 여러 약어가 들어있으면 각각 분리
        for abbr in abbr_field.split():
            if not abbr.isupper() or len(abbr) < 2:
                continue
            # 한글이 포함되면 korean 슬롯, 아니면 english 슬롯
            if re.search(r"[가-힣]", korean_or_english):
                pairs.append({"abbr": abbr, "korean": korean_or_english, "english": ""})
            else:
                pairs.append({"abbr": abbr, "korean": "", "english": korean_or_english})
    return pairs


# ---------------------------------------------------------------------------
# standard_form 결정 (빈도 1위 변형)
# ---------------------------------------------------------------------------

def decide_standard_form(pairs: list[dict]) -> dict[str, dict]:
    """약어별 standard_form 결정 — 빈도 1위 (korean, english) 페어 채택.

    자식 reference 구현 parity용 공개 API. 현재 오케스트레이션은
    build_glossary_dict가 동일 tiebreak를 inline 처리하므로 직접 호출하지 않는다.
    """
    by_abbr: dict[str, Counter] = defaultdict(Counter)
    for p in pairs:
        key = (p.get("korean", ""), p.get("english", ""))
        by_abbr[p["abbr"]][key] += 1
    result: dict[str, dict] = {}
    for abbr, counter in by_abbr.items():
        # 빈도 1위 페어 중 정보량 많은 것 (korean + english 모두 있는 것 우선)
        top = sorted(
            counter.items(),
            key=lambda kv: (-kv[1], -(bool(kv[0][0]) + bool(kv[0][1]))),
        )[0][0]
        result[abbr] = {"korean": top[0], "english": top[1]}
    return result


# ---------------------------------------------------------------------------
# Glossary dict 빌드
# ---------------------------------------------------------------------------

def build_glossary_dict(pairs: list[dict], abbr_counts: Counter) -> dict:
    """약어·용어 통합 dict 생성. standard_form + variants + frequency.

    키는 약어(abbr). 값은 {standard_form, variants, frequency} 구조.
    """
    by_abbr: dict[str, Counter] = defaultdict(Counter)
    for p in pairs:
        key = (p.get("korean", ""), p.get("english", ""))
        by_abbr[p["abbr"]][key] += 1
    result: dict = {}
    all_abbrs = set(abbr_counts) | set(by_abbr)
    for abbr in all_abbrs:
        variants_counter = by_abbr.get(abbr, Counter())
        # decide_standard_form과 동일 타이브레이크 (정보량 많은 쪽 우선)
        variants_sorted = sorted(
            variants_counter.items(),
            key=lambda kv: (-kv[1], -(bool(kv[0][0]) + bool(kv[0][1]))),
        )
        if variants_sorted:
            top_key, _ = variants_sorted[0]
            standard = {"korean": top_key[0], "english": top_key[1]}
        else:
            standard = {"korean": "", "english": ""}
        variants_list = [
            {"korean": k[0], "english": k[1], "count": c}
            for k, c in variants_sorted
        ]
        result[abbr] = {
            "standard_form": standard,
            "variants": variants_list,
            "frequency": abbr_counts.get(abbr, 0),
        }
    return result


# ---------------------------------------------------------------------------
# 오케스트레이션: output_dir → flat glossary dict (outline.glossary 용)
# ---------------------------------------------------------------------------

def _glossary_definition(entry: dict) -> str:
    """rich glossary entry → outline.glossary 용 한 줄 정의 문자열."""
    std = entry.get("standard_form", {})
    kor = (std.get("korean") or "").strip()
    eng = (std.get("english") or "").strip()
    if kor and eng:
        return f"{kor} ({eng})"
    return kor or eng


def build_rich_glossary(output_dir) -> dict:
    """output_dir 의 cards·reference_list 에서 rich glossary dict 빌드.

    반환: {abbr: {standard_form, variants, frequency}} (build_glossary_dict 형식).
    카드 본문 키는 self-model 0.2.0(sections[*].body)·standard(blocks) 모두 robust 처리.
    """
    output_dir = Path(output_dir)
    abbr_counts: Counter = Counter()
    pairs: list[dict] = []

    # 1) 카드 본문 수집
    cards_dir = output_dir / "cards"
    if cards_dir.exists():
        for card_path in sorted(cards_dir.glob("*_card.json")):
            try:
                card = json.loads(card_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            text = extract_card_text(card)
            abbr_counts.update(find_abbreviations(text))
            pairs.extend(find_explanation_pairs(text))

    # 2) reference_list institution 페어
    ref_list_path = output_dir / "reference_list.json"
    if ref_list_path.exists():
        try:
            ref_list = json.loads(ref_list_path.read_text(encoding="utf-8"))
            refs = ref_list.get("refs") or ref_list.get("references") or []
            pairs.extend(extract_institution_pairs(refs))
        except (OSError, json.JSONDecodeError):
            pass

    return build_glossary_dict(pairs, abbr_counts)


def flatten_glossary(rich: dict) -> dict[str, str]:
    """rich glossary dict → outline.glossary 용 flat {abbr: 정의} dict."""
    flat: dict[str, str] = {}
    for abbr, entry in rich.items():
        definition = _glossary_definition(entry)
        if definition:
            flat[abbr] = definition
    return flat


def extract_from_output(output_dir) -> dict[str, str]:
    """output_dir → flat glossary dict (outline.glossary 용). dict[str, str] 에 바로 주입 가능."""
    return flatten_glossary(build_rich_glossary(output_dir))


# ---------------------------------------------------------------------------
# review.md 렌더링 (사용자 spot-check 입력)
# ---------------------------------------------------------------------------

def render_review_markdown(glossary: dict) -> str:
    """spot-check 용 markdown. 분기 후보(변형 2개 이상) 가장 위에 강조."""
    by_branching = sorted(
        glossary.items(),
        key=lambda kv: (-len(kv[1].get("variants", [])), -kv[1].get("frequency", 0)),
    )
    lines: list[str] = [
        "# Glossary spot-check (F16)",
        "",
        "다음 약어들 중 standard_form 이 적절한지 확인하세요. "
        "변형이 여러 개인 경우 가장 빈도 높은 것이 자동 채택됐습니다.",
        "",
        "## 분기 후보 (변형 2개 이상)",
        "",
    ]
    for abbr, entry in by_branching:
        variants = entry.get("variants", [])
        if len(variants) < 2:
            continue
        lines.append(f"### {abbr} (총 등장 {entry['frequency']}회)")
        std = entry["standard_form"]
        lines.append(f"- **standard_form**: `{std['korean']}` / `{std['english']}`")
        lines.append("- variants:")
        for v in variants:
            lines.append(f"  - `{v['korean']}` / `{v['english']}` ({v['count']}회)")
        lines.append("")
    lines.append("## 단일 변형")
    lines.append("")
    for abbr, entry in by_branching:
        if len(entry.get("variants", [])) >= 2:
            continue
        std = entry["standard_form"]
        lines.append(
            f"- {abbr}: `{std['korean']}` / `{std['english']}` ({entry['frequency']}회)"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# outline 주입 (기존 비어있는 glossary 슬롯만 채움)
# ---------------------------------------------------------------------------

from techdoc_core.qc.legacy.doc_metrics import SIDECAR_GLOSSARY  # noqa: E402 — 곁 용어집 이름


def inject_into_sidecar(path, glossary: dict[str, str]) -> int:
    """곁 용어집(`outline_glossary.json`, `{용어: 뜻}`)에 없는 키만 더한다. 더한 수 반환(키 정렬로 결정적)."""
    path = Path(path)
    try:
        existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        existing = {}
    if not isinstance(existing, dict):
        existing = {}
    added = 0
    for key, val in glossary.items():
        if key not in existing or not str(existing.get(key) or "").strip():
            existing[key] = val
            added += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return added


def inject_into_outline(outline_path, glossary: dict[str, str]) -> int:
    """draft_outline.json 의 glossary 필드에 추출 glossary 를 주입.

    기존 glossary 에 없는 키만 추가(사용자 수동 항목 보존). 추가된 항목 수 반환.
    파일 부재·깨진 JSON이면 -1 반환(크래시 대신 보고).
    """
    outline_path = Path(outline_path)
    try:
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"[extract_glossary] outline 읽기 실패 ({outline_path}): {e}", file=sys.stderr)
        return -1
    existing = outline.get("glossary")
    if not isinstance(existing, dict):
        existing = {}
    added = 0
    for key, val in glossary.items():
        if key not in existing or not str(existing.get(key) or "").strip():
            existing[key] = val
            added += 1
    outline["glossary"] = existing
    outline_path.write_text(
        json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return added


# ---------------------------------------------------------------------------
# 용어 대장 초안 (v1.12-e2, F94 부분 대응) — 후보와 증거만. 확정(핵심어·버린 말)은 사람 또는 Claude 지시문
# ---------------------------------------------------------------------------

TERMS_DRAFT_FILE = "terms_draft.yaml"
_PLACEHOLDER = "(뜻 미확정 — 확정 필요)"
_HANGUL = "가-힣"
_PAREN_PAIR_RE = re.compile(rf"(?<![{_HANGUL}])([{_HANGUL}]{{1,12}})\(([{_HANGUL}]{{1,12}})\)")
_SPACED_RUN_RE = re.compile(rf"(?<![{_HANGUL}])[{_HANGUL}]+(?: [{_HANGUL}]+)+")
_BOLD_DEF_RE = re.compile(
    r"\*\*([^*\n]{1,30}?)\*\*[ \t]*(?:[:\uff1a][ \t]*|(?:이란|란|은|는)(?=[ \t]))([^\n]*)")
_HEAD_DEF_RE = re.compile(r"^#{1,6}[ \t]+(.+?)(?:이란|란|의 정의)\??[ \t]*$", re.MULTILINE)
_TRAIL_PARTICLE_RE = re.compile(r"(?:으로|에서|에는|와의|은|는|이|가|을|를|의|에|와|과|도|로)$")


def _load_cards(output_dir: Path) -> list[tuple[str, str]]:
    """(카드 이름, 본문) — 이름순. 읽을 수 없는 카드는 건너뛴다."""
    cards_dir = Path(output_dir) / "cards"
    out: list[tuple[str, str]] = []
    if cards_dir.exists():
        for p in sorted(cards_dir.glob("*_card.json")):
            try:
                card = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            out.append((p.name.removesuffix("_card.json"), extract_card_text(card)))
    return out


def _first_sentence(text: str) -> str:
    """첫 문장(자르기 아님 — 문장 끝에서 끊는다). 끝 마침표·공백은 뺀다."""
    m = re.match(r"(.+?)(?:[.。!?](?:\s|$)|$)", text.strip())
    return (m.group(1) if m else text).strip().rstrip(".。")


def _strip_trail(word: str) -> str:
    s = _TRAIL_PARTICLE_RE.sub("", word)
    return s if len(s) >= 2 else word


def _count(text: str, word: str) -> int:
    return len(re.findall(rf"(?<![{_HANGUL}]){re.escape(word)}", text))


def _pair_candidates(cards: list[tuple[str, str]],
                     extra: list[tuple[str, str, str, str]] | None = None) -> list[dict]:
    """같은 뜻 후보 쌍 — 괄호 병기 `A(B)`, 띄어쓰기만 다른 꼴 `X Y`/`XY`(2~4어절·꼬리 1음절 가능),
    같은 약어를 푼 한글 풀이 쌍(`extra`: (a, b, basis, via)). 붙인 꼴이 본문에 실제 쓰인 때만 낸다.
    어느 쪽이 정본인지는 정하지 않는다."""
    all_text = "\n".join(t for _, t in cards)
    found: dict[tuple[str, str], tuple[str, str]] = {}
    for m in _PAREN_PAIR_RE.finditer(all_text):
        a, b = sorted((m.group(1), m.group(2)))
        if a != b:
            found.setdefault((a, b), ("paren", ""))
    tokens = re.findall(rf"[{_HANGUL}]+", all_text)
    vocab = {_strip_trail(w) for w in tokens} | set(tokens)
    for m in _SPACED_RUN_RE.finditer(all_text):
        words = m.group(0).split(" ")
        for i in range(len(words) - 1):
            for j in range(i + 1, min(i + 4, len(words))):
                heads, tail = words[i:j], words[j]
                if any(len(h) < 2 for h in heads):
                    continue
                stripped = _TRAIL_PARTICLE_RE.sub("", tail)
                for t in {tail, stripped} - {""}:
                    joined = "".join(heads) + t
                    if joined in vocab:
                        spaced = " ".join([*heads, t])
                        found.setdefault(tuple(sorted((spaced, joined))), ("spacing", ""))  # type: ignore[arg-type]
    for a, b, basis, via in extra or []:
        if a != b:
            found.setdefault(tuple(sorted((a, b))), (basis, via))  # type: ignore[arg-type]
    out = []
    for (a, b), (basis, via) in sorted(found.items()):
        counts = {a: _count(all_text, a), b: _count(all_text, b)}
        names = sorted(n for n, t in cards if _count(t, a) or _count(t, b))
        row = {"a": a, "b": b, "basis": basis, "counts": counts, "cards": names}
        if via:
            row["via"] = via
        ca, cb = a.replace(" ", ""), b.replace(" ", "")
        if ca != cb and (ca in cb or cb in ca):
            row["note"] = "같은 뜻이 아닐 수도 있음(상하위 관계 확인)"
        out.append(row)
    return out


def _definition_spots(cards: list[tuple[str, str]]) -> dict[str, dict]:
    """굵게 정의(`**X**은 …`·`**X**: …`)와 정의 표제(`## X란`) 자리 — 먼저 나온 것을 쓴다."""
    spots: dict[str, dict] = {}
    for name, text in cards:
        for m in _BOLD_DEF_RE.finditer(text):
            term = m.group(1).strip()
            meaning = _first_sentence(m.group(2))
            if term and term not in spots:
                spots[term] = {"meaning": meaning or _PLACEHOLDER, "defined_at": name}
        for m in _HEAD_DEF_RE.finditer(text):
            term = m.group(1).strip()
            if not term or term in spots:
                continue
            rest = text[m.end():].lstrip("\n")
            body = next((ln for ln in rest.splitlines() if ln.strip()), "")
            body = "" if body.lstrip().startswith("#") else body
            spots[term] = {"meaning": _first_sentence(body) or _PLACEHOLDER, "defined_at": name}
    return spots


def build_terms_draft(output_dir) -> dict:
    """카드 본문 → `techdoc-terms/1` 꼴 초안(dict). `terms`는 e1 로더가 읽는 꼴, `draft`는 사람이 볼 증거.

    LLM 0회·결정론적(모든 목록 정렬). 버린 말(`rejected`)은 비워 둔다 — 정본을 고르는 것은 사람 또는
    Claude의 확정 단계다.
    """
    from techdoc_core.terms import TERMS_SCHEMA

    output_dir = Path(output_dir)
    cards = _load_cards(output_dir)
    rich = build_rich_glossary(output_dir)
    terms: dict[str, dict] = {}
    abbrs = []
    extra: list[tuple[str, str, str, str]] = []
    for abbr in sorted(rich):
        entry = rich[abbr]
        glosses = sorted({v["korean"] for v in entry.get("variants", []) if v["korean"]})
        meaning = _glossary_definition(entry)
        if len(glosses) >= 2:  # 풀이가 둘 이상이면 하나를 고르지 않는다 — 증거로 남기고 확정을 맡긴다
            meaning = ""
            extra += [(a, b, "abbr_gloss", abbr)
                      for i, a in enumerate(glosses) for b in glosses[i + 1:]]
        if not meaning and entry.get("frequency", 0) < 2:
            continue
        where = next((n for n, t in cards if re.search(
            rf"(?<![A-Za-z]){re.escape(abbr)}(?![A-Za-z])", t)), None)
        terms[abbr] = {"meaning": meaning or _PLACEHOLDER, "defined_at": where}
        abbrs.append({"abbr": abbr, "frequency": entry.get("frequency", 0), "glosses": glosses,
                      "variants": [{"korean": v["korean"], "english": v["english"],
                                    "count": v["count"]} for v in entry.get("variants", [])]})
    for term, spot in _definition_spots(cards).items():
        terms[term] = spot
    return {
        "schema": TERMS_SCHEMA,
        "terms": [{"term": t, "meaning": v["meaning"], "defined_at": v["defined_at"],
                   "rejected": [], "kind": "word"} for t, v in sorted(terms.items())],
        "draft": {
            "note": "후보와 증거만 — 핵심어 확정·버린 말(rejected) 기입은 사람 또는 Claude가 한다",
            "synonym_candidates": _pair_candidates(cards, extra),
            "abbreviations": abbrs,
        },
    }


def render_terms_draft(draft: dict) -> str:
    import yaml

    header = "# 용어 대장 초안 — 자동 후보. terms를 확정해 terms.yaml로 옮기고 draft 절은 지운다.\n"
    return header + yaml.safe_dump(draft, allow_unicode=True, sort_keys=True, default_flow_style=False)


def write_terms_draft(output_dir) -> Path:
    output_dir = Path(output_dir)
    path = output_dir / TERMS_DRAFT_FILE
    path.write_text(render_terms_draft(build_terms_draft(output_dir)), encoding="utf-8", newline="\n")
    return path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="F16: 약어·용어 자동 추출 → outline.glossary")
    parser.add_argument("--output", default="output", help="output 디렉토리")
    parser.add_argument(
        "--outline", default=None,
        help="draft_outline.json 경로 (생략 시 <output>/draft_outline.json)",
    )
    parser.add_argument(
        "--no-write", action="store_true",
        help="outline·산출 파일을 쓰지 않고 추출만 (dry-run)",
    )
    parser.add_argument(
        "--terms-draft", action="store_true",
        help="용어 대장 초안 <output>/terms_draft.yaml 만 만든다(후보·증거, LLM 0회 — 확정은 사람·Claude). --no-write면 파일 대신 화면에 출력",
    )
    args = parser.parse_args(argv)

    output_dir = Path(args.output)
    if args.terms_draft:
        if not _load_cards(output_dir):
            print(f"WARN: 카드 0장 — {output_dir / 'cards'}에 *_card.json이 없어 빈 초안", file=sys.stderr)
        if args.no_write:  # 파일을 쓰지 않고 화면에만
            print(render_terms_draft(build_terms_draft(output_dir)), end="")
            return 0
        output_dir.mkdir(parents=True, exist_ok=True)
        path = write_terms_draft(output_dir)
        print(f"[extract_glossary] 용어 대장 초안 → {path}")
        return 0
    rich = build_rich_glossary(output_dir)
    flat = flatten_glossary(rich)

    print(f"[extract_glossary] 약어·용어 {len(flat)}건 추출")

    if not flat:
        print("WARN: glossary 비어 있음 — 수동 보강 권장")
        return 0

    if not args.no_write:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "glossary.json").write_text(
            json.dumps(rich, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        (output_dir / "glossary_review.md").write_text(
            render_review_markdown(rich), encoding="utf-8"
        )

        outline_path = Path(args.outline) if args.outline else output_dir / "draft_outline.json"
        from techdoc_core.plan.gate import is_plan_derived

        if outline_path.exists() and is_plan_derived(outline_path.parent, outline_path.name):
            # 기획서에서 파생한 목차는 고치지 않는다(고치면 승인된 프로젝트가 낡음, p4 리뷰 1차 I3) — 곁 파일로
            added = inject_into_sidecar(output_dir / SIDECAR_GLOSSARY, flat)
            print(f"[extract_glossary] 목차가 기획서 파생이라 그대로 둠 — 곁 파일 {SIDECAR_GLOSSARY}에 "
                  f"{added}건 → {output_dir / SIDECAR_GLOSSARY} (용어를 목차에 넣으려면 기획서 8절 개정)")
        elif outline_path.exists():
            added = inject_into_outline(outline_path, flat)
            if added >= 0:
                print(f"[extract_glossary] outline.glossary 에 {added}건 주입 → {outline_path}")
        else:
            print(f"[extract_glossary] outline 없음(skip): {outline_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
