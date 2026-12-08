#!/usr/bin/env python3
"""자동 실행 훅 시험 (가상 HOME·가상 보고서 hwpx).

1) install_hook.py 설치 → settings.json 항목 1개, 다시 설치해도 1개(중복 없음), 기존 설정 보존
2) Bash 뒤: 새로 저장된 오류 보고서 hwpx → decision=block, CSV 생성
3) 같은 파일을 바꾸지 않고 다시 Bash → 검사 안 함(출력 없음)
4) Write로 깨끗한 보고서 저장 → 통과 알림(additionalContext)
5) 대상이 아닌 파일·_구판 폴더는 무시
6) --remove → 항목 제거, 다른 훅 보존
사용: python3 tests/test_hook.py
"""
import json, os, subprocess, sys, tempfile, zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from test_mutation import CLEAN, GRAPH, write_graph  # noqa: E402

NS = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"'


def make_hwpx(path, text):
    """본문 줄은 문단으로, 「표」 캡션 뒤 숫자 행은 hp:tbl 행으로 넣는다."""
    parts = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        toks = line.split()
        if len(toks) >= 3 and toks[1].startswith("(") and all(t.replace(".", "").isdigit() for t in toks[2:]):
            cells = "".join(f"<hp:tc><hp:subList><hp:p><hp:run><hp:t>{escape(t)}</hp:t></hp:run></hp:p></hp:subList></hp:tc>" for t in toks)
            parts.append(f"<hp:p><hp:run><hp:tbl><hp:tr>{cells}</hp:tr></hp:tbl></hp:run></hp:p>")
        else:
            parts.append(f"<hp:p><hp:run><hp:t>{escape(line)}</hp:t></hp:run></hp:p>")
    xml = f'<?xml version="1.0" encoding="UTF-8"?><hs:sec {NS}>' + "".join(parts) + "</hs:sec>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml", xml)


def run_hook(home, payload):
    env = {**os.environ, "HOME": home, "USERPROFILE": home,
           "CROSSCHECK_SKILL_DIR": os.path.join(SKILL, "scripts")}
    hook = os.path.join(home, ".claude", "hooks", "report_crosscheck_hook.py")
    r = subprocess.run([sys.executable, hook], input=json.dumps(payload), capture_output=True,
                       text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else None


def main():
    ok = True

    def check(cond, msg):
        nonlocal ok
        ok &= bool(cond)
        print(("[통과] " if cond else "[실패] ") + msg)

    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as work:
        env = {**os.environ, "HOME": home, "USERPROFILE": home}
        os.makedirs(os.path.join(home, ".claude"))
        settings = os.path.join(home, ".claude", "settings.json")
        other = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo other"}]}
        json.dump({"model": "x", "hooks": {"PostToolUse": [other]}}, open(settings, "w"))
        inst = os.path.join(SKILL, "hooks", "install_hook.py")
        for _ in range(2):
            subprocess.run([sys.executable, inst], env=env, check=True, capture_output=True)
        cfg = json.load(open(settings))
        mine = [g for g in cfg["hooks"]["PostToolUse"] if any("report_crosscheck_hook" in h["command"] for h in g["hooks"])]
        check(len(mine) == 1 and cfg.get("model") == "x" and other in cfg["hooks"]["PostToolUse"],
              "설치 2회 → 훅 항목 1개, 기존 설정·다른 훅 보존")

        write_graph(os.path.join(work, "그래프_가상조사_v1.xlsx"), GRAPH)
        bad = CLEAN.replace("10.0%p 낮게", "8.0%p 낮게", 1)
        rpt = os.path.join(work, "결과보고서_가상조사_v2.hwpx")
        make_hwpx(rpt, bad)
        out = run_hook(home, {"tool_name": "Bash", "tool_input": {"command": "python s10.py"}, "cwd": work})
        csvp = os.path.join(work, "_교차검수", "교차검수_결과보고서_가상조사_v2.csv")
        check(out and out.get("decision") == "block" and "C1" in out.get("reason", ""), "Bash 뒤 새 오류 판 → 차단 알림(C1)")
        check(os.path.exists(csvp), "결과 CSV 생성: _교차검수/")

        out2 = run_hook(home, {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": work})
        check(out2 is None, "바뀌지 않은 판은 다시 검사하지 않음")

        good = os.path.join(work, "결과보고서_가상조사_v3.hwpx")
        make_hwpx(good, CLEAN)
        out3 = run_hook(home, {"tool_name": "Write", "tool_input": {"file_path": good}, "cwd": work})
        ctx = (out3 or {}).get("hookSpecificOutput", {}).get("additionalContext", "")
        check(out3 and "decision" not in out3 and "차단 0" in ctx, "Write로 깨끗한 판 저장 → 통과 알림")

        os.makedirs(os.path.join(work, "_구판"))
        make_hwpx(os.path.join(work, "_구판", "결과보고서_가상조사_v1.hwpx"), bad)
        make_hwpx(os.path.join(work, "조사표_v1.hwpx"), bad)
        out4 = run_hook(home, {"tool_name": "Bash", "tool_input": {"command": "mv"}, "cwd": work})
        check(out4 is None, "_구판 폴더·대상 아닌 파일 무시")

        subprocess.run([sys.executable, inst, "--remove"], env=env, check=True, capture_output=True)
        cfg = json.load(open(settings))
        left = [h["command"] for g in cfg["hooks"].get("PostToolUse", []) for h in g["hooks"]]
        check(left == ["echo other"], "--remove → 교차검수 훅만 제거")
    print("\n결과:", "모두 통과" if ok else "실패 있음")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
