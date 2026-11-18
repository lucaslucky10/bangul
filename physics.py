"""강체 운동: 중력, 공기저항, 벽·바닥·창 윗변 충돌, 탄 창 따라가기, 던지기 속도 추정.

좌표는 Qt 논리 픽셀, y는 아래쪽이 +.
"""
import math
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Platform:
    """올라설 수 있는 수평선. key는 'floor'(작업표시줄 윗변) 또는 창 핸들."""
    key: object
    y: float
    x1: float
    x2: float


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
    for pl in cands:
        if (pl.x1 <= b.x <= pl.x2 and old_bottom <= pl.y + 0.5 <= b.bottom + 0.5
                and pl.y - w.top >= 2 * r and (hit is None or pl.y < hit.y)):
            hit = pl
    if hit is None and b.bottom > w.floor:   # 화면이 바뀌는 등 바닥 아래로 빠졌을 때
        hit = w.floor_platform()
    return hit


def _settle(b, hit):
    b.y = hit.y - b.r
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
    b.y = hit.y - r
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
    b.x += dx + b.slip * dt
    b.y = pl.y - b.r
    b.vx = b.pvx + b.slip
    b.vy = b.pvy

    r = b.r
    if b.x - r < w.left:
        b.x = w.left + r
        b.slip = max(b.slip, 0.0)
    elif b.x + r > w.right:
        b.x = w.right - r
        b.slip = min(b.slip, 0.0)
    if b.pvy > wp["drop_speed"]:             # 창이 너무 빨리 내려가면 몸이 따라가지 못한다
        return _leave(b, "dropped")
    if not (pl.x1 <= b.x <= pl.x2):
        return _leave(b, "edge")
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
