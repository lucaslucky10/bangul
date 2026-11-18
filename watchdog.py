"""멈춤 지킴이: 방울이의 화면 루프가 한동안 돌지 않으면 멈춘 것으로 보고 스스로 다시 켠다.

화면 루프(overlay의 프레임)가 돌 때마다 beat()를 부른다. 따로 도는 스레드가 1초마다 보고,
hang_after초 넘게 소식이 없으면
1. 그때 모든 스레드가 어디서 멈춰 있었는지 logs/hang.log에 남기고 (다음에 원인을 고칠 수 있게)
2. 새 방울이를 띄운 뒤(--after 내 PID: 내가 끝나기를 기다렸다가 켜진다) 이 프로세스를 바로 끝낸다.
컴퓨터가 잠들었다 깨어난 것(지킴이 스레드 자신도 한참 못 돈 것)은 멈춤으로 치지 않는다.
윈도우가 꺼지는 중이면 다시 켜지 않고 끝내기만 한다.
"""
import ctypes
import datetime
import faulthandler
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes

SM_SHUTTINGDOWN = 0x2000


def relaunch_command(app_dir, argv=None):
    """지금과 같은 방식(exe면 exe, 아니면 pythonw + main.py)·같은 옵션으로 다시 띄우는 명령.
    점검용 옵션(--test-hang)과 지난번 --after는 뺀다."""
    if getattr(sys, "frozen", False):
        base = [sys.executable]
    else:
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        base = [pyw if os.path.exists(pyw) else sys.executable, os.path.join(app_dir, "main.py")]
    args, skip = [], False
    for a in (sys.argv[1:] if argv is None else argv):
        if skip:
            skip = False
        elif a in ("--test-hang", "--after"):
            skip = True
        elif not a.startswith(("--test-hang=", "--after=")):
            args.append(a)
    return base + args


class Watchdog:
    def __init__(self, command, log_dir, hang_after=15.0, log=None):
        self.command = command          # 다시 띄울 명령 (끝에 --after PID를 붙인다)
        self.log_dir = log_dir
        self.hang_after = float(hang_after)
        self.log = log                  # 한 줄 기록 함수 (main.log_error)
        self._last = time.monotonic()
        self._stop = threading.Event()
        self._thread = None

    def beat(self):
        self._last = time.monotonic()

    def start(self):
        if self.hang_after > 0 and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="watchdog", daemon=True)
            self._thread.start()

    def stop(self):
        """꺼지기 시작할 때 부른다 (천천히 꺼지는 것을 멈춤으로 보지 않게)."""
        self._stop.set()

    def _run(self):
        prev, prev_wall = time.monotonic(), time.time()
        while not self._stop.wait(1.0):
            now, wall = time.monotonic(), time.time()
            if now - prev > 5.0 or wall - prev_wall > 5.0:
                self._last = now        # 나도 한참 못 돌았다: 컴퓨터가 잠들었다 깨어났다
            prev, prev_wall = now, wall
            if now - self._last > self.hang_after and not self._stop.is_set():
                self._hang(now - self._last)
                return

    def _dump(self, seconds):
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            path = os.path.join(self.log_dir, "hang.log")
            mode = "w" if os.path.exists(path) and os.path.getsize(path) > 500_000 else "a"
            with open(path, mode, encoding="utf-8") as f:
                f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] pid {os.getpid()}: "
                        f"화면 루프가 {seconds:.0f}초 동안 멈춰 있었다. 그때 각 스레드가 있던 곳:\n")
                f.flush()
                faulthandler.dump_traceback(file=f, all_threads=True)
                f.write("\n")
        except (OSError, ValueError):
            pass

    def _hang(self, seconds):
        self._dump(seconds)
        shutting_down = bool(ctypes.windll.user32.GetSystemMetrics(SM_SHUTTINGDOWN))
        if self.log:
            self.log(f"화면 루프가 {seconds:.0f}초 동안 멈춰서 " +
                     ("끝냈다 (윈도우가 꺼지는 중)" if shutting_down else "다시 켰다 (멈춘 곳은 logs\\hang.log)"))
        if not shutting_down:
            try:
                subprocess.Popen(self.command + ["--after", str(os.getpid())], close_fds=True,
                                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
            except OSError:
                pass
        # 멈춘 스레드를 기다리지 않고 바로 끝낸다 (ExitProcess는 멈춘 곳에 따라 같이 멈출 수 있다)
        _k32().TerminateProcess(wintypes.HANDLE(-1), 3)       # -1 = 이 프로세스


def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    return k


def wait_for_exit(pid, timeout=15.0):
    """그 프로세스가 끝날 때까지 기다린다 (이미 없으면 바로)."""
    k = _k32()
    h = k.OpenProcess(0x00100000, False, int(pid))     # SYNCHRONIZE
    if h:
        try:
            k.WaitForSingleObject(h, int(timeout * 1000))
        finally:
            k.CloseHandle(h)
