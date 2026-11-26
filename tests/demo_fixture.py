"""데모 동봉 승인 fixture(`tests/fixtures/demo/`)를 만든다 (v1.12-p6, 결정 E24, 설계 노트 6.2).

데모(`/techdoc-demo`)는 게이트를 끄지 않고 **승인된 기획서 fixture**를 동봉해 전체 게이트로 돈다. 이 파일이 그
fixture를 사람이 승인할 때와 같은 길로 만든다 — 12절과 같은 관점별 검토 파일(`plan_reviews.write_reviews`) →
승인 명령 CLI(`plan_gate approve --quote-stdin`, 문구는 표준 입력) → 목차 파생(`plan_gate outline`).
도장 시각은 `SOURCE_DATE_EPOCH`로 고정해 다시 만들어도 같은 바이트가 나온다(시험이 대조).

입력(손으로 고치는 원본): `plan/기획서.md` · `document_final.json` · `reference_list.json`.
산출(이 파일이 만듦 — `FIXTURE_FILES`): plan.json · approval.json · derived.json · reviews/*.json · draft_outline.json.
기획서를 고쳤으면 `python -m tests.demo_fixture`로 다시 만든다(플러그인 폴더에서). 에이전트가 사용자 대신 문서
기획을 승인하는 길이 아니다 — 플러그인 시험 자료를 만드는 개발 도구다(P0-14의 대상은 사용자 문서의 기획 승인).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
DEMO = PLUGIN / "tests" / "fixtures" / "demo"
INPUTS = ("plan/기획서.md", "document_final.json", "reference_list.json")
FIXTURE_FILES = ("plan/plan.json", "plan/approval.json", "plan/derived.json",
                 "plan/reviews/독자.json", "plan/reviews/분야 전문가.json", "plan/reviews/편집자.json",
                 "plan/reviews/디자이너.json", "draft_outline.json")
EPOCH = "1795651200"  # 2026-11-26T00:00:00Z — 도장 시각 고정(결정성)
QUOTE = "데모 동봉 기획서 rev1 — 플러그인 시험 자료로 이 판대로 진행한다"
ORIGIN = "tests/demo_fixture.py"


def build(dest) -> Path:
    """`dest`에 입력을 복사하고 검토 파일·승인 도장·파생 목차를 만든다. 반환: dest."""
    from scripts.plan_gate import write_outline
    from techdoc_core.plan import plan_sha256
    from tests.plan_reviews import write_reviews

    dest = Path(dest)
    for rel in INPUTS:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DEMO / rel, dest / rel)
    for p in write_reviews(dest):  # 줄끝을 LF로 — 운영체제가 달라도 같은 바이트
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
    token = plan_sha256(dest / "plan" / "기획서.md")[:8]
    env = {**os.environ, "SOURCE_DATE_EPOCH": EPOCH, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.plan_gate", "approve", "--doc", str(dest), "--typed", token,
         "--quote-stdin"], input=QUOTE.encode("utf-8"), cwd=PLUGIN, env=env, capture_output=True,
        check=False)
    if proc.returncode != 0:
        raise RuntimeError("승인 CLI 실패: " + proc.stderr.decode("utf-8", errors="replace"))
    # 출처 표시(검사하지 않는 칸) — 이 도장은 사람의 문서 승인이 아니라 시험 자료 생성기가 찍은 것(리뷰 1차 M5).
    # 도장 칸 검사(`stamp_problems`)는 정해진 칸만 보므로 더한 칸은 판정에 영향이 없다.
    ap = dest / "plan" / "approval.json"
    stamp = json.loads(ap.read_text(encoding="utf-8"))
    stamp["origin"] = ORIGIN
    ap.write_bytes((json.dumps(stamp, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    write_outline(dest)
    return dest


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        out = build(Path(tmp) / "demo")
        for rel in FIXTURE_FILES:
            (DEMO / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(out / rel, DEMO / rel)
    print(f"데모 fixture 갱신 — {DEMO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
