"""최종 렌더링 오케스트레이터 — Document(또는 카드·md) → IR → HTML + PDF + DOCX + MD.

v1.12-d4부터 단일파일 기본 경로는 IR(`<출력>/render/ir/`)을 거친다(설계 Q6). 옛 경로
(`document_final.json` → design_templates HTML → PDF·DOCX)는 `--legacy`로 남기고 v2.0에서 없앤다.

사용법:
    python -m scripts.render --input ./output/document_final.json \
        --refs ./output/reference_list.json \
        -o ./output/ \
        --formats html,pdf,docx,md
"""

from __future__ import annotations

import argparse
import copy
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import yaml

from scripts._cli_utf8 import ensure_utf8_streams
from techdoc_core.models import Document, ReferenceList
from techdoc_core.renderers.card_renderer import (
    has_math_or_mermaid,
    render_all_appendices,
    render_mathjax_header,
    render_mermaid_header,
    render_product_card,
    render_project_card,
    render_tech_card,
)
from techdoc_core.renderers.html_renderer import HTMLRenderer
from techdoc_core.schemas import format_error

# 단일파일 기본 경로(-i·--cards-dir·--from-md, 폴더 모드 아님)가 만드는 형식 — 웹북은 <출력>/render/webbook/
SINGLE_FORMATS = ("webbook", "html", "pdf", "docx", "md")
PRINT_WEBBOOK_DIR = "webbook_print"  # webbook·pdf를 함께 만들 때 PDF가 인쇄하는 중립 웹북 자리


def inject_cards_into_sections(document: Document) -> None:
    """섹션 html_content 끝에 해당 섹션의 카드 HTML을 추가."""
    for section in document.sections:
        cards_html = ""
        sid_prefix = section.section_id + "."

        for c in document.tech_cards:
            if c.id.startswith(sid_prefix):
                cards_html += render_tech_card(c) + "\n"
        for c in document.project_cards:
            if c.id.startswith(sid_prefix):
                cards_html += render_project_card(c) + "\n"
        for c in document.product_cards:
            if c.id.startswith(sid_prefix):
                cards_html += render_product_card(c) + "\n"

        if cards_html:
            section.html_content = (section.html_content or "") + "\n" + cards_html


def build_final_html(document: Document, css: str, ref_list: ReferenceList | None = None) -> str:
    """카드·별첨을 포함한 최종 HTML 빌드 (HTMLRenderer 재사용)."""
    # 1. 카드를 섹션 HTML에 주입
    inject_cards_into_sections(document)

    # 2. 별첨 섹션 HTML 생성
    appendices_html = render_all_appendices(document.tech_appendices, document.project_appendices)

    # 3. document.metadata에 별첨·시각화 헤더 추가
    headers = ""
    all_appendices = list(document.tech_appendices) + list(document.project_appendices)
    all_cards = (
        list(document.tech_cards)
        + list(document.project_cards)
        + list(document.product_cards)
    )
    if has_math_or_mermaid(all_appendices, cards=all_cards):
        headers += render_mathjax_header() + "\n" + render_mermaid_header() + "\n"

    # 별첨·헤더를 metadata에 임시 저장 (HTMLRenderer가 사용할 수 있도록)
    document.metadata["_appendices_html"] = appendices_html
    document.metadata["_extra_headers"] = headers

    # HTMLRenderer.render는 파일로 저장하므로, 내부 로직을 수동 구성
    return ""  # placeholder; 실제 HTML은 renderer.render()를 호출해 파일로


def render_html(
    document: Document, css: str, output_dir: Path, filename: str,
    ref_list: ReferenceList | None = None, tokens=None,
) -> Path:
    """HTML 파일 생성 (HTMLRenderer + 카드·별첨 주입). tokens: 설정 층 디자인 토큰(F92)."""
    inject_cards_into_sections(document)
    renderer = HTMLRenderer(tokens=tokens)
    html_path = renderer.render(document, css, output_dir, filename, ref_list=ref_list)

    # 별첨 HTML을 </body> 직전에 삽입
    appendices_html = render_all_appendices(document.tech_appendices, document.project_appendices)
    all_appendices = list(document.tech_appendices) + list(document.project_appendices)
    all_cards = (
        list(document.tech_cards)
        + list(document.project_cards)
        + list(document.product_cards)
    )
    extra_headers = ""
    if has_math_or_mermaid(all_appendices, cards=all_cards):
        extra_headers = render_mathjax_header() + "\n" + render_mermaid_header()

    if appendices_html or extra_headers:
        html = html_path.read_text(encoding="utf-8")
        if extra_headers:
            html = html.replace("</head>", f"{extra_headers}\n</head>", 1)
        if appendices_html:
            html = html.replace("</body>", f"{appendices_html}\n</body>", 1)
        html_path.write_text(html, encoding="utf-8")

    return html_path


def render_pdf(html_path: Path, output_dir: Path, filename: str, tokens=None) -> Path | None:
    """PDF 생성 (playwright 선택적). 실패 시 경고만 출력."""
    try:
        from techdoc_core.renderers.pdf_export import PDFExporter
        exporter = PDFExporter()
        return exporter.export(html_path, output_dir, filename, tokens=tokens)
    except ImportError:
        print("  [SKIP] PDF: playwright 미설치 — `pip install techdoc-plugin[pdf]`", file=sys.stderr)
        return None
    except Exception as e:
        print(format_error("TECHDOC-E060", str(e), "playwright install chromium"), file=sys.stderr)
        return None


def render_docx(html_path: Path, output_dir: Path, title: str, filename: str,
                tokens=None) -> Path | None:
    """DOCX 생성 (python-docx 선택적)."""
    try:
        from techdoc_core.renderers.docx_export import DOCXExporter
        exporter = DOCXExporter()
        return exporter.export(html_path, output_dir, title=title, filename=filename,
                               tokens=tokens)
    except ImportError:
        print("  [SKIP] DOCX: python-docx 미설치 — `pip install techdoc-plugin[docx]`", file=sys.stderr)
        return None
    except Exception as e:
        print(format_error("TECHDOC-E061", str(e)), file=sys.stderr)
        return None


def render_md(document: Document, output_dir: Path, filename: str,
              ref_list: ReferenceList | None = None, cite=None) -> Path:
    """Markdown 생성. cite(`CiteIndex`)가 있으면 참고문헌 절을 APA로(F89)."""
    from techdoc_core.renderers.md_export import MarkdownExporter
    exporter = MarkdownExporter()
    return exporter.export(document, output_dir, filename, ref_list=ref_list, cite=cite)


def render_md_tree(
    cards_dir: Path | str, output_dir: Path | str,
    routing_config: dict | None = None, emit_series_index: bool = False,
) -> dict:
    """카드 JSON 디렉토리 → config 기반 markdown 트리 (F15 + F17).

    LLM 호출 0회·결정론적. MarkdownTreeExporter를 호출해 Part/시리즈 트리 +
    계층 INDEX를 생성하고 통계 dict를 반환한다.
    """
    from techdoc_core.renderers.markdown_tree import MarkdownTreeExporter
    from techdoc_core.routing_config import DEFAULT_ROUTING

    exporter = MarkdownTreeExporter(routing_config or DEFAULT_ROUTING)
    return exporter.export(Path(cards_dir), Path(output_dir), emit_series_index=emit_series_index)


def _project_tokens(ap: argparse.ArgumentParser, args: argparse.Namespace):
    """--project → 설정 층을 겹친 디자인 토큰(F92). 없으면 None, 읽지 못하면 CLI 오류(종료 2).

    테마 우선순위: --theme → 설정 design.theme → light.
    """
    if not args.project:
        return None
    from techdoc_core.design.tokens import TokenLayerError, load_tokens
    from techdoc_core.qc.config import load_config
    from techdoc_core.renderers.webbook import resolve_theme

    try:
        return load_tokens(load_config(Path(args.project)),
                           theme=resolve_theme(args.theme) if args.theme else None)
    except (TokenLayerError, OSError, ValueError, yaml.YAMLError) as e:
        ap.error(f"--project 디자인 토큰을 읽지 못함 — {e} "
                 f"(테마는 light·green·premium·slate, 옛 이름 classic)")


def _project_attr_list(ap: argparse.ArgumentParser, args: argparse.Namespace) -> bool:
    """--project 설정 render.markdown.attr_list(F68). 없으면 False."""
    if not args.project:
        return False
    from techdoc_core.qc.config import load_config

    try:
        return load_config(Path(args.project)).render_markdown_attr_list
    except (OSError, ValueError, yaml.YAMLError) as e:
        ap.error(f"--project 설정을 읽지 못함 — {e}")


def _webbook_citation(ap: argparse.ArgumentParser, args: argparse.Namespace,
                      src: Path | None, *, strict: bool = True):
    """인용 설정 (v1.12-c1, F89·F83④) → (`CiteIndex` 또는 None, 참고문헌 목록 경로 또는 None).

    웹북과 단일파일 MD가 같이 쓴다. 참고문헌 목록: --refs → --project 설정 `paths.references` →
    (src가 있으면) 입력 폴더·그 위 두 단계의 `reference_list.json`(카드 `output/<문서>/cards` →
    `output/<문서>/`) 순 — 자동으로 찾으면 몇 단계 위에서 찾았는지 stderr로 알린다. 표기 꼴은 설정
    `render.citation`(기본 author_year), 단체 지은이 칸은 qc V68과 같은 설정
    `extra.citation.group_author_fields`(기본 institution).
    strict: --refs 경로가 없으면 오류(웹북). False면 경고하고 목록 없이 계속(단일파일 — 옛 동작 보존).
    """
    from techdoc_core.renderers.cite import GROUP_AUTHOR_FIELDS, CiteIndex

    citation, group_fields = "author_year", GROUP_AUTHOR_FIELDS
    project_refs: Path | None = None
    if args.project:
        from techdoc_core.qc.config import load_config
        try:
            cfg = load_config(Path(args.project))
        except (OSError, ValueError, yaml.YAMLError) as e:
            ap.error(f"--project 설정을 읽지 못함 — {e}")
        citation = cfg.render_citation
        project_refs = cfg.paths.references
        gf = ((cfg.extra or {}).get("citation") or {}).get("group_author_fields")
        if gf is not None:
            group_fields = tuple(gf)
    if args.refs:
        path = Path(args.refs)
        if not path.is_file():
            if strict:
                ap.error(f"--refs 파일이 없음: {args.refs}")
            print(f"경고: --refs 파일이 없음 — {args.refs} (참고문헌 절을 APA로 만들지 못함, F89)",
                  file=sys.stderr)
            return None, None
    else:
        path = None
        if project_refs and project_refs.is_file():
            path = project_refs
        elif src is not None:
            for level, d in enumerate((src, src.parent, src.parent.parent)):
                if (d / "reference_list.json").is_file():
                    path = d / "reference_list.json"
                    where = "입력 폴더 안" if level == 0 else f"입력 폴더 {level}단계 위"
                    print(f"알림: 참고문헌 목록 자동 찾기 — {path} ({where}; 다른 목록이면 --refs로 "
                          f"지정)", file=sys.stderr)
                    break
    if path is None:
        return None, None
    try:
        return CiteIndex.from_reference_list(path, citation,
                                             group_author_fields=group_fields), path
    except (OSError, ValueError) as e:
        ap.error(f"참고문헌 목록을 읽지 못함 — {path}: {e}")


def _main_ir(ap: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """--ir: 카드 또는 md → `<출력>/render/ir/`. 제목은 설정 개요(final_outline) → --title 순."""
    if bool(args.cards_dir) == bool(args.from_md):
        ap.error("--ir 사용 시 --cards-dir 또는 --from-md 중 하나만 필수")
    from techdoc_core.render import build_ir_from_cards, build_ir_from_md
    from techdoc_core.routing_config import load_routing_config

    routing = load_routing_config(args.routing_config) if args.routing_config else None
    refs = Path(args.refs) if args.refs else None
    out_dir = Path(args.output)
    project = None
    if args.project:
        from techdoc_core.qc.config import load_config
        try:
            project = load_config(Path(args.project))
        except (OSError, ValueError, yaml.YAMLError) as e:
            ap.error(f"--project 설정을 읽지 못함 — {e}")
    if args.from_md:
        try:
            book = build_ir_from_md(Path(args.from_md), out_dir, routing_config=routing,
                                    refs=refs, project=project)
        except ValueError as e:
            print(f"오류: {e}", file=sys.stderr)
            return 2
    else:
        book = build_ir_from_cards(Path(args.cards_dir), out_dir, routing_config=routing,
                                   refs=refs, project=project)
    if not book.title and args.title:
        book.title = args.title
        book.write(out_dir)
    ir_dir = out_dir / "render" / "ir"
    print(f"OK: {ir_dir / 'book.json'} ({len(book.chapters())} 장, {len(book.parts)} Part, "
          f"그림 {len(book.figures)}, REF {len(book.refs_used)}, {book.source_hash[:19]})")
    if args.cards_dir:
        print_field_report(args.cards_dir)
    return 0


def _doc_meta(args: argparse.Namespace, doc_dir: Path | None):
    """책 PDF·DOCX 문서 정보(지은이·날짜) — 입력에서 온 값만(검증 V-13). 표지 설계(`--cover`)·명령줄
    `--institutions`·문서 폴더의 기획서 승인 도장·`SOURCE_DATE_EPOCH` 순서는 `render.docmeta`."""
    from techdoc_core.render.docmeta import resolve_doc_meta

    meta = resolve_doc_meta(cover=_doc_cover(args, warn=True), doc_dir=doc_dir)
    print(meta.line())
    return meta


def _doc_cover(args: argparse.Namespace, *, warn: bool = False) -> dict:
    """표지 설계(`--cover`) 위에 명령줄 값(--subtitle·--institutions·--edition·--doc-version)을 얹는다 —
    명령줄이 앞선다(웹북 표지와 같은 규칙). 설계를 못 읽으면 명령줄 값만(warn이면 알림).
    한 번만 읽는다 — 결과를 args에 두고 다음 부름(문서 정보 → 표제지 → 배포본 표제지)은 그 사본을 쓴다."""
    cached = getattr(args, "_td_cover", None)
    if cached is not None:
        return copy.deepcopy(cached)
    cover: dict = {}
    if getattr(args, "cover", ""):
        from techdoc_core.renderers.webbook_cover import CoverSpecError, load_cover_spec
        try:
            cover = load_cover_spec(args.cover)
        except (OSError, ValueError, CoverSpecError) as e:
            if warn:
                print(f"경고: 문서 정보·표제지 — 표지 설계를 읽지 못해 지은이·날짜·표제지 칸을 비움 ({e})",
                      file=sys.stderr)
    inst = [s.strip() for s in (getattr(args, "institutions", "") or "").split(",") if s.strip()]
    if inst:
        cover["institutions"] = inst
    for key, attr in (("subtitle", "subtitle"), ("edition", "edition"), ("version", "doc_version")):
        value = (getattr(args, attr, "") or "").strip()
        if value:
            cover[key] = value
    args._td_cover = copy.deepcopy(cover)
    return cover


def _title_page(args: argparse.Namespace, meta, *, title: str, release: bool = False):
    """책 PDF 표제지 값(검증 V-09) — 웹북 표지와 같은 입력(표지 설계 + 명령줄)·기획 승인 기록에서만.
    인쇄본(작업 PDF·`원본/` 사본)은 `--release`여도 「원본」이다. 「배포본」 표제지(release=True)는
    배포본 사본에만 따로 찍어 바꿔 끼운다(`_release_title_pdfs` — 리뷰 C1)."""
    from techdoc_core.renderers.pdf_book import title_page_info

    return title_page_info(_doc_cover(args), meta, title=title,
                           subtitle=getattr(args, "subtitle", "") or "", release=release)


def _release_title_pdfs(args: argparse.Namespace, meta, tokens, names_titles: list[tuple[str, str]],
                        work: Path) -> dict[str, Path]:
    """배포본에 끼울 「배포본」 표제지 한 쪽 PDF — 권마다(이름 → 표제지 PDF). 원본 인쇄와 같은 토큰·CSS."""
    from techdoc_core.renderers.pdf_book import print_title_page

    out: dict[str, Path] = {}
    for i, (name, title) in enumerate(names_titles):
        tp = _title_page(args, meta, title=title, release=True)
        out[name] = print_title_page(tokens, tp, work / f"title_{i}.pdf",
                                     channel=getattr(args, "pdf_channel", "chromium") or "chromium")
    return out


def print_field_report(cards_dir: Path | str) -> dict:
    """카드 폴더의 「렌더하지 않는 칸」 보고(검증 V-04 — 조용한 누락 금지). 작성 메모는 알림(stdout),
    실리는 칸·메타·메모 목록 밖의 칸은 경고(stderr). 종료 코드는 바꾸지 않는다."""
    from techdoc_core.renderers.markdown_tree import card_field_report, card_field_report_lines

    files = sorted(Path(cards_dir).glob("*_card.json"))
    try:
        rep = card_field_report(files)
    except (OSError, ValueError):
        return {}
    for line in card_field_report_lines(rep):
        print(line, file=sys.stderr if line.startswith("경고") else sys.stdout)
    return rep


def _pregate(ap: argparse.ArgumentParser, args: argparse.Namespace, *, cards: Path | None,
             refs: Path | None, draft_dir: Path | None, anchor: Path) -> int | None:
    """렌더 앞 서지 게이트 (v1.12-c2, F89) — 막음 수준 지적이 있으면 1(렌더 중단), 아니면 None.

    경고는 표만 내고 계속한다. `--gate off`면 아무것도 하지 않는다. 참고문헌 목록이 없으면 인용 검사가
    성립하지 않아(V8·V92 ③) 건너뛴다 — 목록 없음은 렌더가 이미 경고한다.
    """
    if args.gate == "off" or refs is None:
        return None
    from techdoc_core.render.pregate import PREGATE_IDS, run_pregate

    label = f"서지 게이트({'·'.join(PREGATE_IDS)})"
    try:
        res = run_pregate(project=Path(args.project) if args.project else None, cards=cards,
                          references=refs, draft_dir=draft_dir, anchor=anchor)
    except (OSError, ValueError, yaml.YAMLError) as e:  # 설정·묶음 오류 — 다른 설정 오류와 같이 종료 2
        ap.error(f"서지 게이트 설정을 읽지 못함 — {e} (`--gate off`로 건너뛸 수 있다)")
    if res.skipped:
        print(f"알림: {res.skipped}", file=sys.stderr)
        return None
    if not (res.blocking or res.warning):
        print(f"{label}: 통과")
        return None
    print(f"{label}: 막음 {res.blocking} · 경고 {res.warning}")
    print(res.text)
    if res.blocking:
        print("오류: 서지 게이트 막음 수준 지적이 있어 렌더하지 않는다 — 원고·참고문헌을 고치거나 "
              "`--gate off`로 건너뛴다.", file=sys.stderr)
        return 1
    return None


def print_webbook_scan(out_dir: Path, top: int = 10) -> int:
    """웹북 생성 뒤 렌더 결함 스캔(V91, F74) 요약 — 결함 건수를 돌려준다(종료 코드는 바꾸지 않음)."""
    from techdoc_core.qc.adapters_output import build_output_model
    from techdoc_core.qc.gates.render_scan import LABELS, scan_output

    hits = scan_output(build_output_model(out_dir, reachable=True))
    print(f"렌더 결함 {len(hits)}건 (V91 웹북 스캔 — `/techdoc-qc`에서 막음 수준)")
    for url, kind, line in hits[:top]:
        print(f"  {url}  {kind} ({LABELS[kind]})  「{line}」")
    if len(hits) > top:
        print(f"  … 외 {len(hits) - top}건")
    return len(hits)


def _book_pdf(ap: argparse.ArgumentParser, args: argparse.Namespace, exporter,
              out_dir: Path, out: Path | None = None, meta=None) -> int:
    """웹북 → 책 조판 PDF(v1.12-d1, F90). 통과 0 · 점검 지적(잘린 글자·Type3·장 시작 면 등) 1 · 인쇄 불가 2.

    색은 중립 light 토큰(웹북 테마와 무관, Review Focus 6), 설정 층(--project)은 그대로 겹친다.
    out: PDF 경로(단일파일 기본 경로 v1.12-d4). 없으면 `<웹북>/pdf/<제목>.pdf`.
    meta: 문서 정보 지은이·날짜(`_doc_meta`, 검증 V-13).
    """
    from techdoc_core.design.tokens import TokenLayerError, load_tokens
    from techdoc_core.renderers.markdown_tree import safe_dirname
    from techdoc_core.renderers.pdf_book import (
        FIGURE_FIX_HINT,
        PdfBookError,
        PdfBookExporter,
        load_pdf_profile,
    )

    cfg = None
    if args.project:
        from techdoc_core.qc.config import load_config
        try:
            cfg = load_config(Path(args.project))
        except (OSError, ValueError, yaml.YAMLError) as e:
            ap.error(f"--project 설정을 읽지 못함 — {e}")
    try:
        tokens = load_tokens(cfg, theme="light")
        profile = load_pdf_profile(config=cfg)
    except (TokenLayerError, ValueError) as e:
        ap.error(f"PDF 토큰·프로필을 읽지 못함 — {e}")
    book = exporter.last_book
    if book is None:
        print("오류: 웹북 IR이 없어 PDF를 만들 수 없다", file=sys.stderr)
        return 2
    if not book.title:
        book.title = args.title
    if out is None:
        out = out_dir / "pdf" / f"{safe_dirname(book.title) or 'book'}.pdf"
    allow_small = bool(getattr(args, "allow_small_figures", False))
    try:
        rep = PdfBookExporter(tokens, profile).export(out_dir, book, out,
                                                      channel=args.pdf_channel,
                                                      page_urls=exporter.last_page_urls,
                                                      subtitle=args.subtitle,
                                                      allow_small_figures=allow_small,
                                                      meta=meta,
                                                      title_page=_title_page(args, meta,
                                                                             title=book.title))
    except PdfBookError as e:
        print(f"오류: 책 조판 PDF — {e}", file=sys.stderr)
        return 2
    print(f"OK: {out} ({profile.kind} 프로필, 점검 보고 {out.parent / 'pdf_report.json'})")
    for line in rep.lines():
        print(line)
    release_bad = False
    if args.release:  # 원본은 늘 만든다 — 배포본만 「배포 막음」 지적이 있으면 건너뛴다(검증 V-03)
        names = [v["path"] for v in rep.volumes] if rep.volumes else [out.name]
        titles = [v.get("title") or book.title for v in rep.volumes] if rep.volumes else [book.title]
        work = out.parent / ".release_title"
        try:
            title_pdfs: dict[str, Path] | None = None
            extra: list[str] = []
            blocking = rep.blocking() if hasattr(rep, "blocking") else []
            if not blocking:  # 배포본을 만들 때만 「배포본」 표제지를 따로 찍는다(리뷰 C1)
                try:
                    title_pdfs = _release_title_pdfs(args, meta, tokens, list(zip(names, titles, strict=True)),
                                                     work)
                except PdfBookError as e:  # 원본은 그대로 내놓고 배포본만 막는다
                    extra = [f"배포본 표제지를 찍지 못함 — {e}"]
            release_bad = _release_editions(args, [out.parent / n for n in names], out_dir, cfg,
                                           out.stem, rep, out.parent / "pdf_report.json",
                                           title_pdfs=title_pdfs, extra_blocking=extra)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if rep.figure_errors:  # 원문 코드가 PDF에 그대로 찍혔다 — 조용히 넘기지 않는다
        where = ", ".join(f"{f.get('page') or '-'}#{f.get('index', '')}" for f in rep.figure_errors)
        print(f"오류: 못 그린 도표 {len(rep.figure_errors)}건 — PDF에 도표 원문이 그대로 찍혔다 "
              f"({where}; 도표 원문을 고칠 것, 자세한 것은 {out.parent / 'pdf_report.json'})",
              file=sys.stderr)
    small = getattr(rep, "figures_below_min", [])
    if small:  # 줄여 맞추지 않았다 — 그림 원문을 고치게 알린다 (F91)
        where = ", ".join(f"{f['fig']}({f.get('page') or '-'}쪽 {f['min_pt']:g}pt)" for f in small)
        head = "경고" if allow_small else "오류"
        print(f"{head}: 그림 글자 하한 미달 {len(small)}건 — 돌림·한 쪽 배치로도 "
              f"하한 {small[0]['floor_pt']:g}pt를 못 지켜 줄이지 않고 그대로 찍었다 "
              f"({where}). 원고에서 고치는 길: {FIGURE_FIX_HINT}"
              + ("" if allow_small else ". 경고로 낮추려면 --allow-small-figures"),
              file=sys.stderr)
    return 1 if rep.problems() or release_bad else 0


def _release_editions(args: argparse.Namespace, pdfs: list[Path], out_dir: Path, cfg,
                      book: str, pdf_rep=None, pdf_report: Path | None = None, *,
                      title_pdfs: dict[str, Path] | None = None,
                      extra_blocking: list[str] | None = None) -> bool:
    """원본·배포본 두 벌(d2). 배포를 막았거나 배포본 점검이 어긋나면 True. 암호 값은 어디에도 찍지 않는다.

    문 규칙(검증 V-03): 원본은 늘 만든다. 배포본은 독자 사본이 틀리는 지적(`PdfReport.blocking()` —
    잘린 글·잘린 그림 글·못 그린 도표·쪼개진 그림·로컬 파일 링크, 그리고 `check_release` 어긋남)이 있을 때만
    만들지 않는다. 실패(`PdfReport.failures()` — 공개 규칙 Q8-064 그림 글자 하한 미달, 허용 옵션 없이)는
    빌드를 종료 1로 끝내지만 독자 사본이 틀린 것은 아니라 배포본은 만들고 `release_report.json`의
    `failures`에 따로 싣는다. 경고(합성 기울임·Type3·허용된 그림 하한·장 시작 면·제목 메타·넓은 표 칸 안
    끊기 등)는 `warnings`에 싣는다. PDF 점검 보고·qc 보고 경로도 적는다.
    title_pdfs: 배포본에만 끼울 「배포본」 표제지(이름 → 한 쪽 PDF, 리뷰 C1). extra_blocking: 그 밖의
    배포 막음(표제지를 못 찍음 등)."""
    from techdoc_core.renderers import pdf_release as pr

    blocking = list(pdf_rep.blocking()) if hasattr(pdf_rep, "blocking") else []
    blocking += list(extra_blocking or [])
    failures = pdf_rep.failures() if hasattr(pdf_rep, "failures") else []
    warnings = pdf_rep.warnings() if hasattr(pdf_rep, "warnings") else []
    cards = getattr(args, "cards_dir", None)
    qc = Path(cards).parent / "qc_report.json" if cards else None
    if qc is None or not qc.is_file():
        qc = out_dir / "qc_report.json"  # 출력 폴더에 둔 qc 보고
    if not qc.is_file():
        qc = None
        warnings.append("qc 보고 없음 — 배포 전 /techdoc-qc를 돌려 qc_report.json을 배포본과 함께 둘 것")
    dirs = cfg.render_release_dirs if cfg is not None else pr.DEFAULT_DIRS
    try:
        rep = pr.make_releases(pdfs, out_dir, dirs=dirs, stamp_org=args.stamp_org, book=book,
                               distribution=not blocking, blocked=blocking, title_pdfs=title_pdfs)
    except (pr.OwnerPasswordError, pr.StampUnavailableError, pr.CryptoUnavailableError,
            pr.ReleaseInputError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return True
    rep.failures = failures
    rep.warnings = warnings
    rep.pdf_report = str(pdf_report) if pdf_report else ""
    rep.qc_report = str(qc) if qc else None
    pr.write_report(rep, out_dir)
    made = "원본·배포본 두 벌" if rep.distribution_made else "원본만(배포본은 막음)"
    print(f"OK: {made} ({out_dir / 'release_report.json'})")
    for line in rep.lines():
        print(line)
    if blocking:
        print(f"오류: 배포본을 만들지 않음 — 독자 사본이 틀리는 지적 {len(blocking)}건(원본·점검 보고는 "
              f"만듦, {pdf_report or 'pdf_report.json'}):", file=sys.stderr)
        for b in blocking:
            print(f"  - {b}", file=sys.stderr)
    for p in rep.problems:
        print(f"오류: 배포본 점검 어긋남(배포본을 내놓지 않음) — {p}", file=sys.stderr)
    if (failures or warnings) and rep.distribution_made:
        head = f"실패 {len(failures)}건(Q8-064 — 빌드 종료 1, 배포본은 만듦)·" if failures else ""
        print(f"알림: {head}경고 {len(warnings)}건을 배포본과 함께 release_report.json에 실음",
              file=sys.stderr)
    return bool(blocking or rep.problems)


def _measure_figures(out_dir: Path) -> int:
    """웹북 그림 글자 실측 → figure_report.json. 하한 미달 1, 브라우저 없음 2, 통과 0 (F91)."""
    from techdoc_core.render.measure import (
        MeasureUnavailableError,
        build_report,
        measure_web_figures,
        summary_lines,
        write_report,
    )
    try:
        report = build_report(measure_web_figures(out_dir))
    except MeasureUnavailableError as e:
        print(f"오류: 그림 글자 실측을 못 함 — {e}", file=sys.stderr)
        return 2
    path = write_report(report, out_dir)
    for line in summary_lines(report):
        print(line, file=sys.stderr if report["verdict"] == "fail" else sys.stdout)
    print(f"보고서: {path}")
    return 1 if report["verdict"] == "fail" else 0


def _single_tokens(ap: argparse.ArgumentParser, args: argparse.Namespace, cfg):
    """단일파일 IR 경로 토큰 — 웹북과 같은 우선순위: --theme → 설정 design.theme → light (F92·a3 몫)."""
    from techdoc_core.design.tokens import TokenLayerError, load_tokens
    from techdoc_core.renderers.webbook import resolve_theme

    try:
        return load_tokens(cfg, theme=resolve_theme(args.theme) if args.theme else None)
    except (TokenLayerError, OSError, ValueError, yaml.YAMLError) as e:
        ap.error(f"디자인 토큰을 읽지 못함 — {e} (테마는 light·green·premium·slate, 옛 이름 classic)")


def _main_single(ap: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """단일파일 기본 경로(v1.12-d4, 설계 Q6) — 입력 → IR(`<출력>/render/ir/`) → HTML·PDF·DOCX·MD.

    입력: `-i document_final.json`(Document → IR) · `--cards-dir`(카드 → IR) · `--from-md`(편집된 md → IR).
    HTML은 IR 한 파일(웹북 CSS·토큰), PDF는 IR 웹북을 인쇄한 책 조판 PDF(책갈피·쪽 표지, d1),
    DOCX는 IR md 구조 그대로(표·목록·그림·차례 필드, F84①), MD는 IR md 그대로. 디자인 값은 토큰만
    (`design_templates/`는 `--legacy`에서만, F92). 인용은 저자-연도 + 참고문헌 절(F89).
    """
    import json

    from techdoc_core.models import Document
    from techdoc_core.render import build_ir_from_cards, build_ir_from_md
    from techdoc_core.render.document_ir import build_ir_from_document, document_field_report
    from techdoc_core.renderers.markdown_tree import card_field_report_lines
    from techdoc_core.routing_config import load_routing_config

    def _print_report_lines(rep: dict) -> None:
        for line in card_field_report_lines(rep):
            print(line, file=sys.stderr if line.startswith("경고") else sys.stdout)

    if sum(bool(x) for x in (args.input, args.cards_dir, args.from_md)) != 1:
        ap.error("-i/--input·--cards-dir·--from-md 중 하나만 필수 (또는 --tree·--webbook·--ir)")
    if args.design_type:
        print("경고: --type(디자인 템플릿)은 --legacy 경로에만 쓰인다 — 기본 경로는 토큰"
              "(--project·--theme)으로 꾸민다", file=sys.stderr)
    cfg = None
    if args.project:
        from techdoc_core.qc.config import load_config
        try:
            cfg = load_config(Path(args.project))
        except (OSError, ValueError, yaml.YAMLError) as e:
            ap.error(f"--project 설정을 읽지 못함 — {e}")
    tokens = _single_tokens(ap, args, cfg)
    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    other = [f for f in formats if f not in SINGLE_FORMATS]
    if other:  # 조용히 건너뛰지 않는다(검증 F3 V-18)
        print(f"경고: 단일파일 렌더가 만들지 않는 형식 — {', '.join(other)} (덱 pptx·web_deck은 /techdoc-deck, "
              f"이 렌더는 {', '.join(SINGLE_FORMATS)}만)", file=sys.stderr)
    if args.input:
        src = Path(args.input).resolve()
        src_dir = src.parent
        assets = [src_dir, src_dir / "cards"]
        cards, draft = src_dir / "cards", None
    else:
        src = Path(args.cards_dir or args.from_md).resolve()
        src_dir = src
        # 카드 `figures` path는 출력 폴더(카드 폴더의 부모) 기준(v1.14 측정 3) — 카드 폴더도 그대로 찾는다
        assets = [src, src.parent] if args.cards_dir else [src]
        cards, draft = (None, src) if args.from_md else (src, None)
    cite, refs_path = _webbook_citation(ap, args, src_dir, strict=False)
    if {"webbook", "html", "pdf", "docx"} & set(formats):  # md 출력은 이 앞 게이트 대상 밖(웹북·HTML·PDF·DOCX)
        stop = _pregate(ap, args, cards=cards, refs=refs_path, draft_dir=draft,
                        anchor=src_dir if args.input else src_dir.parent)
        if stop is not None:
            return stop
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    routing = load_routing_config(args.routing_config) if args.routing_config else None
    try:
        if args.input:
            raw = json.loads(src.read_text(encoding="utf-8"))
            book = build_ir_from_document(Document.from_dict(raw), out_dir, routing_config=routing,
                                          refs=refs_path, project=cfg, base_dirs=assets, raw=raw)
            _print_report_lines(document_field_report(raw))  # 안 실은 칸 — 카드 경로와 같은 보고
        elif args.cards_dir:
            book = build_ir_from_cards(src, out_dir, routing_config=routing, refs=refs_path,
                                       project=cfg)
        else:
            book = build_ir_from_md(src, out_dir, routing_config=routing, refs=refs_path,
                                    project=cfg)
    except ValueError as e:  # JSON 꼴 틀림·Document 칸 틀림 포함 — 한 줄로(검증 F3 V-17)
        print(f"오류: 입력을 읽지 못함 — {src}: {' '.join(str(e).split())[:300]} "
              "(파일이 TechDoc 원고 JSON인지 확인한다)", file=sys.stderr)
        return 2
    if not book.title and args.title:
        book.title = args.title
        book.write(out_dir)
    ir_dir = out_dir / "render" / "ir"
    print(f"IR: {ir_dir / 'book.json'} ({len(book.chapters())} 장, 그림 {len(book.figures)})")
    if args.cards_dir:
        print_field_report(src)
    timestamp = datetime.now().strftime("%Y%m%d%H%M")
    base = f"{re.sub(r'[^0-9A-Za-z가-힣_]', '', book.title)[:40] or 'document'}_{timestamp}"
    attr_list = _project_attr_list(ap, args)
    code = 0
    meta = None
    if {"pdf", "docx"} & set(formats):  # 문서 정보 칸이 있는 형식 — 입력에서 온 지은이·날짜(V-13)
        meta = _doc_meta(args, src_dir if args.input else src.parent)
    if "html" in formats:
        from techdoc_core.renderers.single_html import SingleHtmlExporter
        path = out_dir / f"{base}.html"
        stats = SingleHtmlExporter(tokens).export(book, path, cite=cite, attr_list=attr_list,
                                                  asset_dirs=[ir_dir, *assets])
        print(f"OK: {path} ({stats['chapters']} 장, {tokens.theme} 테마)")
        for e in stats.get("chart_errors", []):
            print(f"경고: 그리지 못한 차트 — {e}", file=sys.stderr)
        if stats.get("vendor_fallback"):  # 이때만 HTML이 파일 하나로 서지 않는다
            print(f"경고: 단일 HTML — {stats['vendor_fallback']}", file=sys.stderr)
        from techdoc_core.render.ir import missing_images

        # IR이 못 옮긴 그림은 결과 요약(`_write_render_report`)이 한 번 알린다 — 같은 그림은 두 번 찍지 않는다
        told = {m.split(": ", 1)[-1] for m in missing_images(book)}
        for m in stats.get("missing_images", []):
            if m not in told:
                print(f"경고: 단일 HTML 그림 파일 없음 — {m}", file=sys.stderr)
    if "webbook" in formats:  # 다쪽 웹북(검증 F3 V-18) — 화면용. pdf와 함께 만들면 PDF는 webbook_print/를 인쇄
        from techdoc_core.renderers.webbook import WebbookExporter
        from techdoc_core.routing_config import DEFAULT_ROUTING

        wb_dir = out_dir / "render" / "webbook"
        stats = WebbookExporter(routing or DEFAULT_ROUTING).export_ir(
            book, wb_dir, title=book.title or args.title, theme=tokens.theme, tokens=tokens,
            attr_list=attr_list, refs=cite)
        print(f"OK: 웹북 {wb_dir / 'index.html'} ({stats['pages']} 쪽, {stats['theme']} 테마)")
    if "pdf" in formats:
        code = max(code, _single_pdf(ap, args, book, cite, attr_list, out_dir / f"{base}.pdf",
                                     meta=meta, print_separately="webbook" in formats))
    if "docx" in formats:
        try:
            import docx  # noqa: F401
        except ImportError:
            print("  [SKIP] DOCX: python-docx 미설치 — `pip install techdoc-plugin[docx]`",
                  file=sys.stderr)
        else:
            from techdoc_core.renderers.docx_export import DocxExporter
            path = out_dir / f"{base}.docx"
            rep = DocxExporter().from_ir(ir_dir, path, tokens, cite=cite, asset_dirs=assets,
                                         attr_list=attr_list, title=args.title, meta=meta)
            print(f"OK: {path} (그림 {rep.figures}개)")
            if rep.dropped_links:  # PDF와 같은 알림 — 글은 남기고 링크만 뗐다
                shown = ", ".join(rep.dropped_links[:5]) + (" …" if len(rep.dropped_links) > 5 else "")
                print(f"알림: DOCX에서 뗀 상대 링크 {len(rep.dropped_links)} — 글은 남김(로컬 파일·다른 쪽은 "
                      f"DOCX에서 갈 곳이 없다): {shown}")
            for f in rep.fallbacks:  # 그림을 버리지 않았다 — 표지·원문·캡션이 자리에 남는다
                print(f"경고: DOCX 그림을 넣지 못함 — {f} (자리에 표지·원문·캡션을 남김)",
                      file=sys.stderr)
    if "md" in formats:
        from techdoc_core.renderers.md_export import MarkdownExporter
        path = MarkdownExporter().from_ir(ir_dir, out_dir / f"{base}.md", cite=cite)
        print(f"OK: {path}")
    _write_render_report(out_dir, book, formats)
    if cite is None:
        print("경고: 참고문헌 목록(reference_list.json)을 찾지 못함 — 인용이 원고 번호 꼴로 보이고 "
              "참고문헌 절이 없다 (--refs로 지정, F89)", file=sys.stderr)
    else:
        from techdoc_core.renderers.cite import cited_ids
        missing = sorted({i for ch in book.chapters() for i in cited_ids(ch.md, cite)
                          if i not in cite})
        if missing:
            print(f"경고: 참고문헌 목록에 없는 인용 {len(missing)}건 — 「[출처 미확인]」로 표시함: "
                  f"{', '.join(missing)}", file=sys.stderr)
    return code


def _write_render_report(out_dir: Path, book, formats: list[str]) -> None:
    """결과 요약 `<출력>/render/render_report.json` — 찾지 못한 그림(`missing_figures`)을 기계로 남긴다.
    종료 코드는 바꾸지 않는다(자율 모드 render 완료 판정이 읽는다, v1.14 측정 3)."""
    import json

    from techdoc_core.render.ir import missing_images

    missing = missing_images(book)
    for m in missing:
        print(f"경고: 그림 파일 없음 — {m} (카드 figures path는 출력 폴더 기준)", file=sys.stderr)
    path = out_dir / "render" / "render_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"formats": list(formats), "missing_figures": missing},
                               ensure_ascii=False, indent=2), encoding="utf-8")


def _single_pdf(ap: argparse.ArgumentParser, args: argparse.Namespace, book, cite, attr_list: bool,
                out: Path, meta=None, print_separately: bool = False) -> int:
    """단일파일 기본 경로 PDF — IR 웹북(`<출력>/render/webbook/`, 웹북 형식도 만들면
    `<출력>/render/webbook_print/`)을 책 조판 PDF로 인쇄(d1).

    PDF를 요청했는데 못 만들면(playwright 없음·Chromium 131 미만·인쇄 실패) 다른 형식은 그대로 두고
    종료 2 — 조용히 0으로 끝내지 않는다(d4 리뷰 1차). 점검 지적은 종료 1.
    """
    import importlib.util

    hint = ("Chromium 131+가 필요하다(`playwright install chromium`, `/techdoc-doctor`로 확인) — "
            "옛 경로가 필요하면 `--legacy`")
    if importlib.util.find_spec("playwright") is None:
        print(f"오류: PDF를 만들지 못함 — playwright 미설치(`pip install techdoc-plugin[pdf]`). {hint}",
              file=sys.stderr)
        return 2
    from techdoc_core.renderers.webbook import WebbookExporter
    from techdoc_core.routing_config import DEFAULT_ROUTING, load_routing_config

    routing = load_routing_config(args.routing_config) if args.routing_config else DEFAULT_ROUTING
    # 인쇄용 웹북은 중립 light(d1). 독자용 웹북(webbook 형식 — 테마·토큰)을 함께 만들었으면 그것을 덮지 않게
    # 다른 폴더에 둔다(검증 F3 리뷰 I-3).
    wb_dir = out.parent / "render" / (PRINT_WEBBOOK_DIR if print_separately else "webbook")
    exporter = WebbookExporter(routing)
    exporter.export_ir(book, wb_dir, title=book.title or args.title, attr_list=attr_list,
                       refs=cite)
    code = _book_pdf(ap, args, exporter, wb_dir, out=out, meta=meta)
    if code == 2:
        print(f"오류: PDF를 만들지 못함(위 오류) — 다른 형식은 그대로 만든다. {hint}",
              file=sys.stderr)
    return code


def _plan_gate(ap: argparse.ArgumentParser, args: argparse.Namespace) -> int | None:
    """기획 게이트(v1.12-p4, 결정 E24) — TechDoc 출력 폴더의 원고면 승인된 최신 기획서와 그 3절 형식을 요구한다.

    입력(--cards-dir·--from-md 폴더, -i 파일의 폴더)에서 위로 프로젝트 경계까지 `writer_state.json`·
    `draft_outline.json`·기획 흔적이 있는 `plan/`이 없으면 외부 원고의 형식 변환이라 게이트 밖이고 보고에
    `plan: external`을 남긴다(노트 6.5). 막히면 아무것도 만들지 않고 종료 5. 끄는 인자는 없다.

    단일파일 경로에서 `--formats`를 주지 않으면 기획서 3절 매체에 맞는 형식만 만든다(기본 후보
    `html,pdf,docx,md` 가운데). 기획서가 없는 원고(legacy·외부)는 후보 넷 그대로(v1.12 최종 리뷰 I2).
    형식을 직접 주었는데 3절에 없으면 그대로 막는다.
    """
    from techdoc_core.plan.gate import (
        DEFAULT_RENDER_FORMATS,
        PLAN_REFUSED_EXIT,
        PlanGateError,
        plan_render_formats,
        plan_report_line,
        require_plan,
    )
    from techdoc_core.qc.config import ConfigError

    explicit = args.formats is not None
    if not explicit:
        args.formats = ",".join(DEFAULT_RENDER_FORMATS)
    folder_mode = args.ir or args.webbook or args.pdf or args.tree
    if not folder_mode and args.input:
        src = Path(args.input).resolve().parent  # document_final.json이 있는 출력 폴더
    elif args.cards_dir or args.from_md:
        src = Path(args.cards_dir or args.from_md).resolve()
    else:
        return None  # 인자 오류는 아래 각 경로의 ap.error가 알린다
    project = None
    if args.project:
        root = Path(args.project).resolve()
        if src == root or root in src.parents:
            project = root
    note = ""
    if args.ir or args.tree:
        formats: tuple[str, ...] = ("md",)  # IR·마크다운 트리 = 책 원고 — 책 매체(webbook·pdf) 하나면 됨
    elif args.webbook or args.pdf:
        formats = ("webbook", "pdf") if args.pdf else ("webbook",)
    else:
        if not explicit:
            derived = plan_render_formats(src, project=project)
            if derived is not None:
                args.formats = ",".join(derived)
                note = f"렌더 형식(기획서 3절에서): {args.formats or '없음'}"
        formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    try:
        r = require_plan(src, "render", formats=formats, project=project)
    except PlanGateError as e:
        if note:
            print(note, file=sys.stderr)
        print(f"오류: {e}", file=sys.stderr)
        return PLAN_REFUSED_EXIT
    except ConfigError as e:
        ap.error(f"설정을 읽지 못함 — {' '.join(str(e).split())}")
    print(plan_report_line(r))
    if note:
        print(note)
    return None


def _missing_input(args: argparse.Namespace) -> int | None:
    """입력 경로가 없으면 한 줄(경로·다음 할 일)로 알리고 종료 2 — 파이썬 추적을 보이지 않는다(검증 F3 V-17)."""
    checks = ((args.input, "입력 파일", Path.is_file,
               "경로를 확인한다 — 원고가 아직 없으면 /techdoc-write·/techdoc-review로 document_final.json을 먼저 만든다"),
              (args.cards_dir, "입력 카드 폴더", Path.is_dir,
               "경로를 확인한다 — 카드는 출력 폴더의 cards/ (/techdoc-write가 만든다)"),
              (args.from_md, "입력 md 폴더", Path.is_dir,
               "경로를 확인한다 — md 폴더는 /techdoc-render --tree 결과나 편집한 md 폴더"))
    for value, what, ok, nxt in checks:
        if value and not ok(Path(value)):
            print(f"오류: {what} 없음 — {Path(value).resolve()} ({nxt})", file=sys.stderr)
            return 2
    return None


def main() -> int:
    ensure_utf8_streams()  # Windows cp949 콘솔에서 「—」·한글 메시지로 죽지 않게 (G14)
    ap = argparse.ArgumentParser(description="Render Document to HTML/PDF/DOCX/MD")
    ap.add_argument("-i", "--input", help="document_final.json")
    ap.add_argument("--refs", help="reference_list.json")
    ap.add_argument("--type", dest="design_type", help="디자인 타입 (auto-detect)")
    ap.add_argument("-o", "--output", default="./output", help="출력 디렉토리")
    ap.add_argument("--formats", default=None,
                    help="생성 형식(콤마 구분). 생략하면 승인된 기획서 3절 매체에 맞는 형식, "
                         "기획서 없는 원고는 html,pdf,docx,md")
    # ── F15: config 기반 트리 디렉토리 출력 (opt-in) ──
    ap.add_argument("--tree", action="store_true",
                    help="카드 디렉토리를 Part/시리즈 트리 + 계층 INDEX로 출력 (F15)")
    ap.add_argument("--cards-dir", help="--tree 입력 카드 디렉토리 (*_card.json)")
    ap.add_argument("--routing-config", help="--tree part 라우팅 config JSON (F21)")
    ap.add_argument("--with-series-index", action="store_true",
                    help="단일 카드 시리즈를 제외한 시리즈 폴더에 INDEX 생성 (F17)")
    # ── F52: config 기반 웹북(다중 페이지 HTML) 출력 (opt-in) ──
    ap.add_argument("--webbook", action="store_true",
                    help="카드 디렉토리를 file:// 다중 페이지 HTML 웹북으로 출력 (F52)")
    ap.add_argument("--title", default="기술보고서", help="--webbook 표지 제목")
    ap.add_argument("--from-md", dest="from_md",
                    help="--webbook 입력을 편집된 md 디렉토리로 (md 왕복 편집, F51)")
    ap.add_argument("--variant", choices=["full", "general"], default="full",
                    help="--webbook 판본: full(전체) | general(formal_section 제외) (F36·F43)")
    ap.add_argument("--exclude-config", dest="exclude_config",
                    help="--webbook --variant general 제외 규칙 JSON(techdoc-exclude/1: cards·sections·"
                         "appendix_letters_excluded·text_patches·badge) (F62)")
    ap.add_argument("--doc-version", default="", help="--webbook 표지 버전 배지 (F43)")
    ap.add_argument("--edition", default="", help="--webbook 표지 판본 배지 (F43)")
    ap.add_argument("--term-map", dest="term_map", help="--webbook 용어 한글화 토큰맵 JSON (F29)")
    ap.add_argument("--theme", choices=["light", "green", "premium", "slate", "classic"],
                    default=None,
                    help="--webbook 디자인 테마 (light 기본=중립 라이트·green 그린 리포트·premium·"
                         "slate). classic은 green의 옛 이름(별칭, 곧 green으로 바꿔 쓰기 권장). "
                         "없으면 --project 설정 design.theme, 그것도 없으면 light")
    ap.add_argument("--project", default="",
                    help="디자인 토큰 층을 읽을 프로젝트 루트(techdoc.project.yaml — 문서 종류·분야·"
                         "시리즈·프로젝트 토큰이 본체 토큰을 덮음, F92). --webbook과 단일파일 "
                         "HTML·PDF·DOCX에 쓰인다(--tree에는 쓰이지 않음)")
    ap.add_argument("--logo", default="", help="--webbook 표지 로고 이미지 경로 (전 테마 공통)")
    ap.add_argument("--subtitle", default="", help="--webbook 표지 영문 부제")
    ap.add_argument("--institutions", default="",
                    help="--webbook 표지 기관 배지 (콤마 구분, 예: OO시청,OO기술센터)")
    ap.add_argument("--cover", default="",
                    help="--webbook 책 표지 설계 파일(JSON·YAML: motif·layout·palette·eyebrow·tagline·"
                         "authors·date·image). 없으면 제목·목차 낱말로 표지를 제안 (v1.12)")
    ap.add_argument("--gate", choices=["on", "off"], default="on",
                    help="렌더 앞 서지 게이트(V68·V8·V13·V92) — 막음 수준 지적이 있으면 렌더하지 않고 "
                         "종료 1, 경고는 표만 내고 진행 (기본 on, v1.12)")
    ap.add_argument("--legacy", action="store_true",
                    help="옛 단일파일 경로(document_final.json → design_templates HTML → PDF·DOCX 평문·MD) — "
                         "v1.12 기본은 IR 경로(HTML·책 조판 PDF·구조 DOCX·MD가 <출력>/render/ir/에서). "
                         "v2.0에서 없앤다 (설계 Q6)")
    # ── D5.1: 중간 표현 IR 단독 생성 (opt-in) ──
    ap.add_argument("--measure", action="store_true",
                    help="--webbook 뒤 실제 브라우저(Playwright)로 그림 글자 크기를 재어 "
                         "<출력>/figure_report.json 에 보고 — 하한(web.size.diagram_min) 미달은 "
                         "실패(종료 1), 브라우저 없으면 종료 2 (F91, HTML 출력은 그대로)")
    ap.add_argument("--ir", action="store_true",
                    help="카드(--cards-dir) 또는 편집된 md(--from-md)에서 중간 표현 IR만 만든다 — "
                         "<출력>/render/ir/(book.json·md/·figs/manifest.json), 결정론적 (D5.1)")
    # ── D5.4: 책 조판 PDF (웹북 HTML 인쇄, v1.12-d1) ──
    ap.add_argument("--pdf", action="store_true",
                    help="웹북(--cards-dir 또는 --from-md)을 만든 뒤 책 조판 PDF를 <출력>/pdf/에 찍는다 — "
                         "판면은 토큰, 쪽 구성(장 시작 면·간지·빈 쪽·분권)은 문서 종류 프로필"
                         "(--project의 kind, 기본 tech_report). 점검 보고 pdf_report.json (F90)")
    ap.add_argument("--pdf-channel", default="chromium",
                    help="--pdf 인쇄 브라우저 (기본 chromium, 예: msedge). @page 여백 상자 지원 판"
                         "(Chromium 131+)이 아니면 실패")
    ap.add_argument("--release", action="store_true",
                    help="--pdf 결과를 원본·배포본 두 벌로 낸다 — <출력>/원본/·배포본/(폴더 이름은 설정 "
                         "render.release_dirs). 배포본은 AES-256 권한 암호(편집·복사·주석·조립 막음, 인쇄 허용). "
                         "암호는 환경 변수 TECHDOC_PDF_OWNER_PW(12자 이상)로만 받으며 없으면 빌드 전에 실패(종료 1) (F90)")
    ap.add_argument("--stamp-org", dest="stamp_org", default="", metavar="NAME",
                    help="--release 배포본에 기관 이름 워터마크(PyMuPDF 필요)")
    ap.add_argument("--allow-small-figures", dest="allow_small_figures", action="store_true",
                    help="--pdf 그림 글자 하한(print.size.min) 미달을 실패(종료 1)가 아닌 경고로 — "
                         "그림은 줄이지 않고 그대로 찍히며 pdf_report.json figures_below_min에 남는다 (F91)")
    args = ap.parse_args()

    # ── IR 모드: 디자인 토큰을 쓰지 않으므로 토큰 로드보다 앞에 ──
    if args.exclude_config and not (args.webbook and args.cards_dir and not args.from_md):
        # 제외 규칙이 조용히 무시되면 전문가판이 '일반용'으로 나갈 수 있다 — 막는다 (F62)
        ap.error("--exclude-config는 --webbook --cards-dir(--from-md 아님)에서만 쓸 수 있다")
    from techdoc_core.qc.config import plugin_output_problem

    problem = plugin_output_problem(args.output)  # 기본 ./output이 플러그인 폴더로 풀린 경우 등(리뷰 I-2)
    if problem:
        print(f"오류: {problem}", file=sys.stderr)
        return 2
    stop = _missing_input(args)  # 게이트보다 먼저 — 없는 경로를 「외부 원고」로 통과시키지 않는다(V-17)
    if stop is not None:
        return stop
    stop = _plan_gate(ap, args)  # 아무것도 만들기 전에 — 막히면 출력 폴더도 생기지 않는다
    if stop is not None:
        return stop
    if args.ir:
        return _main_ir(ap, args)
    if args.stamp_org:
        args.release = True
    if args.release and not args.pdf:
        ap.error("--release·--stamp-org는 --pdf와 함께 쓴다 (원본 PDF를 먼저 만든다)")
    if args.allow_small_figures and not args.pdf:
        ap.error("--allow-small-figures는 --pdf와 함께 쓴다")
    if args.release:  # 오래 걸리는 빌드 전에 조건부터 — 암호가 없으면 아무것도 만들지 않는다
        from techdoc_core.renderers.pdf_release import (
            CryptoUnavailableError,
            OwnerPasswordError,
            StampUnavailableError,
            owner_password,
            require_crypto,
            require_pymupdf,
        )
        try:
            owner_password()
            require_crypto()
            if args.stamp_org:
                require_pymupdf()
        except (OwnerPasswordError, StampUnavailableError, CryptoUnavailableError) as e:
            print(f"오류: {e}", file=sys.stderr)
            return 1
    if args.pdf:
        args.webbook = True  # 책 조판 PDF는 웹북 HTML을 인쇄한다(v1.12-d1) — 웹북을 먼저 만든다

    tokens = _project_tokens(ap, args)

    # ── 웹북 모드: 단일파일 render 경로와 독립 (non-breaking) ──
    if args.webbook:
        if not args.cards_dir and not args.from_md:
            ap.error("--webbook 사용 시 --cards-dir 또는 --from-md 필수")
        from techdoc_core.render.variant import load_exclude_config
        from techdoc_core.renderers.webbook import WebbookExporter
        from techdoc_core.routing_config import DEFAULT_ROUTING, load_routing_config
        routing = load_routing_config(args.routing_config) if args.routing_config else DEFAULT_ROUTING
        out_dir = Path(args.output)
        exporter = WebbookExporter(routing)
        term_map = None
        if args.term_map:
            import json as _json
            term_map = _json.loads(Path(args.term_map).read_text(encoding="utf-8"))
        institutions = [s.strip() for s in args.institutions.split(",") if s.strip()]
        cite_index, refs_path = _webbook_citation(
            ap, args, Path(args.from_md or args.cards_dir).resolve())
        stop = _pregate(ap, args, cards=None if args.from_md else Path(args.cards_dir),
                        refs=refs_path, draft_dir=Path(args.from_md) if args.from_md else None,
                        anchor=Path(args.from_md or args.cards_dir).resolve().parent)
        if stop is not None:
            return stop
        brand =dict(theme=args.theme or "light", logo=args.logo, subtitle=args.subtitle,
                     institutions=institutions, cover=args.cover or None, tokens=tokens,
                     attr_list=_project_attr_list(ap, args), refs=cite_index)
        if args.from_md:
            try:  # IR 경로(v1.12-b6) — 같은 부에 같은 장 id md가 둘이면 내용을 버리지 않고 멈춘다
                stats = exporter.export_md_dir(
                    args.from_md, out_dir, title=args.title,
                    version=args.doc_version, edition=args.edition, term_map=term_map, **brand,
                )
            except (ValueError, OSError) as e:
                print(f"오류: {e}", file=sys.stderr)
                return 2
            src = "md"
        else:
            from techdoc_core.render.variant import VariantReport
            try:
                excl = load_exclude_config(args.exclude_config) if args.exclude_config else None
                stats = exporter.export(
                    args.cards_dir, out_dir, title=args.title, variant=args.variant,
                    version=args.doc_version, edition=args.edition, term_map=term_map,
                    exclude_config=excl, **brand,
                )
            except (ValueError, OSError) as e:
                print(f"오류: {e}", file=sys.stderr)
                return 2
            src = f"{args.variant}판"
            rep = stats.get("variant")
            if rep:  # 무엇을 뺐는지·고쳤는지 항상 보고 (F62 — 조용한 제외 금지)
                vr = VariantReport(**rep)
                for line in vr.lines():
                    print(line)
                for w in vr.warnings:
                    print(f"경고: {w}", file=sys.stderr)
        print(f"OK: {out_dir / 'index.html'} ({stats['pages']} 페이지, {stats['parts']} Part, "
              f"{src}, {stats['theme']} 테마, 표지 {stats['cover']['motif']}/{stats['cover']['layout']})")
        if not args.from_md:
            print_field_report(args.cards_dir)
        cit = stats.get("citations")
        if cit is None:
            print("경고: 참고문헌 목록(reference_list.json)을 찾지 못함 — 인용이 원고 번호 꼴로 보이고 "
                  "참고문헌 쪽이 없다 (--refs로 지정, F89)", file=sys.stderr)
        else:
            print(f"인용: {cit['style']} · 참고문헌 {cit['cited']}건 ({refs_path})")
            if cit["missing"]:
                print(f"경고: 참고문헌 목록에 없는 인용 {len(cit['missing'])}건(본문·발췌) — "
                      f"「[출처 미확인]」로 표시함: {', '.join(cit['missing'])}", file=sys.stderr)
            if cit.get("ambiguous"):
                print(f"경고: 줄여 쓴 번호 목록이 모호함 {len(cit['ambiguous'])}건 — 적힌 그대로로 읽음(다른 후보도 "
                      f"목록에 있음, 원고 확인): {'; '.join(cit['ambiguous'])}", file=sys.stderr)
            if cit.get("in_math"):
                print(f"경고: 수식 속 인용 번호 {len(cit['in_math'])}건 — 수식은 바꾸지 않아 번호가 "
                      f"보인다(수식 밖으로 옮길 것): {', '.join(cit['in_math'])}", file=sys.stderr)
        print_webbook_scan(out_dir)
        code = 0
        if args.pdf:
            meta = _doc_meta(args, Path(args.from_md or args.cards_dir).resolve().parent)
            code = _book_pdf(ap, args, exporter, out_dir, meta=meta)
            if code == 2:
                return code
        if args.measure:
            return max(code, _measure_figures(out_dir))
        return code

    # ── 트리 모드: 단일파일 render 경로와 독립 (non-breaking) ──
    if args.tree:
        if not args.cards_dir:
            ap.error("--tree 사용 시 --cards-dir 필수")
        if args.project:
            print("경고: --project는 --tree(마크다운 트리)에 쓰이지 않는다 — 디자인 토큰은 "
                  "--webbook·단일파일 HTML·PDF·DOCX에만 적용", file=sys.stderr)
        from techdoc_core.routing_config import load_routing_config
        routing = load_routing_config(args.routing_config) if args.routing_config else None
        out_dir = Path(args.output)
        stats = render_md_tree(args.cards_dir, out_dir, routing, args.with_series_index)
        print(f"OK: {out_dir / 'INDEX.md'} ({sum(stats.values())} 문서)")
        print_field_report(args.cards_dir)
        return 0

    if not args.legacy:  # v1.12-d4 기본 — IR 경로 (설계 Q6)
        return _main_single(ap, args)
    if not args.input:
        ap.error("-i/--input 필수 (--legacy는 document_final.json만 읽는다)")
    print("알림: --legacy — 옛 단일파일 경로(design_templates). v2.0에서 없앤다 — 기본 경로(IR)를 쓸 것",
          file=sys.stderr)

    doc = Document.load(Path(args.input))
    ref_list = None
    if args.refs and Path(args.refs).exists():
        import json as _json
        ref_data = _json.loads(Path(args.refs).read_text(encoding="utf-8"))
        # ReferenceList 재구성 (간이)
        from techdoc_core.models import Reference
        refs = [Reference.from_dict(r) for r in ref_data.get("refs", [])]
        ref_list = ReferenceList(references=refs)

    # 디자인 선택
    from scripts.select_design import detect_type, load_design_config, load_design_css
    type_key = args.design_type or detect_type(doc.title)
    config = load_design_config(type_key)
    css = load_design_css(config)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d%H%M")
    title_clean = re.sub(r"[^\w가-힣]", "", doc.title)[:40]
    base = f"{title_clean}_{timestamp}"

    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    if "webbook" in formats:  # 조용히 건너뛰지 않는다(검증 F3 V-18)
        print("경고: --legacy 경로는 웹북을 만들지 않는다 — 웹북은 --legacy 없이(기본 경로) 다시 렌더한다",
              file=sys.stderr)
    if {"html", "pdf", "docx"} & set(formats):  # md 출력은 이 앞 게이트 대상 밖(웹북·HTML·PDF·DOCX)
        in_dir = Path(args.input).resolve().parent
        stop = _pregate(ap, args, cards=in_dir / "cards",
                        refs=Path(args.refs) if args.refs and Path(args.refs).is_file() else None,
                        draft_dir=None, anchor=in_dir)
        if stop is not None:
            return stop
    html_path = None
    if args.project and not {"html", "pdf", "docx"} & set(formats):
        print("경고: --project는 md 출력에 쓰이지 않는다 — 디자인 토큰은 HTML·PDF·DOCX에만 적용",
              file=sys.stderr)

    if "html" in formats:
        html_path = render_html(doc, css, output_dir, f"{base}.html", ref_list=ref_list,
                                tokens=tokens)
        print(f"OK: {html_path}")

    if "pdf" in formats and html_path:
        pdf_path = render_pdf(html_path, output_dir, f"{base}.pdf", tokens=tokens)
        if pdf_path:
            print(f"OK: {pdf_path}")

    if "docx" in formats and html_path:
        docx_path = render_docx(html_path, output_dir, doc.title, f"{base}.docx", tokens=tokens)
        if docx_path:
            print(f"OK: {docx_path}")

    if "md" in formats:
        # 원본 KeyRef 필드(authors·institution)로 APA — 설정(render.citation·group_author_fields)은
        # 웹북과 같게, --refs 경로가 없으면 경고(옛 동작대로 계속)
        cite, _refs_path = _webbook_citation(ap, args, None, strict=False)
        md_path = render_md(doc, output_dir, f"{base}.md", ref_list=ref_list, cite=cite)
        print(f"OK: {md_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
