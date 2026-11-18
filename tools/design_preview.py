"""디자인 비교용 그림: 여러 배경 위에 쉬는 모습·착지 찌그러짐·잡힌 모습을 2배로 그린다.

    .venv\\Scripts\\python.exe tools\\design_preview.py logs\\design.png
"""
import copy
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import render  # noqa: E402
from config import DEFAULTS  # noqa: E402
from pet import Pet  # noqa: E402
from physics import World  # noqa: E402

DT = 1.0 / 60.0
CELL_W, CELL_H, SCALE = 150, 120, 2


def poses():
    cfg = copy.deepcopy(DEFAULTS)
    cfg["behavior"]["walk_chance"] = 0.0
    world = World(0, 0, 400, 300)
    pet = Pet(200, 40, cfg, random.Random(1))
    best, squash = 9.0, None
    for _ in range(int(3 / DT)):
        pet.step(DT, world)
        w, h = pet.soft.size()
        if h / w < best:
            best, squash = h / w, (pet.soft.pos.copy(), pet.body.x, pet.body.y)
    rest = (pet.soft.pos.copy(), pet.body.x, pet.body.y)
    held = Pet(200, 150, cfg, random.Random(2))
    held.grab(200, 150 - held.radius + 2, 0.0)
    for _ in range(60):
        held.step(DT, world)
    return world, [("쉬기", pet, rest, "normal"), ("착지", pet, squash, "normal"),
                   ("잡힘", held, (held.soft.pos.copy(), held.body.x, held.body.y), "squint")]


def background(p, kind, rect):
    if kind == "dark":
        p.fillRect(rect, QColor(32, 33, 36))
    elif kind == "light":
        p.fillRect(rect, QColor(250, 250, 250))
    else:   # 배경화면처럼 알록달록 + 글자
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, QColor(255, 170, 120))
        g.setColorAt(0.5, QColor(120, 90, 200))
        g.setColorAt(1, QColor(40, 160, 140))
        p.fillRect(rect, g)
        p.setPen(QColor(255, 255, 255))
        p.setFont(QFont("Malgun Gothic", 9, QFont.Bold))
        for i in range(6):
            p.drawText(rect.adjusted(4, 4 + i * 18, 0, 0), Qt.AlignLeft | Qt.AlignTop, "방울이 ABC 123 투명도")


def main(out):
    app = QApplication([])  # noqa: F841
    world, items = poses()
    kinds = ("dark", "light", "busy")
    img = QImage(CELL_W * len(items) * SCALE, CELL_H * len(kinds) * SCALE, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(SCALE, SCALE)
    for row, kind in enumerate(kinds):
        for col, (label, pet, (pos, bx, by), expr) in enumerate(items):
            rect = QRectF(col * CELL_W, row * CELL_H, CELL_W, CELL_H)
            background(p, kind, rect)
            floor_y = rect.bottom() - 18
            p.setPen(QColor(128, 128, 128, 160))
            p.drawLine(rect.left(), floor_y, rect.right(), floor_y)
            pet.soft.pos[:] = pos
            pet.body.x, pet.body.y = bx, by
            pet.blink = 0.0
            pet.squint = 0.4 if expr == "squint" else 0.0
            p.save()
            p.setClipRect(rect)
            dy = floor_y - world.floor if label != "잡힘" else rect.center().y() - by
            p.translate(rect.center().x() - bx, dy)
            render.draw_pet(p, pet, 0, 0, support_y=world.floor if label != "잡힘" else None)
            p.restore()
            p.setPen(QColor(128, 128, 128))
            p.setFont(QFont("Malgun Gothic", 8))
            p.drawText(QRectF(rect.left() + 4, rect.bottom() - 16, 80, 14), label)
    p.end()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "logs/design.png")
