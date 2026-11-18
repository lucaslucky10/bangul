"""실제 바탕화면에서 1~3단계를 자동 점검한다.

테스트 창을 띄우고 방울이를 그 위에 떨어뜨린 뒤, 창을 옮기고 최소화하면서
debug 기록(logs/live.jsonl)을 읽어 확인한다. 마우스는 건드리지 않는다.

    .venv\\Scripts\\python.exe tools\\live_check.py
"""
import ctypes
import json
import os
import subprocess
import sys
import time

import win32con
import win32gui
import win32process

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.test_window import TITLE  # noqa: E402

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # 물리 픽셀로 받는다
PY = sys.executable
LOG = os.path.join(ROOT, "logs", "live.jsonl")
results = []


def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"[{'통과' if ok else '실패'}] {name}  {detail}")


def last_record():
    with open(LOG, encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip()]
    return json.loads(lines[-1])


def wait_for(pred, timeout):
    end = time.time() + timeout
    while time.time() < end:
        try:
            rec = last_record()
            if pred(rec):
                return rec
        except (OSError, ValueError, IndexError):
            pass
        time.sleep(0.1)
    return last_record()


def frame_rect(hwnd):
    r = ctypes.wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
    return r.left, r.top, r.right, r.bottom


def real_pid(proc):
    """venv의 python.exe는 진짜 인터프리터를 자식으로 띄운다. 그 자식 pid를 찾는다."""
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command",
         f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={proc.pid}').ProcessId"], text=True)
    kids = [int(v) for v in out.split()]
    return kids[0] if kids else proc.pid


def cpu_seconds(pid):
    import win32api
    hp = win32api.OpenProcess(0x1000, False, pid)
    t = win32process.GetProcessTimes(hp)
    win32api.CloseHandle(hp)
    return (t["KernelTime"] + t["UserTime"]) / 1e7


def main():
    import ctypes.wintypes  # noqa: F401
    win_proc = subprocess.Popen([PY, os.path.join(ROOT, "tools", "test_window.py"), "300", "380", "640", "300"])
    pet_proc = None
    try:
        hwnd = 0
        for _ in range(100):
            hwnd = win32gui.FindWindow(None, TITLE)
            if hwnd:
                break
            time.sleep(0.1)
        assert hwnd, "테스트 창을 찾지 못했다"
        time.sleep(0.5)
        dpr = ctypes.windll.user32.GetDpiForWindow(hwnd) / 96.0
        l, t, r, b = frame_rect(hwnd)
        print(f"테스트 창 hwnd={hwnd} 물리 {l},{t},{r},{b}  배율 {dpr}")
        sx, sy = (l + r) / 2 / dpr, t / dpr - 220

        # 창을 따라가는 거리만 재려고 스스로 걷지는 않게 한다
        cfg_path = os.path.join(ROOT, "logs", "live_config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({"behavior": {"weights": {"idle": 1.0, "walk": 0.0, "sit": 0.0, "jump": 0.0},
                                    "notice_speed": 1e9, "sleep_after": 1e9, "night_hours": [0, 0]},
                       "reactions": {"enabled": False}}, f)
        pet_proc = subprocess.Popen([PY, os.path.join(ROOT, "main.py"), "--allow-multiple",
                                     "--debug", LOG, "--config", cfg_path,
                                     "--spawn", f"{sx:.0f},{sy:.0f}"])
        time.sleep(1.0)

        # 1. 창 윗변 착지
        rec = wait_for(lambda r: r["pet"]["ground"] == hwnd, 6)
        pet = rec["pet"]
        check("창 목록에 테스트 창 윗변이 잡힌다", any(p[0] == hwnd for p in rec["platforms"]),
              f"창 윗변 {len(rec['platforms'])}개")
        check("테스트 창 윗변에 착지", pet["ground"] == hwnd,
              f"ground={pet['ground']} y+r={pet['y'] + 34:.1f} 창 윗변={t / dpr:.1f}")
        rec = wait_for(lambda r: r["fast"] is False, 5)
        check("가만히 있으면 갱신 주기를 낮춘다", rec["fast"] is False)

        # 2. 클릭 통과: 방울이가 없는 창 위 지점은 테스트 창이 받아야 한다
        px, py = int(l + 60), int((t + b) / 2)
        under = win32gui.GetAncestor(win32gui.WindowFromPoint((px, py)), win32con.GA_ROOT)
        check("방울이 밖 클릭은 아래 창으로 통과", under == hwnd, f"WindowFromPoint → {under}")
        check("오버레이 WS_EX_TRANSPARENT 켜짐", rec["transparent"] is True)

        # 3. CPU (가만히 있을 때)
        pid = real_pid(pet_proc)
        c0, w0 = cpu_seconds(pid), time.time()
        time.sleep(5)
        c1, w1 = cpu_seconds(pid), time.time()
        ncpu = os.cpu_count()
        core = (c1 - c0) / (w1 - w0) * 100
        check("가만히 있을 때 CPU 3% 이하 (전체 기준)", core / ncpu <= 3.0,
              f"한 코어 기준 {core:.1f}%, 전체({ncpu}코어) 기준 {core / ncpu:.2f}%")

        # 4. 창을 옮기면 따라간다 (1초에 오른쪽 240px, 위로 60px 물리 픽셀)
        x_before = last_record()["pet"]["x"]
        win_w, win_h = r - l, b - t
        wl, wt, _, _ = win32gui.GetWindowRect(hwnd)
        c0, w0 = cpu_seconds(pid), time.time()
        for i in range(1, 31):
            win32gui.SetWindowPos(hwnd, 0, wl + 8 * i, wt - 2 * i, 0, 0,
                                  win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
            time.sleep(1 / 30)
        c1, w1 = cpu_seconds(pid), time.time()
        time.sleep(0.4)
        rec = last_record()
        pet = rec["pet"]
        l2, t2, _, _ = frame_rect(hwnd)
        moved = pet["x"] - x_before
        check("창을 끌면 같이 움직인다", pet["ground"] == hwnd and abs(moved - 240 / dpr) < 12,
              f"방울이 {moved:.1f}px, 창 {240 / dpr:.1f}px (논리)")
        check("올라간 창 윗변에 붙어 있다", abs(pet["y"] + 34 - t2 / dpr) < 1.5,
              f"y+r={pet['y'] + 34:.1f} 창 윗변={t2 / dpr:.1f}")
        print(f"   (창을 옮기는 동안 CPU 전체 기준 {(c1 - c0) / (w1 - w0) * 100 / ncpu:.2f}%)")

        # 5. 최소화하면 떨어진다
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        rec = wait_for(lambda r: r["pet"]["ground"] == "floor", 5)
        pet = rec["pet"]
        check("창을 최소화하면 바닥(작업표시줄 윗변)으로 떨어진다", pet["ground"] == "floor",
              f"y+r={pet['y'] + 34:.1f} 바닥={rec['world'][3]}")
    finally:
        for p in (pet_proc, win_proc):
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
