"""PDF Exporter — HTML → PDF 변환."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from techdoc_core.design.tokens import Tokens, load_tokens

console = Console()


class PDFExporter:
    """HTML 파일을 PDF로 변환."""

    def export(self, html_path: Path, output_dir: Path, filename: str = "document.pdf",
               tokens: Tokens | None = None) -> Path | None:
        """HTML → PDF 변환.

        playwright 또는 weasyprint 사용. 미설치 시 건너뜀.
        쪽 여백은 토큰 `legacy.page.margin.*`에서 (F92). tokens 없으면 본체 토큰.
        """
        output_path = output_dir / filename
        t = tokens if tokens is not None else load_tokens()
        margin = {side: t.css(f"legacy.page.margin.{side}")
                  for side in ("top", "bottom", "left", "right")}

        # 방법 1: playwright
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page()
                page.goto(f"file:///{html_path.resolve()}")
                page.pdf(
                    path=str(output_path),
                    format="A4",
                    margin=margin,
                    print_background=True,
                )
                browser.close()
            console.print(f"  PDF: {output_path}")
            return output_path
        except ImportError:
            pass
        except Exception as e:
            console.print(f"  [yellow]playwright PDF 실패: {str(e)[:50]}[/yellow]")

        # 방법 2: weasyprint
        try:
            from weasyprint import HTML
            HTML(filename=str(html_path)).write_pdf(str(output_path))
            console.print(f"  PDF: {output_path}")
            return output_path
        except ImportError:
            pass
        except Exception as e:
            console.print(f"  [yellow]weasyprint PDF 실패: {str(e)[:50]}[/yellow]")

        console.print("  [dim]PDF 변환 건너뜀 (playwright 또는 weasyprint 필요)[/dim]")
        return None
