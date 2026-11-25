"""원본·배포본 두 벌 (v1.12-d2, F90 — 정식판 규칙).

원본은 책 조판 PDF(d1) 그대로 보관용으로 복사한다. 배포본은 같은 내용(쪽 수·책갈피·링크)에
권한 암호(pypdf AES-256)를 걸어 편집·글 복사·주석·양식·쪽 조립을 막고, 인쇄(고품질 포함)와
접근성 추출은 허용한다. 열기 암호는 없다. 필요하면 배포본에만 기관 이름 워터마크(PyMuPDF, 선택)를 넣는다.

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
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions as P

ENV = "TECHDOC_PDF_OWNER_PW"
MIN_PW_LEN = 12
DEFAULT_DIRS = ("원본", "배포본")
ALLOW = P.PRINT | P.PRINT_TO_REPRESENTATION | P.EXTRACT_TEXT_AND_GRAPHICS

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


class OwnerPasswordError(RuntimeError):
    """권한 암호가 없거나 짧다. 메시지에 값을 싣지 않는다."""


class StampUnavailableError(RuntimeError):
    """워터마크에 필요한 PyMuPDF가 없다."""


def owner_password() -> str:
    pw = os.environ.get(ENV, "")
    if len(pw) < MIN_PW_LEN:
        raise OwnerPasswordError(
            f"환경 변수 {ENV}가 없거나 짧습니다({MIN_PW_LEN}자 이상 필요) — "
            "배포본의 권한 암호는 파일·원고·기록에 적지 않고 환경 변수로만 받습니다")
    return pw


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


def require_pymupdf():
    try:
        import pymupdf as mod
    except ImportError:
        try:
            import fitz as mod
        except ImportError as e:
            raise StampUnavailableError(
                "--stamp-org(워터마크)에는 PyMuPDF가 필요합니다 — "
                "`pip install techdoc-plugin[pdf-pymupdf]`(또는 `pip install pymupdf`) 후 다시 실행하세요") from e
    return mod


def _stamp_bytes(src: Path, org: str) -> bytes:
    """배포본에만 넣는 기관 워터마크 — 쪽마다 바닥글 한 줄 + 옅은 대각선 글자. 결정론적."""
    mod = require_pymupdf()
    doc = mod.open(str(src))
    try:
        for page in doc:
            w, h = page.rect.width, page.rect.height
            page.insert_text((w / 2 - 6 * len(org), h - 18), org, fontname="korea", fontsize=9,
                             color=(0.4, 0.4, 0.4), fill_opacity=0.7)
            pivot = mod.Point(w / 2 - 3 * len(org) * 3, h / 2)
            page.insert_text(pivot, org, fontname="korea", fontsize=48, color=(0.6, 0.6, 0.6),
                             fill_opacity=0.12, morph=(pivot, mod.Matrix(45)))
        return doc.tobytes(garbage=0, deflate=True)
    finally:
        doc.close()


def protect(src: Path, dst: Path, *, stamp_org: str = "") -> None:
    """원본 → 배포본. 권한 암호는 환경 변수에서만 읽는다(없으면 OwnerPasswordError, 파일을 만들지 않음)."""
    pw = owner_password()
    if stamp_org:
        writer = PdfWriter(clone_from=io.BytesIO(_stamp_bytes(Path(src), stamp_org)))
    else:
        writer = PdfWriter(clone_from=str(src))
    writer.encrypt(user_password="", owner_password=pw, permissions_flag=ALLOW, algorithm="AES-256")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "wb") as f:
        writer.write(f)


def check_release(src: Path, dst: Path) -> list[str]:
    """배포본이 원본과 같은 내용(쪽 수·책갈피·링크)이고 권한이 표 그대로인지. 빈 목록이면 통과."""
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
    return bad


@dataclass
class ReleaseReport:
    original: Path
    distribution: Path
    pages: int = 0
    bookmarks: int = 0
    links: int = 0
    stamp_org: str = ""
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"original": str(self.original), "distribution": str(self.distribution),
                "pages": self.pages, "bookmarks": self.bookmarks, "links": self.links,
                "stamp_org": self.stamp_org, "algorithm": "AES-256",
                "permissions": {n: ("허용" if w else "막음") for n, _f, w in PERMISSION_TABLE},
                "problems": list(self.problems)}

    def lines(self) -> list[str]:
        out = [f"  원본:   {self.original}", f"  배포본: {self.distribution} "
               f"(쪽 {self.pages} · 책갈피 {self.bookmarks} · 링크 {self.links}"
               f"{' · 워터마크 ' + self.stamp_org if self.stamp_org else ''})"]
        out += [f"  지적: {p}" for p in self.problems]
        return out


def make_release(pdf: Path, out_dir: Path, *, dirs: tuple[str, str] = DEFAULT_DIRS,
                 stamp_org: str = "") -> ReleaseReport:
    """`<out_dir>/<원본>/<이름>.pdf`(원본 그대로)와 `<out_dir>/<배포본>/<이름>.pdf`를 만든다.

    암호·PyMuPDF 조건을 먼저 확인해 아무것도 만들지 않고 실패한다.
    """
    pdf, out_dir = Path(pdf), Path(out_dir)
    owner_password()
    if stamp_org:
        require_pymupdf()
    orig = out_dir / dirs[0] / pdf.name
    dist = out_dir / dirs[1] / pdf.name
    orig.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, orig)
    protect(orig, dist, stamp_org=stamp_org)
    pages, bookmarks, links = _measure(PdfReader(str(orig)))
    return ReleaseReport(orig, dist, pages, bookmarks, links, stamp_org, check_release(orig, dist))


def write_report(rep: ReleaseReport, out_dir: Path) -> Path:
    path = Path(out_dir) / "release_report.json"
    path.write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path


__all__ = [
    "DEFAULT_DIRS",
    "ENV",
    "OwnerPasswordError",
    "ReleaseReport",
    "StampUnavailableError",
    "check_release",
    "make_release",
    "owner_password",
    "protect",
    "require_pymupdf",
    "write_report",
]
