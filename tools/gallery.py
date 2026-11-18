"""모든 반응·감정·벽 타기·효과를 한 장에 그린다 (logs/gallery.png).

    .venv\\Scripts\\python.exe tools\\gallery.py [출력.png]
"""
import copy
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import effects  # noqa: E402
from behavior import Senses  # noqa: E402
from config import DEFAULTS  # noqa: E402
from pet import Pet  # noqa: E402
from physics import World  # noqa: E402
from reactions import REACTIONS  # noqa: E402
from render import draw_pet, draw_zzz  # noqa: E402

DT = 1.0 / 60.0
CELL_W, CELL_H, SCALE, COLS = 170, 165, 2, 6
NAMES = {"focus": "VS Code 집중", "typing": "한글 타자", "popcorn": "유튜브 팝콘", "music": "음악", "gaming": "게임",
         "chat": "카톡·디코", "meeting": "회의", "drawing": "그림", "sheet": "엑셀·계산", "reading": "PDF 읽기",
         "terminal": "터미널", "ai": "AI (Claude·GPT)", "shopping": "쇼핑", "mail": "메일", "study": "필기·공부"}


def cfg():
    c = copy.deepcopy(DEFAULTS)
    for k in c["behavior"]["weights"]:
        c["behavior"]["weights"][k] = 1.0 if k == "idle" else 0.0
    c["behavior"]["flee_chance"] = 0.0
    c["speech"]["chance"] = 0.0
    c["look"]["time_tint"] = False
    return c


def make(seconds=2.0, senses=None, setup=None, until=None, x=300.0, wall=None):
    world = World(0, 0, 600, 400)
    pet = Pet(x, 400 - 35, cfg(), random.Random(4))
    for _ in range(int(1.0 / DT)):
        pet.step(DT, world)
    if setup:
        setup(pet, world)
    for i in range(int(seconds / DT)):
        pet.step(DT, world, senses)
        if until and until(pet):
            break
    return pet, world


def scenes():
    out = []
    for name in REACTIONS:
        until = (lambda p: 0.12 < p.behavior.kernel < 0.2) if name == "popcorn" else None
        out.append((NAMES[name], make(4.0, Senses(reaction=name), until=until)))

    def say(key):
        def f(p, w):
            p.cfg["speech"]["chance"] = 1.0
            p._say_cool = 0.0
            p.say(key, force=True)
        return f

    def wall(p, w):
        p.body.ground = None
        p.body.y = 200.0
        p.stick_to_wall(1)
        p.bubble = None
    out.append(("벽에 붙기", make(1.2, setup=wall)))
    out.append(("벽 타고 오르기", make(3.0, setup=lambda p, w: (wall(p, w), setattr(p.behavior, "_climb_next", 0.0),
                                                           setattr(p.behavior, "climb_dir", -1)),
                                    until=lambda p: p.behavior.climb_dir < 0 and p.soft.awake and p.clock > 2.4)))

    def splat(p, w):
        p.body.ground = None
        p.body.y = 300.0
        p.body.vy = 2400.0
    out.append(("철퍽!", make(0.12, setup=splat)))
    out.append(("어질어질", make(0.6, setup=lambda p, w: p.get_dizzy())))

    def throw(p, w):
        p.body.ground = None
        p.body.y = 250.0
        p.body.vx, p.body.vy = 300.0, -900.0
        p.spin = 500.0
    out.append(("던지면 빙글", make(0.25, setup=throw)))
    out.append(("쓰다듬기", make(1.5, Senses(cursor=(300, 360), cursor_v=(300, 0), cursor_speed=300),
                             setup=lambda p, w: setattr(p.watch, "pet_time", 1.0))))
    out.append(("더블클릭: 야호!", make(0.25, setup=lambda p, w: (p.cheer(), say("cheer")(p, w)))))
    out.append(("깜짝!", make(0.1, setup=lambda p, w: p.startle())))
    out.append(("흔들면 화남", make(0.5, setup=lambda p, w: (p.set_emote("angry", 3), p.mark("anger", 3)))))
    out.append(("커서 눈으로 좇기", make(0.8, Senses(cursor=(160, 250), cursor_speed=10))))
    out.append(("말풍선", make(0.3, setup=say("hello"))))
    out.append(("잠 (Zzz)", make(8.0, Senses(hour=2))))
    for tint, label in (("morning", "아침 색"), ("evening", "저녁 색"), ("night", "밤 색")):
        out.append((label, make(0.2, setup=lambda p, w, t=tint: setattr(p, "tint", t))))
    return out


def main(out):
    app = QApplication([])  # noqa: F841
    items = scenes()
    rows = (len(items) + COLS - 1) // COLS
    img = QImage(CELL_W * COLS * SCALE, CELL_H * rows * SCALE, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(SCALE, SCALE)
    for i, (label, (pet, world)) in enumerate(items):
        col, row = i % COLS, i // COLS
        rect = QRectF(col * CELL_W, row * CELL_H, CELL_W, CELL_H)
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, QColor(232, 236, 244) if (row + col) % 2 == 0 else QColor(214, 222, 236))
        g.setColorAt(1, QColor(198, 210, 228))
        p.fillRect(rect, g)
        floor_y = rect.bottom() - 26
        p.setPen(QColor(120, 130, 150, 160))
        p.drawLine(rect.left(), floor_y, rect.right(), floor_y)
        p.save()
        p.setClipRect(rect)
        if pet.body.wall:                          # 벽에 붙은 장면: 셀 오른쪽 끝을 벽으로
            ox = pet.body.x + pet.radius - (rect.right() - 4)
            p.setPen(QColor(120, 130, 150, 160))
            p.drawLine(rect.right() - 4, rect.top(), rect.right() - 4, floor_y)
        else:
            ox = pet.body.x - rect.center().x()
        oy = world.floor - floor_y
        if pet.body.ground is None:                # 공중·벽 장면은 셀 가운데 높이로
            oy = pet.body.y - (rect.top() + 0.55 * CELL_H)
        draw_pet(p, pet, ox, oy, pet.support_y)
        if pet.behavior.sleep_phase == "sleep":
            draw_zzz(p, pet, ox, oy)
        effects.draw_particles(p, pet.fx.parts, ox, oy)
        effects.draw_marks(p, pet, ox, oy)
        if pet.bubble:
            r = effects.bubble_rect(pet, 2.0, World(-1e4, -1e4, 1e4, 1e4))
            p.drawImage(r.translated(-ox, -oy).topLeft(), effects.bubble_image(pet.bubble[0], 2.0))
        p.restore()
        p.setPen(QColor(60, 70, 90))
        p.setFont(QFont("Malgun Gothic", 9, QFont.Bold))
        p.drawText(QRectF(rect.left() + 6, rect.bottom() - 22, CELL_W, 18), label)
    p.end()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "logs/gallery.png")
