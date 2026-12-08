#!/usr/bin/env python3
"""교차검수 자동 실행 훅 설치·제거.

- 훅 파일을 ~/.claude/hooks/ 로 복사한다.
- ~/.claude/settings.json 에 PostToolUse 항목을 더한다. 바꾸기 전에 settings.json.bak-<시각> 으로 백업한다.
- 같은 훅이 이미 있으면 경로만 새로 맞추고 중복으로 넣지 않는다.
사용: python install_hook.py            설치
      python install_hook.py --remove   제거(백업 후 항목만 뺌, 훅 파일은 남김)
"""
import json, os, shutil, sys, time

HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude")
SETTINGS = os.path.join(CLAUDE, "settings.json")
HOOK_NAME = "report_crosscheck_hook.py"
MARK = HOOK_NAME
MATCHER = "Write|Edit|MultiEdit|Bash|PowerShell"


def has_git_bash():
    if shutil.which("bash"):
        return True
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")):
        if base and os.path.exists(os.path.join(base, "Git", "bin", "bash.exe")):
            return True
    return False


def load():
    if not os.path.exists(SETTINGS):
        return {}
    with open(SETTINGS, encoding="utf-8") as fh:
        return json.load(fh)


def backup():
    if os.path.exists(SETTINGS):
        dst = SETTINGS + ".bak-" + time.strftime("%Y%m%d_%H%M%S")
        shutil.copy2(SETTINGS, dst)
        return dst
    return None


def strip(cfg):
    post = cfg.get("hooks", {}).get("PostToolUse", [])
    keep = []
    for grp in post:
        hs = [h for h in grp.get("hooks", []) if MARK not in h.get("command", "")]
        if hs:
            keep.append({**grp, "hooks": hs})
    if "hooks" in cfg:
        if keep:
            cfg["hooks"]["PostToolUse"] = keep
        else:
            cfg["hooks"].pop("PostToolUse", None)
    return cfg


def main():
    remove = "--remove" in sys.argv
    cfg = load()
    bak = backup()
    cfg = strip(cfg)
    if not remove:
        os.makedirs(os.path.join(CLAUDE, "hooks"), exist_ok=True)
        dst = os.path.join(CLAUDE, "hooks", HOOK_NAME)
        shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), HOOK_NAME), dst)
        py = sys.executable.replace("\\", "/")
        hook = dst.replace(chr(92), "/")
        entry = {"type": "command", "timeout": 120}
        if os.name == "nt" and not has_git_bash():
            # Git Bash가 없으면 Claude Code가 PowerShell로 훅을 돌린다 → 호출 연산자(&) 필요
            entry.update(shell="powershell", command=f"& '{py}' '{hook}'")
        else:
            entry["command"] = f'"{py}" "{hook}"'
        cmd = entry["command"]
        cfg.setdefault("hooks", {}).setdefault("PostToolUse", []).append({"matcher": MATCHER, "hooks": [entry]})
    os.makedirs(CLAUDE, exist_ok=True)
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS)
    print(("제거" if remove else "설치") + " 완료:", SETTINGS)
    if bak:
        print("백업:", bak)
    if not remove:
        print("명령:", cmd)
        skill = os.path.join(CLAUDE, "skills", "report-crosscheck", "scripts", "crosscheck.py")
        if not os.path.exists(skill):
            print("주의: 스킬이 아직 없습니다 →", skill, "(report-crosscheck.zip을 먼저 풀어 넣으십시오)")
        print("Claude Code를 다시 시작하거나 /hooks 에서 확인하십시오.")


if __name__ == "__main__":
    main()
