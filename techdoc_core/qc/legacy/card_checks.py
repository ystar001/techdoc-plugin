"""카드 완결성 점검 A~E — 분량·종결부·인용 수 (v1.10.2 F101 승격, v1.11-c에서 qc로 흡수).

`scripts/verify_cards.py`(CLI)에서 옮긴 판정 코드. qc 게이트 VC-A~VC-E와 CLI 래퍼가 같이 쓴다.
판정은 `check_card_data`(카드 dict) 하나 — `check_card`(파일)는 읽기만 더한다.

배경:
  techdoc-plugin v1.1.0의 카드는 호출별로 약간 다른 스키마로 산출된다 (F1).
  관찰된 본문 위치 변형:
    - sections.<key>.body            (1.x, 2.x 다수)
    - sections.<key>.narrative       (5.6.L2 등)
    - sections.<key>.content
    - blocks (배열)                  (4.4.L3 이후 L3 카드 다수, 6.2.L2)
  키 이름도 sec3_trends_domestic_global / sec3_trends_international /
  sec3_trend_analysis 등 변형. 따라서 키 매칭이 아닌
  **본문 글자 수 합계** 기반으로 완결성을 판정한다.

검증 기준:

A. JSON parse 성공
B. schema_version in ("0.1.0", "0.2.0")  (0.2.0 = self-model 엄격 표준)
C. 본문 글자 수 합계 (모든 str 값 재귀 합산, 표 칸 글 포함) — 사이즈별 측정 기준과 견준 **기록**
   (결정 E35: 분량은 품질 기준이 아니다 — 판정·종료 코드에 들지 않는다)
   - S  : 14,000자 (12p x ~1,200자/p의 안전 하한)
   - L1 :  7,000자 (6p)
   - L2 : 10,000자 (8p)
   - L3 :  5,000자 (4p)
   - XL : 미사용 (Cat 11에서 처음 등장 예정)
D. 본문 마지막 200자 종결부 패턴
   - 마지막 비공백 문자가 마침표/따옴표/괄호/한글 종결어미여야 함
   - 미달 시 컷오프 의심
E. citation_count > 0 (값이 있는 경우만)

"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from techdoc_core.card_id import parse_card_id_parts, size_id

# 사이즈별 본문 글자 임계 (한글 어절 기준 보수적 하한)
# P0 = Part-0 개요 카드 (8,000자 = 약 6p 안전 하한, 본문 S보다 작은 분량 의도)
# XL* = 본문 Cat 11 작물별 응용 + 별첨 C/E 5-sub 분할 공통 (8,000자 보수 하한)
#       별첨 C/E XL은 평균 25k~50k자라 사실상 항상 PASS, 본문 XL이 임계 정합 대상
THRESHOLDS = {"S": 14000, "L1": 7000, "L2": 10000, "L3": 5000,
              "P0": 8000, "XL1": 8000, "XL2": 8000,
              "XL3": 8000, "XL4": 8000, "XL5": 8000}

# -- 프로젝트별 임계 재정의 (선택) --------------------------------
# 문서 장르마다 카드 하나의 적정 분량이 다르다. 표준방법론(M계열)은 절당 1만자대이나,
# 현장 지침서(S계열)는 "절을 펼침면 2쪽 안에서 끝낸다"는 규정 때문에 3~5천자대다.
# 공유 기본값을 건드리지 않고, 프로젝트가 자기 임계를 선언할 수 있게 한다.
#
#   <project>/output/verify_thresholds.json   예: {"S": 3000, "_note": "..."}
#
# 파일이 없으면 동작은 종전과 완전히 같다(하위 호환).
def load_threshold_overrides(cards_dir: Path) -> dict:
    for cand in (cards_dir.parent / "verify_thresholds.json",
                 cards_dir / "verify_thresholds.json"):
        if cand.is_file():
            try:
                with open(cand, encoding="utf-8") as f:
                    d = json.load(f)
                ov = {k: v for k, v in d.items()
                      if not k.startswith("_") and isinstance(v, int)}
                if ov:
                    THRESHOLDS.update(ov)
                    return {"path": cand, "applied": ov}
            except Exception as e:
                print(f"[warn] threshold override read failed: {cand} - {e}",
                      file=sys.stderr)
    return {}


# 종결 허용 패턴 (한국어 서술 종결)
# 분량(C) 지적의 심각도 표지 — 판정 밖 기록(결정 E35)
RECORD = "기록"

TAIL_OK = (
    ".", "。", "?", "!",
    '"', "'", ")", "]", "}", "”", "’",  # noqa: RUF001 — 둥근 따옴표는 종결 허용 문자
    "다", "함", "음", "임", "것",
)

# 본문으로 간주할 문자열 키 (재귀 합산 시 사용)
BODY_KEYS = {"body", "narrative", "content", "text", "summary"}
# 메타로 간주해 길이 합산에서 제외할 키
META_KEYS = {
    "title", "schema_version", "section_id", "card_id", "size_grade",
    "style", "scope_note", "split_part", "part_id", "part_label",
    "predecessor_part", "successor_part", "ref_id", "purpose",
    "location_in_text", "id", "name", "writer", "writing_date",
    "input_outline", "input_references", "keyref_directory",
    "estimated_words", "target_chars_min", "target_chars_max",
    "estimated_length_pages", "target_pages", "target_pages_total",
    "target_pages_this_part",
    "quick_summary",  # 핵심 요약 상자 — 본문 아님 (F64)
}


def parse_call_id(stem: str) -> tuple[str, str | None]:
    """카드 파일명 → (size_id, split_marker). 공용 파서 `techdoc_core.card_id` 래퍼.

    별첨 접두 문자(A~Z, 하이픈 유무)·문자가 가운데 오는 ID(`2.A.7`)·분할 표지(L/XL)를
    구분자 분해로 인식한다 (F58·F70·F73·F79·F81). 인식 실패면 ('?', None).
    """
    cid = parse_card_id_parts(stem)
    return size_id(cid), cid.split


TABLE_KEYS = frozenset({"table", "tables"})


def table_text_chars(node) -> int:
    """표 안 글 — 칸 글(머리·행)을 길이와 상관없이 모두 센다(결정 E35, 분량 측정 정확도).

    표 칸은 짧은 글이 대부분이라 「100자 미만 라벨은 본문 아님」 규칙에 걸려 빠졌다. 표의 `type` 표지는 글이
    아니다. 마크다운 표는 본문 글 안에 있으므로 원래 셌다.
    """
    if isinstance(node, str):
        return len(node)
    if isinstance(node, dict):
        return sum(table_text_chars(v) for k, v in node.items() if k != "type")
    if isinstance(node, list):
        return sum(table_text_chars(x) for x in node)
    return 0


def is_table_block(node) -> bool:
    """`{"type": "table", "header": [...], "rows": [[...]]}` 꼴 블록."""
    return isinstance(node, dict) and node.get("type") == "table"


def collect_body_chars(node, depth: int = 0) -> tuple[int, str]:
    """node 안의 모든 본문 문자열을 합산 + 마지막 본문 텍스트 일부 반환.

    BODY_KEYS에 해당하는 str 값은 본문으로 합산.
    META_KEYS는 무시.
    표(`table`·`tables` 칸, `type: table` 블록)는 칸 글을 모두 합산(E35 — 표 안 글도 분량에 든다).
    그 외 일반 dict/list는 재귀 탐색.
    100자 이하 단순 str (라벨/제목 등)은 본문으로 보지 않음.
    """
    total = 0
    last_tail = ""
    if is_table_block(node):
        return table_text_chars(node), ""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in META_KEYS:
                continue
            if k in TABLE_KEYS:
                total += table_text_chars(v)
                continue
            if k in BODY_KEYS and isinstance(v, str):
                total += len(v)
                if v.strip():
                    last_tail = v.rstrip()[-200:]
                continue
            if isinstance(v, str):
                if len(v) >= 100:  # 짧은 라벨류는 본문 아님
                    total += len(v)
                    if v.strip():
                        last_tail = v.rstrip()[-200:]
                continue
            sub_total, sub_tail = collect_body_chars(v, depth + 1)
            total += sub_total
            if sub_tail:
                last_tail = sub_tail
    elif isinstance(node, list):
        for item in node:
            sub_total, sub_tail = collect_body_chars(item, depth + 1)
            total += sub_total
            if sub_tail:
                last_tail = sub_tail
    return total, last_tail


_TAIL_BODY_KEYS = ("body", "narrative", "content", "text")
_EMPHASIS_TAIL_RE = re.compile(r"[*_`]+$")


def _text_of(node) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        for k in _TAIL_BODY_KEYS:
            if isinstance(node.get(k), str) and node[k].strip():
                return node[k]
    return ""


def last_body_tail(card: dict) -> str:
    """종결부 검사 대상: 읽는 순서상 마지막 본문 — `conclusion`(절 결론) → `sections` → `blocks`.

    각각 dict면 마지막 값, list면 마지막 원소의 본문을 본다.

    키 순회 순서에 기대지 않는다 — `quick_summary`가 `sections` 뒤에 있어도 요약 상자 끝을
    보지 않는다 (F64 ②). 끝의 마크다운 강조 표지(`**`·`*`·`_`·`` ` ``)는 벗긴다 (F64 ③).
    """
    for key in ("conclusion", "sections", "blocks"):
        node = card.get(key)
        last = None
        if isinstance(node, dict) and node:
            last = list(node.values())[-1]
        elif isinstance(node, list) and node:
            last = node[-1]
        text = _text_of(last)
        if text.strip():
            return _EMPHASIS_TAIL_RE.sub("", text.rstrip())[-200:]
    return ""


def check_card_data(card: dict, stem: str, thresholds: dict | None = None) -> dict:
    """카드 dict 하나의 B~E 판정 — `checks`에 (검사 문자, "FAIL"|"WARN"|"기록", 문장)을 순서대로.

    `issues`(FAIL 문장)·`warns`(WARN 문장)는 CLI 표의 기존 꼴이다. C(분량)는 결정 E35에 따라 판정이 아니라
    `records`(「기록」 문장)에만 실린다 — 상태(PASS/WARN/FAIL)와 CLI 종료 코드에 들지 않는다. `thresholds`가
    없으면 모듈 `THRESHOLDS`(CLI의 `verify_thresholds.json` 재정의가 반영된 값)를 측정 기준으로 쓴다.
    """
    table = THRESHOLDS if thresholds is None else thresholds
    info: dict = {
        "id": stem.replace("_card", ""),
        "size_id": "?", "size_actual": "?",
        "chars": 0, "tail": "", "schema_form": "?",
        "issues": [], "warns": [], "records": [], "checks": [],
    }

    def add(letter: str, sev: str, msg: str) -> None:
        key = {"FAIL": "issues", RECORD: "records"}.get(sev, "warns")
        info[key].append(msg)
        info["checks"].append((letter, sev, msg))

    sv = card.get("schema_version")
    # plugin v1.1.0+ 스키마 (0.1.0)·self-model 엄격 표준 (0.2.0)·별첨 B/C 신스키마
    # (blocks 기반, schema_version None) 모두 정상 허용. 그 외 값만 WARN.
    if sv is not None and sv not in ("0.1.0", "0.2.0"):
        add("B", "WARN", f"schema_version={sv!r}")

    sid, _ = parse_call_id(stem)
    info["size_id"] = sid
    info["size_actual"] = card.get("size_grade", "?")

    if "sections" in card:
        info["schema_form"] = "sections"
    elif "blocks" in card:
        info["schema_form"] = "blocks"
    else:
        info["schema_form"] = "other"

    chars, fallback_tail = collect_body_chars(card)
    tail = last_body_tail(card) or _EMPHASIS_TAIL_RE.sub("", fallback_tail.rstrip())
    info["chars"] = chars
    info["tail"] = tail[-40:] if tail else ""

    # C 분량 — 결정 E35: 판정이 아니라 기록. 측정 기준 아래면 그 사실만 적는다(늘려 쓰라는 뜻이 아니다)
    threshold = table.get(sid, 8000)
    if sid == "?":
        # 조용한 기본값 적용 금지 — 기준이 틀린 것인지 카드가 짧은 것인지 가려지게 (F73·F79)
        add("C", RECORD, "ID 꼴 인식 실패 — 측정 기준 8000 기본값 적용")
    # 전문(前文)·일러두기 등 front matter 카드는 분량 측정 기준 밖 (opt-in: self_check.front_matter)
    is_front = bool((card.get("self_check") or {}).get("front_matter"))
    if is_front:
        add("C", RECORD, f"front matter — 분량 측정 기준 밖 ({chars}자)")
    elif chars < threshold * 0.5:
        add("C", RECORD, f"분량 기록: {chars}자 — 측정 기준 {threshold}자의 절반 미만")
    elif chars < threshold:
        add("C", RECORD, f"분량 기록: {chars}자 — 측정 기준 {threshold}자 미만")

    if tail:
        last_char = tail.rstrip()[-1:] if tail.rstrip() else ""
        if last_char and not tail.rstrip().endswith(TAIL_OK):
            add("D", "WARN", f"종결부 의심: ...'{tail[-30:]}' (마지막 '{last_char}')")

    val = card.get("validation") or card.get("self_check") or card.get("self_diagnosis") or {}
    if isinstance(val, dict):
        cc = val.get("citation_count")
        if cc is not None and cc == 0:
            add("E", "FAIL", "citation_count=0")

    if info["issues"]:
        status = "FAIL"
    elif info["warns"]:
        status = "WARN"
    else:
        status = "PASS"
    return {**info, "status": status}


def check_card(path: Path) -> dict:
    """카드 파일 하나 — 읽기 실패(A)면 FAIL, 아니면 `check_card_data`."""
    try:
        with path.open("r", encoding="utf-8") as f:
            card = json.load(f)
    except Exception as e:
        return {
            "id": path.stem.replace("_card", ""),
            "size_id": "?", "size_actual": "?",
            "chars": 0, "tail": "", "schema_form": "?",
            "issues": [f"JSON parse: {e}"], "warns": [], "records": [],
            "checks": [("A", "FAIL", f"JSON parse: {e}")], "status": "FAIL",
        }
    return check_card_data(card, path.stem)
