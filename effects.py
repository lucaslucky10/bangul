"""방울이 둘레의 작은 효과: 입자(물방울·하트·별·음표 등), 머리 위 표시, 말풍선.

입자는 방울이와 따로 움직이고, 표시와 말풍선은 방울이 머리를 따라다닌다.
"""
import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

MAX_PARTS = 70

# 입자 종류별 중력 (px/s², 음수면 떠오른다)
GRAVITY = {"drop": 1800.0, "paint": 1500.0, "ring": 0.0, "heart": -60.0, "note": -40.0, "spark": 0.0,
           "star": 300.0, "code": -30.0, "num": -30.0, "zap": -35.0}
WATER = QColor(150, 210, 250, 200)
WATER_EDGE = QColor(60, 130, 210, 200)


@dataclass(slots=True)
class Particle:
    kind: str
    x: float
    y: float
    vx: float
    vy: float
    life: float
    size: float
    age: float = 0.0
    spin: float = 0.0
    text: str = ""
    color: tuple = None


class Effects:
    def __init__(self, rng):
        self.rng = rng
        self.parts = []

    def __bool__(self):
        return bool(self.parts)

    def add(self, kind, x, y, vx=0.0, vy=0.0, life=1.0, size=4.0, **kw):
        if len(self.parts) >= MAX_PARTS:
            self.parts.pop(0)
        self.parts.append(Particle(kind, x, y, vx, vy, life, size, **kw))

    def burst(self, kind, x, y, n, speed, angle=-90.0, spread=180.0, life=(0.5, 0.9), size=(2.0, 4.0), **kw):
        """angle 방향(도, 위가 -90)을 가운데로 spread만큼 퍼지는 입자 n개."""
        rnd = self.rng.uniform
        for _ in range(n):
            a = math.radians(angle + rnd(-spread / 2, spread / 2))
            v = speed * rnd(0.5, 1.0)
            self.add(kind, x, y, v * math.cos(a), v * math.sin(a), rnd(*life), rnd(*size), **kw)

    def update(self, dt, world):
        alive = []
        for p in self.parts:
            p.age += dt
            if p.age >= p.life:
                continue
            p.vy += GRAVITY.get(p.kind, 0.0) * dt
            if p.kind in ("heart", "note", "code", "num", "zap"):
                p.vx = 25.0 * math.sin(p.age * 5.0 + p.spin)      # 살랑살랑 떠오른다
            p.x += p.vx * dt
            p.y += p.vy * dt
            if p.kind in ("drop", "paint") and p.y >= world.floor - 1:
                if p.kind == "drop" and p.size > 2.0:            # 바닥에 닿으면 작은 물결
                    self.parts.append(Particle("ring", p.x, world.floor - 1, 0, 0, 0.35, p.size * 2.5))
                continue
            if p.x < world.left - 50 or p.x > world.right + 50 or p.y < world.top - 80:
                continue
            alive.append(p)
        self.parts = alive

    def bbox(self):
        if not self.parts:
            return None
        pad = 14.0
        xs = [p.x for p in self.parts]
        ys = [p.y for p in self.parts]
        m = max(p.size for p in self.parts) + pad
        return min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m


# ---------------------------------------------------------------- 그리기
def _fade(p):
    t = p.age / p.life
    return max(0.0, min(1.0, (1.0 - t) * 3.0 if t > 0.66 else 1.0))


def _heart_path(cx, cy, s):
    path = QPainterPath(QPointF(cx, cy + s * 0.9))
    path.cubicTo(cx - s * 1.6, cy - s * 0.1, cx - s * 0.9, cy - s * 1.3, cx, cy - s * 0.45)
    path.cubicTo(cx + s * 0.9, cy - s * 1.3, cx + s * 1.6, cy - s * 0.1, cx, cy + s * 0.9)
    return path


def _star_path(cx, cy, r, points=5, inner=0.45, rot=-90.0):
    path = QPainterPath()
    for i in range(points * 2):
        a = math.radians(rot + i * 180.0 / points)
        rr = r if i % 2 == 0 else r * inner
        pt = QPointF(cx + rr * math.cos(a), cy + rr * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path


def draw_particles(p, parts, ox=0.0, oy=0.0):
    font = None
    for q in parts:
        a = _fade(q)
        x, y = q.x - ox, q.y - oy
        k = q.kind
        if k in ("drop", "paint"):
            col = QColor(*q.color) if q.color else QColor(WATER)
            col.setAlphaF(col.alphaF() * a)
            edge = QColor(WATER_EDGE)
            edge.setAlphaF(edge.alphaF() * a)
            p.setPen(QPen(edge, 0.8))
            p.setBrush(col)
            sp = math.hypot(q.vx, q.vy)
            if sp > 200:                                   # 빠르면 길쭉하게
                ang = math.degrees(math.atan2(q.vy, q.vx))
                p.save()
                p.translate(x, y)
                p.rotate(ang)
                p.drawEllipse(QPointF(0, 0), q.size * min(2.2, 1 + sp / 900), q.size * 0.8)
                p.restore()
            else:
                p.drawEllipse(QPointF(x, y), q.size, q.size)
            if k == "drop":
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, int(200 * a)))
                p.drawEllipse(QPointF(x - q.size * 0.3, y - q.size * 0.35), q.size * 0.3, q.size * 0.3)
        elif k == "ring":
            t = q.age / q.life
            p.setPen(QPen(QColor(120, 190, 245, int(170 * (1 - t))), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x, y), q.size * (0.4 + t), q.size * 0.25 * (0.4 + t))
        elif k == "heart":
            p.setPen(QPen(QColor(200, 60, 100, int(200 * a)), 0.8))
            p.setBrush(QColor(255, 110, 150, int(230 * a)))
            p.drawPath(_heart_path(x, y, q.size))
        elif k in ("star", "spark"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 220, 90, int(240 * a)) if k == "star" else QColor(255, 255, 210, int(240 * a)))
            if k == "spark":
                tw = 0.6 + 0.4 * math.sin(q.age * 18 + q.spin)
                p.drawPath(_star_path(x, y, q.size * tw, 4, 0.3, 0))
            else:
                p.drawPath(_star_path(x, y, q.size, 5, 0.45, q.spin + q.age * 300))
        elif k in ("note", "code", "num", "zap"):
            if font is None:
                font = QFont("Segoe UI Symbol", 1)
            font.setPixelSize(max(6, int(q.size * 3)))
            font.setBold(k not in ("note", "zap"))
            p.setFont(font)
            col = {"note": (80, 110, 220), "code": (40, 200, 90), "num": (230, 140, 40), "zap": (245, 170, 20)}[k]
            p.setPen(QColor(255, 255, 255, int(150 * a)))
            p.drawText(QPointF(x + 0.7, y + 0.7), q.text)
            p.setPen(QColor(*col, int(240 * a)))
            p.drawText(QPointF(x, y), q.text)


def draw_marks(p, pet, ox=0.0, oy=0.0):
    """머리 위 표시: ! ? 화남 땀 어지러운 별 말줄임."""
    if not pet.marks:
        return
    R = pet.radius
    pts = pet.points()
    top = float(pts[:, 1].min()) - oy
    cx = float(pts[:, 0].mean()) - ox
    right = float(pts[:, 0].max()) - ox
    t = pet.clock
    for name in pet.marks:
        if name == "exclaim" or name == "question":
            elapsed = pet.mark_len.get(name, 1.0) - pet.marks[name]
            pop = min(1.0, 0.3 + elapsed / 0.2)                  # 톡 튀어나온다
            font = QFont("Segoe UI", 1)
            font.setPixelSize(max(6, int(0.75 * R * pop)))
            font.setBold(True)
            p.setFont(font)
            x, y = right - 0.15 * R, top + 0.05 * R
            txt = "!" if name == "exclaim" else "?"
            col = QColor(255, 120, 60) if name == "exclaim" else QColor(80, 140, 240)
            p.setPen(QPen(QColor(255, 255, 255, 230), 3.0))
            path = QPainterPath()
            path.addText(QPointF(x, y), font, txt)
            p.setBrush(col)
            p.drawPath(path)
        elif name == "anger":                          # 💢: 네 귀퉁이가 바깥으로 휜 표시
            x, y = right - 0.1 * R, top + 0.2 * R
            s = 0.17 * R * (1.0 + 0.15 * math.sin(t * 12))
            p.setPen(QPen(QColor(230, 40, 60, 235), max(1.6, 0.07 * R), Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                arc = QPainterPath(QPointF(x + dx * s * 0.25, y + dy * s))
                arc.quadTo(x + dx * s * 0.3, y + dy * s * 0.3, x + dx * s, y + dy * s * 0.25)
                p.drawPath(arc)
        elif name == "sweat":
            x, y = cx + 0.75 * R, top + 0.35 * R + 4 * math.sin(t * 3)
            path = QPainterPath(QPointF(x, y - 0.18 * R))
            path.quadTo(x + 0.12 * R, y, x, y + 0.08 * R)
            path.quadTo(x - 0.12 * R, y, x, y - 0.18 * R)
            p.setPen(QPen(QColor(60, 130, 210, 220), 1.0))
            p.setBrush(QColor(170, 220, 255, 230))
            p.drawPath(path)
        elif name == "stars":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 220, 90, 240))
            for i in range(3):
                a = t * 4.0 + i * 2 * math.pi / 3
                x, y = cx + 0.7 * R * math.cos(a), top + 0.05 * R + 0.22 * R * math.sin(a)
                p.drawPath(_star_path(x, y, 0.13 * R, 5, 0.45, math.degrees(a)))
        elif name == "dots":
            x, y = right + 0.05 * R, top - 0.05 * R
            w, h = 0.95 * R, 0.5 * R
            bub = QPainterPath()
            bub.addRoundedRect(QRectF(x - w / 2, y - h, w, h), h / 2, h / 2)
            tail = QPainterPath(QPointF(x - 0.25 * R, y - 0.05 * R))
            tail.lineTo(x - 0.45 * R, y + 0.2 * R)
            tail.lineTo(x - 0.05 * R, y - 0.05 * R)
            p.setPen(QPen(QColor(120, 140, 170, 200), 1.0))
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawPath(bub.united(tail))
            p.setPen(Qt.NoPen)
            for i in range(3):
                on = int(t * 3) % 4 > i
                p.setBrush(QColor(90, 110, 140, 230 if on else 90))
                p.drawEllipse(QPointF(x - 0.25 * R + i * 0.25 * R, y - h / 2), 0.07 * R, 0.07 * R)


def draw_badge(p, pet, ox=0.0, oy=0.0):
    """확인하지 않은 일정 수: 머리 오른쪽 위의 빨간 동그라미."""
    if not pet.badge:
        return
    R = pet.radius
    pts = pet.points()
    x = float(pts[:, 0].max()) - ox - 0.1 * R
    y = float(pts[:, 1].min()) - oy + 0.1 * R
    r = max(8.0, 0.27 * R) * (1.0 + 0.06 * math.sin(pet.clock * 4.0))
    p.setPen(QPen(QColor(255, 255, 255, 240), 1.6))
    p.setBrush(QColor(229, 72, 77))
    p.drawEllipse(QPointF(x, y), r, r)
    font = QFont("Segoe UI", 1)
    font.setPixelSize(max(9, int(r * 1.25)))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(255, 255, 255))
    p.drawText(QRectF(x - r, y - r, 2 * r, 2 * r), Qt.AlignCenter, str(min(pet.badge, 9)))


_BUBBLES = {}


def bubble_image(text, dpr):
    """말풍선 그림 (글자마다 한 번만 만든다). 꼬리 끝이 아래 가운데."""
    key = (text, round(dpr, 2))
    img = _BUBBLES.get(key)
    if img is not None:
        return img
    font = QFont("Malgun Gothic", 1)
    font.setPixelSize(13)
    font.setBold(True)
    fm = QFontMetricsF(font)
    rows = text.split("\n")                      # 비서가 하는 말은 여러 줄일 수 있다
    tw, th = max(fm.horizontalAdvance(r) for r in rows), fm.height() * len(rows)
    w, h, tail = tw + (18 if len(rows) == 1 else 24), th + 10, 7
    rad = h / 2 if len(rows) == 1 else 14.0
    img = QImage(int((w + 4) * dpr), int((h + tail + 4) * dpr), QImage.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(Qt.transparent)
    q = QPainter(img)
    q.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(2, 2, w, h), rad, rad)
    tp = QPainterPath(QPointF(2 + w / 2 - 6, 2 + h - 1))
    tp.lineTo(2 + w / 2, 2 + h + tail)
    tp.lineTo(2 + w / 2 + 6, 2 + h - 1)
    tp.closeSubpath()
    q.setPen(QPen(QColor(110, 140, 185, 230), 1.2))
    q.setBrush(QColor(255, 255, 255, 240))
    q.drawPath(path.united(tp))
    q.setFont(font)
    q.setPen(QColor(40, 60, 95))
    q.drawText(QRectF(2, 2, w, h), Qt.AlignCenter, text)
    q.end()
    if len(_BUBBLES) > 64:
        _BUBBLES.clear()
    _BUBBLES[key] = img
    return img


def bubble_rect(pet, dpr, world):
    """말풍선이 놓일 사각형 (화면 밖으로 나가지 않게)."""
    if pet.bubble is None:
        return None
    img = bubble_image(pet.bubble[0], dpr)
    w, h = img.width() / dpr, img.height() / dpr
    pts = pet.points()
    top = float(pts[:, 1].min())
    x = pet.body.x - w / 2
    y = top - h - 4 - (0.55 * pet.radius if pet.marks else 0.0)
    x = min(max(x, world.left + 2), world.right - w - 2)
    if y < world.top + 2:                         # 위에 자리가 없으면 옆으로
        y = world.top + 2
        x = pet.body.x + pet.radius + 4 if pet.body.x < (world.left + world.right) / 2 else pet.body.x - pet.radius - w - 4
    return QRectF(x, y, w, h)


def draw_bubble(p, pet, dpr, world, ox=0.0, oy=0.0):
    rect = bubble_rect(pet, dpr, world)
    if rect is None:
        return
    left = pet.bubble[1]
    p.setOpacity(min(1.0, left / 0.3))
    p.drawImage(rect.translated(-ox, -oy).topLeft(), bubble_image(pet.bubble[0], dpr))
    p.setOpacity(1.0)
