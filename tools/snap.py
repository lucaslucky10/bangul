"""방울이를 띄우고 착지한 뒤 그 주변 화면만 잘라 logs/snap.png로 저장한다.

    .venv\\Scripts\\python.exe tools\\snap.py [x]
"""
import json
import os
import subprocess
import sys
import time

from PySide6.QtGui import QGuiApplication

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "logs", "snap.jsonl")

if __name__ == "__main__":
    app = QGuiApplication([])
    scr = app.primaryScreen()
    g = scr.availableGeometry()
    x = float(sys.argv[1]) if len(sys.argv) > 1 else g.left() + g.width() * 0.3
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py"), "--allow-multiple", "--debug", LOG,
                             "--spawn", f"{x:.0f},{g.top() + 60}", "--quit-after", "12"])
    try:
        time.sleep(4.0)
        with open(LOG, encoding="utf-8") as f:
            pet = json.loads(f.readlines()[-1])["pet"]
        px, py = pet["x"], pet["y"]
        shot = scr.grabWindow(0, int(px - 90), int(py - 70), 180, 120)
        out = os.path.join(ROOT, "logs", "snap.png")
        shot.save(out)
        print(out, pet)
    finally:
        proc.terminate()
