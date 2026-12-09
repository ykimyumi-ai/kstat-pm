# -*- coding: utf-8 -*-
# 명령차단.py — PreToolUse(Bash) 훅. 전역 CLAUDE.md §10-7·ACTIVE_RULES 22번 장치화. 2026-12-09
# 종료코드 2 = 거부(표준오류 내용이 Claude에게 전달됨)
import io, json, re, sys
sys.stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
RULES = [
    (r"taskkill\b[^\n]*/im\s+\"?(hwp|powerpnt|winword|excel)\.exe",
     "프로그램을 이름으로 죽이지 않습니다(CLAUDE.md §10-7). 한/글 유령은 유령정리.py --한글포함 으로만 치웁니다"),
    (r"stop-process\b[^\n]*-name\s+\"?(hwp|powerpnt|winword|excel)\b",
     "프로그램을 이름으로 죽이지 않습니다(CLAUDE.md §10-7)"),
    (r"(remove-item|\bdel\b|\berase\b|\brm\b|\brmdir\b|\brd\b)[^\n]*(\\|/)(원본|원자료|_raw)(\\|/)",
     "원본 폴더는 지우지 않습니다(ACTIVE_RULES 22번). 삭제 대신 _구판 으로 옮깁니다"),
]
for pat, msg in RULES:
    if re.search(pat, cmd, re.I):
        print(f"{msg}\n거부한 명령: {cmd}", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
