---
name: message-deck
description: 문서(MD 원고·보고서·계획서)를 「한 장 한 메시지」 발표자료 PPTX로 만든다. 원고 진단 → 기획 틀 → 콘티 → 시안 → 설계 YAML → 생성기 빌드 → 수치 대조·넘침 렌더 검사까지. "발표자료 만들어", "덱 만들어", "PPT로 정리", "슬라이드로 만들어", "검토 덱", "보고 덱" 같은 요청에 쓴다. 기본 디자인은 웹북 스타일(종이색 바탕·가로 규선 표·녹색 강조 — 이 컴퓨터의 기본 테마). 생성기는 TechDoc 플러그인(`/techdoc-deck`) 한 벌이고, 이 스킬은 그것을 부르는 껍데기다.
---
<!-- techdoc:message-deck-shell — install_deck_shell이 쓴 껍데기 틀. 이 컴퓨터만의 관례·테마·참고 구현은 SKILL.local.md -->

# message-deck — 한 장 한 메시지 발표자료 (TechDoc 플러그인 껍데기)

원고를 슬라이드에 흘려 붓지 않는다. **슬라이드마다 결론형 헤드라인 1개**를 정하고, 표·그림은 메시지에 맞게 가공해 차트·카드·매트릭스·도식으로 바꾼 뒤, 설계 파일(YAML)을 생성기로 빌드한다. 수치는 원고 그대로 옮기고 기계로 대조한다.

**먼저 `SKILL.local.md`를 읽는다** — 이 컴퓨터만의 관례(그림 중심 덱 등)·테마 설명·참고 구현이 있다(설치 때 원래 SKILL.md에서 옮겨 온 절). 거기 적힌 관례가 이 틀과 다르면 거기를 따른다. 단 그 파일의 「참고 — 틀로 대체된 원래 절」은 예전 지침을 잃지 않으려고 남긴 비교용이다 — 따르지 않고, 거기서 살릴 사적 지침은 관례 절로 옮겨 적는다.

## 구성

```
message-deck/
├── SKILL.md            # 이 틀(TechDoc 플러그인 shell/message-deck에서 설치)
├── SKILL.local.md      # 이 컴퓨터만의 관례·테마·참고 구현(설치가 건드리지 않음)
├── local.yaml          # default_theme — deck.yaml에 theme이 없을 때 쓸 테마(원래 생성기의 기본값)
├── scripts/            # 얇은 래퍼 — 생성기 코드 없음. 원래 인자 그대로 플러그인을 부른다
│   ├── build_deck.py   # 설계 YAML → PPTX              (플러그인 scripts.deck_build)
│   ├── numcheck.py     # 슬라이드 숫자 ↔ 원고 대조        (techdoc_core.deck.checks — qc V96과 같은 대조)
│   ├── render_check.py # PowerPoint 렌더 넘침·PNG       (scripts.deck_render_check)
│   ├── contact_sheet.py# PNG 모아 보기                   (deck_render_check.contact_sheet)
│   ├── svg2shapes.py   # 평면 SVG → shapes.json         (techdoc_core.deck.shapes)
│   ├── setup_check.py  # 패키지·글꼴·PowerPoint 확인
│   └── _techdoc.py     # 플러그인 찾기(아래)
├── themes/             # 이 컴퓨터의 테마 — deck.yaml theme: <이름> 이면 themes/<이름>.yaml
└── templates/          # 설계 YAML 규칙(spec_schema.md)·본보기·설정 예시
```

`S=~/.claude/skills/message-deck/scripts` 로 둔다.

### 플러그인 찾기 (`_techdoc.py`)

- 환경 변수 `TECHDOC_PLUGIN_DIR`(플러그인 폴더 — 개발 작업 트리·호환 회귀용)를 주면 그것만 본다.
- 없으면 Claude Code 설치 목록(`installed_plugins.json`, 환경 변수 `TECHDOC_INSTALLED_PLUGINS`로 바꿀 수 있음)의 `techdoc-plugin` 항목 `installPath`.

덱 도구가 있는 플러그인(v1.12 이상)을 못 찾으면 **한 줄 안내 + 종료 2** — 옛 생성기로 돌지 않는다. 플러그인을 설치하거나 `/techdoc-update`로 갱신한다.

## 작업 순서

처음 쓰는 컴퓨터면 `python $S/setup_check.py`로 python-pptx·PyYAML·Pillow, 테마 글꼴, PowerPoint를 확인한다(`/techdoc-doctor`의 덱 항목도 같은 것을 본다).

1. **기획서(진단 포함)** — `/techdoc-plan --kind deck "<제목>"`: 원고의 분량(장·절·항 수, 표·그림 수)을 진단하고 독자·목적·시간·쓰임새(검토용 handout / 보고용 briefing / 장별 파일)·덱 흐름을 기획서 덱 절에 쓴다. 목적이 불분명하면 사용자에게 묻는다. 예전의 「기획 틀(`_framework.md`) 복사」는 이 기획서로 흡수됐다.
2. **기획 승인** — 사용자가 기획서를 읽고 `/techdoc-plan-approve`를 직접 입력한다. **승인 전에는 콘티로 가지 않는다**(기획 게이트, 끄는 플래그 없음).
3. **콘티** — `/techdoc-deck --doc <출력 폴더> --step storyboard`: 장별 `storyboard_<장>.md`(장마다 메시지·유형·헤드라인·시각·근거). 원 표·그림은 모두 「본편 가공 / 부록 원표 / 원고 참조」로 배정한다. 사용자가 콘티를 읽고 `/techdoc-deck-approve <토큰>`을 직접 입력해야 다음으로 간다. 도판(SVG)은 병렬로 맡기지 않는다.
4. **설정** — 덱 폴더의 `deck.yaml`(예시 `templates/deck.example.yaml`): 제목·버전·기관·테마·표지·조립 순서(`specs`)·원고 경로(`sources`). `theme:`은 플러그인 테마(`light`·`green`·`premium`·`slate`), 이 스킬 `themes/`의 이름, 또는 테마 YAML 경로.
5. **시안** — 유형별 5~10장을 먼저 설계·빌드해 사용자에게 보여주고 디자인·밀도를 확정한다(`/techdoc-deck`의 ③ 시안, `--draft`). 본보기 `bundles/core/deck/samples.yaml`(플러그인 — 유형 14종 한 장씩)이 기준 품질이다(이 스킬 `templates/samples.yaml`이 있으면 그것도).
6. **설계 YAML** — 콘티를 `spec_<장>.yaml`로 옮긴다(`/techdoc-deck --step spec`). 설계 규칙 `prompts/deck_spec.md`(플러그인 — 이 스킬 `templates/spec_schema.md`가 있으면 그것도)의 용량 상한(헤드라인 40자·글머리 5개·표 8행×5열 등)을 지킨다. 장마다 에이전트 1개로 병렬 작성 가능 — 에이전트 프롬프트에 설계 규칙과 본보기(samples.yaml)를 읽으라고 적고, 장별로 빌드·numcheck까지 하게 한다. **PowerPoint 렌더는 병렬로 돌리지 말고** 조정자가 한 번에 하나씩 돌린다.
7. **빌드·검사** — TechDoc 출력 폴더의 덱이면 `/techdoc-deck --doc <출력 폴더> --step build`·`--step check`(qc V96 수치·V97 넘침·V98 디자인). 외부 `deck.yaml`을 그대로 빌드할 때는 래퍼(원래 인자 그대로):
   ```
   python $S/build_deck.py --config deck.yaml spec_제N장.yaml --out out/제N장.pptx   # 경고(!) 0
   python $S/numcheck.py  --config deck.yaml spec_제N장.yaml N                         # 원고에 없는 숫자 0
   python $S/render_check.py out/제N장.pptx --png                                       # 넘침 0
   python $S/contact_sheet.py out/제N장_png 12                                          # 모아 보기
   python $S/build_deck.py --config deck.yaml                                           # specs 전체 → deck.yaml의 out
   ```
   numcheck에 남는 숫자는 계산값·오기·연도축 라벨 중 무엇인지 확인해 고치거나 사유를 보고한다. 래퍼 numcheck는 플러그인 대조(qc V96과 같이 **값으로** 맞춤 — 「12」가 「123」 속에 있어도 통과시키지 않음, 만·억 단위 풀기)라 예전 numcheck와 결과가 다를 수 있다.
   deck.yaml `slide_types:`(프로젝트의 사용자 장 유형 모듈)는 예전처럼 그 모듈의 `register(B)`를 불러 쓴다 — 설정이 적은 파이썬 코드를 그대로 실행하므로 믿는 모듈만 적는다. 웹 덱에서는 그 장이 「PPTX 전용 장」 표지로 나온다. TechDoc 덱(`--doc`)에서는 쓰지 않는다.
8. **눈으로 확인** — 접촉 시트와 PNG 몇 장을 Read로 열어 겹침·빈 공간·어색한 배치를 본다(`/techdoc-deck --step review`의 디자인 검토). 고친 뒤 7을 반복한다.
9. **보고** — 파일 경로, 장별 슬라이드 수, 검사 결과(경고·미대조 숫자·넘침), 작성 중 발견한 원고의 문제(고치지 않고 목록만).

래퍼 `build_deck.py`는 외부 `deck.yaml`을 PPTX로 그대로 변환하는 도구라 기획·콘티 게이트 밖이다(이 스킬로 만든 덱 폴더의 `storyboard_*.md`는 예전처럼 메모로 둔다). TechDoc 덱 폴더(`<출력>/render/deck`, 또는 `deck_outline.json`·`storyboard_approval.json`이 있는 폴더)는 래퍼로 불러도 기획·콘티 승인 관문을 거친다 — 그 덱은 `/techdoc-deck`으로 만든다.

## 원칙

- **한 장 한 메시지**: 헤드라인은 결론형 한 문장(36자 안팎, 최대 40자). 「1.3 경영 규모」가 아니라 「경지는 줄고 필지는 더 쪼개졌다」.
- **원고 그대로**: 수치·단위·명칭은 옮기기만 한다. 새 숫자를 계산해 만들지 않고, 원고에 없는 주장·평가어를 더하지 않는다.
- **넘치면 나눈다**: 용량 상한을 넘으면 글씨를 줄이지 말고 다른 헤드라인을 가진 2장으로 나눈다. 「(이어서)」 슬라이드 금지.
- **출처**: 모든 본문 슬라이드 아래에 원고 위치를 적는다.
- 확정되지 않은 수치는 `badge:`로 표시한다(예: `badge: 비용 보류`).
- 발표자 노트는 spec 장의 `notes:`, 숨김 장은 `hidden: true`. numcheck는 노트를 대조하지 않고 `numcheck_skip_types`의 장을 건너뛴다.
- 프로젝트의 문체·기밀 규칙(CLAUDE.md)이 우선한다. 원고가 기밀이면 외부 서비스(claude.ai 아티팩트 등)에 올리지 않는다.

## 설치·되돌리기

이 틀은 TechDoc 플러그인 `shell/message-deck/`에서 설치한다(플러그인 폴더에서):

```
python -m scripts.install_deck_shell --skill-dir ~/.claude/skills/message-deck            # dry-run — 바꿀 파일·백업 이름
python -m scripts.install_deck_shell --skill-dir ~/.claude/skills/message-deck --apply    # <파일>.bak_<YYYY-MM-DD> 백업 뒤 교체
python -m scripts.install_deck_shell --skill-dir ~/.claude/skills/message-deck --restore <YYYY-MM-DD> --apply   # 원래대로
```

**적용 조건**: 이 컴퓨터의 실제 덱으로 호환 회귀(원래 생성기 ↔ 껍데기 지문 비교)가 **전부 같음**인 것을 확인한 뒤 `--apply`한다. 설치 뒤 고친 껍데기 파일이 있으면 되돌리기는 `--overwrite-modified` 없이 거부하고, 날짜 기록이 여럿이면 늦은 날짜부터 되돌린다.
