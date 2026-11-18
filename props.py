"""반응할 때 쓰는 소품.

draw_hat: 머리에 쓰는 것 (헤드폰·베레모·넥타이). 몸과 함께 기운다.
draw_prop: 앉아 있을 때 앞에 꺼내는 것. 몸 중심 (cx, cy), 반폭·반높이 (hw, hh), 바닥 bottom 기준.
t는 애니메이션 시계, beat는 몸짓 박자.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath, QPen

from effects import _heart_path

INK = QColor(40, 44, 58, 235)


def draw_hat(p, name, cx, cy, hw, hh, R, t):
    top = cy - hh
    if name == "headphones":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(50, 55, 70, 240), 0.12 * R, Qt.SolidLine, Qt.RoundCap))
        band = QPainterPath(QPointF(cx - 0.92 * hw, cy - 0.1 * hh))
        band.cubicTo(cx - 0.95 * hw, top - 0.25 * R, cx + 0.95 * hw, top - 0.25 * R, cx + 0.92 * hw, cy - 0.1 * hh)
        p.drawPath(band)
        p.setPen(QPen(QColor(30, 30, 40, 240), 1.0))
        for sx in (-1, 1):
            p.setBrush(QColor(255, 120, 150, 245))
            p.drawRoundedRect(QRectF(cx + sx * 0.92 * hw - 0.17 * R, cy - 0.32 * hh, 0.34 * R, 0.5 * R), 0.12 * R, 0.12 * R)
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawEllipse(QPointF(cx + sx * 0.92 * hw - 0.04 * R, cy - 0.22 * hh), 0.05 * R, 0.08 * R)
    elif name == "beret":
        p.save()
        p.translate(cx + 0.15 * hw, top + 0.12 * R)
        p.rotate(-12)
        p.setPen(QPen(QColor(120, 20, 30, 230), 1.0))
        p.setBrush(QColor(210, 45, 60, 245))
        p.drawEllipse(QPointF(0, 0), 0.62 * R, 0.24 * R)
        p.drawEllipse(QPointF(0.05 * R, -0.25 * R), 0.05 * R, 0.08 * R)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawEllipse(QPointF(-0.2 * R, -0.07 * R), 0.22 * R, 0.07 * R)
        p.restore()
    elif name == "tie":
        x, y = cx, cy + 0.62 * hh
        p.setPen(QPen(QColor(90, 20, 30, 230), 0.8))
        p.setBrush(QColor(200, 40, 55, 245))
        knot = QPainterPath(QPointF(x - 0.1 * R, y))
        knot.lineTo(x + 0.1 * R, y)
        knot.lineTo(x + 0.06 * R, y + 0.12 * R)
        knot.lineTo(x - 0.06 * R, y + 0.12 * R)
        knot.closeSubpath()
        blade = QPainterPath(QPointF(x - 0.06 * R, y + 0.12 * R))
        blade.lineTo(x + 0.06 * R, y + 0.12 * R)
        blade.lineTo(x + 0.13 * R, y + 0.36 * R)
        blade.lineTo(x, y + 0.46 * R)
        blade.lineTo(x - 0.13 * R, y + 0.36 * R)
        blade.closeSubpath()
        p.drawPath(blade)
        p.drawPath(knot)
        p.setPen(QPen(QColor(255, 220, 120, 200), 0.9))
        p.drawLine(QPointF(x - 0.08 * R, y + 0.22 * R), QPointF(x + 0.1 * R, y + 0.3 * R))


def _rrect(p, x, y, w, h, r, fill, edge=INK, width=1.0):
    p.setPen(QPen(edge, width) if edge is not None else Qt.NoPen)
    p.setBrush(fill)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def draw_prop(p, name, cx, cy, hw, hh, R, bottom, t, beat, kernel=0.0):
    if name == "keyboard":
        _keyboard(p, cx, bottom, hw, R, beat)
    elif name == "popcorn":
        _popcorn(p, cx, cy, bottom, hw, hh, R, kernel)
    elif name == "gamepad":
        w, h = 1.05 * hw, 0.42 * R
        x0, y0 = cx - w / 2, bottom - h - 0.02 * R + (1.0 if beat % 2 else 0.0)
        _rrect(p, x0, y0, w, h, h / 2, QColor(70, 72, 88, 240))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(200, 205, 220, 230))                    # 십자키
        p.drawRect(QRectF(x0 + 0.18 * w - 0.03 * R, y0 + 0.5 * h - 0.1 * R, 0.06 * R, 0.2 * R))
        p.drawRect(QRectF(x0 + 0.18 * w - 0.1 * R, y0 + 0.5 * h - 0.03 * R, 0.2 * R, 0.06 * R))
        cols = ((255, 90, 90), (90, 200, 120), (90, 150, 255), (255, 210, 80))
        for i, (dx, dy) in enumerate(((0.8, 0.35), (0.88, 0.55), (0.72, 0.55), (0.8, 0.75))):
            on = (beat + i) % 4 == 0
            c = QColor(*cols[i], 255 if on else 170)
            p.setBrush(c)
            p.drawEllipse(QPointF(x0 + dx * w, y0 + dy * h), 0.055 * R * (1.25 if on else 1.0), 0.055 * R * (1.25 if on else 1.0))
    elif name == "brush":
        ang = 20 * math.sin(t * 5.0)
        x, y = cx + 0.8 * hw, bottom - 0.45 * R
        p.save()
        p.translate(x, y)
        p.rotate(-35 + ang)
        _rrect(p, -0.04 * R, -0.55 * R, 0.08 * R, 0.5 * R, 0.03 * R, QColor(170, 110, 60, 245), width=0.8)
        p.setBrush(QColor(200, 200, 210, 245))
        p.drawRect(QRectF(-0.05 * R, -0.08 * R, 0.1 * R, 0.1 * R))
        tip = QPainterPath(QPointF(-0.05 * R, 0.02 * R))
        tip.quadTo(0, 0.25 * R, 0.05 * R, 0.02 * R)
        p.setBrush(QColor(80, 120, 230, 245))
        p.drawPath(tip)
        p.restore()
        # 팔레트
        p.setPen(QPen(QColor(150, 110, 70, 230), 0.8))
        p.setBrush(QColor(235, 205, 160, 245))
        p.drawEllipse(QPointF(cx - 0.6 * hw, bottom - 0.12 * R), 0.32 * R, 0.13 * R)
        p.setPen(Qt.NoPen)
        for i, c in enumerate(((240, 70, 80), (250, 200, 60), (80, 170, 240), (110, 200, 110))):
            p.setBrush(QColor(*c, 245))
            p.drawEllipse(QPointF(cx - 0.6 * hw - 0.2 * R + i * 0.12 * R, bottom - 0.15 * R), 0.04 * R, 0.035 * R)
    elif name == "calculator":
        w, h = 0.48 * R, 0.62 * R
        x0, y0 = cx + 0.4 * hw, bottom - h
        _rrect(p, x0, y0, w, h, 0.06 * R, QColor(60, 66, 80, 245))
        _rrect(p, x0 + 0.06 * R, y0 + 0.06 * R, w - 0.12 * R, 0.16 * R, 0.02 * R, QColor(170, 210, 150, 245), None)
        f = QFont("Consolas", 1)
        f.setPixelSize(max(5, int(0.13 * R)))
        p.setFont(f)
        p.setPen(QColor(30, 60, 30))
        p.drawText(QRectF(x0 + 0.06 * R, y0 + 0.06 * R, w - 0.14 * R, 0.16 * R), Qt.AlignRight | Qt.AlignVCenter,
                   str((beat * 7) % 1000))
        p.setPen(Qt.NoPen)
        for i in range(3):
            for j in range(3):
                on = (i * 3 + j) == beat % 9
                p.setBrush(QColor(255, 255, 255, 250) if on else QColor(190, 196, 210, 230))
                p.drawRoundedRect(QRectF(x0 + 0.07 * R + j * 0.12 * R, y0 + 0.28 * R + i * 0.1 * R,
                                         0.09 * R, 0.07 * R), 0.015 * R, 0.015 * R)
    elif name == "book":
        w, h = 1.15 * hw, 0.36 * R
        x0, y0 = cx - w / 2, bottom - h
        p.setPen(QPen(QColor(100, 50, 40, 230), 0.8))
        p.setBrush(QColor(170, 70, 60, 245))
        p.drawRoundedRect(QRectF(x0 - 0.03 * R, y0 + 0.04 * R, w + 0.06 * R, h), 0.04 * R, 0.04 * R)
        p.setPen(QPen(QColor(150, 140, 120, 220), 0.7))
        p.setBrush(QColor(252, 248, 236, 250))
        for sx in (-1, 1):
            page = QPainterPath(QPointF(cx, y0 + 0.06 * R))
            page.quadTo(cx + sx * w * 0.25, y0 - 0.04 * R, cx + sx * w * 0.5, y0 + 0.02 * R)
            page.lineTo(cx + sx * w * 0.5, bottom - 0.02 * R)
            page.quadTo(cx + sx * w * 0.25, bottom - 0.08 * R, cx, bottom - 0.01 * R)
            page.closeSubpath()
            p.drawPath(page)
        p.setPen(QPen(QColor(150, 150, 160, 180), 0.6))
        for i in range(3):
            yy = y0 + 0.11 * R + i * 0.07 * R
            p.drawLine(QPointF(cx - w * 0.42, yy), QPointF(cx - w * 0.08, yy))
            p.drawLine(QPointF(cx + w * 0.08, yy), QPointF(cx + w * 0.42, yy))
        flip = (t % 3.0) / 0.4                                   # 3초마다 한 장 넘김
        if flip < 1.0:
            x = cx + w * 0.45 * math.cos(math.pi * flip)
            p.setPen(QPen(QColor(150, 140, 120, 220), 0.7))
            page = QPainterPath(QPointF(cx, y0 + 0.06 * R))
            page.quadTo((cx + x) / 2, y0 - 0.12 * R * math.sin(math.pi * flip), x, y0 + 0.02 * R)
            page.lineTo(x, bottom - 0.02 * R)
            page.lineTo(cx, bottom - 0.01 * R)
            page.closeSubpath()
            p.drawPath(page)
    elif name == "bag":
        w, h = 0.55 * R, 0.55 * R
        x0, y0 = cx + 0.45 * hw, bottom - h
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(150, 90, 40, 240), 0.06 * R))
        p.drawArc(QRectF(x0 + 0.12 * R, y0 - 0.2 * R, w - 0.24 * R, 0.4 * R), 0, 180 * 16)
        _rrect(p, x0, y0, w, h, 0.05 * R, QColor(255, 190, 90, 245), QColor(170, 100, 40, 230))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 90, 130, 240))
        p.drawPath(_heart_path(x0 + w / 2, y0 + h / 2, 0.11 * R))
    elif name == "letter":
        w, h = 0.85 * hw, 0.42 * R
        x0, y0 = cx - w / 2, bottom - h - (0.03 * R * abs(math.sin(t * 2)))
        _rrect(p, x0, y0, w, h, 0.03 * R, QColor(255, 252, 240, 250), QColor(150, 140, 120, 230), 0.8)
        p.setPen(QPen(QColor(170, 160, 140, 230), 0.8))
        flap = QPainterPath(QPointF(x0, y0))
        flap.lineTo(cx, y0 + h * 0.55)
        flap.lineTo(x0 + w, y0)
        p.setBrush(Qt.NoBrush)
        p.drawPath(flap)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(230, 60, 80, 245))
        p.drawPath(_heart_path(cx, y0 + h * 0.5, 0.08 * R))
    elif name == "notebook":
        w, h = 1.0 * hw, 0.34 * R
        x0, y0 = cx - w / 2 - 0.1 * R, bottom - h
        _rrect(p, x0, y0, w, h, 0.03 * R, QColor(250, 250, 245, 250), QColor(120, 130, 150, 230), 0.8)
        p.setPen(QPen(QColor(130, 170, 230, 200), 0.6))
        for i in range(3):
            yy = y0 + 0.09 * R + i * 0.08 * R
            p.drawLine(QPointF(x0 + 0.05 * R, yy), QPointF(x0 + w - 0.05 * R, yy))
        p.setPen(QPen(QColor(60, 70, 110, 220), 0.9))           # 쓰는 중인 글씨
        n = int(t * 3) % 8
        for i in range(n):
            xx = x0 + 0.08 * R + i * 0.07 * R
            p.drawLine(QPointF(xx, y0 + 0.07 * R), QPointF(xx + 0.04 * R, y0 + 0.11 * R))
        px = x0 + 0.1 * R + n * 0.07 * R + 0.03 * R * math.sin(t * 14)
        p.save()
        p.translate(px, y0 + 0.09 * R)
        p.rotate(-30)
        _rrect(p, -0.03 * R, -0.5 * R, 0.06 * R, 0.45 * R, 0.01 * R, QColor(255, 200, 60, 250), width=0.7)
        tip = QPainterPath(QPointF(-0.03 * R, -0.05 * R))
        tip.lineTo(0, 0.04 * R)
        tip.lineTo(0.03 * R, -0.05 * R)
        tip.closeSubpath()
        p.setBrush(QColor(240, 210, 170, 250))
        p.drawPath(tip)
        p.restore()


def _keyboard(p, cx, bottom, hw, R, beat):
    """몸 앞 바닥에 놓인 작은 키보드. beat마다 다른 키가 눌린다."""
    w, h = 1.25 * hw, 0.3 * R
    x0, y0 = cx - w / 2, bottom - h
    _rrect(p, x0, y0, w, h, 0.06 * R, QColor(70, 76, 92, 235), QColor(30, 34, 44, 220))
    p.setPen(Qt.NoPen)
    cols, rows = 7, 2
    kw, kh = (w - 0.12 * R) / cols, (h - 0.1 * R) / rows
    lit = beat % (cols * rows)
    for i in range(rows):
        for j in range(cols):
            on = (i * cols + j) == lit or (i * cols + j) == (lit * 5 + 3) % (cols * rows)
            p.setBrush(QColor(255, 255, 255, 250) if on else QColor(200, 206, 220, 210))
            p.drawRoundedRect(QRectF(x0 + 0.06 * R + j * kw + 0.4, y0 + 0.05 * R + i * kh + 0.4,
                                     kw - 0.8, kh - 0.8), 0.6, 0.6)


def _popcorn(p, cx, cy, bottom, hw, hh, R, kernel):
    """몸 오른쪽 앞의 팝콘 통. kernel이 남아 있으면 한 알이 입으로 날아간다."""
    w, h = 0.5 * R, 0.55 * R
    x0 = cx + 0.45 * hw
    top = bottom - h
    cup = QPainterPath(QPointF(x0 - w / 2, top))
    cup.lineTo(x0 + w / 2, top)
    cup.lineTo(x0 + w * 0.38, bottom)
    cup.lineTo(x0 - w * 0.38, bottom)
    cup.closeSubpath()
    kern = QColor(255, 244, 205)
    p.setPen(QPen(QColor(215, 180, 110), 0.8))
    p.setBrush(kern)
    for dx, dy, r in ((-0.15, -0.02, 0.11), (0.05, -0.08, 0.12), (0.2, 0.0, 0.1), (-0.02, 0.04, 0.1)):
        p.drawEllipse(QPointF(x0 + dx * R, top + dy * R), r * R, r * R * 0.9)
    p.setPen(QPen(QColor(150, 20, 30), 0.8))
    p.setBrush(QColor(255, 255, 255))
    p.drawPath(cup)
    p.save()
    p.setClipPath(cup)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(220, 40, 50))
    for k in (-0.3, 0.0, 0.3):
        p.drawRect(QRectF(x0 + k * w - 0.07 * w, top, 0.14 * w, h))
    p.restore()
    if kernel > 0:                          # 통에서 입까지 포물선
        t = 1.0 - kernel / 0.35
        sx, sy = x0, top - 0.1 * R
        ex, ey = cx + 0.05 * hw, cy + 0.32 * hh
        x = sx + (ex - sx) * t
        y = sy + (ey - sy) * t - 0.5 * R * 4 * t * (1 - t)
        p.setPen(QPen(QColor(215, 180, 110), 0.8))
        p.setBrush(kern)
        p.drawEllipse(QPointF(x, y), 0.09 * R, 0.08 * R)
