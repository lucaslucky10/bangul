"""4단계 표정·소품 미리보기: 집중(VS Code)·타자(한글)·팝콘(유튜브)·쫓기·졸기·잠을 2배로 그린다.

    .venv\\Scripts\\python.exe tools\\react_preview.py logs\\react.png
"""
import copy
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import render  # noqa: E402
from behavior import Senses  # noqa: E402
from config import DEFAULTS  # noqa: E402
from pet import Pet  # noqa: E402
from physics import World  # noqa: E402

DT = 1.0 / 60.0
CELL_W, CELL_H, SCALE = 150, 130, 2


def scene(label, senses, seconds, pick=None):
    """seconds 동안 돌린 뒤 pick(pet)이 참인 첫 장면을 고른다."""
    cfg = copy.deepcopy(DEFAULTS)
    for k in cfg["behavior"]["weights"]:
        cfg["behavior"]["weights"][k] = 1.0 if k == "idle" else 0.0
    cfg["behavior"]["flee_chance"] = 0.0
    world = World(0, 0, 600, 300)
    pet = Pet(300, 300 - 35, cfg, random.Random(3))
    for i in range(int(seconds / DT)):
        pet.step(DT, world, senses)
        if pick and i * DT > 1.0 and pick(pet):
            break
    return label, pet, world


def main(out):
    app = QApplication([])  # noqa: F841
    scenes = [
        scene("VS Code: 집중", Senses(reaction="focus"), 3.0),
        scene("한글: 타자", Senses(reaction="typing"), 3.0),
        scene("유튜브: 팝콘", Senses(reaction="popcorn"), 5.0, lambda p: 0.1 < p.behavior.kernel < 0.2),
        scene("커서 쫓기", Senses(cursor=(520.0, 250.0), cursor_speed=900.0), 1.6),
        scene("졸기", Senses(idle_seconds=999.0), 2.0),
        scene("잠", Senses(idle_seconds=999.0), 8.0),
    ]
    kinds = ((32, 33, 36), (250, 250, 250))
    img = QImage(CELL_W * len(scenes) * SCALE, CELL_H * len(kinds) * SCALE, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(SCALE, SCALE)
    for row, bg in enumerate(kinds):
        for col, (label, pet, world) in enumerate(scenes):
            rect = QRectF(col * CELL_W, row * CELL_H, CELL_W, CELL_H)
            p.fillRect(rect, QColor(*bg))
            floor_y = rect.bottom() - 22
            p.setPen(QColor(128, 128, 128, 160))
            p.drawLine(rect.left(), floor_y, rect.right(), floor_y)
            p.save()
            p.setClipRect(rect)
            p.translate(rect.center().x() - pet.body.x, floor_y - world.floor)
            render.draw_pet(p, pet, 0, 0, pet.support_y)
            if pet.behavior.sleep_phase == "sleep":
                render.draw_zzz(p, pet)
            p.restore()
            p.setPen(QColor(140, 140, 140))
            p.setFont(QFont("Malgun Gothic", 8))
            p.drawText(QRectF(rect.left() + 4, rect.bottom() - 18, CELL_W, 16), label)
    p.end()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "logs/react.png")
