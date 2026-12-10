"""편집 검토 판정 확인 (v1.14 Task 2) — reviewer 판정 파일의 꼴·훑음·인용을 결정론으로 본다.

사용법:
    python -m scripts.edit_check --doc <out> --round N --candidates  # 판정할 후보(용어·여러 낱말·도표 겹침)
    python -m scripts.edit_check --doc <out> --round N --review
    python -m scripts.edit_check --doc <out> --round N --backup   # 고치기 전 회차 백업
    python -m scripts.edit_check --doc <out> --round N --after    # 고침·보존 확인(회차 백업과 대조)
    python -m scripts.edit_check --doc <out> --report             # 모든 회차의 남은 지적
    python -m scripts.edit_check --doc <out> --restart            # 처음부터 다시 — 앞 회차 파일을 edit/_prev_<시각>/로

`--candidates`는 훑음 대상 카드에서 판정할 후보를 결정론으로 뽑아 `<out>/edit/candidates_r<N>.json`에 쓴다.

`<out>/edit/edit_review_r<N>.json`을 읽어 ① 꼴(pydantic) ② 훑음(카드마다 도표·핵심요약 판정이 다 있는지,
후보 파일이 있으면 후보마다 판정이 있고 결함 판정에 같은 자리 지적이 있는지) ③ 인용 확인(지적의 인용이 그 카드 글에 글자 그대로 있는지, fix가 원고에 없는 수치를 더하지 않는지)을 본다.
훑음 대상은 1회차 = 모든 카드, 2회차부터 = 직전 handoff의 지적 대상 카드(없으면 모든 카드).
통과하면 넘길 지적만 `<out>/edit/handoff_r<N>.json`(`{"findings": [...], "dropped": [{id, target, kind, quote, fix, why}], "untouched": [...]}`)에 쓴다.

카드 폴더는 설정(`techdoc.project.yaml`, 설정 루트는 기획 게이트와 같음)의 `paths.cards`가 이 출력 폴더 안이면 그것,
아니면 `<out>/cards`.

종료 코드: 0 통과 · 1 훑음 빠짐(빠진 `카드 id·도표`·후보·inputs에 없는 훑음 대상 카드를 한 줄씩) · 2 인자 오류 ·
4 파일 꼴·읽기 오류.
LLM 호출 0회.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from pydantic import ValidationError

from scripts._cli_utf8 import ensure_utf8_streams


def cards_dir_of(doc: Path) -> Path:
    """편집이 읽고 쓰는 카드 폴더 — qc와 같은 설정 읽기(`load_config(config_root(doc)).paths.cards`)를 따르되,
    설정 파일이 `paths.cards`를 정했고 그 폴더의 부모가 이 출력 폴더(`doc`)일 때만. 그 밖(설정 없음·읽기 실패·
    `doc` 아래 더 깊은 곳·다른 출력 폴더)은 `<doc>/cards`. qc `PLG-edit`은 `<카드 폴더 부모>/edit`를 보므로, 이
    규칙이면 편집과 qc가 늘 「카드 폴더와 그 부모의 edit/」를 한 짝으로 본다(카드와 edit/가 다른 폴더에서 섞이지 않음)."""
    import yaml

    from techdoc_core.plan.gate import config_root
    from techdoc_core.qc.config import CONFIG_NAME, ConfigError, load_config

    doc = Path(doc)
    default = doc / "cards"
    root = config_root(doc)
    try:
        raw = yaml.safe_load((root / CONFIG_NAME).read_text(encoding="utf-8")) or {}
        if not (isinstance(raw, dict) and isinstance(raw.get("paths"), dict) and raw["paths"].get("cards")):
            return default
        cdir = load_config(root).paths.cards
    except (OSError, ValueError, yaml.YAMLError, ConfigError):
        return default
    if Path(cdir).resolve().parent != doc.resolve():
        return default
    return Path(cdir)


def run_review(doc: Path, round_no: int) -> int:
    from techdoc_core.edit.review_file import (
        EditReview,
        coverage_targets,
        edit_review_path,
        glossed_disagreements,
        handoff_path,
        ledger_violations,
        missing_coverage,
        prior_knowledge_without_why,
        split_findings,
    )
    from techdoc_core.qc.adapters import _load_cards

    path = edit_review_path(doc, round_no)
    try:
        review = EditReview.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except OSError as e:
        print(f"[ERR] 판정 파일을 읽지 못함: {e}", file=sys.stderr)
        return 4
    except (json.JSONDecodeError, ValidationError) as e:
        print(f"[ERR] 판정 파일 꼴 오류({path.name}): {e}", file=sys.stderr)
        return 4
    errors: list[str] = []
    cards = _load_cards(cards_dir_of(doc), errors)
    for e in errors:
        print(f"[경고] {e}", file=sys.stderr)
    for inp in review.inputs:
        if inp.card_id not in cards:
            print(f"[ERR] inputs의 카드 {inp.card_id!r}가 cards/에 없음", file=sys.stderr)
            return 4

    from techdoc_core.edit.candidates import candidates_path

    cands = None
    cpath = candidates_path(doc, round_no)
    if cpath.is_file():
        cands = _read_json(cpath, None)
        if not isinstance(cands, dict):
            print(f"[ERR] 후보 파일을 읽지 못함: {cpath.name}", file=sys.stderr)
            return 4
    disagree = glossed_disagreements(review, cands)
    if disagree:   # 막지 않는다 — 검토자 판정이 앞선다
        print(f"[참고] 스크립트 미풀림인데 「풀림」 판정 {disagree}건")
    no_why = prior_knowledge_without_why(review)
    if no_why:   # 막지 않는다 — 근거(기획서 2절)를 대라는 알림
        print(f"[참고] why(기획서 2절 근거)가 빈 「사전 지식 안」 판정 {no_why}건")
    targets = coverage_targets(doc, round_no, cards)
    listed = {inp.card_id for inp in review.inputs}
    # 훑음 대상 카드가 inputs에 없으면 판정 파일이 그 카드를 보지 않은 것이다 — 판정 줄이 없어도 막는다
    missing = [f"{cid}·inputs — 훑음 대상 카드가 판정 inputs에 없음" for cid in targets if cid not in listed]
    missing += missing_coverage(review, cards, targets, cands)
    if missing:
        print(f"[훑음 빠짐] {len(missing)}건 — 판정에 없는 카드·도표·후보, 지적 없는 결함 판정:")
        for line in missing:
            print(line)
        return 1
    from techdoc_core.edit.candidates import ledger_book
    from techdoc_core.edit.review_file import ledger_skip_words

    bad = ledger_violations(review, ledger_book(doc), ledger_skip_words(standard_mode=not cards))
    if bad:
        print(f"[대장 어김] {len(bad)}건 — 여러 낱말 표준은 용어 대장(기획서 8절 용어표) 용어로:")
        for line in bad:
            print(line)
        return 1

    keep, dropped = split_findings(review, cards)
    untouched = _untouched(doc, round_no, keep) if round_no >= 2 else []
    out = handoff_path(doc, round_no)
    out.write_text(json.dumps({"findings": keep, "dropped": dropped, "untouched": untouched},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    if not keep:  # 고칠 것이 없으면 --after를 거치지 않으니 빈 결과를 함께 써 --status가 done이 되게 한다
        (Path(doc) / "edit" / f"edit_result_r{round_no}.json").write_text(
            json.dumps({"fixed": [], "kept": {}, "retry": [], "remaining": [], "restored": {},
                        "unverified": {}, "after_hashes": {}, "carry": _dropped_carry(dropped)},
                       ensure_ascii=False, indent=2),
            encoding="utf-8")
    print(f"[통과] 지적 {len(keep)}건 넘김 · {len(dropped)}건 뺌 → {out}")
    if untouched:
        print(f"[참고] 직전 회차에 손대지 않은 글의 새 지적 {len(untouched)}건(빼지 않음): " + ", ".join(untouched))
    return 0


def _dropped_carry(dropped) -> list[dict]:
    """넘기지 않은 지적을 carry 꼴로 — 다음 회차 검토자가 까닭을 피한 꼴로 다시 낼 수 있게(Task 8c).
    옛 handoff의 `{id, why}`도 읽는다(없는 칸은 빈 글)."""
    return [{"id": str(d.get("id", "")), "target": str(d.get("target", "")), "kind": d.get("kind", ""),
             "quote": d.get("quote", ""), "fix": d.get("fix", ""), "status": "dropped", "why": str(d.get("why", ""))}
            for d in dropped or [] if isinstance(d, dict)]


def _untouched(doc: Path, round_no: int, keep: list[dict]) -> list[str]:
    """N≥2회차 지적 가운데 quote가 직전 회차 백업 카드에 그대로 있고(손대지 않은 글) 직전 carry 자리도 아닌 것의 id.

    기록만 한다 — 진짜 결함일 수 있어 빼지 않는다. 직전 회차 백업이 없는 카드는 직전 handoff 대상이 아니었으면
    (편집이 손대지 않은 카드) 손대지 않은 글로 본다.
    """
    from techdoc_core.edit.preserve import card_text, edit_backup_path, squash
    from techdoc_core.edit.review_file import handoff_path

    prev = round_no - 1
    res = _read_json(Path(doc) / "edit" / f"edit_result_r{prev}.json", {}) or {}
    spots = [(str(c.get("target", "")), squash(str(c.get("quote", ""))))
             for c in (res.get("carry") or []) if isinstance(c, dict)]
    hand = _read_json(handoff_path(doc, prev), {}) or {}
    prev_targets = {str(f.get("target")) for f in hand.get("findings", []) if isinstance(f, dict)}
    out: list[str] = []
    for f in keep:
        tg, q = str(f["target"]), squash(str(f["quote"]))
        before = _read_json(edit_backup_path(doc, tg, prev, cards_dir_of(doc)), None)
        in_old = q in squash(card_text(before)) if isinstance(before, dict) else tg not in prev_targets
        carried = any(t == tg and cq and (cq in q or q in cq) for t, cq in spots)
        if in_old and not carried:
            out.append(str(f["id"]))
    return out


def _squash(s: str) -> str:
    return " ".join(s.split())


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def run_after(doc: Path, round_no: int) -> int:
    """넘긴 지적마다 고침·kept·남음을 가르고, 카드마다 보존 대조 — 위반이면 칸(글 잎)부터 백업 값으로 되돌린다.

    고침 판정(Task 8b): 회차 백업 카드에서 지적 quote를 품은 문장을 찾아, 그 문장이 지금 카드 글에 글자 그대로
    (공백 접음) 남아 있으면 안 고침, 아니면 고침 — 덧붙여 고친 것(용어 풀이·요약 조건)도 고침이다. 잘못 고친 것을
    가리는 일은 다음 회차 검토자 몫이다. term 지적은 문장이 그대로여도 그 용어의 첫 자리 앞(같은 문장 포함)에 풀이 꼴이
    새로 생겼으면 고침이다(Task 8d — 후보 추출의 `glossed_at_first`와 같은 판정). 고치기 전보다 카드의 용어 대장 표준
    용어 건수가 줄면 [알림] 한 줄(막지 않음). 편집 전에 그 REF가 없던 문장에 REF가 붙으면 `[알림] 근거 새로 붙음`
    (결과 `ref_attached`, 캡션은 `(캡션)` 꼴·`ref_attached_caption`, Task 8f — 막지 않음). `remaining` = 지적 자리의 문장이 그대로이고 kept도 아님(되돌림·보존 확인
    못 함 포함) — 회차와 무관. `carry` = kept·remaining·retry 지적 전문과 까닭,
    그리고 그 회차 handoff의 dropped(`status: dropped`, 뺀 까닭) — 다음 회차 검토자 입력.
    """
    from techdoc_core.edit import EDIT_DIR
    from techdoc_core.edit.preserve import (
        MAX_EDIT_ROUNDS,
        card_text,
        chapter_text_of,
        chart_numbers_of,
        check_preserve,
        check_preserve_detail,
        edit_backup_path,
        numbers_in,
        numbers_with_findings,
        quote_sentences,
        revert_fields,
        sentence_stream,
        sentences_kept,
        squash,
    )
    from techdoc_core.edit.review_file import handoff_path
    from techdoc_core.qc.adapters import _load_cards

    handoff = _read_json(handoff_path(doc, round_no), None)
    if not isinstance(handoff, dict) or not isinstance(handoff.get("findings"), list):
        print(f"[ERR] handoff_r{round_no}.json을 읽지 못함", file=sys.stderr)
        return 4
    findings = handoff["findings"]
    kept_in = _read_json(doc / EDIT_DIR / f"kept_r{round_no}.json", {})
    if not isinstance(kept_in, dict):
        kept_in = {}
    prev = _read_json(doc / EDIT_DIR / f"edit_result_r{round_no - 1}.json", {}) if round_no > 1 else {}
    prev_r = (prev.get("restored") or {}) if isinstance(prev, dict) else {}
    prev_restored = {str(x) for x in prev_r}   # 새 꼴 {cid: {scope…}}·옛 꼴 {cid: [까닭]} 모두 카드 id가 키

    errors: list[str] = []
    cdir = cards_dir_of(doc)
    cards = _load_cards(cdir, errors)
    for e in errors:   # 깨진 카드 — 아래에서 회차 백업으로 되돌리거나 보존 확인 못 함으로 둔다
        print(f"[경고] {e}", file=sys.stderr)
    status: dict[str, str] = {}   # 지적 id -> fixed | kept | remaining | retry
    why: dict[str, str] = {}
    by_card: dict[str, list[dict]] = {}
    for f in findings:
        by_card.setdefault(str(f["target"]), []).append(f)

    from techdoc_core.edit.candidates import ledger_book, term_glossed_at_first
    from techdoc_core.edit.review_file import EditReview, edit_review_path, term_words_of

    try:
        review = EditReview.model_validate(json.loads(edit_review_path(doc, round_no).read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError):
        review = None

    from techdoc_core.edit.candidates import candidates_path

    cand_surf: dict[tuple[str, str], list[str]] = {}   # (카드, 용어 공백 접음) → 원고 글자(Task 8e 리뷰)
    for c in (_read_json(candidates_path(doc, round_no), {}) or {}).get("terms") or []:
        if isinstance(c, dict) and c.get("surface"):
            cand_surf[(str(c.get("card_id", "")), re.sub(r"\s+", "", str(c.get("term", ""))))] = list(c["surface"])

    def newly_glossed(before: dict, cur: dict, f: dict) -> bool:
        """term 지적 — 그 용어의 첫 자리 앞(같은 문장 포함)에 풀이 꼴이 새로 생겼으면 고침(Task 8d). 후보의 원고 글자
        (`surface`)도 용어 자리로 본다(「p 값」 후보의 `p=`)."""
        if f.get("kind") != "term":
            return False
        tg = str(f.get("target", ""))
        q = re.sub(r"\s+", "", str(f.get("quote", "")))
        words = term_words_of(f, review)
        if review is not None:   # 원고 글자가 quote에 든 결함 판정 용어(「p 값」 판정 · quote `p=0.03`)
            words += [j.term for j in review.terms if j.card_id == tg and j.verdict in ("늦은 풀이", "풀이 없음")
                      and any(re.sub(r"\s+", "", x) in q
                              for x in cand_surf.get((tg, re.sub(r"\s+", "", j.term)), []) if x)]
        for w in dict.fromkeys(words):
            sf = cand_surf.get((tg, re.sub(r"\s+", "", w)), [])
            if term_glossed_at_first(cur, w, sf) and not term_glossed_at_first(before, w, sf):
                return True
        return False

    def unchanged(before: dict, cur: dict, quote: str) -> bool:
        sents = quote_sentences(before, quote)
        if sents is None:   # 잎에 걸친 인용 — 옛 판정(인용이 남았는가)
            return squash(quote) in squash(card_text(cur))
        stream = sentence_stream(cur)
        return any(sentences_kept(stream, pcs) for _p, pcs in sents)

    restored: dict[str, dict] = {}
    unverified: dict[str, str] = {}
    befores: dict[str, dict] = {}
    excused_nums: dict[str, dict[str, str]] = {}   # 카드 → {지적 문장과 함께 지운 수치: 지적 id}
    # 그 회차 판정 inputs의 카드 해시(검토 때 카드) — 빈 값은 없는 것으로 본다
    review_hash = {i.card_id: i.sha256 for i in review.inputs if i.sha256} if review is not None else {}
    for cid, fs in by_card.items():
        card = cards.get(cid)
        backup = edit_backup_path(doc, cid, round_no, cdir)  # 회차 백업만 — 작성자가 더 만든 백업은 기준이 아니다
        before = _read_json(backup, None) if backup.is_file() else None
        if card is None:
            # 카드가 없거나 JSON이 깨졌다 — 고침으로 치지 않는다. 회차 백업이 있으면 카드 통째로 되돌린다
            reviewed = review_hash.get(cid)
            stale = (isinstance(before, dict) and bool(reviewed)
                     and hashlib.sha256(backup.read_bytes()).hexdigest() != reviewed)
            if stale:
                # 회차 백업이 검토 때 카드와 다르다 — 그것으로 덮으면 검토 뒤 고침이 사라질 수 있다
                unverified[cid] = f"{CARD_READ_FAILED} · {STALE_BACKUP}"
                for f in fs:
                    status[str(f["id"])] = "remaining"
                    why[str(f["id"])] = f"보존 확인 못 함 — {CARD_READ_FAILED}, {STALE_BACKUP}"
            elif isinstance(before, dict):
                dst = cdir / f"{cid}_card.json"
                if dst.is_file():   # 깨진 카드를 덮기 전에 바이트 그대로 남긴다
                    from datetime import datetime, timezone

                    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    keep = cdir / "_backup" / f"{cid}_card.broken.{stamp}.json"
                    keep.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(dst, keep)
                    print(f"[경고] 깨진 카드 사본: {keep}", file=sys.stderr)
                shutil.copyfile(backup, dst)
                cards[cid] = before
                restored[cid] = {"scope": "card", "paths": [], "why": [CARD_READ_FAILED]}
                final = cid in prev_restored or round_no >= MAX_EDIT_ROUNDS
                for f in fs:
                    status[str(f["id"])] = "remaining" if final else "retry"
                    why[str(f["id"])] = "되돌림: " + CARD_READ_FAILED
            else:
                unverified[cid] = f"{CARD_READ_FAILED} · 백업 없음 — 보존을 확인하지 못함"
                for f in fs:
                    status[str(f["id"])] = "remaining"
                    why[str(f["id"])] = f"보존 확인 못 함 — {CARD_READ_FAILED}, 회차 백업 없음"
            continue
        if not isinstance(before, dict):
            # 보존을 확인하지 못한 카드는 고침으로 치지 않는다
            unverified[cid] = "백업 없음 — 보존을 확인하지 못함"
            for f in fs:
                status[str(f["id"])] = "remaining"
                why[str(f["id"])] = "보존 확인 못 함 — 회차 백업 없음"
            continue
        befores[cid] = before
        for f in fs:
            i = str(f["id"])
            if not unchanged(before, card, str(f["quote"])) or newly_glossed(before, card, f):
                status[i] = "fixed"
            elif i in kept_in:
                status[i], why[i] = "kept", str(kept_in[i])
            else:
                status[i], why[i] = "remaining", "문장 그대로 — 지적 자리의 문장이 고치기 전과 같다"
        restored_flag = any(f["kind"] == "summary_condition" and status[str(f["id"])] == "fixed" for f in fs)
        excused = numbers_with_findings(before, card, fs)   # 지적 문장과 함께 지운 수치(측정 3)
        if excused:
            excused_nums[cid] = excused
        kw = {"chart_numbers": chart_numbers_of(doc, cid), "chapter_text": chapter_text_of(cards, cid),
              "summary_restored": restored_flag, "excused_numbers": set(excused)}
        detail = check_preserve_detail(before, card, **kw)
        if not detail:
            continue
        bad = [m for m, _t in detail]
        culprits = set().union(*(t for _m, t in detail))
        scope, paths, new_card = "card", [], before
        rv = revert_fields(before, card, culprits)
        if rv is not None and not check_preserve(before, rv[0], **kw):
            scope, (new_card, paths) = "fields", rv
        dst = cdir / f"{cid}_card.json"
        if scope == "card":
            shutil.copyfile(backup, dst)
            hit = fs
        else:
            dst.write_text(json.dumps(new_card, ensure_ascii=False, indent=2), encoding="utf-8")
            hit = []
            for f in fs:   # 지적이 걸린 잎 = 백업 카드에서 그 quote를 품은 잎(못 찾으면 걸린 것으로 본다)
                sents = quote_sentences(before, str(f["quote"]))
                if sents is None or any(p in paths for p, _s in sents):
                    hit.append(f)
        cards[cid] = new_card
        restored[cid] = {"scope": scope, "paths": paths, "why": bad}
        final = cid in prev_restored or round_no >= MAX_EDIT_ROUNDS
        for f in hit:
            i = str(f["id"])
            status[i] = "remaining" if final else "retry"
            why[i] = "되돌림: " + "; ".join(bad)

    # 되돌린 칸·카드에서 되살아난 수치는 「함께 지운 수치」가 아니다 — 되돌림 뒤 카드로 다시 거른다(측정 3 리뷰)
    for cid in list(excused_nums):
        still = numbers_in(card_text(cards.get(cid) or {}))
        excused_nums[cid] = {n: i for n, i in excused_nums[cid].items() if n not in still}
        if not excused_nums[cid]:
            del excused_nums[cid]
    ledger_notes = _ledger_drops(ledger_book(doc) if befores else None, befores, cards)
    from techdoc_core.edit.preserve import refs_newly_attached

    # 근거 새로 붙음(Task 8f) — 편집 전에 그 REF가 없던 문장에 붙은 REF. 막지 않는다(발췌로 지지되는 옮김도 있다)
    # 캡션에 붙은 것은 따로(지시문이 허용한 자리라도 사람이 확인하게, 리뷰)
    ref_attached = [{"card_id": cid, "ref": r, "sentence": sent}
                    for cid, before in befores.items() for r, sent in refs_newly_attached(before, cards.get(cid) or {})]
    ref_attached_caption = [{"card_id": cid, "ref": r, "sentence": sent} for cid, before in befores.items()
                            for r, sent in refs_newly_attached(before, cards.get(cid) or {}, captions=True)]
    out = doc / EDIT_DIR / f"edit_result_r{round_no}.json"
    _inherit_same_round(out, findings, status, why, restored)
    ids = [str(f["id"]) for f in findings]
    fixed = [i for i in ids if status.get(i) == "fixed"]
    kept = {i: why[i] for i in ids if status.get(i) == "kept"}
    retry = [i for i in ids if status.get(i) == "retry"]
    remaining = [i for i in ids if status.get(i) == "remaining"]
    carry = [{"id": str(f["id"]), "target": str(f["target"]), "kind": f.get("kind", ""),
              "quote": f.get("quote", ""), "fix": f.get("fix", ""), "status": status[str(f["id"])],
              "why": why.get(str(f["id"]), "")}
             for f in findings if status.get(str(f["id"])) in ("kept", "remaining", "retry")]
    carry += _dropped_carry(handoff.get("dropped"))
    # 고침·되돌림을 마친 직후 대상 카드 해시 — qc PLG-edit이 그 뒤 또 바뀐 카드를 잡는 기준(병합 단계와 같은 방식)
    after_hashes = {}
    for cid in by_card:
        cf = cdir / f"{cid}_card.json"
        if cf.is_file():
            after_hashes[cid] = hashlib.sha256(cf.read_bytes()).hexdigest()
    result = {"fixed": fixed, "kept": kept, "retry": retry, "remaining": remaining, "restored": restored,
              "unverified": unverified, "after_hashes": after_hashes, "carry": carry, "ref_attached": ref_attached,
              "ref_attached_caption": ref_attached_caption, "numbers_with_findings": excused_nums}
    if out.is_file():   # 같은 회차 재실행 — 앞 결과를 덮기 전에 남긴다
        shutil.copyfile(out, out.with_name(f"edit_result_r{round_no}.prev.json"))
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[고침 확인] 고침 {len(fixed)} · kept {len(kept)} · 재시도 {len(retry)} · 남음 {len(remaining)}"
          f" · 되돌림 {len(restored)} → {out}")
    for cid, r in restored.items():
        where = "카드 통째" if r["scope"] == "card" else "칸 " + ", ".join(r["paths"])
        print(f"  되돌림 {cid} ({where}): " + "; ".join(r["why"]))
    for cid, nums in excused_nums.items():   # 막지 않는다 — 지우라고 한 문장 속 숫자(측정 3)
        print(f"[알림] 지적 문장과 함께 지운 수치: {cid} " + " · ".join(f"{n}({i})" for n, i in nums.items()))
    for ln in ledger_notes:   # 막지 않는다 — 정당한 삭제일 수 있다
        print(f"[알림] {ln}")
    for x in ref_attached:   # 막지 않는다 — 그 문장 내용이 그 REF 발췌에 있는지 다음 회차 검토자·사용자가 본다
        print(f"[알림] 근거 새로 붙음: {x['card_id']} {x['ref']} — {x['sentence'][:30]}")
    for x in ref_attached_caption:   # 캡션 옮김 — 카드에 그 REF가 안 남아 붙인 허용 자리일 수 있다(사람 확인)
        print(f"[알림] 근거 새로 붙음(캡션): {x['card_id']} {x['ref']} — {x['sentence'][:30]}")
    return 3 if (retry or remaining) else 0


CARD_READ_FAILED = "카드 읽기 실패"
STALE_BACKUP = "백업이 검토 때 카드와 다름 — 되돌리지 않음"
_CARRIED_WHY = ("되돌림",)


def _inherit_same_round(out: Path, findings: list[dict], status: dict[str, str], why: dict[str, str],
                        restored: dict[str, dict]) -> None:
    """같은 회차 `--after`를 다시 돌려도 앞 실행의 되돌림 기록이 사라지지 않게 한다(멱등).

    앞 결과(`edit_result_r<N>.json`)의 `restored`를 카드마다 이어받고(이번에 새로 되돌린 카드는 이번 것), carry의
    retry·remaining 가운데 까닭이 되돌림인 지적은 같은 id·같은 카드·같은 인용이고 이번에
    고침·kept가 아니면 앞 상태와 까닭을 그대로 둔다 — 되돌린 카드는 백업과 같아 두 번째 실행에서는
    「문장 그대로」로만 보이기 때문이다."""
    from techdoc_core.edit.preserve import squash

    prev = _read_json(out, None) if out.is_file() else None
    if not isinstance(prev, dict):
        return
    for cid, r in (prev.get("restored") or {}).items():
        if isinstance(r, dict):
            restored.setdefault(str(cid), r)
    by_id = {str(f["id"]): f for f in findings}
    for c in prev.get("carry") or []:
        if not isinstance(c, dict) or c.get("status") not in ("retry", "remaining"):
            continue
        i, w = str(c.get("id", "")), str(c.get("why", ""))
        f = by_id.get(i)
        if (f is None or not w.startswith(_CARRIED_WHY) or status.get(i) in ("fixed", "kept")
                or str(f.get("target")) != str(c.get("target"))
                or squash(str(f.get("quote", ""))) != squash(str(c.get("quote", "")))):
            continue
        status[i], why[i] = str(c["status"]), w


def _ledger_drops(book, befores: dict[str, dict], cards: dict[str, dict]) -> list[str]:
    """고치기 전(회차 백업)보다 카드의 용어 대장 표준 용어 건수가 준 줄(Task 8d) — 대장이 없으면 빈 목록."""
    if book is None:
        return []
    from techdoc_core.edit.preserve import card_text, squash

    out: list[str] = []
    for cid, before in befores.items():
        a, b = squash(card_text(before)), squash(card_text(cards.get(cid) or {}))
        for term in book.terms:
            n0, n1 = a.count(term), b.count(term)
            if n1 < n0:
                out.append(f"{cid} 용어 대장 표준 용어 「{term}」 {n0}→{n1}곳 — 표준 용어를 지운 고침인지 확인")
    return out


def run_candidates(doc: Path, round_no: int) -> int:
    """훑음 대상 카드의 판정 후보를 `edit/candidates_r<N>.json`에 쓴다 — 결정론(같은 카드면 같은 바이트)."""
    from techdoc_core.edit.candidates import write_candidates
    from techdoc_core.qc.adapters import _load_cards

    errors: list[str] = []
    cdir = cards_dir_of(doc)
    cards = _load_cards(cdir, errors)
    for e in errors:
        print(f"[경고] {e}", file=sys.stderr)
    if not cards:
        print(f"[ERR] 카드가 없음: {cdir}", file=sys.stderr)
        return 4
    path, data = write_candidates(doc, round_no, cards)
    print(f"[후보] {round_no}회차 — 대상 카드 {len(data['targets'])} · 용어 {len(data['terms'])}"
          f" · 여러 낱말 묶음 {len(data['variants'])} · 도표 겹침 문장 {len(data['figure_overlaps'])} → {path}")
    from techdoc_core.edit.candidates import TERM_SOURCES

    by_src = {s: sum(1 for t in data["terms"] if t.get("source") == s) for s in TERM_SOURCES}
    unglossed = sum(1 for t in data["terms"] if not t.get("glossed_at_first"))
    print("  용어 출처별 " + " · ".join(f"{s} {n}" for s, n in by_src.items())
          + f" · 첫 자리 미풀림(판정 강제) {unglossed}")
    return 0


def run_backup(doc: Path, round_no: int) -> int:
    """넘길 지적의 대상 카드마다 회차 백업 `cards/_backup/<id>_card_pre_edit_r<N>.json` — 이미 있으면 그대로 둔다."""
    from techdoc_core.edit.preserve import make_edit_backups
    from techdoc_core.edit.review_file import handoff_path

    handoff = _read_json(handoff_path(doc, round_no), None)
    if not isinstance(handoff, dict) or not isinstance(handoff.get("findings"), list):
        print(f"[ERR] handoff_r{round_no}.json을 읽지 못함 — 먼저 --review", file=sys.stderr)
        return 4
    targets = sorted({str(f["target"]) for f in handoff["findings"] if isinstance(f, dict) and "target" in f})
    try:
        made, had = make_edit_backups(doc, round_no, targets, cards_dir_of(doc))
    except OSError as e:
        print(f"[ERR] 백업 실패: {e}", file=sys.stderr)
        return 4
    print(f"[백업] {round_no}회차 — 새로 {len(made)} · 이미 있음 {len(had)}"
          + (": " + ", ".join(made) if made else ""))
    return 0


def _round_of(path: Path) -> int:
    return int(re.search(r"_r(\d+)\.json$", path.name).group(1))


def run_report(doc: Path) -> int:
    """모든 회차를 합친 남은 지적 — 줄마다 회차(r1/r2) 표시.

    마지막 회차의 remaining + 앞 회차의 kept·unverified·remaining 가운데 뒤 회차에서 같은 자리(대상 카드·인용)가
    fixed되지 않은 것 + 회차마다 넘기지 않은 지적(dropped). 지적 id는 회차마다 새로 매기므로 자리로 견준다.
    남음 줄 끝에 carry의 까닭(문장 그대로·되돌림·보존 확인 못 함)을 붙이고, 2회차 이후 handoff의 `untouched`
    (직전 회차에 손대지 않은 글의 새 지적) 수를 [참고] 한 줄로 알린다. 남은 term 지적 가운데 뒤 회차 판정 파일이
    같은 카드·같은 용어를 「풀림」으로 판정한 것은 남음에서 빼고 [검토자 해소]로 따로 센다(Task 8d).
    넘기지 않은 지적(dropped)을 뒤 회차가 다시 내 고쳤으면(`reraise_of`가 그 id, 또는 같은 카드·kind·quote 품음)
    「넘기지 않음」에서 빼고 [뒤 회차 해소]로 따로 센다(Task 8e).
    """
    d = Path(doc) / "edit"
    from techdoc_core.edit.preserve import result_files

    results = result_files(d)
    if not results:
        print("[ERR] 편집 결과(edit_result_r*.json)가 없음", file=sys.stderr)
        return 4
    rounds = [_round_of(p) for p in results]
    res = {n: (_read_json(p, {}) or {}) for n, p in zip(rounds, results, strict=True)}
    hand = {n: (_read_json(d / f"handoff_r{n}.json", {}) or {}) for n in rounds}
    found = {n: {str(f["id"]): f for f in hand[n].get("findings", []) if isinstance(f, dict)} for n in rounds}

    def spot(f: dict) -> tuple[str, str]:
        return str(f.get("target", "")), _squash(str(f.get("quote", "")))

    fixed_spots = {n: {spot(found[n][i]) for i in res[n].get("fixed", []) if i in found[n]} for n in rounds}
    fixed_cards = {n: {s[0] for s in fixed_spots[n]} for n in rounds}

    def resolved_later(n: int, f: dict) -> bool:
        return any(spot(f) in fixed_spots[m] for m in rounds if m > n)

    # 뒤 회차 검토자가 같은 카드·같은 용어를 「풀림」으로 판정한 자리(Task 8d) — 남음에서 빼고 「검토자 해소」로 센다
    glossed_later: dict[int, set[tuple[str, str]]] = {}
    for rp in sorted(d.glob("edit_review_r*.json"), key=_round_of):
        data = _read_json(rp, {}) or {}
        glossed_later[_round_of(rp)] = {
            (str(j.get("card_id", "")), re.sub(r"\s+", "", str(j.get("term", ""))))
            for j in data.get("terms") or [] if isinstance(j, dict) and j.get("verdict") == "풀림" and j.get("term")}

    from techdoc_core.edit.review_file import EditReview, term_words_of

    def _review_of(n: int):
        try:
            return EditReview.model_validate(_read_json(d / f"edit_review_r{n}.json", None))
        except ValidationError:
            return None

    reviews = {n: _review_of(n) for n in rounds}

    def reviewer_resolved(n: int, f: dict) -> bool:
        """지적 용어(그 회차 판정으로 정함)와 같은 카드·같은 용어(띄어쓰기 접음)의 뒤 회차 「풀림」만 인정한다."""
        if f.get("kind") != "term":
            return False
        tg = str(f.get("target", ""))
        words = {re.sub(r"\s+", "", w) for w in term_words_of(f, reviews.get(n))}
        return any(c == tg and t in words for m, spots in glossed_later.items() if m > n for c, t in spots)

    used: set[tuple[int, str]] = set()   # 해소 짝으로 이미 쓴 뒤 회차 지적 — 짝은 일대일(Task 8e 리뷰)

    def _pairable(a: str, b: str) -> bool:
        """품음 짝 — 짧은 쪽이 8자 이상이거나 문장 꼴(마침표·「다」로 끝남)일 때만(낱말 하나 quote로 짝 짓지 않게)."""
        short = min(a, b, key=len)
        return bool(a and b and (a in b or b in a) and (len(short) >= 8 or re.search(r"(?:[.!?]|다)$", short)))

    def dropped_resolved_by(n: int, x: dict) -> str:
        """dropped 지적을 뒤 회차가 다시 내 고쳤으면 그 「r<m> id」(Task 8e). 짝: 뒤 회차 fixed 지적 가운데
        `reraise_of`가 그 id인 것을 먼저, 없으면 같은 카드·같은 kind이고 quote가 한쪽이 다른 쪽을 품는 것(`_pairable`,
        다른 dropped를 `reraise_of`로 가리키는 지적은 아님). 한 지적은 한 dropped와만 짝짓는다."""
        tg, kind, q = str(x.get("target", "")), str(x.get("kind", "")), _squash(str(x.get("quote", "")))
        xid = str(x.get("id", ""))
        later = [(m, i, found[m][i]) for m in rounds if m > n for i in res[m].get("fixed", [])
                 if i in found[m] and (m, i) not in used]
        hit = next(((m, i) for m, i, f in later if str(f.get("reraise_of", "")) == xid), None)
        if hit is None:
            hit = next(((m, i) for m, i, f in later if not f.get("reraise_of")
                        and str(f.get("target", "")) == tg and str(f.get("kind", "")) == kind
                        and _pairable(q, _squash(str(f.get("quote", ""))))), None)
        if hit is None:
            return ""
        used.add(hit)
        return f"r{hit[0]} {hit[1]}"

    last = rounds[-1]
    lines: list[str] = []
    resolved: list[str] = []
    settled: list[str] = []
    notes: list[str] = []   # handoff의 untouched — 결과 파일이 아직 없는 회차도 본다
    for hp in sorted(d.glob("handoff_r*.json"), key=_round_of):
        unt = [str(x) for x in ((_read_json(hp, {}) or {}).get("untouched") or [])]
        if unt:
            notes.append(f"r{_round_of(hp)} 직전 회차에 손대지 않은 글의 새 지적 {len(unt)}건: " + ", ".join(unt))
    for n in rounds:
        r, fs = res[n], found[n]
        carry_why = {str(c.get("id")): str(c.get("why", "")) for c in (r.get("carry") or []) if isinstance(c, dict)}
        for x in hand[n].get("dropped", []):
            later = dropped_resolved_by(n, x)
            if later:
                settled.append(f"r{n} {x.get('id', '')} → {later}")
                continue
            lines.append(f"r{n} 넘기지 않음 {x.get('id', '')}: {x.get('why', '')}")
        for i in r.get("remaining", []):
            f = fs.get(i, {})
            if n != last and resolved_later(n, f):
                continue
            if reviewer_resolved(n, f):
                resolved.append(f"r{n} {i} [{f.get('kind', '')}] {f.get('target', '')}")
                continue
            tail = f" ({carry_why[i]})" if carry_why.get(i) else ""
            lines.append(f"r{n} 남음 {i} [{f.get('kind', '')}] {f.get('target', '')}: {f.get('quote', '')}{tail}")
        for i, why in (r.get("kept") or {}).items():
            f = fs.get(i, {})
            if n != last and resolved_later(n, f):
                continue
            lines.append(f"r{n} 작성자가 고치지 않음 {i} [{f.get('kind', '')}] {f.get('target', '')}: {why}")
        for cid, why in (r.get("unverified") or {}).items():
            later_ok = any(cid in fixed_cards[m] and cid not in (res[m].get("unverified") or {})
                           for m in rounds if m > n)
            if not later_ok:
                lines.append(f"r{n} 보존 확인 못 함 {cid}: {why}")
    if not lines:
        print(f"[편집 보고] 남은 지적 없음 (회차 {last})")
    else:
        print(f"[편집 보고] 회차 {last}까지 남은 것 {len(lines)}줄")
        for ln in lines:
            print(ln)
    if settled:   # 남은 지적이 아니다 — 넘기지 않은 지적을 뒤 회차가 다시 내 고쳤다
        print(f"[뒤 회차 해소] {len(settled)}건: " + ", ".join(settled))
    if resolved:   # 남은 지적이 아니다 — 뒤 회차 검토자가 「풀림」으로 판정했다
        print(f"[검토자 해소] {len(resolved)}건: " + ", ".join(resolved))
    attached = {n: (len(res[n].get("ref_attached") or []), len(res[n].get("ref_attached_caption") or []))
                for n in rounds}
    if any(a or c for a, c in attached.values()):   # 기록만 — 지운 문장의 근거를 옮겨 붙인 자리(Task 8f), 캡션 따로
        print(f"[참고] 근거 새로 붙음 {sum(a for a, _c in attached.values())}건 · "
              f"캡션 {sum(c for _a, c in attached.values())}건 ("
              + " · ".join(f"r{n} {a}+{c}" for n, (a, c) in attached.items() if a or c)
              + ") — 그 문장·캡션 내용이 REF 발췌에 있는지 확인")
    for ln in notes:   # 기록만 — 남은 지적이 아니라 회차 사이 판정이 흔들렸는지 볼 참고
        print(f"[참고] {ln}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(prog="edit_check", description="편집 검토 판정 확인")
    ap.add_argument("--doc", required=True, help="출력 폴더(cards/·edit/가 있는 곳)")
    ap.add_argument("--round", type=int, default=None, dest="round_no", help="검토 회차")
    ap.add_argument("--candidates", action="store_true", help="판정할 후보 추출(용어·여러 낱말·도표 겹침)")
    ap.add_argument("--review", action="store_true", help="판정 파일 확인(훑음·인용)")
    ap.add_argument("--after", action="store_true", help="고침·보존 확인(되돌림)")
    ap.add_argument("--status", action="store_true", help="편집 순환 상태 한 줄(none|in_progress|done)")
    ap.add_argument("--json", action="store_true",
                    help="--status를 JSON으로 — {status, round, remaining_total}(마지막 결과 회차·남은 지적 수)")
    ap.add_argument("--backup", action="store_true", help="고치기 전 회차 백업(넘길 지적의 대상 카드)")
    ap.add_argument("--report", action="store_true", help="모든 회차를 합친 남은 지적 목록")
    ap.add_argument("--restart", action="store_true",
                    help="처음부터 다시 — 앞 회차 파일·회차 백업을 edit/_prev_<시각>/로 옮김(지우지 않음)")
    args = ap.parse_args(argv)
    if args.status:
        from techdoc_core.edit.preserve import edit_remaining, edit_status
        st = edit_status(Path(args.doc))
        if args.json:   # 기계 읽기 — 마지막 회차 남은 지적 수(측정 3)
            print(json.dumps({"status": st, **edit_remaining(Path(args.doc))}, ensure_ascii=False))
        else:
            print(st)
        return 0
    if args.report:
        return run_report(Path(args.doc))
    if args.restart:
        from techdoc_core.edit.preserve import restart_edit

        try:
            moved = restart_edit(Path(args.doc), cards_dir_of(Path(args.doc)))
        except OSError as e:
            print(f"[ERR] 옮기지 못함: {e}", file=sys.stderr)
            return 4
        print(f"[다시 시작] 앞 회차 파일 → {moved} · 다음: 1회차 ⓪(--candidates --round 1)부터")
        return 0
    if not (args.review or args.after or args.backup or args.candidates):
        print("[ERR] 동작을 고르세요: --candidates · --review · --backup · --after · --report · --status · --restart",
              file=sys.stderr)
        return 2
    if args.round_no is None:
        print("[ERR] --round N이 필요합니다", file=sys.stderr)
        return 2
    if args.candidates:
        return run_candidates(Path(args.doc), args.round_no)
    if args.backup:
        return run_backup(Path(args.doc), args.round_no)
    if args.after:
        return run_after(Path(args.doc), args.round_no)
    return run_review(Path(args.doc), args.round_no)


if __name__ == "__main__":
    sys.exit(main())
