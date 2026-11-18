"""켜기·끄기(단일 실행)와 걸어 다닐 때 CPU를 점검한다.

    .venv\\Scripts\\python.exe tools\\toggle_check.py [바로가기.lnk]

바로가기를 주면 그 바로가기를 두 번 실행해서(단축키를 누른 것과 같은 경로) 켜지고 꺼지는지 본다.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.live_check import cpu_seconds  # noqa: E402


def pets_running():
    """main.py를 실행 중인 파이썬 프로세스 pid 목록 (진짜 인터프리터만)."""
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*Bangul*main.py*' "
         "-and $_.CommandLine -notlike '*--allow-multiple*' } | "
         "ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId)\" }"], text=True)
    rows = [tuple(map(int, ln.split())) for ln in out.split("\n") if ln.strip()]
    pids = {p for p, _ in rows}
    return sorted(p for p, parent in rows if parent in pids) or sorted(pids)


def wait(pred, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.2)
    return False


def main():
    ok = True
    from instance import running
    if running() or pets_running():
        print("방울이가 이미 실행 중이라 점검하지 않는다 (점검하면 그 방울이가 꺼진다). 끄고 다시 할 것")
        return 2
    launch = ([sys.executable, os.path.join(ROOT, "main.py")] if len(sys.argv) < 2
              else None)

    def start():
        if launch:
            subprocess.Popen(launch)
        else:
            os.startfile(sys.argv[1])

    start()
    up = wait(lambda: pets_running(), 10)
    print(f"[{'통과' if up else '실패'}] 첫 실행으로 켜진다")
    ok &= up
    time.sleep(6)   # 떨어져서 걷기 시작할 시간

    pid = pets_running()[0]
    c0, w0 = cpu_seconds(pid), time.time()
    time.sleep(10)
    c1, w1 = cpu_seconds(pid), time.time()
    total = (c1 - c0) / (w1 - w0) * 100 / os.cpu_count()
    print(f"[{'통과' if total <= 3 else '실패'}] 10초 동안(착지 후 대기·걷기) CPU 전체 기준 {total:.2f}%")
    ok &= total <= 3

    t0 = time.time()
    start()
    down = wait(lambda: not pets_running(), 10)
    print(f"[{'통과' if down else '실패'}] 다시 실행하면 꺼진다 ({time.time() - t0:.1f}초)")
    ok &= down
    time.sleep(1)
    left = pets_running()
    print(f"[{'통과' if not left else '실패'}] 남은 프로세스 없음 {left}")
    ok &= not left
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
