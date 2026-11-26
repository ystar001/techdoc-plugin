"""`deck_build` — 설계 YAML → PPTX 발표자료 (v1.12-h2, 결정 E23-1).

사용법 (발표 생성기와 같은 인자 — 스킬 껍데기가 그대로 넘긴다):
    python -m scripts.deck_build --config deck.yaml [spec.yaml …] [--out X.pptx]
        [--date YYYY-MM-DD] [--word-wrap on|off] [--theme-file 테마.yaml] [--report-dir 덱 폴더]

- 설계 파일을 주지 않으면 설정 `specs` 순서대로 읽는다. 출력은 `--out` > 설정 `out`(설정 폴더 기준) >
  첫 설계 파일 이름의 `.pptx`.
- `--word-wrap`: 한글 어절 줄바꿈 — 설정·설계 파일 `options`보다 우선한다.
- `--theme-file`: 원본 꼴 테마 파일(`name·font·colors·cover·timeline_shades`)로 덱 토큰을 덮는다(설정
  `theme: <파일>.yaml`보다 우선).
- 그림 경로는 설계 파일 기준 상대 경로 → 설정 폴더 기준으로 바꿔 IR에 싣는다(생성기는 설정 폴더 기준으로 찾는다).
- 경고는 원본처럼 `  ! …` 줄로 — 용량 상한(capacity)·넘침 예측(overflow_pred)·그림 없음(missing_image)·
  칸 맞춤 축소(shrink)·최소 크기 아래(below_min).
- `--report-dir`(v1.12-h4): 넘침 예측(`overflow_pred` 경고)을 덱 폴더 `overflow_report.json`의 `pred` 출처로
  싣는다(덱 IR 지문 포함) — qc V97이 막음으로 읽는다. 주지 않으면 파일을 쓰지 않는다(원본 호환).
- `--date`가 없으면 `SOURCE_DATE_EPOCH` 날짜, 그것도 없으면 오늘(원본 CLI 호환 — 라이브러리는 오늘을 쓰지 않음).

종료 코드: 0 성공(경고가 있어도) · 2 입력 없음 · 3 선택 의존성 [deck] 없음 · 4 설정·설계 파일 오류 ·
6 덱 글꼴 없음. LLM 0회.
"""
from __future__ import annotations

import argparse
import os
import sys
import warnings
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts._cli_utf8 import ensure_utf8_streams
from techdoc_core.deck.ir import DeckIR, build_deck_ir
from techdoc_core.deck.spec import (
    DeckConfig,
    DeckLimitWarning,
    SlideSpec,
    load_deck_config,
    load_legacy_theme,
    load_spec,
)
from techdoc_core.design.tokens import Tokens, load_tokens

__all__ = ["load_deck", "main", "resolve_out"]


def _rel(src: str, spec_dir: Path, base_dir: Path) -> str:
    p = Path(src)
    if p.is_absolute():
        return src
    try:
        return Path(os.path.relpath((spec_dir / p).resolve(), base_dir.resolve())).as_posix()
    except ValueError:  # 다른 드라이브
        return (spec_dir / p).resolve().as_posix()


def _rebase_images(sp: SlideSpec, spec_dir: Path, base_dir: Path) -> SlideSpec:
    """그림 경로(설계 파일 기준) → 설정 폴더 기준. 같은 폴더면 그대로."""
    if spec_dir.resolve() == base_dir.resolve():
        return sp
    body = dict(sp.body)

    def vis(v: Any) -> Any:
        if isinstance(v, dict) and v.get("kind") == "image" and v.get("src"):
            return {**v, "src": _rel(str(v["src"]), spec_dir, base_dir)}
        return v

    if isinstance(body.get("image"), dict) and body["image"].get("src"):
        body["image"] = {**body["image"], "src": _rel(str(body["image"]["src"]), spec_dir, base_dir)}
    for k in ("image", "logo"):
        if isinstance(body.get(k), str):
            body[k] = _rel(body[k], spec_dir, base_dir)
    if body.get("side"):
        body["side"] = vis(body["side"])
    if body.get("visuals"):
        body["visuals"] = [vis(v) for v in body["visuals"]]
    return sp.model_copy(update={"body": body})


def _theme_path(name: str, base_dir: Path) -> Path:
    p = Path(name)
    if not p.is_absolute() and not p.exists():
        p = base_dir / name
    return p


def load_deck(config_path: str | Path, specs: list[str | Path] | None = None, *,
              theme_file: str | Path | None = None,
              word_wrap: bool | None = None) -> tuple[DeckConfig, DeckIR, Tokens]:
    """설정·설계 파일 → (설정, 덱 IR, 덱 토큰). 용량 상한 경고는 생성기가 장마다 다시 알린다."""
    config = load_deck_config(config_path)
    paths = [Path(p) for p in specs] if specs else config.spec_paths()
    slides: list[SlideSpec] = []
    seen: set[str] = set()
    for p in paths:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeckLimitWarning)
            loaded = load_spec(p)
        for sp in loaded:
            if sp.id in seen:
                warnings.warn(f"{p.name} [{sp.id}]: 같은 id가 앞 장에 있음", stacklevel=2)
            seen.add(sp.id)
            slides.append(_rebase_images(sp, p.parent, config.base_dir))
    ir = build_deck_ir(config, slides)
    if word_wrap is not None:
        ir.options["word_wrap"] = bool(word_wrap)
        for s in ir.slides:
            s["word_wrap"] = bool(word_wrap)
    tokens = load_tokens(media="deck", theme=config.theme)
    if theme_file is not None:
        tokens = load_legacy_theme(Path(theme_file), tokens)
    elif config.theme_file:
        tokens = load_legacy_theme(_theme_path(config.theme_file, config.base_dir), tokens)
    return config, ir, tokens


def resolve_out(config: DeckConfig, out: str | None, specs: list[str] | None) -> Path:
    if out:
        return Path(out)
    if config.out:
        return config.base_dir / config.out
    first = Path(specs[0]) if specs else (config.spec_paths() or [config.base_dir / "deck.yaml"])[0]
    return first.with_suffix(".pptx")


def _cli_date() -> str:
    """원본 CLI 호환 기본 기준일 — `SOURCE_DATE_EPOCH` 날짜, 없으면 오늘(원본 `--date` 기본값).
    라이브러리 `PptxDeckBuilder`는 오늘을 쓰지 않는다(고정값 1980-01-01)."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.strip().lstrip("-").isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc).date().isoformat()
    return date.today().isoformat()


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_streams()
    ap = argparse.ArgumentParser(description="설계 YAML → PPTX 발표자료 (결정적, LLM 0회)")
    ap.add_argument("specs", nargs="*", help="설계 파일(없으면 설정 specs 순서)")
    ap.add_argument("--config", help="deck.yaml (제목·기관·버전·바닥글·테마). 없으면 현재 폴더의 deck.yaml")
    ap.add_argument("--out", help="출력 .pptx")
    ap.add_argument("--date", help="표지 기준일(기본: SOURCE_DATE_EPOCH 날짜, 없으면 오늘)")
    ap.add_argument("--word-wrap", choices=["on", "off"],
                    help="한글 어절 단위 줄바꿈 (설정·설계 파일 options보다 우선)")
    ap.add_argument("--theme-file", help="원본 꼴 테마 파일(.yaml) — 덱 토큰을 덮는다")
    ap.add_argument("--report-dir", help="넘침 예측을 덱 폴더의 overflow_report.json에 싣는다(qc V97)")
    args = ap.parse_args(argv)

    cfg = Path(args.config) if args.config else Path("deck.yaml")
    if not cfg.is_file():
        print(f"오류: 설정 파일이 없음 — {cfg}", file=sys.stderr)
        return 2
    for sp in args.specs:
        if not Path(sp).is_file():
            print(f"오류: 설계 파일이 없음 — {sp}", file=sys.stderr)
            return 2
    try:
        from techdoc_core.deck.measure import FontMissingError
        from techdoc_core.deck.pptx_builder import PptxDeckBuilder
    except ImportError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 3
    from techdoc_core.deck.spec import DeckSpecError
    from techdoc_core.design.tokens import TokenLayerError

    ww = None if args.word_wrap is None else args.word_wrap == "on"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            config, ir, tokens = load_deck(cfg, args.specs or None, theme_file=args.theme_file,
                                           word_wrap=ww)
        except (DeckSpecError, TokenLayerError, FileNotFoundError) as e:
            print(f"오류: {e}", file=sys.stderr)
            return 4
    try:
        builder = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=args.date or _cli_date())
    except FontMissingError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 6
    out = resolve_out(config, args.out, args.specs or None)
    report = builder.build(ir, out)
    print(f"  → {out} ({report.slides}장)")
    for w in caught:
        print(f"  ! {w.message}")
    for w in report.warnings:
        print(f"  ! [{w['slide_id']}] {w['kind']}: {w['msg']}")
    if args.report_dir:
        from techdoc_core.deck.checks import ir_digest, items_from_build, write_overflow_report
        from techdoc_core.deck.ir import deck_ir_bytes, set_sources_base

        set_sources_base(ir, args.report_dir)  # 덱 폴더에 쓸 deck.json과 같은 바이트의 지문
        p = write_overflow_report(args.report_dir, "pred", items_from_build(report.warnings),
                                  digest=ir_digest(deck_ir_bytes(ir)))
        print(f"  → 넘침 예측 {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
