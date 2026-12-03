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

TechDoc 덱(`/techdoc-deck` ⑤, v1.12-h5):
    python -m scripts.deck_build --doc <out> --config <out>/render/deck/deck.yaml --formats web,pptx
        [--theme light|green|premium|slate | --theme-file P]

- `--doc`: 기획 게이트(`require_plan(<out>, "deck", formats)` — 형식 `web`은 기획서 매체 web_deck)와 콘티 승인
  관문(`require_storyboard`, 결정 E25)을 먼저 본다. 막히면 아무것도 쓰지 않고 종료 5. 통과하면 덱 IR을
  `<out>/render/deck/deck.json`에, PPTX를 같은 폴더(`--out`·설정 `out`이 없으면 `<덱 제목>.pptx`)에, 웹 덱을
  `<out>/render/deck/web/index.html`에 쓰고 넘침 예측을 덱 폴더 `overflow_report.json`에 싣는다(`--report-dir` 기본).
- `--doc`이 없어도 설정 폴더에 콘티(`storyboard_*.md`)가 있으면 그 폴더의 콘티 승인을 본다(같은 관문).
  콘티가 없는 설정 폴더(스킬 껍데기 사용)는 예전 그대로다.
- `--formats`(기본 pptx): `web`·`pptx` 쉼표 구분. `--theme`은 설정 `theme`을 덮는다. 인자 검사(형식·web/--draft에
  --doc 필요)는 무엇이든 쓰기 전에 한다 — 실패면 아무것도 쓰지 않고 종료 4.
- `--draft`(③ 시안, `--doc` 필요): 같은 관문을 거쳐 `<out>/render/deck/draft/`에만 쓴다(`deck.json`·`web/`·
  `시안.pptx`·`overflow_report.json`) — 정식 빌드(⑤)의 덱 IR·웹 덱·넘침 보고를 덮지 않는다.

종료 코드: 0 성공(경고가 있어도) · 2 입력 없음 · 3 선택 의존성 [deck] 없음 · 4 설정·설계 파일 오류 ·
5 기획 게이트·콘티 승인 관문 거부 · 6 덱 글꼴 없음. LLM 0회.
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
    DeckSpecError,
    SlideSpec,
    apply_meaning_colors,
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
              word_wrap: bool | None = None,
              theme: str | None = None,
              allow_slide_types: bool = True) -> tuple[DeckConfig, DeckIR, Tokens]:
    """설정·설계 파일 → (설정, 덱 IR, 덱 토큰). 용량 상한 경고는 생성기가 장마다 다시 알린다.
    `theme`은 설정 `theme`을 덮는다(`/techdoc-deck --theme`).

    설정 `slide_types`(사용자 장 유형 모듈, v1.12-h6)는 원본 생성기처럼 불러 `register(B)`를 부른다 — 설정이 적은
    모듈만 실행(원본과 같은 신뢰). `allow_slide_types=False`(TechDoc 덱 `--doc`)면 `DeckSpecError`."""
    config = load_deck_config(config_path)
    if theme:
        config = config.model_copy(update={"theme": theme})
    theme_path: Path | None = None
    if theme_file is not None:
        theme_path = Path(theme_file)
    elif config.theme_file:
        theme_path = _theme_path(config.theme_file, config.base_dir)
    api = None
    if config.slide_types:
        if not allow_slide_types:
            raise DeckSpecError("TechDoc 덱(--doc)은 설정 slide_types(사용자 장 유형 모듈 — 사용자 코드 실행)를 쓰지 "
                                f"않는다: {', '.join(config.slide_types)} — 외부 deck.yaml은 deck_build(--doc 없이)로")
        from techdoc_core.deck.legacy_api import load_user_types, read_theme

        api = load_user_types(config.slide_types, base_dir=config.base_dir, theme=read_theme(theme_path))
    paths = [Path(p) for p in specs] if specs else config.spec_paths()
    slides: list[SlideSpec] = []
    seen: set[str] = set()
    for p in paths:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeckLimitWarning)
            loaded = load_spec(p, dict(api.user) if api is not None else None)
        for sp in loaded:
            if sp.id in seen:
                warnings.warn(f"{p.name} [{sp.id}]: 같은 id가 앞 장에 있음", stacklevel=2)
            seen.add(sp.id)
            if sp.user_type is not None:  # 사용자 유형 — 원본 필드 그대로, 그림은 설계 파일 폴더 기준(원본과 같음)
                slides.append(sp.model_copy(update={"user_type": {
                    **sp.user_type, "spec_dir": _rel(".", p.parent, config.base_dir)}}))
            else:
                slides.append(_rebase_images(sp, p.parent, config.base_dir))
    ir = build_deck_ir(config, slides)
    ir.user_types = api
    if word_wrap is not None:
        ir.options["word_wrap"] = bool(word_wrap)
        for s in ir.slides:
            s["word_wrap"] = bool(word_wrap)
    tokens = load_tokens(media="deck", theme=config.theme)
    if theme_file is not None:
        tokens = load_legacy_theme(Path(theme_file), tokens)
    elif config.theme_file:
        tokens = load_legacy_theme(_theme_path(config.theme_file, config.base_dir), tokens)
    # 기획서 「색의 뜻」이 테마 기본과 다른 색을 정했으면 뜻 색을 덮는다(검증 F4 V-58)
    tokens = apply_meaning_colors(tokens, config.meaning_colors)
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


def main(argv: list[str] | None = None, *, shell: bool = False) -> int:
    """CLI. `shell=True`는 발표 스킬 껍데기(`scripts.deck_shell`)만 쓴다 — CLI 플래그가 아니다(v1.12-h6)."""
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
    ap.add_argument("--doc", help="TechDoc 출력 폴더 — 기획 게이트·콘티 승인을 보고 <out>/render/deck에 쓴다")
    ap.add_argument("--formats", default="pptx", help="만들 형식 web·pptx (쉼표 구분, 기본 pptx)")
    ap.add_argument("--theme", help="덱 테마(light·green·premium·slate) — 설정 theme을 덮는다")
    ap.add_argument("--draft", action="store_true",
                    help="시안 빌드(--doc 필요) — <out>/render/deck/draft/에만 쓴다(정식 덱 IR·웹 덱·넘침 보고 보존)")
    args = ap.parse_args(argv)

    # 인자 검사는 무엇이든 쓰기 전에(리뷰 1차 M4) — 실패면 아무것도 쓰지 않는다
    formats = [x.strip() for x in args.formats.split(",") if x.strip()]
    bad = [x for x in formats if x not in DECK_FORMATS]
    if not formats or bad:
        print(f"오류: 형식은 {', '.join(DECK_FORMATS)} 중에서 — 받은 값 {args.formats!r}", file=sys.stderr)
        return 4
    if "web" in formats and not args.doc:
        print("오류: 웹 덱은 --doc <출력 폴더>가 있어야 만든다(<out>/render/deck/web/) — 아무것도 쓰지 않음",
              file=sys.stderr)
        return 4
    if args.draft and not args.doc:
        print("오류: --draft는 --doc <출력 폴더>와 함께 쓴다(<out>/render/deck/draft/) — 아무것도 쓰지 않음",
              file=sys.stderr)
        return 4
    cfg = Path(args.config) if args.config else Path("deck.yaml")
    if not cfg.is_file():
        print(f"오류: 설정 파일이 없음 — {cfg}", file=sys.stderr)
        return 2
    for sp in args.specs:
        if not Path(sp).is_file():
            print(f"오류: 설계 파일이 없음 — {sp}", file=sys.stderr)
            return 2
    if shell and (args.doc or args.draft or formats != ["pptx"]):
        print("오류: 스킬 껍데기 build_deck은 외부 deck.yaml → PPTX 변환만 한다 — TechDoc 덱(--doc·--draft·web)은 "
              "/techdoc-deck으로 — 아무것도 쓰지 않음", file=sys.stderr)
        return 4
    if shell and not is_techdoc_deck_dir(cfg.parent):
        refused = None  # 외부 deck.yaml 변환 — 기획·콘티 게이트 밖(외부 원고 변환), 예전 생성기와 같다
    else:
        refused = _gates(args.doc, cfg.parent, formats)
    if refused is not None:
        return refused
    if "pptx" in formats:
        try:
            from techdoc_core.deck.measure import FontMissingError
            from techdoc_core.deck.pptx_builder import PptxDeckBuilder
        except ImportError as e:
            print(f"오류: {e}", file=sys.stderr)
            return 3
    from techdoc_core.design.tokens import TokenLayerError

    ww = None if args.word_wrap is None else args.word_wrap == "on"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            config, ir, tokens = load_deck(cfg, args.specs or None, theme_file=args.theme_file,
                                           word_wrap=ww, theme=args.theme, allow_slide_types=not args.doc)
        except (DeckSpecError, TokenLayerError, FileNotFoundError) as e:
            print(f"오류: {e}", file=sys.stderr)
            return 4
    date_s = args.date or _cli_date()
    report_dir = args.report_dir
    draft_dir: Path | None = None
    if args.doc:
        from techdoc_core.deck.storyboard import deck_dir

        if args.draft:
            draft_dir = deck_dir(args.doc) / DRAFT_DIR
            report_dir = str(draft_dir)
        else:
            report_dir = report_dir or str(deck_dir(args.doc))
    warns: list[dict] = []
    if "pptx" in formats:
        try:
            builder = PptxDeckBuilder(tokens, base_dir=config.base_dir, date=date_s)
        except FontMissingError as e:
            print(f"오류: {e}", file=sys.stderr)
            return 6
        out = resolve_out(config, args.out, args.specs or None)
        if draft_dir is not None and not args.out:
            out = draft_dir / "시안.pptx"
        elif args.doc and not args.out and not config.out:
            out = Path(report_dir) / f"{_safe_name(config.title)}.pptx"
        out.parent.mkdir(parents=True, exist_ok=True)
        from techdoc_core.deck.pptx_builder import DeckBuildError

        try:
            report = builder.build(ir, out)
        except DeckBuildError as e:
            print(f"오류: {e}", file=sys.stderr)
            return 4
        warns = report.warnings
        print(f"  → {out} ({report.slides}장)")
    for w in caught:
        print(f"  ! {w.message}")
    for w in warns:
        print(f"  ! [{w['slide_id']}] {w['kind']}: {w['msg']}")
    if draft_dir is not None:
        from techdoc_core.deck.ir import deck_ir_bytes, set_sources_base

        draft_dir.mkdir(parents=True, exist_ok=True)
        set_sources_base(ir, draft_dir)
        (draft_dir / "deck.json").write_bytes(deck_ir_bytes(ir))
        print(f"  → 시안 덱 IR {draft_dir / 'deck.json'}")
    elif args.doc:
        from techdoc_core.deck.ir import write_deck_ir

        print(f"  → 덱 IR {write_deck_ir(ir, args.doc)}")
    if "web" in formats:
        from techdoc_core.deck.html_deck import HtmlDeckExporter

        web = HtmlDeckExporter(tokens, base_dir=config.base_dir, date=date_s)
        index = web.export(ir, args.doc, web_dir=draft_dir / "web" if draft_dir is not None else None)
        print(f"  → {index} ({len(ir.slides)}장)")
        for w in web.warnings:
            print(f"  ! [web {w['slide_id']}] {w['kind']}: {w['msg']}")
    if report_dir and "pptx" in formats:
        from techdoc_core.deck.checks import ir_digest, items_from_build, write_overflow_report
        from techdoc_core.deck.ir import deck_ir_bytes, set_sources_base

        set_sources_base(ir, report_dir)  # 덱 폴더에 쓸 deck.json과 같은 바이트의 지문
        p = write_overflow_report(report_dir, "pred", items_from_build(warns),
                                  digest=ir_digest(deck_ir_bytes(ir)))
        print(f"  → 넘침 예측 {p}")
    return 0


DECK_FORMATS = ("web", "pptx")
DRAFT_DIR = "draft"  # 시안(③) 폴더 — <out>/render/deck/draft/ (h5 리뷰 1차 M8)
# 덱 형식 이름 → 기획서 매체(plan_gate FORMAT_MEDIA의 형식 이름)
_PLAN_FORMAT = {"web": "web_deck", "pptx": "pptx"}


def _safe_name(title: str) -> str:
    name = "".join("_" if ch in '<>:"/\\|?*' or ord(ch) < 32 else ch for ch in (title or "").strip())
    return name.strip(" .") or "deck"


TECHDOC_DECK_MARKERS = ("deck_outline.json", "storyboard_approval.json", "storyboard_history")


def is_techdoc_deck_dir(folder: Path) -> bool:
    """TechDoc 덱 폴더(`<out>/render/deck` 또는 `/techdoc-deck`이 남긴 뼈대·콘티 도장)인가 — 껍데기도 관문을 거친다.

    아니면 발표 스킬로 만든 외부 덱 폴더(옛 `storyboard_*.md`는 승인 도장 없는 콘티 메모)."""
    f = Path(folder).resolve()
    if f.name == "deck" and f.parent.name == "render":
        return True
    return any((f / m).exists() for m in TECHDOC_DECK_MARKERS)


def _gates(doc: str | None, cfg_dir: Path, formats: list[str]) -> int | None:
    """기획 게이트(`--doc`)·콘티 승인 관문. 막히면 종료 코드(5), 통과면 None. 아무것도 쓰지 않는다."""
    from techdoc_core.deck.storyboard import (
        StoryboardGateError,
        deck_dir,
        require_storyboard,
        storyboard_files,
    )
    from techdoc_core.plan.gate import (
        PLAN_REFUSED_EXIT,
        PlanGateError,
        plan_report_line,
        require_plan,
    )
    from techdoc_core.qc.config import ConfigError

    folders: list[tuple[Path, Path]] = []
    try:
        if doc:
            r = require_plan(doc, "deck", formats=[_PLAN_FORMAT[f] for f in formats])
            print(plan_report_line(r))
            folders.append((Path(doc), deck_dir(doc)))
        if storyboard_files(cfg_dir) and all(cfg_dir.resolve() != f.resolve() for _o, f in folders):
            folders.append((Path(doc) if doc else cfg_dir, cfg_dir))
        for out, folder in folders:
            require_storyboard(out, folder=folder)
    except PlanGateError as e:
        print(f"오류: {e}", file=sys.stderr)
        return PLAN_REFUSED_EXIT
    except StoryboardGateError as e:
        print(f"오류: {e}", file=sys.stderr)
        return PLAN_REFUSED_EXIT
    except ConfigError as e:
        print(f"오류: 설정을 읽지 못함 — {' '.join(str(e).split())}", file=sys.stderr)
        return 4
    return None


if __name__ == "__main__":
    sys.exit(main())
