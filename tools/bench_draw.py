"""draw_pet 한 번 그리는 데 걸리는 시간 (화면 배율 1.75 가정).

    .venv\\Scripts\\python.exe tools\\bench_draw.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QImage, QPainter, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from config import DEFAULTS  # noqa: E402
from render import draw_pet  # noqa: E402
from pet import Pet  # noqa: E402

if __name__ == "__main__":
    app = QApplication([])
    img = QImage(300, 300, QImage.Format_ARGB32_Premultiplied)
    pet = Pet(80, 80, DEFAULTS)
    n = 500
    t = time.perf_counter()
    for _ in range(n):
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(1.75, 1.75)
        draw_pet(p, pet, 0, 0, 114)
        p.end()
    ms = (time.perf_counter() - t) / n * 1000
    print(f"draw_pet {ms:.3f} ms/회 → 60fps면 한 코어의 {ms * 60 / 10:.1f}%")
