"""시작 메뉴의 '방울이' 바로가기 (켜기·끄기 단축키).

Windows는 시작 메뉴나 바탕화면에 있는 바로가기의 단축키만 받아 준다. 그래서 exe로 실행하면
시작 메뉴에 바로가기 하나를 만들어 두고, exe를 옮겼거나 단축키를 바꿨으면 고친다.
"""
import os

LINK_NAME = "방울이.lnk"


def start_menu_dir():
    import win32com.client
    return win32com.client.Dispatch("WScript.Shell").SpecialFolders("Programs")


def link_path():
    return os.path.join(start_menu_dir(), LINK_NAME)


def ensure(exe, hotkey, icon=None):
    """바로가기가 exe를 가리키게 한다. 'new'(새로 만듦) | 'fixed'(고침) | 'ok'(그대로)."""
    import win32com.client
    link = link_path()
    shell = win32com.client.Dispatch("WScript.Shell")
    existed = os.path.exists(link)
    sc = shell.CreateShortcut(link)
    want_key = (hotkey or "").upper()
    def keys(s):          # 'Alt+Ctrl+B'와 'CTRL+ALT+B'는 같은 키
        return {k.strip().upper().replace("CONTROL", "CTRL") for k in (s or "").split("+") if k.strip()}
    if existed and os.path.normcase(sc.TargetPath or "") == os.path.normcase(exe) and keys(sc.Hotkey) == keys(want_key):
        return "ok"
    sc.TargetPath = exe
    sc.Arguments = ""
    sc.WorkingDirectory = os.path.dirname(exe)
    sc.IconLocation = icon or f"{exe},0"
    sc.Description = "방울이 데스크톱 펫 (켜져 있으면 끈다)"
    sc.Hotkey = want_key
    sc.Save()
    return "fixed" if existed else "new"


def remove():
    link = link_path()
    if os.path.exists(link):
        os.remove(link)
        return True
    return False
