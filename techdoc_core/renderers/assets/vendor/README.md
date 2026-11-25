# 동봉 라이브러리 (vendor)

웹북(`/techdoc-render --webbook`)이 CDN 없이 열리도록(오프라인 열람·인쇄·같은 입력 → 같은 출력)
판을 고정해 플러그인 안에 둔다 (v1.12-b6, 결정 D-3). 웹북은 이 파일을 `assets/vendor/`로 복사하고,
도표가 있는 쪽만 mermaid를, 수식이 있는 쪽만 MathJax를 싣는다. 파일 내용은 고치지 않는다.

| 폴더 | 라이브러리 | 판 | 파일 | 크기 | 라이선스 | 받은 곳 |
|---|---|---|---|---|---|---|
| `mermaid/` | mermaid | 11.4.1 | `mermaid.min.js` | 2,571,900 B | MIT (`mermaid/LICENSE`) | https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js |
| `mathjax/` | MathJax | 3.2.2 | `es5/tex-svg.js` | 2,108,580 B | Apache-2.0 (`mathjax/LICENSE`) | https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-svg.js |

sha256

- `mermaid/mermaid.min.js` — `a43bc1afd446f9c4cc66ac5dd45d02e8d65e26fc5344ec0ef787f88d6ddb6f9e`
- `mathjax/tex-svg.js` — `d4295dc33744836935c1399feece5159577b34c5c8ffb9f1c6324cd82e03a882`

## MathJax 구성 선택

`tex-mml-chtml`(CHTML 출력)은 글꼴 파일(woff) 수십 개를 따로 불러와야 해서 `file://`·오프라인에서
깨지기 쉽다. `tex-svg.js`는 글꼴을 SVG 경로로 품은 한 파일이라 그대로 복사만 하면 되고, 인쇄에서도
글자가 벡터로 남는다. 입력 표기는 같다(`$…$` 인라인, `$$…$$` 디스플레이).

## 갱신

판을 올릴 때는 같은 URL 꼴에서 새 판을 받아 바꾸고, 이 표의 판·크기·sha256과 README §24 크기 메모를
같이 고친다. 줄끝이 바뀌지 않게 `techdoc-plugin/.gitattributes`에서 이 폴더는 `-text`다.
