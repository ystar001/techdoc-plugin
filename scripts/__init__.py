"""TechDoc Plugin utility scripts (Python, API-free).

모든 CLI(`python -m scripts.*`)는 이 패키지를 먼저 읽는다 — 여기 한 곳에서 표준 출력·오류를 UTF-8로 바꿔
Windows cp949 콘솔·리다이렉트에서 한글·「═」 같은 글자로 죽지 않게 한다(V-39, G14). 개별 CLI의
`ensure_utf8_streams()` 호출은 그대로 두어도 된다(같은 일을 다시 할 뿐).
"""
from scripts._cli_utf8 import ensure_utf8_streams as _ensure_utf8_streams

_ensure_utf8_streams()
