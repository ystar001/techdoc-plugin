"""편집이 원고에 더하지 않았고 지키던 것을 잃지 않았는지 보는 바탕 (v1.14 Task 2·3).

수치 추출·카드 글 모으기(Task 2)와 고침 보존 대조·백업·상태(Task 3). LLM 호출 0회.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Literal

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.qc.card_text import card_level_fields, sections_of

# 수치로 세지 않는 것 — 캡션 라벨 번호·REF 번호·「N장」·「N.N절」
_CAPTION_LABEL = re.compile(rf"{CAPTION_KINDS}\s*[\dA-Za-z]+[.\-][0-9A-Za-z.\-]*")
_REF_ID = re.compile(r"\[REF-[^\]]*\]")
_SECTION_REF = re.compile(r"\d+(?:\.\d+)+\s*절")
_CHAPTER_REF = re.compile(r"제\s*\d+\s*장")  # 「30장」(사진 30장)은 수치 — 「제N장」만 장 번호
# 숫자(천 단위 쉼표·소수) + 붙은 단위 묶음(% · 영문 단위 · 한글 단위 글자 이어진 만큼)
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(%|[A-Za-z]+|[가-힣]+)?")
# 연도 — 「2024년」·인용 괄호의 「, 2020」은 수치로 세지 않는다
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}\s*년|,\s*(?:19|20)\d{2}(?!\d)")
# 숫자에 붙은 한글 한 글자 중 단위로 세는 것(그 밖의 글자는 조사·어미로 보고 뗀다)
_KO_UNITS = frozenset("원개명대분초월일배회곳건점종톤근평호번쪽만억천조년시간주세살도장")
MAX_EDIT_ROUNDS = 2


def _ko_unit(tail: str) -> str:
    """수치 뒤 한글 덩어리에서 단위 묶음만(`만원`·`시간`) — 단위 글자가 이어지는 만큼, 그 밖(조사·어미)은 뗀다."""
    n = 0
    while n < len(tail) and tail[n] in _KO_UNITS:
        n += 1
    unit = tail[:n]
    if len(unit) > 1 and unit.endswith("도"):  # `30개도`의 보조사 「도」 — `30년도`는 `년`으로 맞춘다
        unit = unit[:-1]
    return unit


def numbers_in(text: str, *, exclude_years: bool = False) -> set[str]:
    """글 속 수치의 정규형 집합 — 천 단위 쉼표 없애고, 숫자와 단위 사이 빈칸 없앰(단위는 붙여 둠).

    판단: 단위는 비교에 든다 — `30%`→`30`은 달라진 수치(위반)이고 `1,200`·`1200`, `30 %`·`30%`는
    같은 수치다. 한글은 단위 글자가 이어진 만큼을 한 단위로 본다(`30만원`≠`30억원`, `30시간`≠`30주`);
    단위 글자가 아닌 것(조사·어미, `1200이다`)은 뗀다. 애매한 「도」는 단위로 본다(거짓 위반이 거짓 통과보다 낫다).
    `1,200원`과 맨 `1200`은 다르다(단위를 잃음 — 보존 대조 위반, 인용 확인 fix는 `bare_values`로 값만 견줌).
    장 번호(`제3장`)·절 번호(`1.2절`)·캡션 라벨 번호·REF 번호는 뺀다. 연도(`2024년`·`, 2020`)는 기본으로
    센다(`2020년`→`2021년`은 위반) — fix 인용 확인처럼 필요한 곳만 `exclude_years=True`.
    """
    s = _REF_ID.sub(" ", text or "")
    rxs = (_CAPTION_LABEL, _SECTION_REF, _CHAPTER_REF) + ((_YEAR,) if exclude_years else ())
    for rx in rxs:
        s = rx.sub(" ", s)
    out: set[str] = set()
    for m in _NUMBER.finditer(s):
        unit = m.group(3) or ""
        if unit and "가" <= unit[0] <= "힣":
            unit = _ko_unit(unit)
        out.add(m.group(1).replace(",", "") + (m.group(2) or "") + unit)
    return out


def bare_value(num: str) -> str:
    """정규형 수치에서 값만(단위 뗌)."""
    m = re.match(r"\d+(?:\.\d+)?", num)
    return m.group(0) if m else num


def bare_values(text: str, *, exclude_years: bool = False) -> set[str]:
    return {bare_value(n) for n in numbers_in(text, exclude_years=exclude_years)}


def _summary_split(card: dict) -> tuple[str, str]:
    """(핵심요약 칸의 글, 그 밖의 카드 글)."""
    summ = "\n".join(b for k, _t, b in card_level_fields(card) if k == "quick_summary")
    rest = card_text({k: v for k, v in card.items() if k != "quick_summary"})
    return summ, rest


def _flat(value) -> list[str]:
    """dict·list에 든 글(str)을 차례대로 모은다."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _flat(v)]
    if isinstance(value, list):
        return [t for v in value for t in _flat(v)]
    return []


def card_text(card: dict) -> str:
    """독자가 보는 카드 글 — 본문·핵심요약·캡션·표·별첨 칸을 한 글로 이은 것(인용 확인의 대상)."""
    parts: list[str] = [str(card.get("title") or "")]
    parts += [body for _k, _t, body in card_level_fields(card)]
    for _k, title, body in sections_of(card):
        parts += [title, body]
    for key in ("figures", "diagrams"):
        for item in card.get(key) or []:
            if isinstance(item, dict):
                parts.append(str(item.get("caption") or ""))
    for key in ("conclusion", "formal_blocks", "tables", "meta", "split_summary"):
        parts += _flat(card.get(key))
    return "\n".join(p for p in parts if p)


def refs_in(text: str) -> set[str]:
    return set(re.findall(r"REF-\d+", text or ""))


def check_preserve(before: dict, after: dict, *, chart_numbers: set[str], chapter_text: str,
                   summary_restored: bool) -> list[str]:
    """고치기 전·후 카드를 견줘 위반 까닭 목록(빈 목록 = 통과) — 설계 4.4.

    ① REF 집합이 같다. 예외: 핵심요약에 조건을 되살린 경우 새 REF가 같은 장 본문(`chapter_text`)에 있으면 됨.
    ② 사라진 수치는 고친 글 또는 도표 수치(`chart_numbers`, 값만 견줌)에 있다 — 같은 수치 문장을 하나
       지우는 것은 집합이 같아 통과. ③ 새 수치는 핵심요약을 되살렸고 같은 장 본문에 있을 때만.
    """
    tb, ta = card_text(before), card_text(after)
    out: list[str] = []
    rb, ra = refs_in(tb), refs_in(ta)
    chapter_refs = refs_in(chapter_text)
    sum_after, rest_after = _summary_split(after)
    sum_refs, rest_refs = refs_in(sum_after), refs_in(rest_after)
    for r in sorted(rb - ra):
        out.append(f"REF 사라짐: {r}")
    for r in sorted(ra - rb):
        # 예외는 핵심요약 칸에 되살린 REF가 같은 장 본문에 있을 때뿐 — 다른 칸의 새 REF는 안 된다
        if not (summary_restored and r in chapter_refs and r in sum_refs and r not in rest_refs):
            out.append(f"REF 새로 생김: {r}")
    nb, na = numbers_in(tb), numbers_in(ta)
    rest_nums = numbers_in(rest_after)
    sum_nums = numbers_in(sum_after)
    chart_vals = {bare_value(c) for c in chart_numbers}  # 도표 값에는 단위가 없어 값만 견준다
    accounted: set[str] = set()  # 단위만 바뀐 새 수치 — 한 번만 알린다
    for n in sorted(nb - na):
        if bare_value(n) in chart_vals:
            continue
        swapped = sorted(x for x in na - nb if bare_value(x) == bare_value(n))
        if swapped:
            accounted.update(swapped)
            out.append(f"수치 단위 바뀜: {n} -> {swapped[0]}")
        else:
            out.append(f"수치 사라짐: {n}")
    chapter_nums = numbers_in(chapter_text)
    for n in sorted(na - nb - accounted):
        if not (summary_restored and n in chapter_nums and n in sum_nums and n not in rest_nums):
            out.append(f"수치 새로 생김: {n}")
    return out


def chart_numbers_of(out_dir: Path, card_id: str) -> set[str]:
    """`figures/<카드 id>_charts.json` 속 모든 값에서 뽑은 수치(숫자는 글로, 글은 numbers_in) — 없으면 빈 집합."""
    path = Path(out_dir) / "figures" / f"{card_id}_charts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    nums: set[str] = set()

    def walk(v):
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            nums.add(format(v, "g") if isinstance(v, float) else str(v))
        elif isinstance(v, str):
            nums.update(numbers_in(v))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(data)
    return nums


def chapter_of(card_id: str) -> str:
    return card_id.split(".")[0]


def chapter_text_of(cards: dict[str, dict], card_id: str) -> str:
    """같은 장(카드 id 첫 마디가 같은) 다른 카드들의 글."""
    ch = chapter_of(card_id)
    return "\n".join(card_text(c) for cid, c in cards.items() if cid != card_id and chapter_of(cid) == ch)


def latest_backup(out_dir: Path, card_id: str) -> Path | None:
    """`cards/_backup/<id>_card_<시각>_*.json` 중 이름(시각)이 가장 늦은 것."""
    d = Path(out_dir) / "cards" / "_backup"
    found = sorted(d.glob(f"{card_id}_card_*.json")) if d.is_dir() else []
    return found[-1] if found else None


def restore_backup(out_dir: Path, card_id: str) -> bool:
    b = latest_backup(out_dir, card_id)
    if b is None:
        return False
    shutil.copyfile(b, Path(out_dir) / "cards" / f"{card_id}_card.json")
    return True


def edit_backup_path(out_dir: Path, card_id: str, round_no: int) -> Path:
    """편집 회차 백업 — 고치기 전 카드. `--after`의 대조·되돌림 기준은 이 파일 하나다(작성자 백업과 섞이지 않게)."""
    return Path(out_dir) / "cards" / "_backup" / f"{card_id}_card_pre_edit_r{round_no}.json"


def make_edit_backups(out_dir: Path, round_no: int, targets: list[str]) -> tuple[list[str], list[str]]:
    """대상 카드마다 회차 백업을 만든다 — 이미 있으면 덮어쓰지 않는다. (만든 카드, 이미 있던 카드). 카드가 없으면 OSError."""
    made: list[str] = []
    kept: list[str] = []
    for cid in targets:
        dst = edit_backup_path(out_dir, cid, round_no)
        if dst.exists():
            kept.append(cid)
            continue
        src = Path(out_dir) / "cards" / f"{cid}_card.json"
        if not src.is_file():
            raise OSError(f"카드 파일 없음: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        made.append(cid)
    return made, kept


def edit_status(out_dir: Path) -> Literal["none", "in_progress", "done"]:
    """편집 순환의 상태 — 결과 파일이 없으면 판정·넘김 파일이 있어도 `in_progress`, 아무것도 없으면 `none`.

    `done` = 마지막 결과에 `retry`·`remaining`이 없음, 또는 `MAX_EDIT_ROUNDS`회차 결과가 있음(남은 지적은 기록).
    """
    d = Path(out_dir) / "edit"
    results = sorted(d.glob("edit_result_r*.json"),
                     key=lambda p: int(re.search(r"_r(\d+)\.json$", p.name).group(1)))
    if not results:
        return "in_progress" if d.is_dir() and any(d.glob("*_r*.json")) else "none"
    last = results[-1]
    n = int(re.search(r"_r(\d+)\.json$", last.name).group(1))
    if n >= MAX_EDIT_ROUNDS:
        return "done"
    try:
        data = json.loads(last.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "in_progress"
    return "in_progress" if data.get("retry") or data.get("remaining") else "done"
