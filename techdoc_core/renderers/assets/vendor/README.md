# 동봉 라이브러리 (vendor)

웹북(`/techdoc-render --webbook`)이 CDN 없이 열리도록(오프라인 열람·인쇄·같은 입력 → 같은 출력)
판을 고정해 플러그인 안에 둔다 (v1.12-b6, 결정 D-3). 웹북은 이 파일을 `assets/vendor/`로 복사하고,
도표가 있는 쪽만 mermaid를, 수식이 있는 쪽만 MathJax를 싣는다. 파일 내용은 고치지 않는다.

| 폴더 | 라이브러리 | 판 | 파일 | 크기 | 라이선스 | 받은 곳 |
|---|---|---|---|---|---|---|
| `mermaid/` | mermaid | 11.4.1 | `mermaid.min.js` | 2,571,900 B | MIT (`mermaid/LICENSE`) | https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js |
| `mathjax/` | MathJax | 3.2.2 | `es5/tex-svg-full.js` | 2,275,113 B | Apache-2.0 (`mathjax/LICENSE`) | https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-svg-full.js |
| `pretendard/` | Pretendard (본문 글꼴) | 1.3.9 | `Pretendard-{Regular,SemiBold,Bold,ExtraBold}.woff2` | 765,892 · 785,856 · 791,156 · 793,540 B | SIL OFL 1.1, 예약 글꼴 이름 Pretendard (`pretendard/LICENSE` — 공식 원문) | https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/woff2/ (npm `pretendard@1.3.9`, `LICENSE`는 같은 패키지) |

## 본문 글꼴 `pretendard/` (v1.12.1, 검증 V-90)

- 책 PDF 본문이 글꼴이 없는 PC에서도 내장 글꼴(Type3 아님)로 찍히게 둔다. 인쇄 CSS는 `url()`만(시스템 가변 글꼴을
  먼저 집지 않게), 웹북 CSS는 `local()` 뒤 `url()` — `techdoc_core/design/fonts.py`.
- **정적 굵기 파일만**(가변 글꼴 아님). 굵기는 인쇄·웹 CSS가 실제로 쓰는 `font-weight`를 세어 400·600·700·800으로
  정했다(500·650·750·850·900은 CSS 굵기 맞춤 규칙이 가까운 면을 고른다 — 흉내 굵기 없음).
- 공식 배포본 바이트 그대로(무수정). `static/woff2`(전체 글자)만 쓰고 `woff2-subset`·`woff2-dynamic-subset`은
  쓰지 않는다(본문 한글·`㎡` 같은 글자가 빠진다). 예약 글꼴 이름 때문에 변환(TTF → WOFF2)·부분집합본을 이
  이름으로 넣지 않는다 — 판을 올릴 때도 공식 정적 WOFF2를 같은 파일 이름으로 바꾸고 이 표·`MANIFEST.sha256`을 고친다.
- 웹북은 이 폴더를 출력 `assets/vendor/pretendard/`로 늘 복사한다(토큰 `font.body` 첫 글꼴이 Pretendard일 때).

## 무결성 목록 `MANIFEST.sha256`

동봉 파일마다 `sha256  상대경로`. 공개 경계 검사(`scripts.check_public_boundary`)는 목록의 경로·해시가
**둘 다 맞는** 파일만 건너뛰고(받은 바이트 그대로라 고칠 수 없는 압축 코드), 목록 밖 파일·해시가 다른 파일은
검사하면서 따로 알린다. 발행 앞단 점검(`build_release` preflight)도 같은 목록으로 대조한다.
이 README와 `MANIFEST.sha256`은 우리가 쓴 글이라 늘 검사한다.

## MathJax 구성 선택 — `tex-svg-full.js`

- `tex-mml-chtml`(CHTML 출력)은 글꼴 파일(woff) 수십 개를 따로 불러와야 해서 `file://`·오프라인에서 깨지기 쉽다.
  SVG 출력은 글꼴을 경로로 품고 인쇄에서도 벡터로 남는다.
- 처음 고른 `tex-svg.js`는 `boldsymbol`·`cancel`·`color`·`mhchem`·`mathtools`·`physics` 같은 TeX 확장을
  **autoload로 따로 부르는** 구성이라, 그 파일이 없으면 오프라인에서 `\boldsymbol` 등이 오류로 그려진다(b6 리뷰 1차).
  `tex-svg-full.js`(3.2.0부터 있는 full 컴포넌트)는 모든 TeX 확장을 한 파일에 품는다 — 확장 파일을 따로 두지 않아도 된다.
- 이 파일 안에는 접근성 탐색기·음성(SRE)을 켤 때 부르는 jsdelivr 주소가 들어 있다. 웹북은
  `options.enableMenu: false`·`menuOptions.settings.{explorer, assistiveMml}: false`로 그 경로를 켜지 않는다
  (렌더 시험에서 `file:` 밖 요청 0).
- 입력 표기는 같다(`$…$` 인라인, `$$…$$` 디스플레이).

## 갱신

판을 올릴 때는 같은 URL 꼴에서 새 판을 받아 바꾸고, 이 표·`MANIFEST.sha256`·README §24 크기 메모를 같이
고친다. 줄끝이 바뀌지 않게 `techdoc-plugin/.gitattributes`에서 이 폴더는 `-text`다.
