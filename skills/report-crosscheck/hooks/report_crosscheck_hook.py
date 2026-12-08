#!/usr/bin/env python3
"""Claude Code PostToolUse 훅 — 보고서 hwpx가 새로 저장되면 교차검수(crosscheck.py)를 자동 실행한다.

동작
- Write·Edit·MultiEdit: 저장한 파일이 대상 hwpx면 검사한다.
- Bash·PowerShell: 생성 스크립트가 만든 hwpx는 도구 입력에 경로가 없으므로, 작업 폴더(cwd)를 깊이 3까지 훑어
  직전 실행 이후 새로 저장된 대상 hwpx만 검사한다.
- 결과 CSV: 보고서와 같은 폴더의 `_교차검수/교차검수_<파일명>.csv`
- 차단이 있으면 Claude에게 지적 요약을 돌려준다(decision=block). 통과면 한 줄만 알린다.
- 어떤 오류가 나도 작업을 막지 않는다(훅 오류는 stderr에만 적고 종료 코드 0).

설정(환경 변수, 모두 선택)
- CROSSCHECK_SKILL_DIR  crosscheck.py가 있는 폴더 (기본: ~/.claude/skills/report-crosscheck/scripts)
- CROSSCHECK_PATTERN    대상 파일 이름 정규식 (기본: 보고서)
- CROSSCHECK_GRAPH      그래프 xlsx 이름 정규식 (기본: ^그래프.*\\.xlsx$)
- CROSSCHECK_DEPTH      Bash 뒤 훑을 폴더 깊이 (기본: 3)
"""
import csv, json, os, re, sys, time

HOME = os.path.expanduser("~")
SKILL_DIR = os.environ.get("CROSSCHECK_SKILL_DIR",
                           os.path.join(HOME, ".claude", "skills", "report-crosscheck", "scripts"))
PATTERN = re.compile(os.environ.get("CROSSCHECK_PATTERN", "보고서"))
GRAPH = re.compile(os.environ.get("CROSSCHECK_GRAPH", r"^그래프.*\.xlsx$"))
DEPTH = int(os.environ.get("CROSSCHECK_DEPTH", "3"))
STATE = os.path.join(HOME, ".claude", "hooks", ".crosscheck_state.json")
SKIP_DIRS = {".git", "node_modules", "_구판", "99_보관", "_교차검수", "__pycache__", ".claude"}
MAX_SHOW = 8


def is_target(path):
    name = os.path.basename(path)
    return (name.lower().endswith(".hwpx") and PATTERN.search(name)
            and not name.startswith(("~", ".")) and "_구판" not in path.replace("\\", "/").split("/"))


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATE)


def scan(root, depth):
    root = os.path.abspath(root)
    base = root.rstrip(os.sep).count(os.sep)
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        if d.count(os.sep) - base >= depth:
            dirs[:] = []
        for f in files:
            p = os.path.join(d, f)
            if is_target(p):
                yield p


def find_graph(report):
    for d in (os.path.dirname(report), os.path.dirname(os.path.dirname(report))):
        try:
            cands = [os.path.join(d, f) for f in os.listdir(d) if GRAPH.search(f)]
        except OSError:
            continue
        if cands:
            return max(cands, key=os.path.getmtime)
    return None


def check(report):
    sys.path.insert(0, SKILL_DIR)
    import crosscheck as cc
    graph = find_graph(report)
    _, F = cc.run(report, graph)
    outdir = os.path.join(os.path.dirname(report), "_교차검수")
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, "교차검수_" + os.path.splitext(os.path.basename(report))[0] + ".csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["등급", "검사", "위치", "본문", "근거", "수정안"])
        w.writerows(F)
    blocks = [f for f in F if f[0] == cc.BLOCK]
    return graph, out, blocks, len(F) - len(blocks)


def main():
    # 윈도우 기본 인코딩(cp949)에서 한글 경로가 깨지지 않도록 입출력을 UTF-8로 고정한다
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0
    tool = data.get("tool_name", "")
    tin = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    st = load_state()
    targets = []
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        p = tin.get("file_path") or ""
        if p and is_target(p) and os.path.exists(p):
            targets.append(os.path.abspath(p))
    elif tool in ("Bash", "PowerShell"):
        for p in scan(cwd, DEPTH):
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            key = os.path.abspath(p)
            if key not in st:
                # 처음 본 파일: 최근 10분 안에 저장된 것만 새 판으로 본다(기존 판 일괄 검사 방지)
                if time.time() - m < 600:
                    targets.append(key)
                else:
                    st[key] = m
            elif m > st[key] + 1:
                targets.append(key)
    if not targets:
        save_state(st)
        return 0

    lines, any_block = [], False
    for p in targets:
        try:
            graph, out, blocks, nwarn = check(p)
        except Exception as e:  # 검사기 오류는 알리기만 한다
            lines.append(f"[교차검수 오류] {os.path.basename(p)}: {e}")
            continue
        finally:
            try:
                st[p] = os.path.getmtime(p)
            except OSError:
                pass
        verdict = "통과" if not blocks else "차단 있음"
        lines.append(f"교차검수 {os.path.basename(p)} — 차단 {len(blocks)} · 경고 {nwarn} · 판정 {verdict}"
                     + ("" if graph else " (그래프 xlsx 없음: C4 생략)"))
        lines.append(f"  결과: {out}")
        for b in blocks[:MAX_SHOW]:
            lines.append(f"  - {b[1]} | {b[2]} | {b[3][:70]} | {b[4][:50]}")
        if len(blocks) > MAX_SHOW:
            lines.append(f"  … 외 {len(blocks) - MAX_SHOW}건은 CSV 참조")
        any_block |= bool(blocks)
    save_state(st)

    msg = "\n".join(lines)
    if any_block:
        msg += ("\n차단 지적마다 원문을 열어 검산하고, 실제 오류면 생성기(원본)를 고쳐 새 판으로 저장한다. "
                "검사기 오탐이면 고치지 말고 사용자에게 보고한다(report-crosscheck SKILL.md §5).")
        print(json.dumps({"decision": "block", "reason": msg}, ensure_ascii=False))
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"report_crosscheck_hook 오류(작업은 계속): {e}", file=sys.stderr)
        sys.exit(0)
