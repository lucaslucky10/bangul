"""행동 상태 기계.

물리가 정하는 상태(fall·held)와 감정(dizzy) 말고는 무작위 가중치와 쿨다운으로 다음 상태를
고른다. 커서가 빠르게 다가오면 쫓거나(chase) 피하고(flee), 입력이 오래 없거나 밤이 되면 졸다가
잠든다(sleep). 화면 벽에 붙으면 벽을 따라 오르내린다(climb). 활성 프로그램에 따른 반응(reaction)은
쉬거나 앉아 있을 때의 몸짓·소품·효과를 바꾼다.
"""
import math
from dataclasses import dataclass

from physics import ballistic
from reactions import REACTIONS

IDLE = "idle"
WALK = "walk"
JUMP = "jump"
FALL = "fall"
HELD = "held"
SIT = "sit"
SLEEP = "sleep"
CHASE = "chase"
FLEE = "flee"
CLIMB = "climb"
DIZZY = "dizzy"
STATES = (IDLE, WALK, JUMP, FALL, HELD, SIT, SLEEP, CHASE, FLEE, CLIMB, DIZZY)

# 반응 몸짓: (박자 간격 s, 박자마다 하는 일)
ANIM_BEAT = {"type": 0.14, "munch": 1.6, "nod": 4.0, "groove": 0.5, "jitter": 0.1, "bounce": 1.2,
             "paint": 0.6, "page": 3.0, "write": 0.25}


@dataclass
class Senses:
    """방울이가 바깥에서 느끼는 것. 오버레이가 매 틱 채워 준다."""
    cursor: tuple = None        # 커서 위치 (논리 픽셀)
    cursor_v: tuple = (0.0, 0.0)  # 커서 속도 (px/s)
    cursor_speed: float = 0.0   # px/s
    idle_seconds: float = 0.0   # 사용자가 마지막으로 키보드·마우스를 쓴 뒤 지난 시간
    hour: int = 12
    reaction: str = None        # 활성 프로그램 반응 (reactions.REACTIONS의 이름) | None


class Behavior:
    def __init__(self, cfg, rng):
        self.cfg = cfg
        self.rng = rng
        self.state = FALL
        self.time_left = 0.0
        self.dir = rng.choice((-1, 1))
        self.phase = 0.0
        self.cool = {}               # 상태별 남은 쿨다운 (s)
        self.jump = None             # 점프 계획: 웅크리는 중이면 launched=False
        self.sleep_phase = None      # doze(졸기) → sleep(잠)
        self.sleep_reason = None     # idle | night
        self.wake_block = 0.0        # 깨운 뒤 이 시간 동안은 다시 잠들지 않는다
        self.surprise = 0.0          # 놀란 표정 남은 시간
        self.reaction = None
        self.react_talk = None      # 같은 일을 오래 하고 있을 때 다시 한마디 할 때까지 남은 시간 (s)
        self.activity = None         # 쉬거나 앉아서 반응 중이면 그 반응 이름
        self.anim = 0.0              # 몸짓 시계
        self.beat = 0                # 몸짓 박자 (타자 키, 팝콘 한 입 등)
        self.kernel = 0.0            # 팝콘 알이 입으로 가는 남은 시간
        self.cursor_x = None
        self.cursor_y = None
        self.climb_dir = 0           # 벽에서: -1 위, 0 매달림, +1 아래
        self._climb_next = 0.0
        self._descend = False        # 벽에서 내려가는 중 (다른 결정을 하지 않는다)
        self._edge_decided = False

    # ---- 바깥 사건 ----
    def _set(self, state, duration=0.0):
        self.state = state
        self.time_left = duration
        self.phase = 0.0
        self._edge_decided = False
        if state != SLEEP:
            self.sleep_phase = self.sleep_reason = None
        if state != JUMP:
            self.jump = None

    def _rand(self, key):
        lo, hi = self.cfg[key]
        return self.rng.uniform(lo, hi)

    def on_grab(self):
        if self.state == SLEEP:
            self._wake(surprised=True)
        self._set(HELD)

    def on_release(self):
        self._set(FALL)

    def on_wall(self, pet):
        """벽에 막 붙었다."""
        self._set(CLIMB, self._rand("wall_time"))
        self.climb_dir = 0
        self._climb_next = self.rng.uniform(0.6, 1.4)
        self._descend = False

    def on_poke(self, pet):
        if self.state == SLEEP:
            self._wake(surprised=True)
            pet.soft.kick(0.0, -160.0, pet.soft.pos[:, 1] < 0)
            pet.say("wake", force=True)

    def _wake(self, surprised=False):
        self.wake_block = self.cfg["wake_block"]
        self.surprise = 0.7 if surprised else 0.0
        self._set(IDLE, 1.5)

    # ---- 매 스텝 ----
    def update(self, pet, dt, world, s=None):
        s = s or Senses()
        b = pet.body
        for k in list(self.cool):
            self.cool[k] -= dt
            if self.cool[k] <= 0:
                del self.cool[k]
        self.wake_block = max(0.0, self.wake_block - dt)
        self.surprise = max(0.0, self.surprise - dt)
        self.kernel = max(0.0, self.kernel - dt)
        self.cursor_x, self.cursor_y = s.cursor if s.cursor else (None, None)
        reaction_changed = s.reaction != self.reaction
        self.reaction = s.reaction
        self.activity = None

        if pet.held:
            self.state = HELD
            b.walk_vx = 0.0
            return
        if b.wall:
            if self.state != CLIMB:
                self.on_wall(pet)
            self._climb(pet, dt, world, s)
            return
        if b.ground is None:
            if self.state == JUMP and self.jump and self.jump["launched"]:
                return
            if self.state != FALL:
                self._set(FALL)
            b.walk_vx = 0.0
            return
        if self.state in (FALL, HELD, CLIMB) or (self.state == JUMP and self.jump and self.jump["launched"]):
            self._set(IDLE, self._rand("idle_time"))

        self.time_left -= dt
        b.walk_vx = 0.0
        if pet.emote == "dizzy":                      # 비틀비틀
            if self.state != DIZZY:
                self._set(DIZZY)
            b.walk_vx = 38.0 * math.sin(pet.clock * 5.0) + 12.0 * math.sin(pet.clock * 13.0)
            return
        if self.state == DIZZY:
            self._set(IDLE, 1.0)
        if pet.emote == "petted":                    # 쓰다듬는 동안은 가만히
            return
        if getattr(pet, "hold_still", False):       # 알림 카드·비서 창 옆에서 기다린다
            if self.state == SLEEP:
                self._wake()
            elif self.state not in (IDLE, SIT):
                self._set(IDLE, 1.0)
            self.time_left = max(self.time_left, 0.5)
            self._react(pet, dt)
            return

        sleepy = self._sleepy(s)
        if self.state == SLEEP:
            self._sleep(pet, dt, s, sleepy)
            return
        if sleepy and self.state in (IDLE, SIT, WALK):
            self._set(SLEEP, self.cfg["doze_time"])
            self.sleep_phase, self.sleep_reason = "doze", sleepy
            pet.say("night" if sleepy == "night" else "doze")
            return
        noticed = self.state in (IDLE, WALK, SIT) and self._notice(pet, s)
        if not noticed and reaction_changed and s.reaction:
            pet.say(s.reaction)
            if self.state in (IDLE, WALK) and REACTIONS[s.reaction].get("prop"):
                self._set(SIT, self._rand("sit_time") * 2)    # 소품을 쓰는 반응은 바로 앉는다
        if reaction_changed:
            self.react_talk = self._rand("chatter_time") if s.reaction else None
        elif self.react_talk is not None:             # 같은 일을 계속하면 가끔 그 일에 맞춰 다시 한마디
            self.react_talk -= dt
            if self.react_talk <= 0:
                pet.say(s.reaction)
                self.react_talk = self._rand("chatter_time")

        st = self.state
        if st == IDLE:
            self._react(pet, dt)
            if self.time_left <= 0:
                self._choose_next(pet, world)
        elif st == SIT:
            self._react(pet, dt)
            if self.time_left <= 0:
                self.cool[SIT] = self.cfg["cooldowns"][SIT]
                self._choose_next(pet, world)
        elif st == WALK:
            self._move(pet, dt, world, self.cfg["walk_speed"], "turn")
            if self.time_left <= 0:
                self._set(IDLE, self._rand("idle_time"))
        elif st == JUMP:
            self._jump(pet, dt, world)
        elif st == CHASE:
            self._chase(pet, dt, world, s)
        elif st == FLEE:
            self._move(pet, dt, world, self.cfg["flee_speed"], "go")
            if self.time_left <= 0:
                self._set(IDLE, self._rand("idle_time"))

    # ---- 다음 상태 고르기 ----
    def _weights(self):
        w = dict(self.cfg["weights"])
        info = REACTIONS.get(self.reaction) or {}
        if info.get("prop"):                          # 소품을 쓰는 반응: 주로 앉아 있는다
            w[SIT] *= 6.0
            w[WALK] *= 0.2
            w[JUMP] *= 0.1
        elif self.reaction in ("focus", "meeting", "terminal"):
            w[SIT] *= 3.0
            w[WALK] *= 0.3
            w[JUMP] *= 0.2
        elif self.reaction:                           # 음악·채팅·AI: 신나서 더 움직인다
            w[JUMP] *= 1.5
        for k in self.cool:
            w.pop(k, None)
        return w

    def _choose_next(self, pet, world):
        w = self._weights()
        total = sum(w.values())
        pick = IDLE
        if total > 0:
            x = self.rng.random() * total
            for k, v in w.items():
                x -= v
                if x <= 0:
                    pick = k
                    break
        if pick == WALK:
            if self.rng.random() < 0.4:
                self.dir = -self.dir
            self._set(WALK, self._rand("walk_time"))
        elif pick == SIT:
            self._set(SIT, self._rand("sit_time"))
        elif pick == JUMP:
            self._start_jump(pet, world)
        else:
            self._set(IDLE, self._rand("idle_time"))

    # ---- 걷기 (걷기·쫓기·도망 공통) ----
    def _move(self, pet, dt, world, speed, on_edge):
        """on_edge: turn(대개 돌아서고, 화면 벽이면 가끔 타고 오른다) | stop(멈춘다) | go(반쯤은 그대로 떨어진다)."""
        b, c = pet.body, self.cfg
        pl, r = b.ground, b.r
        before = math.sin(self.phase)
        self.phase += dt * 2.0 * math.pi / c["step_period"] * max(1.0, speed / c["walk_speed"]) ** 0.5
        after = math.sin(self.phase)
        if before < 0 <= after:              # 한 걸음: 윗부분을 앞쪽 위로 살짝 민다
            pet.soft.kick(self.dir * 45.0, -55.0, pet.soft.pos[:, 1] < 0)

        lo, hi = pl.span(r)                  # 둥근 유리 모서리면 호를 따라 어깨까지
        left = max(lo, world.left + r)
        right = min(hi, world.right - r)
        ahead = right - b.x if self.dir > 0 else b.x - left
        if ahead < r * 0.4:
            at_wall = (right == world.right - r) if self.dir > 0 else (left == world.left + r)
            if at_wall:
                if on_edge == "stop":
                    return
                if on_edge == "turn" and CLIMB not in self.cool and self.rng.random() < c["climb_chance"]:
                    self._start_climb(pet, world)
                    return
                self.dir = -self.dir
            elif on_edge == "stop":
                return
            elif not self._edge_decided:
                self._edge_decided = True
                keep = 0.5 if on_edge == "go" else 1.0 - c["edge_turn_chance"]
                if self.rng.random() >= keep:
                    self.dir = -self.dir
                    self._edge_decided = False
        else:
            self._edge_decided = False
        b.walk_vx = self.dir * speed * (0.35 + 1.3 * max(0.0, after))

    # ---- 벽 ----
    def _start_climb(self, pet, world):
        b = pet.body
        b.wall = self.dir
        b.ground = None
        b.y -= 1.0
        b.vx, b.vy = 0.0, -20.0
        b.climb_vy = -self.cfg["climb_speed"]
        self.cool[CLIMB] = self.cfg["cooldowns"][CLIMB]
        self.on_wall(pet)
        self.climb_dir = -1
        self._climb_next = self.rng.uniform(2.0, 5.0)
        pet.say("climb")

    def _climb(self, pet, dt, world, s):
        b, c = pet.body, self.cfg
        self.time_left -= dt
        self._climb_next -= dt
        sleepy = self._sleepy(s)
        if s.cursor and CHASE not in self.cool and FLEE not in self.cool and self._cursor_near(pet, s):
            flee = self.rng.random() < c["flee_chance"]
            dy = s.cursor[1] - b.y
            self.climb_dir = (-1 if dy > 0 else 1) if flee else (1 if dy > 0 else -1)
            self._climb_next = 1.5
            self.cool[CHASE if not flee else FLEE] = c["cooldowns"][CHASE if not flee else FLEE]
            pet.say("flee" if flee else "chase")
            if flee:
                self.surprise = 0.5
        elif sleepy or self._descend:
            self.climb_dir = 1                       # 집에 간다 (졸리면 내려가서 잔다)
        elif self.time_left <= 0:
            if self.rng.random() < c["wall_letgo_chance"]:
                side, b.wall = b.wall, 0             # 힘이 빠져서 놓친다
                b.vx, b.vy = -side * 90.0, 0.0
                self.surprise = 0.8
                self._set(FALL)
                pet.say("letgo", force=True)
                return
            self.climb_dir = 1
            self._descend = True                     # 이제 내려간다
        elif self._climb_next <= 0:
            x = self.rng.random()
            self.climb_dir = -1 if x < 0.45 else (0 if x < 0.75 else 1)
            self._climb_next = self.rng.uniform(1.5, 4.0)
        if self.climb_dir < 0 and b.y - b.r - world.top < 4:
            self.climb_dir = 0
        before = math.sin(self.phase)
        if self.climb_dir:
            self.phase += dt * 2.0 * math.pi / c["step_period"]
            after = math.sin(self.phase)
            if before < 0 <= after:
                pet.soft.kick(-b.wall * 25.0, self.climb_dir * 50.0, pet.soft.pos[:, 0] * b.wall < 0)
            b.climb_vy = self.climb_dir * c["climb_speed"] * (0.35 + 1.3 * max(0.0, after))
        else:
            b.climb_vy = 0.0
        if self.rng.random() < dt / 6.0:             # 가끔 물방울이 똑
            pet.drip()

    # ---- 점프 ----
    def _jump_targets(self, pet, world):
        b, c = pet.body, self.cfg
        g, r = b.ground, b.r
        out = []
        for pl in [world.floor_platform()] + list(world.platforms):
            if pl.key == g.key:
                continue
            up = g.y - pl.y                  # +면 더 높은 곳
            if abs(up) < 20 or up > c["jump_height"] or up < -1.5 * c["jump_height"]:
                continue
            edge = max(r, pl.rc)             # 둥근 유리면 평평한 윗부분에 내려앉는다
            x1, x2 = pl.x1 + edge, pl.x2 - edge
            if x2 - x1 < r:
                continue
            xt = min(max(b.x, x1), x2)
            if abs(xt - b.x) > c["jump_range"]:
                continue
            if min(g.y, pl.y) - 2 * r - self._clearance(xt - b.x) < world.top:
                continue
            wt = 2.0 if up > 0 else 0.6
            if pl.rc > 0:                    # OneGlass 유리는 가끔만 (독에서만 살지 않게)
                wt *= c.get("glass_jump", 0.5)
            out.append((wt, pl, xt))
        if any(pl.rc > 0 for _, pl, _ in out) and c.get("glass_jump", 0.5) < 1.0:
            out.append((1.0, None, None))    # 유리밖에 없으면 그 자리에서 폴짝할 수도
        return out

    @staticmethod
    def _clearance(dx):
        return 30.0 + 0.12 * abs(dx)

    def _start_jump(self, pet, world, target=None):
        b = pet.body
        if target is None:
            targets = self._jump_targets(pet, world)
            if targets:
                total = sum(t[0] for t in targets)
                x = self.rng.random() * total
                for wt, pl, xt in targets:
                    x -= wt
                    if x <= 0:
                        break
                if pl is not None:
                    target = (xt, pl.y - b.r, self._clearance(xt - b.x))
            if target is None:                   # 갈 곳이 없으면 제자리에서 폴짝
                pl = b.ground
                xt = min(max(b.x + self.dir * self.rng.uniform(10, 40), pl.x1 + b.r), pl.x2 - b.r)
                target = (xt, b.y, 25.0)
        self._set(JUMP, self.cfg["crouch_time"])
        self.jump = {"target": target, "launched": False}
        self.cool[JUMP] = self.cfg["cooldowns"][JUMP]
        pet.soft.kick(0.0, 90.0, pet.soft.pos[:, 1] < 0)    # 뛰기 전에 웅크린다

    def _jump(self, pet, dt, world):
        if self.time_left > 0:
            return
        b = pet.body
        xt, yt, clearance = self.jump["target"]
        vx, vy = ballistic(b.x, b.y, xt, yt, pet.cfg["physics"]["gravity"], clearance)
        self.dir = 1 if vx >= 0 else -1
        b.ground = None
        b.recent = None
        b.vx, b.vy = vx, vy
        self.jump["launched"] = True

    # ---- 커서 ----
    def _cursor_near(self, pet, s):
        b, c = pet.body, self.cfg
        d = math.hypot(s.cursor[0] - b.x, s.cursor[1] - b.y)
        return b.r * 1.2 < d < c["notice_dist"] and s.cursor_speed >= c["notice_speed"]

    def _notice(self, pet, s):
        c = self.cfg
        if s.cursor is None or CHASE in self.cool or FLEE in self.cool or not self._cursor_near(pet, s):
            return False
        b = pet.body
        if self.reaction in ("focus", "meeting") and self.rng.random() < 0.5:   # 집중할 땐 덜 신경 쓴다
            self.cool[CHASE] = 3.0
            return False
        if self.rng.random() < c["flee_chance"]:
            self.dir = 1 if b.x >= s.cursor[0] else -1
            self._set(FLEE, self._rand("flee_time"))
            self.cool[FLEE] = c["cooldowns"][FLEE]
            self.surprise = 0.5
            pet.say("flee")
        else:
            self._set(CHASE, self._rand("chase_time"))
            self.cool[CHASE] = c["cooldowns"][CHASE]
            pet.say("chase")
        return True

    def _chase(self, pet, dt, world, s):
        b, c = pet.body, self.cfg
        if s.cursor is None or self.time_left <= 0 or math.hypot(s.cursor[0] - b.x, s.cursor[1] - b.y) > 2.5 * c["notice_dist"]:
            self._set(IDLE, self._rand("idle_time"))
            return
        dx = s.cursor[0] - b.x
        if abs(dx) < 0.7 * b.r:                # 다 왔다: 커서가 위에 있으면 뛰어서 잡는다
            above = b.y - s.cursor[1]
            if b.r < above < c["jump_height"] and JUMP not in self.cool:
                pet.say("caught")
                self._start_jump(pet, world, (b.x, b.y, max(15.0, above - b.r)))   # 제자리에서 커서 높이까지
            return
        self.dir = 1 if dx > 0 else -1
        self._move(pet, dt, world, c["chase_speed"], "stop")

    # ---- 잠 ----
    def _sleepy(self, s):
        if self.wake_block > 0:
            return None
        h0, h1 = self.cfg["night_hours"]
        night = h0 <= s.hour < h1 if h0 <= h1 else (s.hour >= h0 or s.hour < h1)
        if s.idle_seconds >= self.cfg["sleep_after"]:
            return "idle"
        return "night" if night else None

    def _sleep(self, pet, dt, s, sleepy):
        if self.sleep_reason == "idle" and s.idle_seconds < 1.0:     # 사용자가 돌아왔다
            self._wake()
            pet.soft.kick(0.0, -120.0, pet.soft.pos[:, 1] < 0)        # 기지개
            pet.say("wake")
            return
        if self.sleep_reason == "night" and sleepy is None:           # 아침
            self._wake()
            pet.say("wake")
            return
        self.anim += dt
        if self.sleep_phase == "doze":
            if self.anim > 1.6:                  # 꾸벅
                self.anim = 0.0
                pet.soft.kick(0.0, 60.0, pet.soft.pos[:, 1] < 0)
            if self.time_left <= 0:
                self.sleep_phase = "sleep"

    # ---- 프로그램 반응 ----
    def _react(self, pet, dt):
        r = self.reaction
        info = REACTIONS.get(r)
        if not info:
            return
        self.activity = r
        if info.get("mark") == "dots":               # 채팅: 머리 위 '…' 말풍선을 켜 둔다
            pet.mark("dots", 0.3)
        anim = info.get("anim")
        self.anim += dt
        if anim not in ANIM_BEAT or self.anim < ANIM_BEAT[anim]:
            return
        self.anim = 0.0
        self.beat += 1
        top = pet.soft.pos[:, 1] < 0
        rnd = self.rng.uniform
        if anim == "type":                       # 톡톡 두드리며 몸이 들썩인다
            pet.soft.kick((1 if self.beat % 2 else -1) * 14.0, 22.0, top)
        elif anim == "munch":                    # 한 입 먹고 오물오물
            self.kernel = 0.35
            pet.soft.kick(0.0, 50.0, top)
        elif anim == "nod":                      # 가끔 끄덕
            pet.soft.kick(0.0, 35.0, top)
        elif anim == "groove":                   # 박자에 맞춰 들썩
            pet.soft.kick((1 if self.beat % 2 else -1) * 20.0, 45.0, top)
        elif anim == "jitter":                   # 손에 땀을 쥐고 다다닥
            pet.soft.kick(rnd(-18, 18), rnd(5, 20), top)
        elif anim == "bounce":                   # 신나서 통통
            pet.soft.kick(0.0, -70.0, top)
        elif anim == "paint":
            pet.soft.kick((1 if self.beat % 2 else -1) * 25.0, 10.0, top)
        elif anim == "page":
            pet.soft.kick(10.0, 25.0, top)
        elif anim == "write":
            pet.soft.kick(rnd(-6, 6), 8.0, top)
        fx = info.get("fx")
        every = {"note": 2, "paint": 3, "num": 3, "code": 4, "spark": 1, "heart": 2, "sweat": 30, "zap": 9}.get(fx)
        if fx and self.beat % every == 0:
            pet.reaction_fx(fx)
        mark = info.get("mark")
        if mark == "question" and self.beat % 4 == 0:
            pet.mark("question" if self.beat % 8 else "exclaim", 1.0)
