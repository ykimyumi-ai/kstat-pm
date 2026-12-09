# 로컬 Claude Code 훅 설계안 (초안, 미적용·미시험)

- 작성: 2026-12-09 11:35 · v1.1: §4-1 이비 감사 범위 확장 추가(같은 날)
- 적용 위치: 매니저 PC의 `C:\Users\kstat\.claude\settings.json` (사용자 범위)
- 상태: 이 세션은 클라우드 컨테이너라 PC의 settings.json·훅 스크립트를 열 수 없다. 기존 훅 목록은 전역 CLAUDE.md 본문에서만 확인했다. §4 원본보호.py의 판정 로직은 클라우드에서 Windows 경로를 흉내 내 6건(원본 폴더 Write·Edit 거부, 판 번호 없는 기존 파일 Write 거부, 같은 파일 Edit 허용, 판 번호 파일·새 파일 Write 허용)을 시험해 모두 기대대로 나왔다. PC에서 훅으로 걸었을 때의 동작은 시험하지 않았다.

## 1. 이미 있는 훅 (CLAUDE.md 기준 [확인], 실제 설정 [미확인])

| 시점 | 하는 일 | CLAUDE.md 위치 |
|---|---|---|
| SessionStart | ACTIVE_RULES.md 전문과 핸드오프 목록을 싣는다 | §6, §9 |
| PostToolUse(Agent) | 프라이데이 발주를 `_프라이데이대장.jsonl`에 한 줄씩 남긴다 | §10-6 |
| Stop(`gate.py`) | 이비·프라이데이 감사가 빠진 산출물이 있으면 턴을 닫지 않는다 | §10-5, §10-6 |

## 2. 새로 걸 후보 — 문장 규칙을 장치로 바꾸는 것

| 순위 | 훅 | 막는 규칙 | 동작 | 등급 |
|---|---|---|---|---|
| 1 | PreToolUse(Write·Edit) `원본보호.py` | ACTIVE_RULES 22번, CLAUDE.md §1-4 | 대상 경로가 이미 있고 파일명에 판 번호(`_v숫자`)가 없거나, `원본`·`원자료`·`_raw` 폴더 아래면 거부하고 「새 판 번호로 저장하라」를 돌려준다 | 차단 |
| 2 | PreToolUse(Bash) `명령차단.py` | CLAUDE.md §10-7 | `taskkill /IM Hwp.exe`, `taskkill /IM POWERPNT.EXE` 등 이름으로 죽이는 명령과 `Remove-Item`·`del`의 원본 폴더 대상을 거부한다 | 차단 |
| 3 | PostToolUse(Write) `서식검사훅.py` | REPORT_STANDARD R1~R9, ACTIVE_RULES 16·27번 | 저장된 파일이 .hwpx·.pptx·.docx 면 `서식검사.py`를 돌려 결과를 대화에 싣고, 결과를 `서식검사대장.jsonl`에 남긴다. 실패해도 막지 않는다(경고) | 경고 |
| 4 | Stop(`gate.py` 확장) | ACTIVE_RULES 29번(v1.8) | 이번 턴에 저장된 문서 산출물마다 `서식검사대장.jsonl`에 차단 0건 기록이 있는지 확인하고, 없으면 턴을 닫지 않는다 | 차단 |

순서 권고: 1·2를 먼저 건다(단순하고 사고 비용이 큼). 3·4는 `서식검사.py`(REPORT_STANDARD 다음 단계)가 생긴 뒤에 건다.

## 3. settings.json 조각 (기존 hooks 항목에 합친다 — 덮어쓰지 않는다)

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Write|Edit",
        "hooks": [{ "type": "command", "command": "python E:\\클로드작업\\_AGENT\\hooks\\원본보호.py" }] },
      { "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "python E:\\클로드작업\\_AGENT\\hooks\\명령차단.py" }] }
    ]
  }
}
```

## 4. 원본보호.py 골격

훅은 표준입력으로 JSON(`tool_name`, `tool_input.file_path` 등)을 받고, 종료코드 2로 끝내면 거부되며 표준오류 내용이 Claude에게 전달된다.

```python
import json, os, re, sys

data = json.load(sys.stdin)
path = data.get("tool_input", {}).get("file_path", "")
PROTECTED_DIRS = ("\\원본\\", "\\원자료\\", "\\_raw\\")
VERSIONED = re.compile(r"_v\d+(\.\d+)?", re.I)

if path and os.path.exists(path):
    norm = os.path.normpath(path)
    if any(d in norm for d in PROTECTED_DIRS):
        print(f"원본 폴더 파일은 고치지 않습니다: {norm}", file=sys.stderr)
        sys.exit(2)
    if data.get("tool_name") == "Write" and not VERSIONED.search(os.path.basename(norm)):
        print(f"판 번호 없는 기존 파일 덮어쓰기 거부: {norm} → 새 판 번호로 저장하십시오", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
```

시험 방법(PC): 임시 폴더에 `시험.md`를 만들고 Claude Code에서 그 파일을 Write로 덮어쓰게 해 거부 메시지가 뜨는지, `시험_v2.md`는 저장되는지 본다. 막을 범위(작업 중인 스크립트·메모 파일까지 막히는지)는 시험 결과를 보고 예외 목록으로 조정한다.

## 4-1. 이비(GPT) 감사 범위 확장 — 디자인·AI 말투 (2026-12-09 추가)

매니저 지시: 「GPT로 검사할 때 디자인적인 부분과 AI티 나는 부분도 감사해야 해」. 이비는 지금 조판·넘침·겹침·화면 값 정합을 본다(CLAUDE.md §10). 여기에 REPORT_STANDARD R11(디자인)·R12②(AI 말투 재독)를 더한다.

| 바꿀 곳 | 내용 |
|---|---|
| `감사실행.py`의 이비 지시문 | 판정 범주에 「디자인(R11 관점 ①~⑥)」「AI 말투(R12②)」를 더하고, 지적마다 `쪽 · 위치 · 범주 · 인용 문장 · 등급`을 구조화 출력으로 받는다 |
| 이비 입력 | 렌더 이미지 + REPORT_STANDARD.md(기준표)만 준다. 생성 스크립트·자기검증 로그·핸드오프는 지금처럼 넣지 않는다(입력 격리 §10-5) |
| 종료코드 | 기존 그대로 쓴다. 디자인·AI 말투의 차단 지적이 있으면 3(결함 있음), 경고만 있으면 0 + 경고 목록 |
| 판정 존중 | 디자인·AI 말투 지적도 자비스가 뒤집지 않는다. 경고는 목록으로 보고하고 새 판을 만들지 않는다(ACTIVE_RULES 29번) |
| 금칙어 스캔(R12①) | GPT가 아니라 `서식검사.py`가 매 판 돈다. 이비는 목록에 없는 AI 말투를 문맥으로 잡는 역할만 한다 |

`감사실행.py`는 PC에만 있어 이 세션에서는 열지 못했다. 지시문 수정은 그 파일을 열어 기존 판정 범주 형식에 맞춰 넣어야 한다 [미확인: 현재 지시문 구조].

## 5. 모델·노력 수준 (선호 설정에서 옮긴 항목)

「판단이 필요한 작업은 Opus로 한다」는 대화 지시로는 작동하지 않는다. 세션을 열 때 모델과 노력 수준을 정한다.

| 작업 | 권장 |
|---|---|
| 제안서·보고서 작성, 분석·판정, 규칙 개정 | Opus, 노력 수준 high 이상 |
| 정해진 변환·치환·서식 일괄 수정 | 기본 모델, 노력 수준 low~medium |
| 한 번만 깊게 생각시킬 때 | 지시문에 ultrathink |

노력 수준 단계(low·medium·high·xhigh·max)는 이 클라우드 세션의 도구 정의에서 확인했다 [확인]. settings.json에 기본값으로 고정하는 키 이름은 확인하지 못했다 [미확인] — PC에서 `/config`로 확인한 뒤 정한다.
