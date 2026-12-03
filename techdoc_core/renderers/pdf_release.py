"""원본·배포본 두 벌 (v1.12-d2, F90 — 정식판 규칙).

원본은 책 조판 PDF(d1) 그대로 보관용으로 복사한다. 배포본은 같은 내용(쪽 수·책갈피·링크)에
권한 암호(pypdf AES-256)를 걸어 편집·글 복사·주석·양식·쪽 조립을 막고, 인쇄(고품질 포함)와
접근성 추출은 허용한다. 열기 암호는 없다. 필요하면 배포본에만 기관 이름 워터마크(PyMuPDF)를 넣는다.
분권이면 권마다 두 벌을 만들고, 전부 성공해야만 두 폴더에 내놓는다(작업 폴더에서 만든 뒤 옮김).
배포 막음(검증 V-03 — PDF 점검의 막음 지적, 배포본 점검 어긋남)이면 원본만 내놓는다.

보안 규칙 (Review Focus 4):
- 권한 암호는 환경 변수 `TECHDOC_PDF_OWNER_PW`에서만 받는다. 없거나 12자 미만이면 배포본을 만들지 않는다.
- 암호 값은 오류 메시지·보고 JSON·로그·표준 출력 어디에도 쓰지 않는다(길이도 적지 않는다).
- 네트워크를 쓰지 않는다. LLM 호출 0회.

결정성: 원본은 입력 바이트 그대로다. 배포본은 AES가 난수(IV·salt)를 쓰므로 바이트가 매번 다르다 —
암호화의 안전을 약하게 하지 않으려고 시드를 고정하지 않는다. 대신 점검 보고(쪽·책갈피·링크·권한)는
결정론적이며 `check_release`가 같음을 확인한다.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions as P

ENV = "TECHDOC_PDF_OWNER_PW"
MIN_PW_LEN = 12
DEFAULT_DIRS = ("원본", "배포본")
# ISO 32000-1 Table 22: /P의 7-8번·13-32번 비트는 예약 — 반드시 1
RESERVED_BITS = 0xFFFFF0C0
ALLOW = P(int(P.PRINT | P.PRINT_TO_REPRESENTATION | P.EXTRACT_TEXT_AND_GRAPHICS) | RESERVED_BITS)

# (이름, 플래그, 허용 여부) — check_release 가 권한 표 그대로인지 본다
PERMISSION_TABLE = (
    ("인쇄", P.PRINT, True),
    ("고품질 인쇄", P.PRINT_TO_REPRESENTATION, True),
    ("접근성 추출", P.EXTRACT_TEXT_AND_GRAPHICS, True),
    ("편집", P.MODIFY, False),
    ("글 복사", P.EXTRACT, False),
    ("주석", P.ADD_OR_MODIFY, False),
    ("양식", P.FILL_FORM_FIELDS, False),
    ("쪽 조립", P.ASSEMBLE_DOC, False),
)

_VOL_RE = re.compile(r"_\d+권$")
MANIFEST = ".techdoc_release.json"  # 이 도구가 낸 파일 목록(책별) — 옛 권을 치울 때 출처 확인
MANIFEST_SCHEMA = "techdoc-release-manifest/1"


class OwnerPasswordError(RuntimeError):
    """권한 암호가 없거나 짧다. 메시지에 값을 싣지 않는다."""


class StampUnavailableError(RuntimeError):
    """워터마크에 필요한 PyMuPDF가 없다."""


class CryptoUnavailableError(RuntimeError):
    """AES-256을 쓸 암호 공급자(cryptography)가 없다."""


class ReleaseInputError(RuntimeError):
    """이번 빌드의 PDF 산출물이 없다 — 낡은 파일로 대신하지 않는다."""


def owner_password() -> str:
    pw = os.environ.get(ENV, "")
    if len(pw) < MIN_PW_LEN:
        raise OwnerPasswordError(
            f"환경 변수 {ENV}가 없거나 짧습니다({MIN_PW_LEN}자 이상 필요) — "
            "배포본의 권한 암호는 파일·원고·기록에 적지 않고 환경 변수로만 받습니다")
    return pw


def crypto_provider() -> str:
    """pypdf가 고른 암호 공급자 이름(cryptography | pycryptodome | local_crypt_fallback)."""
    from pypdf._crypt_providers import crypt_provider

    return crypt_provider[0]


def require_crypto() -> None:
    if crypto_provider() not in ("cryptography", "pycryptodome"):
        raise CryptoUnavailableError(
            "AES-256 암호화에 필요한 암호 라이브러리(cryptography)가 없습니다 — "
            '`pip install "pypdf[crypto]"`(또는 `pip install techdoc-plugin[pdf]`) 후 다시 실행하세요')


def require_pymupdf():
    try:
        import pymupdf as mod
    except ImportError:
        try:
            import fitz as mod
        except ImportError as e:
            raise StampUnavailableError(
                "--stamp-org(워터마크)에는 PyMuPDF가 필요합니다 — "
                "`pip install pymupdf` 후 다시 실행하세요(core 의존이라 보통 설치돼 있습니다)") from e
    return mod


def _outline_count(items) -> int:
    return sum(_outline_count(it) if isinstance(it, list) else 1 for it in items)


def _link_count(reader: PdfReader) -> int:
    n = 0
    for pg in reader.pages:
        for a in pg.get("/Annots") or []:
            if a.get_object().get("/Subtype") == "/Link":
                n += 1
    return n


def _measure(reader: PdfReader) -> tuple[int, int, int]:
    return len(reader.pages), _outline_count(reader.outline), _link_count(reader)


def _stamp_bytes(src: Path | bytes, org: str) -> bytes:
    """배포본에만 넣는 기관 워터마크 — 쪽마다 바닥글 한 줄 + 옅은 대각선 글자. 결정론적.

    위치는 글자 폭 실측(get_text_length)으로 가운데에 맞추고, 대각선 글자는 쪽 폭에 안 들어가면 줄인다.
    """
    mod = require_pymupdf()
    doc = mod.open(stream=src, filetype="pdf") if isinstance(src, bytes) else mod.open(str(src))
    try:
        for page in doc:
            w, h = page.rect.width, page.rect.height
            foot = mod.get_text_length(org, fontname="korea", fontsize=9)
            page.insert_text((max(4.0, (w - foot) / 2), h - 18), org, fontname="korea", fontsize=9,
                             color=(0.4, 0.4, 0.4), fill_opacity=0.7)
            size = 48.0
            big = mod.get_text_length(org, fontname="korea", fontsize=size)
            if (big + size) * 0.7071 > w - 16:  # 글줄 높이까지 더한 대각 폭이 쪽 안에 들게
                size = size * (w - 16) / ((big + size) * 0.7071)
                big = mod.get_text_length(org, fontname="korea", fontsize=size)
            half = big * 0.7071 / 2  # 45도 — 가운데 기준 가로세로 반씩
            pivot = mod.Point(w / 2 - half + size * 0.25, h / 2 + half)
            page.insert_text(pivot, org, fontname="korea", fontsize=size, color=(0.6, 0.6, 0.6),
                             fill_opacity=0.12, morph=(pivot, mod.Matrix(45)))
        return doc.tobytes(garbage=0, deflate=True)
    finally:
        doc.close()


def protect(src: Path, dst: Path, *, stamp_org: str = "", title_pdf: Path | None = None) -> None:
    """원본 → 배포본. 권한 암호는 환경 변수에서만 읽는다. 임시 파일에 써서 옮기므로 실패해도 깨진 파일이 없다.

    title_pdf: 배포본 표제지 한 쪽(「배포본」 표시, `pdf_book.print_title_page`) — 있으면 표제지 쪽 내용을
    바꿔 끼운 뒤 워터마크·암호(리뷰 C1). 원본 파일은 건드리지 않는다."""
    pw = owner_password()
    require_crypto()
    data: bytes | None = None
    if title_pdf is not None:
        from techdoc_core.renderers import pdf_book
        try:
            data = pdf_book.swap_title_page(Path(src), title_pdf)
        except pdf_book.PdfBookError:
            raise
        except Exception as e:  # pypdf 내부 오류 등 — 같은 「끼우지 못함」으로(재검토 N-2)
            raise pdf_book.PdfBookError(f"{type(e).__name__}: {e}") from e
    if stamp_org:
        writer = PdfWriter(clone_from=io.BytesIO(_stamp_bytes(data or Path(src), stamp_org)))
    elif data is not None:
        writer = PdfWriter(clone_from=io.BytesIO(data))
    else:
        writer = PdfWriter(clone_from=str(src))
    writer.encrypt(user_password="", owner_password=pw, permissions_flag=ALLOW, algorithm="AES-256")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            writer.write(f)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def encryption_info(path: Path) -> dict:
    """암호 사전의 /V·/R — AES-256은 V 5·R 6."""
    enc = PdfReader(str(path)).trailer.get("/Encrypt")
    enc = enc.get_object() if enc is not None else {}
    return {"V": int(enc.get("/V", 0)), "R": int(enc.get("/R", 0))}


def check_release(src: Path, dst: Path) -> list[str]:
    """배포본이 원본과 같은 내용(쪽 수·책갈피·링크)이고 권한·암호 방식이 표 그대로인지. 빈 목록이면 통과."""
    b = PdfReader(str(dst))
    if not b.is_encrypted:
        return ["암호 없음"]
    bad: list[str] = []
    if b.decrypt("") == 0:
        return ["열기 암호가 걸림"]
    a = PdfReader(str(src))
    (pa, oa, la), (pb, ob, lb) = _measure(a), _measure(b)
    if pa != pb:
        bad.append(f"쪽 수 {pa}≠{pb}")
    if oa != ob:
        bad.append(f"책갈피 {oa}≠{ob}")
    if la != lb:
        bad.append(f"링크 {la}≠{lb}")
    perm = b.user_access_permissions
    for name, flag, want in PERMISSION_TABLE:
        if bool(perm & flag) != want:
            bad.append(f"{name} {'막힘' if want else '열림'}")
    enc = encryption_info(dst)
    if enc != {"V": 5, "R": 6}:
        bad.append(f"암호 방식 V{enc['V']}·R{enc['R']} (AES-256은 V5·R6)")
    return bad


@dataclass
class ReleaseReport:
    original: Path
    distribution: Path | None  # None — 배포를 막아 배포본을 내놓지 않았다(검증 V-03)
    pages: int = 0
    bookmarks: int = 0
    links: int = 0
    stamp_org: str = ""
    encryption: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        made = self.distribution is not None  # 배포본이 없으면 암호·권한 칸은 null(있는 것처럼 읽히지 않게)
        return {"original": str(self.original),
                "distribution": str(self.distribution) if made else None,
                "pages": self.pages, "bookmarks": self.bookmarks, "links": self.links,
                "stamp_org": self.stamp_org, "algorithm": "AES-256" if made else None,
                "encryption": dict(self.encryption) if made else None,
                "permissions": ({n: ("허용" if w else "막음") for n, _f, w in PERMISSION_TABLE}
                                if made else None),
                "problems": list(self.problems)}

    def lines(self) -> list[str]:
        if self.distribution is None:
            dist = [f"  배포본: 만들지 않음(배포 막음) — 원본 {self.pages}쪽"]
        else:
            dist = [f"  배포본: {self.distribution} "
                    f"(쪽 {self.pages} · 책갈피 {self.bookmarks} · 링크 {self.links}"
                    f"{' · 워터마크 ' + self.stamp_org if self.stamp_org else ''})"]
        out = [f"  원본:   {self.original}", *dist]
        out += [f"  지적: {p}" for p in self.problems]
        return out


@dataclass
class ReleaseSet:
    """권마다 한 벌씩 — 분권이 아니면 한 개."""
    editions: list[ReleaseReport] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)  # 이번에 치운 옛 산출물(`<폴더>/<이름>`)
    skipped: list[str] = field(default_factory=list)  # 안전하지 않아 건너뛴 매니페스트 항목
    remove_failed: list[str] = field(default_factory=list)  # 지우려다 실패한 옛 산출물
    # 검증 V-03 — 배포를 막은 지적(무엇·어디·고칠 길)·배포본과 함께 싣는 경고·점검 보고 경로
    blocked: list[str] = field(default_factory=list)
    # 실패(빌드 종료 1이지만 배포본은 만든다 — 공개 규칙 Q8-064 그림 글자 하한 미달). 경고와 섞지 않는다(리뷰 I-2)
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # 배포를 막은 빌드에서 이전 빌드의 배포본이 남아 있음(지우지 않는다 — 이번 원본과 다른 빌드)
    stale: list[str] = field(default_factory=list)
    pdf_report: str = ""
    qc_report: str | None = None

    @property
    def problems(self) -> list[str]:
        return [f"{e.original.name}: {p}" for e in self.editions for p in e.problems]

    @property
    def distribution_made(self) -> bool:
        return bool(self.editions) and all(e.distribution is not None for e in self.editions)

    def to_dict(self) -> dict:
        return {"editions": [e.to_dict() for e in self.editions],
                "pages": sum(e.pages for e in self.editions), "problems": self.problems,
                "blocking": list(self.blocked) + [f"배포본 점검 — {p}" for p in self.problems],
                "failures": list(self.failures), "warnings": list(self.warnings),
                "stale_distribution": list(self.stale),
                "pdf_report": self.pdf_report, "qc_report": self.qc_report,
                "removed": list(self.removed), "skipped_manifest_entries": list(self.skipped),
                "remove_failed": list(self.remove_failed)}

    def lines(self) -> list[str]:
        out = [ln for e in self.editions for ln in e.lines()]
        if self.stale:
            out.append(f"  이전 빌드의 배포본이 남아 있음 {len(self.stale)}개 — 이번 원본과 다른 빌드이니 "
                       f"배포하지 말 것(지우지 않음): {', '.join(self.stale)}")
        if self.removed:
            out.append(f"  이전 빌드의 옛 파일 {len(self.removed)}개 치움: {', '.join(self.removed)}")
        if self.skipped:
            out.append(f"  매니페스트 항목 {len(self.skipped)}개 건너뜀(안전하지 않은 이름): "
                       f"{', '.join(self.skipped)}")
        for f in self.remove_failed:
            out.append(f"  옛 파일 삭제 실패: {f}")
        return out


def _safe_entry(out_dir: Path, d: str, name) -> bool:
    """매니페스트 항목이 폴더 안의 순수한 `.pdf` 파일 이름인가 — 경로 꼴·상위·절대·드라이브 거부."""
    if not isinstance(name, str) or not name or name != Path(name).name:
        return False
    if any(c in name for c in r"/\:") or name in (".", "..") or not name.lower().endswith(".pdf"):
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in name):  # NUL·제어 문자
        return False
    try:
        base = (out_dir / d).resolve()
        return (base / name).resolve().parent == base
    except (OSError, ValueError):
        return False


def _same_file(a: Path, b: Path) -> bool:
    """같은 파일인가 — 대소문자 구분 없는 파일 시스템·8.3 짧은 이름 별칭까지 본다."""
    if os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b)):
        return True
    try:
        return os.path.samefile(a, b)
    except (OSError, ValueError):
        return False


def _read_manifest(out_dir: Path) -> dict:
    try:
        data = json.loads((out_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    books = data.get("books") if isinstance(data, dict) else None
    return books if isinstance(books, dict) else {}


def _write_manifest(out_dir: Path, books: dict) -> None:
    path = out_dir / MANIFEST
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"schema": MANIFEST_SCHEMA, "books": books}, ensure_ascii=False,
                              indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def make_releases(pdfs: list[Path], out_dir: Path, *, dirs: tuple[str, str] = DEFAULT_DIRS,
                  stamp_org: str = "", book: str | None = None, distribution: bool = True,
                  blocked: list[str] | None = None,
                  title_pdfs: dict[str, Path] | None = None) -> ReleaseSet:
    """이번 빌드의 PDF 목록으로만 `<out_dir>/<원본>/`·`<배포본>/`에 두 벌씩 만든다(분권이면 권마다).

    암호·암호 라이브러리·PyMuPDF·입력 파일을 먼저 확인하고, 작업 폴더에서 전부 만든 뒤에야 옮긴다 —
    옮기다 실패하면 옮긴 것을 되돌려 이전 산출물을 그대로 둔다(복원이 실패하면 `.release_stage/bak`을
    남기고 위치를 stderr로 알림). 이번 산출물과 이름이 정확히 같은 기존 파일은 덮어쓴다(실행 중 백업).
    매니페스트 항목은 폴더 안 순수 `.pdf` 이름일 때만 따르고 아니면 건너뛰며 알린다. 옛 권은 **출처 확인**으로만 치운다:
    이 도구가 이전에 쓴 매니페스트(`.techdoc_release.json`, 책별 파일 목록)에 있고 이번 목록에 없는
    파일만이며, 비슷한 이름이라도 사용자 파일·매니페스트에 없는 파일은 건드리지 않는다(지우기는 전부
    옮긴 뒤). 치운 것은 `ReleaseSet.removed`. book: 매니페스트의 책 이름(기본은 첫 PDF 이름에서 `_<n>권`을 뗀 것).

    배포 막음(검증 V-03): distribution=False(PDF 점검의 막음 지적 `blocked`가 있을 때)이거나 배포본 점검
    (`check_release` — 쪽·책갈피·링크·권한)이 어긋나면 원본만 내놓고 배포본은 내놓지 않는다. 이전 빌드의
    배포본은 지우지 않고 `ReleaseSet.stale`로 알린다(이번 원본과 다른 빌드).

    title_pdfs: PDF 이름 → 「배포본」 표제지 한 쪽(리뷰 C1). 배포본에만 끼우고 원본은 인쇄 바이트 그대로.
    """
    out_dir = Path(out_dir)
    pdfs = [Path(p) for p in pdfs]
    if not pdfs:
        raise ReleaseInputError("이번 빌드의 PDF 산출물이 없습니다")
    if distribution:
        owner_password()
        require_crypto()
        if stamp_org:
            require_pymupdf()
    missing = [p.name for p in pdfs if not p.is_file()]
    if missing:
        raise ReleaseInputError(
            f"이번 빌드의 PDF가 없습니다(낡은 파일로 대신하지 않음): {', '.join(missing)}")
    book = book or _VOL_RE.sub("", pdfs[0].stem)
    created_out = not out_dir.exists()
    stage = out_dir / ".release_stage"
    pre_existing = {d: (out_dir / d).exists() for d in dirs}
    placed: list[tuple[Path, Path | None]] = []  # (놓은 자리, 덮어쓰기 전 백업)
    restore_failed: list[str] = []
    keep_stage = False
    try:
        stage.mkdir(parents=True, exist_ok=True)
        staged: list[tuple[Path, Path, ReleaseReport]] = []
        for pdf in pdfs:
            so, sd = stage / "o" / pdf.name, stage / "d" / pdf.name
            so.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(pdf, so)
            pages, bookmarks, links = _measure(PdfReader(str(so)))
            swap_err = ""
            if distribution and title_pdfs is not None and pdf.name not in title_pdfs:
                # 표제지 목록이 주어졌는데 이 권이 없다 — 「원본」 표제지 배포본을 내지 않는다(재검토 N-2)
                swap_err = (f"배포본 표제지 없음 — 표제지 목록에 {pdf.name}이 없다 "
                            f"(목록: {', '.join(sorted(title_pdfs)) or '비어 있음'})")
            elif distribution:
                from techdoc_core.renderers.pdf_book import PdfBookError
                try:
                    protect(so, sd, stamp_org=stamp_org,
                            title_pdf=(title_pdfs or {}).get(pdf.name))
                except PdfBookError as e:  # 「배포본」 표제지를 못 끼움 — 배포본 없이 원본만(리뷰 C1)
                    swap_err = f"배포본 표제지를 끼우지 못함 — {e}"
            if swap_err:
                rep = ReleaseReport(out_dir / dirs[0] / pdf.name, out_dir / dirs[1] / pdf.name,
                                    pages, bookmarks, links, stamp_org, {}, [swap_err])
            elif distribution:
                rep = ReleaseReport(out_dir / dirs[0] / pdf.name, out_dir / dirs[1] / pdf.name,
                                    pages, bookmarks, links, stamp_org, encryption_info(sd),
                                    check_release(so, sd))
            else:
                rep = ReleaseReport(out_dir / dirs[0] / pdf.name, None, pages, bookmarks, links)
            staged.append((so, sd, rep))
        # 배포본 점검이 하나라도 어긋나면 배포본은 한 권도 내놓지 않는다(원본은 둔다)
        give = distribution and not any(st[2].problems for st in staged)
        if not give:
            for st in staged:
                st[2].distribution = None
        used = dirs if give else dirs[:1]
        try:
            for idx, d in enumerate(used):  # 먼저 전부 옮긴다 — 지우기는 그 뒤에
                (out_dir / d).mkdir(parents=True, exist_ok=True)
                for st in staged:
                    target = out_dir / d / st[idx].name
                    backup = None
                    if target.exists():
                        backup = stage / "bak" / d / target.name
                        backup.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(target, backup)
                    placed.append((target, backup))
                    os.replace(st[idx], target)
        except BaseException:
            for target, backup in reversed(placed):  # 옮긴 것을 되돌린다 — 하나가 실패해도 나머지는 계속
                try:
                    if backup is not None:
                        shutil.copyfile(backup, target)
                    else:
                        target.unlink(missing_ok=True)
                except OSError as e:
                    restore_failed.append(f"{target}: {e}")
            if restore_failed:  # 백업을 지우지 않는다 — 사용자가 직접 복원할 수 있게
                keep_stage = True
                print(f"오류: 되돌리기 중 복원 실패 {len(restore_failed)}건 — 덮어쓰기 전 파일의 백업이 "
                      f"{stage / 'bak'} 에 남아 있습니다(직접 복원 필요): {'; '.join(restore_failed)}",
                      file=sys.stderr)
            raise
        books = _read_manifest(out_dir)
        old = books.get(book) if isinstance(books.get(book), dict) else {}
        new_names = {d: sorted(st[idx].name for st in staged) for idx, d in enumerate(used)}
        stale: list[str] = []
        for d in dirs[len(used):]:  # 내놓지 않은 폴더 — 옛 목록을 그대로 두고 남은 파일을 알린다
            prev = old.get(d)
            new_names[d] = list(prev) if isinstance(prev, list) else []
            stale += [f"{d}/{n}" for n in new_names[d]
                      if _safe_entry(out_dir, d, n) and (out_dir / d / n).is_file()]
        todo: list[tuple[str, str]] = []
        skipped: list[str] = []
        for d in used:
            prev = old.get(d)
            for name in prev if isinstance(prev, list) else []:
                if name in new_names[d]:
                    continue
                if _safe_entry(out_dir, d, name):
                    todo.append((d, name))
                else:  # 변조·손상된 항목 — 지우지 않고 알린다
                    skipped.append(f"{d}/{name}")
        books[book] = new_names
        _write_manifest(out_dir, books)  # 지우기 전에 기록 — 지우다 끊겨도 같은 파일을 다시 노리지 않는다
        removed: list[str] = []
        failed: list[str] = []
        for d, name in todo:
            path = out_dir / d / name
            if any(_same_file(path, out_dir / d / st[idx].name)
                   for st in staged for idx, dd in enumerate(dirs) if dd == d):
                continue  # 이번 실행이 만든 파일의 다른 이름(대소문자·짧은 이름) — 지우지 않는다
            try:
                if path.is_file():
                    path.unlink()
                    removed.append(f"{d}/{name}")
            except OSError as e:
                failed.append(f"{d}/{name}: {e}")
        for sk in skipped:
            print(f"경고: 매니페스트 항목 건너뜀(안전하지 않은 이름) — {sk}", file=sys.stderr)
        return ReleaseSet([rep for _o, _d, rep in staged], removed, skipped, failed,
                          blocked=list(blocked or []), stale=stale)
    finally:
        if not keep_stage:
            shutil.rmtree(stage, ignore_errors=True)
        for d in dirs:  # 실패해 만들다 만 빈 폴더는 남기지 않는다
            path = out_dir / d
            if not pre_existing[d] and path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        if created_out and out_dir.is_dir() and not any(out_dir.iterdir()):
            out_dir.rmdir()


def make_release(pdf: Path, out_dir: Path, *, dirs: tuple[str, str] = DEFAULT_DIRS,
                 stamp_org: str = "", book: str | None = None) -> ReleaseReport:
    """PDF 하나의 두 벌 — `make_releases`의 단일 꼴."""
    return make_releases([pdf], out_dir, dirs=dirs, stamp_org=stamp_org, book=book).editions[0]


def write_report(rep: ReleaseReport | ReleaseSet, out_dir: Path) -> Path:
    path = Path(out_dir) / "release_report.json"
    path.write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path


__all__ = ["DEFAULT_DIRS", "ENV", "MANIFEST", "CryptoUnavailableError", "OwnerPasswordError", "ReleaseInputError",
           "ReleaseReport", "ReleaseSet", "StampUnavailableError", "check_release", "crypto_provider",
           "encryption_info", "make_release", "make_releases", "owner_password", "protect",
           "require_crypto", "require_pymupdf", "write_report"]
