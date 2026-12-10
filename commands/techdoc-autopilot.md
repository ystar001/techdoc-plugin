---
description: TechDoc 보고서를 자율 모드(walk-away)로 실행. /loop 기반 self-paced 에이전트. 매 wake-up이 한 단계(여덟 단계)를 내보내고 다음 wake-up에 산출물로 완료를 판정. 8 safety 트리거(기획서 낡음 plan_stale·같은 단계 3번 실패 stage_failures_exceeded 포함) + 이상 시 chat 알림. 승인된 기획서 없으면 시작 거부.
allowed-tools: Bash, Read, Write, Agent
argument-hint: "\"<title>\" [--toc FILE(기획 단계 재료일 뿐 — 장 구성은 승인된 기획서 6절)] [--domain tech|market|policy] [--style 서술형|개조식] [--depth quick|standard|deep] [--ref file:...|url:...|site:...] [--deep-dive-auto N] [--deep-dive <ids>] [--no-deep-dive] [--max-wall-clock 4h] [--max-warnings 10] [--notify anomalies_only|each-wake-up] [--push-notion <id>] [--export-wiki <vault>] [--resume-from-disk] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-autopilot — 자율 보고서 생성

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage autopilot
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 자율 모드 시작은 승인된 최신 기획서만 보고, 목차가 **아직 없으면** 막지 않는다 — 첫 단계 outline이 파생한다. 목차가 **있는데 기획서에서 만든 뒤 바뀌었으면** 낡음(`stale`)으로 거부하고 `다음:` 줄은 다시 파생(`plan_gate outline`)만 안내한다. 목차 자체를 바꾸려면 기획서를 개정한다.

`/techdoc`이 60~130분 동기 실행이라 사용자가 watching해야 하는 부담을 해소. autopilot은 매 wake-up마다 한 단계를 맡아 실제 슬래시 명령으로 내보내고 다음 wake-up을 스스로 스케줄. 사용자는 walk-away 가능.

> **v1.13.0까지 자율 모드는 단계 이름만 돌고 보고서를 만들지 않았다.** v1.14부터 단계마다 실제 명령을 내보내고, 완료는 세션의 「했다」가 아니라 디스크 산출물로만 정한다.

단계는 `outline → research → write → review → deepdive → edit → quality → render` 여덟이고 매 wake-up이 한 단계를 맡는다(`scripts/autopilot/done.py`의 `STAGE_ORDER`) — 실제로 실행할 슬래시 명령은 `autopilot_step`이 JSON `command`로 건넨다(`scripts/autopilot/commands.py`가 시작 인자를 반영해 만든다). **outline** chunk는 러너가 직접 `python -m scripts.plan_gate outline`으로 승인된 기획서 6절에서 목차를 파생하고 같은 wake-up에 다음 chunk로 넘어간다(`/techdoc-outline`을 부르지 않음). **deepdive(별첨)** chunk는 review와 render 사이에서 `--deep-dive-auto N`(또는 `--deep-dive <ids>`) 지정 시 `/techdoc-deepdive`로 자동 실행되며, 별첨 요청이 없으면 `skipped`되어 흐름이 그대로 render로 이어진다.

### 실행 규약 — 내보내고, 다음 wake-up이 산출물로 판정

1. `run`을 받은 세션은 `command`(여러 줄이면 줄마다 차례로)를 실제로 실행한다. 단계는 `in_progress`로 기록되고 시작 시각이 남는다. 기획 승인 명령은 내보내지도 실행하지도 않는다(승인은 사용자 전용).
2. 다음 wake-up은 진행 중 단계를 `done.stage_done`으로 판정한다. 완료면 `completed`·시도 수 0, 아니면 시도 수 +1로 같은 명령을 다시 내보낸다. 다시 내보낼 때는 명령 뒤에 `다시 내기: 이전 시도의 산출물이 있다: 지우지 말고, 빠진 것만 채운다(판정 까닭: …)` 한 줄이 붙는다(`commands.RETRY_LINE`) — 명령이 아니라 위 명령 모두를 실행할 때 지킬 지시다. step 출력의 `attempt`는 그 단계를 이번에 몇 번째 내보내는가(= 실패 수 + 1), `/techdoc-autopilot-status`의 `failures`는 판정해서 미완이었던 수다. 별첨 대상 하나가 끝나 남은 대상이 바뀌면 실패가 아니라 진척으로 보고 시도 수를 0으로 둔다.
3. **같은 단계를 3번 판정했는데 산출물이 완료 조건에 못 미치면 멈춘다** — `halt_reason: stage_failures_exceeded`(`MAX_STAGE_ATTEMPTS = 3`), 멈춘 단계와 까닭은 `halt_stage`·`halt_detail`에 남는다.
4. `halt_reason`이 남아 있으면 `autopilot_step`은 아무것도 내보내지 않고 그 사유만 되돌린다 — `/techdoc-autopilot-resume`이 지워야 다시 돈다. 상태 파일이 없으면 시작 전으로 보고 `state_corruption`으로 멈춘다(완료로 보지 않음).
5. 상태 파일은 schema `0.2.0`이다. 옛 상태(`0.1.0`)는 `autopilot_state.v0.1.bak.json`(그 이름이 이미 있으면 시각 붙인 이름)으로 백업한 뒤 디스크 산출물로 단계를 다시 판정한다. 깨진 상태 파일은 덮기 전에 `autopilot_state.corrupt.<시각>.json`으로 남긴다(config 복구용).
6. 끝나면(`done`) 기획서 3절에 덱(`web_deck`·`pptx`)이 있을 때 「덱은 사용자 단계로 남음: /techdoc-deck」, 웹북이 있을 때 「표지 설계(cover.json)는 사용자 단계」 줄을 완료 결과(`user_steps`)·완료 알림·`autopilot.log`·`/techdoc-autopilot-status`(`user step:`)에 싣는다. 단계는 더하지 않는다 — 덱 콘티 승인은 사용자 전용이다. 로그 시각은 UTC(`Z`)다.

| 단계 | 내보내는 것 | 완료 조건(산출물) |
|---|---|---|
| `outline` | 러너가 직접 `plan_gate outline` | `draft_outline.json` (덱 단독 기획서면 건너뜀) |
| `research` | `/techdoc-research` | `reference_list.json`의 REF마다 KeyRef(frontmatter `id`로 찾음 — 정본 이름 `KeyRef/<번호>_<출처 줄임>.md`, 옛 `REF-001.md`도 받음) |
| `write` | `/techdoc-write` | 목차의 장마다 카드 파일, 작성 중으로 남은 카드 0 |
| `review` | `/techdoc-review --domain <도메인>` | 도메인 검토 JSON 꼴 검사 통과 (`--domain` 없으면 건너뜀) |
| `deepdive` | `/techdoc-deepdive <카드>` (대상마다) | 대상마다 별첨 카드 + `reference_list.json`이 KeyRef와 맞음(research와 같은 대조 — 별첨 카드는 다 있는데 참고문헌만 뒤처지면 러너가 `build_reflist`를 직접 돌려 같은 wake-up에 다시 판정, 버려진 KeyRef가 있으면 `reflist_skipped`로 멈춤) (요청 없으면 건너뜀) |
| `edit` | `/techdoc-review --domain prose` (편집 검토) | 편집 검토 상태 `done` |
| `quality` | 러너가 `check_quality` 트리거(`quality_fail`·`quality_warn_exceeded`)로 거른 뒤 `/techdoc-qc <설정 루트>`(`techdoc.project.yaml`이 있는 출력 폴더, 없으면 부모 — 기획 게이트와 같음) | 그 설정의 `qc_report.json` 위치에 보고가 있고 막음 0, quality 단계 시작과 마지막 카드 변경보다 새로움 — 막음이 남으면 게이트·건수·카드 위치·`/techdoc-rewrite <카드> --instruction "…"` 꼴·교정기 dry-run 줄(적용은 사용자 몫)을 다시 내기 줄과 `halt_detail`에 싣고, 3번이면 멈춤. 부모 설정의 `paths.cards`가 다른 출력 폴더를 가리키면 그 보고로 완료를 정하지 않는다(「qc가 다른 출력 폴더를 봄」) |
| `render` | `/techdoc-render --title <기획서 제목>` (기획서 제목이 없으면 상태 제목, + `--push-notion`·`--export-wiki` 지정 시 내보내기 명령) | 기획서 3절 형식마다 이번 단계 시작 뒤에 만든 결과 파일 |

## 사용법

```bash
/techdoc-autopilot "AI 반도체 기술보고서" \
  --toc ./toc.txt \
  --domain tech \
  --deep-dive-auto 5 \
  --push-notion 2f1a9b8c4d5e6f7a8b9c0d1e2f3a4b5c
```

## 흐름

1. **Setup** — `python -m scripts.autopilot "<title>" --doc $OUTPUT_DIR ...` 호출.
   - `autopilot_state.json` 초기화 (stage tracker + config)
   - `autopilot.lock` 생성 (동시 실행 방지)
   - 시작 인자(`--domain`·`--style`·`--depth`·`--ref`·`--no-deep-dive` 등)를 `autopilot_state.json`의 config에 저장
   - `/loop` prompt를 stdout에 출력 (정본은 `scripts/autopilot/commands.py`의 `LOOP_PROMPT` — 다음 단계가 그대로 사용)

2. **`/loop` 진입** — 위 prompt를 superpowers loop 스킬 dynamic mode에 전달.
   - 매 wake-up마다 `python -m scripts.autopilot_step --doc $OUTPUT_DIR` 실행
   - JSON `status`가 `run`이면 `command`의 슬래시 명령을 실제로 실행(기획 승인 명령은 실행하지 않음), `continue`면 `next_wake_up_seconds`로 ScheduleWakeup, `done`·`halt`면 종료

> **원칙 주입(F103·요구 R1-1)** — autopilot은 서브에이전트를 직접 부르지 않고 매 wake-up마다 `/techdoc-research`·`/techdoc-write`·`/techdoc-review` 등을 부른다. 그 명령들의 「브리프 조립」 절(`python -m scripts.check_prompts --project <project_root> --print` 출력 + `prompts/briefs/<단계>.md` 틀)을 그대로 따르며, autopilot이 건너뛰지 않는다.

3. **모니터링** — 사용자는 walk-away. 필요 시:
   - `/techdoc-autopilot-status` — 진행률 확인
   - `tail -f $OUTPUT_DIR/autopilot.log` — 실시간 로그
   - `/techdoc-autopilot-stop` — graceful halt 요청

> **데이터 외부 반출 금지(P0)** — `--push-notion`은 사용자가 명시적으로 준 경우에만 쓴다. autopilot이 스스로 `--push-notion`을 추가하지 않는다. 규칙: `prompts/_shared/data_boundary.md`.

## 인자

| 인자 | 기본값 | 효과 |
|---|---|---|
| `"<title>"` | 필수 | 보고서 제목 |
| `--toc FILE` | (없음) | 장 구성을 정하지 않는다 — 장 구성의 정본은 승인된 기획서 6절이고, autopilot의 outline chunk는 `python -m scripts.plan_gate outline`으로 기획서에서 목차를 파생한다. TOC는 `/techdoc-plan --toc`에서 기획서 6절 초안 재료로 쓴다 |
| `--domain tech\|market\|policy` | (없음) | 도메인 |
| `--style 서술형\|개조식` | `서술형` | 문체 |
| `--deep-dive-auto N`·`--deep-dive <ids>`·`--no-deep-dive` | — | 별첨 제어 |
| `--depth quick\|standard\|deep` | `standard` | 조사 깊이 |
| `--ref file:...\|url:...\|site:...` | — | 사용자 참고자료 |
| `-o DIR` | `$CLAUDE_PROJECT_DIR/output` | 출력 디렉토리(상대 경로는 프로젝트 폴더 기준) |
| `--max-wall-clock 4h` | `4h` | 최대 실행 시간 (h/m/s 또는 숫자) |
| `--max-warnings 10` | `10` | quality WARN 임계 (초과 시 halt) |
| `--notify anomalies_only\|each-wake-up` | `anomalies_only` | 알림 모드 |
| `--push-notion <id>` | (없음) | render 단계에서 Notion publish |
| `--export-wiki <vault>` | (없음) | render 단계에서 wiki export |
| `--resume-from-disk` | `false` | 단계 여덟을 런타임과 같은 완료 판정(`done.stage_done` — 위 「완료 조건」 표)으로 디스크 산출물에서 다시 판정해 완료 stage를 자동 마킹(중반 재개). 건너뜀은 완료로 세지 않고, render는 시작 기록이 없어 다시 돈다. 출력 폴더에 상태 파일·KeyRef·카드가 이미 있으면 이 옵션 없이는 시작하지 않는다(아래 「시작 조건」) |

## 시작 조건 — 승인된 기획서 (결정 E24)

**기존 진행 흔적 보호** — 출력 폴더에 `autopilot_state.json`이나 산출물(`KeyRef/*.md`·`cards/*_card.json`)이 이미 있는데 `--resume-from-disk` 없이 시작하면 상태를 새로 쓰지 않고(잠금도 안 만듦) 종료 1로 거부한다 — 모든 단계를 pending으로 되돌려 산출물을 다시 만들게 하지 않으려는 것이다. 이어 하려면 같은 명령에 `--resume-from-disk`를 붙이고, 멈춘 자율 모드는 `/techdoc-autopilot-resume`, 새로 하려면 다른 출력 폴더를 쓴다. 승인된 기획서(와 파생 목차)만 있는 폴더는 그대로 시작한다.

autopilot은 인터뷰도 승인도 할 수 없다(사용자 답이 필요하다). 그래서 승인된 최신 기획서가 없으면 **시작하지 않는다** — `python -m scripts.autopilot`은 상태·잠금 파일을 만들지 않고 stderr에 `halt_reason: plan_not_approved`와 `다음:` 줄을 낸 뒤 종료 5, 매 wake-up의 `autopilot_step`·러너도 같은 검사로 `{"status": "halt", "reason": "plan_not_approved"}`를 낸다. 사용자에게 `/techdoc-plan "<제목>"`(기획) → 사용자가 `/techdoc-plan-approve`(승인)를 안내하고 멈춘다. autopilot 코드와 이 명령은 승인을 부르지 않는다(P0-14 — lint가 고정).

## 자동 정지 트리거 (8 + 러너 멈춤 1)

아래 앞 여덟 행이 `scripts/autopilot/triggers.py`의 트리거이고, 마지막 `reflist_skipped`는 트리거가 아니라 별첨 뒤 러너가 참고문헌을 다시 만들 때 거는 멈춤이다.

| 트리거 | 조건 |
|---|---|
| `quality_fail` | check_quality FAIL > 0 |
| `quality_warn_exceeded` | WARN > `--max-warnings` |
| `card_failures_exceeded` | `writer_state.json`의 실패 카드 수 > 5(고정값, 인자 없음) |
| `wall_clock_exceeded` | 시작 후 `--max-wall-clock` 초과 |
| `state_corruption` | `writer_state.json` 또는 `autopilot_state.json` parse 실패 |
| `manual_stop` | `$OUTPUT_DIR/autopilot.stop` 파일 생성 |
| `plan_stale` | 실행 중 기획서가 승인판과 달라짐(해시·판·`plan.json`·파생 목차) — 매 wake-up 앞에서 본다. 실행 중 낡음이면 상태에 `halt_reason`을 남기고 종료 5 |
| `stage_failures_exceeded` | 같은 단계를 내보냈는데 3번 판정까지 산출물이 완료 조건에 못 미침 (`MAX_STAGE_ATTEMPTS = 3`) |
| `reflist_skipped` | 별첨 뒤 러너가 다시 만든 참고문헌에서 KeyRef가 빠짐(`build_reflist` 종료 2와 같음) — KeyRef를 고치거나 `--allow-skip`으로 다시 만든 뒤 재개 |

halt 시 chat 알림 + state 보존. `/techdoc-autopilot-resume`으로 재개. `plan_stale`이면 재개 전에 `python -m scripts.plan_gate check --doc <출력 폴더> --stage autopilot`의 `다음:` 줄을 따른다 — 기획서가 승인 뒤 바뀌었으면 개정(`/techdoc-plan --revise`) → 사용자가 다시 승인, 파생 목차만 낡았으면 `plan_gate outline`으로 다시 파생. 재개도 게이트를 다시 본다. `stage_failures_exceeded`이면 `/techdoc-autopilot-status`의 `halt detail`로 까닭을 보고, 원인을 고친 뒤(또는 그대로) `/techdoc-autopilot-resume` — 멈춘 단계의 실패 수가 0이 되고 산출물로 다시 판정한다.

## 종료 코드

- `0`: 시작 성공(상태·잠금 파일을 만들고 `/loop` 지시문 출력). `autopilot_step`은 run·continue·done·halt 모두 종료 0이고 JSON `status`로 알린다(halt 사유는 `reason`).
- `1`: 시작 실패 (인자 오류·lock 충돌·NOTION_TOKEN 미설정·`--resume-from-disk` 없이 기존 진행 흔적 위에 시작 등).
- `5`: 기획 게이트 거부 — 승인된 최신 기획서 없음(`halt_reason: plan_not_approved`) 또는 낡음(`plan_stale`). 시작 전이면 아무 파일도 쓰지 않고, 실행 중이면 상태에 멈춤 사유를 기록한다(`autopilot_step`).
