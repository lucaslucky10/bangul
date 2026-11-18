"""켜기·끄기가 어떤 상황에서도 확실한지 점검한다 (바로가기와 같은 pythonw + main.py 실행).

    .venv\\Scripts\\python.exe tools\\launch_check.py

1. 꺼진 상태에서 켜면 2초 안에 뜨고, 화면 안에서 움직인다
2. 다시 실행하면 꺼진다
3. 끄고 곧바로(0~1초 뒤) 다시 켜도 확실히 다시 뜬다
4. 한 번 누른 키가 두 번 실행돼도(0.1초 간격) 하나만 떠 있다
5. 멈춰 버린 방울이가 남아 있어도, 켜면 그걸 정리하고 새로 뜬다
방울이가 이미 떠 있으면 점검하지 않는다 (그 방울이를 끄게 되므로).
"""
import json
import mmap
import os
import struct
import subprocess
import sys
import time

import win32con
import win32gui
import win32process

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from instance import NAME, running  # noqa: E402

PYW = os.path.join(ROOT, ".venv", "Scripts", "pythonw.exe")
MAIN = os.path.join(ROOT, "main.py")
LOG = os.path.join(ROOT, "logs", "launch.jsonl")
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"[{'통과' if ok else '실패'}] {name}  {detail}")


def launch(*extra):
    """바로가기와 같은 방식으로 띄운다 (기록을 남기도록 --debug만 더한다)."""
    return subprocess.Popen([PYW, MAIN, "--debug", LOG, *extra], cwd=ROOT)


def owner_pid():
    m = mmap.mmap(-1, 16, tagname=NAME + ".info")
    m.seek(0)
    return struct.unpack("<qd", m.read(16))[0]


def bangul_pids():
    """떠 있는 방울이 프로세스. venv의 pythonw는 실행기와 실제 프로세스가 짝으로 뜨므로 실제 쪽만 센다."""
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*Bangul*main.py*' -and "
         "$_.CommandLine -notlike '*--allow-multiple*' -and $_.Name -eq 'pythonw.exe' } | "
         "ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId)\" }"], text=True)
    rows = [tuple(map(int, ln.split())) for ln in out.splitlines() if ln.strip()]
    pids = {p for p, _ in rows}
    launchers = {parent for _, parent in rows if parent in pids}
    return sorted(pids - launchers)


def responsive(pid, timeout_ms=1500):
    """그 프로세스의 창이 메시지에 대답하는가 (멈춰 있지 않은가)."""
    hwnds = []
    win32gui.EnumWindows(lambda h, _: hwnds.append(h) if win32process.GetWindowThreadProcessId(h)[1] == pid else None,
                         None)
    for h in hwnds:
        try:
            win32gui.SendMessageTimeout(h, win32con.WM_NULL, 0, 0, win32con.SMTO_ABORTIFHUNG, timeout_ms)
            return True
        except Exception:
            continue
    return False


def moving_on_screen(wait=2.5):
    """기록이 계속 쌓이고, 방울이가 화면 안에 있는가."""
    def last():
        try:
            with open(LOG, encoding="utf-8") as f:
                lines = [ln for ln in f if ln.strip()]
            return json.loads(lines[-1]) if lines else None
        except (OSError, ValueError):
            return None
    a = last()
    time.sleep(wait)
    b = last()
    if not a or not b or b["t"] <= a["t"]:
        return False, "기록이 멈춤"
    l, t, r, fl = b["world"]
    x, y = b["pet"]["x"], b["pet"]["y"]
    return l <= x <= r and t - 100 <= y <= fl, f"위치 ({x:.0f}, {y:.0f}), 상태 {b['pet']['state']}"


def wait(cond, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return cond()


def alive_one():
    pid = owner_pid()
    return running() and pid and responsive(pid)


def turn_off():
    if running():
        launch()
        wait(lambda: not running(), 6)
    wait(lambda: not bangul_pids(), 6)


def main():
    if running():
        print("방울이가 이미 떠 있어서 점검하지 않는다 (점검하면 그 방울이가 꺼진다). 끄고 다시 할 것")
        return 2
    try:
        # 1. 켜기
        t0 = time.time()
        launch()
        up = wait(alive_one, 4)
        check("꺼진 상태에서 켜면 뜬다", up, f"{time.time() - t0:.1f}초")
        ok, detail = moving_on_screen()
        check("화면 안에서 움직인다", ok, detail)

        # 2. 끄기
        t0 = time.time()
        launch()
        down = wait(lambda: not running(), 4) and wait(lambda: not bangul_pids(), 4)
        check("다시 실행하면 꺼진다", down, f"{time.time() - t0:.1f}초")

        # 3. 끄고 곧바로 다시 켜기
        for gap in (0.0, 0.3, 1.0):
            launch()
            wait(alive_one, 4)
            time.sleep(1.2)                       # 켜진 직후 남겠다는 시간(0.8초)을 지나서
            launch()                              # 끄기
            time.sleep(gap)
            t0 = time.time()
            launch()                              # 곧바로 켜기
            up = wait(lambda: alive_one() and len(bangul_pids()) == 1, 6)
            time.sleep(1.5)
            ok = up and alive_one()
            check(f"끄고 {gap}초 뒤 켜도 뜬다", ok, f"{time.time() - t0:.1f}초, 프로세스 {bangul_pids()}")
            turn_off()

        # 4. 한 번 누른 키가 두 번 실행됨
        launch()
        time.sleep(0.1)
        launch()
        time.sleep(4)
        check("두 번 연달아 실행돼도 하나만 떠 있다", alive_one() and len(bangul_pids()) == 1,
              f"프로세스 {bangul_pids()}")
        turn_off()

        # 5. 멈춘 방울이
        launch("--test-hang", "1.5")
        wait(alive_one, 4)
        hung = owner_pid()
        time.sleep(2.5)
        frozen = not responsive(hung, 800)
        check("(준비) 멈춘 방울이를 흉내 냄", frozen, f"pid {hung}")
        t0 = time.time()
        launch()
        up = wait(lambda: alive_one() and owner_pid() != hung, 9)
        gone = wait(lambda: hung not in bangul_pids(), 3)
        check("멈춘 방울이가 있어도 켜면 정리하고 새로 뜬다", up and gone,
              f"{time.time() - t0:.1f}초, 새 pid {owner_pid()}")
        ok, detail = moving_on_screen()
        check("새로 뜬 방울이가 움직인다", ok, detail)
        with open(os.path.join(ROOT, "logs", "error.log"), encoding="utf-8") as f:
            check("error.log에 정리한 일이 남는다", "멈춰 있던 방울이를 정리" in f.read()[-2000:])
    finally:
        turn_off()
        for pid in bangul_pids():                 # 혹시 남은 것 정리
            subprocess.call(["taskkill", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL)
    print(f"\n{sum(results)}/{len(results)} 통과")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
