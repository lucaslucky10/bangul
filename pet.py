"""방울이 한 마리: 강체 운동 + 소프트바디 + 행동 + 감정·효과·말풍선을 묶는다."""
import math
import random
from collections import deque, namedtuple

import numpy as np

from behavior import CHASE, CLIMB, FLEE, HELD, SIT, SLEEP, Behavior, Senses
from effects import Effects
from interact import CursorWatch
from lines import pick
from physics import Body, ThrowEstimator, ground_bottom, step_air, step_ground, step_wall
from reactions import REACTIONS
from render import tint_for_hour
from softbody import SoftBody

Face = namedtuple("Face", "eyes mouth blush eyewear")

# 잠깐 지나가는 감정: 눈, 입, 볼
EMOTES = {
    "startle": ("wide", "o", 0),
    "ouch": ("squint", "pout", 0),
    "dizzy": ("dizzy", "wavy", 0),
    "petted": ("happy", "cat", 2),
    "joy": ("happy", "grin", 1),
    "angry": ("angry", "pout", 1),
}
NOTES = "♪♫♬"
NUMS = "0123456789+-×÷=%"
CODE = "01{};</>$#"
PAINT = ((240, 70, 80), (250, 200, 60), (80, 170, 240), (110, 200, 110), (190, 110, 230))


class Pet:
    def __init__(self, x, y, cfg, rng=None):
        self.cfg = cfg
        self.rng = rng or random.Random()
        r = cfg["pet"]["radius"]
        self.body = Body(x, y, r)
        self.soft = SoftBody(r, cfg["pet"]["points"], cfg["softbody"])
        self.behavior = Behavior(cfg["behavior"], self.rng)
        ph = cfg["physics"]
        self.throw = ThrowEstimator(ph["throw_window"], ph["max_throw_speed"])
        self.watch = CursorWatch(cfg["fun"])
        self.fx = Effects(self.rng)
        self.held = False
        self._grab_offset = (0.0, 0.0)
        self._grab_target = (x, y)
        self._miss = 0              # 탄 창 윗변이 가려져 있던 연속 횟수
        self._world = None
        self.last_event = None      # 마지막 스텝의 물리 사건 (land, lost, dropped, edge)
        self.support_y = None       # 바로 아래 받쳐 주는 면 (그림자를 그릴 곳)
        # 얼굴·감정
        self.look = 0.0             # 시선 (-1 왼쪽 … 1 오른쪽)
        self.look_y = 0.0           # 시선 (-1 위 … 1 아래)
        self.blink = 0.0
        self._next_blink = self.rng.uniform(2.0, 5.0)
        self.squint = 0.0
        self.emote = None           # EMOTES 가운데 하나
        self._emote_t = 0.0
        self.marks = {}             # 머리 위 표시 → 남은 시간
        self.mark_len = {}
        self.bubble = None          # [대사, 남은 시간]
        self._say_cool = 0.0
        self.angle = 0.0            # 몸 기울기 (도)
        self.rest_angle = 0.0       # 가만히 있을 때의 기울기: 둥근 유리 모서리 위에서는 비탈만큼 기운다
        self.spin = 0.0             # 공중에서 도는 속도 (도/s)
        self._ang_v = 0.0
        self._shakes = deque()      # 잡고 흔든 방향 전환 시각
        self._shake_sign = 0
        self._shaken_at = -99.0
        self._angry_after = False    # 어지러움이 끝나면 화낸다
        self._trail = 0.0
        self._bounce = None         # (남은 시간, 튀어 오를 속도): 세게 떨어지면 잠깐 눌렸다가 튄다
        self._heart_t = 0.0
        self._purr_t = 0.0
        self.tint = "day"
        self.dirty = True
        self.last_rect = None       # 오버레이가 지난번에 다시 그린 영역
        self.sprite = None          # 오버레이가 재사용하는 그림 (모양이 그대로일 때)
        self.clock = 0.0            # 애니메이션 시계
        self.badge = 0              # 확인하지 않은 일정 수 (머리 위 숫자)
        self.hold_still = False     # 알림 카드·비서 창이 떠 있는 동안은 돌아다니지 않는다

    # ---- 위치 ----
    @property
    def radius(self):
        return self.body.r

    def points(self):
        return self.soft.pos + (self.body.x, self.body.y)

    def bounds(self, margin=4.0):
        """다시 그릴 영역. 바닥 그림자, 머리 위 표시, 입자까지 넣는다."""
        p = self.points()
        mn, mx = p.min(0) - margin, p.max(0) + margin
        x1, y1, x2, y2 = float(mn[0]), float(mn[1]), float(mx[0]), float(mx[1])
        R = self.radius
        if self.support_y is not None:
            pad = 0.3 * (x2 - x1)
            x1, x2 = x1 - pad, x2 + pad
            y2 = max(y2, self.support_y + 0.3 * R)
        if self.behavior.state == SLEEP or self.marks:   # 머리 위 Zzz·표시
            y1 -= 1.4 * R
            x1 -= 0.5 * R
            x2 += 1.2 * R
        if self.hat == "beret" or self.hat == "headphones":
            y1 -= 0.4 * R
            x1 -= 0.2 * R
            x2 += 0.2 * R
        if self.prop:
            x1 -= 0.3 * R
            x2 += 0.5 * R
            y1 -= 0.3 * R
        if self.badge:
            x2 += 0.5 * R
            y1 -= 0.5 * R
        box = self.fx.bbox()
        if box:
            x1, y1, x2, y2 = min(x1, box[0]), min(y1, box[1]), max(x2, box[2]), max(y2, box[3])
        return x1, y1, x2, y2

    def contains(self, px, py, margin=3.0):
        b = self.body
        if math.hypot(px - b.x, py - b.y) > 2.2 * b.r:
            return False
        p = self.points()
        c = p.mean(0)
        d = p - c
        p = c + d * (1.0 + margin / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6))[:, None]
        x, y = p[:, 0], p[:, 1]
        xn, yn = np.roll(x, -1), np.roll(y, -1)
        cross = (y > py) != (yn > py)
        xi = x + (py - y) * (xn - x) / np.where(yn == y, 1e-9, yn - y)
        return bool(np.count_nonzero(cross & (px < xi)) % 2)

    # ---- 말·표시·감정 ----
    def say(self, key, force=False):
        sp = self.cfg["speech"]
        if not sp["enabled"] or (not force and (self._say_cool > 0 or self.rng.random() > sp["chance"])):
            return
        text = pick(self.rng, key)
        if text:
            self.bubble = [text, sp["duration"]]
            self._say_cool = sp["min_gap"]
            self.dirty = True

    def say_text(self, text, duration=4.0):
        """정해진 대사가 아닌 글을 말풍선으로 (비서가 쓴다). 줄바꿈은 \\n."""
        if not text:
            return
        self.bubble = [text, duration]
        self._say_cool = self.cfg["speech"]["min_gap"]
        self.dirty = True

    def attention(self, strong=False):
        """알릴 게 있다: 자고 있으면 깨고, 느낌표를 띄우며 들썩인다 (strong이면 폴짝 뛴다)."""
        bh, b = self.behavior, self.body
        if bh.state == SLEEP:
            bh._wake(surprised=True)
        self.mark("exclaim", 1.6)
        if strong and b.ground is not None and not self.held:
            b.ground = None
            b.vx, b.vy = 0.0, -430.0
            bh.on_release()
        else:
            self.soft.kick(0.0, -150.0, self.soft.pos[:, 1] < 0)
        self.dirty = True

    def mark(self, name, duration):
        self.marks[name] = self.mark_len[name] = duration
        self.dirty = True

    def set_emote(self, name, duration):
        if self.emote == "dizzy" and name != "dizzy" and self._emote_t > 0.3:
            return                                       # 어지러운 게 먼저
        self.emote, self._emote_t = name, duration
        self.dirty = True

    # ---- 마우스 ----
    def grab(self, px, py, t):
        b = self.body
        self._bounce = None
        self.held = True
        b.ground = None
        b.wall = 0
        self.spin = 0.0
        self._grab_offset = (px - b.x, py - b.y)
        self._grab_target = (px, py)
        self.throw.reset()
        self.throw.add(t, px, py)
        self._shakes.clear()
        self.soft.pin_nearest(px - b.x, py - b.y)
        self.behavior.on_grab()
        self.say("grab")
        self.dirty = True

    def drag(self, px, py, t):
        self._grab_target = (px, py)
        self.throw.add(t, px, py)

    def _near_wall(self, world):
        b, k = self.body, 1.3 * self.body.r
        if world is None or b.bottom > world.floor - 0.6 * b.r:
            return 0
        if b.x - world.left <= k:
            return -1
        if world.right - b.x <= k:
            return 1
        return 0

    def stick_to_wall(self, side):
        b = self.body
        b.wall, b.ground = side, None
        b.vx = b.vy = b.climb_vy = 0.0
        self.spin = 0.0
        self.soft.kick(side * 160.0, 0.0)                 # 철썩 붙으며 납작
        self.fx.burst("drop", b.x + side * b.r, b.y, 4, 160, 180.0 if side > 0 else 0.0, 120, size=(1.2, 2.2))
        self.behavior.on_wall(self)
        self.say("wall", force=True)

    def release(self, t, throw=True):
        b = self.body
        self.held = False
        vx, vy = self.throw.velocity(t) if throw else (0.0, 0.0)
        self.soft.unpin()
        self.behavior.on_release()
        side = self._near_wall(self._world)
        if side and math.hypot(vx, vy) < self.cfg["fun"]["wall_stick_speed"]:
            self.stick_to_wall(side)                     # 벽에 갖다 대고 놓으면 붙는다
            return
        b.vx, b.vy = vx, vy
        speed = math.hypot(vx, vy)
        if speed > 500:
            self.spin = max(-900.0, min(900.0, vx * 0.4 + self.rng.uniform(-60, 60)))
        if speed > 1400:
            self.say("wee", force=True)

    def poke(self, px, py):
        b = self.body
        self.soft.poke(px - b.x, py - b.y)
        self.squint = 0.4
        self.behavior.on_poke(self)
        self.dirty = True

    def cheer(self):
        """더블클릭: 신나서 높이 뛰며 한 바퀴."""
        b = self.body
        if self.behavior.state == SLEEP:
            self.behavior.on_poke(self)
            return
        if b.ground is None or self.held:
            return
        b.ground = None
        b.vx, b.vy = 0.0, -760.0
        self.spin = self.rng.choice((-1, 1)) * 330.0
        self.behavior.on_release()
        self.set_emote("joy", 1.4)
        self.fx.burst("star", b.x, b.y - b.r, 6, 260, -90, 160, life=(0.5, 0.9), size=(3.0, 5.0),
                      spin=self.rng.uniform(0, 90))
        self.say("cheer", force=True)

    def knock(self, nx, ny, speed, at):
        """커서가 몸을 휙 뚫고 지나갔다: 그 방향으로 밀려난다."""
        b = self.body
        if self.behavior.state == SLEEP:
            self.behavior.on_poke(self)
        imp = min(650.0, 0.3 * speed)
        if b.wall:
            side, b.wall = b.wall, 0
            b.vx, b.vy = -side * imp * 0.6 + nx * imp * 0.4, ny * imp * 0.5 - 100.0
        elif b.ground is not None:
            b.ground = None
            b.vx = b.vx + nx * imp
            b.vy = min(-180.0, ny * imp * 0.5 - 0.5 * imp)
        else:
            b.vx += nx * imp * 0.7
            b.vy += ny * imp * 0.7
        self.behavior.on_release()
        self.spin = nx * imp * 0.8
        self.soft.poke(at[0] - b.x, at[1] - b.y, strength=320.0)
        self.set_emote("ouch", 0.6)
        self.say("knock")

    def startle(self):
        b = self.body
        if self.behavior.state == SLEEP:
            return
        self.behavior.surprise = 0.7
        self.mark("exclaim", 0.9)
        if b.ground is not None:
            b.ground = None
            b.vy = -330.0
            self.behavior.on_release()
        self.say("startle")

    def petted(self, dt):
        """쓰다듬는 중 (매 스텝)."""
        asleep = self.behavior.state == SLEEP
        if not asleep:
            if self.emote != "petted":
                self.say("petted", force=True)
            self.set_emote("petted", 0.7)
        self._heart_t += dt
        if self._heart_t > 0.4:
            self._heart_t = 0.0
            b = self.body
            self.fx.add("heart", b.x + self.rng.uniform(-0.6, 0.6) * b.r, b.y - b.r, 0.0, -60.0,
                        1.3, 0.13 * b.r, spin=self.rng.uniform(0, 6))
        self._purr_t += dt
        if self._purr_t > 0.12 and not asleep:       # 골골 떨림
            self._purr_t = 0.0
            self.soft.kick(self.rng.uniform(-8, 8), 6.0, self.soft.pos[:, 1] < 0)

    def get_dizzy(self, duration=4.0):
        self.set_emote("dizzy", duration)
        self.mark("stars", duration)
        self.say("dizzy", force=True)

    def drip(self):
        b = self.body
        self.fx.add("drop", b.x - b.wall * 0.4 * b.r, b.y + 0.8 * b.r, 0.0, 20.0, 1.5, 1.8)

    def reaction_fx(self, kind):
        b, R, rnd = self.body, self.body.r, self.rng.uniform
        top = b.y - R
        if kind == "note":
            self.fx.add("note", b.x + rnd(-0.7, 0.7) * R, top, 0.0, -45.0, 1.8, 0.14 * R,
                        text=self.rng.choice(NOTES), spin=rnd(0, 6))
        elif kind == "num":
            self.fx.add("num", b.x + rnd(-0.6, 0.6) * R, top, 0.0, -40.0, 1.5, 0.11 * R,
                        text=self.rng.choice(NUMS), spin=rnd(0, 6))
        elif kind == "code":
            self.fx.add("code", b.x + rnd(-0.7, 0.7) * R, top + 0.2 * R, 0.0, -35.0, 1.6, 0.11 * R,
                        text=self.rng.choice(CODE), spin=rnd(0, 6))
        elif kind == "paint":
            self.fx.add("paint", b.x + 0.8 * R, b.y, rnd(-60, 60), rnd(-220, -120), 1.0, 2.2,
                        color=self.rng.choice(PAINT) + (230,))
        elif kind == "spark":
            a = rnd(0, 2 * math.pi)
            self.fx.add("spark", b.x + 1.1 * R * math.cos(a), b.y - 0.3 * R + 0.9 * R * math.sin(a), 0, 0,
                        0.7, 0.16 * R, spin=rnd(0, 6))
        elif kind == "heart":
            self.fx.add("heart", b.x + rnd(-0.6, 0.6) * R, top, 0.0, -55.0, 1.4, 0.12 * R, spin=rnd(0, 6))
        elif kind == "sweat":
            self.mark("sweat", 1.6)
        elif kind == "zap":
            self.fx.add("zap", b.x + rnd(-0.7, 0.7) * R, top + 0.1 * R, 0.0, -40.0, 1.5, 0.13 * R,
                        text="⚡", spin=rnd(0, 6))

    # ---- 시뮬레이션 ----
    def step(self, dt, world, senses=None):
        self._world = world
        s = senses or Senses()
        b = self.body
        ph = self.cfg["physics"]
        fun = self.cfg["fun"]
        x0, y0 = b.x, b.y
        pvx, pvy = b.vx, b.vy
        self.last_event = None
        b.impact = 0.0

        if self.held:
            r = b.r
            tx = min(max(self._grab_target[0] - self._grab_offset[0], world.left + r), world.right - r)
            ty = min(max(self._grab_target[1] - self._grab_offset[1], world.top + r), world.floor - r)
            b.vx, b.vy = (tx - b.x) / dt, (ty - b.y) / dt
            b.x, b.y = tx, ty
            self._watch_shake(b.vx)
        elif b.wall:
            self.last_event = step_wall(b, dt, world, ph, fun["wall_grip"])
        elif self._bounce is not None and b.ground is not None:
            left, vy = self._bounce                 # 바닥에 눌려 퍼지는 중
            left -= dt
            self._bounce = (left, vy)
            step_ground(b, dt, world, ph, self.cfg["windows"])
            if left <= 0:
                self._bounce = None
                if b.ground is not None:
                    b.ground = None
                    b.vy = vy
                    self.behavior.on_release()
        elif b.ground is not None:
            self.last_event = step_ground(b, dt, world, ph, self.cfg["windows"])
        else:
            if step_air(b, dt, world, ph):
                self.last_event = "land"
            if b.impact > 0:
                self._on_impact(world)

        # 강체가 받은 가속도의 반대 방향 관성력 + 중력 → 말랑한 몸이 출렁인다
        k = self.cfg["softbody"]["inertia"]
        ax = -k * (b.vx - pvx) / dt
        if b.wall:                                   # 벽에 붙으면 벽 쪽으로 눌리고 아래로 조금 처진다
            ax += b.wall * fun["wall_press"]
            ay = k * (0.45 * ph["gravity"] - (b.vy - pvy) / dt)
        else:
            ay = k * (ph["gravity"] - (b.vy - pvy) / dt) + self._posture()
        self.soft.step(dt, ax, ay, self._local_bounds(world))

        self.behavior.update(self, dt, world, s)
        self.watch.update(self, s, dt)
        face = self._update_face(dt, s)
        self._update_spin(dt)
        self._tick_feelings(dt, world, s)
        self.clock += dt
        if (b.x != x0 or b.y != y0 or self.soft.awake or face or self.behavior.state == SLEEP or self.fx
                or self.marks or self.bubble or self.angle != self.rest_angle or self.emote):
            self.dirty = True

    def _watch_shake(self, vx):
        """잡고 좌우로 마구 흔들면 어지러워한다."""
        if abs(vx) < 450:
            return
        sign = 1 if vx > 0 else -1
        if sign != self._shake_sign:
            self._shake_sign = sign
            self._shakes.append(self.clock)
        while self._shakes and self.clock - self._shakes[0] > 1.2:
            self._shakes.popleft()
        if len(self._shakes) >= self.cfg["fun"]["shake_count"]:
            self._shakes.clear()
            b = self.body
            self.fx.burst("drop", b.x, b.y, 6, 380, -90, 360, size=(1.5, 3.0))
            again = self.clock - self._shaken_at < 20.0
            self._shaken_at = self.clock
            self.get_dizzy(3.0)
            if again:                                 # 또 흔들면 화낸다
                self._angry_after = True

    def _on_impact(self, world):
        b, fun = self.body, self.cfg["fun"]
        v, side = b.impact, b.impact_side
        if (side in ("left", "right") and v < fun["wall_stick_speed"] and b.bottom < world.floor - 0.6 * b.r
                and self.rng.random() < fun["wall_stick_chance"]):
            self.stick_to_wall(-1 if side == "left" else 1)    # 살살 던지면 벽에 철썩
            return
        nx, ny = {"floor": (0, 1), "left": (-1, 0), "right": (1, 0), "top": (0, -1)}[side]
        cx, cy = b.x + nx * b.r, b.y + ny * b.r
        if v > fun["splat_speed"]:                    # 철퍽: 물방울이 튀고 더 납작해진다
            n = min(16, 5 + int(v / 250))
            ang = math.degrees(math.atan2(-ny, -nx))
            self.fx.burst("drop", cx, cy, n, 0.32 * v, ang, 150, life=(0.6, 1.1), size=(1.4, 3.4))
            if side == "floor":                      # 물이라 세게 부딪히면 덜 튄다
                b.vy *= 0.6
            elif side in ("left", "right"):
                b.vx *= 0.6
            self.set_emote("ouch", 0.9)
            if v > fun["dizzy_speed"]:
                self.get_dizzy(2.5)
            else:
                self.say("ouch", force=True)
        if side == "floor" and v > 450:               # 착지 물결
            self.fx.add("ring", cx, cy, 0, 0, 0.45, 1.3 * b.r)
        if side == "floor" and b.vy < 0 and v > 450 and b.last_hit is not None:
            # 바로 튀지 않고 잠깐 바닥에 눌려 퍼졌다가, 그 탄성으로 튀어 오른다
            self._bounce = (min(0.1, 0.03 + v / 40000.0), b.vy)
            b.vy = 0.0
            b.y = ground_bottom(b.last_hit, b.x, b.r) - b.r
            b.ground = b.last_hit
            b.slip, b.pvx, b.pvy = b.vx, 0.0, 0.0

    def _tick_feelings(self, dt, world, s):
        b = self.body
        if self.emote:
            self._emote_t -= dt
            if self._emote_t <= 0:
                ended, self.emote = self.emote, None
                if ended == "dizzy" and self._angry_after:
                    self._angry_after = False
                    self.set_emote("angry", 3.0)
                    self.mark("anger", 3.0)
                    self.say("angry", force=True)
        for name in list(self.marks):
            self.marks[name] -= dt
            if self.marks[name] <= 0:
                del self.marks[name]
        if self.bubble:
            self.bubble[1] -= dt
            if self.bubble[1] <= 0:
                self.bubble = None
        self._say_cool = max(0.0, self._say_cool - dt)
        if self.cfg["look"]["time_tint"]:
            self.tint = tint_for_hour(s.hour)
        # 빠르게 날면 물방울이 흩날린다
        sp = math.hypot(b.vx, b.vy)
        if b.ground is None and not b.wall and not self.held and sp > 1500:
            self._trail += dt
            if self._trail > 0.035:
                self._trail = 0.0
                ux, uy = b.vx / sp, b.vy / sp
                self.fx.add("drop", b.x - ux * 0.8 * b.r, b.y - uy * 0.8 * b.r,
                            b.vx * 0.2 + self.rng.uniform(-60, 60), b.vy * 0.2 + self.rng.uniform(-60, 60),
                            0.6, self.rng.uniform(1.2, 2.4))
        if self.fx:
            self.fx.update(dt, world)

    def _update_spin(self, dt):
        """던지면 공중에서 돌고, 내려앉으면 기우뚱하다 바로 선다. 잡고 흔들면 그쪽으로 기운다."""
        b = self.body
        if b.ground is None and not b.wall and not self.held and abs(self.spin) > 1.0:
            self.angle += self.spin * dt
            self.spin *= max(0.0, 1.0 - 0.5 * dt)
            self._ang_v = self.spin
            return
        self.spin = 0.0
        g = b.ground
        rest = 0.0 if g is None else round(0.5 * math.degrees(g.tilt(b.x, b.r)), 1)   # 유리 모서리 비탈
        self.rest_angle = rest
        target = max(-25.0, min(25.0, b.vx * 0.015)) if self.held else rest
        a = (self.angle + 180.0) % 360.0 - 180.0
        self._ang_v += (-80.0 * (a - target) - 8.0 * self._ang_v) * dt
        a += self._ang_v * dt
        if abs(a - rest) < 0.05 and abs(self._ang_v) < 0.5:
            a, self._ang_v = rest, 0.0
        self.angle = a

    def _posture(self):
        """앉거나 잘 때는 몸을 더 늘어뜨린다 (질점에 거는 추가 아래쪽 가속도)."""
        bh = self.behavior
        if self.body.ground is None:
            return 0.0
        if bh.state == SLEEP:
            return 900.0 if bh.sleep_phase == "sleep" else 450.0
        return 500.0 if bh.state == SIT else 0.0

    def _support_y(self, world):
        b = self.body
        if b.ground is not None:
            return ground_bottom(b.ground, b.x, b.r)
        # 튀어 오르는 순간에도 몸 아랫부분이 바닥에 닿아 있으면 바닥으로 본다
        low = max(b.bottom, b.y + float(self.soft.pos[:, 1].max()))
        reach = low + 0.8 * b.r
        best = world.floor if b.bottom - 1.0 <= world.floor <= reach else None
        for pl in world.platforms:
            c = pl.contact(b.x, b.r)
            if c is not None and b.bottom - 1.0 <= c <= reach and (best is None or c < best):
                best = c
        return best

    def _shadow_y(self, world):
        """공중에 있을 때 그림자가 질 면 (3R 안쪽에 있을 때만)."""
        b = self.body
        reach = b.bottom + 3.0 * b.r
        best = world.floor if b.bottom <= world.floor <= reach else None
        for pl in world.platforms:
            c = pl.contact(b.x, b.r)
            if c is not None and b.bottom <= c <= reach and (best is None or c < best):
                best = c
        return best

    def _local_bounds(self, world):
        b = self.body
        reach = 1.7 * b.r
        sup = self._support_y(world)
        self.support_y = sup if sup is not None else (None if b.wall else self._shadow_y(world))
        ymax = sup - b.y if sup is not None else None
        ymin = world.top - b.y if b.y - world.top < reach else None
        xmin = world.left - b.x if b.x - world.left < reach else None
        xmax = world.right - b.x if world.right - b.x < reach else None
        return xmin, xmax, ymin, ymax

    def check_support(self, platforms):
        """창 목록이 갱신될 때마다 부른다. 탄 창 윗변이 다른 창에 가려졌으면 떨어진다."""
        b = self.body
        if b.ground is None or b.ground.key == "floor":
            self._miss = 0
            return
        tol = 0.3 * b.r
        ok = any(pl.key == b.ground.key and pl.span(b.r)[0] - tol <= b.x <= pl.span(b.r)[1] + tol
                 for pl in platforms)
        self._miss = 0 if ok else self._miss + 1
        if self._miss >= 2:
            b.ground = None
            self._miss = 0
            self.dirty = True

    def _update_face(self, dt, s):
        """얼굴이 바뀌었으면 True."""
        before = (self.face, round(self.look * 4), round(self.look_y * 4))
        b = self.body
        if self.blink > 0:
            self.blink -= dt
        else:
            self._next_blink -= dt
            if self._next_blink <= 0:
                self.blink = 0.14
                self._next_blink = self.rng.uniform(2.5, 6.0)
        if self.squint > 0:
            self.squint -= dt
        bh = self.behavior
        info = REACTIONS.get(bh.activity) or {}
        tx, ty = self.look * 0.98, self.look_y * 0.98
        near = s.cursor is not None and math.hypot(s.cursor[0] - b.x, s.cursor[1] - b.y) < 450
        if bh.state == SLEEP:
            tx, ty = 0.0, 0.3
        elif bh.activity and "look" in info:
            tx, ty = info["look"]
        elif near and bh.state not in (FLEE,) and not self.held:   # 커서를 눈으로 좇는다
            tx = (s.cursor[0] - b.x) / (3.0 * b.r)
            ty = (s.cursor[1] - b.y) / (3.0 * b.r)
        elif b.wall:
            tx, ty = -b.wall * 0.4, bh.climb_dir * 0.7
        elif b.ground is not None and b.walk_vx:
            tx, ty = math.copysign(1.0, b.walk_vx), 0.0
        elif b.ground is None and not self.held:
            tx, ty = b.vx / 600.0, b.vy / 900.0
        tx, ty = max(-1.0, min(1.0, tx)), max(-1.0, min(1.0, ty))
        k = min(1.0, dt * 8.0)
        self.look += (tx - self.look) * k
        self.look_y += (ty - self.look_y) * k
        return before != (self.face, round(self.look * 4), round(self.look_y * 4))

    @property
    def face(self):
        bh, b = self.behavior, self.body
        info = REACTIONS.get(bh.reaction) or {}
        eyewear = info.get("eyewear") if bh.state != SLEEP else None
        blink = self.blink > 0
        if self.held:
            if self.emote == "dizzy":
                return Face("dizzy", "wavy", 0, eyewear)
            fast = math.hypot(b.vx, b.vy) > 700
            return Face("squint", "grin" if fast else "smile", 1 if fast else 0, eyewear)
        if self.emote:
            eyes, mouth, blush = EMOTES[self.emote]
            return Face(eyes, mouth, blush, eyewear)
        if self.squint > 0:
            return Face("squint", "smile", 0, eyewear)
        if bh.state == SLEEP:
            return Face("sleep" if bh.sleep_phase == "sleep" else "drowsy", "small", 0, None)
        if bh.surprise > 0 or bh.state == FLEE:
            return Face("wide", "o", 0, eyewear)
        if b.ground is None and not b.wall and math.hypot(b.vx, b.vy) > 900:
            up = b.vy < 0
            return Face("happy" if up else "wide", "grin" if up else "o", 1 if up else 0, eyewear)
        if bh.state == CHASE:
            return Face("blink" if blink else "happy", "grin", 1, eyewear)
        if bh.state == CLIMB:
            eyes = "determined" if bh.climb_dir < 0 else "normal"
            return Face("blink" if blink else eyes, "flat" if bh.climb_dir < 0 else "smile", 0, eyewear)
        if bh.activity:
            eyes, mouth = info.get("eyes", "normal"), info.get("mouth", "smile")
            if bh.activity == "popcorn" and bh.kernel > 0:
                eyes, mouth = "happy", "cat"
            if blink and eyes in ("normal", "focus", "determined"):
                eyes = "blink"
            return Face(eyes, mouth, 0, eyewear)
        return Face("blink" if blink else "normal", "smile", 0, eyewear)

    @property
    def hat(self):
        return (REACTIONS.get(self.behavior.reaction) or {}).get("hat")

    @property
    def prop(self):
        bh, b = self.behavior, self.body
        if not bh.activity or b.ground is None or bh.state not in ("idle", SIT) or abs(self.angle) > 5:
            return None
        return REACTIONS[bh.activity].get("prop")

    @property
    def breath(self):
        """잘 때 숨쉬기: 세로 배율."""
        bh = self.behavior
        if bh.state != SLEEP:
            return 1.0
        amp = 0.03 if bh.sleep_phase == "sleep" else 0.015
        return 1.0 + amp * math.sin(2 * math.pi * self.clock / 3.2)

    def is_calm(self):
        """땅이나 벽에서 걷거나 출렁이는 정도라 30fps로 그려도 되는 상태인가."""
        b = self.body
        if self.held or self.angle != self.rest_angle or any(q.kind in ("drop", "paint", "star") for q in self.fx.parts):
            return False                              # 빠르게 날아가는 입자가 있으면 60fps
        if b.wall:
            return True
        return b.ground is not None and abs(b.pvx) < 1.0 and abs(b.pvy) < 1.0

    def is_quiet(self):
        """갱신 주기를 낮춰도 되는 상태인가."""
        b = self.body
        return (not self.held and b.ground is not None and not self.soft.awake
                and b.walk_vx == 0.0 and abs(b.vx) < 1.0 and self.behavior.state != HELD
                and not self.fx and not self.marks and not self.bubble and not self.emote and self.angle == self.rest_angle)
