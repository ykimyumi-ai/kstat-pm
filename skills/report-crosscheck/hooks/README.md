# 저장 시 자동 교차검수 훅

Claude Code 세션에서 보고서 hwpx가 새로 저장되면 `crosscheck.py`를 자동으로 돌리고, 결과를 Claude에게 바로 알린다.

## 언제 도는가
| Claude가 한 일 | 검사 대상 |
|---|---|
| Write·Edit로 파일 저장 | 저장한 파일이 대상 hwpx일 때 그 파일 |
| Bash·PowerShell 실행(생성 스크립트 등) | 작업 폴더를 깊이 3까지 훑어, 직전 검사 이후 새로 저장된 대상 hwpx |

- 대상 hwpx: 파일 이름에 「보고서」가 들어간 `.hwpx`. `_구판`·`99_보관`·`_교차검수` 폴더와 `~`로 시작하는 임시 파일은 뺀다.
- 처음 보는 파일은 최근 10분 안에 저장된 것만 검사한다. 이미 있던 판을 한꺼번에 검사하지 않기 위해서다.
- 그래프 원천: 보고서와 같은 폴더나 상위 폴더에서 `그래프`로 시작하는 xlsx 중 가장 최근 파일을 쓴다. 없으면 C4만 빠진다.
- 한글 프로그램에서 직접 저장한 파일은 다음 Bash 실행 때 함께 잡힌다. Claude가 아무 도구도 쓰지 않으면 돌지 않는다.

## 결과
- CSV: 보고서와 같은 폴더의 `_교차검수/교차검수_<파일명>.csv`
- 차단이 있으면 Claude에게 지적 요약(최대 8건)과 「원문 검산 → 생성기 수정 → 새 판」 지시를 돌려준다.
- 통과면 「차단 0 · 경고 n · 판정 통과」 한 줄만 알린다.
- 훅에서 오류가 나도 작업은 막지 않는다.

## 설치 (PC마다 한 번)
1. `report-crosscheck` 스킬을 먼저 설치한다: `C:\Users\<사용자>\.claude\skills\report-crosscheck\`
2. 명령 창에서 실행한다:
   ```
   python "%USERPROFILE%\.claude\skills\report-crosscheck\hooks\install_hook.py"
   ```
   - `~/.claude/settings.json`을 `settings.json.bak-<시각>`으로 백업한 뒤 PostToolUse 항목 하나를 넣는다. 다른 설정과 다른 훅은 건드리지 않는다.
   - Git Bash가 없는 PC는 PowerShell용 명령으로 자동 설정된다.
3. Claude Code를 다시 시작하고 `/hooks`에서 `report_crosscheck_hook.py`가 보이는지 확인한다.

제거: `python install_hook.py --remove` (백업 후 이 훅 항목만 뺀다)

## 설정 바꾸기 (환경 변수, 선택)
| 변수 | 기본값 | 뜻 |
|---|---|---|
| CROSSCHECK_PATTERN | `보고서` | 대상 파일 이름 정규식 |
| CROSSCHECK_GRAPH | `^그래프.*\.xlsx$` | 그래프 원천 파일 이름 정규식 |
| CROSSCHECK_DEPTH | `3` | Bash 뒤 훑을 폴더 깊이 |
| CROSSCHECK_SKILL_DIR | `~/.claude/skills/report-crosscheck/scripts` | 검사기 위치 |

## 시험
`python tests/test_hook.py`: 가상 HOME과 가상 보고서로 설치·검사·재검사 생략·제외 폴더·제거 7항목을 확인한다.
