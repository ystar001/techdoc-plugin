# TechDoc Plugin 설치 가이드

> **v1.12.1** — Claude Code 플러그인 · 슬래시 명령 25종 · Python 3.10 이상 · 사용법은 [USAGE.md](USAGE.md)

---

## 배포 파일

GitHub Release(`ystar001/techdoc-plugin`, 태그 `v1.12.1`)에는 아래 두 파일이 실린다.

| 파일 | 내용 |
|---|---|
| **`techdoc-plugin-v1.12.1.zip`** | flat ZIP — 풀면 `.claude-plugin/`·`commands/`·`scripts/`…가 바로 최상위에 놓인다(래퍼 폴더 없음) |
| `techdoc-plugin-v1.12.1.zip.sha256` | 무결성 확인용 해시 |

래퍼 폴더가 든 ZIP(`-wrapped`)은 Release에 싣지 않는다. 풀 폴더를 먼저 만들고 그 안에 푼다.

---

## 방법 1: ZIP + 로컬 마켓플레이스 (권장)

### 1단계: 압축 해제

**Windows (PowerShell)**:
```powershell
New-Item -ItemType Directory -Force $HOME\.claude\plugins\techdoc-plugin
Expand-Archive techdoc-plugin-v1.12.1.zip -DestinationPath $HOME\.claude\plugins\techdoc-plugin
```

**macOS / Linux**:
```bash
mkdir -p ~/.claude/plugins/techdoc-plugin
unzip techdoc-plugin-v1.12.1.zip -d ~/.claude/plugins/techdoc-plugin
```

풀린 구조:
```
~/.claude/plugins/techdoc-plugin/
├── .claude-plugin/        plugin.json · marketplace.json
├── agents/                researcher · writer · reviewer
├── commands/              슬래시 명령 25종
├── prompts/               지시문 (+ _shared · briefs)
├── scripts/               결정론적 Python 도구 (LLM 호출 0회)
├── techdoc_core/          렌더러·품질 게이트·기획 게이트
├── bundles/               규칙·게이트 묶음 (core · kinds)
├── tests/fixtures/demo/   /techdoc-demo 자료
└── pyproject.toml
```

### 2단계: SHA-256 확인 (선택)

```bash
shasum -a 256 -c techdoc-plugin-v1.12.1.zip.sha256
# Windows PowerShell — 출력 해시를 .sha256 파일 내용과 비교
Get-FileHash techdoc-plugin-v1.12.1.zip -Algorithm SHA256
```

### 3단계: Python 의존성

```bash
cd ~/.claude/plugins/techdoc-plugin
pip install -e ".[pdf,docx,deck]"     # 또는 ".[all]" — 같은 묶음
playwright install chromium           # 책 PDF·그림 실측·DOCX 그림 변환 (Chromium 131 이상)
```

| 묶음 | 들어가는 것 | 쓰는 곳 |
|---|---|---|
| (기본) | pydantic·pyyaml·jinja2·markdown·matplotlib·httpx 등 | 기획·조사 정리·IR·HTML·MD·qc |
| `pdf` | playwright · pypdf[crypto] | 책 조판 PDF · 원본/배포본 두 벌 |
| `docx` | python-docx | DOCX |
| `deck` | python-pptx · Pillow · (Windows) pywin32 | 발표자료 PPTX · PowerPoint 넘침 검사 |

`pip install`은 `techdoc_core`만 설치하고 `scripts`는 설치하지 않는다. 슬래시 명령은 플러그인 폴더(`${CLAUDE_PLUGIN_ROOT}`)에서 `python -m scripts.*`를 부르므로 따로 할 일은 없다. 터미널에서 직접 스크립트를 부를 때만 플러그인 폴더로 `cd`한다.

### 4단계: Claude Code에 등록

```
/plugin marketplace add ~/.claude/plugins/techdoc-plugin
/plugin install techdoc-plugin@techdoc-marketplace
/reload-plugins
```

### 5단계: 환경 진단

```
/techdoc-doctor
```

22개 항목을 검사한다. **`FAIL: 0`이면 설치 완료**다. `WARN`은 해당 기능을 쓸 때만 필요한 것이다.

**본문 글꼴**: 플러그인에 공식 배포본 Pretendard 1.3.9 정적 굵기 파일(400·600·700·800, WOFF2 무수정, SIL OFL 1.1 — `techdoc_core/renderers/assets/vendor/pretendard/LICENSE`)이 들어 있다. 책 PDF는 시스템 글꼴을 찾지 않고 이 파일로 본문을 찍어 Pretendard가 없는 PC에서도 본문이 내장 글꼴(Type3 아님)로 들어가고, 웹북은 설치된 Pretendard를 먼저 쓰고 없으면 이 파일을 싣는다. 따로 설치하지 않아도 된다(matplotlib 그림 글자까지 맞추려면 시스템 설치). doctor는 시스템 글꼴 폴더와 사용자별 글꼴 폴더(Windows `%LOCALAPPDATA%\Microsoft\Windows\Fonts`, macOS `~/Library/Fonts`, Linux `~/.local/share/fonts`)를 모두 본다.

| 흔한 WARN | 뜻 | 필요할 때 |
|---|---|---|
| `body font (token)` — 미설치·동봉 파일 없음 | 동봉 글꼴 파일이 빠진 설치 — 대체 글꼴(Noto Sans KR 등)로 렌더 | 플러그인 재설치(또는 Pretendard 설치) |
| `marketplace location` — 없는 폴더 | 마켓 기록이 사라진 옛 판 폴더를 가리킴(`/plugin` 마켓 조회 오류) | `/techdoc-update --force` 또는 `/plugin`으로 마켓 다시 추가 |
| `TECHDOC_PDF_OWNER_PW` 없음 | 배포본 PDF 암호가 없음 | `/techdoc-render --pdf --release`를 쓸 때만 |
| `deck (pptx·Pillow·fonts)` | 덱 의존성·글꼴 | 발표자료(`/techdoc-deck`)를 만들 때만 |
| `fitz` 없음 | PyMuPDF 미설치 | 참고자료 PDF 읽기·배포본 워터마크 |

---

## 방법 2: GitHub 마켓플레이스

```
/plugin marketplace add github.com/ystar001/techdoc-plugin
/plugin install techdoc-plugin@techdoc-marketplace
/reload-plugins
```

설치된 폴더(`~/.claude/plugins/installed_plugins.json`의 `installPath`)에서 3단계(Python 의존성)와 5단계(진단)를 한다.

---

## 방법 3: 개발자 모드 (세션 한정)

```bash
git clone https://github.com/ystar001/techdoc-plugin.git
cd techdoc-plugin && pip install -e ".[pdf,docx,deck]"
claude --plugin-dir .
```

세션이 끝나면 언로드된다.

---

## 설치 후 확인

### 1. 명령 25종

`/help` 목록에 `/techdoc`·`/techdoc-new`·`/techdoc-plan`·`/techdoc-deck`·`/techdoc-qc` 등 **25개**가 보이면 된다.
`/techdoc-plan-approve`·`/techdoc-deck-approve`는 **사용자만 입력하는 승인 명령**이다(`disable-model-invocation`) — Claude·autopilot·서브에이전트는 이 둘을 부르지 않는다.

### 2. 3분 점검

```
/techdoc-demo
```

동봉된 승인 기획서 fixture로 미니 보고서(HTML·MD)를 `<프로젝트>/demo_output/`에 렌더한다. 이 폴더는 시험용이다 — 실제 문서는 새 폴더에서 `/techdoc-plan "제목"`으로 시작한다.

---

## 산출물이 생기는 곳

- 출력 폴더 기본값은 **지금 연 프로젝트 폴더의 `output/`**(`$CLAUDE_PROJECT_DIR/output`)이다. `-o`·`--doc`에 상대 경로를 주면 프로젝트 폴더 기준으로 풀린다.
- 플러그인 폴더에는 아무것도 쓰지 않는다. 플러그인 폴더는 `/techdoc-update`가 통째로 바꾸므로 그 안에 둔 파일은 사라질 수 있다.
- v1.11 이하 판으로 만든 산출물이 플러그인 폴더 안 `output/`에 있으면 프로젝트 폴더로 옮긴 뒤 쓴다.

---

## 업데이트

```
/techdoc-update --check     # 새 판이 있는지만
/techdoc-update             # [y/N] 확인 뒤 설치 (SHA-256 확인)
/reload-plugins
```

- 새 판은 `installed_plugins.json`의 `installPath`가 가리키는 폴더에 설치된다.
- 1.12.0에서 올릴 때는 설치된 옛 갱신기가 돌기 때문에 마켓 위치 기록이 그 갱신에서는 고쳐지지 않는다. 갱신 뒤 `/techdoc-doctor`가 `marketplace location`을 경고하면 `/techdoc-update --force`를 한 번 더 친다.
- 새 판에서 의존성이 바뀌었으면 새 폴더에서 `pip install -e ".[pdf,docx,deck]"` 뒤 `/techdoc-doctor`.
- 수동으로 바꿀 때: `/plugin uninstall techdoc-plugin` → 폴더 삭제 → 방법 1을 처음부터.

---

## 제거

```
/plugin uninstall techdoc-plugin
/plugin marketplace remove techdoc-marketplace
pip uninstall techdoc-plugin
```

그 뒤 플러그인 폴더(`~/.claude/plugins/techdoc-plugin`)를 지운다. 프로젝트 폴더의 `output/`은 남는다.

---

## 문제 해결

| 증상 | 원인 | 조치 |
|---|---|---|
| `/plugin` 명령 인식 안 됨 | Claude Code 구버전 | `claude --version` 확인 후 최신으로 |
| 슬래시 명령이 안 보임 | 등록 누락 | `/reload-plugins` |
| `No module named scripts.…` | 플러그인 폴더 밖에서 `python -m scripts.*`를 부름(v1.11 이하 명령 문서) | `/techdoc-update`로 v1.12 이상. 터미널에서는 플러그인 폴더로 `cd`한 뒤 실행 |
| `UnicodeEncodeError: 'cp949'` | Windows 한국어 콘솔(v1.11 이하) | v1.12 이상으로 갱신. 옛 판에서는 `PYTHONIOENCODING=utf-8` |
| `techdoc_core [FAIL]` (doctor) | Python 의존성 누락 | 플러그인 폴더에서 `pip install -e .` |
| `No module named 'markdown'` | 기본 의존성 누락(v1.12부터 필요) | `pip install -e ".[pdf,docx,deck]"` |
| PDF가 종료 2로 끝남 | playwright 없음 · Chromium 131 미만 | `pip install -e ".[pdf]" && playwright install chromium` 뒤 `/techdoc-doctor` |
| 한글 폰트 경고 | matplotlib 한글 글꼴 없음 | Pretendard 또는 Noto Sans KR · NanumGothic 설치 |
| 산출물이 플러그인 폴더 안에 있음 | v1.11 이하 명령 문서의 상대 경로 | 프로젝트 폴더로 옮기고 v1.12 이상으로 갱신 |

---

## 더 보기

- 사용법(기획 → 승인 → 보고서 → 웹북·PDF·덱): [USAGE.md](USAGE.md)
- 전체 기능·구조: [README.md](README.md)
- 변경 이력: [CHANGELOG.md](CHANGELOG.md)
