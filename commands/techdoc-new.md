---
description: 새 문서 프로젝트 만들기 — 플러그인 규약대로 폴더·CLAUDE.md·techdoc.project.yaml·기획서 틀을 만들고 다음 할 일(/techdoc-plan)을 알린다
allowed-tools: Bash
argument-hint: "<상위 폴더>/<프로젝트 이름> [--kind tech_report|methodology] [--title \"제목\"] [--dry-run]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-new — 새 문서 프로젝트 만들기

어느 세션에서든 명령 하나로 플러그인 규약을 갖춘 프로젝트 폴더를 만든다. 실제 작업(기획·조사·작성)은 **만든 폴더에서 새 Claude Code 세션**으로 한다 — 이 명령은 폴더만 만들고 기획을 시작하지 않는다.

## 입력 분석

`$ARGUMENTS`:
- 첫 인자: 새 프로젝트 폴더 `<상위 폴더>/<프로젝트 이름>` — 상대 경로면 `$CLAUDE_PROJECT_DIR` 기준 **절대 경로**로 바꿔 `$NEW_DIR`에 담는다(스크립트는 절대 경로만 받는다).
- `--kind` (기본 `tech_report`) — 문서 종류 묶음(`bundles/kinds/`의 이름: `tech_report`·`methodology`). 기획서 머리의 「종류」(book·deck)와 다르다.
- `--title "제목"` (기본: 폴더 이름) — CLAUDE.md·기획서 머리의 제목.
- `--dry-run` — 만들 파일만 보이고 쓰지 않는다.

## 실행

`$NEW_DIR`·`$KIND`(기본 `tech_report`)·`$TITLE`(사용자가 준 제목 — 안 줬으면 `--title`을 빼서 폴더 이름을 쓴다)을 채운다. 제목에 큰따옴표가 있으면 스크립트가 거부한다(종료 4).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.new_project "$NEW_DIR" --kind "$KIND" --title "$TITLE"   # 받은 옵션만 넘긴다(--dry-run 포함)
```

만드는 것:

| 파일 | 내용 |
|---|---|
| `$NEW_DIR/CLAUDE.md` | 제목·문서 종류·「프로젝트 고유 사항」 자리. 끝에 가장 가까운 상위 폴더 `CLAUDE.md`의 공통 규율 참조 한 줄(상대 경로 — 상위에 없으면 줄 없음) |
| `$NEW_DIR/techdoc.project.yaml` | `schema`·`kind`·`paths`(출력 폴더 `output/` — `/techdoc-qc`가 바로 찾음) |
| `$NEW_DIR/output/plan/기획서.md` | 기획서 틀(제목만 채움) — `/techdoc-plan`이 인터뷰로 이어 채운다 |

## 결과 해석

- **종료 0**: 출력의 「다음:」 줄(새 세션에서 칠 `/techdoc-plan "제목" -o "…/output"`)과 피드백 안내(상위에 `plugin_findings.md`가 있으면 그 경로)를 그대로 사용자에게 전한다.
- **종료 1**: 폴더가 이미 있다 — 무엇이 있는지 보였고 아무것도 쓰지 않았다. 다른 이름을 받거나, 있는 폴더라면 그 폴더에서 바로 `/techdoc-plan`을 권한다. 덮어쓰려고 지우지 않는다.
- **종료 4**: 상대 경로·플러그인 설치 폴더 안 경로·모르는 문서 종류 — 출력 한 줄을 전하고 멈춘다(아무것도 쓰지 않음).

이 명령은 일일로그·findings를 쓰지 않는다(그 폴더에서 여는 세션의 몫). 기획서 승인은 사용자가 `/techdoc-plan-approve`를 직접 입력한다.
