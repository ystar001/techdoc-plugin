# Changelog

All notable changes to TechDoc Plugin.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.14.0] - 2026-12-10

이 판 한 줄 요약 — 편집 검토가 기본 단계가 되고(사실·수치·근거는 그대로 두고 독자 눈의 다섯 결함을 찾아 고침, qc `PLG-edit`), 자율 모드가 실제로 보고서를 만든다. 게이트 112 → 113종 · 명령 25종 그대로. 측정 결과는 `docs/superpowers/verification/REPORT-v1.14.md`.

### Fixed (v1.14 — 자율 모드)

- **v1.13.0까지 자율 모드(`/techdoc-autopilot`)는 단계 이름만 돌고 보고서를 만들지 않았다 — 이제 단계마다 실제 명령을 내보내고 산출물로 완료를 판정한다** — 이전에는 wake-up이 단계를 「완료」로 표시할 뿐 조사·작성·검토·렌더 명령을 내보내지 않아, 끝까지 돌아도 카드·보고서 파일이 생기지 않았다. 고친 것:
  - ① 단계 여덟 `outline → research → write → review → deepdive → edit → quality → render`(새 `scripts/autopilot/done.py` `STAGE_ORDER`)와 단계별 산출물 완료 조건(`stage_done`) — 완료는 세션의 「했다」가 아니라 디스크 산출물로만 정한다
  - ② 새 `scripts/autopilot/commands.py` — 시작 인자(`--toc`·`--domain`·`--style`·`--depth`·`--ref`·`--no-deep-dive` 등)를 상태 config에 저장하고 단계마다 실행할 슬래시 명령(`stage_command`)을 만들며, 반복 지시문(`LOOP_PROMPT`)은 한 곳
  - ③ 러너가 「내보내고, 다음 wake-up에 산출물로 판정」 — JSON `status: run`(`command`·`attempt`), 같은 단계를 3번 판정했는데 산출물이 안 나오면 **8번째 트리거 `stage_failures_exceeded`**로 멈춤(`MAX_STAGE_ATTEMPTS = 3`)
  - ④ `halt_reason`이 남아 있으면 아무것도 내보내지 않음, 상태 파일이 없으면 `state_corruption`(완료로 보지 않음), 실행 중 기획서 낡음은 상태에 기록하고 종료 5
  - ⑤ `autopilot_state.json` schema 0.1.0 → 0.2.0 — 옛 상태는 `autopilot_state.v0.1.bak.json`으로 백업한 뒤 디스크 산출물로 다시 판정
  - ⑥ 새 `scripts/autopilot/control.py resume` — halt_reason·정지 깃발·잠금을 지우고 멈춘 단계의 실패 수를 0으로 돌려 산출물로 다시 판정, `status`가 단계별 실패 수·멈춤 까닭을 보임
  - ⑦ 실측에서 드러난 판정 결함 고침 — 조사 완료 판정이 KeyRef를 파일 이름(`REF-001.md`)이 아니라 frontmatter `id`로 찾는다(정본 이름 `<번호>_<출처 줄임>.md`, 옛 이름도 받음; 찾기 정본 `keyref_normalize.iter_keyrefs`를 qc 근거 대조·검토 사실 검사와 함께 씀) · 자율 모드 시작은 승인된 최신 기획서만 보고 아직 파생하지 않은 목차는 첫 단계 outline에 맡긴다(파생 목차가 낡았으면 「다음:」은 다시 파생만 안내) · 같은 단계를 다시 낼 때 「다시 내기: … 지우지 말고, 빠진 것만 채운다(판정 까닭: …)」 한 줄, `/techdoc-research` 다시 실행 규약 · status에 `attempt`·`failures`의 뜻 · 조사 지시문 틀 산출 이름을 `research_round_<그룹>.json`으로
  - ⑧ 두 번째 실측 고침 — quality 단계 완료를 qc 엔진 결과로(`/techdoc-qc`를 내보내고 `qc_report.json` 막음 0·마지막 카드 변경보다 새로움, 막음이 남으면 게이트·건수를 다시 내기 까닭으로) · render 명령에 `--title`(승인된 기획서 제목, 없으면 상태 제목) · 별첨 뒤 `build_reflist` 절차와 deepdive 완료에 참고문헌↔KeyRef 대조 · 검토 지시문 틀 산출 이름 `domain_review_<도메인>.json` · 기획서 3절에 덱·웹북이 있으면 완료 때 「사용자 단계로 남음」(덱 `/techdoc-deck`·표지 설계) · `autopilot.log` 시각에 UTC `Z`
  - ⑨ 두 번째 실측 고침의 리뷰 — quality 명령과 판정이 프로젝트 설정 루트를 따름(`gate.config_root` — 출력 폴더, 설정이 부모에 있으면 부모; `qc_report.json`은 `load_config(설정 루트).paths.cards`의 부모에서 읽고 quality 단계 시작 전 보고는 미완) · 별첨 뒤 참고문헌이 KeyRef와 어긋나면 러너가 `build_reflist`를 직접 돌림(LLM 0회 — 기존 문서 유형·`--allow-skip` 기록 이어받음, 버려진 KeyRef가 있으면 새 멈춤 사유 `reflist_skipped`, 트리거 수에는 들지 않음) · quality 다시 내기 안내(`QUALITY_RETRY_LINE` — 막음 게이트별 카드 위치 앞 셋, 첫 지적으로 채운 `/techdoc-rewrite <카드> --instruction …` 꼴, 교정기 제안 `python -m scripts.qc_fix` 기본 dry-run — 적용은 사용자 몫)
  - ⑩ 최종 리뷰 고침 — 상태 파일·KeyRef·카드가 이미 있는 출력 폴더에서 `--resume-from-disk` 없이 시작하면 상태를 새로 쓰지 않고 거부(종료 1, 승인된 기획서만 있는 폴더는 그대로 시작) · 옛 상태 백업이 이미 있으면 덮지 않고 시각 붙인 이름으로, 깨진 상태 파일은 덮기 전에 `autopilot_state.corrupt.<시각>.json` 사본 · quality 판정이 부모 설정의 카드 폴더가 자율 모드 출력과 다르면 미완(「qc가 다른 출력 폴더를 봄」) · 교정기 안내 줄 앞에 `cd "${CLAUDE_PLUGIN_ROOT}" &&` · 명령 문서의 `--resume-from-disk` 설명을 단계 여덟 판정으로, 트리거 표를 「8 + 러너 멈춤 1」로. 시험 `tests/test_v114_final_fixes.py`
  - ⑪ 세 번째 실측 고침 — 카드 `figures` path는 출력 폴더 기준(렌더 `--cards-dir`가 카드 폴더의 부모에서도 그림을 찾아 IR로 옮김 — HTML·DOCX·웹북에 실림; 카드 규약·별첨 명령 문서에 적음) · 렌더가 결과 요약 `render/render_report.json`(`missing_figures`)을 남기고(종료 코드는 그대로) 자율 모드 render 판정은 그림이 빠졌으면 미완·까닭에 그림 목록 · 편집 남은 지적이 있으면 완료 때 「편집 남은 지적 N건」 사용자 단계 줄
  - 기획 승인은 사용자 전용이라 자율 모드는 승인 명령을 내보내지 않는다. 문서: `/techdoc-autopilot`·`-status`·`-resume` 명령 문서, CLAUDE.md 8절, README 두 곳. 시험 `tests/test_plan_pipeline.py::test_r_plan_autopilot_trigger_count_8`(옛 `..._count_7`의 이름·문서 단언을 여덟으로) 외 `tests/test_v114_autopilot*.py`

### Added (v1.14 — 편집 검토)

- **편집 검토가 기본 단계** — 작성·분야 검토·별첨이 끝난 원고를 편집자 눈으로 한 번 더 보고, 다섯 결함 — 도표 설명이 도표의 짜임·값을 글로 옮김(`figure`) · 풀지 않은 용어(`term`) · 제작 과정 낱말(`production_word`, 「이번 자료」·「C2장」 꼴) · 한 개념 여러 낱말(`variant`) · 핵심요약에서 빠진 조건(`summary_condition`) — 만 찾아 고친다. 사실·수치·근거(REF)는 바꾸지 않고, 글을 줄이거나 늘리지 않으며, 웹을 검색하지 않는다.
  - 진입: `/techdoc-review --domain prose`(지시문 `prompts/review_prose.md`, 에이전트는 기존 reviewer·writer). `/techdoc`은 별첨 뒤 렌더 전 Phase 6.5로 늘 돈다(끄는 플래그 없음, 단계 사이 확인의 `s`만 건너뜀), `/techdoc-resume --from edit`, 자율 모드 `edit` 단계. 회차는 둘까지(`MAX_EDIT_ROUNDS = 2`).
  - 단계 ⓪~⑦(`commands/techdoc-review.md` 「편집 검토 갈래」): ⓪ 판정 후보 추출 → ① 장 묶음마다 reviewer(최대 3 병렬, 한 묶음 카드 8장 이하) + 전체 낱말 검토자 → ② 훑음·인용 확인 → ③ 지적받은 카드만 writer revise(회차 백업 뒤) → ④ kept 기록 · ⑤ 고침·보존 확인 → ⑥ 2회차(1회차에 넘긴 카드만) → ⑦ 남은 지적 보고(렌더는 막지 않음).
  - 새 패키지 `techdoc_core/edit/`(`reader_terms`·`review_file`·`inventory`·`preserve`·`candidates`)와 `scripts/edit_check.py`(`--candidates`·`--review`·`--backup`·`--after`·`--status`·`--report`, LLM 0회·결정론). 판정·결과는 `<출력>/edit/`(`candidates_r<N>.json`·`edit_review_r<N>.json`·`handoff_r<N>.json`·`edit_result_r<N>.json`).
- **후보 추출과 전수 판정** — `--candidates`가 용어(카드마다 처음 나온 약어·라틴 낱말·단위·통계 기호·표 머리 낱말·괄호 풀이 낱말·뒤에서야 풀리는 낱말)·여러 낱말 묶음(띄어쓰기·붙임표만 다른 꼴, 같은 괄호 풀이를 단 다른 낱말)·도표 겹침 문장을 읽는 차례대로 뽑고, 검토자는 후보마다 판정을 단다. `--review`는 빠진 도표·핵심요약·첫 자리 미풀림 후보 판정을 거부하고(종료 1), 결함 판정에 맞는 지적이 없으면 막으며, 원고에 없는 인용(quote)·fix 속 새 수치 지적은 넘기지 않는다(`dropped` — 다음 회차에 다시 판정). 후보 짝 맞춤은 원고에 실제로 나온 글자(`surface`)로도 한다. 흔한 단위·괄호 속 영문 풀이 낱말은 후보에서 뺀다.
- **보존 대조·칸 단위 되돌림** — `--after`가 회차 백업(`cards/_backup/<id>_card_pre_edit_r<N>.json`)과 고친 카드를 견줘 REF 집합·수치(단위 포함, 한글 단위 이름 사전 `bundles/core/dicts/unit_names.json`)·붙임표 식별자·근거 귀속·도표 부름이 바뀌면 바뀐 원인을 품은 글 칸만 백업으로 되돌린다(짜임이 바뀌면 카드 통째). 같은 카드의 올바른 고침은 남는다. 고침 판정은 지적 인용을 품은 문장이 바뀌었는가로 하고(용어는 첫 자리 앞 풀이도 인정), 결과에 `fixed`·`kept`·`retry`·`remaining`·`restored`·`carry`(다음 회차로 넘길 지적과 까닭)·`after_hashes`를 남긴다. 연도·범위 꼴, 목록 차례 번호, 규칙 id는 수치로 세지 않는다.
- **용어 대장 따르기** — `/techdoc-write`가 기획서 2절·8절과 KeyRef로 독자 용어 목록 `edit/reader_terms.json`을 만들고, qc가 이를 용어 대장 아래 층으로 겹쳐 V109(용어 첫 풀이)·V93(확인 목록)이 함께 본다(대장의 버린 말과 부딪히는 항목은 빼고 알림, V94 금지 꼴은 면제하지 않음). 여러 낱말 표준은 대장 용어 → 원고에서 먼저 풀이와 함께 쓰인 말 → 맞춤법 표준 띄어쓰기 꼴 차례이고, 대장 표준 용어를 버리는 판정은 `--review`가 `[대장 어김]`으로 막는다. 고친 뒤 대장 용어 건수가 줄면 `[알림]`.
- **근거 새로 붙음 알림** — 값 문장을 지울 때 그 REF를 판단·부재 문장이나 다른 문헌의 표 칸에 옮겨 붙이지 않는다(작성자 지시). `--after`는 REF가 전에 없던 문장에 붙으면 `[알림] 근거 새로 붙음`(캡션이면 `(캡션)`)을 찍고 결과에 `ref_attached`·`ref_attached_caption`을 남긴다 — 막지 않고, `--report`가 회차별 수를 싣는다.
- **도표 부름 보존** — 값을 되풀이한 문장이 그 도표를 부르는 유일한 문장이면 통째로 지우지 않고 판단 한 줄과 「(표 X)」 부름을 남긴다. `--after`는 편집 전에 불리던 도표가 편집 뒤 한 번도 불리지 않으면 위반으로 보고 그 칸을 되돌린다(부름 인식은 qc V6과 같은 함수 `captions.call_pattern`·`strip_caption_lines`).
- **측정 3 편집 고침** — 병렬 고침 writer는 `edit_check`의 `--after`·`--backup`·`--restart`를 돌리지 않는다(메인 세션만 — `--after`가 다른 writer의 카드를 되돌렸다). `--after`는 사라진 수치가 회차 백업 카드에 실제로 있는 `production_word` 지적 quote(8자 이상) 안에만 있었거나(지적 밖 문장·표 칸·캡션에도 있었으면 허용 안 함, quote가 여러 자리에 맞으면 첫 자리만 지적 문장), `figure` 값 옮김 quote 안에만 있었고 같은 값이 그 카드의 표 칸·캡션(지적 문장이 부른 도표가 있으면 그 도표)에 남았고 지적 밖 문장에 없었으면 위반으로 보지 않는다 — kind와 관계없이 편집 뒤 표 칸·캡션에서 사라진 수치는 허용하지 않으며, 되돌린 칸·카드의 수치는 뺀다(결과 `numbers_with_findings`, `[알림] 지적 문장과 함께 지운 수치`). `--status --json`은 `{status, round, remaining_total}`. 시험 `tests/test_v114_edit_m3.py`.
- **qc 게이트 `PLG-edit`**(본체·경고, 게이트 112 → 113종) — 편집 검토 판정이 없으면 「편집 검토 없음」, 판정 뒤 카드가 바뀌었으면(판정 inputs 해시 ∪ 그 회차 이상 `after_hashes` 밖) 「편집 검토 뒤 바뀜」, 판정에 없던 카드는 「편집 검토 뒤 추가됨」. 카드마다 그 카드가 든 가장 늦은 판정 회차로 본다.
- **최종 리뷰 고침(편집)** — `--after`에서 대상 카드가 없거나 JSON이 깨지면 고침으로 치지 않음(깨진 파일은 덮기 전에 `_backup/<id>_card.broken.<UTC 시각>.json` 사본으로 남김 · 회차 백업이 판정 `inputs` 해시와 다르면 되돌리지 않고 `unverified`·`remaining` · 같으면 카드 통째로 되돌리고 `retry`·`remaining` · 백업이 없으면 `unverified`, 읽기 오류는 `[경고]`) · 같은 회차 `--after` 재실행이 멱등(앞 결과를 `edit_result_r<N>.prev.json`으로 남기고 되돌림 기록·까닭을 이어받음) · 새 `--restart`(앞 회차 파일·회차 백업을 `edit/_prev_<시각>/`로 옮겨 1회차부터, 지우지 않음)와 재진입 표(`/techdoc-review`·`/techdoc-resume` 같은 표, qc `PLG-edit` 안내도 이 절차) · `--review`가 훑음 대상 카드가 판정 `inputs`에 없으면 `[훑음 빠짐]`(종료 1) · 편집과 qc `PLG-edit`이 설정의 카드 폴더(`paths.cards`)를 따름(편집은 그 폴더의 부모 == 출력 폴더일 때만 따르고, 아니면 `<출력>/cards`) · 프롬프트 34 → 35종(`review_prose.md`) 문서 수 맞춤
- 분야 검토 보완 범위 기본값 — 사용자에게 물을 수 없으면(자율 모드) high와 medium을 적용하고 low는 기록만.
- 시험 `tests/test_v114_reader_terms.py`·`test_v114_edit_review.py`·`test_v114_edit_preserve.py`·`test_v114_prose_review_docs.py`·`test_v114_edit_backup_report.py`·`test_v114_edit_gate.py`·`test_v114_edit_fixes.py`·`test_v114_edit_candidates.py`·`test_v114_edit_8d.py`·`test_v114_edit_8e.py`·`test_v114_edit_8f.py`·`test_v114_edit_8g.py`

### Changed (v1.14 — 원인 고침)

- **독자 글의 제작 낱말 원인** — 작성 지시문 세 곳의 「섹션 요약」 독자 제목을 「이 장에서 기억할 것」으로(내부 키 `section-summary` 그대로, MD 내보내기 인용 머리도), 「다른 장은 번호 대신 제목으로 부른다」 한 줄. qc V87(경고)이 「이번 자료」·「본조사」·「섹션 요약」·장 id 꼴(「C2장에서」)·「기획에서/기획 때」를 짚는다(뒤에 조사만 허용, 「정책 기획에서」·「기획재정부」·「A1장비」 꼴은 제외).
- **qc V95 넓힘** — 도표를 가리키기만 하는 문장(「표 2에 정리했다」, 알림)과 흐름도 마디 이름을 번호 목록으로 다시 쓴 것(시범)을 짚는다.
- **가로로 긴 흐름도** — 책 PDF 배치(`render/measure.pick_placement`)가 하한을 지키는 배치가 없으면 예상 글자가 가장 큰 배치를 고른다. 웹북은 실제로 넘치는 흐름도·차트에만 `is-wide`(가로 스크롤 안내)를 단다. 작성 지시는 단계 많은 흐름도를 세로 `graph TD`로.
- **검토 파일 이름** — 분야 검토 결과를 도메인마다 `domain_review_<도메인>.json`, 고침 기록을 `revision_log.jsonl`로 쓴다(새 `techdoc_core/review_paths.py` — 옛 `domain_review.json`·`revision_log.json`도 읽음).

### Fixed (v1.14 — 검토 사실 검사)

- **검토 사실 검사가 KeyRef를 파일 이름(`REF-001.md`)으로만 찾아 정본 이름 `<번호>_<출처 줄임>.md`이면 「인용 REF의 KeyRef 파일 없음」으로 막음** — `review_facts`가 frontmatter `id`로 찾는 정본 `keyref_normalize.iter_keyrefs`를 쓴다(옛 이름도 받음). 시험 `tests/test_v114_autopilot_canonical.py::test_review_facts_finds_canonical_keyref` (findings F128)

### 남은 것

- F97 부분 대응 — 문장 관점(편집) 검토자가 생김; 남은 것 검토 독립성 기록·숨긴 기준 채점.
- 편집 검토 남은 결함(풀이 없는 한글 전문어가 후보 밖, 같은 도표를 읽는 남은 문장, 근거가 이웃 문장으로 옮겨 붙음 — 알림만, 로마 숫자 캡션 프로젝트의 도표 부름 보존 놓침 등)은 `REPORT-v1.14.md` 5절.

## [1.13.0] - 2026-12-08

이 판 한 줄 요약 — 글 품질: 분량은 기록만·품질 세 물음(결정 E35), 단계 규칙 주입·전달 영수증(k11), 근거 대조 V107·V108·확인 수준(k9), 검토 세 물음·검출 V109·V110·V95·V94(q4), 게이트 107 → 112종. 다시 재기 측정 결과는 `docs/superpowers/verification/REPORT-v1.13.md`.

### Changed (v1.13 — 글 품질)
- **q4 축소 — F97 부분 대응 — 절마다 세 물음·관점·새 사실 금지; 남은 것 검토 독립성 기록·숨긴 기준 채점** — 검토 결과가 절마다 세 물음 판정과 관점별 지적을 남기고 검토자가 새 사실을 더하지 않으며, qc가 목록 밖 번역투·도표 짜임 옮김·용어 첫 풀이 누락·한계 항 없음을 더 넓게 짚는다. ① 검토 JSON 꼴(기존 칸 유지, 칸 추가) `sections: [{target, perspective, questions: [{id, answer: 예|부분|아니오, where, why}], issues}]` — `review_rules --check-review <검토 JSON> --doc <out>`이 절마다 세 물음 Q-S1·Q-E1·Q-A1 셋, 「부분」·「아니오」의 `where`, 관점 일곱(분야·현장·정책·문장·디자인·일관성·독자) 가운데 하나, 사실 추가 규칙(QD-107·K-02 — 절 지적도)을 보고 어기면 종료 1과 줄마다 까닭(`review_facts.check_review_shape`). 검토 에이전트·검토 틀·관점 지시문 넷에 절마다 세 물음·부를 때 고른 관점만·「검토자는 새 사실을 더하지 않는다 — 더해야 하면 `adds_fact` + 원문 locator」, `/techdoc-review`는 `--check-review`로, 검토 단계 brief의 세 물음 절은 「절마다 판정한다」. ② 검증 V-47·V-75·V-76 검출 — **V109**(새 게이트, 경고) 용어 대장 용어가 장 안 첫 등장 문장에 풀이(괄호·「~(이)란」·정의 문장·풀이 줄표·대장 뜻 낱말 60%) 없이 쓰이면 지적, 대장이 없으면 대상 없음(약어는 V64), 핵심요약 상자는 첫 등장으로 세지 않음 · 기획서 8절 용어표(버릴 동의어 포함)를 qc 용어 대장에 더해 V93·V109가 같은 대장을 읽음(`terms.plan_term_book`, 같은 핵심어는 기획서 행이 이김) · V94 목록 밖 번역투 TR-15 가벼운 피동·TR-16 「~을 보였다」·TR-17 사물 주어 「보여 준다」(**시범** — 보류 표본 정밀도 85% 확인 뒤 올림, 흔한 꼴은 놓아 줌). ③ **V95** 넓힘(경고 그대로) — 캡션 되풀이·항목 수 세기 서두(k11 측정의 두 꼴)·열·행 이름 연결어 나열·안내 문장(머리 칸 이름 둘 이상 + 「표 N과 같다·에 정리했다」), 같은 절 떨어진 문단(가장 가까운 캡션)의 자리 부르기·안내 문장, 떨어진 문단 값 옮김은 시범, 「주:」 줄은 보지 않고 중요도·대조 문장은 판단 표지(사전 `judgement` 두 줄). ④ **V110**(새 게이트, 경고) 장 종합 분석 카드에 「한계」 블록·제목·문장이 없으면 지적, 종합 분석 지시문에 ⑤ 한계 구성 요소. ⑤ 검증 V-92 — `PLG-FG-visual_density`(천 자당 기준 포함)·CLI `check_quality` self-model이 카드 `figures`·`diagrams` 칸 그림을 시각 요소로 센다(`format_metrics.visual_field_count`). 게이트 110 → 112종(`qc_pin_k4.json`에 V109·V110 no-target 행만). 측정(로컬, 측정만): 정본 무오탐 묶음 막음 적중 1 → 1(차분 0), V95 경고 4 → 13(새 9건 안내 문장, 표본 정밀도 9/9)·시범 기록 3, V94 시범 기록 1 → 3, V109·V110 대상 없음, visual_density 5 → 5 · 트랙 B 원고 V95 경고 8 → 8·시범 1, V94 시범 0 → 8(검토자 목록 밖 8문장 중 7), V109 12, V110 1, V93 대상 없음 → pass. 시험 `tests/test_review_questions_q4.py`·`tests/test_qc_v113_detection.py`, 갱신 게이트 수 여섯 곳·`test_bundles`·`test_terms`(시범 규칙 셋)

- **k9+s3 근거 대조 · F98 부분 대응 — 원고 수치↔발췌·확인 수준; 남은 것 조사 충분성 게이트** — KeyRef 발췌에 없는 수치가 REF를 달고 본문에 들어가면 qc가 그 문장을 짚고, 조사자가 핵심 수치를 독자에게 보이는 발췌 안에 원문 문장째 남겨 독자가 참고문헌에서 되짚을 수 있다. 근거마다 확인 수준(원문·초록·발췌만·미확인)이 참고문헌에 보인다. ① `KeyRefSchema` 선택 칸 `verified`(기본 미확인)·`locator`·`source_kind`(협동지도 구분, 검증 V-66)·`as_of`(YYYY·YYYY-MM), `year`는 필수 → 선택(`null` = 연도 미상, 검증 V-87) — `SCHEMA_VERSION` 0.2.0 그대로, 칸 없는 옛 KeyRef는 그대로 읽히고 `build_reflist`는 적힌 새 칸만 실어 옛 묶음의 결과·인용 렌더가 바뀌지 않는다(`tests/fixtures/k9_old_keyref` 스냅숏). `keyref_normalize`: 「n.d.」·「미상」 연도 → null(옛: 검증 실패로 빠짐), `verified: {level, locator}`(QD-101 예시 꼴) → 두 칸, 별칭·모르는 값 미확인, `as_of` 「2024년 6월」 → 2024-06. ② 새 qc 게이트 `techdoc_core/qc/gates/evidence.py` — **V107**(경고) 인용이 붙은 카드 문장·표 줄의 수치(`textnum` 정규화, 단위가 둘 다 있으면 단위도, 부호는 떼고 만 단위 합성 수는 이어 봄)가 그 REF 발췌(본문 `## 발췌` 절 포함)에 없으면 「발췌에 없음(key_numbers에만) — 독자가 되짚을 수 없음」·「근거에 없는 값」, 셈한 값 표지(정한 꼴 괄호 「(…에서 셈함·계산·환산)」·「(계산: …)」 — `citation_rules.md` 유도 표기 「(두 값에서 셈함) [REF-xxx].」 꼴 그대로)와 문서 번호·절 번호(괄호 안에 번호 하나뿐인 「(3.2)」·「3.2에서 본·보듯」만 — 「5.5에서 6.5로」·「(r=0.85)」 같은 데이터 값은 대조)는 뺌, 발췌에 없는 고유명사 후보는 기록만, 알려진 미검출: 부호를 떼고 보므로 증감 방향이 반대인 주장(「-12.8%」 ↔ 발췌 「12.8% 늘었다」)은 통과 — 증감 낱말과 부호 대조는 남은 것 · **V108**(경고) key_numbers 값이 발췌에 없는 KeyRef(지적 위치 KeyRef 파일). 입력 `DocModel.keyrefs`(출력 폴더 `KeyRef/`, 없으면 `reference_list.json` refs). 게이트 108 → 110종(`qc_pin_k4.json`에 V107 pass·V108 no-target 행만). ③ `review_rules --check-facts`: `adds_fact` 지적의 `checked`가 인용 REF의 `verified`보다 높으면 「확인 수준 어긋남」(막음) — 칸이 없는 옛 KeyRef는 대조하지 않음(경과 1판). ④ 참고문헌 렌더(웹북·HTML·DOCX 참고문헌 HTML·MD)에 적힌 칸만 「확인 수준: 원문 · 기준 시점: 2024-06」 같은 문구, 연도 미상은 인용 「(지은이, 연도 미상)」·참고문헌 「(연도 미상).」(옛 HTML·MD 렌더러도 「연도 미상」). ⑤ 지시문 — 조사자·`keyref_schema`·`briefs/research`·`research_deepdive`: key_numbers는 발췌 속 원문 문장에서만(값마다 그 문장을 발췌에, 상한 없음 F106), 확인 수준은 실제로 읽은 것만. 규칙 칸 — K-01 check V107·V108 경고, QD-101 check V108, QD-108 나쁜 예·좋은 예에 셈한 값 표기 꼴(작성 brief로 주입), QD-107 까닭 갱신(statement 불변). 측정(로컬, 측정만): 정본 무오탐 묶음 막음 적중 1 → 1(차분 0), V107 경고 25·기록 5, V108 경고 15. 시험 `tests/test_evidence_k9.py`, 갱신 `test_keyref_normalize`(연도 미상)·`test_bundles`·게이트 수 다섯 곳

- **k11 규칙 주입·전달 영수증(+k10·s1, 결정 E31)** — 작성자·서식 소급·덱 설계자·검토자가 쓰는 순간 그 단계의 규칙 묶음(도표 설명·약어와 용어 첫 풀이·요약의 조건 보존·제작 용어 금지·세 물음)을 파일로 받고, 끝 보고의 `brief_id`로 받았는지가 확인된다. 지시문에 복사돼 있던 같은 규칙 문단과 긴 P0 블록이 줄어 작성자가 받는 총량이 준다. ① 새 `techdoc_core.rules.compile`(`compile_brief`·`build_brief`·`record_receipt`·`load_brief_inputs`, `BriefResult`)과 CLI `python -m scripts.compile_brief --run <출력> --stage write|enrich|deck_storyboard|deck_spec|review|research [--kind] [--perspective]`(표준 출력 첫 줄 = brief 경로) · `--receipt --target … --brief-id …`(모르는 id 종료 1, 플러그인 폴더 안 출력 종료 4). 고르기: `scope.stages ∋ 단계` ∧ `achieve`에 inject(범위가 비면 inject의 stage), 헌장 K는 늘, 진행 헌장 PR·운영 헌장 G는 주입 안 함. 차례: 등급 M0 > M1 > S > MAY → `risk.severity` → id(원장 무관). 꼴: `[반드시] <id> <statement>`, M0·M1은 나쁜 예 한 줄, `tok.…`은 값으로, 작성·서식 소급·검토는 세 물음 절(`quality_questions.yaml` 맨 앞 셋), 아래 층이 더한 옛 P0은 모든 단계에. 단계 블록 6,000자(G.5 시작값)를 넘으면 자르지 않고 「집행」 S부터 점검만 목록으로 옮기고 「qc가 잡는 규칙 N건」 한 줄 — 헌장·M0·M1은 넘겨도 싣고 `over_budget`. 파일 `<출력>/.techdoc/briefs/<단계>[.<관점>].<해시8>.md`(머리 `brief_id` — 파일 이름·해시 밖), 같은 규칙 묶음이면 같은 파일(병렬 서브에이전트·autopilot chunk가 같은 brief), 기록 `.techdoc/compile_log.jsonl`, 영수증 곁 파일 `.techdoc/brief_receipts.jsonl`(카드·`writer_state.json` 스키마 그대로). ② 새 qc 게이트 `PLG-brief`(경고, `inputs: [cards]`) — 카드마다 「규칙 미전달」·「잘못된 영수증」·「낡은 규칙으로 씀」(그 brief 해시 ≠ 지금 규칙으로 다시 compile한 해시), compile 기록·영수증이 없는 옛 프로젝트는 대상 없음. 게이트 107 → 108종(`qc_pin_k4.json`에 PLG-brief no-target 행만 더함). ③ 지시문 틀 `briefs/write`·`deck`·`review`·`research`의 「관련 규칙 id」를 `<!-- techdoc:rules stage=… -->` 자리 + 「`{brief_path}`를 읽고, 끝 보고에 brief_id를 적는다」 한 줄로. 명령 `/techdoc`·`/techdoc-research`·`/techdoc-write`·`/techdoc-rewrite`·`/techdoc-enrich`·`/techdoc-deepdive`·`/techdoc-resume`·`/techdoc-review`·`/techdoc-deck`(콘티·설계 따로)이 서브에이전트를 부르기 전에 compile하고 끝 보고를 받으면 영수증을 쓴다. autopilot `chunks.chunk_brief`·기본 디스패처가 chunk마다 같은 실행의 brief를 다시 쓴다(`brief_path`). ④ 복사 문단 정리 — `tech_card`·`project_card`·`product_card`·`appendix_tech`·`appendix_project`의 도표 설명 문단, `enrich_card`·`design_review`·`briefs/write`의 같은 줄을 「단계 규칙 묶음(brief)에 있음 — 규칙 id: …」 한 줄로. `principles.md`는 헌장·진행·참고 블록과 단계 규칙 안내만(P0 블록 걷음 — 헌장 블록 ≤ 1,500자·참고 블록 ≤ 800자). `check_prompts`: 옛 P0 표지가 남으면 실패, `--sync-p0`은 P0 블록을 되살리지 않음, 새 검사 규칙 자리(`check_rules_slots`)·compile 호출(`check_compile_commands`), `--project --print`는 아래 층 P0을 글 끝 절로(`principles.render_principles`). ⑤ 규칙 칸 보충 — QF-008·QF-009 `achieve: inject`, QE-104(용어 대장 버린 말)·Q5-002(제작 용어 금지) 단계 범위·inject, 새 S 규칙 **QC-108**(요약·결론·표 머리글로 옮긴 값에는 본문의 조건을 함께 옮긴다 — 요약의 조건 보존 규칙이 없어 새로, D.5 이름 꼴). ⑥ 측정 뒤 보강 — 카드·별첨 지시문 도표 자리에 brief를 가리키는 한 줄(답하는 물음과 뜻 한 문장만, 항목 수 세기·캡션 되풀이·칸 값 옮기기 금지), QF-007 나쁜 예에 항목 수 세기 서두·캡션 되풀이 꼴, M0·M1은 나쁜 예 모두(최대 3줄)·S·MAY 첫 줄, QF-008 예 칸에 「판단 = 답하는 물음과 그 뜻」. 유도 표기를 「(두 값에서 셈함) [REF-xxx].」 꼴로(`_shared/citation_rules.md` — 낱글 「REF-n 값에서 환산」이 독자 글에 번호를 드러냄), qc V87이 인용 꼴 밖 낱글 근거 번호를 새 꼴 `bare_ref` 알림 지적(경고)으로. compile은 기록이 지워진 brief의 id를 다시 적고, 영수증 단계가 기록과 다르면 종료 1. 측정용 합성 고정물 `tests/fixtures/writing_v113/`(공개 주제어 「토양 수분 센서 기반 자동 관수」, 가상 KeyRef 5건·기획서·목차·빈 cards). 시험 `tests/test_compile_brief_k11.py`, 갱신 `test_prompts_principles`·`test_charter_k6`·게이트 수 107 → 108 다섯 곳

- **결정 E35 — 분량 게이트 기록만(동작 변경), 지시문 세 물음** — 작성자가 글자 수 목표를 채우려고 늘린 문장을 쓰지 않고, 절마다 「필요한 설명이 충분한가·쉬운가·이해를 돕는 방법(그림·표·예시·풀이)을 썼나」로 쓰고 스스로 점검한다. 분량은 보고에 「기록만」으로 남는다. ① qc 분량 게이트 넷(`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`, 명세 `measure: size`)을 `level: 기록만`으로 — 엔진이 지적을 결과 행 `records`(확인 목록)로만 싣고 판정·건수·종료 코드에서 뺀다. 문서 종류 `gates.level`·시리즈 층 게이트 명세·프로젝트 `gates.level`이 수준을 올려도 무시하고 표준 오류·보고 `warnings`에 「E35: 분량 게이트 <id>는 기록만 — 설정 값 <값> 무시」 한 줄 — (게이트, 값) 쌍마다 한 번, 표준 오류 출력은 CLI(`qc`·`check_quality`) 끝 한 곳(설정 오류 종료 4가 아님 — 옛 설정 파일이 깨지지 않게). 새 `qc.config.size_record_gates`·`drop_size_level_overrides`·`size_level_notice`·`size_notices`·`print_size_notices`. 본체 수준이 경고인 `PLG-RD-text_wall`(이해 보조 대리 지표)은 고정하지 않음. 게이트 수 107 그대로. ② CLI `check_quality`는 분량 지표를 severity `INFO`(「기록」)로 싣고 `total_fail`·`total_warning`·종료 코드에서 뺀다(`size_fail_ratio`는 기록 문구만 가름) — 출력에 「기록: 분량 n건」 줄. `verify_cards`는 C(분량·ID 꼴 인식 실패·front matter)를 새 칸 `records`(심각도 「기록」)로 — 상태·종료 코드 밖, 출력에 「기록」 줄. autopilot `quality_fail`은 분량만으로 멈추지 않는다. ③ 분량 셈에 표 칸 글(`table`·`tables` 칸, `type: table` 블록 — 짧은 칸 글도)이 든다(`card_checks.table_text_chars`). ④ 품질 물음 정본 `bundles/core/quality_questions.yaml`(`schema: techdoc-quality-questions/1`, 항목 `{id, group, question, observe}` — 맨 앞 세 물음 `Q-S1`·`Q-E1`·`Q-A1`, 본체 12개, 문서 종류 확장 `kinds.regulation` 6개)과 읽기 함수 `qc.config.load_quality_questions(config)`. 그림·표 물음은 「답하는 물음과 뜻을 한 번 — 짜임·읽는 법·값을 글로 옮기지 않음」 꼴. ⑤ 작성 지시문 — `card_length_rules.md`(제목 「카드 분량 — 품질 세 물음」, 글자 수 표 삭제, 「자르지 않는다」·별첨 옮김 유지)·writer 에이전트·`section_write`·`tech_card`·`project_card`·`product_card`·`appendix_tech`·`appendix_project`·`section_analysis`·`section_revise`·`briefs/write`와 writer에게 일을 넘기는 명령 문서(`/techdoc-deepdive` 별첨 「15k자 이상」 등, 보고 예시는 「분량(기록)」 꼴)의 글자 목표를 블록이 답할 물음과 세 물음으로. writer 진행 기록 `"chars": "1200/2500"` → 쓴 글자 수만 `"1200"`(이벤트 스키마 `chars: str` 그대로 — 정수가 아닌 숫자 글), `scripts/monitor.py`가 숫자·숫자 글·옛 「n/m」을 모두 읽음(`chars_value`). 카드 `self_check.min_length_ok`는 키 그대로 「기록만」 뜻으로. 문서 종류 묶음의 분량 값은 「측정 기준」 주석으로(값 그대로). 고정 시험 갱신(옛 값 주석): `test_legacy_wrapper_contract`(standard FAIL 5→3, 시리즈 설정 FAIL 2→1·지문, VC 표)·`qc_pin_k4.json`(self_model_length·VC-C fail → pass)·writer 출력 예시 해시. 시험 `tests/test_e35_quality_questions.py`. F123 부분 대응 — 분량 셈에 표 칸 글을 넣고 품질 물음(충분성·이해 보조) 정본을 마련; 남은 것 내용 충실도 지표 ①~⑥ 보고와 기준 문서 나란히 보기. F119 부분 대응 — 규정형 문서 물음 6개(`kinds.regulation`: 이 절만 읽고 업무 수행·규정 이유·단계별 담당·시점·기준·기록·예외 처리·왜→무엇→어떻게→확인→기록 순서·적용 예시 순서); 남은 것 문서 종류 `operations_manual`·규정 어휘 게이트·데이터 결합·층 값 채움·다권 구성

### Fixed (v1.13 — 발행 전 검증)

- **V-93 카드 끝 「인용 참고문헌」 줄이 본문 인용의 일부만 실음** — 줄을 `references_used`(작성자가 고른 핵심 출처)가 아니라 렌더가 실은 독자 글(요약 상자·개요 정보·절 본문·캡션·결론)이 실제로 인용한 REF 전부로 만든다 — 독자 렌더(`cite.py`)와 같은 인용 문법(범위 `REF-205~208`·줄여 쓴 목록 `REF-136·144` 펼침, `USER-REF-…` 포함·뒤에 둠, 코드 펜스·인라인 코드·그림 경로·「편:REF-…」 제외), 자연 정렬, 분할 묶음은 한 줄. `references_used`에만 있고 본문에 없는 id는 「인용」이 아니므로 싣지 않는다. `--tree`·웹북·IR(책 PDF·md)이 같은 줄을 낸다. 새 `markdown_tree.cited_ref_ids`(IR `refs_used`·qc V13 말미 목록 대조도 같은 함수 — 범위·목록 인용의 V13 오탐 없음), `cite.item_pattern`·`expand_item`·`strip_code`. 작성 지시 `card_layout_conventions.md` 문구 맞춤. 고정 시험 갱신: `test_render_ir` 트리 해시 둘(줄만 다름을 확인)
- **V-94 qc V107이 짧은 연도 「’20~’22」를 「2020~2022년」과 다른 값으로 봄** — 따옴표(U+2019·U+0027)를 앞에 붙인 두 자리 수를 발췌·원고 어느 쪽에서든 「20YY」(50 이상 19YY)로 읽는다. 따옴표 없는 두 자리 수와, 바로 뒤에 「년」·조사·범위 표지가 아닌 글자가 붙은 수(「'20대」·「'15세」·「'30만 원」·「'20개」)는 늘리지 않는다. 지적 메시지는 원고 글자를 함께 보인다(「2021('21)」 꼴). V107 표본 하나 추가(V108도 같은 수치 읽기를 씀)

- **qc V87 `bare_ref`가 정식 맨 번호 인용 꼴을 흔적으로 잡음(발행 전 회귀)** — 판정을 렌더러 인용 문법(`renderers.cite.citation_tokens`)과 같게: 출처 설명 `REF-012(…)`·서술형 주어 `REF-023은`·괄호 안 `(REF-001)`·`(REF-001; REF-003)`·`(REF-001, p. 3)`·목록·범위 서술형 `REF-001·003은`, 칸 전체가 번호뿐인 표 근거 칸 `| REF-570·REF-1572 |`은 세지 않는다. 유도 표기 낱글 「(REF-003 값에서 계산)」·「REF-012에서 환산」만 잡는다(원고 인용 문법 검사 — `citation_rules.md` 까닭 문구 바로잡음).
- **qc V107이 문서·이름 속 번호를 원고 수치로 봄(발행 전 회귀)** — 대문자 낱말에 붙임표로 이은 번호(「COVID-19」 꼴), 영문 문서·표준 번호(「Table 22」·「Table 11·12」·「ISO 14046」), 목록·범위로 쓴 절·장 번호(「3.1·3.2절」·「3.1~3.3절」·「2.4·7·8장」)를 대조하지 않는다. 쉼표 뒤 값(「Table 22, 22 mm」)·단위 붙임표 범위(「20cm-40cm」·「pH-5.5」)·「장기·절감」 앞 값은 그대로 대조한다.
- **qc V95가 절·장 번호를 도표 안 값으로 셈(발행 전 회귀)** — 「관련 절」 열과 같은 절 번호를 부른 상호 참조 문장(「입력은 3.2절, 결정은 4.1절이 맡는다」)을 값 옮김으로 잡지 않는다.
- **qc V107 인용 판정이 렌더러 인용 문법과 따로 놂(발행 전 최종 리뷰)** — 인용 id를 `cite.cited_ids`(KeyRef 목록으로 줄인 번호 고름)로 읽고 인용 번호는 `cite.item_pattern`으로 지운다. 줄여 쓴 목록 「[REF-001] [REF-136·144]」의 144를 원고 수치로 잡던 오탐, 범위 「[REF-205~208]」·혼합 「[REF-001, REF-136·144]」·괄호 안 「(REF-001)」·서술형 「REF-023은」 문장을 대조하지 않던 미검출을 고친다. 번호 바로 뒤 출처 설명 괄호(「REF-013(학술지 15권, 2025년): …」)의 권·논문 번호와 발췌·서지 칸 속 REF 번호는 값으로 읽지 않는다.
- **분량 목표 문구가 모델이 읽는 자리에 남음(발행 전 최종 리뷰, 결정 E35)** — `/techdoc` 명령 설명의 「본문 100~150p + 별첨 85~175p」, `plugin.json` 설명의 별첨 글자 수, README 두 곳의 별첨 글자 수·쪽 수 목표(「10배 분량」·「총 185~325p」 등)를 「분량은 기록만」·블록이 답할 물음 꼴로 바꾸고, 옛 안내 규모는 측정 비교용 기록으로만 적는다.
- **검토 지시 예시가 「400자 추가」로 분량 보강을 시킴(발행 전 최종 리뷰)** — `prompts/review_tech.md`·`/techdoc-review` writer 호출 예시의 `revision_instruction`을 세 물음 꼴(「principle 블록이 왜 그 순서인가에 답하지 않음(Q-S1 부분) — 근거 REF와 함께 단계를 풀어 쓴다」)로.

## [1.12.1] - 2026-12-03

### Fixed (v1.12.1 — 설치 갱신·본문 글꼴)

- **갱신 뒤 마켓 위치가 사라진 옛 폴더를 가리킴(검증 V-89)** — `/techdoc-update` 뒤에도 `/plugin` 마켓 조회가 사라진 옛 판 폴더를 가리키지 않는다. `update_plugin`이 ④ json 기록 단계에서 `installed_plugins.json`에 이어 `known_marketplaces.json`의 `installLocation`도 고친다: 옛 installPath를 가리키던 항목(과 같은 캐시 `techdoc-plugin/<판>` 아래 이미 사라진 판 폴더를 가리키던 끊긴 기록)만 새 판 폴더로, `lastUpdated` 갱신·백업 `known_marketplaces.json.bak-<UTC 시각>`·임시 파일 뒤 교체. 다른 마켓·사용자 개발 폴더 등록은 바이트까지 그대로, 갱신이 실패하면 두 json을 시작 바이트로 되돌린다. 출력 「마켓 위치도 새 판으로: <마켓 이름>」, 인자 `--marketplaces-json`. 새 함수 `marketplaces_path`·`record_marketplaces`. doctor 22번째 항목 `marketplace location`(techdoc 마켓 위치가 없는 폴더면 경고 + `/techdoc-update --force`·`/plugin` 처방). 시험 `tests/test_update_plugin_marketplace_v89.py`·`test_v89_doctor_*`. 1.12.0에서 올릴 때는 설치된 옛 갱신기가 돌기 때문에 마켓 위치 기록이 그 갱신에서는 고쳐지지 않는다. 갱신 뒤 `/techdoc-doctor`가 경고하면 `/techdoc-update --force`를 한 번 더 친다.
- **본문 글꼴 동봉 — Pretendard가 없는 PC에서도 책 PDF 본문이 내장 Pretendard(Type3 아님)로(검증 V-90)** — 공식 배포본 Pretendard 1.3.9 정적 WOFF2 굵기 400·600·700·800(무수정, 전체 글자)과 공식 `LICENSE`(SIL OFL 1.1, 예약 글꼴 이름 Pretendard)를 `techdoc_core/renderers/assets/vendor/pretendard/`에 무결성 목록과 함께 둔다(배포 ZIP 약 +3.1 MB). 새 모듈 `techdoc_core/design/fonts.py`(`BundledFont`·`bundled_body_fonts`·`body_font_face_css`): 책 PDF 인쇄 CSS는 `url()`만(시스템 가변 글꼴을 먼저 집지 않음, `pdf_book.body_font_css`), 웹북은 `local()` 뒤 `url()`로 출력 `assets/vendor/pretendard/`에 복사. 토큰 `font.body` 첫 글꼴이 다른 프로젝트에는 면을 걸지 않는다. 기호 글꼴 면(V-60)은 그대로. 시험 `tests/test_body_font_v90.py`(별칭 가족으로 url() 동봉 경로만으로 찍히는지 실측 포함).
- **doctor 본문 글꼴 거짓 경고·상세 잘림(검증 V-20·V-90)** — `check_body_font`가 동봉 파일 → 시스템 글꼴(matplotlib 캐시 + `findSystemFonts` 파일 + 사용자별 글꼴 폴더 Windows `%LOCALAPPDATA%\Microsoft\Windows\Fonts`·HKCU 글꼴 등록, macOS `~/Library/Fonts`, Linux `~/.local/share/fonts`) 차례로 보고, 동봉 파일이 있으면 OK 「동봉 글꼴 사용」. 사용자별로 설치한 Pretendard를 「미설치」로 알리던 오탐을 고침. 결과 표 상세 칸은 30자에서 자르지 않고 다음 줄로 이어 찍는다. 시험 `test_v20_*`·`test_v90_per_user_font_dir_detected`·`test_v90_body_font_ok_when_only_per_user`.

### Fixed (v1.12.1 — PDF 표제지·좁은 화면)

- **책 PDF 표제지가 제목 한 줄뿐(검증 V-09)** — 책 PDF 표제지가 제목 한 줄이 아니라 부제·기관·해·판(원본/배포본·판 번호)을 싣는다. 글자 꼴 표제지(책 관례): 위에 제목·부제, 판면 아래에 기관 → 「해 · 판 · 원본(또는 배포본) · 판 번호」. 값은 웹북 표지와 같은 입력에서만 — 표지 설계(`--cover`) 위에 명령줄 `--subtitle`·`--institutions`·`--edition`·`--doc-version`(명령줄이 앞섬), 해는 설계 `date` → 기획 승인 기록(`plan/approval.json`), `SOURCE_DATE_EPOCH`는 발행 해로 쓰지 않는다. 없는 칸은 요소째 비운다(가짜 해·「None」·빈 괄호 없음). 인쇄본(작업 PDF·`원본/` 사본·배포가 막힌 빌드의 원본)은 늘 「원본」이고, `--release`의 배포본 사본에만 「배포본」 표제지를 같은 토큰·CSS로 한 쪽 따로 찍어 표제지 쪽 내용만 바꿔 끼운 뒤 워터마크·암호(쪽 수·책갈피·링크 그대로 — `check_release` 통과, 원본 바이트·결정성 그대로). 「배포본」 표제지를 못 찍거나 못 끼우면(표제지 목록에 그 권이 없음·끼우기 오류) 원본은 내고 그 배포본만 막으며 까닭을 `release_report.json`에 싣는다. 분권이면 권 제목으로. 새 `pdf_book.TitlePage`·`title_page_info`·`print_title_page`·`swap_title_page`, `assemble_html(title_page=)`·`PdfBookExporter.export(title_page=)`(없으면 옛 표제지), `pdf_release.make_releases(title_pdfs=)`·`protect(title_pdf=)`, `render._doc_cover`(표지 설계는 한 번만 읽음)·`_title_page`·`_release_title_pdfs`. 꼴은 `print.css` 토큰 크기만. 웹북 표지 그림(모티프)을 PDF 앞표지로 옮기는 일은 범위 밖. 시험 `tests/test_pdf_title_page_v09.py`.
- **400px 화면에서 쪽 전체가 옆으로 밀림(검증 V-11)** — 웹북을 400px 화면에서 볼 때 넘친 요소 하나 때문에 쪽 전체가 옆으로 밀리지 않는다. 실측 원인 둘: ① 본문 문단·목록 안의 끊을 곳 없는 긴 낱말(경로·식별자 나열·긴 인라인 code — `overflow-wrap` 없음) ② MathJax 수식(디스플레이 수식 상자 속 SVG, 문단·목록 안 인라인 수식). 읽기 층(`webbook-reader.css`)에 화면 전용 규칙: 문단·목록 `overflow-wrap:break-word`(넘칠 때만 끊음 — 칸 최소 폭 그대로), 수식 상자는 줄이지 않고 그 수식만 가로 이동(`overflow-x:auto`). 인라인 수식 상자는 `baseline-source:first`를 아는 브라우저에서만(`@supports`, 글줄 기준선 유지), 모르는 브라우저는 수식이 든 문단만 가로 이동 상자(기준선 그대로, 목록 항목은 표지가 잘려 제외). 인쇄(책 PDF)에는 걸리지 않고 표 규칙은 그대로. 새 측정 `render/measure.overflow_elements(page, viewport)`·`measure_web_overflow(webbook_dir, width=400)` — 오른끝이 화면을 넘는 가장 바깥 요소(넘친 글 마디는 그 부모)를 쪽마다 선택자·글 앞 40자·오른끝으로 낸다(책 PDF 넘침 찾기 V-01과 같은 방식). 시험 `tests/test_webbook_narrow_v11.py`.
- **그림 글자 하한 미달 다시 재기(검증 V-12, 측정만)** — F2(책 전체 축소 제거) 뒤 대표 문서 둘의 책 PDF `figures_below_min`이 한 편 63 → 61, 다른 편 0(`figures_below_small` 6은 실패 아님). 남은 61개는 모두 돌림·한 쪽 배치의 최선 예측값도 하한 7pt 아래(2.83~6.92pt)인 가로로 긴 도표 — 렌더러가 줄인 것이 아니라 원고 그림 자체가 판면보다 크다. 렌더러 고침 없음: 렌더 보고의 그림별 처방(방향 바꾸기·나누기, `FIGURE_FIX_HINT`)으로 안내.

### Fixed (v1.12.1 — 작성 산출 꼴·캡션 예시)

- **작성 산출 꼴이 문서마다 다름 — 카드 하나로(검증 V-62)** — `/techdoc`·`/techdoc-write`·writer 에이전트·지시문 틀이 같은 산출 꼴 `cards/<card_id>_card.json`(+ 진행 기록 `writer_state.json`)을 말해 작성 → 검토 → 렌더가 우회 없이 이어진다. `card_layout.detect_mode` 순서를 ① `cards/*_card.json` → 카드 꼴(`self_model`) ② `document_final.json`·`document_draft.json` → `standard` ③ `writer_state.json`만 → `standard`(옛 동작) ④ `unknown`으로 — 카드와 `writer_state.json`이 함께 있어도 `check_quality -i <출력 폴더>`(검토 Phase A)가 「document_final.json도 document_draft.json도 없습니다」 FAIL(종료 2)을 내지 않는다. `commands/techdoc-write.md`의 `# TODO` 병합 절을 지우고, `/techdoc` Phase 7·8은 `check_quality -i <출력 폴더>`·`render --cards-dir`로, 검토·`/techdoc-rewrite`·`/techdoc-resume`·`/techdoc-enrich`는 카드 꼴 길을 기본으로 하고 옛 standard 원고(`document_draft.json`·`document_final.json`)는 「옛 standard 원고」 분기로 읽기만 한다(새로 쓰지 않음). writer·reviewer 에이전트·`section_write.md`·`card_layout_conventions.md`가 카드 꼴(블록 차례대로 `sec1`부터, 블록 이름은 절 `title`, 「근거·인용」은 `ref_ids`, 개요·종합 분석도 카드)을 적는다. 카드만 있는 폴더의 `export_wiki`는 「아직 지원 안 함 — 웹북(`/techdoc-render --webbook`)을 쓰라」 한 줄과 종료 1(옛 계약). 카드·`writer_state.json` 스키마는 그대로. writer 에이전트 출력 예시 해시 고정(`test_f103_agent_output_schema_unchanged`)을 새 예시로 갱신
- **별첨·카드 메타도 카드 꼴로 — 렌더에서 빠지지 않게(검증 V-62)** — 카드 꼴 폴더에서도 `/techdoc-deepdive`·`/techdoc` Phase 6이 별첨을 쓰고 렌더가 별첨 부에 싣는다: 별첨 = 분할 카드 `cards/A.<번호>.L1_card.json`·`…L2_card.json`(`parent_id` = 별첨 ID, 블록을 차례대로 L1 `sec1`~`sec6`·L2 `sec1`~, `type` `tech_appendix`|`project_appendix`, `source_card_id`) — `render --cards-dir`가 `A.<번호>` 한 장으로 합친다. 옛 standard 원고 폴더는 옛 `appendices/` + `document_draft.json` 병합 분기. 카드 최상위 `meta`(프로젝트 기관·책임자·기간·예산·자금원, 제품 모델·제조사·국가)를 카드 맨 앞 「개요 정보」 절로 모든 형식(웹북·단일 HTML·책 PDF·DOCX·MD·IR)에 싣는다 — `markdown_tree.card_meta_md`·`CARD_META_LABELS`, `RENDERED_CARD_FIELDS`에 `meta`(알려진 키만 한국어 이름으로 — 모르는 키는 싣지 않고 렌더 보고가 「실리지 않은 meta 키 n개」로 알림, 분할 카드는 meta가 있는 첫 조각 것만 한 번 싣고 뒤 조각 meta가 다르면 알림, 옛 경로 `sections.meta`와 겹치지 않음). 카드·별첨 지시문(`tech_card`·`project_card`·`product_card`·`appendix_tech`·`appendix_project`·`section_write`·`section_revise`·`section_analysis`·`edit_rules`)의 출력 형식을 같은 카드 꼴(블록 → `sec1`~ 절 표, 「근거·인용」 → `references_used`)로 맞추고, 지시문·에이전트 안 카드 예시 JSON을 카드 스키마로 검증하는 시험을 더함. autopilot 디스크 스캔은 `render/ir/book.json`·`render/webbook/index.html`도 렌더 끝으로 본다. `/techdoc-render` 단일 파일 렌더 예시·설명은 `--cards-dir` 기본
- **지시문 예시대로 쓴 캡션이 qc에 막힘(검증 V-54)** — 지시문 예시대로 쓴 캡션이 qc V6(캡션 결손)·V12(결번) 막음을 내지 않는다. `card_layout_conventions.md`의 예시를 `"caption": "그림 1.1-1. 관수 제어 흐름"`으로 고치고 「정본 캡션 꼴」 절(`**표 1.1-1.** 제목` — 굵게 안에 번호와 마침표, 번호 `<카드 id>-<카드 안 순번>` 카드마다 1부터, 본문에서 번호로 부르지 않으면 V6 「부르지 않음」)을 더함. `edit_rules.md`의 `[그림 1.2]` 꼴·`techdoc-render.md`의 `*캡션*` 줄 안내도 같은 꼴로. `check_prompts`에 새 검사 `caption_examples` — 지시문·에이전트·명령·공통 규약 문서의 캡션 예시(백틱·코드 블록 속 「그림 …」「표 …」 줄 — 「[그림 1.2] …」「<표 1> …」「그림 1.1-1: …」 같은 정본 밖 꼴 포함, JSON `"caption"` 값)가 `is_caption_line`·V6 판독·V17 규약·V12 번호 체계를 지키지 않으면 종료 1
- **캡션 번호를 범위 표기로 오검출(검증 V-77 일부 — 캡션 번호)** — V94 NT-02(범위는 물결표)가 「표 1.1-1 개요」「그림 2-2 원격…」 같은 도표 번호를 범위로 잡지 않는다 — 규칙이 앞의 종류 낱말까지 함께 찾고 번호 뒤에 빈칸이 있을 때만 `unless`로 놓아 준다(「그림 2-3개」 같은 도표 개수 범위, 「지표 3-5개」처럼 낱말 속 「표」는 계속 잡힘). 본문 「2019-2021년」 같은 진짜 범위는 그대로 잡힌다. V-77의 분량 문구·목록 비율 경고는 이 판 다른 태스크

### Fixed (v1.12.1 — qc 검출 빈틈, 경고 수준)

- **도표 설명의 안내 틀·값 옮김, 풀지 않은 약어, 독자 글의 「카드」를 qc가 못 잡음(검증 V-55·V-56·V-57 — 경고 수준)** — qc 보고가 도표 설명이 짜임·값을 되읊는 곳, 처음 나온 자리에서 풀지 않은 영문 약어, 독자 글에 남은 「카드」·내부 id 제목을 잡아 작성자가 고칠 자리를 안다(수준은 경고 — 막지 않음). ① V95: 설명 묶음이 모두 배치 문장일 때의 판정은 그대로 두고, 문장 판정을 더함 — 안내 틀 문장(「표 X는 …을 정리한·모은·묶은·짝지은 것이다」「…을 견준다」「…조건이다」, 사전 `caption_layout_words.json` 새 목록 `template`)과 값 옮김 문장(소수·두 자리 이상 수치 — 연도 제외 — 가운데 캡션에 붙은 도표 안 값과 같은 것이 둘 이상, 도표 밖 값 없음, 해석 표지 없음)을 문장마다 지적. 판단 표지(사전 새 목록 `judgement` — 원인·효과·뜻·시사·가능성·당위·조건)나 결론 연결어가 든 문장, 「…다는/라는 결과다」 같은 내용절 문장은 도표에 없는 판단이라 잡지 않음. 수치 비교(숫자+%·「보다 높」·「가장 크」)는 해석 표지에서 뺌. 웹북 쪽은 `<table>`·`<pre>`·`<svg>` 글을 값 대조에 씀. ② V64: 약어 규약 설정(`extra.terms.abbr_rule_sentence`)이 없으면 범용 규칙 — 장(렌더 트리) 또는 카드 꼴 원고의 장(카드 id 첫 마디) 안 첫 산문 등장의 영문 대문자 약어에 괄호 풀이(앞 또는 뒤)·「주:」 풀이가 없으면 「선언 없음 — 범용 규칙」 알림 지적(행은 경고로 낮춤, 표 행은 보지 않음). 단위·화학식·로마 숫자는 새 사전 `bundles/core/dicts/abbr_generic.json`. 규약 설정이 있는 문서는 막음 그대로, 설정은 있는데 문서에 규약 문장이 없으면 검사하지 않음(시리즈 층 관례 — 시리즈 차분 회귀 원본 건수 유지). 제품·상표 이름은 층 사전 `skip`으로 덜어 냄. `gates.yaml` V64 `inputs: [tree, cards]`. ③ V87: 「카드」가 수식어·차례 말·id와 붙은 꼴(「각 카드」「첫 카드는」「카드마다」「카드 C1.1」「C2.2 카드」 — 「카드뉴스」「신용카드」「SD 카드」는 아님, `card_word`)과 내부 id 제목(「C1 종합 분석」 — 머리가 영문 대문자인 id만, 숫자만인 절 번호는 아님, 렌더러 머리 「<id> — 」는 걷음, `id_title`)을 알림 지적으로. 렌더 트리가 없는 카드 꼴 원고는 카드 본문 절·렌더되는 카드 칸·카드와 절 제목도 읽고, 그 자리 지적은 꼴과 무관하게 알림 지적(처음 읽는 자리 — 경고로 시작). 게이트 수(107)·수준 그대로. 시험 `tests/test_qc_gaps_v55_v57.py`, 고정물 `qc_pin_k4.json`의 V64·V87 판정 no-target → pass(카드를 읽게 되어 지적 0)

### Fixed (v1.12.1 — 작은 다듬기 ㄱ: 안내·도구)

틀린 카드 id·승인 전 덱 토큰 조회·qc 막음에 「무엇이 틀렸고 다음에 무엇을 치나」가 한국어로 나오고, qc 보고가 앞 단계 보고를 덮지 않으며, MD 참고문헌에도 발췌가 실린다.

- **없는 카드 id에 영어 한 줄뿐(검증 V-21)** — `/techdoc-rewrite`가 없는 id에 「카드 9.9.9 없음 — 있는 id: 1.1, 1.2, …(앞 10개, 넘치면 「외 n개」), 다음: /techdoc-rewrite 1.1」을 알리고 멈춘다. 새 `card_layout.known_card_ids`·`card_id_problem`, CLI `python -m scripts.card_layout check-id --doc 출력폴더 카드id`(종료 0 있음 · 1 없음) — 카드 꼴(`cards/*_card.json`)과 옛 standard 원고(`writer_state.json` 섹션 카드·별첨) 모두. 명령 문서에 두 갈래 공통 0-1 단계.
- **qc V8 막음에 자리·고칠 길 없음, 긴 게이트 id가 이름과 붙음(검증 V-24)** — V8 지적 글에 부른 자리(「카드 2.1」·「원고 <렌더 트리 경로>」, 셋 넘으면 「외 n곳」)와 고칠 길(KeyRef에 더하거나 인용 번호를 고침 · 고아는 인용하거나 목록에서 뺌)을 싣는다 — 위치 키(`loc` = REF id)는 그대로라 면제 설정이 그대로 맞는다. 사람용 표의 ID 칸 폭을 가장 긴 게이트 id + 2로(짧으면 옛 8). `tech_card_block_fill` 지적에 빈 블록이 있는 카드 id와 빈 블록 이름(앞 10장).
- **기획 승인 전 덱 `show-token`이 「콘티 없음」만(검증 V-25)** — 기획 게이트가 막혀 있으면 콘티 유무보다 먼저 「기획 승인이 먼저 — <까닭>」과 `다음:` 승인 안내 줄(`approve_next_command`)을 내고 기획 게이트 종료 코드로 멈춘다.
- **데모 품질 단계의 낮은 점수 풀이 없음(검증 V-27)** — `/techdoc-demo` 품질 단계 뒤 「데모 원고는 짧아 지표가 낮은 것이 정상」 한 줄을 전한다(종료 코드는 그대로).
- **인터뷰 답 표지 줄을 「읽지 않은 줄」로 알림(검증 V-28)** — 기획서 파서가 「사용자 답(YYYY-MM-DD)」으로 시작하는 줄(목록 꼴·「— 명령 인자」·「: 「인용」」 포함)을 출처 표지로 보고 알리지 않는다.
- **MD 참고문헌에만 발췌 없음(검증 V-37)** — `CiteIndex.references_md`가 항목 아래 「- 발췌: …」 줄을 웹북·DOCX와 같은 전문으로 싣는다(자르지 않음, 여러 줄은 들여 써 같은 항목 안, 속의 문헌 번호는 독자 표기).
- **쿼리스트링만 다른 보도자료를 URL 중복 100점으로(검증 V-85)** — `dedupe_keyref`의 URL 대조 키가 쿼리스트링을 남긴다(추적 인자 `utm_*`·`fbclid`·`gclid`만 빼고 인자 정렬, 프로토콜·`www`·끝 슬래시·`#`은 그대로 무시). 새 `dedupe_keyref.url_key`. `merge_research`의 중복 제거는 바꾸지 않음.
- **본 qc가 기획 단계 qc 보고를 덮어씀(검증 V-86)** — 원고 없는 기획 단계(V101~V103만 판정)의 기본 보고 이름을 `qc_report.plan.json`으로 — 본 qc는 그대로 `qc_report.json`. `--json`을 주면 그 경로. `--recurring`은 둘 다 읽는다(`qc_report*.json`).
- **KeyRef 스키마 예시 판이 상수와 다름(검증 V-87 일부)** — `prompts/keyref_schema.md`·researcher 에이전트 KeyRef 예시의 `schema_version`을 `SCHEMA_VERSION`(0.2.0)과 같게. 연도 미상 원문 자리는 v1.13.
- **검증 F3 재검토 사소 넷** — ① `/techdoc-autopilot-stop`·`-status`가 새 `python -m scripts.autopilot.control stop|status --doc 출력폴더`를 부른다: 출력 폴더가 플러그인 설치 폴더 안이면 아무것도 쓰지 않고 종료 4(`plugin_output_problem`), 출력 폴더 없음은 종료 1(셸 `touch`·`$PWD` 대체값 없앰) ② `parse_approve_args`가 `--doc` 값의 역슬래시를 글자 그대로 둔다(Windows·UNC 경로, `shlex` 대신 따옴표 덩이 읽기) ③ `render.py` 웹북 주석을 사실대로(pdf와 함께면 PDF는 `webbook_print/`) ④ `qc --selftest`는 플러그인 폴더 거부보다 먼저(파일을 쓰지 않으므로). 시험 `tests/test_v1121_usability.py`.

### Fixed (v1.12.1 — 작은 다듬기 ㄴ: 덱·차트·렌더)

연대표 눈금이 정수 연도이고 값 라벨이 원고 자릿수 그대로며, 덱 설계 표 칸 수가 틀리면 어느 장·몇 행인지 알리고, 본문 「그림·표 N-N」이 그 도표로 가는 링크가 된다.

- **연대표 소수 연도 눈금·값 라벨 자릿수 바뀜(검증 V-59)** — `timeline` 차트는 행의 시작·끝이 모두 정수이고 저자 `ticks`가 없으면 정수 간격 눈금(1·2·5×10ⁿ, 구간 5등분 대신 — `charts._int_ticks`). 값 라벨은 ```chart 펜스 JSON에 적힌 글자 그대로(`112.0`·`98.50` — 실수를 원고 글자와 함께 읽는 `_SrcFloat`, 눈금 등 셈한 값은 옛 꼴). 덱(설계 YAML) 차트는 그대로. 차트 해시 고정 시험은 `timeline` 하나만 바뀜(0~3 축 눈금이 0·1·2·3으로).
- **덱 표 행 칸 수가 머리와 다르면 IndexError로 죽음(검증 V-61)** — 설계 읽기(`deck.spec.load_spec`)가 T4 `table`과 시각 요소 `kind: table`의 행마다 칸 수를 머리와 대조해 `DeckSpecError("<파일> [장 <id>] 표 <n>행 칸 <k> ≠ 머리 <m> — …")`, `deck_build`는 그 한 줄과 설계 파일 오류 종료 4(문서의 종료 코드 규약 그대로). 새 `spec.table_shape_problem`.
- **덱 시안 숫자를 qc가 안 봄(검증 V-78)** — `qc --deck-draft <render/deck/draft/deck.json 또는 그 폴더>`면 V96~V98이 정식 덱 대신 시안을 본다(보고 경고 줄 「덱 대상: 시안 …」). 시안이 없으면 종료 4.
- **본문 도표 참조가 링크가 아님, 참고문헌에서 돌아갈 길 없음(검증 V-79)** — 웹북에서 캡션(`p.caption`·차트 `figcaption`)에 앵커 id(`fig-1.1-1`·`tbl-1.1-1` — 캡션 판정 `caption_head`와 같은 번호)를 달고, 본문의 「그림 1.1-1」「표 1.1-1」을 같은 쪽·다른 쪽 그 캡션으로 잇는다(`<a class="figref">` — 캡션이 없는 번호·링크·코드·제목·캡션·mermaid 속 글은 그대로, 「지표 1-1」 같은 낱말 속 「표」는 아님). 문헌마다 책에서 처음 인용한 링크에 `id="cite-<문헌 앵커>"`를 달고 참고문헌 항목에 「본문으로」(`a.cite-back`, 인쇄 CSS에서는 숨김). 새 `webbook_md2html.caption_key`·`anchor_captions`·`link_figure_refs`, `CiteIndex.references_html(back=)`. 단일 HTML·DOCX는 그대로.
- **참고문헌의 「본문으로」가 본문이 아닌 참고문헌 목록 쪽으로 감(검증 V-79 후속, M3 회귀)** — 원고 트리에 참고문헌 md가 있으면 그 쪽이 첫 인용 자리로 잡혀 「본문으로」가 같은 목록으로 돌아가던 것을, 이제 본문 쪽에서 처음 인용한 자리로 보낸다. 참고문헌 목록 쪽(파일 이름에 「참고문헌」 — qc의 참고문헌 md 판정과 같은 규칙)은 건너뛰고, 본문에서 인용하지 않은 문헌에는 「본문으로」를 달지 않는다.
- **틀이 요구한 목록 블록에 목록 비율 경고(검증 V-77 일부 — 목록 비율)** — `PLG-FG-high_list_ratio`(와 `check_quality` 서식 게이트)가 절 제목에 「장단점」「근거·인용」「근거 목록」「인용 목록」이 든 블록을 셈에서 뺀다(`format_metrics.LIST_REQUIRED_BLOCKS`·`list_required_keys`, `measure_format(list_exempt=)`). 설명형 블록의 목록 과다는 그대로 잡는다.
- **웹 덱 강조 막대가 막대 두 종류에서만(검증 F4 재검토 사소 ①)** — `highlight`를 누적(`stacked`·`stacked_bar`)·선(`line`, 첫 계열 점 표지)에서도 PPTX와 같은 점에 칠한다. 도넛은 PPTX도 조각마다 범주색이라 둘 다 칠하지 않는다.
- **qc가 로마 숫자 장 `I.1`을 별첨으로 셈** — `card_id.parse_card_id_parts`가 번호 꼴 설정이 없어도 렌더 라우팅 기본 규칙과 같은 판정(`routing_config.roman_chapter` — I·V·X 머리 + 점 + 숫자)이면 본문으로. `C.1`·`D1.L2`·`I-1`은 별첨 그대로.
- **`render -i document_final.json`이 결론·핵심요약을 빠뜨림** — standard 경로(Document → IR)도 원고 JSON의 카드 `conclusion`·`quick_summary`(한 줄 정리·요점 포함)를 카드 경로와 같게 싣고, 렌더에 실리지 않는 칸(모델이 읽지 않는 최상위 칸·`quick_summary` 하위·별첨 `org_chart` 등)을 「경고: 렌더에 실리지 않은 칸」으로 알린다(F1 V-04와 같은 규칙). 새 `document_ir.document_field_report`, `document_cards(raw=)`·`build_ir_from_document(raw=)`. 시험 `tests/test_v1121_deck_chart.py`.

### Added (v1.12.1 — 새 프로젝트 만들기)

새 프로젝트가 처음부터 플러그인 규약(설정·기획서·공통 규율 참조)을 갖추고, 사용자는 명령 하나 뒤 `/techdoc-plan`으로 시작한다.

- **`/techdoc-new <상위 폴더>/<이름> [--kind tech_report|methodology] [--title "제목"] [--dry-run]`** (사용자 요청 2026-12-03, 결정 E40) — 새 `scripts/new_project.py`(Layer 4, LLM 0회)가 `CLAUDE.md`(제목·문서 종류 설명·「프로젝트 고유 사항」 자리·가장 가까운 상위 `CLAUDE.md`의 상대 경로 참조 한 줄 — 없으면 줄 없음)·`techdoc.project.yaml`(`schema`·`kind`·`paths` — qc `find_output_dir`가 바로 찾음)·`output/plan/기획서.md`(기획서 틀, 제목만 채움)를 만든다. 틀 `bundles/core/project/`(`CLAUDE.md.tmpl`·`techdoc.project.yaml.tmpl`), 문서 종류는 `bundles/kinds/`에 있는 것만. 절대 경로만, 플러그인 설치 폴더 안은 거부(종료 4), 폴더가 이미 있으면 무엇이 있는지 알리고 아무것도 쓰지 않음(종료 1). 끝 안내 — 그 폴더의 새 세션에서 칠 `/techdoc-plan "제목" -o "…/output"`, 상위에 `plugin_findings.md`가 있으면 그 경로. 일일로그·findings는 쓰지 않는다. 슬래시 명령 24 → 25종. 시험 `tests/test_new_project.py`(임시 폴더만).

## [1.12.0] — 2026-12-02

이 판의 줄기: **기획 우선 게이트**(`/techdoc-plan` → 사용자 `/techdoc-plan-approve` 뒤에만 조사·작성·렌더) · **발표자료**(`/techdoc-deck`·콘티 승인 `/techdoc-deck-approve`, 웹 덱·PPTX) · **중간 표현 IR 렌더**(웹북·단일파일 HTML·책 조판 PDF·DOCX·MD가 같은 IR에서, 저자-연도 인용) · **디자인 토큰**(값은 토큰 파일에만) · **원칙 주입·P0 최우선 규칙** · **규칙 기록 꼴과 헌장** · 게이트 90 → 107종. 슬래시 명령 20 → 24종(`/techdoc-plan`·`/techdoc-plan-approve`·`/techdoc-deck`·`/techdoc-deck-approve`). 수준별 판(일반용·요약본)은 **다음 판에서 제공 예정** — 이 판은 원본(전문가용)만 만든다.

### Fixed (발행 전 전문가 검증 F1 — 내용 누락·개인 경로·메타·라우팅)

- **결론·한 줄 정리·요점 칸 누락(검증 V-04·V-08)** — 카드 `conclusion`(목록 → 항목, 문자열 → 문단)을 카드 끝 「결론」 절로, `quick_summary.one_sentence`를 핵심요약 상자 첫 줄로, `key_points`를 상자 「요점」 목록으로 싣는다(분할 카드는 조각마다). 장 md 한 함수(`markdown_tree`)를 고쳐 트리·IR·웹북·단일 HTML·책 PDF·DOCX·MD가 함께 고쳐짐. `RENDERED_CARD_FIELDS`에 칸을 더해 qc V21·V87 판정이 따라온다(실리는 폐지 칸 지적은 이제 판정). 렌더하지 않는 칸은 명시 목록 `CARD_META_FIELDS`(식별·점검)·`CARD_NOTE_FIELDS`(작성 메모 — `scope_note`·`split_summary` 등)로 정하고, 카드 경로 렌더마다 「렌더에서 뺀 작성 메모 칸 N장」 알림과 목록 밖 칸의 「실리지 않은 칸」 경고를 낸다(`card_field_report` — 숫자·참거짓 칸은 세지 않음). 여러 줄 항목은 들여 쓴 이어지는 줄로, 사전 항목은 `text`·`body`·`summary` 칸(없으면 JSON 글)으로 싣는다. 렌더러가 내는 구조 표제 「결론」은 qc V88(같은 틀 되풀이)이 설정과 무관하게 늘 허용한다(`markdown_tree.RENDERER_HEADINGS`). 시험 `tests/test_verify_f1_content_privacy.py` `test_v04_*`·`test_v08_*`.
- **PDF에 로컬 절대 경로 링크(검증 V-05)** — 책 PDF 조립이 독자 링크 `<a href>`가 가리키는 로컬 파일(첨부 내려받기 등)을 `file:///<사용자 폴더>/…`로 바꿔 PDF 링크로 굳히던 것을 막는다: 링크를 떼고 글은 남기며 `pdf_report`에 「PDF에서 뗀 로컬 파일 링크 N」(웹북 기준 상대 경로). 완성 PDF에 `file:`·Launch·GoToR 링크가 남으면 점검 실패(`local_links`, 원본·배포본을 만들지 않음). 출력 폴더가 달라도 PDF 바이트가 같다. DOCX도 떼는 상대 링크를 「DOCX에서 뗀 상대 링크 N」으로 알린다(`DocxReport.dropped_links`). 시험 `test_v05_*`·`test_x12_*`.
- **가짜 메타 날짜·빈 지은이(검증 V-13)** — 원천 해시로 2000~2025년 임의 시각을 만들던 `pdf_book.fixed_timestamp`·`fixed_pdf_date`·`docx_ir.fixed_datetime`을 없앰. 새 `techdoc_core/render/docmeta.py`: 날짜 = `SOURCE_DATE_EPOCH` → 표지 설계(`--cover`) `date`(적힌 정밀도대로 — PDF `D:2026`·`D:202611`) → 기획 승인일(문서 폴더와 그 위 두 단계의 `plan/approval.json`, 보고 줄에 「기획 승인일」로 밝힘) → 없으면 날짜 칸 없음(DOCX는 시각 칸을 지우고 zip 시각 1980-01-01), 지은이 = 표지 `authors` → `institutions`(`--institutions`가 앞섬). render가 「문서 정보: 날짜 … · 지은이 …」 줄을 낸다. 결정성 유지. 시험 `test_v13_*`, `test_pdf_metadata_deterministic` 갱신.
- **로마 숫자 본문 장이 별첨으로(검증 V-07)** — 기본 라우팅 본문 규칙에 로마 숫자 장(`I.1`~`IV.19` — I·V·X만, 점과 숫자가 이어질 때)과 숫자로 시작해 글자가 낀 id(`2.1a`·`3.A.1`)를 더하고, 정렬 키가 로마 숫자 머리를 값으로 읽는다(I < II < IV), `series_key_of("II.10")` = `II`. 별첨 꼴(`A-1`·`C-1`·`D1.L2`·`C1-2`·`C.1`·`I-1`)과 기존 id 꼴의 분류·정렬은 그대로. 시험 `test_v07_*`.

### Fixed (발행 전 전문가 검증 F2 — 책 PDF 전체 축소·돌린 순서도 글 잘림·배포 문)

- **표 하나 때문에 책 전체가 줄어 찍힘(검증 V-01)** — 인쇄 CSS의 인용 `white-space:nowrap`이 인용이 많은 표 칸의 최소 폭을 키워 표가 판면보다 넓어지고 Chromium이 문서 전체를 최대 1.5배 줄여 찍던 것(본문 10.5pt → 7~8pt, 넘는 몫은 잘림)을 고친다: 인용 줄바꿈 허용, 표 칸 `overflow-wrap:break-word`(최소 폭 계산에서 낱말을 쪼개지 않음). 그래도 판면보다 넓은 표는 1회차 실측(`_TABLE_JS`·새 `measure.place_tables`)으로 그 표만 제 캡션과 함께(앞 캡션이 그 표의 것, 뒤 캡션은 앞 캡션이 없고 다음 표의 앞 캡션이 아닐 때만) 90° 돌린 한 쪽에 두고, 돌려도 한 쪽에 안 들어가면(행이 많음) 그 표만 칸 안 끊기를 허용하고 경고(`pdf_report.tables_rotated`·`tables_wrapped`) — 책 전체를 줄이거나 내용을 자르지 않는다. 넘침 점검(P01)이 판면보다 넓은 가장 바깥 요소마다 쪽·선택자·폭을 지목한다(예전 「html 쪽 폭 초과」 한 줄 → `kind: wide|clip|page`, 축소 배율 줄). 시험 `tests/test_pdf_book_f2.py` `test_v01_*`.
- **90° 돌린 순서도의 마디 글 잘림(검증 V-02)** — 실측 배치 `rotate90` 그림을 처음부터 돌린 상자 안에서 그려 mermaid가 HTML 마디 글 크기를 폭·높이 뒤바뀐 값으로 재던 것을 고친다: 그림 상자에는 `data-td-rot`만 달고 부트가 도표·수식·글꼴을 다 그린 뒤 돌림 클래스를 붙인다(넓은 표 돌림도 같은 길). 마지막 인쇄에서도 foreignObject 안 글 상자가 상자보다 크면 「잘린 그림 글」(`figures_clipped`, 배포 막음). 시험 `test_v02_*`.
- **점검 지적 하나로 원본·배포본 모두 미생성(검증 V-03) — 종료 코드가 바뀐다** — PDF 점검 지적을 셋으로 나눈다(`PdfReport.blocking()`·`failures()`·`warnings()`). **배포 막음**(독자 사본이 틀림: 잘린 글·판면보다 넓은 요소·잘린 그림 글·못 그린 도표·두 쪽에 걸친 그림·로컬 파일 링크, 그리고 배포본 점검 `check_release` 어긋남) → `--release`여도 **원본은 늘 만들고**(`원본/`·`pdf_report.json`) 배포본만 만들지 않으며 종료 1, 지적마다 무엇·어디·고칠 길을 stderr로. **실패**(공개 규칙 Q8-064 그림 글자 하한 미달, `--allow-small-figures` 없이) → 종료 1이지만 배포본은 만든다. **경고**(합성 기울임 P21·Type3·장 시작 면·제목 메타·그림 글꼴·넓은 표 칸 안 끊기) → 원본·배포본을 만들고 **종료 0**(qc 「경고」와 같은 뜻 — 예전에는 종료 1). `release_report.json`에 `blocking`·`failures`(Q8-064 실패 — 경고와 섞지 않음)·`warnings`·`pdf_report`(경로)·`qc_report`(카드 폴더 위나 출력 폴더의 `qc_report.json`, 없으면 「qc 보고 없음」 경고)·`stale_distribution`(막힌 빌드에서 남은 이전 배포본 — 지우지 않고 알림)을 싣는다. `make_releases(distribution=, blocked=)`. 시험 `test_v03_*`, `test_cli_notice_when_pdf_problems_skip_release` 갱신.
- **Type3 글꼴의 쪽·글자 미보고(검증 V-60)와 그 원인** — `inspect_pdf`가 Type3로 박힌 글자의 쪽·글자·유니코드 값(`type3_chars`)을 내고 보고 줄·경고에 처방(글꼴 설치·`print.font.symbol`에 더하기, 안 되면 원고에서 ㎡ → m²)을 붙인다. 원인 고침: 본문 글꼴(Pretendard)이 ≡·ⓟ·└·㎡·㎏ 같은 기호를 Type3로 박고, 굵은 글의 대체 기호(▸)는 흉내 굵기로 Type3가 되던 것 — 새 토큰 **`print.font.symbol`**(기호 글꼴 차례 「가족 이름|PostScript 이름」: 맑은 고딕·Apple SD Gothic Neo·나눔고딕·Segoe UI Symbol·Apple Symbols·Noto Sans Symbols 2·DejaVu Sans)로 화살표·수학 기호·원 숫자·괘선·도형·CJK 단위·한자 범위에만 `@font-face`(`local()`에 가족 이름·「<가족> Regular」·PS 이름, 굵은 면은 굵은 이름 뒤 보통 꼴 — 흉내 굵기 없음)를 걸어 인쇄 글꼴 앞에 붙인다(`symbol_font_css`·`symbol_local_names`, 그림 글꼴 점검은 이 면을 빼고 비교). Type3 0은 Windows에서 실측, 다른 OS는 남으면 보고가 쪽·글자·처방을 낸다. 인쇄에만 걸므로 이 범위 글자는 웹북과 꼴이 조금 다를 수 있다. 시험 `test_v60_*`·`test_type3_symbols_embedded_or_named`.
- **수식 안 한글의 합성 기울임(P21)** — MathJax가 수식 글꼴에 없는 한글 식별자를 serif 기울임 글로 찍어 합성 기울임이 되던 것: 인쇄 CSS에서 그 글을 본문 글꼴 바로 선 꼴로, 그리고 인쇄 본문 `font-synthesis-style:none`(기울임 꼴이 없는 글꼴은 흉내 내지 않음). 시험 `test_p21_mathjax_hangul_not_skewed`.

### Fixed (발행 전 전문가 검증 F3 — 사용 흐름: 경로·승인 안내·qc 찾기·오류·웹북·문서)

- **산출물이 플러그인 폴더에 생김·`No module named scripts`(검증 V-06·V-14)** — 명령 24종에 경로 규약(`<!-- techdoc:paths -->`)을 두고, `python -m scripts.*`가 든 bash 블록마다 `cd "${CLAUDE_PLUGIN_ROOT}"`를 먼저 한다(`/techdoc-update`만 옛 판 폴더를 잡지 않게 `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}"`). 출력 폴더 기본값 `./output` → `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로는 프로젝트 폴더 기준 절대 경로로 바꿔 넘긴다. 에이전트 입력 예시도 `$OUTPUT_DIR`. `/techdoc-doctor`는 플러그인 폴더에서 돌고 출력 점검 기본값이 `$CLAUDE_PROJECT_DIR/output`(`doctor.default_output_dir`). 금지 꼴 검사 `tests/test_command_paths_v06.py`.
- **승인 안내가 바로 칠 수 있는 줄이 아님(검증 V-15·V-26·V-63)** — 기획·콘티 승인 안내를 공용 함수 하나(`plan.gate.approve_next_command`·`approve_ready_lines`)에서 낸다. status·check·show의 `다음:` 줄은 `/techdoc-plan-approve --doc "<절대 경로>"`(토큰 없음 — 기계용 출력), 사용자 전용 `show-token`은 토큰 뒤에 토큰과 `--doc`을 채운 그대로 칠 한 줄(`/techdoc-plan-approve 1a2b3c4d --doc "…"`)을 찍는다(꺾쇠 자리표시·HTML 이스케이프 없음). 개정 안내에도 `--doc`. 승인 스크립트와 사용자 전용 규칙은 그대로. 시험 `tests/test_approval_guidance_f3.py`.
- **없는 `--doc` 폴더를 새 기획으로 안내(검증 V-23)** — 「출력 폴더가 없음 — <절대 경로>」 + 오타 확인 안내(종료 2 그대로).
- **qc가 `output` 이름만 찾음(검증 V-19)** — 설정 `paths:`가 없으면 `<루트>/output` → 루트 자신 → 루트 바로 아래 원고 표지(`plan/기획서.md`·`cards/*_card.json`·`writer_state.json`·`document_*.json` 등)가 있는 폴더 하나(`qc.config.find_output_dir`). 후보가 여럿이면 경고, 못 찾으면 「입력 없음」에 찾아본 폴더를 모두 적는다. 시험 `tests/test_qc_output_dir_v19.py`.
- **없는 입력 파일에 파이썬 추적(검증 V-17)** — `render`가 `--input`·`--cards-dir`·`--from-md`가 없으면 게이트 전에 「오류: 입력 파일 없음 — <절대 경로> (다음 할 일)」 한 줄로 종료 2(없는 경로를 「외부 원고」로 통과시키지 않음). JSON 꼴이 틀린 입력도 경로를 담은 한 줄.
- **기획서 3절 webbook을 조용히 건너뜀(검증 V-18)** — 기획서 3절에서 형식을 정할 때 후보에 `webbook`을 더해(`plan.gate.PLAN_RENDER_CANDIDATES`) 기본 렌더가 다쪽 웹북을 `<출력>/render/webbook/`에 만든다(「OK: 웹북 …」). 단일파일 렌더가 만들지 않는 형식(pptx·web_deck)과 `--legacy`의 웹북은 까닭을 stderr로 알린다. `/techdoc-render`·`/techdoc`에 「완성 원고에서 웹북 → 책 PDF → `--ir` → 덱」 순서. 시험 `tests/test_render_usage_f3.py`(`test_r_plan_render_default_formats_from_plan_i2` 기대 형식 갱신).
- **Windows cp949 콘솔에서 CLI가 죽음(검증 V-39)** — `scripts/__init__.py` 한 곳에서 표준 출력·오류를 UTF-8(errors=replace)로 바꿔 모든 `python -m scripts.*`(`select_design --css`·`parse_toc`·`check_quality`…)에 걸린다. 시험 `tests/test_cli_utf8_v39.py`(cp949 표준 출력 하위 프로세스).
- **F3 리뷰 반영(fix round 1)** — ① 「다음:」 칠 줄에는 명령만(`/techdoc-plan-approve --doc "<절대 경로>"`), 설명은 다음 줄(`approve_note` — 승인·승인 토큰 조회 금지), 승인 명령 입력 분석은 「`--doc` 옵션을 뺀 첫 낱말 = 토큰, 옵션만이면 토큰 없을 때」(`plan.gate.parse_approve_args`와 같음). ② 출력·문서 폴더가 플러그인 설치 폴더(시험 자료 `tests/` 밖) 아래로 풀리면 `plan_gate`·`deck_storyboard`·`qc`는 종료 4, `render`는 종료 2로 거부하고 다음 할 일을 알린다(`qc.config.plugin_output_problem`). doctor는 그 경우 WARN만 남기고 폴더를 만들지 않는다. 명령 문서의 셸 펼침은 `${CLAUDE_PROJECT_DIR:-$PWD}`(cd 전에 잡음 — Bash 도구에서 변수가 빈 것을 실측). ③ webbook·pdf를 함께 만들면 PDF 인쇄용 중립 웹북은 `render/webbook_print/` — 테마 웹북 `render/webbook/`을 덮지 않음. ④ qc 설정이 `output` 이름이 아닌 폴더를 자동으로 고르면 「출력 폴더를 자동으로 찾음 — <경로>」 한 줄. 안내 명령의 `-o`·`--doc` 경로도 따옴표 친 절대 경로.
- **INSTALL.md·USAGE.md가 v1.0.0 그대로(검증 V-16)** — v1.12.0으로 다시 씀: 명령 24종·flat ZIP 하나·`.[pdf,docx,deck]`·doctor 「FAIL 0」 조건·산출물 위치, 기획 → 사용자 승인(그대로 칠 한 줄) → 보고서 → 웹북·책 PDF·IR·덱 흐름, 실제 환경 변수. README 두 곳 부제(v1.12.0)·승인 예시·래퍼 ZIP 절도 맞춤. 시험 `tests/test_install_usage_docs_v16.py`.

### Fixed (발행 전 전문가 검증 F4 — 덱 의미색)

- **덱 의미색이 승인된 기획서 색 지도와 어긋남(검증 V-58)** — 뜻은 테마 강조색이 아니다: `deck.meaning.proposal`(제안·권장)이 테마 강조색을 빌려 `light` 테마에서 파랑으로 그려지던 것을, 테마마다 녹색 계열 새 토큰 `deck.color.positive`(light `#15803d` · premium 잎 녹색 · slate 밝은 녹색 · green은 강조색 그대로)로 고친다. 뜻 「**주의**」(caution, 주황 계열)를 더하고 뜻마다 옅은 면 `deck.meaning.<뜻>_soft` 한 쌍(제안·주의·위험·참고·기존·중립). `roles.yaml meanings`에 주의. 색 칸 이름 한 벌(`spec.TONES`): 한국어 뜻 이름(제안·주의…)·영문 id·원본 색 이름(green = 제안, amber = 주의, red = 위험, blue = 참고, grey = 중립)이 같은 토큰으로 풀리고, 웹(tokens.css의 `.tone-<뜻>` — `spec.tone_css`)과 PPTX가 같은 `spec.tone_tokens` 한 길로 고른다. 색을 적지 않은 칸의 기본 차례는 그대로(뜻 없는 테마 강조색). 차트 `tone`(첫 계열 막대 — 회색 뜻은 차트 회색). 원본 꼴 테마의 `green`은 제안 녹색도 덮는다.
- **T8 글머리·T4 행에 색 칸이 없어 주의 강조가 굵게로만(검증 V-58)** — 설계 파일 공통 필드 **`emphasis`**(강조 한 곳): `{bullet: 번호}`(T1·T2·T8) · `{row|col: 번호}`(T4) · `{lead: true}`(T1·T4·T11) · `{card: 번호}`(T3) · `{takeaway: true}`(본문 장) + 선택 `tone`(뜻). 번호가 범위 밖이거나 그 장에 없는 자리·모르는 뜻은 설계 오류로 멈춘다. 덱 IR 슬라이드에 `emphasis`(있을 때만), qc 강조 수는 자리 하나로 세고 수치 대조·화면 글에서 뺀다(색 칸의 뜻 이름도 화면 글이 아님). 덱 설계 지시문·콘티 지시문·본보기(`samples.yaml` T4 행·T8 글머리)에 쓰는 법.
- **흑백에서 강조가 사라짐(검증 V-58)** — 강조 칸은 뜻 색에 굵게 + 왼쪽 막대(PPTX 도형 이름 `techdoc-emph`)·표 행 왼쪽 굵은 선·열 머리 아래 굵은 선, 색을 적은 회색 아닌 카드·흐름 단계·kpis·교환 상자·T9 카드는 뜻 색 굵은 테두리(2.25pt, 웹 `.hot`). 뜻 색은 테마 넷에서 지면 위 글 4.5:1·막대 3:1 이상(시험이 밝기 대비로 잰다).
- **기획서가 다른 색을 정할 때** — `deck.yaml` `meaning_colors: {제안: '#rrggbb', …}`(뜻 이름 → hex, 옅은 면은 지면 위 12%). 시험 `tests/test_deck_meaning_colors.py`(`test_v58_*`).
- **F4 리뷰 반영(fix round 1) — 뜻 없는 자리에 의미색을 쓰지 않는다** — ① 장식(장 알약·글머리 점·규선 표식·시사점 띠 기본·도식 화살표·매트릭스 「확보」 칸 등)은 새 테마 토큰 **`deck.color.ornament`·`ornament_soft`**(어느 뜻 색과도 겹치지 않는 짙은 회색 — green 테마에서도 「제안」 녹색이 아님)로 그리고, 테마 강조색(`deck.color.accent`)은 덱 본문에서 쓰지 않는다(표지는 그대로). 시사점 띠는 `emphasis: {takeaway: true, tone: …}`일 때만 뜻 색(tone이 없으면 오류·경고 없이 회색 장식 띠 그대로 — 이미 쓴 설계 파일 호환, fix round 2). ② 색을 적지 않은 칸의 기본 차례(`spec.tone_seqs` — 웹·PPTX 같음)는 첫 칸 장식색·나머지 중립(예전: 주의·위험·참고 색을 뜻 없이 돌려 칠함), 교환 도식 기본은 장식색·중립, 차트 계열 기본은 장식색·차트 회색·짙은 회색. 원본 꼴 테마 파일로 그릴 때만 원본 생성기 차례(호환 지문). ③ 차트 `highlight` 막대는 `tone`의 뜻 색(없으면 장식색), 나머지 막대는 차트 회색 — 웹 덱도 이제 강조 막대를 PPTX와 같은 색으로 칠한다. 본보기 대조 시험은 `accent`를 「제안」으로 세지 않고 highlight의 `tone`을 본다(본보기 셋에 `tone: 제안`). 색 칸 `accent`에 경고, 강조 글머리·lead의 막대 높이·줄바꿈을 굵은 글로 잰다, 콘티 지시문에 「강조 칸은 장마다 하나」.

### Fixed (최종 통합 리뷰)

- **배포 ZIP에 데모 자료** — `build_release`가 `tests/fixtures/demo/`(승인된 기획서 fixture)만 싣는다(`tests/` 전체는 아님). ZIP 설치본에서 `/techdoc-demo`가 바로 멈추던 틈을 막고, 데모의 복구 안내(「`--force`로 다시 받기」)를 판 확인·재설치로 바로잡음. 시험 `test_collect_files_ships_demo_fixtures_only_i1`·`test_built_zip_contains_demo_fixtures_i1`.
- **렌더 기본 형식 = 기획서 3절** — `render.py`·`plan_gate check --stage render`가 `--formats`를 받지 않으면 승인된 기획서 3절 매체에 맞는 형식만 만든다(후보 `html,pdf,docx,md` 가운데: webbook → html·docx·md, pdf → pdf·docx·md, 「렌더 형식(기획서 3절에서): …」 줄로 알림). 기획서 없는 원고(legacy·외부)는 예전 기본값 그대로, 직접 준 형식이 3절에 없으면 그대로 막는다. `/techdoc` Phase 8·`/techdoc-render`는 고정 형식을 넘기지 않는다. 새 `plan.gate.plan_render_formats`·`DEFAULT_RENDER_FORMATS`. 시험 `test_r_plan_render_*_i2` 4건.
- **없는 명령으로 보내는 길 닫기** — `/techdoc-deck`에서 `--edition`을 빼고 「수준별 판은 다음 판에서 제공 예정」으로 안내. 기획서 틀 2·15절과 기획 인터뷰는 general·summary를 계획으로 기록만 한다고 알림. `prompts/briefs/edition.md`는 다음 판용으로 표시. 시험 `test_i3_deck_edition_not_offered_in_v112`(옛 `test_r2_deck_from_edition_flag_documented`를 바꿈).
- **제자리 갱신이 남긴 옛 `bundles/core/rules.yaml`** — 본체 폴더에 정본 `rules/`가 있으면 옛 파일을 경고와 함께 읽지 않는다(같은 id로 규칙 로더가 멈추던 경로). `update_plugin.apply_zip`은 설치 기록이 없는 옛 설치본에서도 이 파일을 치운다(`RETIRED_FILES`). 시험 `test_stale_core_rules_yaml_ignored_with_warning_m3`·`test_apply_zip_removes_retired_core_rules_m3`.
- **갱신 뒤 의존성 안내** — `/techdoc-update` 완료 안내와 `/techdoc-doctor` 힌트에 「기본 렌더에 `markdown` 필요 — `pip install -e ".[pdf,docx,deck]"` 또는 `/techdoc-doctor`」.
- 보고 줄의 내부 결정 표기를 걷음(`plan: external — 외부 원고 형식 변환(기획 게이트 밖)`). `ruff check .` 0건(규칙을 끄지 않고 고침, 의도한 글자는 줄 단위 noqa에 이유).

### Added / Changed (v1.12-k6 — 헌장·모순 판정, 결정 E28)

- **헌장 17조** 새 `bundles/core/rules/charter.yaml` — 산출물 헌장 K 8(M0 6·M1 2)·진행 헌장 PR 4(M0 2·M1 2)·운영 헌장 G 5(M0). M0은 이 파일에만. 참고(등급 I) 새 `rules/guidance.yaml`(핵심 규칙 셋 QA-120·세 물음 QA-121). 규칙 파일 머리 주석에 정의 문단·효력 순서(설계 B.2).
- **`principles.md` 생성 블록** — 헌장 블록(정의 문단 + 효력 순서 + K statement, ≤1,500자)·진행 블록(PR)·참고 블록(≤800자)을 새 `techdoc_core/rules/charter.py`가 만들고 `check_prompts --sync-charter`(= `--sync-p0`)가 다시 쓴다. 옛 「판단 우선순위」 두 줄은 효력 순서로(C.5 ③). P0 블록 줄마다 「→ 새 자리」.
- **P0 16 → 새 자리**(설계 부록 1) — P0 id는 새 규칙의 `alias`. 규칙 로더는 P0 id를 가리키는 예외·오탐 판정을 alias 기록 가운데 가장 엄한 등급으로 판정(대응이 없으면 그대로 M0).
- **도표 설명(설계 C.5 ①, 사용자 결정)** — 영역 F `QF-007`(M1, 금지 쪽) 「도표를 설명하는 글은 도표의 짜임·읽는 법·값을 글로 옮기지 않는다.」 · `QF-008`(MAY) · `QF-009`(S). `Q7-030b`(설명 차례) 물러남(replaced_by QF-007). P0-11은 금지 쪽으로 셋을 가리킴. 카드·별첨·enrich·기획·디자인 검토·작성/덱/판 틀 지시문의 복사 문단을 같은 뜻으로. **V95**는 QF-007의 점검 쪽(`rules: [QF-007]`), 메시지를 「짜임·배치를 옮긴」 쪽으로 — 판정 동작 그대로. 「설명 없음」을 잡는 게이트·점검 항목은 두지 않음.
- **30% 조항 삭제(C.5 ②)** — `citation_rules.md`·`no_ai_inference.md`·카드 점검표의 「AI 추정 표현 30% 이하」 → 「근거 REF·가정 표지·유도 표기 없는 추정 표현은 쓰지 않는다」. 새 시범 계수 `check_quality` 지표 `unsupported_estimate_count`(지표만 — 옛 비율 게이트 판정은 그대로).
- **reviewer 사실 추가(C.5 ⑥, QD-107)** — 내용 보완 검토에서만, 지적에 `adds_fact: true` + `checked ∈ {원문, 초록}` + `locator`. 새 `techdoc_core/rules/review_facts.py` + `review_rules --check-facts <검토 JSON> --doc <out> [--stage review|enrich|edition|deck|design]`(막으면 종료 1, 파생 단계·디자인 검토의 사실 추가는 모두 막음). `/techdoc-review`가 보완 대상 고르기 전에 돌림. reviewer 출력 예시 꼴 바뀜.
- **덱 본체 규칙(C.5 ④·D.7)** — 새 `rules/DP.yaml`(DP-01~19 S + P0-16 덱 규칙 DP-03·DP-20~23 M1, `scope.deliverables: [PPTX, 웹 덱]`). DP-02 헤드라인 꼴은 설정값 `deck.headline_form`(본체 결론형). 새 `bundles/core/tokens_rules.yaml`(규칙 설정값 토큰, CSS로 나가지 않음).
- **첫 풀이 단위(설계 C.5 ⑧)** — 첫 풀이 단위 `tok.terms.first_gloss_unit`(본체 장)·정착 약어 `tok.terms.no_gloss_list`, `abbreviation_rules.md`·`terminology_rules.md`·`review_consistency.md`의 「카드 내 첫 등장」을 바꿈.
- **설계 D.5 이름 규칙** — QA-101·103·110 · QB-101·102 · QC-101~107 · QD-101·103·104·106~109 · QE-103·104·110~117·119 · QF-007~013 · QG-101~109 · W-301~304·310~314(설계 자리표시 W-201~214 — 아래 층이 W-2xx를 써서 3xx). 기존 id 우선: QD-102=Q1-025·QD-105=Q1-033·QA-102=Q2-016·QE-101=Q5-055·QE-102=Q5-004(trial → active). 디자인·조판·덱 실측 M1은 사용자 결정의 결정된 경고(`enforcement.decided`, 설계 C.5 ⑨). 디자인 확정 위임은 W-312(설계 C.5 ⑩), E24와 층 승인 문의 관계는 PR-02 history·W-313(설계 C.5 ⑤). 공개 규칙·지시문에는 비공개 결정 번호를 쓰지 않는다(연결은 비공개 provenance). 본체 영역 M1 60(헌장 밖).
- 새 `techdoc_core/rules/wording.py`(문구 lint L10~L12). 테스트 `tests/test_charter_k6.py`(`test_charter_size_limits`·`test_charter_passes_L10_L11_L12`·`test_every_p0_mapped`·`test_c4_no_ratio_allowance`·`test_checked_only_original_or_abstract`·`test_qf007_must_not_no_explain_required`·`test_deck_rules_core_scoped`·`test_no_prompt_requires_figure_explanation`·`test_adds_fact_needs_locator`·`test_adds_fact_number_in_ref_excerpt`·`test_derived_reviews_no_fact_addition` 외).

### Changed (v1.12-k5 — 본체 규칙 정본 이전, 결정 E28)

- **본체 규칙 정본 자리 이동** — 생성물 `bundles/core/rules.yaml`(시리즈 대장 → `bundle_split --public-out`)을 없애고 손 정본 `bundles/core/rules/<영역>.yaml`(규칙 기록 꼴 `techdoc-rule/2`, 영역 A·B·C·D·E·F·G·I·J·W)로 옮김. id 297 그대로·문구 그대로(`ea7ef16` 손 수정 반영본이 출발점), 옛 Q 영역은 `legacy_area`로 남음. 공개 `status`(편별 적용 상태)·`edition`(문구 바꿈 표시)은 걷음. 등급은 기본 S, M1 후보 17건은 `level: M1` + `lifecycle: trial`(사용자 일괄 수락 전 — `history.decided_by: agent`). 출력·디자인 판정은 새 칸 `design_class`(근거 한 줄은 `rationale`). 게이트 동작 불변(qc 지적 집합 고정 시험 그대로).
- **새 `techdoc_core/rules/legacy_view.py`** — 규칙 기록 ↔ 옛 규칙 명세 행(enforce ↔ check·achieve, 왕복 손실 0·차례 보존). `load_rule_specs`가 층 폴더 `rules/*.yaml`도 옛 행으로 비춰 읽어 `review_rules`·교정기 대응이 그대로 돈다(`new_form=False`는 규칙 층 로더 몫). `RuleSpec.status` 기본값 빈 값.
- **`bundle_split --public-out` 거부**(종료 2) — 본체 공개판을 다시 만들면 손 정본이 되돌아간다(원장 VL-0001 시정). 비공개 묶음·층 분할 보고는 그대로.
- 테스트 `tests/test_core_rules_k5.py`(`test_core_rules_not_generated`·`test_generated_files_match_source`·`test_all_297_ids_preserved`·`test_no_private_fields_public`·`test_m1_trial_records_complete`·옛 꼴 보기 왕복 2종) + id 목록 `tests/data/core_rule_ids_k5.txt`. 옛 `rules.yaml`을 읽던 시험 5개는 옛 꼴 보기로.

### Added (v1.12-k4 — 규칙 기록 꼴·층 로더, 결정 E28)

- **새 `techdoc_core/rules/`**(`schema`·`loader`·`status`·`exceptions`) — 규칙 기록 꼴 `techdoc-rule/2`(등급 M0·M1·S·MAY·I, `effective{since,grace_until}`·`lifecycle.promote_when`(trial만)·`enforcement.plan{task,due}`·`decided`(사용자만)·`allowed_when`·`examples{bad,good}`, 극성은 statement 종결에서 계산) · id 접두 레지스트리(기존 P-·Q1~Q9-·W-·DP-·P0- 유지 + K-·PR-·G-·QA~QJ-·층 머리글자 T-·D-·S-·X-, 옛 `RuleSpec`은 레지스트리의 옛 꼴 갈래를 씀) · 층 로더(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트 `rules/*.yaml`, I는 `guidance.yaml`에만, 옛 `rules.yaml`·`principles.yaml`은 「옛 꼴」 경고와 함께 그대로 읽음) · 덮기 표(M0은 엄격하게 하는 것 말고 거부, M1 등급 내리기 불가·문턱·범위·동작 낮추기는 적용 중인 예외 기록 필요, S는 `why` + 「낮춘 것」 기록) · 집행 상태 계산(선언 `enforcement.status`를 믿지 않음 — 게이트 수준은 레지스트리, 매달린 ref는 없는 것, L18 미측정이면 집행 아님)·등급별 허용 상태·경과(`grace_until`, 한 판 넘지 않음) · 예외 기록 `exceptions.yaml`(사용자 승인·토큰·만료 — 없으면 무효, M0 대상이면 로더 오류)·오탐 판정 `qc_dismissals.jsonl`(M0도 됨, 사용자 승인)·정정 대장 `corrections.jsonl` **읽기**(쓰기·승인 명령은 k12) · 토큰 `class`·`direction`·`rule` 읽기. `qc.config.load_rules(cfg)`로 연결 — 게이트 동작 불변(합성 문서 qc 지적 집합을 시험으로 고정). 테스트 `tests/test_rules_schema.py`·`tests/test_rules_loader.py`.

### Added (v1.12-h7 — 디자인 검토 캡처 `qc_capture`, 요구 R4)

- **새 `scripts/qc_capture.py`** `--book <IR>`(`--webbook`·`--pdf`)·`--deck <deck.json>` `--out` — 표지·목차·부마다 첫 쪽·표 최다·그림 최다·가장 긴 쪽·참고문헌(책), 표지·간지 1·유형마다 첫 장(덱)을 결정적으로 골라(`select_pages`·`select_slides`) 너비 400·1280 PNG·모아 보기 `sheet.png`·`manifest.json`(c4 `render.measure`의 그림 글자 하한 실측 요약)을 낸다. PDF는 PyMuPDF로 대표 쪽 + 펼침면(표지 혼자·[짝, 홀] 쌍) 이미지, 가장 넓은 캡처의 흑백 확인 PNG를 함께 낸다. 캡처 실패는 manifest 실패 항목 + 종료 1. `render.measure`에 `browser_session()`(Playwright 기동 공용)·`measure_web_figures(pages=)` 추가, `design_review.md`·`/techdoc-deck` ⑦의 「없는 판이면 대체」 문구 정리.

### Added (v1.12-h6 — 발표 스킬 껍데기: 플러그인을 부르는 래퍼·백업·되돌리기, 결정 E23)

- **껍데기 원본** 새 `shell/message-deck/` — `SKILL.md` 틀(트리거 설명·흐름 9단계 유지, 1~2단계 「진단·기획 틀」 → `/techdoc-plan --kind deck` 기획서·`/techdoc-plan-approve`, **승인 전에는 콘티로 가지 않음**, 콘티 승인 `/techdoc-deck-approve`, 실행 줄은 `/techdoc-deck` 또는 래퍼) + 얇은 래퍼 6종(`build_deck`·`numcheck`·`render_check`·`contact_sheet`·`setup_check`·`svg2shapes` — 생성기 코드 없음, 원래 인자 그대로) + `_techdoc.py`(플러그인 찾기: 환경 변수 `TECHDOC_PLUGIN_DIR` > `installed_plugins.json` installPath — `update_plugin`과 같은 규칙, 덱 도구 있는 판(v1.12 이상)을 못 찾으면 한 줄 안내 + 종료 2, 옛 생성기로 돌지 않음). 사용자 낱말·경로·테마 없음. 릴리스 ZIP에 `shell/` 포함.
- **새 `scripts/deck_shell.py`** `run(도구, 인자, skill_dir=)` — 래퍼의 플러그인 쪽 진입점. `build_deck` → `deck_build`(설정 `theme:`이 스킬 `themes/<이름>.yaml`이거나 테마가 없고 스킬 `local.yaml`의 `default_theme`이 있으면 `--theme light --theme-file <그 파일>`), `numcheck` → `checks.check_numbers`(원래 출력 꼴 「[id] 원고에 없는 숫자: …」·「슬라이드 N장 중 확인 필요 M장」, 원고키 고르기·`numcheck_skip_types`), `render_check`·`contact_sheet` → `deck_render_check`, `svg2shapes` → `shapes.svg_to_shapes`(스킬 기본 테마 글꼴), `setup_check`(패키지·덱 글꼴·PowerPoint).
- **새 `scripts/install_deck_shell.py --skill-dir D [--apply] [--date D] | --restore <날짜> [--apply]`** — 기본 dry-run(바꿀 파일·백업 이름). `--apply`: 다른 내용의 `SKILL.md`·래퍼 이름 파일은 `<파일>.bak_<YYYY-MM-DD>`(원래 관례)로 옮긴 뒤 껍데기를 쓰고, 껍데기에 없는 옛 `scripts/*.py`(측정기·도형 그리기)는 백업으로 치운다. `themes/`·`templates/`·기존 `.bak_*`은 손대지 않는다. 원래 SKILL.md에서 **틀에 없는 `## ` 절**(이 컴퓨터만의 관례·테마 설명·참고 구현)은 `SKILL.local.md`로 옮겨 남기고(틀이 먼저 읽으라고 함 — 사적 절은 공개 틀에 넣지 않음, 절 이름 대신 「틀에 없는 절」로 가름), 원래 생성기의 기본 테마는 `local.yaml` `default_theme`. 기록 `.techdoc-shell-<날짜>.json`. `--restore`는 백업을 제자리로(원래 바이트 그대로)·새로 쓴 파일 지움(설치 뒤 손댄 파일은 둠). 막음(종료 1, 아무것도 안 바꿈): 같은 날짜 백업이 다른 내용·같은 날짜 기록 있음·래퍼가 부를 플러그인 없음(지금 바꾸면 래퍼가 종료 2로 멈추므로). **적용 순서: v1.12 설치(`/techdoc-update`) → `install_deck_shell` dry-run 확인 → `--apply`.**
- **껍데기 빌드는 게이트 밖**(외부 원고 형식 변환) — `deck_build.main(…, shell=True)`(CLI 플래그 아님, `deck_shell`만 씀): 외부 deck.yaml → PPTX 변환만(`--doc`·`--draft`·web은 종료 4), 스킬로 만든 덱 폴더의 옛 `storyboard_*.md`(승인 도장 없는 메모)로 막지 않는다. TechDoc 덱 폴더(`render/deck` 또는 `deck_outline.json`·`storyboard_approval.json`·`storyboard_history` — `is_techdoc_deck_dir`)는 껍데기로 불러도 관문을 거친다. 플러그인 CLI `deck_build`의 관문은 그대로.
- **호환 수정(h6 회귀에서 찾음)** — 설계 파일 T2 `left_w`(글머리 폭)·T8 `chart_w`(차트 폭)를 설계 칸으로 받는다(전에는 「알 수 없는 필드」로 빼서 원본과 장 모양이 달랐다 — 생성기는 이미 읽고 있었음). 테스트 `test_pptx_t2_left_w_and_t8_chart_w_kept`.
- 테스트 `tests/test_deck_shell.py`(`test_r_plan_shell_skill_requires_plan_before_storyboard`·`test_shell_build_outside_storyboard_gate`·`test_shell_wrapper_forwards_args`[6종]·`test_shell_fails_loudly_without_plugin`·`test_install_shell_dry_run_default`·`test_install_shell_backup_then_replace`·`test_install_shell_restore`·`test_shell_files_no_private_words`·`test_shell_locator_matches_update_plugin`·`test_shell_build_matches_golden`(껍데기 빌드 = 원본 골든 지문) 외). 비공개 회귀 `regression/test_deck_compat.py --deck-root <폴더>` — 실제 `deck.yaml`을 원본 생성기와 껍데기(임시 사본에 설치) 양쪽으로 빌드해 `deck_fingerprint` 비교(출력은 임시 폴더, 대체 PNG를 새로 렌더할 덱은 덱 폴더·그림·사용자 장 유형 모듈을 같은 상대 구조로 임시 사본에 옮겨 거기서 빌드, 빌드 앞뒤 덱 폴더 불변 확인) + 원래 numcheck ↔ 껍데기 numcheck 미대조 숫자 집합 비교(기록용).
- **리뷰 1차 — 사용자 장 유형 모듈 `slide_types` 호환**(새 `techdoc_core/deck/legacy_api.py`) — 설정 `slide_types: [모듈.py…]`(설정 폴더 기준 상대 또는 절대)를 원본 생성기처럼 불러 `register(B)`를 부른다. `LegacyAPI`(= `B`)가 원본 이름을 같은 뜻으로 낸다 — `box`·`rbox`·`tx`·`table`·`text_h`·`picture`(상대 경로는 설계 파일 폴더 `SPEC_DIR[0]` 기준)·`rgb`·`K`/`CV`(원본 색 이름 + 의미 이름)·`W`·`H`·`ML`·`CW`·`TOP`·`BOT`·`MSO_SHAPE`·`MSO_ANCHOR`·`PP_ALIGN`·`THEME`(원본 꼴 테마 내용 그대로)·`WARN`(→ 생성기 경고 `user_type`)·`TYPES`, 그 밖은 생성기 같은 이름 — 덱 `d`는 `new`·`base`·`n`·`chap_start`·`label`·`version`. `PptxDeckBuilder` 인스턴스에 묶는다. 그 유형의 장(공식 유형을 바꾼 것 포함)은 모양 검사 없이 원본 필드 그대로 IR `body`에 싣고 `user_type{module, spec_dir}`을 단다(덱 IR 선택 칸 `slide_types`·`user_type` — 없으면 바이트 그대로). **신뢰**: 설정이 적은 모듈만 실행(원본과 같은 신뢰), 없거나 불러오기·`register`가 실패하면 모듈 이름과 함께 `SlideTypeError`(CLI 종료 4), 그리기 실패는 장 id·모듈 이름과 함께 종료 4. **TechDoc 덱(`--doc`, LLM이 쓰는 설정)은 `slide_types`를 쓰지 않는다**(`load_deck(allow_slide_types=False)` — 종료 4, 결정 기록). 웹 덱은 그 장을 빼지 않고 「PPTX 전용 장」 표지·제목·노트를 내고 경고 `pptx_only`. qc는 모듈을 실행하지 않고 공식 14종 밖 유형을 사용자 유형으로 읽는다(`spec.USER_TYPE_ANY`) — V97 용량 검사는 그 장을 건너뛰고, V96 수치 대조는 원본 필드 그대로 본다. 공개 fixture `tests/fixtures/deck_compat/types_fixture.py`(새 유형 BANNER·NOTE + 공식 DIV 바꿈)·`spec_user_types.yaml`, 골든 변형 `user`(원본 생성기로 다시 만듦). 테스트 `test_deck_compat_fingerprint[user]`·`test_slide_types_load_failures_are_loud`·`test_slide_types_draw_failure_names_slide`·`test_slide_types_refused_for_techdoc_deck`·`test_html_user_types_pptx_only_marker`·`test_v97_user_type_slide_not_capacity_failure`.
- **리뷰 1차 — 설치기** — 적용 도중 실패하면 쓴 것을 지우고 옮긴 것을 제자리로 돌린 뒤 기록을 지우고 종료 1(기록은 단계마다 고쳐 씀, `test_install_shell_rolls_back_on_failure`). 틀과 이름이 같아 대체되는 절의 「틀에 없어 사라지는 줄」을 dry-run에 보이고 `SKILL.local.md` 끝 「참고 — 틀로 대체된 원래 절」(비교용)에 원문을 남김. `--restore`: 설치 뒤 고친 껍데기 파일은 「설치 뒤 고쳐짐」 표시·`--overwrite-modified` 없이 거부, 더 늦은 날짜 기록이 있으면 거부·안내. 껍데기 플러그인 찾기는 설치 목록 **첫** 항목(`update_plugin.find_install_entry`와 같은 규칙) — 덱 도구가 없으면 본 항목을 모두 보이고 종료 2. 틀: 설명에 기본 디자인(웹북 스타일) 뜻·본보기 `bundles/core/deck/samples.yaml`·설계 규칙 `prompts/deck_spec.md`·에이전트 프롬프트 지침·numcheck가 예전과 다를 수 있다는 한 줄·**적용 조건「이 컴퓨터의 실제 덱 호환 회귀가 전부 같음인지 확인한 뒤 `--apply`」**(기계 게이트는 두지 않음 — 결정 기록). 공개 fixture에 T2 `left_w`·T8 `chart_w` 장을 한 장씩 넣고 골든을 원본 생성기로 다시 만듦(장 20 → 22).

### Added (v1.12-h5 — `/techdoc-deck` 명령·콘티 승인 관문·덱 지시문·중립 본보기, 결정 E23·E25, 요구 R2)

- **새 슬래시 명령 `/techdoc-deck`** (`commands/techdoc-deck.md`) — `--doc <out> [--step outline|storyboard|spec|build|check|review] [--formats web,pptx] [--theme light|green|premium|slate | --theme-file P] [--config deck.yaml]`. 단계 ⓪ 기획 게이트(`plan_gate check --stage deck` — 발표 생성기의 「진단·기획 틀」은 기획서 14절 덱 절로 흡수, `_framework.md` 없음) → ① `deck_outline`(결정적 진단, 원본 책 IR) → ② 콘티(LLM, 장별 writer 병렬 가능·도판 병렬 금지) → ②′ **콘티 승인 관문**(콘티 표 전체를 보이고 멈춤, 결정 E25) → ③ 시안 5~10장 빌드 후 사용자 확인에서 멈춤 → ④ 설계 YAML(LLM) → ⑤ `deck_build`(웹·PPTX) → ⑥ qc V96·V97·V98·V93·V94·V95 + 선택 `deck_render_check` → ⑦ 디자인 검토(h7 `qc_capture` 캡처 + `design_review.md` 다섯 물음, 디자이너·청중) · 내용 전문가 검토 → 「반대」면 고침 반복, 지적은 규칙 id로 남겨 `qc --recurring`. 원고 오류는 덱에서 고치지 않고 `원고_확인사항.md`로.
- **새 슬래시 명령 `/techdoc-deck-approve`** (`commands/techdoc-deck-approve.md`, `disable-model-invocation: true`, 사용자 전용) — 기획 승인(p3)과 같은 꼴: 토큰 = 콘티 묶음 해시 앞 8자를 사용자가 직접 입력, 승인 문구는 따옴표 heredoc 표준 입력 그대로, 토큰은 사람이 보는 콘티 요약(`deck_storyboard show-token`)에만. P0-14를 「기획·콘티 승인」으로 넓힘(결정 E24·E25).
- **콘티 승인 관문** 새 `techdoc_core/deck/storyboard.py` + CLI `scripts/deck_storyboard.py status|check|show|show-token|approve --doc <out> [--deck-dir D] [--json]` — 콘티 `render/deck/storyboard_*.md` 묶음 해시(파일마다 기획서와 같은 정규화), 도장 `render/deck/storyboard_approval.json`(묶음·파일별 해시·typed·문구·시각·by·mode·승인 때 기획서 해시). 판정은 매번 기획 게이트·콘티 칸(장·메시지·헤드라인·역할·시선 순서·강조·드러내는 순서·시각·근거·시간(분))·흐름 대조(흐름에 없는 메시지·흐름 메시지 누락 = 막음)를 다시 본다. 콘티·기획서를 고치면 낡음 → 재승인(옛 도장은 `storyboard_history/`). 승인 토큰은 check·status·JSON·빌드 출력에 없다. 종료 0 · 1 막음 · 2 콘티 없음 · 4 설정 · 5 기획 게이트.
- **`deck_build`** `--doc <out> --formats web,pptx --theme <이름>` — 기획 게이트(`require_plan(…, "deck", formats)`)·콘티 승인 관문을 먼저 보고 막히면 아무것도 쓰지 않고 종료 5. 통과하면 덱 IR `render/deck/deck.json`·PPTX·웹 덱 `render/deck/web/index.html`·넘침 예측을 쓴다. `--doc` 없이도 설정 폴더에 콘티가 있으면 같은 관문을 본다(콘티 없는 껍데기 사용은 예전 그대로). 덱 단계의 형식 이름 `web` = 매체 `web_deck`(덱 단계 전용 별칭).
- **덱 지시문** 새 `prompts/deck_storyboard.md`(발표 생성기 기획 틀·콘티 양식 이식 — 입력 = 기획서 덱 절 흐름 `plan.deck.how.flow`·쓰임새 `usages.yaml`·역할 `roles.yaml`·원칙 `principles.yaml`, 「기획은 무대 뒤에」, 예시는 가상 주제) · `prompts/deck_spec.md`(설계 파일 작성 규칙 v2 이식 — 검사는 플러그인 `deck_build`·qc V96~V98) · 지시문 틀 `prompts/briefs/deck.md`를 두 지시문에 맞춤. 프롬프트 32 → 34종.
- **새 P0-16**(덱): 한 장 한 메시지 · 원고 그대로 · 넘치면 나눈다(「(이어서)」 금지) · 출처 · 확정 전 수치 `badge`.
- **중립 본보기** 새 `bundles/core/deck/samples.yaml`(유형 14종 한 장씩, 가상 주제·가상 수치로 새로 씀 — 원본 본보기는 사적 내용이라 이식하지 않음) + `samples_figure.svg`. 빌드 경고 0·V97 막음 0. 쓰임새 본보기 4종(`tests/fixtures/deck_exemplars/`)은 「승인 대기」 — 참조만.
- **doctor 21항목** — 새 `deck (pptx·Pillow·fonts)`: python-pptx·Pillow·덱 글꼴(토큰 `deck.font.body`), PowerPoint는 선택(레지스트리만 봄, 없으면 렌더 실측만 건너뜀). 없으면 경고(실패 아님).
- 테스트 `tests/test_deck_command.py`(`test_r_plan_deck_command_gate_first`·`test_r_plan_storyboard_prompt_uses_plan_flow`·`test_e25_storyboard_approval_required_before_spec`·`test_e25_storyboard_token_not_in_machine_output`·`test_e25_storyboard_edit_makes_stale`·`test_e25_storyboard_prompt_uses_usage_profile`·`test_deck_command_frontmatter_and_steps`·`test_deck_prompts_have_principles_include`·`test_deck_prompts_neutral_examples`·`test_deck_samples_cover_all_types`·`test_deck_samples_build_clean`·`test_i3_deck_edition_not_offered_in_v112` 외), `tests/test_doctor.py::test_doctor_item_count_21`.
- **리뷰 1차** — 모델이 부르는 `/techdoc-deck` ②′는 토큰 없는 새 하위 명령 `deck_storyboard show`(콘티 표 전체 + 상태)만 쓰고 「`/techdoc-deck-approve`를 직접 입력」으로 안내한다. 토큰을 보이는 `show-token`은 사용자 전용 승인 명령 문서에서만(`check_prompts` 범위 규칙 — `plan_gate show-token`도 같은 꼴), 막힌 콘티(기획 게이트 종료 5·콘티 막음 종료 1)에는 토큰 대신 까닭만. 형식 별칭 `web` → `web_deck`은 전역 `FORMAT_MEDIA`가 아니라 덱 단계에서만(`DECK_FORMAT_ALIASES` — 렌더 단계 판정 불변). `deck_build` 인자 검사(형식·web/`--draft`에 `--doc`)를 쓰기 전으로 옮김(실패면 아무것도 쓰지 않음). 새 `--draft`: ③ 시안은 `render/deck/draft/`(`deck.json`·`web/`·`시안.pptx`·`overflow_report.json`)에만 써 정식 빌드 산출물을 덮지 않음(`HtmlDeckExporter.export(…, web_dir=)`). 본보기 T10·T6 글을 줄여 쓰임새 4종 밀도로 V98 0건. P0-16을 P0-15 뒤로.

### Added (v1.12-h4 — 덱 qc 게이트 V96·V97·V98, 결정 E23-1·결정 E25)

- **새 게이트 V96 덱 수치 대조**(`techdoc_core/qc/gates/deck.py`, 본체 **경고**, 입력 `output`) — 장 글(헤드라인·글머리·표·차트·카드·takeaway)의 숫자가 원고에 없으면 지적. 원본 수치 대조의 SKIP 키·`numcheck_skip_types`(설정 `deck.yaml` 새 필드, 덱 IR에는 있을 때만)·발표자 노트 제외 그대로, 대표 참조 줄 `refs`·`plan_msg`도 뺀다. 원고는 TechDoc 덱이면 그 판의 책 IR md(판 덱은 `editions/<판>/md/`), 껍데기 사용이면 설정 `sources` 글롭. 숫자는 **값으로** 맞춘다 — 새 `techdoc_core/textnum.py`(`normalize_number`·`iter_numbers` — 쉼표·전각·소수 끝 0·만/억/조, i4 판 사실 보존과 같은 함수). 원본의 부분 글자 일치(「12」가 「123」 속에 있으면 통과)는 쓰지 않는다.
- **새 게이트 V97 덱 용량·넘침**(본체 **막음**) — 용량 상한(`spec.check_limits`) 넘음은 알림(「넘치면 나눈다 — 자르지 말고 장을 나누거나 부록·원고 참조로」, 알림만 있으면 경고로 낮춤). 생성기 넘침 예측·웹 실측·PowerPoint 렌더 실측의 넘침은 막음. 측정은 덱 폴더 `overflow_report.json`(`techdoc-deck-overflow/1`, 출처 `pred`·`web`·`pptx`마다 덱 IR 지문) — 낡은 측정은 알림으로 낮추고 다시 재라고 알림, 건너뛴 측정은 확인 목록(기록만).
- **새 게이트 V98 덱 기획 노출·디자인**(본체 **경고**, 결정 E25) — 화면 글(발표자 노트 제외)의 기획 낱말·메시지 id(사전 `deck_plan_words.json`의 적용 규칙 그대로)·자기 선언(V24·V56 꼴, F114 사전)·구조 이름표만 단 목차·간지 → 「내용으로 바꿔 쓰기」 · 장마다 강조 2곳 이상(차트 `highlight` 칸마다·회색 아닌 색 칸·굵게 — `roles.yaml emphasis_rule`) · 쓰임새 글 밀도 안내 넘음(`gate_limits.json` V98 `density_chars` 낮음 150·중간 300·높음 600자 — 상한 아님, 숨김 장·구조 장 제외). 게이트 104 → 107종.
- **덱 출력 모델** `adapters_output.build_deck_model(deck_dir, out_dir=, config=)` → `OutputModel.deck`(`DeckOutput` — 덱 IR 슬라이드·원고 글·넘침 보고·IR 지문). 덱 폴더는 `<out>/render/deck`(설정 `extra.deck.dir`·껍데기 `extra.deck.config`, 쓰임새 `extra.deck.usage`). V93·V94·V95가 덱 화면 글을 층 `덱`으로 직접 읽는다(`extra.terms.extra_texts` 없이, F94 덱 부분). 새 `techdoc_core/deck/checks.py`(수치 대조·용량·넘침 보고·화면 글·강조 셈).
- **CLI** 새 `scripts/deck_render_check.py <deck.pptx> [--png] [--limit 6.9] [--sheet [N]] [--web index.html] [--report-dir D] [--deck-json P]` — 원본 PowerPoint 렌더 검사(Windows·PowerPoint 있을 때만, 이번에 띄운 PID만 정리, 없으면 「건너뜀」 보고·종료 0)·모음 이미지(원본 contact_sheet 흡수)·웹 덱 실측. `deck_build --report-dir D`가 넘침 예측을 같은 보고에 싣는다.
- 테스트 `tests/test_qc_deck.py`(V96·V97·V98·V93·V94·V95 덱 층·render_check 건너뜀·PID 정리·명세 번호·본보기 4종 V98 0건).
- **리뷰 1차** — `textnum` 토큰 규칙: 앞 글자는 ASCII 글자·숫자·밑줄·마침표만 막아 한글 바로 뒤 숫자(「약30%」·「총3,000명」)도 토큰, 마침표로 셋 이상 이은 숫자 열(「2026.11.24」)은 성분마다. V98 강조 셈은 강조 자리(highlight·색 칸·tone)만 — 범주 색 묶음(KPI 3색·단계별 색)과 표 칸 글 「risk」는 세지 않음. 덱 IR 선택 칸 `sources_base`(설정 폴더를 덱 IR 폴더에서 본 상대 경로, 출처가 있을 때만 — `write_deck_ir`·`deck_build --report-dir`) — qc가 같은 기준으로 sources를 푼다. 판 md는 IR 장 파일 상대 경로 전체로 찾는다(`plan.trace.edition_md_path`, 덱 뼈대와 공용). 설계 파일 T9 카드 `items`가 [이름표, 수]가 아니면 `DeckSpecError`(생성기 TypeError 대신) — 본보기 briefing b-05를 `bullets`로 고침, 본보기 4종 PPTX·웹 빌드 시험 `test_e25_exemplars_build_pptx_and_web`.

### Added (v1.12-h3 — 웹 프레젠테이션, 결정 E23-1)

- **웹 덱 렌더러** 새 `techdoc_core/deck/html_deck.py` — `HtmlDeckExporter(tokens, base_dir=, date=).export(ir, out) -> <out>/render/deck/web/index.html` + `assets/{tokens.css, deck.css, deck.js}`. PPTX 생성기와 같은 덱 IR·같은 덱 토큰에서 유형 14종을 같은 필드 의미·같은 차례의 HTML 격자로 그린다(위치 수치 대신 같은 비율). 토큰 CSS는 웹북과 같은 `Tokens.css_vars()`(`--tok-*`), 새 자산 `renderers/assets/deck.css`·`deck.js`는 토큰 변수만(디자인 값 리터럴 lint 기본 대상에 더함 — `check_design_literals.EXTRA_TARGETS`). 16:9 장을 화면에 배율만 맞추고 키보드(←/→·PageUp/PageDown·Space·Home/End·숫자+Enter·`n` 발표자 노트·`o` 전체 보기)·주소 `#/<번호>`, 숨김 장은 넘김·인쇄에서 빠지고 인쇄는 `@page`(13.333in × 7.5in) 한 장 = 한 쪽. 외부 요청 0(SVG 그림 인라인, 그 밖의 그림은 `assets/img-<해시>`). 장 id = 내용 해시, 표지 기준일은 PPTX와 같이 `date` > `SOURCE_DATE_EPOCH` > 1980-01-01 — 같은 입력 → 같은 바이트. 내용을 자르거나 줄여 맞추지 않고 `measure_overflow(index)`(Playwright 선택)가 장마다 `scrollHeight > clientHeight`를 보고(h4 V97 입력). 쌍둥이 시험: 같은 IR → PPTX와 장 수·헤드라인·본문 글 차례·숫자 목록·숨김 장·발표자 노트가 같다(결정 E23).
- **덱 차트 종류** `techdoc_core/renderers/charts.py` — `column`·`hbar`(덱 `bar`)·`stacked`·`stacked_hbar`(덱 `stacked_bar`)·`doughnut`, 선 차트 `labels: true`(점 위 값). c3의 `stacked_bar`(세로 누적 + `parts_of` 가드)와 뜻이 겹치지 않게 덱 가로 누적은 `stacked_hbar`로 받는다. 기존 9종 출력은 바이트 그대로(해시 시험).

### Added (v1.12-h2 — PPTX 생성기 이식, `[deck]` extra, 결정 E23-1)

- **PPTX 덱 생성기** 새 `techdoc_core/deck/pptx_builder.py` — `PptxDeckBuilder(tokens, base_dir=, date=).build(ir, out) -> BuildReport{slides, warnings[{slide_id, kind: capacity|overflow_pred|missing_image, msg}]}`. 발표 생성기의 유형 T1~T11·COVER·DIV·TOC와 부품(차트 6종·표·단계·수치 카드·상자·막대·단계표·매트릭스·타임라인·간트·흐름·계층·체계도·교환)·발표자 노트·숨김 장·어절 줄바꿈·목차 쪽 자리표시를 그대로 옮기고, 입력은 덱 IR(`techdoc-deck/1`), 색·글꼴·슬라이드 기하는 덱 토큰(원본 색 이름 → 의미 이름)에서 읽는다(코드에 색 값·경로 없음). 용량 상한(`spec.check_limits`)은 `capacity` 경고만 — 내용을 자르지 않고 헤드라인은 토큰 두 단계(22·20pt) 밖으로 줄이지 않는다. 원본의 칸 맞춤 축소(글머리·표·흐름 등)는 호환 지문을 위해 두되 줄이면 `shrink` 경고, `deck.size.min` 아래면 `below_min` 경고(조용한 축소 없음).
- **결정적 zip·호환 지문** — 문서 속성(만든·고친 시각·고친 사람·판)을 `SOURCE_DATE_EPOCH`(없으면 1980-01-01)와 IR `source_hash`로 고정하고 `normalize_pptx_zip`이 항목 차례 그대로 고정 시각으로 다시 묶는다(차트 내장 통합문서 포함) — 같은 입력이면 같은 바이트. `deck_fingerprint(pptx)`(장 수·도형 종류·위치·크기 0.01in·글·글자 pt·굵기·채움색·노트·숨김)가 「같은 덱」의 정의.
- **측정기·편집 가능한 도판** 새 `techdoc_core/deck/measure.py`(글자 폭 실측·어절 줄 접기 — 글꼴은 토큰 `deck.font.body` 이름 목록으로 시스템 글꼴에서 찾고, 없으면 `FontMissingError` + doctor 안내, 대략치로 조용히 바꾸지 않음) · `techdoc_core/deck/shapes.py`(평면 SVG → `<이름>.shapes.json` 변환·도형 그룹 그리기, `editable: true`).
- **CLI** 새 `scripts/deck_build.py --config deck.yaml [spec.yaml …] [--out X.pptx] [--date D] [--word-wrap on|off] [--theme-file P]` — 발표 생성기와 같은 인자(스킬 껍데기가 그대로 넘김). 종료 2 입력 없음 · 3 `[deck]` 없음 · 4 설정 오류 · 6 글꼴 없음.
- **의존성** 새 선택 의존성 `[deck]` = `python-pptx>=0.6.23`·`Pillow>=10`·`pywin32`(Windows, 렌더 검사용 — 덱 생성은 쓰지 않음), `[all]`에 포함. 없으면 덱 생성기 import·CLI가 설치 안내를 내고 다른 렌더 경로는 영향 없음.
- 테스트 `tests/test_deck_pptx.py`(`test_deck_compat_fingerprint`[wrap·nowrap·editable]·`test_pptx_all_types_build_no_warnings`·`test_pptx_capacity_warning_on_long_headline`·`test_pptx_notes_and_hidden`·`test_pptx_word_wrap_eojeol`·`test_pptx_editable_shapes`·`test_pptx_deterministic`·`test_font_missing_fails_loudly`·`test_deck_extra_optional`), 공개 fixture `tests/fixtures/deck_compat/`(유형 14종을 다 쓰는 합성 중립 설계·중립 테마·SVG 2개·원본 생성기로 만든 골든 지문).
- **리뷰 1차** — 칸 맞춤 축소 8곳이 `shrink`·`below_min` 경고를 남김. 라이브러리 표지 기준일은 `date` > `SOURCE_DATE_EPOCH` > 고정 1980-01-01(오늘을 쓰지 않음), 「오늘」 기본값은 `scripts.deck_build` CLI에만. 용량 검사를 못 한 장(설계 모양 검증 실패)도 `capacity` 경고. 굵은 글꼴 파일이 없어 보통 굵기로 잴 때 `FontFallbackWarning`(doctor 안내). 테스트 `test_pptx_shrink_warns_on_long_bullets`·`test_pptx_below_min_warns_on_dense_table`·`test_pptx_default_date_fixed_without_env`·`test_deck_build_cli_default_date_today`·`test_pptx_capacity_check_failure_warns`·`test_font_bold_fallback_warns`.

### Added (v1.12-h1d — 덱 디자인 방법: 원칙·역할 패턴·시각 문법·본보기, 결정 E25 · 요구 R4)

- **출처 있는 원칙** 새 `bundles/core/deck/principles.yaml`(`techdoc-deck-principles/1`) — 덱 디자인 원칙 19개 `DP-01`~`DP-19`(시선 위계·주장-근거 장·한 장 한 메시지·강조 한 곳·나머지 회색·의미색 한 뜻·색만으로 구별 금지·근접 정렬·덜어 내기·묶음 네 개 안팎(안내 — 넘치면 나눔)·화면 글을 말로 되풀이 않기·발표용/읽기용 분리·답 먼저·차례로 드러내기·차트 모양 호환·아는 말로·대비와 리듬·떠올려 보기·기획은 무대 뒤에). 항목마다 한 줄·까닭·**출처 요약**(공개 연구·실무 지침 — 출처 없는 원칙은 넣지 않음)·근거 성격.
- **장 역할 패턴** 새 `bundles/core/deck/roles.yaml`(`techdoc-deck-roles/1`) — 역할 15종(물음·핵심 주장·근거 수치·근거 그림·대비·과정·전환·요약·요청·질문 대비·개념·연습·설명·표지·길잡이)마다 쓰는 자리·시선 순서·강조 자리 하나·글 밀도 안내(상한 아님)·장 유형(COVER·TOC·DIV·T1~T11) 연결·받치는 원칙. 기획서 「색의 뜻」 이름 → 의미색 지도 `meanings`, 디자인 검토 다섯 물음 `review_questions`.
- **의미색** `bundles/core/tokens_deck.yaml`에 `deck.meaning.{proposal, current, risk, reference, neutral}`(제안·기존·위험·참고·중립) — 테마 의미색 `deck.color.*` **참조**(hex 되풀이 없음, 테마 4종·프로젝트 층을 따라감). `spec.load_legacy_theme`(원본 꼴 테마 파일)이 덮은 색을 참조하는 덱 토큰도 새 값을 따르게 고침.
- **기획 낱말 사전** 새 `bundles/core/dicts/deck_plan_words.json` — 덱 화면에 나오면 안 되는 기획 낱말·구조 이름표(칸 전체일 때만)·자기 선언 꼴·기획 id 꼴. h4 V98(기획 노출 검사)이 그대로 읽는다.
- **디자인 검토 다섯 물음** `prompts/design_review.md` 「덱 — 다섯 물음」 — 3초 안에 결론이 보이나 · 시선 순서 = 이야기 순서 · 의미색·모양이 덱 내내 한 뜻 · 기획이 글로 드러난 곳 없음 · 각 장이 다음 물음을 낳나. 지적에 원칙 id(`DP-NN`)를 단다.
- **본보기 덱 4종**(설계 수준) 새 `tests/fixtures/deck_exemplars/{briefing,lecture,seminar,handout}/{기획서.md, storyboard.md, deck.yaml, spec_main.yaml}` — 가상의 중립 주제로 기획서 다섯 칸 → 콘티 → 설계 YAML. 기획서는 V101~V103 지적 0, 설계는 경고 없이 읽힘, 화면 글에 기획 낱말 0, 장마다 강조 한 곳 이하. **사용자 승인 전**(h3 빌드·h7 캡처 뒤 모아 보기로 승인) — 승인 전에는 본보기(samples)로 쓰지 않는다.
- 테스트 `tests/test_deck_design_method.py`(`test_e25_principles_have_sources`·`test_e25_roles_map_to_slide_types`·`test_e25_meaning_tokens_reference_theme`·`test_e25_exemplars_plans_pass_gates`·`test_e25_exemplars_no_plan_words_on_slides`·`test_e25_exemplars_one_emphasis_per_slide`·`test_e25_no_private_words` 외).
- **리뷰 1차** — 강조와 색을 가름: `roles.yaml` `emphasis_rule`(강조 = 그 장의 결론 값 한 곳, 색은 그 값의 뜻 — 지금 문제를 짚는 값은 제안색을 빌리지 않고 기존색에 굵기·크기·위치로), 본보기 4종의 색을 각 기획서 색 지도에 맞추고 콘티에 「색」 칸(`뜻=이름표`). 기획 낱말 사전을 좁힘 — 홑낱말 대신 구체 꼴 `phrases`, 고유 이름 `exclude`, 정규식 `patterns`(맨 id는 안 잡음), 구조 이름표 `labels{items, scope}`(헤드라인·간지·차례 칸 전체일 때만, 표 머리 등 본문 칸 제외), `_note`에 h4 V98 적용 규칙. 원칙 `basis`를 목록으로(조사 노트 「근거 성격」과 같게). 테스트 `test_e25_exemplars_colors_follow_color_map`·`test_e25_color_check_catches_mismatch`, 사전 거짓 양성·진짜 노출 표본.

### Added (v1.12-h1 — 덱 토큰·중립 테마·덱 IR·책 IR에서 덱 뼈대, 결정 E23-1)

- **덱 토큰** 새 `bundles/core/tokens_deck.yaml` — `deck.slide.*`(16:9, 13.333×7.5in·여백·내용 폭)·`deck.body_area.*`(본문 영역, 아래 한계 `limit` 6.9in = 넘침 검사 기본)·`deck.size.{headline, headline_tight, body, table, note, min}`(`min` 12pt = 도판 글자 하한, `override: true` 없이 못 내림)·`deck.cover.size.*`·`deck.font.*`. `load_tokens(..., media="web"|"print"|"deck")` — `deck`일 때만 덱 층을 겹치고 그 밖에는 `deck.*`가 없다(웹·인쇄 결과 무변경). 길이 단위 `in`(`Tokens.inch`)과 값 참조 `{토큰 이름}`(겹침 뒤에 풀림, 색은 6자리 hex로) 추가.
- **덱 테마 = 웹북 테마 이름** 새 `bundles/core/themes/deck/{light,green,premium,slate}.yaml` — 의미색 `deck.color.{bg, surface*, border*, text, muted, heading, accent, accent_soft, info*, caution*, risk*, neutral, on_accent}`·`deck.cover.*`·`deck.timeline_shades`. 대부분 웹북 테마 의미색 참조라 프로젝트가 웹북 강조색을 바꾸면 덱도 따라간다. 원본 생성기의 색 이름(녹색·호박색 등)은 의미 이름으로 바꿈. 사용자 테마 파일은 플러그인에 넣지 않고 `--theme-file`(원본 꼴 그대로 — `spec.load_legacy_theme`)로 받는다.
- **덱 설계 파일·덱 IR** 새 `techdoc_core/deck/{spec,ir}.py` — `load_deck_config`·`load_spec`(원본 설계 파일 규칙 v2의 유형 14종 필드·용량 상한 그대로, pydantic). 상한을 넘으면 `DeckLimitWarning`(장을 나누라는 경고 — 자르지 않음), 알 수 없는 필드는 `DeckSpecWarning`(조용히 무시하지 않음), 필수 필드 없음은 `DeckSpecError`. 선택 필드 `plan_msg`(기획서 메시지 id). `build_deck_ir` → `render/deck/deck.json`(`techdoc-deck/1`, 경로는 `plan.trace.DECK_IR`) — 렌더러 둘과 qc 어댑터의 공통 입력, `source_hash`는 원고 파일 내용 해시. 카드·KeyRef 스키마 무변경.
- **책 IR → 덱 뼈대** 새 `techdoc_core/deck/outline.py`·`scripts/deck_outline.py --doc <out>` — `render/deck/deck_outline.json`(`techdoc-deck-outline/1`): 부·장 간지 후보, 절 → 본문 장 후보(앵커·글자 수), 표·그림 목록(본편 가공·부록 원표·원고 참조 배정 칸 비움), 장별 숫자 목록, 원고 출처. 첫 줄에서 `require_plan(out, "deck")`(덱 기획 절 없으면 종료 5), 승인된 기획서 덱 흐름(헤드라인·메시지·주장·장 id)을 `plan_flow`로 싣는다.
- **리뷰 1차** — 덱 IR에 덱 단위 설정 `options{word_wrap, show_source, editable}`·`cover`를 싣고, 슬라이드 `word_wrap`은 「슬라이드 > 설계 파일 options > 설정」으로 합쳐 모든 장에 둔다. `sources`는 설정 폴더 이름을 글롭 이스케이프하고 0건 글롭은 missing으로 남기며 절대 경로도 설정 폴더 기준 상대 경로로(기계 경로가 IR에 들어가지 않게). `slide_types`는 「아직 지원 안 함」 경고. 원본 꼴 테마의 따옴표 없는 0으로 시작하는 색 값(YAML 8진수)을 되살리고 경고. 본체 규칙 게이트 참조 이름 하나를 중립 이름 `DECK-style-org`로 바꿈(기관 약어가 공개 파일에 남지 않게). 테스트 `test_deck_ir_carries_deck_options_and_cover`·`test_deck_sources_glob_escape_missing_and_relative`·`test_deck_config_slide_types_warns_unsupported`·`test_legacy_theme_unquoted_octal_hex_restored`·`test_deck_skill_theme_names_in_boundary_words`.
- 테스트 `tests/test_deck_tokens.py`(`test_deck_tokens_media_layer`·`test_deck_min_size_needs_override`·`test_deck_theme_names_match_webbook`·`test_deck_no_private_theme_names`·`test_legacy_theme_file_maps_to_tokens` 외)·`tests/test_deck_ir.py`(`test_spec_schema_fields_and_limits`·`test_spec_unknown_field_warns`·`test_deck_outline_from_book_ir`·`test_deck_ir_deterministic`·`test_r_plan_deck_outline_requires_deck_section`·`test_r_plan_deck_outline_carries_plan_flow` 외).

### Changed (v1.12-h0 — 기획서 덱 절 다섯 칸, 결정 E25 「발표자료 기획 강화」)

- **덱 절 = 다섯 칸**(노트 `2026-11-26-deck-planning.md` 3절, 사용자 정의) — 기획서 14절 「덱 기획」을 `### 1. 목적`(청중·지금 아는 것·판단 기준·발표 뒤 할 일·핵심 한 문장) · `### 2. 무엇을`(주장 `| id | 주장 | 근거 |`·뺄 것 `| 뺄 것 | 까닭 |`) · `### 3. 어떻게`(쓰임새·발표 방식·장소·시간·이야기 구조·도입·끝맺음·발표자 노트 방침·흐름 `| 헤드라인 | 메시지 | 주장 | 장 | 시간(분) |`) · `### 4. 잘`(색의 뜻 `| 색 | 뜻 |`·모티프·리듬·표지 개념·톤·글 밀도·브랜드 색, 장마다 `| 흐름 | 역할 | 시선 순서 | 강조 | 드러내는 순서 | 드러내는 까닭 | 보여 줄 것 | 청중이 얻을 것 | 시각 없음 이유 |`) · `### 5. 질문과 답변`(`| 예상 질문 | 답 요지 | 근거 | 백업 장 |`)으로 바꿈. `PlanDoc.deck` = `Deck{purpose, what, how, well{deck, slides}, qa}`(선택 필드 — 덱 형식이 없으면 없음, `techdoc-plan/1` 그대로). 옛 덱 절 칸(`audience`·`minutes`·`slide_budget_hint`·`structure`·`flow`·`assets_policy`·`summary_deck`)은 다섯 칸으로 옮겨 없앰 — 덱 기획을 승인한 기존 기획서는 없다(책 기획·데모 fixture 무변경). 틀 `plan_template.md`·`sections.yaml`의 덱 절 안내·찼다는 기준, V104 덱 흐름 대조는 `deck.how.flow`를 읽는다.
- **V101~V103 덱 칸 검사** — V101 다섯 칸 채움(선택 칸 브랜드 색·백업 장·흐름 시간·드러내기, 드러내기를 쓰면 까닭 필수) 막음·뺄 것 빔 경고. V102 주장마다 근거 · 흐름 항목마다 주장 id · 장 계획이 흐름을 모두 덮음 · 시각 두 칸 또는 시각 없음 이유 막음, 흐름에 안 쓰인 주장·설득 쓰임새(briefing·seminar) 예상 질문 3개 미만 경고. V103 쓰임새 키 막음, 명사형 헤드라인(새 층 사전 `bundles/core/dicts/deck_headline.json`)·구조 차례·발표용/읽기용 섞임 「따로 기획」·「청중이 얻을 것」 배치 나열 경고. 덱 칸의 빈 값 검사는 V103에서 V101로 옮김(지적 위치 `기획서:덱 기획/<칸>`).
- **새 `bundles/core/deck/usages.yaml`**(`techdoc-deck-usages/1`, `load_deck_usages()`) — 쓰임새 4종(briefing·lecture·seminar·handout) 기본 틀: 목적·발표자 유무·설득 여부·구조·밀도·노트·끝맺음 **안내**(상한 아님, P0-02). h1d가 역할 패턴·의미색과 함께 넓힌다.
- **기획 검토 「반대」 = 승인 불가** — 12절 판정 「반대」·「막음」이면 「반드시 미해결」 숫자와 상관없이 `plan_gate` 승인 거부(`reviews`)·V101 막음(`OPPOSE_VERDICTS`). 덱이면 청중(흐름 헤드라인 통독)·디자이너(④ 잘 칸) 관점 필수(검토 파일 `plan/reviews/청중.json`·`디자이너.json`).
- **지시문** — `plan_interview`(덱 절은 칸마다 묶어 묻기)·`plan_draft`(다섯 칸 짜임)·`plan_review`(청중 「헤드라인 통독」·디자이너 ④ 칸·반대)·명령 `techdoc-plan`·`techdoc-qc`·reviewer 에이전트에 「기획은 무대 뒤에」(기획 낱말은 덱 화면에 쓰지 않고 의도는 발표자 노트에만 — 집행은 h4 V98·h5 콘티).
- **리뷰 1차** — `usages.yaml`을 결정 노트 부록 A 표 그대로로(이름·기본 구조·글 밀도 낮음/중간/높음·발표자 노트·끝맺음, 섞임 안내 `mixed_advice`·이름표 금지 `stage_labels`, `presenter`·`persuasive`). 읽기용(handout)만이면 발표 방식·장소·시간 선택, 예상 질문 0개는 막지 않고 경고(설득 쓰임새는 V102의 3개 미만 경고). 결론형 끝 꼴에 물음·요청(나·가·지·오·십시오) 추가. 테스트 `test_e25_usages_yaml_matches_note_table`·`test_e25_handout_needs_no_talk_situation`·`test_e25_qa_zero_warns_not_blocks_for_persuasive`·`test_e25_question_request_headlines_no_warn`.
- 테스트 `tests/test_plan_deck.py`(`test_e25_deck_section_five_columns_parse`·`test_e25_v101_deck_fields_required_when_deck_format`·`test_e25_v101_reveal_needs_why`·`test_e25_v102_claims_need_evidence`·`test_e25_v102_flow_links_claims`·`test_e25_v102_slides_cover_flow`·`test_e25_v102_flow_needs_evidence_and_visual`·`test_e25_qa_count_warns_for_briefing`·`test_e25_designer_review_required_for_deck`·`test_e25_v103_unknown_usage_blocks`·`test_e25_v103_noun_headline_warns_not_blocks`·`test_e25_v103_flow_follows_structure_warns`·`test_e25_v103_mixed_handout_advises_split`·`test_e25_usages_yaml_four_usages`·`test_e25_audience_review_required_for_deck`·`test_e25_book_only_plan_unaffected`·`test_e25_demo_fixture_still_approved`·`test_e25_prompts_five_columns_and_backstage`). 합성 기획서 `tests/fixtures/plan/plan_full.md` 덱 절을 다섯 칸으로 다시 씀(승인은 시험 안에서 실제 승인 API로), 옛 덱 칸을 읽던 시험 4곳은 새 칸으로 고침.

### Added (v1.12-p7 — 사후 대조 V104·검토 지시문에 기획 발췌, 결정 E24)

- **사후 대조** 새 `techdoc_core/plan/trace.py`(`load_trace_inputs(out)`·`trace_plan(plan, inputs)`·`plan_brief(plan, 장)`·`count_visuals`·`planned_visuals`) — 승인된 기획서와 결과물(책 IR `render/ir/` · 덱 IR `render/deck/deck.json`의 슬라이드 선택 필드 `plan_msg` · 판 manifest `editions/<수준>/edition_manifest.json`, 있는 것만)을 **구조로만** 맞춘다: 기획 장 `C1` ↔ IR 장 `C1`·그 아래 점 경로(`C1.1`), 없으면 같은 제목(공백 무시 완전 일치) — 유사도·LLM 없음. 실제 시각 = IR 그림 manifest(그림·도식) + 장 md의 표(md·HTML).
- **새 게이트 V104 기획 이행 대조**(`techdoc_core/qc/gates/plan_trace.py`, 본체 **경고**, 입력 `plan`·`ir`) — 기획 장이 IR에 없음 · 장마다 계획 시각 수 > 실제 · 덱 흐름 항목에 보이는 슬라이드가 없음(숨김 장에만 있으면 그렇게 알림) · 판 manifest 수준이 기획서 판 절에 없음. 장별 계획/실제 시각 수는 확인 목록(`records`, 기록만)에 측정으로 남는다. 기획에 없는 본편 장·기획서에 없는 메시지를 단 슬라이드는 알림 「기획 밖 내용 — 기획 개정 또는 별첨」(자르라고 하지 않음, 별첨 부의 장은 알리지 않음). 기획서 없음(기존 원고 legacy)·결과물 없음은 대상 없음. V104 지적은 규칙 id 그대로 `qc --recurring`의 반복 실수 후보가 된다(연결 코드 없음). 게이트 명세 입력 값에 `ir` 추가, 게이트 103 → 104종. 문서 모델에 `plan_trace`(기획서가 있을 때만 어댑터가 싣는다).
- **검토 지시문에 기획 발췌** — `review_tech`·`review_market`·`review_policy`·`review_consistency`·`design_review`에 자리 `<!-- techdoc:plan-brief -->`, `python -m scripts.review_rules --plan-brief <장·카드 id> --doc <out>`이 그 장의 메시지·주장·근거·시각 계획을 낸다(카드 id는 위 장으로, 기획서 없으면 「기획 대조 생략」 0, 없는 장 2). 메시지가 실제로 말해졌는지는 reviewer가 판정해 `nature: 답`으로 지적. `/techdoc-review` 0-2 단계·reviewer 에이전트 「기획 대조」. `check_prompts`가 다섯 지시문의 자리(한 번씩)와 검토 명령의 채움 단계를 검사(`check_plan_brief_slots`).
- 데모 원고 C1에 기획서가 계획한 도식(기획 → 승인 → 조사)을 넣어 데모 V104 지적 0.
- **리뷰 1차** — 기본 routing의 본문 규칙이 기획서 장 id `C<n>`과 그 카드 `C<n>.<m>`도 받는다(`^C?\d+(?:\.\d+)*$`). 기획에서 파생한 장(`plan_gate outline`·`migrate`)이 IR·웹북·트리·md·docx에서 「별첨」 부로 가던 것을 본문으로 바로잡고, V104 「기획 밖 내용」 알림이 별첨 부 제외에 숨지 않게 함. 숫자 id·그 밖 영문 id(`A-1.4`·`C-1`·`CX1`)는 그대로. 시각 수는 총수로 비교(종류별 비교는 후속, 종류별 수는 측정 기록에). 테스트 `test_r_plan_default_routing_plan_chapter_ids_are_body`·데모 IR 본문 부·C9 기획 밖 알림.
- 테스트 `tests/test_plan_trace.py`(`test_r_plan_v104_missing_chapter`·`test_r_plan_v104_fewer_visuals_than_planned_warns`·`test_r_plan_v104_deck_flow_unmatched`·`test_r_plan_v104_no_ir_no_target`·`test_r_plan_review_prompts_have_plan_brief_slot`·`test_r_plan_v104_feeds_recurring` 외 — 제목 맞춤·기획 밖 알림·판 수준·데모 0·결정성·`--plan-brief` 출력).

### Changed (v1.12-p — 절차 BREAKING(스키마 무변경) — 결정 E24)

- **기획 우선 절차 완성(p1~p7)** — 새 문서는 `/techdoc-plan`(인터뷰·예비 조사·초안·다관점 검토·완전성 V101~V103) → 사용자 `/techdoc-plan-approve` → `plan_gate outline`(목차 파생) → 조사·작성·검토(기획 발췌로 대조)·렌더 → 사후 대조 V104 순서로만 진행된다. 승인된 최신 기획서가 없으면 내용 단계가 거부되고(끄는 플래그 없음), 기존 원고는 `legacy`로 변환만 통과 + 이전 안내. 카드·KeyRef·writer_state 스키마(`SCHEMA_VERSION 0.2.0`)·`draft_outline.json` 형식은 그대로 — 새 파일 형식은 `techdoc-plan/1`·`techdoc-plan-approval/1`뿐.

### Added (v1.12-p6 — 통합 명령 기획 멈춤·autopilot 7번째 트리거·데모 승인 fixture·기존 프로젝트 이전 골격, 결정 E24)

- **기존 프로젝트 이전** `techdoc_core/plan/migrate.py`(`migrate(out_dir) -> Path`·`skeleton_text`·`MigrateError`) + `python -m scripts.plan_gate migrate --doc <out>` — 기획서 없는 기존 출력 폴더의 `draft_outline.json`(없으면 `document_final.json`)·`reference_list.json`·`writer_state.json`에서 사실 칸만 옮긴 `plan/기획서.md` 골격: 제목 · 장(섹션 → `### C<n>.`, subtopics → 장 메모 `>` 줄) · 조사 현황(REF 수·카테고리) · 기존 산출 형식(출력 폴더의 `.html`·`webbook/` → webbook, `.pdf`, `.pptx` — 3절 형식 칸만). 목적·독자·메시지·범위·근거·시각 계획·디자인 방향은 **비움**(추정 금지, P0-01) → V101 막음 → `/techdoc-plan --from-existing` 인터뷰. 기존 카드·KeyRef·원고 JSON은 바이트 그대로, 쓰는 파일은 `plan/기획서.md` 하나. `plan/`이 이미 있으면(빈 사용자 폴더라도) 거부 — 종료 0 만듦 · 1 `plan/` 있음 · 2 옮길 원고 없음. 결정적.
- **이전 안내 문구** — 기획서 없는 기존 원고에서 내용 단계가 막히면 `next_command` = `python -m scripts.plan_gate migrate --doc <out> 뒤 /techdoc-plan --from-existing`(legacy 변환 보고 줄에도 같은 안내).
- **autopilot 7번째 트리거 `plan_stale`** `scripts/autopilot/triggers.py`(`check_plan_stale`·`TRIGGERS` 7종·`evaluate_all` 우선순위 manual_stop → state_corruption → plan_stale → …) — 실행 중 기획서가 승인판과 달라지면(해시·판·`plan.json`·파생 목차) graceful halt + 로그 알림. 러너(`run_iteration`)는 매 wake-up 앞에서 `require_plan(…, "autopilot")`을, chunk 작업 뒤에 `check_plan_stale`을 본다. 승인 없음·불완전은 `plan_not_approved`.
- **autopilot 시작 거부** — `python -m scripts.autopilot`은 승인된 최신 기획서가 없으면 상태·잠금 파일을 만들지 않고 stderr `halt_reason: plan_not_approved`(낡음이면 `plan_stale`)와 `다음:` 줄을 내고 종료 5. autopilot 코드에는 승인 호출·import가 없다(lint).
- **데모 승인 fixture** `tests/fixtures/demo/`(합성 기획서 rev1·관점별 검토 4종·`plan.json`·승인 도장·`derived.json`·파생 `draft_outline.json`·2섹션 × 2카드 `document_final.json`·`reference_list.json`) + 생성기 `tests/demo_fixture.py`(검토 파일 → 승인 CLI `--quote-stdin` → `plan_gate outline`, 도장 시각 `SOURCE_DATE_EPOCH` 고정 — 다시 만들면 같은 바이트). `/techdoc-demo`는 fixture를 복사한 뒤 `plan_gate check --stage render --formats html,md` → `check_quality` → `render`를 **전체 게이트**(`plan: approved rev1`)로 돈다(외부·legacy 통로 아님). 없던 `tests/fixtures/document_draft_mock.json` 참조를 걷어 냄. `.gitattributes`에 `tests/fixtures/demo/** -text`(파생 목차 바이트 해시 보존).
- 테스트 `tests/test_plan_pipeline.py`(`test_r_plan_autopilot_refuses_and_halts_on_stale`·`test_r_plan_autopilot_trigger_count_7`·`test_r_plan_integrated_auto_still_stops_at_approval`·`test_r_plan_demo_fixture_is_approved_and_complete`·`test_r_plan_migrate_leaves_judgement_fields_empty`·`test_r_plan_migrate_refuses_existing_plan`·`test_r_plan_migrate_cards_untouched`·`test_r_plan_legacy_project_gets_migration_hint`). `test_autopilot_runner.py`는 승인 fixture를 autouse로, `test_evaluate_all_returns_none_when_clean`은 승인 fixture로.

- **리뷰 1차** — ① autopilot outline chunk는 러너가 직접 `plan_gate outline`(`write_outline`)으로 승인된 기획서 6절에서 목차를 파생하고 같은 wake-up에 다음 chunk로 넘어감(`/techdoc-outline`으로 보내 되풀이되던 길 제거, 장 구성 없는 덱 기획은 `skipped`) · 명령 문서 `--toc`는 기획 재료일 뿐(장 구성 정본 = 기획서 6절). ② `plan_gate migrate`는 `--yes` 없으면 「이전하면 승인 전까지 렌더·내보내기도 막힌다 — 되돌리려면 plan/ 삭제」만 알리고 아무것도 쓰지 않음(종료 1, `check_migratable` 먼저), legacy 보고 줄에도 같은 알림(`gate.MIGRATE_WARNING`). ③ `/techdoc` 0단계에 멈춤 규칙의 유일한 예외와 새 문서/기존 원고 가르기(`next_command`에 `plan_gate migrate`) 명시. ④ 기존 원고 옆 승인 전 기획서(이전 골격)의 불완전 `next_command` = `/techdoc-plan --from-existing -o <out>`. ⑤ 데모 도장에 검사하지 않는 출처 칸 `origin: tests/demo_fixture.py`, 데모 출력 폴더가 승인된 폴더라는 안내. ⑥ 데모 문서 「render가 종료 5」. ⑦ wake-up당 기획 게이트는 진입 1회 + chunk 뒤 1회(`run_iteration(plan_checked=True)`·`evaluate_all(plan=False)`). ⑧ 데모 원고 섹션 id를 파생 장 id(C1·C2)와 맞춤. 테스트 `test_r_plan_autopilot_outline_chunk_derives_from_plan`·`test_r_plan_autopilot_gate_once_per_side`·`test_r_plan_migrate_cli_requires_yes`·`test_r_plan_review1_docs_and_demo_ids`.

### Changed (v1.12-p6 — 절차 BREAKING(스키마 무변경))

- **`/techdoc` 통합 명령 Phase 2 = 기획** — 옛 「목차 구조 + 계속 진행? [Y/n](기본 Y)」를 없애고 `/techdoc-plan` 흐름(①~⑦)으로 바꿈. 0단계 게이트가 `no_plan`(새 문서)·`incomplete`·`not_approved`면 Phase 2만 돌리고 **승인에서 항상 멈춘다** — `--auto`·`a`(모두 자동)·`s`도 이 멈춤을 건너뛰지 못한다. `stale`이면 개정 흐름만. 사용자가 `/techdoc-plan-approve` 뒤 다시 부르면 `plan_gate outline`으로 목차를 파생하고 Phase 3으로. `--outline FILE`은 기획을 대신하지 않고 6절 초안 재료로만.
- **autopilot** — 트리거 6 → 7(`plan_stale`), 승인 없으면 시작 거부, `autopilot-resume`도 게이트를 다시 보고 `plan_stale`이면 개정 → 재승인 뒤 재개.
- **기존 프로젝트** — `plan_gate migrate`가 만든 골격이 생기면 그 폴더는 「기획 중」이라 legacy 변환(렌더·내보내기)도 승인 전에는 막힌다(노트 6.4). 카드·KeyRef·writer_state·`draft_outline.json` 형식은 그대로.

### Added (v1.12-p5 — `/techdoc-plan`·`/techdoc-plan-approve`·기획 지시문, 결정 E24)

- **새 명령 `/techdoc-plan`** `"<제목>" [--kind book|deck|book+deck] [--formats webbook,pdf,web_deck,pptx] [--levels expert,general,summary] [--toc FILE] [--from-existing] [--revise --why TEXT] [-o OUTPUT]` — 일곱 단계: ① 틀 복사·기존 입력 → ② 인터뷰(빈 칸마다 선택지+권장안, 한 번에 묶어 묻기, 답은 「사용자 답(날짜)」, 추정 금지 — 못 정한 것은 11절 「물을 질문」) → ③ 예비 조사(researcher prelim 모드 1라운드, 질문당 후보 2~3건, `plan/prelim/`만 쓰고 KeyRef 없음, 검색어는 공개 주제어만) → ④ 초안 → ⑤ 다관점 검토(reviewer 기획 모드 — 독자·분야 전문가·편집자·디자이너, 덱이면 청중 → `plan/reviews/<관점>.json`, D9 `finding`) → ⑥ 완전성 검사 V101~V103(막음이면 ②로) → ⑦ `plan_gate status`·`show-token` 출력과 승인 안내를 보이고 **멈춤**(다음 명령·승인을 자동으로 실행하지 않음). 덱 기획은 발표자료 진단·기획 틀(목적 검토용·보고용·장별 파일, 청중·시간)을 인터뷰에 흡수.
- **새 명령 `/techdoc-plan-approve`** `<승인 토큰 8자> [--doc OUTPUT]` — 앞머리 `disable-model-invocation: true`(사용자 전용). 사용자가 친 토큰과 그 메시지 글 그대로를 `plan_gate approve --typed --quote`로 넘기고, 성공 뒤 `plan_gate outline`. 토큰이 없으면 `plan_gate show-token` 요약을 보이고 멈춘다.
- **새 지시문 4종** `prompts/plan_interview.md`·`plan_draft.md`·`plan_review.md`·`research_prelim.md` + 지시문 틀 `prompts/briefs/plan.md`. 에이전트는 셋 그대로 — researcher **Prelim 모드**·reviewer **기획 모드** 절 추가. `check_prompts` 브리프 조립 표에 `techdoc-plan → plan`.
- **P0-15** `must_not/process` 「승인된 최신 기획서 없이 조사·작성·렌더·덱·판을 시작하지 않는다 — 모르는 것은 추정하지 말고 묻는다」(출처 결정 E24) → `principles.md` P0 블록 동기.
- 게이트 `next_command`의 개정 안내를 새 명령 인자(`/techdoc-plan --revise --why "…" -o <out>`)에 맞춤.
- **리뷰 1차** — ① ③을 「조사 질문 초안·예비 조사」로: 메인 세션이 장·근거에서 7절 질문을 짜 사용자 확인을 받은 뒤 prelim에 넘김, 검색어는 제목에서 공개 낱말만(애매하면 묻는다). ② P0-15에 「기획 단계의 예비 조사(plan/prelim/)는 예외다.」(지시문·researcher 절에도). ③ **검토 기록 대조**: 게이트(`approve`·`check`)가 관점별 검토 파일 `plan/reviews/<관점>.json`(`techdoc-plan-review/1`)을 12절 표와 대조 — 파일 없음·판(`plan_revision`) ≠ 기획서 판(stale review)·`must_open`·`verdict` 어긋남이면 막음. 「반드시」는 `고침` + 다시 검토의 `rechecked: true`, 또는 `거절 — 사용자 답(날짜): 「인용」`일 때만 닫힘(`finding_open`). 개정 뒤에는 관점마다 다시 검토. ④ `plan_gate approve --quote-stdin`(`--quote`와 하나만) — 승인 명령은 따옴표 heredoc `<<'TECHDOC_QUOTE'`으로 `$ARGUMENTS` 원문을 넘겨 셸 펼침 없음, 토큰 꼴 `^[0-9a-f]{8}$`를 먼저 검사(틀리면 종료 1, 아무것도 안 씀). ⑤ 승인 명령 인자 `<토큰> [승인 문구…]`, 문구 = 인자 원문. ⑥ 인터뷰는 장 단위로 묶어 한 장에 질문 하나·표 하나, 장별로 나눠 묻기 허용(묶음 수 상한 없음). ⑦ `/techdoc-plan` ⑦은 status·요약만 — 승인 토큰은 승인 명령의 「토큰이 없을 때」 분기에서만.
- 테스트 `tests/test_plan_command.py`(`test_r_plan_command_steps_and_stop`·`test_r_plan_interview_prompt_forbids_guessing`·`test_r_plan_prelim_uses_public_terms_only`·`test_r_plan_prelim_writes_no_keyref`·`test_r_plan_review_prompt_perspectives`·`test_r_plan_prompts_have_principles_include`·`test_r_plan_p0_item_present_and_synced`·`test_r_plan_agent_count_unchanged`·`test_r_plan_approve_command_user_only_wording`).

### Added (v1.12-p4 — 하위 단계 차단: 명령 첫 단계·스크립트 진입점·목차 파생, 결정 E24)

- **진입점 공용** `techdoc_core.plan.gate.require_plan(out_dir, stage, *, formats, level, project)` — 막히면 `PlanGateError`(판정 `result`에 이유·`next_command`). `is_techdoc_project(path)`(`writer_state.json`·`draft_outline.json`·기획 흔적이 있는 `plan/` — 이름만 plan인 폴더는 흔적이 아님) · `check_for_derivation`·`record_derived`(파생 파일 쓰기 + `plan/derived.json` 해시 묶음) · `PLAN_REFUSED_EXIT = 5`. 형식 글(`"webbook,pdf"`)은 쉼표로 나눔(글자 단위로 쪼개지 않음).
- **스크립트 진입점 거부** — `autopilot_step`(JSON `{"status": "halt", "reason": "plan_not_approved"|"plan_stale", "plan_gate", "detail", "next_command"}`)·`merge_research`(조사 단계)·`render`(TechDoc 출력 폴더의 원고 — 형식은 `--webbook`→webbook, `--pdf`→webbook·pdf, `--tree`·`--ir`→md, 그 밖 `--formats`)가 승인된 최신 기획서 없이는 아무것도 쓰지 않고 종료 5. 렌더는 보고 첫 줄에 `plan: approved rev<N>` 또는 외부 원고면 `plan: external`(게이트 밖). 끄는 인자·환경 변수 없음.
- **목차 파생** `python -m scripts.plan_gate outline --doc <out>` — 승인된 기획서 6절 → `draft_outline.json`(기존 `Outline` 형식 그대로: 장 id = 섹션 id, subtopics = 장 주장 + 필요한 근거, 분석 태그 `parse_toc.assign_analysis_tag`, 용어집 = 8절 용어 표) + `plan/derived.json`. 결정적. 기획서에서 만든 것이 아닌 옛 목차(손으로 고친 것·기존 프로젝트)는 덮어쓰기 전에 `plan/history/draft_outline-<해시>.json`에 보관. 승인을 부르지 않는다. 종료 0·1(막음·장 구성 없음)·2(기획서 없음).
- **명령 문서 13종 0단계** — `/techdoc`·`research`·`write`·`review`·`deepdive`·`rewrite`·`enrich`·`resume`·`render`·`autopilot`·`autopilot-resume`·`export-wiki`·`export-notion` 첫 실행 블록이 `python -m scripts.plan_gate check --doc … --stage <단계>`(렌더는 `--formats`)이고 「실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고」. `/techdoc-outline`은 S0 기획 안의 도구로 다시 서술(승인 뒤 목차는 `plan_gate outline`). `/techdoc-deck`은 h5에서 같은 머리 단계.
- **lint 두 규칙** `scripts/check_prompts.py` — `check_plan_gate`(막는 명령마다 첫 실행 블록 = 게이트·단계·멈춤 규칙) · `check_approve_scope`(`plan_gate approve` 글자는 `commands/techdoc-plan-approve.md`에만 — 다른 명령·에이전트·지시문·autopilot 코드 0). 기본 검사에 포함.
- **시험 fixture** `tests/conftest.py::approved_plan` — 실제 `approve` API(완전성·검토·해시 앞 8자·문구 모두 거침)로 찍은 승인 폴더, `outline=True`면 목차 파생까지. 우회 장치가 아니다.
- 테스트 `tests/test_plan_enforcement.py`(`test_r_plan_gated_commands_check_first`·`test_r_plan_approve_only_in_approve_command`·`test_r_plan_entrypoints_refuse_without_approval`·`test_r_plan_outline_derived_from_plan`·`test_r_plan_outline_hand_edit_is_stale`·`test_r_plan_external_render_not_gated_and_reported`·`test_r_plan_no_bypass_flag` 외).

- **리뷰 1차** — ① **기존 원고(legacy) 상태**: 기획 흔적이 있는 `plan/`이 없고 원고(`writer_state.json`·`draft_outline.json`·`document_final.json`·`cards/*_card.json`, `MANUSCRIPT_MARKERS`)만 있으면 `legacy` — 내용을 바꾸지 않는 변환(`LEGACY_STAGES` = render·deck·export_wiki·export_notion)은 통과하고 보고 첫 줄 `plan: legacy — 기존 원고, 새 작업 전 migrate 권장 — <이전 안내>`(`plan_report_line`), 내용 단계는 이전 안내와 함께 막음. 기획 흔적이 생기면 전체 게이트. 기획서 이전의 기존 출력 폴더 렌더가 이 경로. ② 승인된 프로젝트가 스스로 낡지 않게: `extract_glossary`는 기획서 파생 목차(`is_plan_derived`)를 고치지 않고 곁 용어집 `outline_glossary.json`에 더함(`load_glossary`·`export_wiki`가 함께 읽음), `parse_toc -o`는 파생 목차를 덮어쓰지 않고 종료 1, `plan_gate check --outline <파일>`은 승인된 프로젝트에서 파생 목차가 아닌 목차를 `stage_requirement`로 막음(research·write 명령 블록에 씀). 지시문 4종(section_write·review_consistency·edit_rules·abbreviation_rules)에 곁 용어집·기획서 8절 개정 안내. ③ `export_wiki`(vault를 만들기 전)·`export_notion`(보내기 전) 진입점 게이트, 막히면 종료 5. ④ lint 자신의 글에서 승인 하위 명령 글자를 빼 허용 목록 예외 없앰.

### Changed (v1.12-p4 — 절차 BREAKING(스키마 무변경))

- 승인된 최신 기획서가 없는 출력 폴더에서 조사·작성·검토·렌더·autopilot·내보내기 명령과 `merge_research`·`autopilot_step`·`render`(TechDoc 원고) 스크립트가 거부된다. 기존 프로젝트는 기획서를 만들어 승인받은 뒤(`/techdoc-plan --from-existing`, 이전 골격 `plan_gate migrate`는 p6) `plan_gate outline`으로 목차를 다시 파생한다. 카드·KeyRef·writer_state·`draft_outline.json` 형식은 그대로.

### Added (v1.12-p3 — 기획 승인 도장·낡음·개정 `plan_gate`, 결정 E24)

- **승인 도장** 새 `techdoc_core/plan/gate.py` `approve(out, typed=, quote=, mode="직접")` — 방식 「직접」만(위임·일괄 거부), 승인 문구 있음, 입력 8자 = `plan_sha256[:8]`, 필수 관점 검토(독자·분야 전문가·편집자·디자이너, 덱 형식이면 청중) 기록과 「반드시」 미해결 0(읽지 못한 수는 0이 아님), 완전성 V101~V103 막음 0(프로젝트 설정 층 사전으로)일 때만 `plan/approval.json`(`techdoc-plan-approval/1`: `revision`·`plan_sha256`·`typed`·`by: user`·`mode: 직접`·`at`·`quote`)을 쓰고 `plan/plan.json`과 승인판 사본 `plan/history/rev<N>/`을 남긴다. 거부는 `PlanApprovalError(reason)`. 이미 승인된 판·승인 뒤 고친 판은 개정을 거쳐야 다시 승인. 도장을 찍는 길은 승인 명령 하나 — 에이전트·autopilot·다른 명령·지시문에 승인 호출이 없음을 시험으로 고정.
- **단계 게이트** `check_gate(out, stage, formats=, level=) -> GateResult{ok, reason, detail, next_command, plan}` — 이유 `no_plan`·`incomplete`·`not_approved`·`stale`(지금 해시 ≠ 승인 해시 · 판 불일치 · parse(기획서.md) ≠ plan.json · `derived.json` 파일 해시 불일치)·`stage_requirement`(덱 ⇒ 덱 절, 판 ⇒ 판 절에 그 수준, 렌더 ⇒ 형식이 3절에). 끄는 플래그·환경 변수 없음. 외부 원고 변환: 렌더·덱 단계가 TechDoc 프로젝트 흔적(`writer_state.json`·`draft_outline.json`·`plan/`) 없는 폴더를 받으면 `reason: external`·`plan: external`로 명시(작업 단계는 이 판정을 쓰지 않음).
- **개정** `revise(out, why=)` — 승인판 사본과 지금 기획서를 견주어 영향 보고 `plan/history/rev<N>/impact.json`(`changed_messages`·`changed_chapters`·`changed_visuals`·`chapters_to_rewrite`·`deck_changed`·`editions_changed`, 자연 정렬·시각 없음)을 쓰고, 승인 도장을 그 폴더로 옮기고, 개정 이력에 판 N+1 행을 더한다. writer_state는 건드리지 않는다.
- **CLI** 새 `scripts/plan_gate.py` `{parse|status|check|approve|revise} --doc <out>` — 종료 0 통과 · 1 막음 · 2 기획서 없음 · 4 설정 오류(인자·단계 이름·`techdoc.project.yaml`). `check`는 이유 한 줄 + `다음:` 한 줄, `--json`.
- **리뷰 1차** — 도장이 있어도 `check`가 매번 V101~V103·검토 조건을 다시 보고 도장 칸(typed = 해시 앞 8자·문구·ISO 시각·by·mode·판)을 검사(손으로 쓴 도장은 막음을 덮지 못함, `stamp_problems`) · 승인 토큰(해시 앞 8자)을 기계용 출력(check·status·parse·next_command·JSON — `GateResult`에서 해시 칸 뺌)에 싣지 않고 사람이 읽는 요약 `plan_gate show-token`에만 · P0 `P0-14` 「기획 승인 명령(approve)을 에이전트가 직접 실행하지 않는다」(출처 결정 E24, 남은 위험은 설계 노트 6.3) · 파생 목차가 있는데 `derived.json`이 없거나 목록에 없거나 `plan_sha256`이 비면 낡음 · 문서 폴더·외부 판정은 위로 프로젝트 경계(`techdoc.project.yaml`·`.git`, 또는 `--project`)까지 같은 사슬로(`out/cards`가 `out/plan`을 찾음) · 렌더는 형식 필수, 형식 이름 → 매체 표 `FORMAT_MEDIA`(`plan_media_for`) · 판 단계 expert는 원본(2절에 있으면 통과) · 읽지 못하는 도장은 승인 없음 + 다시 승인 때 `history/corrupt-approval-*.json`으로 비켜 둠 · 해시 정규화가 파일 끝 줄바꿈 하나의 있고 없음을 무시(`hashing.py`).
- 테스트 `tests/test_plan_gate.py`(`test_r_plan_approve_requires_complete`·`test_r_plan_unanswered_question_blocks_approval`·`test_r_plan_approve_requires_reviews_no_must_open`·`test_r_plan_approve_wrong_typed_hash_refused`·`test_r_plan_approve_mode_only_direct`·`test_r_plan_edit_after_approval_is_stale`·`test_r_plan_json_tamper_is_stale`·`test_r_plan_revise_keeps_history_and_reports_impact`·`test_r_plan_revise_then_reapprove_passes`·`test_r_plan_stage_requirements`·`test_r_plan_check_exit_codes`·`test_r_plan_impact_deterministic` 외).

### Added (v1.12-p2 — 기획서 완전성 게이트 V101~V103, 결정 E24)

- **완전성 게이트 3종**(본체 막음, 입력 `plan`) 새 `techdoc_core/qc/gates/plan.py` — 문서 폴더 `plan/기획서.md`를 결정적 파서로 읽은 `PlanDoc`을 본다. **V101 필수 항목**: 설계 노트 2.2 표의 「찼다」 기준(목적·독자·형식·메시지·범위·장/원고 진단·조사 질문과 예비 조사 판정·문체·디자인·완료 조건·위험 대응·물을 질문의 답·필수 관점 검토와 「반드시」 미해결 0·개정 이력 판 1) · 자리표시(`미정`·`TBD`·`추후`·`검토 중`·`??`·`…`·`○○`)·`[추정]`은 그 절을 빈 것으로 · 메시지 0개 막음, 3~7개 밖은 경고(「묶기 권장」 — 자르지 않음, P0-02) · 파서 알림 가운데 필수 절의 `malformed_row`·`empty_value`는 막음, 그 밖은 경고 · 읽지 못한 숫자(`None`)는 0이 아님. **V102 연결**: 메시지마다 장 ≥1·장마다 메시지 ≥1·장마다 근거 ≥1과 그 근거의 조사 질문 ≥1·장마다 시각 계획 ≥1(「보여 주는 것」+「독자가 이해하게 되는 것」 둘 다, `시각 없음`은 이유 + 디자이너 관점 검토 동의)·예비 조사 `no` 장은 범위 밖 또는 위험 대응. **V103 변형 일관**: 독자 수준 ⊆ 형식 수준 · 종류 ↔ 덱 형식 · 덱 형식 ⇒ 덱 절(청중·분·흐름 항목마다 메시지 id, 모든 메시지가 흐름에 ≥1) · 일반용·요약본 ⇒ 판 절(그 수준 키) · 「이해」 칸이 V95 배치 표지어(`caption_layout_words`)뿐이면 경고(요구 R6-2 앞당김). 경고 항목은 알림 지적이라 그것만 있으면 행이 경고로 낮아진다. 지적 위치 `기획서:<절>[/<장>[/<시각>]]`, (위치, 글) 고유(F111 규약).
- **기획서 어댑터** 새 `techdoc_core/qc/adapters_plan.py`(`build_plan_model(out_dir) -> PlanDoc | None`·`load_plan`) — 문서 모델에 `plan`·`plan_error`. 기획서가 없으면 V101~V103 「대상 없음」(단계 거부는 `plan_gate` 몫), 읽지 못하면 V101 막음 1건. 자리표시 층 사전 `bundles/core/dicts/plan_placeholders.json`.
- **기획 단계 qc** — 원고(카드·렌더 트리·md 원고) 없이 기획서만 있으면 입력 없음(종료 2)이 아니고, 엔진이 원고 게이트를 「기획 단계 — 원고 없음」(skip)으로 끄고 기획 게이트만 판정한다. 게이트 명세 입력 값에 `plan` 추가. 게이트 100 → 103종.
- **리뷰 1차** — 기획 단계 판정은 원고도 없고 기획 다음 단계 산출물(`writer_state.json`·`plan/approval.json`·`document_*.json`·카드 폴더)도 없을 때만(있으면 예전처럼 입력 없음 종료 2), 판정하면 실행 경고에 「기획 단계로 판정 — 원고 없음(찾은 경로 …)」, 사람용 표는 끈 원고 게이트를 한 줄로 접음 · 자리표시는 칸 전체가 자리표시뿐일 때만 막고 `TBD`·`??`·`○○`·`[추정]`은 어디서든 막음, 문장 안의 「미정·추후·검토 중·…」은 경고(사전 `anywhere` 목록) · 판 절은 책 형식(webbook·pdf)에 일반용·요약본이 있을 때만(덱만 만드는 기획은 판 절 없음) · `sections.yaml` 찼다는 기준에 행마다 채울 칸(사전 지식·방식·이유·대응·뜻·출처 유형)을 적음.
- 테스트 `tests/test_qc_plan.py`(`test_r_plan_placeholder_and_guess_marker_block`·`test_r_plan_message_count_outside_3_7_warns_not_blocks`·`test_r_plan_visual_needs_reader_understands`·`test_r_plan_visual_none_needs_designer_agree`·`test_r_plan_deck_flow_covers_all_messages`·`test_r_plan_levels_match_editions`·`test_r_plan_layout_only_understanding_warns`·`test_r_plan_absent_is_no_target`·`test_r_plan_gates_unique_findings` 외).

### Added (v1.12-p1 — 기획서 형식 `techdoc-plan/1`·결정적 파서·틀, 결정 E24)

- **기획서 형식** 새 `techdoc_core/plan/`(`model`·`parse`·`hashing`) — 정본 `plan/기획서.md`(사람이 고침)를 `parse_plan_md`가 `PlanDoc`(`schema: techdoc-plan/1`: 목적·독자 수준·형식·메시지·범위·장(메시지·주장·근거·시각 계획 「보여 주는 것」+「독자가 이해하게 되는 것」)·조사 계획·문체·디자인·품질·위험과 물을 질문·덱?·판?·검토·개정 이력·`source_sha256`)으로 읽고, `write_plan_json`이 `plan/plan.json`(키 정렬·`\n`·시각 없음 — 같은 기획서 → 같은 바이트)을 쓴다. 덱만 만드는 기획(`종류: deck`)은 「장 구성」 자리에 「원고 진단」(`manuscript`). 모르는 절·라벨·표·줄은 조용히 버리지 않고 `PlanParseWarning`, 무조건 필수 13절 제목 누락·절 중복·머리말(제목·종류) 오류는 `PlanParseError(절 id)`. 빈 칸·조건부 절(덱·판)·열거 값 판정은 완전성 검사(V101~V103) 몫 — 파서는 너그럽게 읽고 읽지 못한 숫자는 0이 아니라 빈 값(`None`).
- **정규화 해시** `normalize_plan_text`·`plan_sha256` — BOM·CRLF·줄 끝 공백은 무시, 내용이 바뀌면 바뀜(승인 도장·낡음 판정 기준). 줄 앞 들여쓰기·빈 줄·파일 끝 줄바꿈·유니코드 정규형·안내 줄·주석은 내용으로 봄.
- **리뷰 1차** — 칸 수가 머리와 다른 표 행(빠진 칸·이스케이프 안 한 `|`)은 빈 칸으로 채우거나 밀린 값을 넣지 않고 값 없는 행 + 알림 `malformed_row` · 이유 없는 `시각 없음 이유:`는 시각 계획으로 세지 않음 · 파서 알림을 `PlanDoc.parse_warnings`(`{line, section, code, message}`, 경고 필터와 무관하게 빠짐없이)에 남김 · 「원고 진단」 제목은 `종류: deck`일 때만(아니면 알림 `alt_title`) · 틀 10절 라벨을 쉬운 말로(「최우선 규칙 확인」·「검사 집행 수준」, 옛 라벨도 읽음).
- **틀·절 정의** 새 `bundles/core/plan/plan_template.md`(절 13 + 덱 기획·판 기획, 빈 칸 안내는 쉬운 평서문 `>` 줄) · `bundles/core/plan/sections.yaml`(`techdoc-plan-sections/1`: 절 id·제목·필수·조건 `when: formats∋deck`·`levels∋general|summary`·찼다고 보는 기준). 카드 스키마(`SCHEMA_VERSION 0.2.0`)·`draft_outline.json` 무변경.
- 테스트 `tests/test_plan_parse.py`(`test_r_plan_template_has_all_sections`·`test_r_plan_parse_full_fixture`·`test_r_plan_missing_required_section_errors`·`test_r_plan_unknown_section_warns`·`test_r_plan_hash_ignores_crlf_and_trailing_space`·`test_r_plan_json_deterministic`·`test_r_plan_no_card_schema_change`·`test_r_plan_template_no_domain_words` 외), 합성 기획서 `tests/fixtures/plan/plan_full.md`.

### Added (v1.12-f2-3 — 반복 실수 후보 `qc --recurring`, 요구 R1-3)

- **반복 실수 후보 집계** 새 `techdoc_core/qc/recurring.py`(`aggregate`·`write_report`·`find_reports`) + `python -m scripts.qc <root> --recurring [qc_report.json …]` — 게이트를 돌리지 않고 qc 보고 여럿(문서·판·회차)을 읽어, 같은 규칙 id(게이트 id·`PLG-*`)가 서로 다른 문서 `min_docs`(기본 3) 이상 또는 한 문서의 판·회차 `min_editions`(기본 2) 이상에서 지적되면 후보로 `recurring_report.json`(`techdoc-recurring/1`)·사람용 `recurring_report.md`에 싣는다. 항목: 문서·판·보고·건수·세부 규칙 건수(V94 `TR-01` 꼴)·보기 자리 ≤5(문서마다 돌아가며)·`already_p0`·`p0_ids`·`findings_refs`·맞는 교정기·P0 초안(principles.yaml 형식 검사를 통과하는 꼴). 이미 P0 출처인 규칙은 「이미 P0 — 그래도 되풀이됨」으로 따로(게이트 수준 올림 후보). **보고만** — principles.yaml은 쓰지 않고 승격 절차(확인 → 항목 추가 → `check_prompts --sync-p0` → findings 기록)를 찍는다. 입력 순서와 무관한 정렬 출력·같은 파일 한 번만. 종료 코드 0·2(보고 없음)·4(설정 오류).
- P0 출처 꼴(`principles.SOURCE_RE`)이 모든 게이트 id를 받는다 — `V41W`·`VC-A~E`(시리즈 측정에서 VC-C 초안이 출처 꼴 검사에 걸림). P0 id는 여전히 출처가 아니다.
- 설정 `extra.recurring.{min_docs, min_editions}`(1 이상 정수 형식 검사). qc 보통 실행에 `--doc`·`--edition` — 보고에 문서·판 이름을 적어(적었을 때만 키를 더함) `--recurring`이 판을 가른다. 판 이름이 없는 보고는 문서마다 한 판으로 접는다(회차는 `runs`로만 — 같은 문서를 다시 돌린 것은 후보가 아님), 같은 문서·판·결과의 보고는 한 번만 셈, 루트 끝 이름이 겹치면 경로 끝 마디를 늘려 가르고 경고.
- **분량 게이트** — 게이트 명세 새 필드 `measure: size`(`GateSpec.measure`)를 `PLG-RD-text_wall`·`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`에 달고, `--recurring`은 이들을 「분량 게이트 — P0 승격 대상 아님」(`size_rules`, `size_rule: true`)으로 따로 묶어 보존 문구 초안(모자라면 보강·넘치면 별첨·시각화로 나눔 — 자르거나 메우지 않음, P0-02)만 싣는다. P0 출처는 규칙 id 단위(세부 규칙만 단 P0은 다른 세부 규칙을 가리지 않음, `p0_sub_rules`). md 초안은 「자리표시」로 표시.
- 테스트 `tests/test_qc_recurring.py`(`test_r1_3_recurring_aggregates_across_docs`·`test_r1_3_recurring_across_editions`·`test_r1_3_threshold_from_config`·`test_r1_3_existing_p0_marked`·`test_r1_3_no_auto_promotion`·`test_r1_3_order_independent` 외). 비공개 회귀 측정(원본·principles.yaml 불변, 결정성).

### Added (v1.12-f2-2 — 본체 교정기·qc_fix, 도구 규칙 ↔ 교정기 대응표)

- **본체 교정기** 새 `techdoc_core/qc/fixers/`(설계 D18) — 게이트가 찾고 교정기가 고친다. 공통 규약: 규칙 id 동반 · 기본 dry-run · 바꾼 자리를 D9 지적 꼴(`{id, source: fix, rules[], layer, severity, nature, loc, msg, suggestion, decision}`, `techdoc-fix/1`)로 · 멱등(두 번째 변경 0) · 렌더되는 카드 칸만(설정 `render.fields` 포함) · 코드 울타리 안은 두기(W-088) · 덧붙이는 교정기는 원문 글자 다중집합 보존 확인 · 직렬화 왕복이 안 되는 카드 파일은 쓰지 않고 보류.
  - `FX-ledger`(W-021) — 사람이 쓴 치환 대장 `{id, card, before, after, field?, values_change?}` 적용. 행마다 그 카드에서 정확히 한 곳, 이미 적용된 행은 건너뜀, 값·출처·도표 번호(숫자·`REF-…`)가 바뀌면 보류(사실 정정은 `values_change: true`).
  - `FX-terms`(P-003·V93) — 용어 대장 버린 말 → 핵심어, 단위 변이 꼴 → 정본 꼴. 받침이 달라져 뒤 조사를 갈라야 하면 보류(W-008), 뜻 한정 버린 말은 두기.
  - `FX-abbr_origin`(Q3-010·V64) — 약어 장 첫 풀이에 영문 원어(「풀이(약어, 원어)」·「주: 약어(원어):」). 사전은 층 사전 `dicts/abbr_origin.json` 또는 `--abbr-dict`, 같은 약어가 뜻마다 다르면 `[{ko, origin}]` 문맥표(못 고르면 보류). 「(원어, 약어)」도 첫 풀이로 셈, 약어표 카드(`extra.terms.abbr_rule_sentence`)·표 행 제외.
  - `FX-figure_call`(Q7-006·V6) — 본문이 부르지 않는 도표에, 아래 설명 문단 첫 문장 끝(인용 표기 앞)에 「(표 N)」을 덧붙임. 설명 문단이 없거나 목록·상자면 보류(설명은 사람이). V6와 같은 판정(`captions.uncalled_captions`).
- **근거 있는 것만 적용(리뷰 1차, P0-01)** — 바꿈마다 `confirmed`(문서 자체·확정 대장이 뒷받침)를 달고, 근거 없는 바꿈은 `--apply`로도 쓰지 않고 「제안(확인 필요)」으로 남긴다. 사람이 dry-run 지적 id로 하나하나 승인(`--accept FIX-0003,…`)한 것만 적용(지적 id는 dry-run과 --apply에서 같음). FX-abbr_origin은 문서 안 정의(「풀이(약어, 원어)」·「(원어, 약어)」·「주: 약어(원어): 풀이」·약어표 행 — 원어가 약어 머리글자와 맞는 것만)와 한글 풀이 중심 말이 같을 때만 적용하고, 사전에만 있는 원어는 제안, 문서 정의가 여럿·사전과 어긋남·괄호 앞이 한글 풀이 아님(「회사 B(SOP)」)·원어가 이미 같은 줄 앞이나 「주:」 풀이에 있음·풀이 말이 다름은 보류. 사전 없이도 문서 정의만으로 돈다.
- **리뷰 2·3차** — 풀이가 **그대로** 같을 때만 원어 적용(빈칸만 무시, 아무것도 자르지 않음). 마지막 낱말만 같거나 꾸밈·이음말을 잘라 내야 같아지면 제안(「물 관리 시스템(WMS)」 ↔ 「창고 관리 시스템」, 「토양의 …」 ↔ 「창고의 …」, 「토양 및 …」 ↔ 「창고 및 …」). 승인 오류는 낡은 id와 확정 제안 id(승인 불필요)를 갈라 알림. 리뷰 4차: 풀이 왼쪽 경계가 깨끗할 때만(글·줄 처음이나 문장부호 뒤, 첫 낱말이 이음말 아님) 적용 — 괄호·따옴표·영문·빗금에 붙은 풀이(「(토양)의 …」·「IoT …」·「토양/창고 …」)는 꾸밈이 잘린 것일 수 있어 제안, 정의 쪽도 같은 규칙. dry-run 표 결정 이름은 「적용 예정(근거)」·「제안(승인 필요)」. 제목·표제·상자 제목에는 원어를 넣지 않음(제안만). 지적 id는 내용 주소(`FIX-` + 교정기·카드·글 칸·바꿀 글·바꾼 글의 해시 10자)라 다른 제안을 적용한 뒤에도 같은 제안을 가리키고, 지금 제안에 없는 `--accept` id는 아무것도 쓰지 않고 거부(종료 코드 4). 가림 규칙은 V93·V94 `_clean`과 교정기가 한 곳(`qc.gates.terms.INLINE_MASKS`·`protected_spans`)을 씀(게이트 동작 불변). `.bak`은 없을 때만 만들어 가장 처음 원본을 지킴.
- **원문 보호(리뷰 1차)** — 교정기는 V93이 가리는 자리(인용 `>`·코드·수식·인용 표지·저자-연도 괄호·링크·그림·태그·굵게 쓴 이름, 대장의 다른 핵심어 「섹션 구조」)를 건드리지 않는다(`protected_spans`).
- **적용 안전(리뷰 1차)** — 원자 쓰기(임시 파일 → `os.replace`), 바꾸기 전 파일 `<이름>.bak`(보고 `backups`), 여러 파일 중 하나라도 실패하면 이미 바꾼 파일을 되돌림. FX-ledger는 글이 줄어드는 행(지움·줄임)을 `delete: true` 없이는 적용하지 않음(보류), 이미 적용된 행은 조용히 건너뜀.
- **`scripts/qc_fix.py`** — `python -m scripts.qc_fix <root> [--fixers …] [--apply [--accept FIX-…]] [--ledger …] [--abbr-dict …] [--json …] [--list]`. 종료 코드 0(고칠 것 없음·적용함)·1(dry-run에 고칠 자리 — 검사기로 쓸 때, W-077)·2(입력 없음)·4(설정·입력 오류).
- **qc 교정기 제안** — `/techdoc-qc`가 fail 게이트의 규칙 id(규칙 없는 게이트는 게이트 id)로 맞는 교정기를 `[교정기 제안]` 줄과 `qc_report.json` `fix_suggestions`로 제안만 한다(실행 안 함).
- **도구 규칙 ↔ 교정기 대응표** — `bundle_split` 공개판이 도구 집행 항목을 종류 `{tool: 교정기|검사기|생성기, level}`(세부 도구 이름은 비공개, 교정기 종류인데 본체 교정기가 없으면 `pending`)와 본체 교정기 연결 `{fixer: FX-…}`로 싣고 `bundles/core/rules.yaml` 재생성(차이는 이 항목뿐 — 도구 집행 규칙 25건·교정기 연결 규칙 5건, 모두 28건). private 분할 보고 `tool_rules`(대장 도구 집행 106건의 종류·교정기). 사람 검토 연결과 함께 F104 기대 ③④가 채워짐 (findings F104)
- F105 부분 대응 — 5편 이상 공통 교정기 40종(카드 표기 33종은 고유 664종 = 539 + 85 + 40과 맞지 않아 다시 셈)을 편 사이 diff로 가르고 같은 일을 하는 엔진 넷을 본체로 옮김(나머지는 편 데이터·일회성·내용 삭제·서지 외부 확인이라 편 고유). 남은 것: 2~4편 85종 본체/편 고유 판정(사람, 목록은 private `regression/fixers_survey.py`) · 1편 539종 보관(T8).
- 테스트 `tests/test_qc_fixers.py`(`test_f105_fixer_idempotent`(교정기마다)·`test_f105_dry_run_default`·`test_f105_dry_run_default_cli`·`test_f105_fix_findings_format`·`test_f104_tool_rules_mapped_to_fixers` 외 교정기별 보존·보류·문맥 시험, 리뷰 1차 `test_c1_*`(사전만 원어는 제안·문서 정의 적용·어긋남·이름 뒤 괄호·원어 곁에 있음 보류·`accept` 항목 승인·재실행 때 근거가 늘지 않음·머리글자 아닌 괄호는 정의 아님)·`test_c2_*`(인용·코드·굵게·인용 표지·다른 핵심어 미변경)·`test_i3_*`(백업·강제 실패 되돌림)·`test_i4_*`(지움 행 `delete: true`)), `tests/test_bundle_split.py::test_f104_reword_enforce_override_keeps_tool_and_fixer_links`. 기존 시험 `test_public_rule_keeps_only_public_fields`·`test_f104_public_rule_keeps_review_with_perspective`·`test_public_core_rules_have_no_private_fields`를 의도적으로 고침(도구 집행은 종류로 남김).

### Added (v1.12-f2-1 — 원칙 주입·P0 최우선 규칙·지시문 틀·include lint)

- **원칙 파일** 새 `prompts/_shared/principles.md` — P0 블록 · 핵심 규칙 셋(품질·일관성·쉬운 말, 중복성 배제는 품질 아래) · 세 물음(지금 / 미래 / 그 분야의 실무자 — 인공지능 시대 전제) · 판단 우선순위(원문 > 확정 규칙 > 사용자 결정 > 검토자 제안 > 작성자 판단) · 세부 규칙 대응표(no_ai_inference·style.yaml replace_hint·citation_rules·terminology_rules·data_boundary·design_review). 본체 문구에 분야 낱말 없음.
- **P0 최우선 규칙(요구 R1-1)** 새 `bundles/core/principles.yaml`(`techdoc-principles/1`: `id P0-NN`·`kind must_not|must`·`area content|design|style|process`·한 줄 `text`·`why`·`source`·`since`) — 「반드시 하지 말 것」 8(근거 없는 사실·분량 맞추려 자르기·번역투와 명사 나열(V94)·그림 설명 배치 나열(V95)·`[REF-xxx]` 마침표 뒤·버린 동의어(V93)·원고 표기를 독자 표기로·**데이터 외부 반출(P0-08, 세부 `data_boundary.md`)**), 「반드시 할 것」 5(평서문·쉬운 말·한 문장 한 생각 · 표·그림·도식으로 이해 돕기 · 표·그림 앞뒤 해석 · 내용·디자인 품질 우선 · 그 분야의 실무자가 바로 쓸 수 있게). 항목마다 출처(요구 id·findings·qc 규칙 id) — 반복 실수 승격(f2-3 `qc --recurring`)이 여기에 더한다.
- **층 로더** 새 `techdoc_core/principles.py`(`merge_layers`·`load_principles`·`render_p0_block`·`render_principles`) — 본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트의 `principles.yaml`. 아래 층은 더하기만, 본체 P0을 바꾸거나 끄려면(`off: true`) `override: true` + `why`, 없는 항목 끄기는 오류. 분야 묶음 `words.practitioner`가 「그 분야의 실무자」 낱말을 덮어씀.
- **include lint** 새 `scripts/check_prompts.py` — `agents/*.md`·`commands/*.md`·`prompts/*.md`·`prompts/briefs/*.md` 머리(앞머리 뒤 첫 줄)에 `<!-- techdoc:include principles -->` + 원칙 파일 참조 줄이 없으면, P0 블록이 yaml과 어긋나면, 지시문 틀 자리가 빠지면 종료 1. `--sync-p0`(id 정렬·결정적 다시 쓰기) · `--fix-includes`(멱등, 작업 사본 줄바꿈 유지) · `--project <root> --print`(층을 겹친 원칙 — 메인 세션이 서브에이전트 브리프 머리에 넣음).
- **주입** — agent 3·명령 20·지시문 28 머리에 include 표지(복사 아닌 참조 한 줄). writer·reviewer·researcher의 핵심 참조 첫 줄이 원칙 파일, reviewer는 P0 어긋남을 「반드시」로 지적. `data_boundary.md`는 P0-08 세부로 남고 에이전트 참조도 그대로. 에이전트 출력 JSON 블록은 바이트 그대로(해시 시험).
- **브리프 조립(리뷰 1차)** — 서브에이전트를 부르는 명령 8종(`/techdoc`·`-outline`·`-research`·`-write`·`-rewrite`·`-deepdive`·`-enrich`·`-review`)에 `<!-- techdoc:brief-assembly -->` 절: `python -m scripts.check_prompts --project <project_root> --print` 출력 전문 + 맞는 `prompts/briefs/<단계>.md` 틀로 브리프를 만든다(autopilot은 이 명령들을 거친다는 안내). `check_prompts`가 절·명령·틀 누락을 잡는다. 아래 층 새 id는 층 머리글자(`P0-K01`·`P0-D01`·`P0-S01`·`P0-P01`, 본체만 `P0-NN`), 새 id에 `override`·끈 id를 override 없이 다시 켜기는 오류, 출처 꼴을 좁힘(P0 id는 출처 아님), 데이터 반출 출처 `요구 R0`, P0-12에 행동 문장(보존형 처리 선택·기한 위해 기준 낮추지 않음).
- **지시문 틀** 새 `prompts/briefs/{outline,research,write,review,render,deck,edition}.md` — 목표·입력·산출·끝 기준·관련 규칙 id(P0 id·qc 게이트 id) 자리. deck 틀은 `/techdoc-deck`이 쓰고, edition 틀은 다음 판의 수준별 판 명령을 위해 미리 둔다(v1.12에서는 쓰지 않음, `plan.md`는 p5).
- 원칙 주입·단계별 지시문 틀·주입 누락 lint가 없던 문제 — 시리즈가 브리프마다 손으로 넣던 원칙을 한 곳에서 자동으로 (findings F103)
- 테스트 `tests/test_prompts_principles.py`(`test_f103_all_prompts_have_include`·`test_f103_missing_include_fails_lint`·`test_f103_principles_no_domain_words`·`test_f103_domain_words_override_practitioner`·`test_f103_briefs_fields`·`test_f103_agent_output_schema_unchanged`·`test_r1_p0_items_have_kind_and_source`·`test_r1_p0_data_boundary_is_p0_must_not`·`test_r1_p0_block_in_sync_with_yaml`·`test_r1_p0_out_of_sync_fails`·`test_r1_p0_injected_in_all_writer_reviewer_prompts`·`test_r1_p0_lower_layer_cannot_drop_without_override`·`test_r1_p0_deterministic_sync`·`test_r1_project_print_merges_layers`).

### Added (v1.12-f14 — V87 TechDoc 표준 계획 문서 인용을 문서 종류 기본 꼴로)

- **문서 종류 기본** — `bundles/kinds/tech_report/kind.yaml`·`methodology/kind.yaml`에 `extra.leak.plan_docs: [PRD.md, progress.md, writing_plan.md, toc/toc.md, checkpoints/]`. 설정 없는 플러그인 프로젝트(기본 `tech_report`)에서 「PRD §1.2」·「PRD REQ-003」 같은 절·요구 번호 인용과 표준 계획 문서 이름이 독자 글에 새면 V87이 잡는다. 본체(문서 종류 묶음 없음)에는 두지 않아 분야 무관 문서의 「PRD」 일반어 오탐을 피한다.
- **V87 `plan_docs` 꼴** — 경로가 든 이름(`toc/toc.md`)은 파일 이름 그대로만, `/`로 끝나는 이름(`checkpoints/`)은 폴더로 보고 그 글자로 시작하는 경로(`checkpoints/0001.json`)도 센다. 「PRD」 낱말만·괄호 속 영어 낱말(progress)·코드·링크 주소는 세지 않는다.
- **명령 문서** — `commands/techdoc-qc.md`에 프로젝트 고유 계획 문서를 `extra.leak.file_patterns`로 더하는 `techdoc.project.yaml` 예(목록인 `plan_docs`를 적으면 문서 종류 기본이 통째로 바뀌므로).
- 측정(읽기 전용) — 비공개 회귀 측정에서 기존 V87 건수 그대로(시리즈 층 설정 추가 없음), 계획 문서 인용은 설정 없이 잡음.
- 기존 시험 `test_defaults_without_config`를 의도적으로 고침(tech_report 묶음 extra 키에 `leak`).
- V87 기본 작업 파일 목록에 TechDoc 계획 문서 인용이 없던 문제 — 표준 계획 문서와 「PRD §n」·「PRD REQ-n」을 문서 종류 기본 꼴로, 프로젝트 고유 문서는 `file_patterns` 설정 예 (findings F115)
- 테스트 `tests/test_f115_plan_docs.py`(`test_f115_prd_section_ref_flagged_in_tech_report`(tech_report·methodology)·`test_f115_plan_doc_names_flagged`·`test_f115_project_plan_docs_via_file_patterns`·`test_f115_command_doc_has_example`).

### Fixed (v1.12-f13 — V24 「보인다」 자칭 꼴 · V56 자기 선언 사전화)

- **V24 「보인다」** — 추정 표현(「…로 보인다」·「…어 보인다」·「…처럼/듯 보인다」)과 겹쳐 v1.11에서 넣지 않았던 「보인다」를, 주어가 자칭(「이 장·절·섹션·문서」 + 은·는·이·가·에서는)이고 같은 절 안(쉼표·마침표·연결 어미 「…고·며·지만·는데·으나·면서」로 끊기지 않음)에서 목적어 꼴(「…을/를·…지·…만·…도 보인다」)일 때만 잡는다. 낱말은 층 사전 `bundles/core/dicts/meta_self_reference.json`의 새 칸 `clause_nouns`·`clause_verbs`, 설정 `extra.prose.selfref_clause_verbs`(문자열 목록, `[]`이면 끔)가 통째로 바꾼다. 같은 자칭 주어에서 동사 꼴과 「보인다」 꼴이 함께 맞으면 지적 하나(F111).
- **V56 사전화** — 자기 선언 꼴 `SELF_DECL`을 같은 사전의 `self_declaration`(정규식 조각 목록)으로 옮김. 아래 층 사전이 목록을 통째로 바꾼다. 본체 기본은 v1.11 꼴과 글자 그대로 같다(시험) — 시리즈 V56 건수 불변.
- 측정(읽기 전용) — 추정 표현 오탐 표본 20문 0건. 비공개 회귀 측정에서 「보인다」 새 지적 0(시리즈 층 설정 추가 없음). 문체 금지 목록 V94(`style.yaml`)에는 자칭 서술 규칙이 없어 겹침 없음.
- **리뷰 1차** — 「보인다」 목적어 꼴이 주어가 자칭인지 보지 않던 오탐(「이 절에서는 국내 사례가 높은 성장세를 보인다」·「이 문서가 다룬 품종은 높은 수량을 보인다」): 「…에서는」 장소 틀을 주어에서 빼고, 「…을/를·만·도 보인다」는 사이에 다른 주어·주제어(「…은·는·이·가 」)가 끼면 끊음(안긴 물음절 「…는지·…는가를 보인다」만 그 안의 주어를 허용). 연결 어미 「…고·며」는 용언 어간 뒤에서만 끊어 「최고·참고」에서 끊기던 놓침(「이 장은 최고 수준의 정확도를 보인다」)을 고침. 관형형 「높은·같은」 뒤 목적어는 받아들인 놓침. 시리즈 재측정 0건 그대로.
- V24·V56 자칭 서술·자기 선언 꼴이 좁던 문제 — v1.11의 낱말·꼴 확장에 「보인다」 자칭 꼴과 V56 사전화를 더함 (findings F114)
- 테스트 `tests/test_f114_self_reference.py`(`test_f114_boinda_self_reference_caught`·`test_f114_boinda_estimation_not_flagged`·`test_f114_boinda_same_clause_only`·`test_f114_boinda_list_from_dict_and_config`·`test_f114_v56_patterns_from_dict`·`test_f114_v56_dict_default_same_as_before`·`test_f114_self_decl_fallback_matches_dict_default`·`test_f114_two_selfref_forms_same_place_counted_once`).

### Added (v1.12-f12 — V88 장 안 틀 되풀이)

- **V88 장 안 틀** — `repeat.within_chapter_frames`: 서로 다른 머리 `frame_heads`(기본 3)개가 같은 차례로 한 장 안에서 새 설정 `extra.repeat.frame_repeats_in_chapter`(기본 2, `0` = 끔, 1은 설정 오류)번 이상 나오면 그 장에 지적 하나(겹치지 않게 센 횟수를 글에). 분할 L1~L3마다 6블록 표제를 되풀이해 머리 하나는 장 안 3번이라 「3회 초과」에 안 걸리던 꼴을 잡는다. 허용 머리(`allow_heads`·`block_heads`)는 틀 차례에서 그대로 빠진다. 같은 장의 같은 틀(머리를 나누는 틀)은 장을 가로지르는 지적으로 다시 세지 않는다(F111). V88 자기검사 표본 하나 추가.
- 비공개 회귀 측정(읽기 전용) — 새 지적은 모두 참 검출, 오탐 0. 차분 회귀는 `frame_repeats_in_chapter: 0` 설정으로 기존 V88 판정을 그대로 둔다.
- V88이 분할마다 한 번씩 되풀이되는 표제 틀을 못 잡던 문제 — 장을 가로지르는 틀(v1.11)에 더해 장 안 틀 되풀이 (findings F113)
- 테스트 `tests/test_qc_gates_repeat.py`(`test_f113_frame_repeated_within_chapter`·`test_f113_allow_heads_respected`·`test_f113_single_occurrence_ok`·`test_f113_within_and_cross_chapter_not_double_counted`·`test_f113_frame_repeats_config_shape`).

### Fixed (v1.12-f11 — 모든 게이트 지적을 (위치, 글) 고유로)

- **등록 단계에서 고유화** — `techdoc_core/qc/registry.unique_findings`: 같은 (위치, 글) 지적이 되풀이되면 두 번째부터 글 끝에 「(같은 자리 n번째)」를 단다(첫 지적·순서·`kind` 그대로, 건수는 줄지 않음 — 원본 「결손 수만큼 센다」). `@gate` 데코레이터가 모든 등록 게이트의 결과에 적용하므로 새 게이트도 따른다. 자기검사·「두 번 되풀이」 표본에서 중복이 나던 V2·V15·V17·V18·V22·V23이 고유해졌다. 엔진 `[중복]` 알림은 등록 밖 함수용 안전망으로 남김(결과 JSON 꼴 그대로).
- **V7** — 한 카드가 같은 이미지를 여러 번 불러도 라이선스 대장에 빠진 항목은 하나로 센다(이미지 이름마다 1건, 대상 수는 그대로 이미지 참조 수). 비공개 차분 회귀의 V7·V2·V15·V17·V18·V22·V23 건수는 바뀌지 않는다.
- **리뷰 1차** — 시험이 등록(데코레이터) 출력만 봐 같은 결함을 두 번 세는 게이트를 못 잡던 문제: `test_f111_all_gates_unique_loc_msg`가 게이트 원 출력(`__wrapped__`)을 보고, 같은 자리 같은 결손이 정당하게 되풀이되는 게이트만 허용 목록(V2·V15·V17·V18·V22·V23 — 실제로 되풀이를 내는지도 시험)으로 둔다. 순번을 단 지적 수를 `GateOutput.renumbered`와 결과 행 `renumbered`(있을 때만)·보고 줄 `[순번] Vnn n건`으로 보인다(건수에는 듦). 순번 꼬리에 대상(표 번호·줄)을 담는 것은 하지 않음 — 지적마다 대상 칸이 달라 일반화가 싸지 않고, 산문 게이트의 위치에는 이미 줄 번호가 있다.
- 같은 위치·같은 글의 지적이 여러 번 나와 건수가 부풀던 문제 — 모든 등록 게이트가 고유 지적만 낸다 (findings F111)
- 테스트 `tests/test_qc_unique_findings.py`(`test_f111_all_gates_unique_loc_msg` 게이트별 파라미터화·`test_f111_counts_kept_when_defect_repeats`·`test_f111_unique_findings_helper`·`test_f111_v7_same_image_twice_one_finding`).

### Added (v1.12-f10 — 긴 KeyRef 발췌를 본문으로 옮기는 keyref_tidy, 자르지 않음)

- **새 `scripts/keyref_tidy.py`** — frontmatter `excerpt`가 `LONG_EXCERPT_CHARS`(2,000자)를 넘는 KeyRef의 발췌를 본문 맨 앞 `## 발췌` 절로 **글자 그대로** 옮기고 frontmatter는 `excerpt: ""`(스키마 그대로 — 기존 필드와 본문만 씀). 기본 dry-run(후보 보고만), `--apply`로 옮기고 원본은 `KeyRef_backup_tidy/`(이미 있으면 덮지 않음), 옮긴 파일마다 `[NORM]` 한 줄, 두 번째 실행은 바뀌는 것 없음(멱등). 본문에 이미 `## 발췌` 절이 있거나 frontmatter를 그대로 다시 쓸 수 없으면 건드리지 않고 `[WARN]`·종료 코드 3. frontmatter는 `excerpt` 줄만 바꾸고(다른 칸의 글 꼴 보존) 되읽어 전문·다른 칸이 같을 때만 쓴다. CRLF 파일은 CRLF로.
- **`techdoc_core/keyref_normalize`** — `move_long_excerpt(text) -> (text, moved)`·`plan_excerpt_move`(상태 moved·short·has_section·unsafe·no_frontmatter)·`split_keyref`·`body_excerpt`·`keyref_excerpt(fm, body)`(읽는 쪽 공통 — frontmatter가 비면 본문 절)·`excerpt_section`. 절 끝 표지 `<!-- techdoc:excerpt-end -->`로 발췌 안의 `## ` 줄도 그대로 되읽는다. 긴 발췌 `[NORM]` 안내가 `keyref_tidy` 명령을 알려 준다.
- **읽는 쪽이 같은 전문을 봄** — `build_reflist`는 frontmatter 발췌가 비면 본문 `## 발췌` 절을 `reference_list.json`에 싣고(참고문헌 쪽 `cite.py`는 전문을 접은 상자 `<details class="ref-excerpt">`로 — 보일 때만 줄임), `_meta.long_excerpt_candidates`와 출력 한 줄로 옮길 후보를 보고. `dedupe_keyref` 병합은 두 쪽 발췌를 전문으로 견주어 정본의 본문 발췌가 별칭의 frontmatter 발췌에 밀리지 않게 하고, 발췌 없는 정본은 별칭의 긴 발췌를 본문 절로 받는다. wiki 출처 쪽은 KeyRef 전문을 그대로 싣고, Notion KeyRef DB는 발췌를 싣지 않아 영향 없음.
- **지시문** — `prompts/keyref_schema.md`(「2000자 상한」 → 2,000자를 넘는 발췌는 본문 `## 발췌` 절, 자르지 않음)·`agents/techdoc-researcher.md`(필드 상한으로 자르던 안내 제거)·`agents/techdoc-writer.md`(본문 `## 발췌` 절도 근거로 읽음)·`commands/techdoc-research.md` 4-2단계.
- **리뷰 1차** — UTF-8이 아닌(cp949 등) KeyRef 하나가 `--apply` 도중 실행 전체를 멈추던 결함: 파일마다 읽기를 잡아 `[WARN]`·보류 목록에 두고 나머지를 계속, 끝에 종료 코드 3. UTF-8 BOM 파일은 frontmatter 없음으로 조용히 넘어가던 것을 BOM을 떼고 읽고(쓸 때 되붙임) `[NOTE]`로 알림 — `split_keyref`·`build_reflist`(`utf-8-sig`, UTF-8이 아니면 skip 보고)도 BOM을 읽는다. 시험 `test_f106_bad_encoding_file_held_run_continues`·`test_f106_bom_file_moved_and_reported`.
- KeyRef 긴 발췌가 검증 상한 때문에 참고문헌에서 빠지던 문제 — 상한 제거(v1.11)에 더해 긴 발췌를 본문으로 옮기고 `[NORM]` 보고, 렌더에서는 접기만 (findings F106)
- 테스트 `tests/test_f106_keyref_tidy.py`(`test_f106_long_excerpt_moved_verbatim`·`test_f106_dry_run_default`·`test_f106_idempotent`·`test_f106_dedupe_merge_keeps_body_excerpt`·`test_f106_reference_page_folds_not_truncates`·`test_f106_crlf_file_moved_verbatim`·`test_f106_wiki_source_page_keeps_full_text`·`test_f106_prompts_point_long_excerpt_to_body` 등).

### Fixed (v1.12-f9 — 렌더되지 않는 칸은 막음에서 뺌·핵심요약 칸을 작성기와 맞춤)

- **렌더되지 않는 칸의 지적은 기록만** — 새 상수 `techdoc_core/renderers/markdown_tree.RENDERED_CARD_FIELDS`(렌더러가 실제로 싣는 카드 칸: 제목·`sections`/`blocks`·`figures`·`diagrams`·`formal_blocks`·참고문헌, 웹북도 같은 값을 `webbook.RENDERED_CARD_FIELDS`로 내보냄)와 새 설정 `render.fields`(프로젝트 렌더러가 더 싣는 칸, 하위 칸은 `quick_summary.summary` 꼴)를 `DocModel.field_rendered`가 합쳐 본다. V21은 지적마다 칸(`quick_summary`·`.goal`·`.summary`·폐지 칸)이 실리지 않으면 지적을 「기록만」(엔진 확인 목록 `records`, 건수·판정 밖, 글 끝 「렌더되지 않는 칸 …(기록만)」)으로 낸다 — 지적은 사라지지 않는다. 기본 렌더러는 `quick_summary`를 싣지 않으므로 플러그인 methodology 문서의 V21은 막지 않는다. V87 카드 칸 판정(독자 글이 없을 때 메모 칸 `scope_note` 등)도 같은 판정을 써서 실리지 않는 칸의 흔적은 기록만(F109 원칙과 일관). `render.fields`는 qc 설정 지문에 들어간다(없으면 이전 지문 그대로). 형식 오류는 설정 오류(종료 코드 4).
- **핵심요약 규약을 문서 종류 묶음에** — `bundles/kinds/{tech_report,methodology}/kind.yaml`에 `extra.structure.summary_fields`(옛 꼴 요약 칸 이름, tech_report `[summary]`, methodology는 목표 상자 `goal`·`questions` 포함)와 `summary_limits`(20~160자·1~2문장·한 문장 110자). V21은 `summary_fields`의 칸에서 요약을 읽는다(기본 `summary` — 동작 그대로). writer 지시문(`tech_card`·`project_card`·`product_card`)의 `quick_summary` 칸 이름·한계와 같음을 시험으로 고정. 시리즈 폐지 칸(`one_sentence`)은 시리즈 층 설정 그대로.
- 시리즈 회귀 설정(비공개 `regression/configs`·`make_configs.py`)에 `render.fields: [quick_summary]`(시리즈 웹북은 「이 절의 목표」 상자를 싣는다) — V21 원본 판정 유지. 핵심요약을 싣지 않는 렌더러를 쓰는 문서는 V21 지적이 기록만이 된다.
- 기존 시험 셋을 의도적으로 고침: `test_defaults_without_config`(tech_report 묶음 extra 키에 `structure`), `test_f117_v21_retired_fields_from_config`·`test_v21_v57_only_for_methodology`(핵심요약을 싣는 렌더러 설정으로 막음 판정 확인).
- **리뷰 1차 — 핵심요약 상자를 실제로 렌더** — writer 지시문이 「독자가 카드 맨 위에서 먼저 읽는 요점」이라 한 `quick_summary`를 아무 렌더러도 싣지 않던 빈틈(c5→f9): 새 `markdown_tree.quick_summary_box`가 카드 제목 바로 아래 `!!! 핵심 "핵심요약"` 상자(요약 글, 또는 「이 절의 목표」와 핵심 질문 목록)를 만든다. `render_card_md`·`render_merged_md`(분할 조각마다 제 요약을 그 조각 앞에) 한 곳이라 트리·IR·웹북·PDF·DOCX(문서 IR 경로 포함)가 같은 상자를 싣는다. `RENDERED_CARD_FIELDS`에 `quick_summary.summary`·`.goal`·`.questions`(폐지 칸은 싣지 않음), `field_rendered`는 실리는 하위 칸이 있는 칸도 실리는 것으로 본다 — 이제 기본 설정에서 V21 요약·목표 지적과 「핵심요약 없음」은 문서 종류 수준대로 판정되고(methodology 막음), 폐지 칸 잔존만 기록만. 핵심요약이 없는 카드의 md는 그대로(시험). 시리즈 회귀 설정의 `render.fields: [quick_summary]`는 폐지 칸 잔존까지 막음으로 두려고 유지. 스냅숏 시험은 상자 때문에 바뀐 것이 없었다(픽스처에 핵심요약 없음). 시험 `test_f117_quick_summary_box_rendered_top_of_card`·`test_f117_card_without_quick_summary_renders_unchanged`·`test_f117_missing_summary_blocks_when_box_rendered`, 앞의 시험 셋을 새 기본에 맞춤.
- V21이 플러그인 writer의 `quick_summary.one_sentence`를 결함으로 잡던 문제 — 규약을 문서 종류 설정에(시리즈 값은 시리즈 묶음), writer 칸과 맞춤, 렌더되지 않는 칸은 막음에서 뺌 (findings F117)
- 테스트 `tests/test_f117_rendered_fields.py`(`test_f117_unrendered_field_not_blocking`·`test_f117_rendered_field_checked`·`test_f117_writer_prompt_fields_match_kind_convention`·`test_f117_v87_card_fields_follow_rendered_constant`·`test_f117_render_fields_config` 등).

### Added (v1.12-f8 — 사람 검토 규칙을 관점별로 reviewer 호출에 · 디자인 관점 지시문)

- **관점별 사람 검토 규칙** — 새 `scripts/review_rules.py`(`--perspective <p> [--project <root>]`·`--unassigned`)가 규칙의 `enforce: review` 항목을 설계 D9 관점(분야·현장·정책·문장·디자인·일관성)으로 묶어 한 관점의 규칙 id·한 줄 제목을 낸다. 층 겹침은 qc와 같다(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트 `.techdoc/rules.yaml`). 관점 대응: tech·market → 분야, policy → 정책, consistency → 일관성, design → 디자인. 문장·현장은 아직 reviewer가 없어 「검토 관점 없음」으로 보고한다(관점 여섯 완성은 v2.0 D9). 종료 코드 0 · 2 모르는 관점 · 4 설정·묶음 오류. 새 `techdoc_core/bundles/review.py`(`review_perspective`·`group_review_rules`·`unassigned_perspectives`, 검토자 이름 → 관점 — 괄호 속 방법 메모보다 이름 머리 우선, 사용자 확인·수락은 관점 없음).
- **공개 본체 규칙에 검토 연결** — `bundle_split` 공개판이 게이트 연결과 함께 사람 검토 연결 `{review, level, perspective}`(관점마다 하나, 검토자 이름은 관점의 일반 이름 — 세부 이름은 비공개 대장에)을 싣는다. `bundles/core/rules.yaml` 재생성(차이는 enforce의 검토 연결뿐, 공개 본체 297건 그대로), 관점을 가르지 못한 연결 수를 보고(`review_unclassified`, 지금 0). reword 매핑의 enforce 덮어쓰기는 게이트 연결만 바꾸고 검토 연결은 둔다. 공개판 계약 시험(`test_public_core_rules_have_no_private_fields`)은 검토 연결을 허용하도록 의도적으로 고침.
- **reviewer 지시문 자리** — `prompts/review_{tech,market,policy,consistency}.md`에 `<!-- techdoc:review-rules -->` 절, `commands/techdoc-review.md`에 0-1단계(규칙 목록을 만들어 그 자리에 넣고 「검토 관점 없음」을 보고), `--domain`에 `consistency`·`design`, reviewer 에이전트가 지적에 규칙 id를 단다.
- **디자인 전문가 관점 지시문(요구 R4)** — 새 `prompts/design_review.md`: 표지(제목이 내용을 말하는가·위계·대비·판 배지) · 쪽(제목 단계·여백·줄 길이·글자 하한 토큰·표 규선과 정렬·그림 글자 하한·캡션이 결론을 말하는가) · 슬라이드(한 장 한 메시지·헤드라인 결론형·빈 공간·겹침·도판 글자 12pt 이상) · 판별(일반용·요약본 쪽이 전문가용보다 빽빽하지 않은가) 네 절, 입력은 디자인 검토 캡처와 qc 실측 결과, 지적은 D9 `finding` 꼴(`nature: 디자인`), 데이터 경계(`_shared/data_boundary.md`)를 따름. 축소·삭제로 맞추라는 지시는 하지 않는다(보존형만).
- **리뷰 1차** — `design_review.md`의 새 숫자(한 줄 35~45자)를 토큰 이름(`web.layout.content_max_w`·`print.page.text_width`·`print.leading.body`·`print.page.margin.*`)으로 바꾸고, 쪽 안 글자 대비·행간·격자/단 정렬·그림 해상도 점검을 더함(지시문이 부르는 토큰은 정본에 있음을 시험). `/techdoc-review` 4-1단계: 디자인 `finding`은 고칠 자리에 따라 토큰(프로젝트 층 토큰 파일)·렌더러(플러그인 결함 보고)·표지 설계(`cover.json`)·원고(writer `revision_instruction`)로 나눠 보낸다. 시험 `test_r4_design_review_uses_tokens_and_routes_findings`.
- F104 중간 단계(이 판 f2-2에서 닫힘) — 기대 ③(review 규칙을 관점별로 묶어 reviewer 호출 때 규칙 id·한 줄을 넣음); 남은 것: ④ tool 규칙과 교정기 연결(F105, v1.12-f2-2).
- 테스트 `tests/test_review_rules.py`(`test_f104_review_rules_grouped_by_perspective`·`test_f104_reviewer_prompts_have_include`·`test_f104_unassigned_perspective_reported`·`test_f104_layers_overlap_project_rules`·`test_f104_public_rule_keeps_review_with_perspective`·`test_r4_design_perspective_maps_to_design_review_prompt`·`test_r4_design_review_checklist_sections` 등).

### Fixed (v1.12-f7 — update_plugin 옛 파일·폴더 이름·여러 scope)

- **새 판 폴더에 깨끗이 설치** — `/techdoc-update`가 새 판을 임시 폴더에 풀어 plugin.json 판을 검증한 뒤 `<캐시>/<이름>/<판>/`으로 옮기고 `installPath`를 새 폴더로 바꾼다. 옛 파일이 남지 않고(이전엔 zip에 없는 옛 파일이 덮어쓰기 설치에 남았음) 폴더 이름 = 판. 옛 판 폴더는 지우지 않고 `~/.claude/plugins/techdoc-update-backups/<시각>/`으로 옮기며(롤백 가능), 플러그인이 만든 오래된 백업만 다음 갱신 때 최근 둘을 남기고 정리한다. 폴더 위치를 못 바꾸는 경우(설치 항목 없음)의 제자리 갱신은 이전 설치가 기록한 파일(`.techdoc-installed-files.json`) 중 새 판에 없는 것만 지운다(기록에 없는 사용자 파일은 보존).
- **모든 scope 갱신** — `installed_plugins.json`의 techdoc 항목 전부(user·project·local, 이전엔 첫 항목만)의 `installPath`·`version`·`lastUpdated`를 한 번에 고치고 보고는 항목마다. `--scope user|project|local`로 좁힌다(좁힐 때 다른 항목이 아직 쓰는 폴더는 옮기지 않음). 새 `find_install_entries(data, name)`·`record_installs`·`install_new_version`.
- **롤백은 v1.11-c 그대로, 범위는 더 넓게** — 압축 해제·폴더 이동·json 기록 어느 단계의 예외에서도 만든 폴더 제거·옮긴 폴더 복귀·json 복구(이전엔 json 기록 실패가 경고뿐이라 installPath가 어긋날 수 있었음). 기존 F108 시험 2건은 「installPath가 새 판 폴더로 옮겨진다」로 의도적으로 고침. 테스트 `tests/test_update_plugin_install.py`(`test_update_removes_stale_files`·`test_update_folder_name_matches_version`·`test_update_all_scopes`·`test_update_scope_filter`·`test_update_rollback_on_bad_zip` 등, 임시 폴더만 사용).
- **출처 원칙 — 증명할 수 없는 것은 옮기거나 지우지 않음 (f7 리뷰 수정 1차)** — ① 옛 판 폴더를 쓰는 프로세스(작업 폴더·열린 파일)가 있으면 복사 뒤 삭제로 대신하던 이동이 중간에 멈춰 옛 폴더가 비고 「롤백 완료」라고 잘못 알리던 결함: 이제 이름 바꾸기(`os.rename`)만 쓰고, 실패하면 옛 폴더를 그대로 둔 채 경고하며(설치는 이미 새 판) 다음 실행 때 다시 정리(`techdoc-update-backups/pending-cleanup.json`). ② 캐시(`~/.claude/plugins/cache/`) 밖 installPath(사용자 개발 폴더의 `.git`·메모)를 백업으로 옮겼다가 정리 때 영구 삭제하던 결함: 캐시 밖 항목은 건너뛰고 알리며(모두 캐시 밖이면 exit 1) 함수도 거부. 백업 정리는 이 도구가 표지 `.techdoc-update-backup.json`을 남긴 폴더만, 정리한 폴더를 보고. ③ json은 시작 때 바이트를 잡아 두고 어떤 예외에서도 그 바이트로 복원(이번에 만든 `.bak`·`.tmp`도 제거). ④ 되돌리기 중 새 폴더를 지우지 못하면 옛 폴더를 그 안으로 옮겨 넣지 않고, 「롤백 완료」 대신 남은 것과 수동 복원 방법을 알림(`RollbackIncompleteError`). ⑤ 백업 폴더 이름과 json `.bak` 접미를 같은 UTC 시각(`YYYYmmdd-HHMMSSZ`)으로.
- **판단과 작업을 같은 정규 경로로 (f7 안전 재리뷰 수정 2차)** — ① 캐시 밖 접합점이 캐시 판 폴더를 가리키면 판단은 실제 경로(캐시 안)로 하고 작업은 겉 경로의 부모(사용자 폴더)에서 해, 그 부모에 새 판과 같은 이름의 사용자 폴더가 있으면 백업으로 옮겼다가 정리 때 지우던 결함 ② installPath `…/1.0.0/scripts/..`가 옛 판 안쪽을 부모로 삼아 새 판을 옛 폴더 안에 깔고 옮겨 json이 없는 경로를 가리키던 결함: 새 `managed_install_path`가 경로 조각 `..`·`.`, 경로나 조상의 링크·접합점을 거부하고 실제 경로가 정확히 `<캐시>/<마켓>/techdoc-plugin/<판>`일 때만 정규 경로를 돌려주며, 부모·새 판·옛 폴더는 모두 그 정규 경로 기준. 위조된 `pending-cleanup.json`이 다른 플러그인 캐시 폴더를 적어도 걸러짐. ③ json을 고친 뒤(옛 판 정리·기록 저장)의 실패는 「롤백 완료」·exit 1 대신 경고와 exit 0(설치는 새 판). ④ `installed_plugins.json`이 있는데 읽지 못하면(깨짐·잠김) 실행 폴더 제자리 갱신으로 넘어가지 않고 exit 1, 항목이 없을 때 제자리 갱신은 실행 폴더가 캐시 판 폴더일 때만(개발 체크아웃은 거부). ⑤ zip 판은 폴더 이름으로 쓰기 전에 `X.Y.Z[-pre]` 꼴만 허용(`../../escaped`는 `--force`여도 거부), 새 판 자리가 링크면 거부. ⑥ 되돌리기 일부 실패로 원본이 남은 백업 폴더는 표지를 떼어 자동 정리에서 뺌. 재현 시험 `test_r2_*`(접합점 2종·`..`·대소문자/구분자·커밋 뒤 실패·읽지 못하는 json·캐시 밖 제자리·위조 기록·판 문자열·표지 제거). 기존 `test_no_entry_falls_back_to_run_dir`는 캐시 안 실행 폴더로 바꿈(캐시 밖은 이제 거부).
- **거부 이유를 사실대로 (수정 3차)** — 홈 등 상위 폴더가 링크·접합점이거나 installPath가 8.3 짧은 이름일 때도 「캐시 밖 설치 … git pull」이라고 잘못 알리던 것을, 새 `install_path_status`(이유 코드 ok·dotdot·link·missing·short·alias·outside·shape)와 `refusal_message`로 이유마다 다른 문장(예: 「경로의 상위 폴더 <X>가 링크·접합점이라 … /plugin 업데이트를 쓰세요」)으로. 시험 `test_r3_*`.
- **판이 맞지 않는 zip은 `--force` 없이 거부 (Changed)** — zip의 plugin.json 판이 릴리스 태그와 다르거나 지금 설치 판보다 낮으면(판 내림) 아무것도 바꾸지 않고 exit 1(이전엔 경고만 하고 설치). `--force`는 이제 「동일 판 재설치 + 판 불일치·내림 허용」. 새 `check_zip_version`. 시험의 태그 v1.1.1·zip 1.1.0 불일치는 의도(정상·롤백 흐름)에 맞게 태그를 맞춤. 재현 시험 `test_c1_locked_old_folder_left_intact`·`test_c2_installpath_outside_cache_never_moved`·`test_i1_json_restored_even_after_write`·`test_i2_*`·`test_minor_rollback_never_nests_into_leftover`.

### Changed (v1.12-f6 — CLI check_quality 분량표, 결정 D-2 · E18 1)

- **계약 변경: 설정 없는 `check_quality` CLI는 카드 분량을 절대 값으로 FAIL 내지 않는다** — self-model 모드의 분량표를 시리즈 값(S 14,000·L1 7,000·L2 10,000·L3 5,000·P0 5,000, 절반 미만 FAIL)에서 범용 하한(카드 규칙의 가장 낮은 하한 800자)과 **경고만**으로 바꿨다. 글을 늘리라고 강요하지 않는다(분량 FAIL로 내용을 늘리거나 줄이게 하지 않음, E17·E18). 종료 코드 2·autopilot `quality_fail`은 진짜 FAIL(깨진 카드 JSON·서식 결함 `--strict` 등)에서 그대로 걸린다. **이전 동작이 필요하면(시리즈)** 프로젝트 `techdoc.project.yaml`에 `extra.check_quality.size_thresholds: {S: 14000, L1: 7000, L2: 10000, L3: 5000, P0: 5000, "?": 8000}`와 새 키 `size_fail_ratio: 0.5`를 적는다 — v1.10.2와 같은 판정(결과 지문까지 일치). CLI는 `<output>/../techdoc.project.yaml`이 있으면 문서 종류 묶음 값도 읽는다(없거나 깨졌으면 범용 기본). `self_model_size_issues(…, fail_ratio=0.5)`·`measure_self_model(…, size_thresholds, size_fail_ratio)` 인자 추가(기본 호출 호환), 모듈 `SIZE_THRESHOLDS`·`verify_cards` 기본표는 그대로. 계약 시험 `EXPECTED_CQ`의 self_model* 3건은 새 기본 값으로 바꾸고, v1.10.2 값은 `EXPECTED_CQ_SERIES`(시리즈 설정을 줄 때)로 옮김. 테스트 `tests/test_check_quality_cli_size.py`.

### Changed (v1.12-f — standard 모드)

- **standard 모드: 별첨도 게이트 대상 — 건수 변화 가능** — 별첨(`tech_appendices`·`project_appendices`)이 카드로 읽혀 게이트 입력에 들어간다. 기존 standard 산출물의 게이트별 건수가 달라질 수 있다(V90은 별첨을 본문 카드와 같은 절로 셈).

### Fixed (v1.12-f — 게이트 이월 정리)

- **qc 설정 오류는 종료 코드 4** — `techdoc.project.yaml` 문법·키·값 오류가 traceback + 종료 1(막음 실패와 같음)이던 것을 `ConfigError`(`ValueError` 하위)로 잡아 한 줄 메시지(파일·이유) + 종료 4. 표: 0 통과 · 1 막음 실패 · 2 입력 없음 · 3 자기검사·게이트 오류 · 4 설정 오류. 문서 종류 묶음·시리즈/분야 묶음 파일 오류(`BundleError`)도 4 — 메시지는 오류가 난 실제 파일 경로를 적음. `render`의 설정 오류 처리(종료 2)는 그대로. 테스트 `tests/test_qc_exit_codes.py`.
- **standard 어댑터 경계 사례** — `document_final.json`이 읽히고 카드가 있으면 final, 아니면 `document_draft.json`(수정 시각은 선택에 쓰지 않음 — `check_quality`·`export_notion`과 같은 규칙; draft가 더 최신이면 「재승격 필요」 경고만), 카드 0장·깨진 파일·비 UTF-8은 다음 후보(→ `sections/`)로 넘기고 깨진 파일은 보고, id 없는 카드는 경고 + 위치 기반 id, `blocks`가 문자열·리스트여도 읽음(리스트는 예전에 버려졌음), 별첨(`tech_appendices`·`project_appendices`)도 읽고 blocks dict 없이 최상위에 펼친 옛 꼴 블록도 읽음. V90은 별첨을 `source_card_id`의 카드와 같은 절로 센다. 테스트 `tests/test_qc_standard_adapter.py`.
- **V90 기본 꼴·선형 시간(F75 후속)** — 기본 코드 꼴을 「한 글자 + 숫자(하이픈 선택)」·「2~3글자 + 하이픈 + 숫자」로 좁혀 `CO2`·`PM10` 같은 화학식·단위를 코드로 세지 않음(`extra.code_namespace.pattern`으로 넓힘), 범용 허용 사전 `bundles/core/dicts/code_namespace_allow.json` 추가, 절 쌍 이중 루프를 토큰별 뜻 집합(가장 긴 뜻 기준)으로 바꿔 시간이 정의 수에 비례. 허용 사전에서 가설·시나리오 꼴(A0~A6·B4~B6·H1~H6)은 뺌(화학식만 유지), 메시지는 첫 8개 절 + 「외 M곳」, 전체 절은 기록 지적으로 보존. 테스트 `tests/test_qc_codes.py`.
- **카드 분량 하한 문구가 유효 설정 값을 따름** — standard 모드 PLG-CQ-undersized_cards가 상수 1500·1800을 박아 쓰던 것을 `extra.check_quality.card_min_chars`(`tech_report` 800) 하나로 판정과 문구에 같이 씀(qc 문서 종류 하한 800·경고와 어긋나던 문제). 설정이 없는 CLI(`check_quality`)는 기존 `CARD_LENGTH_RULES` 하한·문구 그대로. 테스트 `tests/test_qc_card_floor.py`.
- **공개 문서의 사적 구조 예시 정리** — README·USAGE·명령 문서·프롬프트·`select_design`·`models.py` 주석·디자인 미리보기 5종·테스트 fixture의 예시 주제를 분야 중립(스마트시티·정밀 관개 같은 공개 일반 주제)으로 바꿈. 비공개 낱말 목록에 남은 꼴을 더하고 baseline 0 유지. 테스트 `tests/test_public_boundary.py::test_public_docs_no_private_structure_examples`(낱말 목록으로 `techdoc-plugin/` 전 파일 검사, 목록 없는 공개 미러에서는 건너뜀).

### Added (v1.12-e3 — 원고·출력물 대조 게이트 V93·V94)

- **V93 용어 대장 대조**(본체·경고) — 버린 동의어(뒤에 조사까지만), `kind: code` 핵심어의 정의가 대장 `meaning`과 다른 자리(V90과 같은 정의 찾기), 단위 변이 꼴(숫자 바로 뒤)을 정본 꼴로. 뜻 한정 버린 말(`only_in_sense`)은 **기록만** — 결과 행의 `records`(확인 목록)에 싣고 건수·판정 밖(PD-06, 엔진의 새 지적 종류 `record`, 합계는 기록만에). 대장이 없으면 대상 없음, 문서 종류가 `expects`로 요구하면 실패.
- **V94 문체 금지 목록**(본체·경고) — `load_style` 층(본체 `style.yaml` + 아래 층·설정 `style:`·`narration`)으로 대조, 지적 글에 규칙 id·묶음 이름(`translationese`·`noun_chain`·`loanword`·`notation`)·`replace_hint`. 규칙 필드 `skip_blocks`(heading·caption) — 명사 5연속 NC-02는 표제·캡션에서 끈다.
- **원고와 출력물을 같은 판정으로** — 원고(카드, 없으면 산문 원고) → 웹북 `<main>`(목차·참고문헌 쪽 밖) → 표지 설계 글(설정 `extra.terms.cover`, 없으면 문서 폴더 `cover.json`) → 추가 출력 글(`extra.terms.extra_texts` 글롭 — 텍스트로 내보낸 덱 글). 지적 위치에 층(`(원고)`·`웹북:`·`표지:`·`추가:`). 원고에서 잡은 같은 글은 출력 층에서 다시 세지 않는다. 코드(펜스·들여쓰기·인라인)·수식·인용·인용 표지·발췌·대장 핵심어는 가리고 보며, V94는 표도 건너뛴다. 출력 어댑터 `build_output_model(…, cover=, extra_texts=)`·`read_cover_texts`·`glob_extra_texts`, 문서 모델 `termbook`·`style_rules`.
- **겹침 정리(F111 원칙)** — 대장의 code 핵심어는 V90이 세지 않고 V93이 대장 뜻과 대조, 대장이 버린 말로 적은 낱말은 V94 글자 그대로 규칙이 세지 않음, standard 모드 외래어 변형 사전 낱말은 `PLG-CQ-terminology_inconsistencies`만.
- **TR-01 놓침 수정(e1 리뷰 이월)** — 주어 짐작에서 동사 관형형(「적용하는 과정에 있어서」)과 관형절 안 주어(「방법이 가진 한계에 있어서」)를 빼 잡고, 「출장 중에 있어」「두 기관 모두 서울에 있어서」(서술어 「있다」)는 놓아 준다 — 표본에 추가.
- **NC-02(명사 5연속) 오탐 줄임** — 시리즈 측정 표본에서 나온 꼴: 조사처럼 쓰는 낱말(대비·대신·위해·통해 …)·「~뿐」·「~부터」·「~적」 꾸밈말이 사슬을 끊는다(표본 `ok`에 추가). 같은 측정에서 TR-01이 「회사가 서울에 있어도」(서술어 「있다」)를 잡던 것 — 늘 잡는 꼴을 「있어서는·있어서도·있어서의·있어는·있어의」로 좁혀 「있어도」는 주어 짐작을 거치게 함, NC-03은 부사 「비교적」으로 시작하는 꼴을 놓아 줌.
- **e3 리뷰 1차** — ① 웹북 층이 본문 밖 블록(탐색 `nav`·`aside`·`footer`·경로·쪽 넘김·쪽 안 목차 `toc-rail`·절 끝 인용 목록 `cite-list`·참고문헌 목록 `ref-list`/`references`)을 들어내고 봄(편 웹북에서 웹북 층 지적 대부분이 참고문헌 제목·목차였음) ② **NC-02 수준 시범**(확인 목록) — 어느 문서 종류에서나 시범(리뷰 2차: 보류 표본 정밀도 67% — 보류 표본 정밀도 85% 이상이 확인된 뒤에만 `extra.style.levels`로 경고로 올린다, 장치는 남김). V94가 규칙별 수준을 따르고, 시범·기록만 지적은 엔진 확인 목록(`records`, 항목마다 `level`)으로. 새 요약 키 `record_items`·`pilot_items`(기록만·시범 게이트의 fail 건수 `record_total`·`pilot_total`과 분리). NC-02 보정: 끊는 말(가운데·가장·모두·아래·아니라·후반·이래·최초 …)·동사 연결형·관형형 끝(-켜·-쳐·-춰·-뤄·-룬·-른·-든)·조사 끝(-엔·-마저·-조차·-까지)·숫자 바로 뒤 시작 금지, 규칙 새 필드 `mask_names`(굵게 쓴 말·참고문헌 제목을 가리고 봄) ③ V93 같은 결함 키를 인용 표기 차이를 넘는 앞뒤 6자(한글·영숫자)로, 웹북 인용 링크·저자-연도 괄호 가림, 웹북 표 칸도 V93이 봄, 표지 설계 파일이 지정 경로에 없거나 깨지면 실행 경고, TR-04 「가져 온다」(띄어 쓴 가져오다) 오탐 수정, 토큰 정본의 덱 안내를 E23-1(v1.12-h 흡수)로 정정.
- **e3 리뷰 2차** — ① 웹북 층 상자 제목(`p.admonition-title`)은 표제, 「**표 N.** …」 문단은 원고와 같은 캡션 판정(`is_caption_line`) ② **내용 보존** — 본문 밖 블록 걷기(`adapters_output.drop_nonbody`)가 주석을 먼저 걷고, 스스로 닫는 태그는 그 태그만, 짝 닫는 태그가 없으면 여는 태그만 빼고 실행 경고(뒤 글을 쪽 끝까지 지우지 않음), 클래스 낱말 경계(`references-intro` 아님)·속성 이름 경계(`data-class` 아님) ③ 저자-연도 가림을 지은이 꼴(대문자 영문 이름·et al.·&, 띄어쓰기 없는 한글 이름·기관·외/등) + 「, 연도」만으로 — 「(데이타 수집 단계, 2020)」「(2부 A4, 2021)」 같은 보통 괄호 속 버린 말을 V93이 잡는다 ④ NC-02 싼 끊는 말 더함(부사 「오히려」, 수사 여덟·다섯·여섯·일곱·아홉·스물·서른, 「-워」 어미).
- 게이트 98 → 100종.
- F94 — 용어 대장 형식·층 로더(e1)·대장 초안(e2)에 원고·웹북·표지·덱 글(텍스트로 내보낸 덱 글은 `extra_texts`) 대조 게이트로 기대 전부 충족. 덱 출력 모델을 어댑터가 직접 읽는 것은 h4(E23-1 — 덱이 플러그인에 들어옴) (findings F94)
- 테스트 `tests/test_f94_terms_gates.py` 17종(`test_f94_rejected_synonym_in_manuscript`·`test_f94_rejected_synonym_in_webbook_only`·`test_f94_only_in_sense_is_record_only`·`test_f94_extra_texts_checked`·`test_v94_style_rule_hit`·`test_terms_absent_is_no_target`·`test_r5_translationese_patterns`·`test_r5_noun_chain_flagged`·`test_r5_style_skips_tables_code_quotes_terms`(오탐 표본 20문 0건) 등).

### Added (v1.12-e1 — 용어 대장·문체 금지 목록 형식과 층 로더)

- **용어 대장 형식** — 새 `bundles/core/terms.schema.yaml`(`techdoc-terms/1`): 핵심어 `term`·뜻 `meaning`·정의 자리 `defined_at`·버린 동의어 `rejected`(낱말 또는 `{word, only_in_sense}`)·종류 `kind`(word·code)·단위 `units`(`canonical`·`variants`). 본체에는 형식만, 값은 문서 종류·분야·시리즈·프로젝트 층 `terms.yaml`(경계 규칙: 둘 이상 시리즈가 쓰면 분야, 하나면 시리즈).
- **문체 금지 목록 한 벌** — 새 `bundles/core/style.yaml`(`techdoc-style/1`, PD-09): 옛 `edit_rules`·`terminology_rules` 프롬프트의 금지 목록을 데이터로 옮기고 프롬프트는 이 파일을 가리킨다. 요구 R5 묶음 `translationese`(「~에 있어서」「~함에 있어」「~하는 데 있어」「~를 가지다(추상 명사 — 소유 뜻은 놓아 줌)」「~되어지다」「~에 의해 ~되다」「~하는 것이 가능하다」「~를 필요로 하다」「~에 다름 아니다」「~로부터 기인하다」「~을 통해」 거듭·「~에 대한」 거듭·「가장 ~한 것 중 하나」·「이루어지고 있다」)·`noun_chain`(「의」 3연속·조사 없는 명사 5연속·「~적 ~적」·서술 문단 명사형 종결) + `loanword`·`notation`. 규칙마다 `replace_hint`(쉬운 대안)·본체 수준 경고·오탐 방지 `unless`·위반/통과 표본 `examples`. 분야 낱말 0. 「~에 있어서」는 앞 명사가 아니라 문장 꼴로 가른다(있어서는·도·의는 늘, 문장 끝·앞 두 어절 안 주어·공간 낱말 뒤는 서술어 「있다」로 보고 놓아 줌). 앞에 붙는 `[가-힣]*`는 낱말 머리에 고정해 띄어쓰기 없는 긴 글에서도 선형 시간(20,000자 시험 1초 안). 검토·작성 지시문(`review_consistency`·`section_write`·`techdoc-reviewer`)도 style.yaml을 가리킨다.
- 새 `techdoc_core/terms.py` — `load_terms(config) -> TermBook`(층 겹침, 같은 핵심어·단위 정본을 아래 층이 바꾸면 `override` 필요, 버린 말과 핵심어·단위 변이 겹침 검사, `canonical_unit`)·`load_style(config) -> list[StyleRule]`(`find(text)`). 설정 `techdoc.project.yaml`에 `terms:`·`style:` 경로(프로젝트 층)와 `narration: 서술형|개조식`(개조식이면 명사형 종결 규칙 NC-04를 끈다 — 규칙 필드 `off_in_narration`). 수준 영어 별칭(`warning`·`warn`·`block`·`record`·`trial`), 문체 규칙에는 「구조」 수준 불허, 형식 오류는 `rules[0](TR-01): 필드: 빠짐(필수)`처럼 규칙 id와 한국어 안내. 게이트 V93·V94 대조는 e3.
- F94 중간 단계(이 판 e3에서 닫힘) — 형식·층 로더·본체 문체 목록; 남은 것: 원고·웹북·표지·덱 글 대조 게이트(V93·V94).
- 테스트 `tests/test_terms.py`(`test_f94_terms_schema_and_layers`·`test_f94_style_core_has_no_domain_words`·`test_units_canonical_forms`·`test_prompts_reference_style_yaml`·`test_r5_style_has_translationese_and_noun_chain_groups`·규칙마다 표본 `test_r5_style_rule_samples`).

### Added (v1.12-e2 — 용어 대장 초안 생성)

- **`extract_glossary --terms-draft`** — 카드 본문에서 `<출력>/terms_draft.yaml`(`techdoc-terms/1`, e1 로더가 그대로 읽음)을 만든다. `terms`: 약어(풀이가 있거나 2회 이상)·굵게 정의(`**X**은 …`·`**X**: …`)·정의 표제(`## X란`)와 정의 자리(카드 이름)·뜻 한 문장(없으면 「뜻 미확정」 표시). `draft.synonym_candidates`: 같은 뜻 후보 쌍 — 괄호 병기 `A(B)`·띄어쓰기만 다른 꼴, 쓰인 횟수·카드. 후보와 증거만 낸다(버린 말 `rejected`는 비움 — 확정은 사람 또는 `/techdoc-outline` 뒤 Claude, 명령 문서에 한 단락). LLM 0회·정렬된 결정론적 출력. 새 함수 `build_terms_draft`·`write_terms_draft`.
- **e2 검토 수정** — 띄어쓰기 변이를 2~4어절·1음절 꼬리까지(붙인 꼴이 본문에 실제 쓰인 때만), 같은 약어에 한글 풀이가 둘 이상이면 뜻을 「미확정」으로 두고 `glosses`를 증거로·한글 풀이 쌍을 `abbr_gloss` 후보(`via` 약어)로, 상하위로 보이는 쌍에 `note`, `--no-write`는 화면 출력, 카드 0장 경고. 약어 풀이 앞 글자를 조사로 잘못 깎던 공유 도우미(`_KO_PARTICLE_RE`: 「에이아이」→「아이」)를 공백이 뒤따를 때만 조사로 보게 고침(`qc/legacy/abbr.py`).
- F94 중간 단계(이 판 e3에서 닫힘) — 대장 초안 생성; 남은 것: 원고·웹북·표지·덱 글 대조 게이트(V93·V94).
- 테스트 `tests/test_terms_draft.py`(`test_terms_draft_candidates`·`test_terms_draft_deterministic`·`test_terms_draft_validates_against_schema`·`test_terms_draft_cli`).

### Added (v1.12-d5 — doctor: markdown·pypdf·배포본 암호 설정 여부·동봉 라이브러리)

- **`markdown`(python-markdown) 필수 의존성** — 웹북·IR이 쓰는데 의존성·doctor 어디에도 없던 것을 `pyproject.toml` `dependencies`(`markdown>=3.5`)와 doctor import 점검(필수)에 추가.
- **doctor 새 점검** — `import pypdf`(cryptography 없으면 `pypdf[crypto]` 안내), `TECHDOC_PDF_OWNER_PW` **설정 여부만**(「설정됨」·「없음」·「설정됨(요건 미달)」 — 값·길이는 출력하지 않는다), `vendor assets`(동봉 mermaid·MathJax를 `MANIFEST.sha256`과 대조). Chromium 판 안내(책 PDF 131+)는 d1에서 이미 `playwright chromium` 항목에 있다. 진단 16 → 20항목.
- 테스트 `tests/test_doctor.py` 5종(`test_owner_password_never_printed_by_doctor` — 암호 값이 doctor 출력 어디에도 없음).

### Added (v1.12-d4 — DOCX·MD를 IR에서, 단일파일 기본 경로 → IR, 옛 경로는 `--legacy`)

- **DOCX from IR** — 새 `techdoc_core/renderers/docx_ir.py`(`DocxExporter().from_ir(ir_dir, out, tokens, *, cite, rasterizer, asset_dirs) -> DocxReport`, `docx_export`에서도 부름). 장 md를 웹북과 같은 `md_to_html`로 풀고 그 구조를 Word로 옮긴다: 제목 단계(부가 둘 이상이면 부 = Heading 1), 표(`Table Grid`·머리 행 반복 `w:tblHeader`·머리 칸 음영 `color.theme.th-bg`), 중첩 목록(`List Bullet`/`List Bullet 2`…), 번호 목록(목록마다 1부터 — 새 번호 정의), 인용(`Quote`, 기울임은 `quote.style`), 코드(`Code`, `font.mono`), 상자 5종(왼쪽 선 색 = callout 토큰 + 굵은 제목), 캡션(`Caption`, 합성 기울임 없음), 그림(차트 SVG·mermaid는 새 `techdoc_core/render/raster.py` `PlaywrightRasterizer`로 PNG — 동봉 mermaid·공용 설정, 이미지 파일은 그대로, 글 폭 `print.page.text_width` 안). Word 차례 필드 `TOC \o "1-3" \h \z \u` + `w:updateFields`. 인용은 저자-연도(`renderers/cite.py`) → 참고문헌 항목 책갈피로 가는 문서 안 링크, 끝에 참고문헌 절(쓰인 문헌만·APA·발췌 전문, 내어쓰기 `Reference`). 갈 곳 없는 문서 안 링크는 글만 남긴다
- **그림을 버리지 않음** — 못 그린 차트·도표·없는 이미지 파일은 「[그림을 넣지 못함: 사유]」(`Figure Note`, `color.semantic.caution`) + 도표 원문 코드 + 캡션을 자리에 남기고 `DocxReport.fallbacks`·stderr로 알린다. 브라우저를 못 띄우면 한 번만 시도
- **결정성(G13)** — core properties `created`·`modified`와 zip 항목 시각을 `SOURCE_DATE_EPOCH` 또는 IR 원천 해시에서(책 PDF와 같은 규칙 — 새 `pdf_book.fixed_timestamp`), 같은 IR → 같은 DOCX 바이트(`test_docx_deterministic`)
- **MD from IR** — `MarkdownExporter().from_ir(ir_dir, out, *, cite)`: IR 장 md 그대로(앞에 책 제목). 참고문헌 목록이 있으면 인용만 독자 표기 평문(`reader_md` — 코드 안 그대로, 수식 속 번호는 보고만) + 참고문헌 절
- **단일 HTML from IR** — 새 `techdoc_core/renderers/single_html.py`(`SingleHtmlExporter(tokens).export(book, out, *, cite, attr_list, asset_dirs)`): 웹북과 같은 md 변환·CSS(값은 모두 토큰), 장을 `<main class="article">` 한 파일에 잇고 인용 링크는 같은 파일 끝 참고문헌으로. 도표·수식이 있을 때만 동봉 mermaid·MathJax를 `<출력>/assets/vendor/`로 복사(오프라인)
- **Document → IR** — 새 `techdoc_core/render/document_ir.py`(`build_ir_from_document`): 절 개요(HTML 조각)·카드 3종(블록 헤딩은 옛 렌더러의 한국어 라벨, 프로젝트·제품 메타)·별첨 2종(블록·메타·도표·수식 — 옛 경로가 버리던 도표·수식도 싣는다)을 카드 경로와 같은 `render_group_md`·같은 조립으로. 원천 해시는 Document JSON(키 정렬)
- `WebbookExporter.export_ir(book, output_dir, …)` — 이미 만든 IR로 웹북(단일파일 기본 경로의 PDF가 인쇄)
- **d4 리뷰 1차** — ① 단일 HTML이 **파일 하나로 선다**: 도표(mermaid)·수식(MathJax)을 빌드 때 동봉 라이브러리로 인라인 SVG로 미리 그리고(`PlaywrightRasterizer.mermaid_svg`·`math_svg`, `md_to_html`의 새 키워드 `mermaid_html`·`math_html` — 웹북은 쓰지 않음), 그림 파일은 data URI. 스크립트·외부 경로 0 — 브라우저가 없을 때만 동봉 라이브러리를 `<출력>/assets/vendor/`에 복사하고 stderr 한 줄 ② **IR이 그림을 품는다**: IR 조립 때 장 md 기준(md 경로는 장 폴더 → md 루트, 카드는 카드 폴더, Document는 입력 폴더·`cards/`)으로 그림을 찾아 `render/ir/figs/<내용 해시>_<이름>`으로 복사하고 md 경로를 `figs/…`로 바꾼다(`IRBook.assets`, book.json·manifest 꼴 그대로). 웹북은 `assets/figs/`로 옮겨 싣는다 — `--from-md` 트리의 장 하위 폴더 그림이 HTML·DOCX·웹북 모두에 실린다 ③ 기본 경로 PDF를 못 만들면(playwright 없음·Chromium 131 미만·인쇄 실패) 다른 형식은 그대로 두고 **종료 2**, 메시지에 「Chromium 131+ 또는 `--legacy`」 ④ DOCX **쪽 번호** — 바닥글 PAGE 필드(`font.body`·`print.size.folio`), 앞붙이(표지·차례) 구획 로마 숫자 · 본문 구획 1부터 아라비아 ⑤ DOCX **수식 = 그림**: 동봉 MathJax로 SVG → PNG(본문 글자 크기, 2배 해상도), 대체 글(`descr`) = LaTeX 원문, 못 그리면 원문 글 + `fallbacks` 보고(OMML·pandoc 변환은 하지 않음 — MML2OMML.xsl 동봉 금지) ⑥ DOCX 표 `colspan`·`rowspan` → Word 병합 칸, 참고문헌 항목 끝 URL 앞 공백이 지워지던 결함(링크 run이 `w:hyperlink` 안이라 끝 공백으로 오인) 수정, `--legacy` HTML·MD 바이트가 옛 함수 직접 호출과 같음을 시험(`test_legacy_output_bytes_unchanged`). **d4 리뷰 2차** — 단일 HTML 전용 CSS로 따로 선 수식·도표를 가운데(웹북 CSS 바이트 그대로, 넓은 수식은 가로 이동), DOCX가 md 속 XML 밖 제어 문자(폼 피드 등)에서 멈추지 않고 빼되 건수를 `DocxReport.control_chars`에 남김, DOCX 도표 그림 대체 글 = 캡션(없으면 원문 첫 줄), `--legacy` 바이트 회귀를 92c731c 출력 고정 파일(`tests/fixtures/legacy_d4/`)과 비교. 표 열 정렬은 이미 남는다(`md_to_html`이 칸마다 `text-align`, 브라우저 계산 값·DOCX 정렬 확인 — 회귀 시험만 추가). 시험 9종 추가(`test_single_html_is_self_contained`·`test_from_md_images_resolved_into_ir`·`test_default_pdf_failure_is_nonzero`·`test_docx_page_numbers`·`test_docx_math_as_picture_with_alt`·`test_docx_merged_header_cells` 등)
- 테스트 `tests/test_docx_from_ir.py` 11종(`test_f84_docx_keeps_tables_lists_images` — 표 수·목록 항목 수·그림 수가 IR과 같음, `test_docx_toc_field`, `test_docx_deterministic`, `test_md_from_ir_equals_ir_md`, `test_render_legacy_flag_keeps_old_path`, `test_default_render_uses_ir`, `test_f92_default_render_project_tokens_and_theme` 등)
- F84 — DOCX 구조 변환(①, 이번)·PDF 책갈피(②, d1 — 단일파일 기본 PDF도 이제 책 조판 PDF)로 기대 전부 충족 (findings F84)
- F93 — 웹북 기능·편은 설정·토큰만(b6)에 DOCX·MD도 같은 IR에서(이번)로 기대 전부 충족 (findings F93)
- F92 — 기본 단일파일 HTML·PDF·DOCX가 IR + 토큰(설정 층·`design.theme`)만 읽어 렌더러 값 복사가 남지 않는다. `design_templates/`는 `--legacy`에만 남고(v2.0 제거) 토큰화하지 않는다 (findings F92)

### Changed (v1.12-d4) — 옮김 안내

- **`render -i document_final.json`의 기본 경로가 IR로 바뀌었다** — 같은 명령이 `<출력>/render/ir/`(중간 표현)를 먼저 만들고 HTML·PDF·DOCX·MD가 모두 그것을 읽는다. 파일 이름 규칙(`<제목>_<YYYYMMDDhhmm>.<ext>`)은 같다. 달라지는 것: HTML은 `design_templates` 대신 토큰 CSS(테마 `--theme` → 설정 `design.theme` → `light`), 인용은 저자-연도 + 참고문헌 절(참고문헌 목록은 `--refs` → 설정 `paths.references` → 입력 폴더·위 두 단계 자동 찾기), PDF는 IR 웹북(`<출력>/render/webbook/`)을 인쇄한 책 조판 PDF(`pdf_report.json` 점검 지적이 있으면 종료 1 — playwright가 없거나 인쇄하지 못하면 이전처럼 건너뜀), DOCX는 표·목록·그림이 남는 구조 변환, MD는 IR 장 md(인용은 독자 표기). `--cards-dir`·`--from-md`도 단일파일 입력으로 받는다
- **PDF를 못 만들면 종료 코드가 0이 아니다** — 이전 단일파일 경로는 PDF가 실패해도 경고만 내고 0으로 끝났다. 기본 경로는 Chromium 131+ 책 조판 PDF라 playwright가 없거나 브라우저가 낡으면 종료 2(다른 형식은 그대로 만든다)다. 자동화가 종료 코드를 보면 `playwright install chromium`으로 올리거나, 당장은 `--legacy`를 붙인다
- **PDF 색은 중립 `light` 고정**(d1 결정 — 인쇄 판면) — 같은 실행에서 HTML·DOCX는 `--theme`·설정 `design.theme`을 따르지만 PDF는 따르지 않는다
- **옛 경로는 `--legacy`** — 이전 출력이 꼭 필요하면 `--legacy`를 붙인다(`-i`만, `--type`도 여기서만 쓰인다 — 기본 경로에서 `--type`은 경고 한 줄). v2.0에서 없앤다(설계 Q6)

### Added (v1.12-d3 — PDF 그림 실측 배치: 흐름·돌림·한 쪽, 하한 미달은 실패)

- **그림마다 최소 글자 실측 배치** — `pdf_book`이 1회차 인쇄에서 그림(mermaid·차트)을 `div.td-fig`로 감싸 인쇄된 가장 작은 글자 pt(돌림·배율 포함)·내용 크기·캡션 높이를 재고, `techdoc_core/render/measure.py`의 새 `place_figures(measures, tokens) -> {그림 id: flow|rotate90|own_page}`·`predict_figure`·`below_min`이 흐름 → 90° 돌림(눕힌 한 쪽, 캡션도 함께) → 한 쪽(세로 판면 전체) 순으로 하한 `print.size.min`(7pt)을 처음 지키는 자리를 고른다. 옮긴 그림이 있으면 1회차를 다시 재고 마지막 인쇄에서 다시 실측한다. **쪼개기 없음** — 그림은 통째로(`break-inside:avoid`), 시작·끝 자리가 다른 쪽이면 `figures_split` 지적.
- **하한 미달은 실패** — 어디에 두어도 7pt를 못 지키면 줄이지 않고 흐름 그대로 찍은 채 `PdfReport.figures_below_min`(자리·잰 값·하한·돌림/한 쪽으로 얻을 수 있던 최댓값)에 싣고 `render --pdf`는 stderr로 알리고 종료 1. 새 플래그 **`--allow-small-figures`**만 경고로 낮춘다. `pdf_report.json`에 `figures`(그림마다 자리·쪽·최소 pt·흐름 pt·글꼴)·`figures_below_min`·`figures_split`·`figure_fonts_off`·`allow_small_figures`.
- **그림 글꼴 = 본문 글꼴 토큰** — PDF 인쇄에서 mermaid가 스스로 먼저(`startOnLoad`) 기본 글꼴·크기로 그리던 결함을 고쳐 토큰 글꼴·크기(`print.size.small`, 하한 위)로 그린다. 그림 글자의 글꼴이 `font.body`와 다르면 `figure_fonts_off` 지적. `/techdoc-doctor`에 「body font (token)」 항목(토큰 첫 글꼴 미설치면 실제로 쓰일 대체 글꼴 이름과 함께 경고) — 진단 16항목.
- **d3 리뷰 1차** — mermaid 설정을 공용 함수 `window.tdMermaidConfig`(새 `renderers/assets/mermaid-config.js`)로 모아 웹북(`webbook.js` 앞에 붙임)·책 PDF가 같이 쓴다: 최상위 `fontFamily`·`fontSize`, 시퀀스·간트·여정 글꼴·크기 키, 파이 글자 크기, 테마 CSS로 간트 축 눈금·제목·여정/타임라인 제목까지 본문 글꼴 토큰·한 크기(전에는 간트 축이 다른 글꼴이라 정상 원고가 `figure_fonts_off`로 종료 1, 시퀀스·파이가 큰 기본 크기). 그림마다 글자 CSS 크기 목록 `text_pt`. 돌림·한 쪽 둘 다 하한을 지키면 바로 선 한 쪽. `print.size.small` 미만 그림 목록 `figures_below_small`(측정). 실패 문구에 원고에서 고치는 길(방향 바꾸기·두 그림으로 나누기·글 줄이기·표로 옮기기, `FIGURE_FIX_HINT`). doctor 진입부에 공용 UTF-8 가드(cp949 콘솔에서 「—」로 진단이 멈추던 것). 공개 규칙 Q8-064를 코드와 같게 — 하한 미달은 실패·허용 옵션만 경고·small 미만은 목록(비공개 판정 매핑 reword로 재생성, `bundle_split` reword가 `enforce`도 정할 수 있게).

### Changed (v1.12-d3)

- 책 PDF의 mermaid 도표 글자가 12pt(mermaid 기본 16px)에서 토큰 `print.size.small` 9.5pt로 — 그림 글자는 표·캡션과 같은 단계(E18). 기존 원고의 큰 도표가 흐름에서 하한 아래로 내려가면 이제 돌림·한 쪽 배치 또는 실패 보고로 드러난다.

### Added (v1.12-d2 — 원본·배포본 두 벌)

- **`render --pdf --release [--stamp-org NAME]`** — 새 `techdoc_core/renderers/pdf_release.py`: `protect`(pypdf AES-256, 열기 암호 없음, 허용 = 인쇄·고품질 인쇄·접근성 추출 / 막음 = 편집·글 복사·주석·양식·쪽 조립)·`owner_password`·`check_release`(쪽 수·책갈피·링크 같음 + 권한 표)·`make_release`. 출력 `<출력>/원본/<이름>.pdf`(d1 PDF 바이트 그대로)·`<출력>/배포본/<이름>.pdf`·`release_report.json`. 폴더 이름은 설정 `render.release_dirs`(`original`·`distribution`, 기본 원본·배포본). 점검 지적이 있으면 종료 1.
- **권한 암호는 환경 변수 `TECHDOC_PDF_OWNER_PW`(12자 이상)로만** — 없거나 짧으면 빌드 전에 종료 1과 한국어 안내, 값은 stdout·stderr·보고 JSON·로그 어디에도 쓰지 않는다(`test_owner_password_never_printed`). 배포본 바이트는 AES 난수(IV·salt) 때문에 실행마다 다르다 — 암호 안전을 위해 시드를 고정하지 않으며, 점검 보고는 결정적.
- `--stamp-org NAME` — 배포본에만 기관 이름 워터마크(PyMuPDF). 없으면 `pip install pymupdf` 안내와 함께 종료 1. 워터마크는 PyMuPDF(core 의존).
- **d2 리뷰 1차** — 배포본은 임시 파일→`os.replace`로 써 깨진 파일이 남지 않고, 두 벌은 작업 폴더에서 전부 만든 뒤에만 `원본/`·`배포본/`에 내놓는다(하나라도 실패하면 아무것도 안 남김). **분권 `--release`**: 이번 빌드 보고(`pdf_report.json`)의 권 목록으로만 권마다 두 벌(`make_releases`, `release_report.json`은 `editions[]`), 옛 권은 이 도구가 쓴 매니페스트(`.techdoc_release.json`)에 있는 파일만 모든 옮기기가 끝난 뒤 치우고(비슷한 이름의 사용자 파일은 둠) 치운 이름·수를 stdout과 `release_report.json`(`removed`)에 보고, 옮기다 실패하면 되돌림. UTF-8 가드는 공용 `scripts/_cli_utf8.py`. 매니페스트 항목은 폴더 안 순수 `.pdf` 이름일 때만 따르고(경로 꼴·상위·절대·드라이브·비PDF·폴더 밖으로 풀리는 것은 건너뛰고 stderr·`skipped_manifest_entries`로 알림) 매니페스트는 지우기 전에 기록, 되돌리기는 항목마다 시도하고 복원이 실패하면 `.release_stage/bak`을 남겨 위치를 stderr로 알림. 이번 산출물과 이름이 정확히 같은 기존 파일은 덮어쓴다(실행 중 백업). NUL·제어 문자 이름은 미리 건너뛰고(`resolve()` ValueError 방지), 이번 실행이 만든 파일은 대소문자·8.3 짧은 이름 별칭(`samefile`)으로 가리켜도 지우지 않는다(대소문자만 바꿔 다시 빌드해도 산출물이 사라지지 않음). `원본`·`배포본`이 junction/심볼릭 링크면 정리는 그 대상 폴더 안에서 일어난다. `[pdf]` extra를 `pypdf[crypto]`로(AES-256 암호 공급자), 빌드 전에 공급자 확인(없으면 설치 안내·종료 1). `render` 진입부 stdout/stderr UTF-8 가드(Windows cp949 콘솔). `/P` 예약 비트(ISO 32000 Table 22) 1, `check_release`가 `/V 5·/R 6` 확인·보고, 워터마크 위치는 글자 폭 실측, d1 점검 지적으로 `--release`를 건너뛰면 알림. 불필요해진 `[pdf-pymupdf]` extra 제거(pymupdf는 core 의존).
- **짝수 쪽** — 프로필 키 `even_total_pages`(`methodology` true·`tech_report` false): 총 쪽 수가 홀수면 끝에 빈 쪽 1장(분권이면 권마다), `PdfReport.even_pad`에 기록. 본문 양끝 맞춤(`text-align:justify`+`word-break:keep-all`)은 `print.css`에 이미 있고 시험으로 고정. 본체 토큰은 표·캡션 9.5pt·주 8.5pt(가독성 결정) — 시리즈 관례 9/8pt는 시리즈 층 토큰이 덮는다(`test_f90_series_layer_tokens_can_set_book_sizes`).
- F90 — 조판(d1)과 원본·배포본(d2)으로 기대 전부 충족 (findings F90)

### Added (v1.12-d1 — 책 조판 PDF: 토큰·문서 종류 프로필·책갈피 3단·TwoPageRight·조립 뒤 실측)

- **책 조판 PDF** — 새 `techdoc_core/renderers/pdf_book.py`(`PdfBookExporter(tokens, profile).export(webbook_dir, ir, out, *, channel="chromium") -> PdfReport`)·`renderers/assets/print.css`(토큰 변수만). 웹북 쪽의 `<main>`을 IR 순서로 이어(쪽 접두 id·쪽 앵커 링크·절대 URI 자원) Playwright로 두 번 찍는다 — 1회차에 단위가 떨어진 쪽을 재고 장 시작 면 맞춤·차례 쪽번호·분권 지점을 정해 2회차. 판면·글자는 토큰(본문 10.5pt·표·캡션 9.5pt·주 8.5pt·최소 7pt·A4 거울 여백·글 폭 178mm·양끝 맞춤·어절 줄바꿈), 머리글·쪽번호는 CSS `@page` 여백 상자(Chromium 131 미만이면 대체 경로 없이 실패, doctor가 판을 알림).
- **문서 종류 프로필** `bundles/kinds/{tech_report,methodology}/pdf_profile.yaml`(`techdoc-pdf-profile/1`: `chapter_start`·`dividers`·`volume_max_pages`·`blank_pages`·`layout_rules`·`fill_min`, 분야·시리즈 층이 덮을 수 있음). 기본 `tech_report` = 빈 쪽·간지·분권 없음, `methodology` = 부·간지 홀수 시작(`recto_level: part` — 장마다 빈 쪽을 넣지 않음, `chapter`면 routing `chapters` 층의 장 첫 쪽까지)·반표제지·Q8-061 판면 채움 측정(kind.yaml 주석이던 규칙이 실제로 읽힘). 분권 쪽 수(`volume_max_pages`)는 문서 종류에서 null, 분야·시리즈 층이 준다(부 경계, 작은 쪽 30% 미만이면 장 경계 — 글은 자르지 않음). 장 첫 쪽은 머리글을 걷는다(Chromium이 이름 붙은 쪽의 `:first`를 지원하지 않아 후처리로).
- **후처리(pypdf)** — 책갈피 3단(부·장·절, IR에서)·앞붙이 로마 숫자 PageLabels·`/PageLayout /TwoPageRight`·제목 메타·`DisplayDocTitle`·고정 시각(`SOURCE_DATE_EPOCH` 또는 IR 원천 해시)·고정 파일 식별자 — 같은 입력이면 같은 PDF 바이트. 차례 내부 링크는 Chromium이 낸다.
- **조립 뒤 실측** `pdf_report.json`(`PdfReport`): 쪽 수·본문 pt 최빈값·비율·Type3 글꼴·제목 메타·책갈피·링크 수·장 시작 면 위반·홀수 시작 단위 쪽·빈 쪽과 비율·간지·못 그린 도표(자리·까닭 — render는 stderr로 알리고 종료 1)·합성 기울임(P21, 합친 글자·그래픽 행렬로 판별)·잘린 글자(P01 — 인쇄 매체에서 넘침을 숨기는 상자의 scrollWidth 초과를 인쇄 전 실측)·판면 채움 미만 쪽.
- **`render --pdf [--pdf-channel NAME]`** — 웹북을 만든 뒤 `<출력>/pdf/<제목>.pdf`. 프로필은 `--project` 설정 `kind`(기본 tech_report), 색은 중립 `light` 토큰. 점검 지적이 있으면 종료 1, 인쇄 불가 2. 옛 단일파일 `--formats pdf` 경로는 그대로.
- 토큰 `print.size.folio`(9pt)·`print.size.running_head`(7.5pt)·`quote.style`(normal — 한글 합성 기울임 금지, P21)·`quote.weight`(600). `WebbookExporter`가 마지막 렌더의 IR·쪽 주소를 `last_book`·`last_page_urls`로 남긴다(출력 무변경). 새 선택 의존성 `pypdf>=4`(`[pdf]` extra).
- F90 d1 몫 — 기대 중 조판 값(토큰)·양면 홀수 시작(프로필)·차례 링크·책갈피 3단·TwoPageRight·양끝 맞춤·조립 뒤 재측정·판면은 본체/절 시작·간지·분권은 프로필·Type3·제목 메타·P01·P21; 남은 것: 원본·배포본 두 벌(d2). F84 중간 단계(이 판 d4에서 닫힘) — ② PDF 후처리 책갈피(태그 없이); 남은 것: ① DOCX 구조 변환(d4).

### Fixed (v1.12-c7 — 웹북 대조 회귀가 찾은 렌더 결함 10종)

- **`--from-md` 장 순서** — 첫 헤딩이 `# <id> — <제목>` 꼴이 아니면(`# 머리말`) 장 id를 파일 이름 `<id>. <제목>`에서 읽는다(`ir._md_chapter_id`). 전에는 헤딩 글자가 장 id가 되어 부 안 순서가 제목 글자순(0.3 → 0.2 → 0.1)이었다. 헤딩 글은 장 제목(`label`)으로 남는다.
- **참고문헌 정렬 — 보이는 첫 지은이 글자 순** — 항목에 보이는 첫 지은이의 첫 쉼표 앞 글자(문장 부호 무시·대소문자 무시)로 정렬한다(`cite._shown_key`). 전에는 성으로 줄여 정렬해 단체 이름(「Rain Bird」가 B 자리, APA 9.44 위반)과 뒤집히지 않은 원자료 이름(「Jihoon Kim」이 K 자리)이 독자가 보는 글자 순을 깨뜨렸다. 본문 인용 표기는 그대로.
- **지은이 줄임표 보존** — 원자료 지은이 목록의 `…`(21명 이상 APA 꼴)를 버리지 않고 참고문헌 항목에 `19명, … 마지막` 꼴로 싣는다(APA 9.8). 전에는 `& 마지막`으로 이어 다 적힌 것처럼 보였다.
- **차트 캡션 보존** — ```chart 명세의 `caption`을 SVG 아래 `<figcaption class="chart-caption">`으로 싣는다(그리지 못한 차트도 캡션은 남는다). 캡션 속 인용은 본문과 같은 저자-연도 링크.
- **차트 SVG 속 인용 번호** — 차트 제목·범례(계열 이름)·축·항목·각주의 `[REF-n]`을 링크 없는 저자-연도 글로 바꾼다(목록 밖이면 「[출처 미확인]」). 렌더 HTML에 `REF-\d` 글자가 남지 않는다(F89 후속).
- **통화 `$` 여럿** — 닫는 `$` 바로 뒤가 숫자면 짝이 아니라 다음 금액의 여는 `$`로 본다(pandoc 규칙, 여는 쪽이 금액 꼴일 때만). `$12.75~15.25/ac … ($278.67)`이 수식으로 묶여 그 사이 인용이 번호 그대로 보이던 결함(F74① 후속).
- **가운뎃점 인용 목록 공백** — `REF-a · REF-b · REF-c` 서술형 목록이 원고 구분자를 그대로 쓴다(공백 겹침·유실 없음).
- **괄호 안 인용** — 괄호 안의 독립 항목 자리(괄호 첫머리 또는 `;`·`,`·`:`·`—` 뒤)에서 `)`나 출처 설명(`, …)` — 설명 속 괄호 한 겹까지)이 이어지는 맨 번호는 괄호형 `(…; 지은이, 연도, 설명)`으로(APA 8.11 — 괄호 속 괄호 없음). 전에는 괄호 첫머리만 괄호형이고 `(…; REF-n)`·`(공통 — REF-a, REF-b)`은 서술형 `지은이(연도)`였다. 이름표가 붙은 인용(`(틀 REF-a·모형 REF-b)`)은 서술형 그대로.
- **줄여 쓴 번호 목록** — `REF-2160·605·691`의 뒤 번호는 `REF-`만 줄인 것으로 읽는다: 적힌 그대로(605) → 목록에 없으면 앞 자리 공유(`REF-2160·170` → 2170) → 머리 자릿수 0 채움(옛 규칙) 순으로 참고문헌 목록에 있는 첫 것. 둘 다 있어 모호하면 원문대로. 아무것도 없으면 「[출처 미확인]」 + `missing` 보고. 전에는 머리 자릿수로 0을 채워(`REF-0605`) 없는 번호가 되어 인용이 사라졌다. `cited_ids`·`protect_refs`·`scan_text`에 `known` 인자(뒤 위치 인자, 기본 없음), qc V92도 같은 규칙.
- **수식 없는 쪽의 `\$`** — MathJax를 싣지 않는 쪽(수식 보호 결과가 비면)은 원고의 통화 이스케이프 `\$`를 `$`로 보인다(코드·pre 안과 태그 속성은 원고 그대로). 전에는 백슬래시가 독자에게 보였다. 수식이 있는 쪽은 MathJax(processEscapes 기본)가 처리하므로 그대로.
- **차트에서만 인용한 문헌** — ```chart 명세 글(제목·범례·축·각주·caption)의 인용도 쓰인 문헌으로 센다(`cite.chart_texts` → `cited_ids`·`scan_text`). 전에는 웹북 `used`에서 빠져 차트 속 인용이 「[출처 미확인]」이 되고 참고문헌 쪽에서도 빠졌으며 missing에도 잡히지 않았다. qc V92·렌더 앞 게이트도 같은 규칙(차트 속 번호 = 수식 밖 인용).
- **모호한 줄인 번호 보고** — `REF-2001·002`에서 적힌 그대로(002)와 앞 자리 공유(2002)가 둘 다 목록에 있으면 적힌 그대로를 고르되 `CiteIndex.ambiguous`에 기록하고 웹북 stats `citations.ambiguous`·`render` stderr 경고·qc V92 알림 지적으로 보고한다(조용한 선택 없음).
- **본문 인용의 단체 지은이** — 여러 지은이 중 쉼표 없는 이름은 사람 이름 꼴이 확실할 때(영문 2~3어·단체 낱말 없음·도메인 꼴 아님·같은 자료의 기관·출처 칸 이름 아님)만 성으로 줄인다. 그 밖은 이름 전체 — 「Bird & Encyclopedia.com」 → 「Rain Bird & Encyclopedia.com」(APA 8.11·9.44 — 본문 첫 요소 = 참고문헌 첫 요소). 단체 낱말 사전에 Industries·Instruments·Systems·Technologies·Solutions·Labs·GmbH·LLC 등 추가.
- **괄호 안 인용의 뒤 글에 다른 인용** — `(A, REF-001, 그리고 REF-002의 방법)`의 「, 그리고 …」는 출처 설명이 아니므로 앞 인용을 괄호형으로 만들지 않는다(두 인용 모두 서술형 — 「그리고 …」가 앞 문헌의 쪽 위치처럼 읽히지 않게).

### Changed (v1.12-c7)

- `cite.cited_ids`·`protect_refs`·`scan_text`의 `known` 없이 부른 기본 동작: 줄인 번호 목록의 뒤 번호를 머리 자릿수 0 채움(`REF-0605`) 대신 **적힌 그대로**(`REF-605`)로 읽는다. 렌더·qc 경로는 모두 `known`을 넘긴다.
- qc 엔진: 게이트 행의 지적이 모두 알림(`Finding.kind == "advisory"`, `registry.ADVISORY_KIND`)이면 막음·구조 수준이라도 그 행을 경고로 낮춘다(`reason` 표기). 다른 지적과 섞이면 게이트 수준 그대로. 지금은 V92 「모호한 줄인 번호」만 쓴다.

### Added (v1.12-c5 — 캡션·표 정규화·핵심요약 작성 규칙·가독성 게이트·V95 그림 설명)

- **캡션 태깅** — `md_to_html`이 「`**그림 1-1.** …`」·「`표 2-3. …`」·「`*그림 1-1. …*`」로 시작하는 단락에 `class="caption"`(웹북 CSS가 가운데 정렬)을 단다(`_tag_captions`). 판정은 새 `techdoc_core/text/caption.py`의 `is_caption_line`(qc V95와 공용) — 굵게·기울임으로 연 캡션은 번호 뒤 마침표가 없어도(로마 숫자 문서 「`**표 I.1-1 제목**`」) 캡션이되 닫힌 뒤가 비었거나 「빈칸 + 제목」이어야 하고, 맨 글은 마침표가 있어야 캡션. 본문 문장 「표 3-2는 …」·「**그림 1**에서 보듯 …」·「*그림 2* 참고하라는 문장이다.」는 건드리지 않는다.
- **표 정규화** — 변환 전 `_normalize_tables`가 표 행 사이 빈 줄을 걷어 한 표로 잇고(원시 파이프 노출 방지), 표 마지막 행 바로 뒤 문단 앞에 빈 줄을 넣는다(표의 행으로 삼켜지지 않게). 잇는 자리는 새 `techdoc_core/text/tables.py`의 `table_gaps`(qc `PLG-RD-table_split`과 공용) — 머리행·구분선을 가진 표 안에서 빈 줄 하나로 떨어진 연속 행과 머리행·구분선 사이만. 구분선을 가진 다음 표, 구분선 없는 파이프 문단끼리, 두 줄 이상 띄운 행(표 아래 「| 주: … |」)은 잇지 않고 코드 펜스 안은 건드리지 않는다. 글자는 지우지 않고 빈 줄만 빼거나 더한다.
- **핵심요약 작성 규칙** — `prompts/tech_card.md`·`project_card.md`·`product_card.md`에 `quick_summary`(`{"summary": "…"}` — V21 옛 꼴 요약과 같은 칸 이름·한계 20~160자·1~2문장) 절: 카드 고유 명제 + KeyRef 수치, 상투구·행위 서술·REF 토큰 금지. 출력 형식 키에 `quick_summary`.
- **그림 설명 규칙(요구 R6-2)** — 작성 지시문 셋과 별첨 지시문 둘(`appendix_tech`·`appendix_project`)에 「캡션과 앞뒤 설명은 그림·표·도식이 말하는 결론과 읽는 법을 쓴다 — 배치·구성 나열·「흐름은 ~로 이어진다」만으로 끝내지 않는다」. P0 「반드시 할 것」 자리는 f2-1(`principles.yaml`)이 만든다.
- **V95 그림 설명 구성 나열**(본체·경고, 요구 R6-2) — 캡션을 뺀 설명 묶음(캡션 바로 앞뒤 문단)의 문장이 **모두** 배치·구성·나열 문장(「왼쪽에는」「위에는」「~로 구성된다」「흐름은 ~로 이어진다」「A는 X를, B는 Y를 나타낸다」)일 때만 지적한다. 배치 표지어 없는 문장(뜻·결론 서술 — 「병목은 서버 쪽에 있다」) 하나가 있으면 통과. 결론 연결어·수치 비교는 배치 문장 안에서만 보조로 본다. 캡션 글(제목)은 판정 밖. 표지어는 새 사전 `bundles/core/dicts/caption_layout_words.json`(`layout`·보조 `interpretive`, 범용 한국어, 층이 덮음). 캡션 줄 판정은 웹북과 공용(`techdoc_core.text.caption`). 원고(카드, 없으면 산문 원고)와 웹북 출력 모델(`<figcaption>`·`<p class="caption">`)을 같은 판정으로 보고, 원고에서 본 캡션은 웹북에서 다시 세지 않는다. 시리즈 15편 측정: 10편 0건, 서식 기입란 표 5건(「맨 위에는 … 적는다」)·X1 웹북 3건.
- **가독성 게이트(본체·경고, E18 ④)** — 새 `techdoc_core/qc/gates/readability.py`: `PLG-RD-text_wall`(표·그림·상자 없이 이어진 글 1,000자 초과, `extra.readability.max_text_run`) · `PLG-RD-quick_summary_missing`(본문·별첨 카드의 핵심요약 없음 — methodology는 V21이 세므로 문서 종류 묶음이 끔) · `PLG-RD-quick_summary_ref`(핵심요약 안 REF) · `PLG-RD-table_split`(빈 줄로 끊긴 표). 이미 있는 게이트와 겹치는 지표는 새로 만들지 않았다 — 시각 밀도는 `PLG-FG-visual_density`(설정 `extra.readability.min_visual_per_1000`을 실으면 천 자당 기준·표·mermaid·차트·이미지·상자를 셈, 천 자 미만 카드는 보지 않음. 문서 종류 `tech_report`가 1.0을 싣는다(경고 — 하한 경고는 E18 허용, 요구 R6-1). 설정이 없는 종류는 format_gate 기준 그대로), 표 결함은 V15·V91과 대응표(`READABILITY_INDICATORS`).
- **웹 그림 글자 실측을 qc로** — 출력 어댑터가 웹북 폴더의 `figure_report.json`(`render --webbook --measure`)을 `OutputModel.figure_report`로 싣고, 게이트 `PLG-FIG-web_min_text`(V80 계열의 화면 측, 본체·경고)가 하한 미달 그림을 지적한다. 보고서가 없으면 대상 없음, 깨졌으면 지적 1건.
- 게이트 92 → 98종(V95·PLG-FIG-web_min_text·PLG-RD 4종). 시리즈 차분 비교 게이트(`PORTED`)에는 영향 없음(신규 게이트).
- 가독성 인프라 흡수 다섯 건 — 차트 SVG(c3)·콜아웃 상자(b6)·캡션 태깅과 표 정규화·핵심요약 작성 규칙·가독성 정량 게이트(c5) (findings F71)
- F91 부분 대응 — qc 어댑터의 `figure_report.json` 읽기(c5); 남은 것: PDF 그림별 최소 글자 실측·배율·돌림(d3)

### Added (v1.12-c4 — 그림 글꼴 토큰 주입·가로 이동·웹 그림 글자 실측)

- **mermaid 초기화가 토큰에서** — `webbook.js`가 글꼴은 `--tok-font-body`, 크기는 `--tok-web-size-small`(`--tok-web-size-diagram-min` 아래로는 내리지 않음)에서 읽는다(리터럴 글꼴 이름 없음).
- **좁은 화면은 줄이지 않고 가로 이동** — `pre.mermaid`는 `overflow-x:auto`, 도표 svg는 고유 크기 그대로(mermaid의 폭 100%·max-width 축소를 되돌림). 좁은 화면에서 그림 아래에 「좌우로 밀어 전체를 봅니다」 안내.
- **웹 그림 글자 실측** — 새 `techdoc_core/render/measure.py`: `measure_web_figures(webbook_dir, viewport_widths=(400, 1280))`가 Playwright로 그림마다 가장 작은 글자 px를 재고, `build_report`·`write_report`가 `figure_report.json`(게이트 `PLG-FIG-web_min_text`)을 쓴다. 하한 미달은 fail 보고(글자를 줄이거나 지우지 않음). `render --webbook --measure`(미달 종료 1, 브라우저 없음 종료 2). 웹북 HTML은 측정 유무와 무관하게 같다.
- F91 부분 대응 — 기대 중 mermaid·차트 초기화의 토큰 글꼴·크기, 좁은 화면 가로 이동, 웹 쪽 그림별 최소 글자 실측(c3·c4); 남은 것: PDF 그림별 최소 글자 실측·배율·돌림(d3), qc 어댑터의 `figure_report.json` 읽기

### Added (v1.12-c3 — 차트 블록 → 인라인 SVG)

- **```` ```chart ```` 펜스 → 인라인 SVG** — 새 `techdoc_core/renderers/charts.py`(`render_chart(spec, tokens)`·`render_chart_block`·`render_error`). 종류 `bar`·`paired_bar`(`grouped_bar`)·`line`·`radar`·`heatmap`·`scatter`·`box`·`timeline`·`stacked_bar`(시리즈 수정 반영판 이식 — `width`/`height` 명시, `<br/>` 글자 노출 0). 글꼴·글자 크기·색은 모두 토큰(`font.body`·`fig.text_px`·`color.chart.s0~s5`·테마색)에서 읽어 SVG 속성으로 싣는다 — `<style>`·스크립트·외부 요청 없음(CSP 안전). 같은 명세·같은 토큰이면 같은 바이트(id = 내용 해시)
- **글자 하한·어절 줄바꿈** — 글자 크기는 `fig.text_px`(14)이고 `web.size.diagram_min`(11px) 아래로 내려가지 않는다(축소로 숨기지 않음). 항목 이름은 어절 단위로만 접고 낱말 가운데를 끊지 않는다 — 어절이 칸보다 길면 글자를 자르지 않고 캔버스를 넓힌다
- 새 토큰 `fig.text_px`·`color.chart.s0~s5`(본체 `tokens.yaml`, 가독성 값)
- `md_to_html(..., chart_tokens=None, chart_errors=None)` — 차트 펜스는 수식 보호보다 먼저 떼어(JSON 속 `$` 보존) SVG로 되돌린다. 웹북 쪽에 `<figure class="chart-fig">`(좁은 화면은 가로 이동), 통계 `chart_errors`
- **못 그린 차트는 지우지 않는다** — 오류 상자(`.chart-error`, V91이 잡음) + 캡션 보존 + `stats["chart_errors"]` 보고
- F71 중간 단계(이 판 c5에서 닫힘) — 기대 ① 차트 SVG를 웹북에 흡수(c3); 남은 것: ② 콜아웃·③ 캡션/표 정규화·⑤ 가독성 게이트(c4·c5), ④ writer 프롬프트 · F91 부분 대응 — 차트 글꼴·하한·좁은 화면 가로 이동(c3); 남은 것: mermaid 초기화·그림별 최소 글자 실측(웹 c4, PDF d3)

### Added (v1.12-c2 — 렌더 앞 서지 게이트·V92)

- **`render --gate on|off`(기본 on)** — 웹북(`--cards-dir`·`--from-md`)·단일파일 HTML·PDF·DOCX를 만들기 전에 서지 게이트 V68·V8·V13·V45·V92를 돈다(`techdoc_core/render/pregate.py`). 막음 수준 지적이 있으면 렌더하지 않고 종료 1 + 지적 표, 경고는 표만 내고 진행한다. 수준은 `/techdoc-qc`와 같은 설정(`techdoc.project.yaml` — 문서 종류·시리즈 층이 올린 값 포함)을 따라, V68은 본체 경고·시리즈가 막음으로 올리면 렌더가 멈춘다. 목록에만 있고 안 쓰인 문헌(V8 고아 REF)은 참고문헌 쪽이 쓰인 문헌만 싣기에 렌더에 영향이 없어 이 단계에서 뺀다(`/techdoc-qc`에는 남음). 참고문헌 목록이 없으면 인용 검사가 성립하지 않아 건너뛴다. `md` 출력만 낼 때는 돌리지 않는다.
- **V92 렌더가 못 푸는 인용**(본체·막음, 게이트 91 → 92종) — ① 인용 뒤 괄호 `[REF-n](…)`(마크다운이 링크로 삼켜 죽은 링크) ② 수식 속 인용 번호(수식은 바꾸지 않아 독자에게 번호가 보임) ③ 목록에 없는 번호 중 범위(`REF-205~208`)·참고문헌 발췌 속 번호(한 개로 적힌 본문 인용은 V8이 잡는다). 인용 읽는 규칙은 렌더러와 같다(`renderers.cite.scan_text`, 수식 가름은 웹북 변환과 같은 `protect_math`). 막음 수준은 V8·V45와 같다 — 깨진 인용은 독자에게 그대로 보이는 품질 결함이고, 렌더 앞이라 첫 문서도 렌더 전에 고칠 수 있다. 시리즈 게이트별 건수에는 영향 없음(신규 게이트).
- **V45·V92 중복 지적 없음(F111)** — V45는 md 원고·렌더 트리를, V92는 카드·md 원고를 읽는다. md 원고에서 V45가 이미 잡는 `[REF-n](` 꼴은 V92가 세지 않고(V92는 V45가 제외하는 주소 꼴만 더 본다), 카드는 V45가 읽지 않아 V92만 센다. `--from-md` 렌더 앞 게이트는 V45도 함께 돈다. 게이트 지적에 코드 칸 `kind`를 더했다(있을 때만 결과 JSON에 실림) — V8 고아 REF는 `kind: orphan`.

### Changed (v1.12-c2 — 이전 판 사용자 주의)

- **렌더 앞 서지 게이트가 기본으로 켜짐** — 이전 판에서 렌더되던 원고도 수식 속 인용 번호(V92 ②)·범위/발췌 속 목록 밖 번호(V92 ③)·`[REF-n](…)`(V92 ①)·목록에 없는 인용(V8)이 있으면 막음 수준 지적으로 렌더가 멈춘다(종료 1). 막히면 원고를 고치거나 `render --gate off`로 건너뛴다.

### Added (v1.12-c2 — 이어서)

- F80 `[REF-n](` 한 줄 검사가 렌더 앞 게이트에 들어갔고(기대 ① — 기대 ②는 c1의 markdown 변환 전 자리표시 치환) 두 기대 모두 충족 (findings F80)
- F89 부분 대응 — c1의 저자-연도 인용·참고문헌 쪽에 더해 V68·V8·V13이 렌더 앞 게이트로 돌고, 목록 밖·수식 속 인용을 V92가 렌더 앞에 잡는다; 남은 것 V68의 「… Lab」 등 「… Team」 밖 단체 지은이 꼴(정당한 단체명과 구별이 안 돼 시리즈 층 설정으로)

### Added (v1.12-c1 — 저자-연도 인용·참고문헌 쪽)

- **저자-연도 인용(APA 7)** — 새 `techdoc_core/renderers/cite.py`(`CiteIndex.from_reference_list`·`label`·`references_html`·`references_md`·`protect_refs`·`restore_refs`·`cited_ids`). 원고 표기 `[REF-xxx]`는 카드·KeyRef·IR md에 그대로 두고 **렌더 때만** 독자 표기 `(지은이, 연도)` 링크로 바꾼다(설계 D5.2): 1명 `(Kim, 2020)` · 2명 `(Kim & Lee, 2020)`·`(김철수·이영희, 2020)` · 3명 이상 `(Kim et al., 2020)`·`(김철수 외, 2020)` · 지은이가 없거나 자리표시면 단체 지은이(KeyRef `institution` — qc V68과 같은 설정 `extra.citation.group_author_fields`, `[]`면 끔) → 그것도 없으면 제목 앞부분 · 연도 없음 `n.d.`·`연도 미상` · 「et al.」 꼴이 겹치는 다른 지은이 목록은 갈라질 때까지 이름을 더 적고(APA 8.18, `Wang, Yang, et al., 2024`) 같은 표기·같은 해는 참고문헌 정렬 순서(제목 순)로 `2020a`·`2020b` · 여러 건은 APA 순서로 `;`, 같은 지은이는 연도만 잇는다. 시리즈 15편 참고문헌 목록(시리즈 층 설정 `group_author_fields: []`)으로 측정한 본문 인용 표기가 시리즈 렌더와 글자 그대로 같다(측정 — 통과 조건 아님). 맨 번호 서술형(`REF-006은` → `농촌진흥청(2021)은`, 조사는 이름 끝 받침에 맞춤)·괄호 안 맨 번호·번호 뒤 출처 설명(`REF-012(…, 18쪽)`)·범위 `REF-205~208`·줄여 쓴 목록 `REF-136·144`·대괄호 목록 `[REF-001, REF-002]`도 읽는다. 시리즈 `apa_cite`를 플러그인 KeyRef 스키마(`authors`·`institution`)에 맞게 옮겼다. 입력 목록 순서와 무관하게 같은 표기(결정론). 목록에 없는 번호는 지어내지 않고 번호도 보이지 않는 「[출처 미확인]」 표지(`span.cite-missing`)로 두며(아는 번호와 섞이면 아는 것만 인용), 본문·발췌 모두 통계 `missing`과 stderr로 보고한다(렌더 앞 서지 게이트는 c2). 링크 글자 속 번호(`[보기 REF-012](url)`)도 링크 대상을 그대로 둔 채 저자-연도 글로(중첩 `<a>` 없음), 쪽 위치 `(REF-001, p. 3)` → `(Kim, 2020, p. 3)`. 코드(펜스·인라인·4칸 들여쓴 블록) 안은 원고 글자 그대로, 수식 속 번호는 바꾸지 않고 통계 `in_math`·경고로 알린다.
- **참고문헌 쪽 `references.html`** — 웹북 맨 끝(사이드바·목차·검색 색인에도 실림). 쓰인 문헌만, APA 순서(영문 묶음 → 국문 묶음, 첫 지은이·지은이 줄·연도·제목), 앵커 `#ref-<번호>`, 항목에 REF 꼬리표 없음(꼬리표 두 번 찍기 제거). 발췌는 접은 상자(`details.ref-excerpt`) 안에 전문 — 화면에서만 접고 글은 자르지 않는다. 발췌 속 다른 문헌 번호도 독자 표기로(쪽에 실린 문헌은 쪽 안 링크, 목록에만 있는 문헌은 표기만, 목록에 없는 번호는 원문 그대로). 같은 폴더에 참고문헌 없이 다시 렌더하면 묵은 쪽을 지운다.
- **웹북 연결** — `WebbookExporter.export`·`export_md_dir`에 키워드 인자 `refs`·`citation`(기존 인자 그대로), 통계 `citations{style, cited, missing}`. `refs`는 경로 또는 만들어 둔 `CiteIndex`. `render --webbook`의 `--refs`(없으면 설정 `paths.references` → 입력 폴더·그 위 두 단계의 `reference_list.json`), 못 찾으면 경고, 목록에 없는 인용은 건수 경고. `--from-md`(md 왕복)에도 참고문헌 쪽과 인용 링크 (findings F83)
- **설정 `render.citation: author_year | ref_number`** (기본 author_year) — 옛 번호 꼴이 필요한 프로젝트만 `ref_number`(번호는 보이되 링크·앵커·F80 보호는 같다). 다른 값은 설정 오류.
- `md_to_html(md, refs_href="", *, attr_list=False, cite=None)` — 인용을 markdown 변환 **전에** 자리표시로 바꾸고 변환 뒤 되살린다. `[REF-852](16.5절)`이 인라인 링크로 삼켜져 죽은 링크·중첩 `<a>`가 되던 것을 구조적으로 막는다(cite 없는 옛 번호 꼴도 같다). 헤딩 속 인용은 헤딩 id를 바꾸지 않는다. 저자-연도 링크(`a.ref.cite`)는 번호용 위첨자 꼴 대신 본문 글자로(읽기 층 CSS). F80 중간 단계(이 판 c2에서 닫힘) — ② 렌더 단계 순서; 남은 것 ① `\[REF-\d+\]\(` 오식 검사(c2)
- 단일파일 MD(`MarkdownExporter.export(..., cite=)`, `render --formats md --refs`) 참고문헌 절도 쓰인 문헌만 APA 순서로(편집용 원고라 항목 끝 대조 번호 한 번). `--project`의 `render.citation`·`group_author_fields`·`paths.references`를 웹북과 같게 따르고, `--refs` 경로가 없으면 경고한다. 웹북이 목록을 자동으로 찾으면 입력 폴더 기준 몇 단계 위에서 찾았는지 stderr로 알린다.
- F89 부분 대응 — 본문 저자-연도 인용·REF 번호 숨김·참고문헌 앵커 링크·꼬리표 중복 제거; 남은 것 렌더 앞 서지 게이트(V68 지은이 자리표시 — 「… Team」 단체 지은이 구멍 포함·V8 고아 REF·V13 중복, c2)

### Changed (v1.12-c1)

- 인용 규칙 문구(`prompts/_shared/citation_rules.md`·루트 `CLAUDE.md`): 「원고 표기 `[REF-xxx]` 마침표 앞 / 독자 표기: 렌더러가 (지은이, 연도)로」. 원고에 저자·연도를 `[REF-xxx]`와 병기하지 않는다(독자 표기에서 두 번 찍힘), 인용 바로 뒤에 괄호를 붙이지 않는다.

### Added (v1.12-b6 — IR 기반 웹북: 전문 검색·경로·「이 페이지」·상자·글자 단계)

- **웹북이 IR에서 렌더** — `WebbookExporter.export`·`export_md_dir`(인자 그대로)가 안에서 IR을 만들고(`render.ir.assemble_ir_from_cards`·`assemble_ir_from_md` — 디스크에 쓰지 않는 새 조립 함수, `build_ir_*`는 이것 + 쓰기) `_write_book_from_ir`로 쓴다. 쪽 순서는 IR의 자연 정렬, 도표·그림·정형 블록 위치는 `render_group_md` 그대로. 판본 제외·문장 패치(`--variant general`·`--exclude-config`)는 IR을 만들기 **전에** 카드에 적용해 뺀 카드가 쪽·사이드바·검색 색인 어디에도 없다. `--from-md`도 IR 규칙을 따라 같은 부에 같은 장 id md가 둘이면 오류(종료 2)로 멈춘다(예전에는 둘 다 렌더). 분할 카드 쪽 제목은 IR 장 제목(분할 미주를 뺀 부모 제목). `IRChapter.source`(md 원래 경로, `book.json`에는 없음).
- **전문 검색** — 쪽마다 `{u, t, h: [소제목], x: 쪽 전문}`, 글자 상한 없음(옛 `_plain(cap=1500)`·`assets/search-index.js` 제거). 색인은 `assets/search/manifest.js` + 쪽 경계에서만 나눈 조각 `NN.js`로, 검색창을 처음 쓸 때 차례로 불러온다(file:// 대응). 결과 판은 제목·소제목·문맥 한 줄·낱말 표시, 모든 낱말 AND, 30건씩 더 보기, 방향키·Enter·Esc, `/`·Ctrl+K. 결과를 누르면 그 쪽의 첫 자리를 표시하고 그리로 간다(`#q=`). 새 `techdoc_core/renderers/assets/search.js`.
- **경로 막대**(부 › 장 › 절 — 장은 routing `chapters` 라벨이 있을 때, 부는 목차 `contents.html#part-NN`로) · **「이 페이지」 레일**(h2·h3, 스크롤 위치의 절 표시, 인쇄 단추, `web.layout.rail_breakpoint` 아래에서 숨김). 둘 다 `<main>` 밖이라 V91·출력 지표가 본문으로 세지 않는다.
- **상자 5종** — `!!! 정의|주의|수식|핵심|예시 "제목"`(영문 `definition`·`caution`/`warning`·`formula`/`math`·`key`/`important`·`example`도)을 범용 class `admonition definition|caution|formula|key|example`로(`webbook_md2html.ADMONITION_KINDS`), 모르는 종류는 그대로 기본 상자. 색은 토큰 `color.semantic.info`·`color.semantic.caution`과 새 `color.callout.{formula,key,example}`, 어두운 테마는 글자색과 섞어 제목 대비를 올린다.
- **글자 단계(E18 8)** — 본문 `web.size.body` > 표 = 캡션 = 그림 `web.size.small`. 그림·표 바로 옆 `*캡션*` 줄은 `p.caption`. mermaid 글자도 `web.size.small`.
- **mermaid·MathJax 동봉(D-3)** — `techdoc_core/renderers/assets/vendor/`에 mermaid 11.4.1(`mermaid.min.js`, MIT)·MathJax 3.2.2(`es5/tex-svg-full.js`, Apache-2.0 — 모든 TeX 확장(`boldsymbol`·`cancel`·`color`·`mhchem`·`mathtools`·`physics` …)과 글꼴을 품은 한 파일이라 autoload 확장 파일 없이 오프라인·인쇄에서 그려진다) + LICENSE·README(판·받은 곳·선택 이유)·무결성 목록 `MANIFEST.sha256`. MathJax 메뉴·탐색기·보조 MathML을 꺼서 SRE를 jsdelivr에서 부르는 경로를 막았다(렌더 시험에서 `file:` 밖 요청 0, 동봉본 밖 출력의 외부 URL 0). 웹북은 쓰는 쪽이 있을 때만 `assets/vendor/<lib>/`로 복사하고(수식 판정은 md 수식 보호 결과 — 통화 `$`만 있는 쪽은 싣지 않음), 그 쪽에만 싣는다. 같은 출력 폴더에 다시 렌더하면 이 렌더러가 만든 `vendor/mermaid`·`vendor/mathjax`는 지우고 다시 써 묵은 판이 남지 않는다. 표지·목차는 스크립트 없음. CDN 호출 0. 배포 ZIP 약 +1.5 MB(압축). `techdoc-plugin/.gitattributes`로 이 폴더 줄끝 변환 금지.
- 새 자산 `assets/webbook-reader.css`(출력도 같은 이름 — 본문 쪽 읽기 층, 기본 층 뒤에 실어야 하는 순서 의존을 머리 주석에 적음, 토큰 var만·리터럴 lint 0)·`assets/webbook.js`(mermaid 실패 시 도표 아래 오류 상자 `.diagram-error`). 검색 결과 강조는 원문에서 자리를 찾아 조각마다 이스케이프(`amp`·`lt`·`mark` 검색어가 엔티티·태그를 깨뜨리지 않음), 못 불러온 색인 조각 수를 상태 줄에 알린다. 기본 층 `assets/webbook.css`(테마·사이드바·표지·목차)는 바이트 그대로라 테마 4종 값·표지 해시 불변. 새 토큰 `web.layout.{search_panel_w,rail_w,rail_breakpoint}`. 웹북 파일은 `\n` 줄끝 UTF-8 바이트로 쓴다(운영체제와 무관하게 같은 해시, G13). 좁은 화면에서 접힌 사이드바 그림자가 비치던 것 수정.
- `check_public_boundary`는 동봉본 중 **무결성 목록(`vendor/MANIFEST.sha256`)의 경로·sha256이 둘 다 맞는 파일만** 건너뛴다(받은 바이트 그대로라 고칠 수 없는 압축 코드 속 우연한 글자 조각). 목록 밖 파일·해시가 다른 파일·목록에만 있는 파일은 `[동봉본]` 검출로 막고, 목록 밖·바뀐 파일은 낱말 검사도 한다. README·목록 자체는 늘 검사. `build_release` 발행 앞단 점검도 같은 목록으로 동봉본 무결성을 대조한다(낱말 목록이 없어도).
- F93 중간 단계(이 판 d4에서 닫힘) — 웹북 전문 검색·경로·상자 종류·글자 단계·IR 렌더; 남은 것 DOCX·MD를 같은 IR에서 내기(d4)·장 머리 지표(절·그림·표 수, 읽는 시간)

### Changed (v1.12-b6)

- `render --webbook --from-md`(`export_md_dir`)는 IR 규칙을 따라 같은 부에 같은 장 id의 md가 둘이면 내용을 버리지 않고 오류 메시지와 함께 **종료 2**로 멈춘다(예전에는 둘 다 렌더).

### Added (데이터 외부 반출 금지)

- 데이터 외부 반출 금지(P0) 공통 규칙 `prompts/_shared/data_boundary.md` — 로컬 문서·데이터는 사용자가 명시적으로 요청한 전송이 아니면 밖으로 내보내지 않는다. 대상·외부·금지 예·허용 범위·조사 검색어 규칙을 정하고, researcher·writer·reviewer 에이전트의 필수 참조로 걸었으며 `/techdoc-export-notion`·`/techdoc-autopilot`(`--push-notion`은 사용자가 준 때만)에 명시했다.

### Added (v1.12-b5 — 판본 제외 규칙 채널)

- **`--exclude-config FILE`·`WebbookExporter.export(exclude_config=)`** — 판본(`--variant general`) 제외 규칙을 데이터로 받는 `techdoc-exclude/1`(새 `techdoc_core/render/variant.py`: `load_exclude_config`·`apply_variant`). 자식들이 쓰던 `general_exclude.json` 꼴(`cards`·`sections`·`appendix_letters_excluded`)을 그대로 받고, 문장 스크럽은 `text_patches`(`find`·`replace`·`regex`·`scope`), 표지 판본 배지는 `badge`(`label`·`color_token`)로 선언한다. 뺀 카드·절·패치 건수는 항상 출력·통계(`stats["variant"]`)에 보고하고, `general`인데 제외된 것이 없거나(제외 규칙도 `formal_section`도 없음) 규칙이 가리키는 카드·절·문구가 없으면 경고한다. 입력 카드는 바꾸지 않으며 `--webbook --cards-dir` 밖(`--tree`·`--ir`·단일파일·`--from-md`)에서 쓰면 조용히 무시하지 않고 오류로 멈춘다. 문장 패치는 본문 글(제목·절 본문·캡션)에만 걸리고 식별자·인용·그림 `path`·도표 `mermaid`는 건드리지 않으며, 파일 형식(문자열 목록·객체 꼴)·정규식·치환 역참조는 읽을 때 검사한다. 별첨 글자는 카드 id 앞 영문(`H-1`·`H1`)으로 판정. 판본과 독자 수준 판본(`--edition`)은 다른 축으로 유지 (findings F62)
- **장 층 라벨** — routing config `chapters: {장 id: 라벨}`(`routing_config.chapter_label`). 웹북 사이드바·목차가 장 머리글 행으로, `--tree`가 시리즈 라벨 폴백으로, IR이 `front_matter.chapter_labels`로 읽는다(설정이 없으면 `book.json` 불변).

### Fixed (v1.12-b4 — 카드 도표 렌더·절 제목 원문·md 왕복 순서와 라벨)

- **`--tree`·웹북·IR이 카드 `diagrams`·`figures`(F22)를 싣는다** — `render_card_md`가 도표는 ```` ```mermaid ```` + `*캡션*` 줄, 그림은 `![캡션](path)` + `*캡션*` 줄로 내고, 캡션 번호(「그림 1-1」)가 처음 나오는 문단 바로 뒤에(「그림 1-10」은 「그림 1-1」 언급이 아님), 언급이 없으면 카드 끝(참고문헌 줄 앞)에 둔다. `id`에만 번호가 있으면 캡션 앞에 붙인다(V89와 같은 규칙). 정형 블록(F32)도 `render_group_md`가 본문 뒤에 실어 `--tree` md·웹북 카드 경로·IR 카드 경로가 같은 md를 낸다 — IR의 별도 덧붙임(`_card_visuals_md`)은 없앴고 카드 경로·md 경로 IR이 시각 필드·정형 블록까지 일치한다.
- **절 제목은 카드 원문** — `section_key_to_heading(key, fallback, *, card_title=None)`: 카드 절 `title`이 있으면 그것, 없을 때만 고정 헤딩(「정의·범위」…). 분할 카드 병합은 절 제목을 그대로 두고, 제목 없는 절만 원래 번호(`secN` → N)로 — L 분할을 이어 번호 매기지 않는다. 절 제목·도표·정형 블록이 없는 카드의 `--tree` 출력은 바이트 그대로(스냅숏 대조).
- **md 왕복 웹북(`--webbook --from-md`) 순서·라벨** — `export_md_dir`가 IR과 같은 규칙으로 정렬한다: 부는 routing config 순서 → 그 밖은 자연 정렬(`Part-I` < `Part-II` < `Part-III`), 부 안의 장은 장 id 자연 정렬(`1.2` < `1.10`, 로마 숫자 값은 rule `numbering: "roman"`일 때만). 부 라벨은 config `label`, 없으면 폴더 이름. F83 중간 단계(이 판 c1에서 닫힘) — ①②③⑤; 남은 것 ④ `--from-md` 참고문헌 쪽·인용 링크(c1)
- **시각 항목 내용 보존(b4 리뷰 1차)** — 그림 `path`·도표 `mermaid`가 비어도 캡션은 남기고 「(그림 원본 없음 …)」·「(도표 원본 없음 …)」 표식을 붙인다(조용히 사라지지 않음). mermaid 본문에 ```가 있으면 본문 최장 백틱 + 1(최소 3) 펜스로 감싸고, IR·웹북 md2html·문단 나눔도 「여는 백틱 수 이상으로만 닫힘」 규칙(새 `techdoc_core/text/fence.py`)을 쓴다. `*캡션*` 줄의 `\`·`*`·`_`는 이스케이프(IR manifest 캡션은 원문으로 되돌림).
- **층 정리** — 정렬·장 헤딩 헬퍼(`natural_key`·`roman_part`·`ordered_part_keys`·`sort_ids`·`chapter_heading`)를 새 하위 모듈 `techdoc_core/ordering.py`로 내려 IR·웹북이 함께 쓴다(웹북이 IR 비공개 함수를 지연 import하던 것 제거, `render.ir.natural_key`는 그대로 import 가능). `CAPTION_KINDS`는 `techdoc_core/constants.py`로 옮기고 `qc.numbering`이 다시 내보낸다(렌더러가 qc를 import하지 않음).

### Fixed (v1.12-b1 — 길이 규범은 산문에만)

- `paragraph.enforce_length`·`format_paragraphs`의 길이 ceiling·키워드 break는 산문에만 적용 — 표·코드 펜스(```·~~~·4백틱, 안쪽 다른 펜스·빈 줄 포함)·들여쓴 코드·인용·목록(빈 줄 낀 이어쓰기 포함)·`$$` 수식(빈 줄 포함)·블록 HTML(주석·`pre` 포함)은 빈 줄이 끼어도 들여쓰기까지 바이트 그대로 보존(`_split_blocks`·`_is_protected_block`). 인라인 HTML로 시작하는 산문은 그대로 산문. 800자 초과 표가 물음표·마침표에서 쪼개지던 결함 수정. F65 부분 대응 — 길이 규범 산문 전용 보호; 남은 것: 메타 단락 strip 규범이 플러그인에 없음(프롬프트 쪽 Plan H 담당)·자식 렌더러 복제본 15편 전파(T8 운영)

### Added (v1.12-b3 — 웹북 렌더 결함 스캔 V91)

- **V91 웹북 렌더 결함 게이트**(본체·막음, 게이트 90 → 91종) — 카드가 옳아도 렌더가 틀린 것을 산출물에서 잡는다. 웹북 HTML의 `<main>`(표지·목차 포함)을 `techdoc_core/qc/adapters_output.py`(`build_output_model`)로 읽어 `raw_fence`·`raw_pipe`·`raw_pre`·`chart_err`·`raw_callout`·`raw_tag`·`math_unpaired`·`dead_ref` 8종을 (쪽 url, 종류, 줄 앞 40자) 고유 지적으로 낸다(`techdoc_core/qc/gates/render_scan.py`). 위양성 둘 — 짝 맞는 `$$…$$`·`<pre class="mermaid">`의 `&lt;br/&gt;` — 과 코드·수식 안의 태그 글은 제외. 웹북 폴더(`paths.webbook`, 기본 `output/webbook`)가 없으면 「대상 없음」. `render --webbook`은 생성 직후 같은 스캔 요약을 출력(종료 코드 불변). 웹북 폴더 탐색은 `paths.webbook` → `output/webbook` → `output/`(표지 index.html) 순이라 `render --webbook` 기본 출력과 같다. 위양성 제외(짝 맞는 `$$…$$`·통화 `$$`·mermaid `<br/>`·`<pre><code>` 표 예시·부등식 산문)는 시리즈 웹북 13편 1,297쪽 실측으로 확인(위양성 0, 진짜 결함은 펜스 3건). F74 ①은 b2에서 닫혀 ①②③ 모두 충족. (findings F74)

### Fixed (v1.12-b2 — md2html 결함 셋·통화 판별 하나로)

- **웹북 md2html에서 `attr_list`를 끄고 `admonition`을 켰다** — 표 셀 끝 `{…}`가 HTML 속성으로 소비돼 셀 내용이 사라지던 결함 수정. 필요한 문서만 설정 `render.markdown.attr_list: true`(`techdoc.project.yaml` → `ProjectConfig.render_markdown_attr_list` → `render --webbook --project` → `WebbookExporter(attr_list=)` → `md_to_html(attr_list=)`)로 켠다. (findings F68)
- **표 셀 code span의 `\|`를 `|`로** — 인라인 `<code>`만 대상, 펜스 `<pre><code>`·본문 텍스트는 그대로(`_unescape_pipe_in_code_spans`). 렌더러 플러그인 소유는 v1.9.0 승격과 이번 수정으로 충족. (findings F66)
- **통화 `$` 판별 하나** — `techdoc_core/text/currency.py`의 `is_currency`가 통화 꼴을 닫힌 목록(`1,220`·`670M`·`25 USD`·`210달러`)으로 정의한다. 단위 없는 금액(`$420 이다 …`·`$2889.39 … `)은 조각이 공백으로 끝나고(닫는 `$` 앞에는 공백이 올 수 없음) 숫자 뒤가 수식 연산자·LaTeX 명령이 아닐 때만 통화이므로 `$0.05 < p$`·`$0.95 \le q$`는 수식으로 남는다. 웹북 수식 보호(`protect_math`)와 qc V48 수식 한글(`math_hangul`)이 같은 함수를 쓴다. `$2889.39 … $810.88` 사이를 수식으로 묶던 결함(굵게·인용 변환 누락) 수정. qc는 시리즈 설정 `extra.math.currency_rule: legacy`로 v1.11 판정(수식 표식 없으면 통화)으로 되돌릴 수 있다. F74 중간 단계(이 판 b3에서 닫힘) — ① 통화 판별 방향; 남은 것 ②③ 빌드 후 HTML 결함 스캔. F83 중간 단계(이 판 c1에서 닫힘) — ⑤ 달러 금액 수식 보호; 남은 것 ①~④

### Added (v1.12 — 웹북 책 표지)

- **웹북 첫 페이지는 책 표지만** — `index.html`에 본문·목차·통계·사이드바를 두지 않고 화면 전체를 쓰는 표지(제목·부제·한 줄 문구·지은이·기관·판본·날짜·로고)만 둔다. 목차·분량 통계는 새 `contents.html`로 옮기고, 사이드바 맨 위와 첫 페이지의 「이전」이 목차로 이어진다. 표지에서 →·Enter 키로 목차.
- **책 내용에 맞춘 표지 디자인** `techdoc_core/renderers/webbook_cover.py` — 생성 선화 모티프 8종(`blueprint` 설계·`contour` 지형·`network` 데이터·`wave` 에너지·`orbit` 우주·`lattice` 소재·`circuit` 전자·`strata` 정책·시장)과 배치 4종(`classic`·`centered`·`split`·`band`). 선화는 seed로 결정론적이고 색은 CSS 변수로만 칠해 팔레트만 바꿔 쓸 수 있다. 글자·바탕 대비는 4.5:1 이상으로 맞춘다. 모바일 배치 포함.
- `/techdoc-render --webbook --cover FILE` — 표지 설계(JSON·YAML). 렌더 전에 Claude가 새 프롬프트 `prompts/webbook_cover.md`로 제목·목차·요지를 읽고 모티프·배치·팔레트·머리말·문구를 정해 `cover.json`을 쓴다(문구는 본문 근거, 없는 지은이·날짜는 만들지 않음). 설계가 없으면 제목·목차 낱말로 모티프·팔레트를 고른다. `palette: "theme"`이면 웹북 테마 색을 따르고, `image`를 주면 생성 선화 대신 그 그림을 쓴다.

### Added (v1.12-a4 — 중간 표현 IR)

- **중간 표현 IR** 새 패키지 `techdoc_core/render/`(`ir.py`) — 카드(`build_ir_from_cards`, `markdown_tree`의 버킷·부모 병합을 재사용, 장 md 생성은 새 `render_group_md`로 `--tree`와 공유)와 편집된 md(`build_ir_from_md`, `--tree` 꼴) 두 경로가 같은 `<출력>/render/ir/`을 낸다: `book.json`(`techdoc-ir/1` — Part·장·절 트리, 쓰인 REF 목록(범위 `REF-205~208` 펼침), 앞붙이, 그림 목록, `source_hash`)·`md/<NN>_<장 id>.md`(원고 표기 `[REF-xxx]` 그대로)·`figs/manifest.json`(mermaid·chart 펜스·이미지, 카드 `figures`·`diagrams`도 실음). 정형 블록(F32)은 웹북과 같은 자리(본문 뒤)에 싣는다. 순서는 routing config Part 순서 → 자연 정렬(`2 < 10`), 로마 숫자 값 정렬은 설정(`numbering.section: roman`·routing rule `numbering: "roman"`)으로만. md 경로에서 같은 Part에 장 id가 겹치면 두 파일 경로를 밝혀 오류로 멈춘다(내용을 버리지 않음). 두 경로 모두 `project`로 제목·앞붙이·번호 꼴을 같게 채운다. 결정론적(정렬된 키·`\n`·UTF-8·시각 없음, 다시 지으면 폴더를 새로). `load_ir`로 다시 읽는다. `/techdoc-render --ir`(`--cards-dir` 또는 `--from-md`) 단독 생성. 기존 `--tree` 출력은 바이트 그대로(스냅숏 대조 시험). (D5.1·G13 설계 항목)

### Changed (v1.12-a3 — 렌더러 디자인 값을 토큰에서만)

- **렌더러는 디자인 값을 토큰에서만 읽는다** — 웹북(`webbook.py`의 `_THEMES` 삭제 → 테마 토큰 `color.theme.*`, 구조 CSS의 치수·선·그림자 → `var(--tok-*)`, 사이드바 296px·본문 860px·중단점 900px → `web.layout.*`)·표지(`webbook_cover.py`의 `MOTIF_STYLE` 팔레트·`COVER_CSS` 값 → `cover.*`, 새 `bundles/core/tokens_cover.yaml`)·옛 단일파일 HTML·DOCX·PDF(색·글자 크기·여백 → 새 `bundles/core/tokens_legacy.yaml`). 층 = 본체 → 테마 → 문서 종류·분야·시리즈·프로젝트가 덮어씀 — 새 `/techdoc-render --project <root>`로 설정 층 토큰·`design.theme`을 웹북과 단일파일 HTML 인라인·PDF·DOCX에 넘긴다(`WebbookExporter.export(..., tokens=)`·`HTMLRenderer(tokens=)`, 모르는 설정 테마는 CLI 오류, `--tree`·md만이면 경고). 테마 4종 CSS 변수 값·표지 HTML 해시는 이전과 같다(스냅숏 대조 시험). 신규 lint `scripts/check_design_literals.py`(기본 대상 `techdoc_core/renderers/` 전체 리터럴 0, `design-literal-ok: <이유>` 허용) — `build_release` 발행 앞단 점검이 hit가 있으면 발행을 막는다. F92 중간 단계(이 판 d4에서 닫힘) — 웹북·표지·렌더러 5파일 토큰화·리터럴 lint 완료; 남은 것: 기본 단일파일 HTML·DOCX·PDF 경로의 design_templates 값 중복과 설정 층 전달 → v1.12-d d4(IR 경로 전환)에서 닫음

### Changed (v1.12-a1 — 출력·디자인 규칙 층 재점검)

- `scripts.bundle_split --design-report [--design-map FILE]` — 출력(Q8)·디자인(Q9) 규칙을 가독성·정체성·책 조판·기능으로 가르고 제안 층을 `design_rules_report.json`에 낸다. 공개 본체의 Q8·Q9 규칙은 가독성·기능뿐이며, 책 조판 관례(`Q8-061` 절 끝 묶음)는 문서 종류 `methodology`로, 덱 전용 대비 토큰 이름(`text_deck`)은 `text_body`로 바꿨다. 공개 Q8·Q9 규칙은 하나하나 사람 판정(`design_class`)과 근거 한 줄(`basis`)을 갖는다(`--public-out`은 `--design-map` 필수).

## [1.11.0] — 2026-11-24

품질 게이트 엔진 `/techdoc-qc`(v1.11-a) · 본체 게이트 이식(v1.11-b) · 기존 품질 도구 흡수·문서 종류 묶음·범용 기본값·발행 점검(v1.11-c)을 한 판으로 낸다.

### Added (v1.11-c — 흡수·묶음·발행 점검)

- qc가 **standard 모드 산출물**을 읽는다 — self-model 카드가 없으면 `document_draft.json` → `document_final.json` → `sections/section_*.json`에서 카드와 절 개요·종합분석을 읽는다. 카드의 선언용 `ref_ids`는 인용으로 세지 않는다.
- **기존 품질 도구 흡수**: `check_quality`·`format_gate`·`verify_cards`의 측정 코드를 `techdoc_core/qc/legacy/`(`doc_metrics`·`format_metrics`·`card_checks`·`abbr`)로 옮기고 qc 게이트 31종을 더함(59 → 90) — PLG-CQ 14·PLG-FG 10·VC-A~E 5 + V89·V90. 도구의 FAIL은 막음, WARNING은 경고. 세 CLI는 같은 함수를 부르는 래퍼로 공개 이름·결과 계약·종료 코드가 그대로다(옮기기 전 지문으로 고정한 동치 시험). 임계 덮어쓰기는 `extra.check_quality.size_thresholds`·`extra.verify_cards.thresholds`.
- 캡션 번호 꼴(F82 나머지) — `check_quality` 캡션 점검이 `numbering.caption_num_re`로 로마 숫자·문자 가운데 번호를 읽고(아라비아는 원본과 같음, CLI는 프로젝트 설정의 `numbering.section`), **V89** 카드 `diagrams`·`figures`에 번호가 `id`에만 있고 캡션에 없으면 경고, 작성 지시문에 「번호는 caption 앞에」. (findings F82)
- 신규 게이트 **V90 코드 네임스페이스** — 같은 코드 토큰(`extra.code_namespace.pattern`, 기본 `[A-Z]-?\d+` 꼴)을 서로 다른 절에서 다른 뜻으로 정의하면 경고(표 첫 칸 정의·줄머리 정의, `REF-`는 제외). (findings F75)
- **문서 종류 묶음** `bundles/kinds/<kind>/kind.yaml` — 문서 종류가 `gates.level`·`gates.off`·`extra`·`expects` 기본값과 분량 프로필(하한은 경고)을 실어 나른다. 겹침은 본체 → 문서 종류 → 프로젝트(표는 재귀 병합, 값·목록은 교체). 첫 묶음 `tech_report`(카드 분량 하한 800자·V88 카드 블록 표제 허용 `extra.repeat.block_heads`)·`methodology`. 비공개 종류는 설정 `kind_dir`, 묶음이 없는 종류는 본체 기본 + 경고 한 줄.
- **공개 본체 규칙 묶음** `bundles/core/rules.yaml`(298건) — 분야 낱말·시리즈·책·발표자료 관례는 아래 층으로 내리고, 「시리즈·편」이 주어일 뿐인 범용 규칙은 문서·프로젝트 문구로. `gates.yaml`의 `rules:`는 공개 본체 규칙만, 아래 층 규칙은 새 필드 `lower_rules`. 로더 `load_rule_specs`. `bundle_split`이 수치·관례가 든 본체 규칙을 보고하고 공개판 판정 매핑(`--public-map`·`--public-out`·`--core-gates`·`--fill-hashes`)을 적용한다.
- **발행 앞단 점검** — `build_release`가 빌드 전에 판 번호 네 곳(`plugin.json`·`marketplace.json`·`__version__`·`pyproject.toml`)과 CHANGELOG 최신 판 일치, `[Unreleased]`가 비었는지, 발행 판 절의 마커 위생(닫힘과 부분 대응이 겹침·다른 판에서도 닫힘), 공개 경계 새 검출 0을 보고 실패하면 멈춘다. `--commit <판 커밋>`은 그 커밋의 git worktree에서 빌드하고 subtree split·Release `--target` 안내를 낸다. 비상용 `--skip-preflight`.
- `update_plugin`이 `installed_plugins.json`의 `installPath` 폴더를 갱신하고 그 항목의 `version`·`lastUpdated`를 백업 뒤 고친다. 설치 판은 installPath 기준으로 보고. 비대화식 `--yes`, `--installed-json`. (findings F108)
- 산문 게이트 낱말 층 사전 `dicts/qs_jargon.json`(V21 분야 전문어)·`dicts/meta_self_reference.json`(V24·V56 자칭 서술).

### Changed (v1.11-c — 범용 기본값)

- 분량 상한은 **보존형**으로 — 지시문의 「블록 압축」을 지우고 상한은 안내값, 넘으면 별첨으로 옮긴다. 미달은 자료가 있으면 보강 재작성 1회, 없으면 경고로 둔다(근거 없는 늘려 쓰기 금지). qc 분량 게이트는 묶음 없는 종류에서 범용 바닥 800자로 경고만 한다(CLI 기본표는 그대로).
- 웹북 기본 테마를 중립 **`light`**로, `classic`은 **`green`**으로 이름을 바꿈(`classic`은 별칭으로 계속 받음). 표지 기관 표기 기본값 삭제(`--institutions`로 설정).
- V68 본체 수준을 경고로(문서 종류·시리즈 설정이 막음으로 올림), 단체 지은이 허용 목록 `extra.citation.group_authors_ok`.
- 공개 경계: 예시·fixture의 기존 검출 22건을 중립 낱말로 바꿔 baseline 0건.
- `extra.*` 형식 검사(목록·정수), `exemptable: false` 게이트에 적은 면제 경고, 면제 키 `"cid"` 의미 문서화. V87 `file_patterns`는 글롭(`re:` 접두로 정규식).
- 로마 숫자를 `[IVXLC]`로 통일, roman 문서의 V30이 `X.509`·`V.92` 같은 표준 번호를 절 참조로 보지 않음. 산문 게이트도 캡션 번호 꼴을 정규화.

### Fixed (v1.11-c)

- KeyRef `title`·`excerpt` 검증 상한 제거 — 긴 발췌·제목이 든 KeyRef가 참고문헌에서 통째로 빠지던 것. 2,000자를 넘는 발췌는 본문으로 옮기라고 `[NORM]` 보고만 하고 자르지 않는다. F106 부분 대응 — 긴 발췌를 frontmatter에서 본문으로 자동 옮기는 일은 v1.12.
- `/techdoc-enrich`가 `check_quality`를 위치 인자로 불러 실패하던 것 — `-i` 꼴로. (findings F107)
- 실제 문서 측정에서 찾은 게이트 원리 결함(측정 문서 수치에는 맞추지 않음): V87은 독자 글(draft·렌더 트리)이 있으면 그것만 보고 카드 칸은 독자 글이 없을 때만 `extra.leak.card_fields`로 읽는다 (findings F109) · V68은 `authors`가 비어도 `extra.citation.group_author_fields`(기본 `institution`)를 단체 지은이로 인정 (findings F110) · V6·V14·V30·V68·V87이 지적마다 대상을 글에 담아 (위치, 글)이 고유하고, 엔진은 남은 중복을 `duplicates`·`[중복]` 줄로 따로 알림 (F111 부분 대응 — V6·V14·V30·V68·V87 고유 지적·엔진 [중복] 알림; 모든 게이트 고유 건수는 v1.12) · V57은 부모 없는 분할 카드를 부모 절로 묶어 마지막 분할에서 결론을 보고, 마지막 절 표제가 결론·종합·맺음·마무리로 시작하면 결론으로 봄 (findings F112) · V88은 서로 다른 머리 3개(`frame_heads`)가 같은 차례로 4개(`frame_chapters`) 이상 장에 나오는 틀을 잡음 (F113 부분 대응 — 장을 가로지르는 틀만; 장 안 틀 되풀이는 v1.12) · V2 부분표 (가)·(나)·(계속)은 한 표, V14 하이픈·밑줄로 끝나는 토큰 버림, V47 인라인 코드 안 `*` 무시 (findings F116). 넓힌 본체 기본은 시리즈 층 설정이 원본 판정으로 되돌려 시리즈 회귀 건수는 그대로다.
- 최종 리뷰 반영 — 출처 비율 `PLG-CQ-academic_ratio`·`rd_ratio`는 본체 경고, `kinds/tech_report`에서만 막음(정책·사업 보고서는 정부·국제기구 출처가 중심) · `check_quality` 캡션 점검이 카드 `diagrams`·`figures` 캡션(번호 `id` 포함)을 정의로 봄(시각 필드가 없는 입력은 결과 그대로) · `update_plugin`이 손상 ZIP·`OSError` 등 어떤 예외에서도 롤백 · 알려진 문서 종류 = 플러그인 디자인 종류 5종 + `methodology`, `kind_dir`가 있으면 모르는 종류 경고 없음 · 공개 본체 규칙에서 문서 자체 제안 금지·제사·시리즈 인쇄 도구·옛 판 동결 4건을 아래 층으로(302 → 298건).
- F114 부분 대응 — V24·V56 자칭 서술 낱말·자기 선언 꼴을 넓혔으나, 넓힌 본체 사전이 시리즈 15편에서 참 자칭 서술 36곳을 새로 잡아 「시리즈 0 유지」는 시리즈 층 설정으로만 지킨다. 「보인다」는 오탐이 커서 넣지 않았다.
- F115 부분 대응 — V87에 계획 문서 인용(`extra.leak.plan_docs` — 「PRD §n」·「PRD REQ-n」·파일 이름)을 설정으로 더했으나 본체 기본 꼴에는 넣지 않았다(플러그인이 계획 문서를 만들지 않음).
- F117 부분 대응 — V21 폐지 칸(`summary_retired_fields`)·요약 한계(`summary_limits`)를 설정으로 옮겨 작성기 칸과의 충돌은 풀었으나, 렌더되지 않는 칸을 막음 수준에서 빼는 일은 남았다.

### Added (v1.11-b — 게이트 59종)

- 게이트 53종을 시리즈 게이트에서 이식: 구조·상호참조 12(V2·V21·V26·V30·V31·V34·V39·V44·V57·V59·V72·V78) · 문장 18(V23~V29·V35·V36·V41·V41W·V43·V50·V53·V54·V56·V69·V76·V81) · 캡션·도표 12(V6·V12·V15·V17·V18·V40·V62·V63·V66·V73·V75·V80) · 용어·표기·기타 11(V22·V37·V42·V46~V49·V51·V64·V7·V14). 판정 로직은 원본 그대로, 시리즈 고유 값(다른 문서 이름·분야 전문어·작성 관례 문구)은 플러그인 기본값이 아니라 설정(`extra.*`)으로. 시리즈 원본과 같은 입력에 나란히 돌려 게이트별 건수가 같음을 확인. 폐지 게이트 V16·V19는 옮기지 않음. (findings F85)
- 신규 게이트 **V87 집필 흔적** — 카드 호출 번호·플러그인 작업 파일 이름·「다음 분할」·「이 카드」가 독자 글에 새는 것 (findings F87)
- 신규 게이트 **V88 같은 틀 되풀이** — 한 장 안에서 같은 표제 머리가 3회를 넘으면 경고, 허용 목록 `extra.repeat.allow_heads` (findings F88)
- 번호 꼴 모듈 — 절 참조·표제·캡션·별첨 번호를 `numbering.section`(arabic·roman·letter_middle)에 따라. 로마 숫자 부 문서의 캡션(`표 II.8-1`)·절 참조·카드 ID를 알아봄. 로마 숫자 캡션·별첨 캡션·카드 도표 캡션 인식(F82 첫 단계, 나머지는 위 v1.11-c)
- 산문 공용 헬퍼·사전 묶음(`bundles/core/dicts/` 띄어쓰기 목록·한계값), 수식 안 한글 검사 모듈

### Changed (v1.11-b)

- 면제 설정을 `{"<카드>|<섹션>": {gates: [...], why: "사유"}}` 꼴로 — **사유 필수**, 면제로 뺀 건수는 결과 `exempted`에. 원래 면제가 적용되지 않던 게이트는 명세 `exemptable: false`.
- 가독성·문체 게이트의 범용 기본 수준은 「경고」 — 처음 쓰는 문서가 수백 건 막음으로 멈추지 않게. 시리즈·문서 종류 설정(`gates.level`)이 막음으로 올린다.
- 카드 말미 인용 목록 문구는 내장 규칙이 아니라 설정(`extra.citation.card_ref_list_pattern`).
- 게이트 명세에 적용 문서 종류 `kinds`(비면 전부) — V21 핵심요약·V57 절 끝 결론은 `methodology`에만, 다른 종류는 skip(「문서 종류 밖」). V24·V31·V39·V44(메타 서술·표제 문체) 기본 수준을 경고로.
- 게이트 사전(`dicts/`)이 층(문서 종류·분야·시리즈·프로젝트)을 실제로 따름 — 모델이 층 목록을 들고 게이트가 그 순서로 읽는다(층마다 캐시).
- V88은 tech_report에서 플러그인 렌더러의 카드 블록 표제(`DEFAULT_SECTION_TITLES`)를 기본 허용. V2는 카드 `diagrams[].caption`·`figures[].caption`도 도표 정의로 본다. 섹션 본문·표제가 글이 아닌 카드 하나가 게이트를 문서 전체에서 끄지 않게 글로 바꿔 읽는다.


### Added (v1.11-a — 품질 게이트 엔진 `/techdoc-qc`)

- 신규 명령 `/techdoc-qc` + `scripts/qc.py` — 프로젝트 경로만 받아 게이트를 돌리고, 결과마다 규칙 번호·층·핵심 규칙·대상 수·판정·집행 수준을 단 `qc_report.json`과 표를 낸다. 종료 코드 0·1(막음 실패)·2(입력 없음)·3(자기검사 실패). (findings F85)
- 신규 `techdoc_core/qc/` — 설정 `techdoc.project.yaml`(층·번호 꼴·경로·끄기/면제/수준·extra), 문서 모델과 어댑터(카드·렌더 트리·draft·참고문헌), 게이트 등록(`@gate` + 자기검사 표본), 엔진.
- **판정 4값과 집행 수준 5종을 나눔**: pass·fail·no-target·skip × 막음·경고·기록만·시범·구조. 검사 대상이 0이면 통과가 아니라 「대상 없음」이고, 문서 종류상 있어야 할 대상이 0이면 실패다. 입력이 아예 없으면 게이트를 돌리지 않고 종료 코드 2. 시범 수준은 합계와 종료 코드 밖. 게이트 명세에 `level`·`promotion`, `bundle_split`이 「집행 없음」 규칙 목록을 낸다. (findings F86)
- F104 부분 대응 — 판정과 집행 수준 분리·게이트별 수준과 승격 칸·집행 없음 목록은 들어왔으나, 사람 검토 규칙을 관점별로 reviewer 호출에 넣는 일과 도구 규칙을 교정기(F105)에 잇는 일은 다음 판 몫이다.
- 신규 `techdoc_core/bundles/`·`bundles/core/gates.yaml` — 규칙·게이트 명세 스키마와 층 겹침 로더(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트, `override` 없이는 덮어쓰기 금지).
- 첫 게이트 묶음(인용·서지) **V8·V13·V45·V68**을 시리즈 게이트에서 이식. 시리즈 고유 값은 설정(`extra.citation`)으로 뺐고, V68은 영문 단체 지은이 「… Team」 자리표시를 잡도록 보완.
- 신규 `scripts/bundle_split.py` — 규칙 대장을 층별 묶음으로 나누고 규칙↔게이트 연결(규칙 쪽 `enforce.gate`가 정본)을 점검. 신규 `scripts/check_public_boundary.py` — public 미러에 비공개 낱말이 새지 않게 검사(낱말 목록이 없으면 종료 코드 2).
- `build_release`가 `bundles/`를 배포 ZIP에 넣음.

### Note

- 회귀는 원본 게이트와 **같은 입력에 나란히 돌려 게이트별 건수를 비교**하는 차분 방식이다(레포 밖 실데이터, private). 시리즈 15편에서 V8·V13·V45는 원본·qc 모두 0건이고 V68은 qc − 원본이 정확히 「… Team」 보완분이다. 0 == 0의 공허한 통과를 막으려고 편 하나에 게이트마다 결함을 심은 변이 사본에서도 원본과 qc가 같은 건수를 내는지 본다. 외부 기준선 문서에서는 V8·V13 건수가 원본 진단과 같다.
- 게이트 하나가 실행 중 오류를 내면 그 게이트만 건너뛰고(종료 코드 3) 나머지는 끝까지 돈다. UTF-8이 아닌 md는 건너뛰고 보고한다.
- 입력 범위: self-model 카드·렌더 트리·standard 모드 산출물(v1.11-c).
- 폐지 게이트 V16·V19는 옮기지 않았다(원본에서 집계하지 않는 죽은 코드). 분야·시리즈 층 게이트는 본체 묶음 밖이다.
- v1.11-c 회귀: 플러그인 테스트 969건, 시리즈 차분 회귀 46건(이식 게이트 건수 원본과 같음, V88 틀 검출만 참 검출로 기록 갱신), 공개 경계 새 검출 0.

## [1.10.2] — 2026-11-24

### Added (도구 승격 — 묶음 0)

- 신규 `scripts/verify_cards.py` — 자식 프로젝트마다 따로 쓰던 카드 점검 도구를 플러그인으로 승격. 카드 분량·종결부·인용 수 일괄 점검, `verify_thresholds.json` 임계 재정의 유지. 인식 못 한 ID는 조용히 기본값을 쓰지 않고 경고. 요약 상자(`quick_summary`)는 본문에서 빼고, 종결부는 읽는 순서상 끝(결론 → 마지막 절 → 블록)에서 강조 표지를 벗겨 본다. (findings F101, F64, F69)
- 신규 `techdoc_core/card_id.py` — 카드 ID를 구분자로 나눈 뒤 마디 역할(앞붙이·본문·별첨·분할 표지)을 추론. 별첨 접두 A~Z(하이픈 유무)·`2.A.7`·`C3.XL2`를 인식하고 `verify_cards`·`check_quality`가 공유. (findings F58, F70, F73, F79, F81)
- 신규 `scripts/dedupe_keyref.py` — KeyRef 중복 **후보만** 보고(URL이 같아도 다른 문헌일 수 있어 자동 병합 안 함), 확정한 쌍은 필드 단위 병합(`key_numbers`·`related_sections` 합집합, 제목·서지는 정본 유지), 별칭은 `KeyRef_dup/`·`ref_alias_map.json`, 정본별 이월 보고, 범위 꼴 인용(`REF-205~208`)에 걸린 별칭은 바꾸지 않고 수동 목록, `--check`로 고아 수치 검사. (findings F63, F72)
- 신규 `techdoc_core/keyref_normalize.py` — KeyRef frontmatter 이탈값을 버리지 않고 정규화: `key_numbers` dict·None, `reliability`·`category` 별칭, 모르는 값은 `미확인`·`기타`로 강등, 숫자 문자열 연도. 바꾼 사실은 `[NORM]`으로 보고. 연도 미상(`n.d.`)은 지어내지 않는다. (findings F61, F78)

### Fixed

- `merge_research` — 병렬 researcher의 라운드 산출 꼴 갈림(`refs`·`refs_found`·`ref_ids_used`·`ref_ids`·중첩 `rounds`, 정수 `refs_found`)을 정규화. 빈 라운드·꼴 불명·KeyRef 대조 누락(`--keyref`)은 경고로 모으고 종료 코드 3. 무음 undercount·`TypeError` 크래시 해소. researcher 라운드 JSON 계약 명시. (findings F60) — 같은 계열의 F54·F57·F77은 이번에 부분 대응(크래시·무음 손실 해소)이고 열린 채 둔다: researcher 출력의 pydantic 강제와 병합 입력을 KeyRef로 바꾸는 일은 다음 판 몫.
- `build_reflist` — KeyRef를 정규화한 뒤 검증하고, 그래도 빠진 KeyRef가 있으면 파일 목록과 함께 종료 코드 2(`--allow-skip`으로 0). 1990년 이전 문헌 회귀 시험 추가(v1.8.1 F33에서 해소된 하한). (findings F55, F78)
- `parse_toc` — TOC의 HTML 주석(`<!-- -->`, 여러 줄 포함)을 섹션으로 읽지 않음. (findings F56, F59)
- `generate_chart` — SVG 출력(`fmt`·spec `format`) 추가, 렌더 시각 메타데이터 제거·clip id 고정(`svg.hashsalt`)으로 같은 명세면 같은 바이트. (findings F67)
- 네 CLI(`merge_research`·`build_reflist`·`dedupe_keyref`·`verify_cards`)가 stdout·stderr를 모두 UTF-8로 — cp949 콘솔에서 경고가 깨지거나 `UnicodeEncodeError`가 나던 것(F53 계열) 해소.

### Changed

- 종료 코드: `merge_research` 경고 시 3, `build_reflist` KeyRef 누락 시 2. 조용히 근거가 줄어든 채 다음 단계로 넘어가지 않게 하려는 의도된 변경.
- `check_quality._parse_call_id`가 `techdoc_core.card_id`를 쓴다(반환 계약 P0/L<n>/S 유지).
- 버전 표기 정리: `pyproject.toml`·`marketplace.json`(1.7.0으로 남아 있던 것)을 1.10.2로.

### Note

- 실데이터 회귀(자식 프로젝트 15개의 카드 1,174장 · 프로젝트 3개의 KeyRef): `verify_cards` 판정 달라짐 8장(모두 WARN→PASS, 본문 밖 필드를 종결부로 보던 오탐), 나빠짐 0. `build_reflist` 같은 KeyRef 기준 185→191 · 141→162 · 427→440(빠짐 9·21·13 → 3·0·0, 남은 3건은 연도 미상).
- 병합 입력을 라운드 JSON 대신 KeyRef로 바꾸는 근본 개선은 다음 판 몫 — 지금은 KeyRef 대조 경고로 드러낸다.

## [1.10.1] — 2026-07-13

### Changed (웹북 디자인 대개편 — 테마 선택 + 표지 브랜딩)

- **웹북 레이아웃 재작성** (F52 후속 — F52는 v1.9.0에서 닫힘) `WebbookExporter` 프레젠테이션 레이어 풀 재작성(export 로직 무변경). **좌측 트리 사이드바**(Part 접기·현재 강조·모바일 토글) + **정식 표지**(로고·eyebrow·세리프 타이틀·통계 타일·"처음부터 읽기" CTA·넘버링 목차) + **전문 검색**(`search-index.js`+`webbook.js`) + 이전/다음 pager + sticky 상단바. 두 export(카드·md왕복) 공통 `_write_book` 통합.
- **`--theme` 디자인 테마 4종** (팔레트 :root만 교체, 구조 공유): **classic(기본 — 그린 리포트 재현, v1.11.0에서 green으로 이름 바꿈·기본은 light)**·premium(다크 에디토리얼)·light(정갈 라이트)·slate(뉴트럴 다크).
- **표지 브랜딩 config** `--logo`(로고 이미지)·`--subtitle`(영문 부제)·`--institutions`(기관 배지, 콤마구분) — 전 테마 공통, 하드코딩 없이 재사용.
- 신규 자산 `webbook.js`·`search-index.js`. 실측 스크린샷 검증(4테마 + 브랜딩). 테스트 +7.

## [1.10.0] — 2026-07-13

### Added (정형 카드·한글화·소급 서식 — v1.9.0 잔여 findings 완료)

- **F25** 신규 `/techdoc-enrich <card-id>` 명령 + `prompts/enrich_card.md` — 기존 카드의 내용(사실·수치·`[REF-xxx]`)을 보존하고 서식만 소급 개선(병렬 열거→리스트 F49·서술+개조 혼용 F24·데이터→표/mermaid F50). `/techdoc-rewrite`의 서식 전용 특수형, 무손실 철칙. (findings F25)
- **F32** 신규 `techdoc_core/formal_blocks.py` — 방법론·표준 카드의 `formal_blocks`(함수 명세·상태벡터 스키마·파라미터 표준표)를 구조화 JSON으로 담아 markdown 정형 박스 렌더 + CSV/JSON Schema 추출. `WebbookExporter`가 본문 뒤 정형 박스로 렌더. additive optional(하위호환). (findings F32)
- **F29** 신규 `techdoc_core/localize.py` — render 시 영문 sec제목·jargon을 프로젝트 토큰맵으로 한글화(긴 용어 우선·ascii 단어경계). `render --webbook --term-map <json>`. F12·F16 연장. (findings F29)
- 명령 19종·프롬프트 26종. 신규 테스트 15건.

## [1.9.1] — 2026-07-13

### Added (웹북 폴리시 — 판본·md 왕복)

- **F43·F36** `WebbookExporter`에 `variant`('full'|'general')·`version`·`edition` — `variant='general'`은 `formal_section=true` 카드를 자동 제외(F36 메타 필터), 표지에 버전·판본 배지(F43). `render --webbook --variant --doc-version --edition`. (findings F43, F36)
- **F51** `WebbookExporter.export_md_dir` + `render --webbook --from-md <md_dir>` — **md 왕복 편집**: `--tree` 산출 md를 편집 중간물로 삼아 최종 웹북을 재렌더. md=중간 편집물, 웹북=최종. 실측 검증(tree→md 편집→from-md 재렌더 반영). (findings F51)
- 신규 테스트 4건.

## [1.9.0] — 2026-07-13

### Added (웹북 렌더러 plugin 승격 — 워크스트림 A 키스톤)

- **F52** 신규 `techdoc_core/renderers/webbook.py`(`WebbookExporter`) + `webbook_md2html.py` — 자식마다 복붙되던 `build_webbook.py`를 plugin으로 승격. 카드 JSON 디렉토리 → file:// 정적 다중 페이지 HTML 웹북(index 표지+목차 + Part별 카드/병합 페이지 + `assets/webbook.css`). routing_config(F21)로 Part 버킷팅, split 카드 parent 병합(F13), 기존 렌더러 재사용(`markdown_tree` 그룹핑). `/techdoc-render --webbook --cards-dir <dir> [--routing-config --title]` (단일파일 render 무변경 opt-in). MathJax·mermaid 로더 포함. (findings F52)
- **F38** `webbook_md2html`이 `$$…$$`·`$…$` 수식을 markdown 변환 전 placeholder로 보호 후 복원 — 아래첨자 `_`가 emphasis로 잠식되던 문제 해소, MathJax 렌더. (findings F38)
- **F48** fenced ```mermaid → `<pre class="mermaid">`로 변환하며 내용 HTML 이스케이프 — `<br/>` 라벨 줄바꿈 보존. (findings F48)
- **F26** webbook_md2html의 `sane_lists`로 4칸 들여쓰기 2단 중첩 리스트를 중첩 `<ul>`로 렌더. (findings F26)
- 신규 테스트 16건(webbook_md2html 7·webbook_exporter 4·기타). 신규 의존성 없음(MathJax·mermaid는 CDN 로더).

## [1.8.2] — 2026-07-13

### Added (품질 게이트·서식 — v1.9.0 워크스트림 D·E 선출시)

- **F50** `format_gate.count_visual_elements` + `visual_density` 지표 — 본문의 표·mermaid·이미지 계수, 본문 ≥3000자에 4000자당 1개 미만이면 WARNING. writer `card_layout_conventions.md`에 시각화 밀도 규칙(섹션당 최소 1개 시각 요소·`figures`/`diagrams` 활용). (findings F50)
- **F24** `DocumentMetaSchema.style`에 `혼합형`(서술+개조 혼용) 추가 — 서술형/개조식 상호배제 해제. writer에 서식 혼용 규칙. (findings F24)

### Changed

- **F49** `format_gate`의 `inline_enumeration`을 `STRICT_FAIL_METRICS`에 편입 — `--strict`에서 산문 병렬 열거(첫째/둘째)를 FAIL로 승격(리스트 강제). (findings F49)

### Fixed

- **F53** `update_plugin.py` stdout/stderr UTF-8 가드(`_ensure_utf8_stdout`) — 한글·em-dash print가 cp949 등 비-UTF-8 콘솔에서 `UnicodeEncodeError`로 업데이트 중 크래시하던 것 방어. (findings F53)

## [1.8.1] — 2026-07-13

### Fixed (조사·검증 파이프라인 견고성 — v1.9.0 워크스트림 G 선출시)

- **F35** `KeyRefSchema.id` 패턴 `^REF-\d{3}$` → `^REF-\d{3,}$` — 4자리 REF(REF-1000+) 수용, 별첨 reference 누락 해소. (findings F35)
- **F33** `KeyRefSchema.year` 하한 `ge=1990` → `ge=1000` — 농학·표준 도메인 현역 고전 문헌 수용. (findings F33)
- **F46** `KeyRefSchema.category` enum에 '기타' 추가 — researcher 자연 산출값이 `build_reflist`에서 조용히 skip되던 문제 해소. (findings F46)
- **F34·F44** `merge_research.dedupe_refs`가 `refs_found`의 str 원소(스키마상 `list[str]`)에서 `AttributeError` 크래시하던 것 방어 + REF id 기준 dedup. dict(url) 기존 경로 회귀 없음. (findings F34, F44)
- **F45** `check_quality._parse_call_id` front-matter(`0.x`) → P0 하향 임계(5000, floor 2500) — 간결한 발간사·목적범위 카드의 위양성 FAIL 제거. (findings F45)
- **F47** `check_quality` `CALL_ID_PAT`에 별첨 letter 접두(`[A-Z]-`) 허용 — I·J 등 후행 별첨 접두 명시 인식. (findings F47)
- **F31** `parse_toc.assign_analysis_tag` 미매칭 폴백이 전 섹션을 동일 기본 태그로 강제하던 편향 제거(빈 리스트). (findings F31)
- 신규 테스트 15건. `SCHEMA_VERSION` 유지(제약 완화만 — 하위호환).

## [1.8.0] — 2026-07-06

### Added (서식 게이트 — check_quality format_gate)

- **F27** 신규 `scripts/format_gate.py` + `check_quality` self_model 경로 통합 — 자식 `verify_rewrite.py` 게이트 이식. 리스트 비율·인라인 계층번호 `(i)(ii)/(a-1)`·상위 평문 라벨 `(a)(b)(c)`·비-불릿 들여쓰기·평탄화 위험(4배수 아닌 들여쓰기)·중복 요약(종합하면/정리하면)·REF/수치/분량 회귀 측정. 전부 WARNING 기본·`--strict`로 구조 결함 FAIL 승격·optional `--baseline` 회귀 검사·self_model 전용·`markdown` optional(미설치 시 render_nesting만 생략). `check_quality`에 `_collect_body_text`(F1 변형 robust 본문 추출) 추가. `agents/techdoc-reviewer.md`에 형식 정량화는 check_quality 소관 명문화. (findings F27, F28, F30)

### Added (서식 게이트 확장 + 저작 규칙 — F37·F39·F40·F41·F42)

- **F37** `format_gate.render_nesting`에 `fenced_code` 확장 추가 — ```` ``` ```` 코드블록이 python-markdown에서 리터럴 `<p>`로 파싱돼 중첩 리스트(`<li><ul>`) 계수를 오염시키던 문제 제거(F27·F28 측정 정확도). plugin HTML renderer는 카드 본문을 raw 삽입하므로 self-model 로컬 `md2html.py`의 코드블록 버그는 없음 — 본 수정은 측정 게이트 정확도용. (findings F37)
- **F40** `format_gate.count_control_chars` — 본문 제어문자(BEL·BS·VT·FF·CR, `ord ∈ {7,8,11,12,13}`) 스캔. 탭·개행 제외. metric `control_chars`, `STRICT_FAIL_METRICS` 편입(`--strict` 시 FAIL — 수식/렌더 실제 파손). (findings F40)
- **F39** (린트) `format_gate.count_mermaid_label_risk` — ```` ```mermaid ```` 블록의 subgraph 제목·엣지 라벨 `|…|`·xychart 축에 인용 없는 특수문자(공백·`·`·괄호)·리터럴 `\n` 감지. metric `mermaid_label_risk`(WARNING). (프롬프트) `_shared/card_layout_conventions.md` "mermaid 라벨 인용" 규칙 — `subgraph id["…"]`·`-->|"…"|`·`x-axis ["2026목표",…]`·`<br/>`. `appendix_tech.md`·`appendix_project.md` 다이어그램부 포인터. (findings F39)
- **F41** (린트) `format_gate.count_inline_enumeration` — 첫째·둘째를 한 문단에 산문으로 나열(불릿 아님)한 문단 수. metric `inline_enumeration`(WARNING). (프롬프트) `card_layout_conventions.md` "구조 데이터 표현" 규칙 — 구조=표/리스트·코드블록=진짜 의사코드/함수/JSON만·병렬 열거=불릿. `tech_card.md` 포인터. writer agent 참조 목록에 `card_layout_conventions.md` 추가. (findings F41)
- **F42** `check_quality.check_captions` — 장 단위 캡션(`표·그림·식 N-M`)의 유일성·순번 결번·본문 참조 정합 점검. 정의(줄머리/볼드)와 참조 휴리스틱 구분. self_model은 전 카드 본문 집계(`phase_a.caption_issues`, warning 총계 반영), standard는 best-effort. (findings F42)
- 신규 테스트 30건(`test_format_gate.py` +control_chars·mermaid·enumeration·fenced_code, `test_check_quality.py` +caption 게이트).

### Note

- **F38**(수식 `$$…$$` 보호)·**F43**(variant 렌더 + 버전/판본 배지)는 plugin renderer가 self-model→HTML을 흡수(F15 확장)해야 의미가 있어 **open 유지** — 별도 세션. plugin HTML renderer는 python-markdown 미사용·클라이언트 MathJax라 F38 버그가 현재 없음.

### Compatibility

- non-breaking. optional 인자(`--baseline`·`--strict`·`--tolerance`) 기본값으로 기존 호출 100% 호환. standard 모드 무변경. 신규 metric은 기존 리포트에 키 추가만. SCHEMA_VERSION 0.2.0 유지. 신규 의존성 0개.

## [1.7.0] — 2026-06-04

### Added (Plan N — render 트리 디렉토리 생성)

- **F15** `/techdoc-render --tree` — config 기반 트리 디렉토리 출력. 신규 `techdoc_core/renderers/markdown_tree.py`(`MarkdownTreeExporter`): `routing_config.parse_card_id`로 카드를 Part/시리즈로 분류, split 카드(L1/L2/L3)는 `parent_id`로 부모당 1파일 병합, Part별·최상위 표지/TOC INDEX 생성. 자식 `render_md.py` `write_tree` 일반화 — openfieldtech 도메인 명칭(카테고리·시리즈 라벨)은 routing config 선택 필드로 분리(없으면 card_id 기반 generic 폴백). `paragraph.format_paragraphs`(F10)·`section_heading.section_key_to_heading`(F12) 재사용. `--cards-dir`·`--routing-config`·`--with-series-index` 인자. (findings F15)
- **F17** 단일 카드 시리즈 폴더의 INDEX.md 생략 — `len(entries) > 1`일 때만 시리즈 INDEX 생성(Part·최상위 INDEX는 항상). 중복 INDEX로 인한 1-클릭 추가 진입 제거. (findings F17)

### Compatibility

- non-breaking. `--tree`는 opt-in(단일파일 render 무변경). SCHEMA_VERSION 0.2.0 유지. 신규 모듈·명령 옵션만 추가.

## [1.6.0] — 2026-06-03

### Added (Plan L — autopilot deepdive chunk + 중반 재개)

- **F9-i** autopilot `deepdive`(별첨) chunk — `chunks.STAGE_ORDER`의 review와 render 사이에 삽입. `_prerequisites`에 `deepdive ← review`·`render ← deepdive` 추가. `runner.CHUNK_TO_COMMAND_HINT["deepdive"]` → `/techdoc-deepdive` 매핑. `state.init_state`가 `config.deep_dive_auto`/`deep_dive` 요청 시 `pending`, 아니면 `skipped`(흐름 무변경). autopilot CLI에 `--deep-dive-auto N`·`--deep-dive <ids>` 인자 추가. (findings F9)
- **F9-ii** `state.scan_completed_stages(output_dir)` + `init_state(resume_from_disk=True)` — 디스크 산출물(outline·reference_list·research_*·cards·reviews·document_final)을 스캔해 완료 stage를 `completed`로 자동 마킹(중반 재개). autopilot CLI에 `--resume-from-disk` 인자 추가. 결정론적·LLM 호출 0회. (findings F9)

### Added (Plan K — export-wiki 후처리)

- **F18** `/techdoc-export-wiki`에 후처리 단계 추가 — `scripts/wiki/postprocess.py`. "학술" 과잉 수식어 정리(학술 framework→프레임워크 등)·메타 표시 제거(`## 헤더 (확장)`)·긴 문단 분리(Plan I `paragraph.format_paragraphs` 재사용)·영문 slug 부분 한국어화(고유명사 보존)·문서 안내 섹션. `[REF-xxx]`·수치·고유명사 보존, 멱등, AI 마커 영역만 적용(사용자 메모 보존). `--enhance/--no-enhance`(기본 on). (findings F18)

### Added (Plan M — 테스트 재사용성)

- **F23** `@pytest.mark.project` 마커 등록(`pyproject.toml`) + 컨벤션 문서(`tests/README.md`) — 프로젝트 특화 검증을 분리해 자식 프로젝트가 `pytest -m "not project"`로 코어만 실행 가능. plugin 자체 테스트는 이미 fixtures 기반. (findings F23)

### Note

- F15(render 트리 생성)·F17(시리즈 INDEX 과잉)은 render 트리 후속에서 함께 처리 예정 — open 유지(닫힘 아님).

### Compatibility

- non-breaking. deepdive 미요청 시 `skipped`(render 흐름 유지). `resume_from_disk`·`--enhance` 기본값이 기존 동작 보존. 마커 등록은 테스트 무영향. SCHEMA_VERSION 0.2.0 유지.

## [1.5.0] — 2026-06-03

### Added (Plan I 코어 — render 일반화)

- **F10** MD 출력 단락 break — `techdoc_core/renderers/paragraph.py`(키워드 break + 800자 길이 ceiling, 자식 render_md 흡수, 멱등). `MarkdownExporter`가 섹션별 적용(표·인용 안전). 메타 단락 필터는 Plan H(prompt) 담당이라 미포함. (findings F10)
- **F12** 섹션 키 → 한글 헤딩 — `techdoc_core/renderers/section_heading.py`. Plan G `DEFAULT_SECTION_TITLES` 재사용, 구 서술형 키(`sec3_trends_*`)도 위치(sec3)로 정규화. (findings F12)
- **F21** Part 라우팅 config 외부화 — `techdoc_core/routing_config.py`. openfieldtech 하드코딩을 데이터 기반 config + schema-agnostic `parse_card_id(card_id, config)`로 재설계(프로젝트별 config 교체). `load_routing_config`가 규칙 필수 키 검증. (findings F21)

### Note

- F15 (render 트리 디렉토리 생성)는 본 release에서 **분리**(deferred) — 후속에서 `routing_config` 위에 `write_tree` 흡수 예정. open 유지(미closed). (※ 닫힘 아님 — sync 마커 미부착)

### Compatibility

- non-breaking. SCHEMA_VERSION 0.2.0 유지. F10은 MD 출력에만 적용(HTML/PDF/DOCX 무영향)·멱등. F12·F21은 신규 유틸(기존 호출 무변경).

## [1.4.0] — 2026-06-03

> ⚠️ **BREAKING (SCHEMA_VERSION 0.1.0 → 0.2.0)** — self-model 카드 스키마 표준화.
> 기존 self-model 카드(`output/cards/*_card.json`)를 쓰는 자식 프로젝트는 흡수 후
> **`python -m scripts.migrate output/`** 를 1회 실행해 0.2.0으로 변환한다. plugin
> 표준 카드(`document_final.json`·`blocks`)·KeyRef·writer_state는 무영향.

### Migration 가이드 (자식 프로젝트)

1. `/techdoc-update` 로 v1.4.0 흡수.
2. `python -m scripts.migrate output/` — self-model 카드를 0.2.0으로 변환
   (body 키 통일·섹션 키 `sec1~sec6`·`card_id`/`parent_id`·`title`/`split_summary` 분리).
3. 자식 프로젝트의 `scripts/sync_findings.py --check` 로 일관성 게이트 통과 확인.

### Added (Plan G — 카드 스키마 표준화, breaking)

- **F1** self-model 섹션 본문을 단일 `body` 키로 표준화(narrative·content 변형은 migrate가 흡수). (findings F1)
- **F3** self-model 섹션 키를 위치 기반 `sec1`~`sec6`로 강제하고, 서술 헤딩은 섹션 `title` 필드로 분리. `field_validator`가 비표준 키 거부. (findings F3)
- **F13** self-model 카드 식별자를 단일 `card_id`(split marker 포함) + `parent_id`로 통합(구 `section_id`/`appendix_id` 이중 필드 폐지). (findings F13)
- **F14** 카드 `title`에서 운영 미주(분할 N/M·§구성·페이지)를 `split_summary`로 분리. (findings F14)
- `scripts/migrate.py`: 0.1.0→0.2.0 self-model 변환 등록(standard `blocks` 카드 무영향 가드). `SCHEMA_VERSION = "0.2.0"`.

### Added (Plan J — 본문 카드 시각 필드, additive)

- **F22** 본문 카드(Tech/Project/Product)에 `figures`(`{path, caption}`)·`diagrams`(`{mermaid, caption}`) 필드 추가(별첨 전용이던 시각 필드 흡수). `generate_chart.specs_to_figures`로 차트 연결, card_renderer가 `<figure>`·Mermaid 출력(path·caption HTML escape), `has_math_or_mermaid`가 카드 diagrams도 스캔. (findings F22)

### Added (Plan H — 공공문서 작성 품질 표준)

- **F11** writer 본문에 운영 메타·시그너처('학술' 과잉 수식·1발 PASS·PRD 정합·전수 인용 류) 인라인 금지 — `self_check`/`self_review`로 분리. (findings F11)
- **F16** 신설 프롬프트 4종(`terminology_rules`·`abbreviation_rules`·`reference_format` APA 7th·`review_consistency`) + `citation_rules`·`edit_rules`·`section_write` 확장 + reviewer **consistency** 도메인(tech/market/policy → +1) + `scripts/extract_glossary.py`(KeyRef·카드 → `outline.glossary` 자동추출, 비면 WARN) + `check_quality` 표기 일관성 지표 2종. (findings F16)

### Compatibility

- **breaking**: self-model 카드만(migrate 필요). standard 카드·KeyRef·writer_state·autopilot_state·notion_state 무영향.
- Plan J·H는 additive — 기존 카드 호환. 프롬프트 추가/확장은 런타임 무영향.

## [1.3.1] — 2026-06-02

### Added

- **F19** `parse_toc`가 영숫자 prefix 섹션 ID(R·G1·AP·A-1·R.1)를 지원. ID 뒤 구분자(공백/마침표)를 요구해 "5G/LTE" 같은 제목이 ID로 오인되는 것을 방지. (findings F19)
- **F20** `parse_toc`가 마크다운 표 TOC(`| ID | 제목 | … | Sizing | … |`)를 auto-detect 파싱. 헤더에 "제목" 칼럼이 있는 표만 항목 표로 인식해 메타·매핑 표는 자동 제외하고, Sizing 칼럼(S/M/L/XL)을 `estimated_length`로 매핑(XL→long). 자식 프로젝트 `preprocess_toc.py` 우회 흡수. (findings F20)

### Changed

- `scripts/parse_toc.py`: 섹션 ID 정규식을 모듈 상수 `SECTION_ID_RE`로 승격. `parse_toc_file`을 평문/표 auto-detect 디스패처로 분리(기존 평문 로직은 `parse_toc_plain`으로 보존, 시그니처 무변경). `build_outline`이 표의 Sizing을 `estimated_length`로 우선 반영하고 없으면 subtopic 추정으로 폴백.
- `tests/test_parse_toc.py` 신설 — 16 회귀(영숫자 ID·제목 오인 방지·항목표 식별·Sizing 매핑·평문 보존·깨진 행 skip).

### Compatibility

- SCHEMA_VERSION 0.1.0 유지 (breaking 아님). 평문 TOC 동작 100% 보존. `parse_toc_file(path)->list[dict]` 시그니처 무변경 → 기존 caller·CLI 무영향.

## [1.3.0] — 2026-05-13

### Added

- **TechDoc Autopilot** — 보고서 1건을 사용자 walk-away 가능한 자율 모드로 실행. `/techdoc-autopilot`이 superpowers `/loop` dynamic mode 위에 thin orchestrator로 동작. 매 wake-up마다 1 chunk(섹션 그룹) 처리 → state checkpoint → 다음 ScheduleWakeup. 일반 보고서 ~10 wake-ups, 1.5~2.5h 예산.
- **4 신규 슬래시 명령**: `/techdoc-autopilot` · `/techdoc-autopilot-status` · `/techdoc-autopilot-stop` · `/techdoc-autopilot-resume`. 총 14종 → 18종.
- **6 safety 트리거** — quality_fail · quality_warn_exceeded · card_failures_exceeded · wall_clock_exceeded · state_corruption · manual_stop. 위반 즉시 halt + chat 알림.
- **알림 모델** — silent file log + 이상 시만 chat (`--notify anomalies_only` 기본) + opt-in verbose (`--notify each-wake-up`).
- **신규 모듈** — `scripts/autopilot/{state,triggers,chunks,notify,runner}.py` + `scripts/autopilot.py` + `scripts/autopilot_step.py`. LLM 호출 0회 (autopilot 자체).
- **신규 테스트 ~40건** — state·triggers·chunks·notify·runner 각 회귀.

### Changed

- README 양쪽 14종 → 18종 카운트. 새 "Autopilot" 섹션 (PART Ⅵ).

### Compatibility

- SCHEMA_VERSION 0.1.0 유지 (autopilot_state.json은 별도 `schema_version` "0.1.0").
- 신규 의존성 0개 (superpowers loop skill은 이미 5.1.0 설치).
- `/techdoc` 동작 변경 없음 — autopilot은 별도 명령 (opt-in).
- 기존 `/techdoc-resume`·`/techdoc-rewrite`는 autopilot halt 후 사용 가능.

### Spec · Plan

- `docs/superpowers/specs/2026-05-13-techdoc-autopilot-design.md` (380줄, 15 섹션).
- `docs/superpowers/plans/2026-05-13-techdoc-autopilot.md` (~17 task, 8 phase).

## [1.2.0] — 2026-05-13

### Added

- **Notion 통합** — `/techdoc-export-notion` 신규 슬래시 명령. TechDoc 보고서를 Notion 워크스페이스로 publish. 페이지 계층(루트 + 섹션·별첨 자식 페이지) + KeyRef inline database 자동 생성.
- `/techdoc --push-notion <parent_page_id>` 통합 옵션 — 보고서 생성 완료 후 자동 Notion publish.
- 신규 모듈: `scripts/notion/{client,blocks,keyref_db,state,preflight}.py` + `scripts/export_notion.py`. LLM 호출 0회. httpx 기반 (신규 의존성 0).
- **delta sync** — `output/notion_state.json`의 content hash로 변경 카드만 update_page. 50카드 중 1개 수정 시 API ~1회.
- **mode 자동 판별** — standard + self_model 양쪽 지원 (`scripts.card_layout.detect_mode` 재사용).
- **Phase A 안전 장치** — parent page 권한 사전 점검 + parent_page_id 일관성 검증 + title 변경 자동 갱신.
- **v2 호환 디자인 원칙 4종 명시적 구현**:
  - `notion_state.json`에 `last_edited_time` 보존 (v1.3.x conflict 감지 준비)
  - blocks 변환 가역성 (heading level·code language·table 구조 무손실)
  - REF mention의 안정적 ID (`REF-XXX` 기준)
  - `schema_version` 명시 (`notion_state.json` 0.1.0)

### Spec · Plan

- `docs/superpowers/specs/2026-05-13-notion-push-integration-design.md` (285줄, 12 섹션).
- `docs/superpowers/plans/2026-05-13-notion-push-integration.md` (~20 task).

### 양방향 sync 로드맵 (§10-1)

- **v1.2.x**: `--protect-pages` 옵션 — Notion 측 수동 편집 부분 보존.
- **v1.3.x**: 선택적 pull-back (`/techdoc-pull-notion`) — Notion → disk 명시적 sync.
- **v2.0**: 완전 양방향 sync — timestamp 기반 reconciliation.

### Compatibility

- SCHEMA_VERSION 0.1.0 유지 (breaking 아님).
- 신규 의존성 0개 (httpx·pydantic 이미 포함).
- `NOTION_TOKEN` 미설정 사용자는 영향 없음 (단순히 새 기능을 사용 안 함).

## [1.1.3] — 2026-05-13

### Added

- **F5** `scripts/check_quality`에 self-model 카드 레이아웃(`output/cards/*_card.json`) 지원 추가. 기존 standard 모드(`document_final.json`)와 함께 라우팅: `python -m scripts.check_quality -i <output_dir>`가 mode 자동 판별. openfieldtech `scripts/verify_cards.py`의 사이즈별 임계(S 14k / L1 7k / L2 10k / L3 5k)·F1 변형 본문 키(`body`/`narrative`/`content`) 재귀 합산 패턴 흡수. (openfieldtech findings F5)
- `scripts/check_quality.run_quality_check(output_dir)` — 새 entry point (mode 자동 라우팅).
- `scripts/check_quality.measure_self_model(output_dir)` — self-model 일괄 검사.
- `tests/test_check_quality.py` — self_model/standard/unknown 모드 + F1 변형·CLI 회귀 5건.

### Changed

- `commands/techdoc-review.md` Step 0 (Phase A): domain reviewer 호출 전에 `check_quality` 자동 실행 명시.
- `scripts/check_quality.main` CLI: `-i <dir>` 형태로 디렉토리 지정 시 자동 mode 판별. 기존 `-i <document_final.json>` 동작 유지.

### Compatibility

- SCHEMA_VERSION 0.1.0 유지. 기존 standard 모드 호출(`-i document_final.json`)은 무변경 통과.

## [1.1.2] — 2026-05-13

### Added

- **F8** `/techdoc-rewrite`·`/techdoc-write`에 self-model 카드 레이아웃(호출 1건 = 단일 카드 JSON `output/cards/<id>_card.json`) fallback 추가. `scripts/card_layout.py`로 standard vs self_model 자동 판별. `/techdoc-write --single-call <id>` 인자 신설.
- `techdoc_core.schemas.SelfModelCardSchema` + `SelfModelSection` — 2nd-class 자체 모델 인정·문서화 (1st-class 채택 아님, 자식 프로젝트 호환 단편).
- `prompts/_shared/card_layout_conventions.md` — F1(body 키)·F3(section 키) 권장 컨벤션 명문화. 자식 프로젝트가 self-model 채택 시 참조.
- `tests/test_card_layout.py` — 모드 판별·로드·schema 회귀 10건.
- `tests/fixtures/cards/self_model_layout.json` — openfieldtech 6.5 카드 모사 fixture.

### Changed

- `commands/techdoc-rewrite.md` Step 0: 카드 레이아웃 mode 자동 판별 + self-model 분기.
- `commands/techdoc-write.md`: `--single-call <id>` 인자 명세 추가.

### Compatibility

- SCHEMA_VERSION 0.1.0 유지. 기존 standard 모드 카드·writer_state는 무변경 통과.
- self-model 모드는 자식 프로젝트 선택 — plugin core(`render`·`check_quality`·`migrate`)는 standard만 직접 지원.

## [1.1.1] — 2026-05-13

### Fixed

- **F4** writer subagent가 자체 검증 메모(`AI 추정 표현 0%`·`자가진단:` 등)를 카드 본문 텍스트 안에 인라인으로 부착하던 문제. 검증 결과는 이제 카드 JSON의 `self_check` 필드 1곳에만 기록됨. (openfieldtech findings F4)
- **F2** 자체 검증 필드가 카드 사이즈(S·L1·L2·L3)에 따라 비대칭(`validation`·`structure_check` 일부 사이즈에서만 출력)이던 문제. `SelfCheckResult` 단일 스키마로 통일. (openfieldtech findings F2)
- **F7** `/techdoc-update`에 SHA-256 무결성 검증, 적용 전 자동 백업, 실패 시 자동 롤백을 추가. 변조·손상된 zip 적용을 방지하고 적용 실패 시 이전 상태로 안전하게 복원. (openfieldtech findings F7)
- **F6** researcher subagent가 Write 권한 거부 시 메인 세션이 우회 생성하여 중복 산출(`KeyRef_overlap_*`)이 만들어지던 사고 재발 방지. `scripts/preflight.py`로 사전 점검 + researcher prompt에 거부 시 행동 규약(payload 반환·우회 생성 금지) 명시 + `/techdoc-research` Step 2.5에 preflight 자동 실행. (openfieldtech findings F6, 2026-04-29 cat13/14 사고 원인 해소)

### Added

- `techdoc_core.schemas.SelfCheckResult` — 사이즈·카드 type 무관 단일 self-check 스키마 (모든 필드 optional, 역호환 유지).
- `TechCard`·`ProjectCard`·`ProductCard` dataclass에 `self_check: dict | None = None` 필드.
- `tests/test_self_check_schema.py` — F2·F4 회귀 fixture 3종 + 12 테스트.
- `scripts/update_plugin.py`: `compute_sha256`·`verify_sha256`·`fetch_sha256_for_release`·`backup_plugin`·`rollback_plugin` 5개 함수. `Release` dataclass에 `sha256_url` 필드.
- `tests/test_update_plugin.py`: SHA-256·backup·rollback·통합 흐름 13건 회귀.
- `scripts/preflight.py` + `tests/test_preflight.py` — Write 권한 사전 점검(파일 생성·정리 사이클, 4건 회귀).
- `agents/techdoc-researcher.md` 신설 섹션 "Write 권한 거부 시 행동 규약".

### Changed

- `prompts/section_write.md`·`agents/techdoc-writer.md` 자체 검증 섹션: 본문 인라인 금지 + `self_check` JSON 강제.
- `prompts/edit_rules.md` "편집하지 말아야 할 것"에 `self_check` 보호 + 본문 인라인 금지 명시.
- `commands/techdoc-update.md`: 안전 장치 단계(SHA-256·백업·롤백) 명시. 기존 "백업·롤백 없음·SHA256 미검증" 한계 표기 제거.
- `scripts/doctor.py`의 output dir 검사를 "will be created" 표기에서 실제 Write preflight 시도로 강화.
- `commands/techdoc-research.md`: Step 2.5에 preflight 자동 실행 + 거부 시 abort 흐름 추가.

### Compatibility

- SCHEMA_VERSION 0.1.0 유지 (breaking 아님). 기존 카드는 그대로 통과(누락 시 WARN).
- `.sha256` 자산이 없는 v1.1.0 이전 release를 update할 때는 경고만 출력하고 진행 (역호환).

## [1.1.0] — 2026-05-04

### 신규 슬래시 커맨드 2개

- **`/techdoc-update`** — plugin 자체를 GitHub Releases 최신 버전으로 자동 갱신. `--check`(체크만), `--force`(동일 버전 강제 재설치) 옵션. LLM 호출 0회.
- **`/techdoc-export-wiki`** — TechDoc 보고서 산출물(`document_final.json` + `KeyRef/` + `figures/` + outline glossary)을 표준 마크다운 LLM Wiki로 변환·누적. **D 하이브리드** 호환 — 옵시디언·VS Code·Cursor·Logseq·Foam·Dendron·MkDocs Material·Docusaurus·Hugo·Jekyll·GitHub/GitLab 마크다운 뷰어 등. `--vault`·`--create-vault`·`--lint`·`--mkdocs` 옵션. LLM 호출 0회.

### 통합

- `/techdoc` 커맨드에 `--export-wiki <vault>` 옵션 추가 — 보고서 생성 완료 후 마지막 단계로 wiki export 자동 실행.

### Wiki 모듈 (신규)

- `scripts/wiki/` — markers·frontmatter·conflict·filename·assets·lint·mkdocs_setup
- `scripts/wiki/builders/` — source·entity·appendix·concept·report·index·log
- `scripts/export_wiki.py` — 9단계 오케스트레이션 main + 충돌 감지 end-to-end

### 정책

- **사용자 메모 보존**: `<!-- techdoc:auto-* -->` 마커 외부는 절대 손대지 않음
- **충돌 감지**: 같은 엔티티의 핵심 사실(연도·수치·기관) 충돌 시 `> ⚠️ **정보 충돌 감지**` callout 자동 추가
- **멱등성**: 같은 입력으로 두 번 실행 시 vault 상태 동일
- **링크 형식**: 본문 표준 마크다운 `[text](path.md)`, frontmatter wiki-style `[[X]]` 유지 (옵시디언 Dataview 호환)
- **Vault 디렉토리**: `Tech/`(단수)·`Projects/`·`Products/`·`Sources/`·`Concepts/`·`Reports/`·`Assets/figures/<report>/`

### 테스트

- pytest 인프라 도입 (plugin v1.x 첫 단위 테스트)
- 85 tests pass (32 update_plugin + 53 export_wiki)
- 멱등성·사용자 메모 보존·충돌 감지 end-to-end·vault 미존재·doc 미존재 모두 통합 테스트 커버

### Changed

- 패키지 버전: 1.0.0 → 1.1.0
- 표면 표기 갱신: plugin.json·marketplace.json·pyproject.toml·CHANGELOG·__init__.py

### 보존

- 기존 11개 슬래시 커맨드·3개 subagent·26개 프롬프트 — 완전 호환
- `SCHEMA_VERSION = "0.1.0"` — 데이터 호환성 표시 유지

---

## [1.0.0] — 2026-04-29 (정식 릴리스)

### TechDoc Plugin이 차세대 정식 버전으로 승격

v0.1.0 알파의 모든 기능을 그대로 계승하면서 패키지의 책임 라인을 알파(Development Status 3)에서 정식(Development Status 5)으로 전환. 이후 TechDoc 메인 라인은 본 플러그인으로 계속 발전한다.

### Changed

- 패키지 버전: 0.1.0 → 1.0.0
- `pyproject.toml` classifier: `Development Status :: 3 - Alpha` → `5 - Production/Stable`
- 표면 표기 일괄 갱신: `plugin.json` · `marketplace.json` · `README.md` · `INSTALL.md` · `USAGE.md` · `REQUIREMENTS_TRACEABILITY.md`

### 기능 유지 (Breaking Change 없음)

- 기능·데이터 모델·프롬프트 26개·슬래시 커맨드 11개·subagent 3개 — v0.1.0과 완전 호환
- `SCHEMA_VERSION = "0.1.0"` 보존 (데이터 스키마 호환성 표시는 패키지 버전과 별개로 운영. JSON 포맷의 breaking change가 발생할 때만 별도 마이그레이션을 거쳐 갱신)

### v1.x 발전 계획 (예정)

- v1.x — Obsidian LLM Wiki 통합 (`docs/superpowers/specs/2026-04-29-obsidian-llm-wiki-design.md`)
- v1.x — Fixtures + Unit test suite + CI 연동 (기존 v0.2.0 deferred 항목 흡수)
- v1.x — 완전 오프라인 모드, 디자인 템플릿 커스터마이징, 프롬프트 오버라이드, 예시 갤러리

---

## [0.1.0] — 2026-04-23

### 최초 릴리스 — Cowork Plugin 전환 완료

기존 Python CLI `techdoc` v1.1.0을 Claude Code Cowork Plugin으로 재구성. Anthropic API 호출을 완전히 제거하고 Claude Code 세션 네이티브로 전환. 카드 시스템 + 별첨 심층분석 추가.

### Added

#### 플러그인 구조
- `.claude-plugin/plugin.json` 매니페스트 (11 commands + 3 agents 선언)
- `pyproject.toml` 재구성 — `anthropic` 의존성 제거, `pydantic`·`rapidfuzz` 추가, `[pdf,docx]` 선택적 extras

#### 11개 슬래시 커맨드 (commands/)
- `/techdoc-doctor` — 환경 진단 (15개 항목)
- `/techdoc-demo` — <3분 smoke test (fixtures 기반)
- `/techdoc-outline` — 문서 구조 설계 (3 시나리오)
- `/techdoc-research` — 5라운드 자료 조사 (researcher × 3 병렬)
- `/techdoc-write` — 섹션·카드 작성 (writer × 3 병렬)
- `/techdoc-review` — 도메인 전문가 검토 + 보완
- `/techdoc-render` — HTML+PDF+DOCX+MD 생성
- `/techdoc-resume` — 단계 단위 재실행
- `/techdoc-rewrite <card-id>` — 카드 단위 재실행 (다른 카드 보존)
- `/techdoc-deepdive <card-id>` — 별첨 심층분석 개별 생성
- `/techdoc` — 통합 파이프라인

#### 3개 Subagent (agents/)
- `techdoc-researcher` — 5라운드 본문 + 6라운드 별첨 조사, 섹션 범위 분할(A/B/C) 병렬, entity resolution
- `techdoc-writer` — 카드·별첨 작성, writer_state.json 카드 단위 resume, 구조화 이벤트 emit
- `techdoc-reviewer` — 도메인별(tech/market/policy) 전문가 검토, revision_instruction 생성

#### 26개 프롬프트 (prompts/)
- 공통 5 (_shared/): citation_rules, style_narrative, style_bullet, analysis_tags, no_ai_inference
- 카드 5: tech_card, project_card, product_card, section_analysis, card_length_rules
- 별첨 4: appendix_tech (10블록), appendix_project (11블록), appendix_selection, research_deepdive
- 조사 4: research_sites (사이트 카탈로그), research_queries, keyref_schema, ref_targets
- 작성·검토 8: outline_draft, section_write, section_revise, review_tech/market/policy, edit_rules, tech_depth

#### 10개 Python 유틸리티 (scripts/)
- `parse_toc.py` — TOC 파일 → draft_outline.json
- `select_design.py` — 디자인 자동 판별 + CSS 결합
- `build_reflist.py` — KeyRef → reference_list + 카테고리 분류
- `merge_research.py` — 3 researcher 병렬 출력 dedup·병합 (URL + rapidfuzz 제목 유사도 ≥85)
- `migrate.py` — schema_version 기반 JSON 자동 변환 프레임워크
- `generate_chart.py` — matplotlib 차트 (bar/line/pie/radar/comparison)
- `check_quality.py` — Phase A 23개 지표 (기본 12 + 기술연구 5 + 카드 6)
- `render.py` — HTML/PDF/DOCX/MD 오케스트레이션 + 카드·별첨·시각화
- `monitor.py` — writer_state.json 실시간 폴링 (tail + snapshot)
- `doctor.py` — 환경 진단 15개 항목

#### 데이터 모델 (techdoc_core/)
- `TechCard` (7블록), `ProjectCard` (7블록 + 메타), `ProductCard` (6블록) — 본문 카드
- `TechAppendix` (10블록), `ProjectAppendix` (11블록 + 메타) — 별첨 심층분석
- `Document` 확장 — schema_version + 카드 3종 + 별첨 2종 필드
- pydantic 스키마 10종 (`schemas.py`) — KeyRef/WriterState/ResearchRound/DocumentMeta/QualityReport/ReferenceList 등
- `ERROR_CODES` 23개 — `TECHDOC-Exxx` + `format_error()` 헬퍼

#### 디자인 템플릿 (design_templates/)
- `_shared/cards.css` — 카드 3종 공통 스타일 (5 디자인 공용)
- `_shared/appendix.css` — 별첨 2종 공통 스타일 (MathJax·Mermaid·벤치마크 표 포함)
- `tech_report/`, `business_plan/`, `policy_report/`, `research_report/`, `education_material/` — 5종 디자인 + config.json 색상 palette

#### 렌더러 (techdoc_core/renderers/)
- `card_renderer.py` — 카드 3종 + 별첨 2종 HTML 생성 + MathJax/Mermaid CDN 로더 + `render_all_appendices()`
- `html_renderer.py` 확장 — 카드 주입 + 별첨 삽입

### Changed

- **브랜드 명칭**: `Techdoc` → `TechDoc` (문서 표기만, 코드·CLI는 소문자 `techdoc` 유지)
- **검색 라운드**: 본문 5라운드 + 별첨 6라운드 (섹션당 21회 + 별첨당 25~30회)
- **REF 목표 (기술보고서)**: 50건 → 110~130건 (본문) + 50~70건 (별첨) = 160~280건
- **카테고리 가중**: 학술 35% + 기업 R&D 24% + 전문연구기관 18% = **77% aspirational**
- **섹션 구조**: 토픽 열거식 → **카드 중첩식** (기술 3~5 + 프로젝트 2~3 + 제품 1~2 + 종합분석 1)
- **섹션 본문 분량**: 1,500~2,500자 → 15,000~25,000자
- **전체 문서**: 15~25p → 185~325p (본문 100~150p + 별첨 85~175p)
- **실행 시간**: 15~25분 → 60~130분 (별첨 포함)

### Security

- WebSearch 결과 sanitization (프롬프트 인젝션 방어): HTML strip + 가짜 [REF-xxx] 제거 + 필드 상한
- `--ref file:` 경로 검증: 화이트리스트(CWD) + `..` 거부 + 50MB 상한 (`TECHDOC-E070/E071`)
- KeyRef pydantic 엄격 검증 (schema drift 방지)

### Design Decisions

- **Anthropic API 완전 제거**: ANTHROPIC_API_KEY 불필요, Claude Code 세션 자격증명 사용 (API 비용 0원, 팀 공유 단순화)
- **카드 레벨 체크포인트**: `writer_state.json`으로 카드 단위 resume — 60~130분 긴 파이프라인 중단 복구
- **섹션 범위 분할 (A/B/C)**: researcher·writer 각 3개 병렬 호출 시 섹션 중복 방지
- **별첨 선정 4축 스코어링**: ref_count + cross_ref_count + key_metrics_count + category_tier
- **Empty Result Graceful Degradation**: 77% 가중은 aspirational (FAIL 아님), niche 주제에서 예외 허용

### Deferred to v0.2.0

- 완전 오프라인 모드 (`--no-web-search --ref-bundle`)
- 문서 타입 사용자 정의 (`~/.techdoc/types/*.yaml`)
- 디자인 템플릿 커스터마이징
- 프롬프트 오버라이드 (`.techdoc/prompts-override/`)
- 예시 갤러리 (5종 × 샘플 PDF)
- 프롬프트 스냅샷 (`output/<run-id>/prompts-snapshot/`)
- Unit test suite + fixtures
- CI·배치 모드

### 개발 과정 (Git 커밋 히스토리)

- `f320e88` Stage 0 — 스캐폴딩 + 브랜드 TechDoc 변경
- `df77e25` Stage 1.1-1.4 — 스키마·카드·별첨 데이터 모델 + 5종 디자인
- `58184c1` Stage 1.5-1.6 — Python 유틸리티 10개
- `b076915` Stage 2 — 프롬프트 26개
- `a021e35` Stage 3 — Subagent 3개
- `04421fd` Stage 4 — Slash command 11개

---

# Legacy: `techdoc` Python CLI (이전 세대)

이하는 plugin 전환 전 Python CLI 시절의 이력입니다. 본 플러그인의 직계 조상이며, 카드·별첨 등 v1.0.0의 핵심 데이터 구조 일부는 CLI 시절 v1.1.0의 REQ-012/013/014에서 이미 설계됐습니다.

## [Legacy 1.1.0] — 2026-04-15 (`techdoc` CLI)

기존 Python CLI 버전. Cowork Plugin 전환 전.

- 시나리오별 CLI 지원 (--mode, --outline, resume)
- 기술/연구/제품 설명 수준 강화 (REQ-012~014)
- Markdown 출력 추가 (4종: HTML+PDF+DOCX+MD)
- 병렬 작성·교정 (SectionWriter, Editor 3개 동시)
- 국내/해외 자료 균형 (해외 40%+, 국제기구 3건+)
- 진행 상황 실시간 로그 (progress.log)

## [Legacy 1.0.0] — 2026-04-14 (`techdoc` CLI)

최초 Python CLI 릴리스. 11개 스킬, 13단계 파이프라인, Anthropic API 직접 호출.
