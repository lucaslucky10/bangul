"""윈도우 시작 시 자동 실행.

현재 사용자의 시작 프로그램 목록(레지스트리 HKCU\\...\\Run)에 값 하나를 넣고 뺀다.
관리자 권한이 필요 없고, 파일은 만들지 않는다.
"""
import os
import sys
import winreg

from config import app_dir

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Bangul"


def command():
    """지금 실행 중인 방식 그대로 다시 띄우는 명령. exe면 exe, 아니면 pythonw + main.py.
    --autostart: 이미 떠 있으면 끄지 않고, 바탕화면이 준비되면 커서 쪽으로 불러온다."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pyw}" "{os.path.join(app_dir(), "main.py")}" --autostart'


def registered(name=NAME):
    """등록된 명령, 없으면 None."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def set_enabled(on, name=NAME, cmd=None):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, cmd or command())
        else:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
