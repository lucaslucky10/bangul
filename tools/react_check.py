"""실제 바탕화면에서 맥락 반응이 이어지는지 점검한다 (4단계).

1. 방울이가 읽은 활성 창(프로세스·제목)이 실제 활성 창과 같은지
2. 시험용 규칙(테스트 창 제목 → typing)을 걸고 테스트 창이 활성화되면 키보드를 꺼내는지

사용 중인 프로그램은 건드리지 않는다. Windows가 테스트 창에 포커스를 넘겨주지 않으면
2번은 '확인 못함'으로 남긴다.

    .venv\\Scripts\\python.exe tools\\react_check.py
"""
import json
import os
import subprocess
import sys
import time

import win32api
import win32gui
import win32process

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import DEFAULTS  # noqa: E402
from tools.live_check import check, last_record, results, wait_for  # noqa: E402
import tools.live_check as lc  # noqa: E402

TITLE = "BangulReactTest"
LOG = os.path.join(ROOT, "logs", "react.jsonl")


def foreground():
    hwnd = win32gui.GetForegroundWindow()
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    h = win32api.OpenProcess(0x1000, False, pid)
    try:
        name = win32process.GetModuleFileNameEx(h, 0).rsplit("\\", 1)[-1]
    finally:
        win32api.CloseHandle(h)
    return name, win32gui.GetWindowText(hwnd)


def main():
    lc.LOG = LOG
    cfg_path = os.path.join(ROOT, "logs", "react_config.json")
    rules = [{"process": ["python.exe", "pythonw.exe"], "title": TITLE, "reaction": "typing"}]
    rules += DEFAULTS["reactions"]["rules"]
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump({"reactions": {"rules": rules},
                   "behavior": {"notice_speed": 1e9, "sleep_after": 1e9, "night_hours": [0, 0],
                                "weights": {"idle": 1.0, "walk": 0.0, "sit": 0.0, "jump": 0.0}}}, f)
    pet = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py"), "--allow-multiple",
                            "--debug", LOG, "--config", cfg_path])
    win = None
    try:
        time.sleep(4)
        mine = foreground()
        rec = wait_for(lambda r: tuple(r["context"]) == mine, 3)
        check("방울이가 읽은 활성 창 = 실제 활성 창", tuple(rec["context"]) == mine,
              f"{rec['context'][0]} / {rec['context'][1][:40]}")
        expect = None
        for r in DEFAULTS["reactions"]["rules"]:
            procs = {p.lower() for p in r["process"]}
            if mine[0].lower() in procs and r.get("title", "").lower() in mine[1].lower():
                expect = r["reaction"]
                break
        check("지금 활성 창에 맞는 반응", rec["pet"]["reaction"] == expect,
              f"반응={rec['pet']['reaction']} (기대 {expect})")

        win = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "test_window.py"),
                                "900", "200", "420", "220", TITLE])
        end = time.time() + 6
        while time.time() < end and TITLE not in foreground()[1]:
            time.sleep(0.2)
        if TITLE not in foreground()[1]:
            print("[확인 못함] Windows가 테스트 창에 포커스를 넘겨주지 않았다")
        else:
            rec = wait_for(lambda r: r["pet"]["activity"] == "typing", 6)
            check("테스트 창이 활성화되면 타자 반응", rec["pet"]["activity"] == "typing",
                  f"반응={rec['pet']['reaction']} 상태={rec['pet']['state']} 소품={rec['pet']['activity']}")
    finally:
        for p in (win, pet):
            if p:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
    fails = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(fails)}/{len(results)} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
