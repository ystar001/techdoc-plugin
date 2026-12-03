---
description: TechDoc 플러그인 환경 진단 (Python·의존성·디자인 템플릿·한글 폰트·Playwright)
allowed-tools: Bash
argument-hint: "[--output DIR]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-doctor — 환경 진단

플러그인이 정상 동작할 수 있는지 22개 항목을 검사합니다. 설치 직후 첫 실행을 **강력 권장**합니다.

## 실행

`scripts/doctor.py`를 실행해 환경 상태를 보고하세요:

```bash
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"   # cd 전에 잡는다(비어 있을 수 있다 — 실측)
cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.doctor --output "$PROJECT_DIR/output" $ARGUMENTS
```

`scripts`는 `pip install`로 깔리지 않는다 — 반드시 플러그인 폴더(`${CLAUDE_PLUGIN_ROOT}`, 설치 경로는 `installed_plugins.json`의 `installPath`)에서 돈다. 출력 폴더 점검은 사용자 프로젝트의 `output/`(플러그인 폴더 안에 만들지 않는다). 사용자가 `--output`을 주면 그 값을 `$CLAUDE_PROJECT_DIR` 기준 절대 경로로 바꿔 넘긴다.

## 해석 가이드

결과 테이블 중:
- **[OK]**: 정상
- **[WARN]**: 선택 기능 일부 제한 (예: playwright 없으면 PDF 비활성)
- **[FAIL]**: 필수 항목 누락 — 수정 제안 참조

## 주요 점검 항목

1. Python 버전 ≥3.10
2. 필수 의존성 (pydantic, rapidfuzz, matplotlib, pyyaml, jinja2, rich, httpx, markdown)
3. techdoc_core 모듈 import
4. 디자인 템플릿 5종 (tech_report, business_plan, policy_report, research_report, education_material)
5. _shared CSS 2개 (cards.css, appendix.css)
6. 한글 폰트 (Malgun Gothic / Pretendard / NanumGothic)
   - 본문·그림 글꼴(토큰 `font.body` 첫 글꼴) — 동봉 글꼴(`vendor/pretendard`, OFL) → 시스템·사용자별 설치 글꼴 차례로 본다. 동봉 파일이 있으면 [OK] 「동봉 글꼴 사용」, 둘 다 없으면 실제로 쓰일 대체 글꼴 이름과 함께 [WARN] (v1.12-d3 F91, 검증 V-20·V-90)
   - 상세 칸은 자르지 않고 다음 줄로 이어 찍는다(검증 V-20)
7. Playwright chromium (선택, PDF 생성용 — 책 조판 PDF는 Chromium 131+, 못 미치면 [WARN])
   - pypdf(+cryptography)와 `TECHDOC_PDF_OWNER_PW` **설정 여부만**(값·길이 출력 없음 — 배포본 PDF 때만 필요, v1.12-d5)
   - 동봉 mermaid·MathJax 무결성(`MANIFEST.sha256` 대조, [WARN])
8. python-docx (선택, DOCX 생성용)
9. 발표자료(덱, 선택 — v1.12-h5): python-pptx·Pillow·덱 글꼴(토큰 `deck.font.body`). 없으면 [WARN] + `pip install techdoc-plugin[deck]`·글꼴 설치 안내. PowerPoint는 선택 — 없으면 `/techdoc-deck` ⑥ 렌더 실측(`deck_render_check`)만 건너뜀
10. 마켓 위치 — techdoc 마켓 기록(`known_marketplaces.json`)의 `installLocation`이 사라진 폴더면 [WARN] + `/techdoc-update --force` 또는 `/plugin`으로 마켓 다시 추가 (검증 V-89)
11. 출력 디렉토리

## 문제 해결

- **FAIL**: 수정 제안 섹션의 명령 실행 후 재진단
- **Playwright chromium 없음**: `playwright install chromium` 실행
- **한글 폰트 없음**: 운영체제별 Pretendard 또는 NanumGothic 설치 (책 PDF·웹북 본문은 동봉 Pretendard로 찍힌다 — matplotlib 그림용)

환경 진단 결과를 사용자에게 표 형태로 보고하고, FAIL 항목이 있으면 구체 수정 방법을 안내하세요.
