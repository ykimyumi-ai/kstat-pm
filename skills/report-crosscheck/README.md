# report-crosscheck — 팀원용 안내

결과보고서를 제출하기 전에 본문·표·그래프 원천(xlsx)의 수치를 스크립트로 전수 대조하는 스킬이다.
절차와 판정 기준은 `SKILL.md`에 있다.

## 1. 설치 (Claude Code / Cowork)
1. 이 폴더의 report-crosscheck zip 가운데 `02_정본/정본대장.md`에서 상태가 「정본」인 판을 받는다.
2. 압축을 풀어 `report-crosscheck` 폴더를 스킬 폴더에 넣는다.
   - 개인 전역: `C:\Users\<사용자>\.claude\skills\report-crosscheck\`
   - 과업 폴더 전용: `<과업 폴더>\.claude\skills\report-crosscheck\`
3. Claude에게 「교차검수」 또는 「보고서 검수」를 요청하면 스킬이 불린다.

필요한 것: Python 3.9 이상, `openpyxl`(그래프 xlsx 대조 시). 설치: `pip install openpyxl`

### 저장 시 자동 실행 훅 (선택)
보고서 hwpx를 저장할 때마다 자동으로 검사하려면 스킬 설치 뒤 한 번 실행한다:
```
python "%USERPROFILE%\.claude\skills\report-crosscheck\hooks\install_hook.py"
```
자세한 동작·제거 방법은 `hooks/README.md`.

## 2. 스크립트만 직접 쓰기
```
python scripts/crosscheck.py 결과보고서.hwpx --graph 그래프.xlsx --out 교차검수_v1.csv
```
- 보고서는 `.hwpx`(권장)나 PDF에서 뽑은 `.txt`를 넣는다.
- 결과 CSV 열: 등급 · 검사 · 위치(줄·쪽) · 본문 · 근거 · 수정안
- 화면 끝 줄이 「판정: 통과」이면 차단 0건이다. 경고는 목록으로만 확인하고, 그것 때문에 새 판을 만들지 않는다.

## 3. 검사 항목
| 번호 | 검사 | 등급 |
|---|---|---|
| C1 | 차이(%p) 산술·방향·단위 | 차단 |
| C2 | 「가장 높게 … 순」 나열 순서 | 차단 |
| C3 | 본문 값이 같은 소절 표·그래프에 있는가 | 차단 |
| C4 | 그래프 xlsx 값이 표와 같은 판인가 | 차단/경고 |
| C5 | 표본 30 미만(*) 집단 해석 | 경고 |
| C6 | 표·그림 번호 빠짐·중복 | 차단 |
| C7 | 목차 점선·쪽 번호 형식 섞임 | 경고 |
| C8 | 검정 근거 없는 「유의하게·뚜렷이」 | 경고 |
| C9 | 「가장 크게 증가」 극값 집단 | 차단 |

## 4. 오탐·놓친 오류를 발견하면
- 오탐: 해당 CSV 행과 보고서 쪽을 `04_피드백/inbox/`에 남긴다.
- 사람이 고쳤는데 검사기가 못 잡은 오류: 고치기 전 판과 고친 판을 함께 남긴다. 관리자가 `tests/test_mutation.py`에 주입 사례를 추가하고 검사기를 고친다.
- 검사기를 고친 뒤에는 `python tests/test_mutation.py`가 「12건 중 12건 잡음 · 원본 차단 0건」(사례가 늘면 그 수)이어야 한다.

## 5. 판 관리
- 원본 저장소: GitHub `ykimyumi-ai/kstat-pm`의 `skills/report-crosscheck/`. 이 Drive 폴더는 배포본이다.
- 판 표기: `VERSION.txt` 참조. 새 판을 올리면 직전 zip은 `_구판/`으로 옮긴다.
