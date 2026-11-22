"""강체 운동: 중력, 공기저항, 벽·바닥·창 윗변 충돌, 탄 창 따라가기, 던지기 속도 추정.

좌표는 Qt 논리 픽셀, y는 아래쪽이 +.
"""
import math
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Platform:
    """올라설 수 있는 수평선. key는 'floor'(작업표시줄 윗변), 창 핸들, 또는 'glass:…'(OneGlass 유리).

    rc > 0이면 양 끝이 반경 rc인 둥근 모서리다 (OneGlass 독 캡슐·패널). 몸은 윗변을 걷다가 모서리 호를 따라
    slope(라디안) 기울기까지 내려간다. 몸 중심은 호에서 몸 반지름만큼 떨어진 곡선(테두리 바깥 둘레)을 따른다.
    """
    key: object
    y: float
    x1: float
    x2: float
    rc: float = 0.0
    slope: float = 0.0

    def _arc(self):
        """양쪽 모서리 호 중심의 x (폭이 2rc보다 좁으면 가운데 하나)."""
        a, z = self.x1 + self.rc, self.x2 - self.rc
        if a > z:
            a = z = 0.5 * (self.x1 + self.x2)
        return a, z

    def span(self, r):
        """몸 중심이 이 면 위에 서 있을 수 있는 x 범위."""
        if self.rc <= 0:
            return self.x1, self.x2
        a, z = self._arc()
        k = (self.rc + r) * math.sin(self.slope)
        return a - k, z + k

    def contact(self, x, r):
        """몸 중심이 x일 때 몸 바닥(발밑) 높이. 평평한 곳은 y, 둥근 모서리에서는 호를 따라 내려간다.
        span 밖이면 None."""
        lo, hi = self.span(r)
        if not lo <= x <= hi:
            return None
        if self.rc <= 0:
            return self.y
        a, z = self._arc()
        dx = a - x if x < a else (x - z if x > z else 0.0)
        if dx <= 0:
            return self.y
        R = self.rc + r
        return self.y + self.rc - math.sqrt(max(0.0, R * R - dx * dx)) + r

    def tilt(self, x, r):
        """둥근 모서리에서 면의 기울기 (라디안, 왼쪽 어깨는 -, 오른쪽 어깨는 +). 평평하면 0."""
        if self.rc <= 0:
            return 0.0
        a, z = self._arc()
        R = self.rc + r
        if x < a:
            return -math.asin(min(1.0, (a - x) / R))
        if x > z:
            return math.asin(min(1.0, (x - z) / R))
        return 0.0


def ground_bottom(pl, x, r):
    """면 pl 위에서 몸 중심이 x일 때 발밑 높이 (범위 밖이면 가장 가까운 끝의 높이)."""
    c = pl.contact(x, r)
    if c is None:
        lo, hi = pl.span(r)
        c = pl.contact(min(max(x, lo), hi), r)
    return pl.y if c is None else c


@dataclass
class World:
    left: float
    top: float
    right: float
    floor: float
    platforms: list = field(default_factory=list)  # 창 윗변 (바닥 제외)
    live: object = None  # live(key) -> Platform | None : 탄 창의 지금 위치

    def floor_platform(self):
        return Platform("floor", self.floor, self.left, self.right)


class Body:
    def __init__(self, x, y, r):
        self.x = x
        self.y = y
        self.vx = 0.0
        self.vy = 0.0
        self.r = r
        self.ground = None   # 서 있는 Platform, 공중이면 None
        self.walk_vx = 0.0   # 걷기 속도 (서 있는 면 기준)
        self.slip = 0.0      # 서 있는 면에 대한 상대 속도
        self.pvx = 0.0       # 서 있는 면의 속도 (부드럽게 추정)
        self.pvy = 0.0
        self.recent = None   # 막 떨어져 나온 창. 다시 내려앉을 때 지금 위치로 판정한다
        self.wall = 0        # 붙어 있는 화면 벽: -1 왼쪽, +1 오른쪽, 0 없음
        self.climb_vy = 0.0  # 벽에서 기어가려는 속도 (위가 -)
        self.impact = 0.0    # 이번 스텝에 부딪힌 가장 센 수직 속도
        self.impact_side = None   # floor | left | right | top
        self.last_hit = None      # 이번 스텝에 부딪힌 윗변

    @property
    def bottom(self):
        return self.y + self.r


def _impact(vn, vt, e, mu):
    """면으로 들어가는 속도 vn(>0)과 접선 속도 vt를 충돌 후 값으로 바꾼다 (쿨롱 마찰 충격량)."""
    jn = (1.0 + e) * vn
    vt -= math.copysign(min(abs(vt), mu * jn), vt)
    return -e * vn, vt


def _hit(b, vn, side):
    if vn > b.impact:
        b.impact, b.impact_side = vn, side


def _land_on(b, w, old_bottom):
    """old_bottom에서 지금 bottom 사이에 지나친 윗변 가운데 가장 높은 것."""
    hit = None
    cands = [w.floor_platform()] + w.platforms
    if b.recent is not None and w.live:
        cur = w.live(b.recent)
        if cur is not None:
            cands.append(cur)
    r = b.r
    best = None
    for pl in cands:
        c = pl.contact(b.x, r)               # 둥근 모서리면 호 위의 높이
        if (c is not None and old_bottom <= c + 0.5 <= b.bottom + 0.5
                and pl.y - w.top >= 2 * r and (hit is None or c < best)):
            hit, best = pl, c
    if hit is None and b.bottom > w.floor:   # 화면이 바뀌는 등 바닥 아래로 빠졌을 때
        hit = w.floor_platform()
    return hit


def _settle(b, hit):
    b.y = ground_bottom(hit, b.x, b.r) - b.r
    b.vy = 0.0
    b.ground = hit
    b.recent = None
    b.slip, b.pvx, b.pvy = b.vx, 0.0, 0.0


def step_air(b, dt, w, p):
    """공중 한 스텝. 착지하면 그 Platform을 돌려준다. 부딪힌 세기는 b.impact에 남긴다."""
    b.impact, b.impact_side = 0.0, None
    b.vy += p["gravity"] * dt
    k = max(0.0, 1.0 - p["air_drag"] * dt)
    b.vx *= k
    b.vy *= k
    old_bottom = b.bottom
    b.x += b.vx * dt
    b.y += b.vy * dt
    r, e, ew, mu = b.r, p["restitution"], p["wall_restitution"], p["friction"]

    if b.x - r < w.left:
        b.x = w.left + r
        if b.vx < 0:
            _hit(b, -b.vx, "left")
            vn, b.vy = _impact(-b.vx, b.vy, ew, mu * 0.3)
            b.vx = -vn
    elif b.x + r > w.right:
        b.x = w.right - r
        if b.vx > 0:
            _hit(b, b.vx, "right")
            vn, b.vy = _impact(b.vx, b.vy, ew, mu * 0.3)
            b.vx = vn
    if b.y - r < w.top:
        b.y = w.top + r
        if b.vy < 0:
            _hit(b, -b.vy, "top")
            vn, b.vx = _impact(-b.vy, b.vx, ew, mu * 0.3)
            b.vy = -vn

    if b.vy <= 0:
        return None
    hit = _land_on(b, w, old_bottom)
    if hit is None:
        return None
    _hit(b, b.vy, "floor")
    b.last_hit = hit
    b.y = ground_bottom(hit, b.x, r) - r
    vn, b.vx = _impact(b.vy, b.vx, e, mu)
    b.vy = vn
    if -b.vy < p["rest_speed"]:
        _settle(b, hit)
        return hit
    return None


def step_wall(b, dt, w, p, grip):
    """화면 벽에 붙어 있을 때 한 스텝. b.climb_vy를 마찰 한도(grip·g) 안에서 따라 오르내린다.

    내려가다 바닥이나 창 윗변에 닿으면 그 위에 서고 'land'를 돌려준다.
    """
    r = b.r
    a = grip * p["gravity"] * dt
    b.vy += max(-a, min(a, b.climb_vy - b.vy))
    old_bottom = b.bottom
    b.y += b.vy * dt
    b.x = w.left + r if b.wall < 0 else w.right - r
    b.vx = 0.0
    if b.y - r < w.top:
        b.y = w.top + r
        b.vy = max(b.vy, 0.0)
    if b.vy >= 0:
        hit = _land_on(b, w, old_bottom)
        if hit is not None:
            b.wall = 0
            _settle(b, hit)
            return "land"
    return None


def ballistic(x0, y0, xt, yt, g, clearance):
    """(x0, y0)에서 (xt, yt)로 떨어지는 포물선 초기 속도. 꼭대기는 두 점 중 높은 쪽보다 clearance 위."""
    ya = min(y0, yt) - clearance
    vy = -math.sqrt(2.0 * g * (y0 - ya))
    t = -vy / g + math.sqrt(2.0 * (yt - ya) / g)
    return (xt - x0) / t, vy


def _leave(b, reason):
    b.recent = b.ground.key if b.ground.key != "floor" else None
    b.ground = None
    b.vx = b.pvx + b.slip
    b.vy = b.pvy
    return reason


def step_ground(b, dt, w, p, wp):
    """서 있을 때 한 스텝. 떨어지게 되면 이유('lost', 'dropped', 'edge')를 돌려준다.

    탄 창이 움직인 만큼은 그대로 실어 나르고, 창의 가속도가 마찰 한도(grip·g)를 넘는
    만큼만 미끄러진다. 창 위치는 띄엄띄엄 바뀌므로 속도는 짧은 지수평균으로 추정한다.
    """
    pl = b.ground
    dx = dy = 0.0
    if pl.key == "floor":
        pl = b.ground = w.floor_platform()
        grip = p["friction"] * 3.0
    else:
        cur = w.live(pl.key) if w.live else None
        if cur is None:                      # 최소화·닫힘·숨김
            return _leave(b, "lost")
        if abs((cur.x2 - cur.x1) - (pl.x2 - pl.x1)) < 1.0:   # 크기 조절은 이동으로 치지 않는다
            dx = cur.x1 - pl.x1
        dy = cur.y - pl.y
        pl = b.ground = cur
        grip = wp["grip"]

    k = min(1.0, dt / 0.08)
    old = b.pvx
    b.pvx += (dx / dt - b.pvx) * k
    b.pvy += (dy / dt - b.pvy) * k
    lim = grip * p["gravity"]
    ap = (b.pvx - old) / dt
    if abs(ap) > lim:                        # 창이 급하게 움직이면 몸이 뒤처진다
        b.slip -= math.copysign(abs(ap) - lim, ap) * dt
    a = lim * dt
    b.slip += max(-a, min(a, b.walk_vx - b.slip))
    r = b.r
    th = pl.tilt(b.x, r)                     # 둥근 모서리에서는 호를 따라 걸으니 가로로는 덜 나아간다
    b.x += dx + b.slip * dt * math.cos(th)
    b.vx = b.pvx + b.slip
    b.vy = b.pvy

    if b.x - r < w.left:
        b.x = w.left + r
        b.slip = max(b.slip, 0.0)
    elif b.x + r > w.right:
        b.x = w.right - r
        b.slip = min(b.slip, 0.0)
    if b.pvy > wp["drop_speed"]:             # 창이 너무 빨리 내려가면 몸이 따라가지 못한다
        b.y = ground_bottom(pl, b.x, r) - r
        return _leave(b, "dropped")
    c = pl.contact(b.x, r)
    if c is None:
        b.y = ground_bottom(pl, b.x, r) - r
        reason = _leave(b, "edge")
        th = pl.tilt(b.x, r)                 # 둥근 어깨에서 미끄러져 나가면 비탈 방향으로
        if th:
            sp = abs(b.slip)
            b.vx = b.pvx + math.copysign(sp * math.cos(th), th)
            b.vy = b.pvy + sp * math.sin(abs(th))
        return reason
    b.y = c - r
    return None


class ThrowEstimator:
    """드래그 중 최근 커서 위치로 놓는 순간의 속도를 추정한다 (최소제곱 기울기)."""

    def __init__(self, window=0.1, max_speed=5000.0):
        self.window = window
        self.max_speed = max_speed
        self.samples = deque(maxlen=128)

    def reset(self):
        self.samples.clear()

    def add(self, t, x, y):
        self.samples.append((t, x, y))

    def velocity(self, t_now):
        pts = [s for s in self.samples if t_now - s[0] <= self.window]
        if len(pts) < 2:
            return 0.0, 0.0
        n = len(pts)
        tm = sum(s[0] for s in pts) / n
        xm = sum(s[1] for s in pts) / n
        ym = sum(s[2] for s in pts) / n
        tt = sum((s[0] - tm) ** 2 for s in pts)
        if tt < 1e-9:
            return 0.0, 0.0
        vx = sum((s[0] - tm) * (s[1] - xm) for s in pts) / tt
        vy = sum((s[0] - tm) * (s[2] - ym) for s in pts) / tt
        sp = math.hypot(vx, vy)
        if sp > self.max_speed:
            vx, vy = vx * self.max_speed / sp, vy * self.max_speed / sp
        return vx, vy
