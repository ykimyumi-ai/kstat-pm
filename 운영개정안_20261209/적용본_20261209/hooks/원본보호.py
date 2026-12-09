# -*- coding: utf-8 -*-
# 원본보호.py — PreToolUse(Write|Edit) 훅. ACTIVE_RULES 22번 장치화. 2026-12-09
# 종료코드 2 = 거부(표준오류 내용이 Claude에게 전달됨)
import io
import sys as _s
_s.stdin = io.TextIOWrapper(_s.stdin.buffer, encoding="utf-8")
_s.stderr = io.TextIOWrapper(_s.stderr.buffer, encoding="utf-8")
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
