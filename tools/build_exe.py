"""PyInstaller로 dist\\Bangul.exe 하나를 만든다 (배포용: 파이썬 없는 어느 윈도우 PC에서나 실행된다).

    python -m pip install -r requirements.txt pyinstaller
    python tools\\build_exe.py

빌드 임시 파일·PyInstaller 캐시는 build\\ 아래에 둔다. 만든 exe는 실행할 때 내부 파일을 그 PC의 임시 폴더에
풀었다가 끄면 지우고, 설정·일정·기록은 %LOCALAPPDATA%\\Bangul에 둔다.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
DIST = os.path.join(ROOT, "dist")


def uia_modules():
    """브라우저 주소를 읽는 UI 자동화 래퍼를 미리 만들어 exe에 넣는다 (실행하는 PC에서 만들지 않게)."""
    import comtypes.client
    comtypes.client.GetModule("UIAutomationCore.dll")
    import comtypes.gen
    names = []
    for f in os.listdir(os.path.dirname(comtypes.gen.__file__)):
        if f.endswith(".py") and f != "__init__.py":
            names.append("comtypes.gen." + f[:-3])
    return names


def main():
    tmp = os.path.join(BUILD, "tmp")
    os.makedirs(tmp, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = tmp
    os.environ["PYINSTALLER_CONFIG_DIR"] = os.path.join(BUILD, "pyinstaller-config")

    hidden = []
    for name in uia_modules():
        hidden += ["--hidden-import", name]

    import PyInstaller.__main__
    PyInstaller.__main__.run([
        os.path.join(ROOT, "main.py"),
        "--name", "Bangul",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--icon", os.path.join(ROOT, "assets", "bangul.ico"),
        "--version-file", os.path.join(ROOT, "assets", "version.txt"),
        "--distpath", DIST,
        "--workpath", os.path.join(BUILD, "work"),
        "--specpath", BUILD,
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        *hidden,
        "--log-level", "WARN",
    ])
    exe = os.path.join(DIST, "Bangul.exe")
    print(f"{exe}  {os.path.getsize(exe) / 1e6:.1f} MB")


if __name__ == "__main__":
    sys.exit(main())
