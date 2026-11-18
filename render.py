"""방울이 그리기: 투명한 물방울 몸, 얼굴(눈·입·볼·안경), 소품, 그림자, Zzz.

몸 무늬·얼굴·바닥 그림자는 한 번 그려 둔 그림을 몸 크기에 맞춰 늘려 찍는다(빠르다).
"""
import math
from collections import OrderedDict

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient, QTransform)

import props
from effects import _heart_path, _star_path

EYE = QColor(24, 46, 84, 235)
WHITE = (255, 255, 255)

# 시간대별 물빛: 가운데는 거의 투명하고 가장자리로 갈수록 진하다 (프레넬). 마지막은 외곽선·그늘 색
TINTS = {
    "day": ((160, 215, 255, 22), (130, 200, 250, 40), (80, 160, 235, 95), (40, 115, 215, 165), (30, 90, 170, 125),
            (20, 80, 170, 55)),
    "morning": ((175, 240, 235, 22), (140, 225, 230, 40), (85, 190, 215, 95), (40, 145, 195, 165),
                (30, 110, 160, 125), (20, 110, 150, 55)),
    "evening": ((255, 215, 200, 24), (245, 185, 195, 42), (215, 130, 175, 100), (170, 85, 160, 170),
                (140, 60, 130, 130), (150, 60, 120, 55)),
    "night": ((150, 160, 245, 24), (120, 130, 235, 44), (85, 90, 210, 105), (55, 55, 180, 175), (45, 45, 150, 130),
              (30, 30, 120, 60)),
}


def tint_for_hour(hour):
    if 5 <= hour < 9:
        return "morning"
    if 9 <= hour < 17:
        return "day"
    if 17 <= hour < 20:
        return "evening"
    return "night"


def smooth_path(pts):
    """질점을 지나는 닫힌 Catmull-Rom 곡선."""
    p0 = np.roll(pts, 1, axis=0)
    p2 = np.roll(pts, -1, axis=0)
    p3 = np.roll(pts, -2, axis=0)
    c1 = pts + (p2 - p0) / 6.0
    c2 = p2 - (p3 - pts) / 6.0
    path = QPainterPath(QPointF(*pts[0]))
    for a, b, e in zip(c1.tolist(), c2.tolist(), p2.tolist()):
        path.cubicTo(a[0], a[1], b[0], b[1], e[0], e[1])
    path.closeSubpath()
    return path


def _glow(cx, cy, rx, ry, stops):
    """(cx, cy)를 중심으로 하는 타원형 방사 그라디언트 붓."""
    g = QRadialGradient(QPointF(0, 0), 1.0)
    for at, col in stops:
        g.setColorAt(at, col)
    b = QBrush(g)
    b.setTransform(QTransform(rx, 0, 0, ry, cx, cy))
    return b


def _fade(rgb, alpha):
    return ((0.0, QColor(*rgb, alpha)), (1.0, QColor(*rgb, 0)))


def _crescent(outer, inner, zone):
    """(중심x, 중심y, 반지름x, 반지름y) 타원 outer에서 inner를 빼고 zone 타원으로 자른다."""
    def ellipse(cx, cy, rx, ry):
        e = QPainterPath()
        e.addEllipse(QPointF(cx, cy), rx, ry)
        return e
    return ellipse(*outer).subtracted(ellipse(*inner)).intersected(ellipse(*zone))


# ---------------------------------------------------------------- 몸
TEX_SIZE = 256   # 몸 무늬 텍스처 크기 (px)
TEX_SPAN = 1.05  # 텍스처가 덮는 범위: 몸 중심에서 반폭·반높이의 ±1.05배
_TEX = {}


def body_texture(tint="day"):
    """몸 무늬를 단위 좌표(몸 중심 0, 반폭·반높이 1)로 시간대마다 한 번만 그려 둔다.

    가운데가 투명하고 가장자리가 진한 물빛, 그늘진 오른쪽 아래, 안쪽 아래에 모인 빛,
    왼쪽 위 가장자리를 따라 휜 초승달 반사광, 반짝이 점, 오른쪽 아래 가장자리의 작은 반사.
    """
    if tint in _TEX:
        return _TEX[tint]
    c = TINTS[tint]
    img = QImage(TEX_SIZE, TEX_SIZE, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.translate(TEX_SIZE / 2, TEX_SIZE / 2)
    p.scale(TEX_SIZE / (2 * TEX_SPAN), TEX_SIZE / (2 * TEX_SPAN))
    box = QRectF(-TEX_SPAN, -TEX_SPAN, 2 * TEX_SPAN, 2 * TEX_SPAN)
    p.setBrush(_glow(0, 0, 1.02, 1.02, tuple(zip((0.0, 0.6, 0.86, 1.0), (QColor(*v) for v in c[:4])))))
    p.drawRect(box)
    lg = QLinearGradient(QPointF(-1, -1), QPointF(1, 1))
    lg.setColorAt(0.0, QColor(*WHITE, 35))
    lg.setColorAt(0.5, QColor(*WHITE, 0))
    lg.setColorAt(1.0, QColor(*c[5]))
    p.setBrush(lg)
    p.drawRect(box)
    p.setBrush(_glow(0.22, 0.6, 0.6, 0.34, ((0.0, QColor(240, 252, 255, 160)), (0.55, QColor(210, 242, 255, 55)),
                                            (1.0, QColor(210, 242, 255, 0)))))
    p.drawRect(box)
    p.setBrush(QColor(*WHITE, 250))
    p.drawEllipse(QPointF(-0.12, -0.7), 0.055, 0.055)
    # 초승달은 곡선이 매끄럽게 펴지도록 픽셀 크기로 만든다
    s = TEX_SIZE / (2 * TEX_SPAN)
    p.scale(1 / s, 1 / s)
    for glow, alpha, outer, inner, zone in (
            ((-0.45, -0.48, 0.55, 0.45), 240, (-0.04, -0.03, 0.84, 0.84), (0.1, 0.13, 0.8, 0.8),
             (-0.42, -0.5, 0.6, 0.48)),
            ((0.6, 0.5, 0.4, 0.35), 150, (0.0, 0.0, 0.9, 0.9), (-0.06, -0.07, 0.87, 0.87),
             (0.55, 0.45, 0.4, 0.35))):
        p.setBrush(_glow(*(v * s for v in glow), _fade(WHITE, alpha)))
        p.drawPath(_crescent(*(tuple(v * s for v in e) for e in (outer, inner, zone))))
    p.end()
    _TEX[tint] = img
    return img


_FLOOR = None


def _unit_rect(cx, cy, rx, ry, span=1.3):
    """_floor_images의 그림을 (cx, cy) 중심, 반지름 rx·ry 타원에 맞추는 사각형."""
    return QRectF(cx - span * rx, cy - span * ry, 2 * span * rx, 2 * span * ry)


def _floor_images():
    """바닥 그림자와 모인 빛: 반지름 1 타원 그라디언트를 ±1.3 범위로 그려 둔다."""
    global _FLOOR
    if _FLOOR is None:
        out = []
        for rgb, alpha in (((10, 40, 80), 75), ((235, 250, 255), 130)):
            img = QImage(160, 64, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setPen(Qt.NoPen)
            q.setBrush(_glow(80, 32, 80 / 1.3, 32 / 1.3, _fade(rgb, alpha)))
            q.drawRect(0, 0, 160, 64)
            q.end()
            out.append(img)
        _FLOOR = tuple(out)
    return _FLOOR


# ---------------------------------------------------------------- 얼굴
FACE_BOX = (-0.85, -0.45, 1.7, 1.0)   # 얼굴 그림이 덮는 범위 (몸 중심 기준, 반폭·반높이 단위)
FACE_RES = 3.0                        # 얼굴 그림 해상도 (논리 픽셀당 픽셀)
_FACES = OrderedDict()
FACE_CACHE = 300


def face_image(R, face, look, look_y):
    key = (R, face, look, look_y)
    img = _FACES.get(key)
    if img is not None:
        _FACES.move_to_end(key)
        return img
    bx, by, bw, bh = FACE_BOX
    img = QImage(math.ceil(bw * R * FACE_RES), math.ceil(bh * R * FACE_RES), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    q = QPainter(img)
    q.setRenderHint(QPainter.Antialiasing)
    q.scale(FACE_RES, FACE_RES)
    q.translate(-bx * R, -by * R)
    draw_face(q, 0.0, 0.0, R, R, R, face, look, look_y)
    q.end()
    _FACES[key] = img
    if len(_FACES) > FACE_CACHE:
        _FACES.popitem(last=False)
    return img


def _arc(p, x, y, w, h):
    """(x-w, y)에서 (x+w, y)까지, 가운데가 h만큼 내려가는(h<0이면 올라가는) 곡선."""
    path = QPainterPath(QPointF(x - w, y))
    path.quadTo(x, y + 2 * h, x + w, y)
    p.drawPath(path)


def _eye(p, kind, ex, ey, erx, ery, sx, look, line, R):
    if kind == "squint":                     # > <
        p.setPen(line)
        p.setBrush(Qt.NoBrush)
        w = erx * 1.3
        path = QPainterPath(QPointF(ex - sx * w, ey - ery * 0.7))
        path.lineTo(ex + sx * w * 0.6, ey)
        path.lineTo(ex - sx * w, ey + ery * 0.7)
        p.drawPath(path)
    elif kind == "blink":
        p.setPen(line)
        p.drawLine(QPointF(ex - erx, ey), QPointF(ex + erx, ey))
    elif kind == "happy" or (kind == "wink" and sx > 0):   # ^ ^
        p.setPen(line)
        p.setBrush(Qt.NoBrush)
        _arc(p, ex, ey + 0.2 * ery, erx * 1.2, -0.55 * ery)
    elif kind == "sleep":                    # 감은 눈 ︶
        p.setPen(line)
        p.setBrush(Qt.NoBrush)
        _arc(p, ex, ey, erx * 1.25, 0.45 * ery)
    elif kind == "drowsy":                   # 반쯤 감긴 눈
        p.setBrush(EYE)
        p.drawChord(QRectF(ex - erx, ey - ery, 2 * erx, 2 * ery), 180 * 16, 180 * 16)
        p.setPen(line)
        p.drawLine(QPointF(ex - erx * 1.15, ey), QPointF(ex + erx * 1.15, ey))
    elif kind == "love":
        p.setPen(QPen(QColor(170, 30, 70, 230), 0.8))
        p.setBrush(QColor(240, 60, 110, 245))
        p.drawPath(_heart_path(ex, ey, erx * 1.25))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(QPointF(ex - 0.45 * erx, ey - 0.35 * ery), 0.3 * erx, 0.22 * ery)
    elif kind == "star":
        p.setPen(QPen(QColor(150, 100, 20, 230), 0.8))
        p.setBrush(QColor(255, 215, 70, 250))
        p.drawPath(_star_path(ex, ey, erx * 1.6, 5, 0.48))
    elif kind == "dizzy":                    # 소용돌이
        p.setPen(QPen(EYE, max(1.2, 0.045 * R), Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        n = 28
        for i in range(n + 1):
            a = sx * i / n * 4.2 * math.pi
            rr = erx * 1.3 * i / n
            pt = QPointF(ex + rr * math.cos(a), ey + rr * math.sin(a) * ery / erx)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.drawPath(path)
    else:
        k = 1.35 if kind == "wide" else 1.0
        ky = {"focus": 0.8, "determined": 0.85, "angry": 0.75}.get(kind, 1.0)
        p.setBrush(EYE)
        p.drawEllipse(QPointF(ex, ey + (1 - ky) * ery), erx * k, ery * k * ky)
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawEllipse(QPointF(ex - 0.3 * erx + look * 0.15, ey - 0.3 * ery), 0.38 * erx, 0.3 * ery)
        if kind in ("focus", "determined", "angry", "sad"):
            p.setPen(line)
            tilt = {"focus": 0.3, "determined": 0.55, "angry": 0.9, "sad": -0.6}[kind]
            x0, x1 = ex - sx * 0.9 * erx, ex + sx * 1.1 * erx            # 바깥 → 안쪽
            y0 = ey - 1.75 * ery
            p.drawLine(QPointF(x0, y0), QPointF(x1, y0 + tilt * ery))
            p.setPen(Qt.NoPen)
        if kind == "sad" and sx > 0:          # 눈물 한 방울
            p.setPen(QPen(QColor(60, 130, 210, 220), 0.8))
            p.setBrush(QColor(170, 220, 255, 235))
            tx, ty = ex + 0.6 * erx, ey + 1.3 * ery
            tear = QPainterPath(QPointF(tx, ty - 0.5 * ery))
            tear.quadTo(tx + 0.5 * erx, ty + 0.3 * ery, tx, ty + 0.45 * ery)
            tear.quadTo(tx - 0.5 * erx, ty + 0.3 * ery, tx, ty - 0.5 * ery)
            p.drawPath(tear)
    p.setPen(Qt.NoPen)


def _mouth(p, kind, mx_, my_, hw, hh, R):
    pen = QPen(EYE, max(1.2, 0.045 * R), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if kind == "o":
        p.drawEllipse(QPointF(mx_, my_ + 0.02 * hh), 0.06 * hw, 0.07 * hh)
    elif kind == "small":
        p.drawEllipse(QPointF(mx_, my_ + 0.02 * hh), 0.035 * hw, 0.04 * hh)
    elif kind == "flat":
        p.drawLine(QPointF(mx_ - 0.06 * hw, my_ + 0.03 * hh), QPointF(mx_ + 0.06 * hw, my_ + 0.03 * hh))
    elif kind == "grin":                     # 활짝 D
        path = QPainterPath(QPointF(mx_ - 0.12 * hw, my_ - 0.005 * hh))
        path.quadTo(mx_, my_ + 0.2 * hh, mx_ + 0.12 * hw, my_ - 0.005 * hh)
        path.closeSubpath()
        p.setBrush(QColor(90, 40, 60, 235))
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 120, 140, 240))
        p.drawEllipse(QPointF(mx_, my_ + 0.085 * hh), 0.055 * hw, 0.03 * hh)
    elif kind == "cat":                      # ω
        w = 0.06 * hw
        _arc(p, mx_ - w, my_, w, 0.04 * hh)
        _arc(p, mx_ + w, my_, w, 0.04 * hh)
    elif kind == "wavy":                     # ~
        path = QPainterPath(QPointF(mx_ - 0.12 * hw, my_ + 0.03 * hh))
        path.cubicTo(mx_ - 0.06 * hw, my_ - 0.04 * hh, mx_ - 0.02 * hw, my_ + 0.1 * hh, mx_ + 0.03 * hw, my_ + 0.03 * hh)
        path.cubicTo(mx_ + 0.07 * hw, my_ - 0.03 * hh, mx_ + 0.1 * hw, my_ + 0.06 * hh, mx_ + 0.12 * hw, my_ + 0.03 * hh)
        p.drawPath(path)
    elif kind == "pout":                     # 삐죽 ∩
        _arc(p, mx_, my_ + 0.06 * hh, 0.06 * hw, -0.04 * hh)
    elif kind == "smirk":
        path = QPainterPath(QPointF(mx_ - 0.08 * hw, my_ + 0.03 * hh))
        path.quadTo(mx_ + 0.02 * hw, my_ + 0.06 * hh, mx_ + 0.1 * hw, my_ - 0.02 * hh)
        p.drawPath(path)
    elif kind == "tongue":
        _arc(p, mx_, my_, 0.09 * hw, 0.045 * hh)
        p.setPen(QPen(QColor(200, 70, 90, 230), 0.8))
        p.setBrush(QColor(255, 120, 140, 245))
        p.drawChord(QRectF(mx_ - 0.04 * hw + 0.03 * hw, my_ + 0.02 * hh, 0.08 * hw, 0.12 * hh), 180 * 16, 180 * 16)
    else:                                    # smile
        _arc(p, mx_, my_, 0.09 * hw, 0.045 * hh)


def draw_face(p, cx, cy, hw, hh, R, face, look, look_y):
    p.setPen(Qt.NoPen)
    lx = look * 0.14 * hw
    ey = cy + 0.02 * hh + look_y * 0.11 * hh
    erx = 0.085 * R * math.sqrt(hw / R)
    ery = 0.13 * R * (hh / R)
    line = QPen(EYE, max(1.5, 0.06 * R), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    blush = (45, 95, 150)[face.blush]
    p.setBrush(QColor(255, 130, 165, blush))
    for sx in (-1, 1):
        p.drawEllipse(QPointF(cx + lx + sx * 0.5 * hw, ey + 0.22 * hh), 0.12 * hw * (1 + 0.1 * face.blush),
                      0.07 * hh * (1 + 0.1 * face.blush))
    if face.blush >= 2:                       # 부끄러움 빗금
        p.setPen(QPen(QColor(230, 80, 120, 170), max(0.8, 0.03 * R)))
        for sx in (-1, 1):
            bx = cx + lx + sx * 0.5 * hw
            for k in (-1, 0, 1):
                p.drawLine(QPointF(bx + k * 0.05 * hw - 0.02 * hw, ey + 0.25 * hh),
                           QPointF(bx + k * 0.05 * hw + 0.02 * hw, ey + 0.19 * hh))
        p.setPen(Qt.NoPen)
    if face.eyewear != "sunglasses":
        for sx in (-1, 1):                    # 어두운 배경에서도 눈이 보이게 뒤에 은은한 빛
            ex = cx + lx + sx * 0.3 * hw
            p.setBrush(_glow(ex, ey, erx * 2.6, ery * 2.0, _fade(WHITE, 110)))
            p.drawEllipse(QPointF(ex, ey), erx * 2.6, ery * 2.0)
        for sx in (-1, 1):
            _eye(p, face.eyes, cx + lx + sx * 0.3 * hw, ey, erx, ery, sx, look, line, R)

    if face.eyewear == "glasses":            # 동그란 안경
        rim = erx * 2.05
        p.setPen(QPen(QColor(40, 40, 52, 235), max(1.3, 0.05 * R)))
        p.setBrush(QColor(*WHITE, 45))
        for sx in (-1, 1):
            p.drawEllipse(QPointF(cx + lx + sx * 0.3 * hw, ey), rim, rim * 0.92)
        gap_l, gap_r = cx + lx - 0.3 * hw + rim, cx + lx + 0.3 * hw - rim
        p.setBrush(Qt.NoBrush)
        _arc(p, (gap_l + gap_r) / 2, ey - 0.2 * rim, (gap_r - gap_l) / 2, -0.15 * rim)
    elif face.eyewear == "sunglasses":       # 까만 선글라스
        p.setPen(QPen(QColor(15, 15, 20, 245), max(1.2, 0.045 * R)))
        p.setBrush(QColor(20, 22, 30, 245))
        for sx in (-1, 1):
            x = cx + lx + sx * 0.3 * hw
            lens = QPainterPath()
            lens.addRoundedRect(QRectF(x - 0.2 * hw, ey - 0.13 * hh, 0.4 * hw, 0.24 * hh), 0.08 * hw, 0.08 * hw)
            p.drawPath(lens)
        p.drawLine(QPointF(cx + lx - 0.1 * hw, ey - 0.08 * hh), QPointF(cx + lx + 0.1 * hw, ey - 0.08 * hh))
        p.setPen(QPen(QColor(255, 255, 255, 150), max(1.0, 0.035 * R)))
        for sx in (-1, 1):
            x = cx + lx + sx * 0.3 * hw
            p.drawLine(QPointF(x - 0.12 * hw, ey - 0.02 * hh), QPointF(x - 0.04 * hw, ey - 0.1 * hh))
    p.setPen(Qt.NoPen)
    _mouth(p, face.mouth, cx + lx, ey + 0.3 * hh, hw, hh, R)


# ---------------------------------------------------------------- 한 마리 전체
def draw_pet(p, pet, ox=0.0, oy=0.0, support_y=None):
    pts = pet.points() - (ox, oy)
    path = smooth_path(pts)
    mn, mx = pts.min(0), pts.max(0)
    cx, cy = (mn + mx) / 2.0
    hw, hh = (mx - mn) / 2.0
    R = pet.radius
    p.setPen(Qt.NoPen)
    p.setRenderHint(QPainter.SmoothPixmapTransform)

    # 바닥 그림자, 닿아 있으면 방울이 모아 비춘 밝은 점
    if support_y is not None:
        sy = support_y - oy
        gap = sy - mx[1]
        k = max(0.0, 1.0 - gap / (3.0 * R))
        if k > 0:
            shadow, caustic = _floor_images()
            sw = hw * (1.1 - 0.3 * (1 - k))
            p.setOpacity(k)
            p.drawImage(_unit_rect(cx + 0.15 * hw, sy - 0.02 * R, sw, 0.17 * R), shadow)
            p.setOpacity(1.0)
            if gap < 3:
                p.drawImage(_unit_rect(cx + 0.3 * hw, sy - 0.04 * R, 0.4 * hw, 0.07 * R), caustic)

    # 몸: 구워 둔 물빛 무늬를 몸 크기에 맞춰 입히고 외곽선을 긋는다
    tint = TINTS[pet.tint]
    tex = QBrush(body_texture(pet.tint))
    k = 2.0 * TEX_SPAN / TEX_SIZE
    tex.setTransform(QTransform(k * hw, 0, 0, k * hh, cx - TEX_SPAN * hw, cy - TEX_SPAN * hh))
    p.setPen(QPen(QColor(*tint[4]), 1.2))
    p.setBrush(tex)
    p.drawPath(path)
    # 가장자리 안쪽 은은한 빛: 외곽선을 조금 안으로 들인 곡선
    d = pts - pts.mean(0)
    inset = pts - d / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None] * 1.6
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(*WHITE, 60), 1.8))
    p.drawPath(smooth_path(inset))

    # 얼굴과 머리 소품: 몸이 돌면 같이 돈다
    p.save()
    if pet.angle:
        p.translate(cx, cy)
        p.rotate(pet.angle)
        p.translate(-cx, -cy)
    bx, by, bw, bh = FACE_BOX
    face = face_image(R, pet.face, round(pet.look * 4) / 4, round(pet.look_y * 4) / 4)
    p.drawImage(QRectF(cx + bx * hw, cy + by * hh, bw * hw, bh * hh), face)
    hat = pet.hat
    if hat:
        props.draw_hat(p, hat, cx, cy, hw, hh, R, pet.clock)
    p.restore()

    prop = pet.prop
    if prop:
        bh_ = pet.behavior
        props.draw_prop(p, prop, cx, cy, hw, hh, R, mx[1], pet.clock, bh_.beat, bh_.kernel)


def draw_zzz(p, pet, ox=0.0, oy=0.0):
    """잠든 방울이 머리 위로 떠오르는 z z Z."""
    R = pet.radius
    pts = pet.points()
    top = float(pts[:, 1].min()) - oy
    right = float(pts[:, 0].max()) - ox
    font = QFont("Segoe UI", 1)
    for i in range(3):
        t = (pet.clock / 2.4 + i / 3.0) % 1.0
        size = (0.28 + 0.22 * i / 2 + 0.15 * t) * R
        font.setPixelSize(max(6, int(size)))
        font.setBold(True)
        p.setFont(font)
        alpha = int(230 * math.sin(math.pi * t))
        x = right - 0.55 * R + 0.4 * R * t + 0.1 * R * i
        y = top + 0.15 * R - 0.85 * R * t
        p.setPen(QColor(255, 255, 255, alpha // 2))
        p.drawText(QPointF(x + 0.6, y + 0.6), "z" if i < 2 else "Z")
        p.setPen(QColor(60, 120, 200, alpha))
        p.drawText(QPointF(x, y), "z" if i < 2 else "Z")


def make_icon(cfg, size=64):
    """트레이 아이콘: 가만히 있는 방울이를 그린다."""
    from pet import Pet
    pet = Pet(0, 0, cfg)
    pet.tint = "day"
    r = pet.radius
    px = QPixmap(size, size)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    s = (size - 4) / (2.15 * r)
    p.translate(size / 2, size / 2)
    p.scale(s, s)
    draw_pet(p, pet)
    p.end()
    return QIcon(px)
