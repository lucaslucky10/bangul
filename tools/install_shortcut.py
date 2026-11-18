"""시작 메뉴에 단축키가 달린 '방울이' 바로가기를 만든다 (켜기·끄기 단축키).

Windows는 시작 메뉴나 바탕화면에 있는 바로가기의 단축키만 받아 준다. 그래서 바로가기
파일 하나(약 1KB)만 시작 메뉴에 두고, 아이콘과 프로그램은 모두 이 프로젝트 폴더에 있다.

    .venv\\Scripts\\python.exe tools\\install_shortcut.py           만들기 (config.json의 app.hotkey)
    .venv\\Scripts\\python.exe tools\\install_shortcut.py --exe     dist\\Bangul.exe를 띄우는 바로가기로
    .venv\\Scripts\\python.exe tools\\install_shortcut.py --remove  지우기

pythonw 방식은 끄는 데 1초 안쪽, exe 방식은 내부 파일을 풀어야 해서 3초쯤 걸린다.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from config import load_config  # noqa: E402

LINK_NAME = "방울이.lnk"


def start_menu_dir():
    import win32com.client
    return win32com.client.Dispatch("WScript.Shell").SpecialFolders("Programs")


def make_ico(path):
    from PySide6.QtWidgets import QApplication

    from render import make_icon

    app = QApplication.instance() or QApplication([])  # noqa: F841
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not make_icon(load_config(), 128).pixmap(128, 128).save(path, "ICO"):
        raise RuntimeError("아이콘을 저장하지 못했다")


def install(hotkey, use_exe=False):
    import win32com.client

    ico = os.path.join(ROOT, "assets", "bangul.ico")
    if not os.path.exists(ico):
        make_ico(ico)
    link = os.path.join(start_menu_dir(), LINK_NAME)
    sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(link)
    if use_exe:
        exe = os.path.join(ROOT, "dist", "Bangul.exe")
        if not os.path.exists(exe):
            raise SystemExit("dist\\Bangul.exe가 없다. 먼저 tools\\build_exe.py를 실행할 것")
        sc.TargetPath, sc.Arguments, sc.WorkingDirectory = exe, "", os.path.dirname(exe)
    else:
        pyw = os.path.join(ROOT, ".venv", "Scripts", "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        sc.TargetPath = pyw
        sc.Arguments = f'"{os.path.join(ROOT, "main.py")}"'
        sc.WorkingDirectory = ROOT
    sc.IconLocation = ico
    sc.Description = "방울이 데스크톱 펫 (켜져 있으면 끈다)"
    sc.Hotkey = hotkey.upper() if hotkey else ""
    sc.Save()
    print(f"바로가기: {link}\n대상: {sc.TargetPath} {sc.Arguments}\n단축키: {sc.Hotkey or '(없음)'}")


def remove():
    link = os.path.join(start_menu_dir(), LINK_NAME)
    if os.path.exists(link):
        os.remove(link)
        print(f"지웠다: {link}")
    else:
        print("바로가기가 없다")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--exe", action="store_true", help="dist\\Bangul.exe를 띄운다")
    a = ap.parse_args()
    remove() if a.remove else install(load_config()["app"]["hotkey"], a.exe)
