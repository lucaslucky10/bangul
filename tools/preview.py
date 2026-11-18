"""화면 없이 방울이를 떨어뜨려 보고, 찌그러짐 수치와 장면 그림(logs/preview.png)을 남긴다.

    .venv\\Scripts\\python.exe tools\\preview.py
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from config import DEFAULTS, app_dir  # noqa: E402
from overlay import DT
from render import draw_pet  # noqa: E402
from pet import Pet  # noqa: E402
from physics import World  # noqa: E402


def main():
    app = QApplication([])  # noqa: F841
    cfg = DEFAULTS
    world = World(0, 0, 400, 300)
    pet = Pet(200, 40, cfg)
    pet.behavior.cfg = dict(cfg["behavior"], walk_chance=0.0)   # 그림 비교용으로 걷지 않게
    frames, ratios, landed_at = [], [], None
    for i in range(int(3.0 / DT)):
        pet.step(DT, world)
        w, h = pet.soft.size()
        ratios.append(h / w)
        if pet.last_event == "land" and landed_at is None:
            landed_at = i
        if pet.body.ground is None and pet.body.vy > 0 and pet.body.bottom > world.floor - 3 and not frames:
            frames.append(("착지 직전", pet.points().copy(), pet.face))
        if i % 2 == 0 and pet.body.bottom >= world.floor - 0.5 and len(frames) < 7 and i > 10:
            frames.append((f"{i * DT:.2f}s", pet.points().copy(), pet.face))
    print(f"첫 바닥 닿음 이후 최소 h/w = {min(ratios):.2f}")
    print(f"3초 뒤 h/w = {ratios[-1]:.2f}, 면적 비 = {pet.soft.area() / pet.soft.area0:.3f}")
    print(f"착지 판정 스텝 = {landed_at}, 상태 = {pet.behavior.state}, soft awake = {pet.soft.awake}")

    # 장면 그림: 시간 순서대로 가로로
    frames.append(("3초 뒤", pet.points().copy(), pet.face))
    cell = 120
    img = QImage(cell * len(frames), cell + 20, QImage.Format_ARGB32)
    img.fill(QColor(40, 44, 52))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setFont(QFont("Malgun Gothic", 9))
    for k, (label, pts, expr) in enumerate(frames):
        pet.soft.pos[:] = pts - (pet.body.x, pet.body.y)
        p.save()
        p.translate(k * cell + cell / 2 - pet.body.x, cell - 10 - world.floor)
        draw_pet(p, pet)
        p.restore()
        p.setPen(QColor(200, 200, 200))
        p.drawLine(k * cell + 5, cell - 10, (k + 1) * cell - 5, cell - 10)
        p.drawText(k * cell + 6, cell + 12, label)
    p.end()
    out = os.path.join(app_dir(), "logs", "preview.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main()
