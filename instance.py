"""한 번에 하나만 실행한다 (같은 단축키로 켜기·끄기).

떠 있는 방울이는 뮤텍스를 소유하고, 꺼지기 시작하는 순간 놓는다(천천히 꺼지는 중이어도 다시 켜는
쪽을 막지 않게). 새로 실행된 쪽은 한 번에 하나씩 차례로(handoff 뮤텍스) 아래를 한다.
- 비어 있으면: 켜진다 (앞사람이 방금 껐어도 마찬가지 → 끄고 곧바로 켜면 켜진다)
- 떠 있는 방울이가 1초도 안 된 새것이면: 같은 키가 두 번 실행된 것으로 보고 그냥 끝난다
- 아니면: 끄라고 신호를 보내고 정말 꺼질 때까지 기다린다 → 끄기 완료
- 3초 안에 안 꺼지면: 멈춘 것으로 보고 강제로 끝낸 뒤 대신 켜진다
PySide6를 불러오기 전에 쓰도록 가벼운 모듈만 쓴다.
"""
import mmap
import os
import struct
import time

import pywintypes
import win32api
import win32con
import win32event
import winerror

NAME = "Local\\BangulDesktopPet"
DUPLICATE = 1.0        # 떠 있는 방울이가 켜진 지 이 시간(초) 안에 또 실행되면 같은 키가 두 번 실행된 것
HANDOFF_TIMEOUT = 3.0  # 끄라고 한 뒤 이 시간 안에 안 꺼지면 멈춘 것으로 본다
_OWNED = (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED)


def running():
    """방울이가 (pythonw로든 exe로든) 떠 있는가. 점검 도구가 사용자의 방울이를 끄지 않도록 쓴다."""
    try:
        h = win32event.OpenMutex(win32con.SYNCHRONIZE, False, NAME + ".lock")
    except pywintypes.error:
        return False
    try:   # 소유자가 없으면(꺼지는 중) 떠 있지 않은 것으로 본다
        if win32event.WaitForSingleObject(h, 0) in _OWNED:
            win32event.ReleaseMutex(h)
            return False
        return True
    finally:
        win32api.CloseHandle(h)


class Instance:
    def __init__(self):
        self.started = time.time()
        self._mutex = win32event.CreateMutex(None, True, NAME + ".lock")
        existed = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
        # 자동 리셋 이벤트: 끄라는 신호
        self._quit = win32event.CreateEvent(None, False, False, NAME + ".quit")
        self._info = mmap.mmap(-1, 16, tagname=NAME + ".info")    # 떠 있는 방울이의 PID, 켜진 시각
        self.primary = False
        if not existed or win32event.WaitForSingleObject(self._mutex, 0) in _OWNED:
            self._own()

    def _own(self):
        self.primary = True
        win32event.ResetEvent(self._quit)       # 지난번에 남은 신호는 버린다
        self._info.seek(0)
        self._info.write(struct.pack("<qd", os.getpid(), self.started))

    def _owner(self):
        self._info.seek(0)
        return struct.unpack("<qd", self._info.read(16))

    # ---- 떠 있는 방울이 쪽 ----
    def quit_requested(self):
        return win32event.WaitForSingleObject(self._quit, 0) == win32event.WAIT_OBJECT_0

    def release(self):
        """꺼지기 시작할 때 부른다. 다시 켜는 쪽이 기다리지 않게 바로 뮤텍스를 놓는다."""
        if self.primary:
            self.primary = False
            try:
                win32event.ReleaseMutex(self._mutex)
            except pywintypes.error:
                pass

    # ---- 새로 실행된 쪽 ----
    def turn_off_other(self, timeout=HANDOFF_TIMEOUT):
        """'on'(비어 있어서 켬), 'dup'(같은 키가 두 번), 'off'(꺼짐), 'replaced'(멈춰 있어서 정리하고 켬)."""
        lock = win32event.CreateMutex(None, False, NAME + ".handoff")
        win32event.WaitForSingleObject(lock, 15000)
        try:
            if win32event.WaitForSingleObject(self._mutex, 0) in _OWNED:
                self._own()
                return "on"
            pid, started = self._owner()
            if not started or self.started - started < DUPLICATE:
                return "dup"
            win32event.SetEvent(self._quit)
            if win32event.WaitForSingleObject(self._mutex, int(timeout * 1000)) in _OWNED:
                win32event.ReleaseMutex(self._mutex)
                return "off"
            # 대답이 없다: 멈춘 방울이를 끝내고 대신 켠다
            win32event.ResetEvent(self._quit)
            if pid and pid != os.getpid():
                try:
                    h = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, pid)
                    win32api.TerminateProcess(h, 1)
                    win32event.WaitForSingleObject(h, 3000)
                    win32api.CloseHandle(h)
                except pywintypes.error:
                    pass
            if win32event.WaitForSingleObject(self._mutex, 3000) in _OWNED:
                self._own()
                return "replaced"
            return "dup"
        finally:
            win32event.ReleaseMutex(lock)
            win32api.CloseHandle(lock)
