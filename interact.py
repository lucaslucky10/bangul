"""마우스 커서와 노는 것.

- 휙 스치기: 커서가 몸을 빠르게 뚫고 지나가면 그 방향으로 밀려난다
- 쓰다듬기: 커서로 몸을 문지르면 좋아한다
- 깜짝: 커서가 몸 가까이를 아주 빠르게 지나가면 놀란다
- 빙빙: 커서가 둘레를 여러 바퀴 돌면 어지러워한다
"""
import math
from collections import deque


class CursorWatch:
    def __init__(self, cfg):
        self.cfg = cfg
        self.t = 0.0
        self.inside = False
        self.enter_t = 0.0
        self.enter_pos = None
        self.pet_time = 0.0          # 쓰다듬는 중인 시간
        self.out_time = 0.0
        self._angle = None
        self.turns = deque()         # (시각, 각도 변화)
        self.cool = {}

    def _ready(self, name, cooldown):
        if self.cool.get(name, 0.0) > self.t:
            return False
        self.cool[name] = self.t + cooldown
        return True

    def update(self, pet, s, dt):
        self.t += dt
        c = self.cfg
        if s.cursor is None or pet.held:
            self.inside = False
            self.pet_time = 0.0
            self._angle = None
            return
        cx, cy = s.cursor
        b = pet.body
        r = b.r
        d = math.hypot(cx - b.x, cy - b.y)
        inside = d < 2.2 * r and pet.contains(cx, cy)
        sp = s.cursor_speed

        # 휙 스치기: 들어왔다가 금방 빠르게 빠져나갔다
        if inside and not self.inside:
            self.enter_t, self.enter_pos = self.t, (cx, cy)
        if (not inside and self.inside and self.t - self.enter_t < 0.3 and sp > c["swipe_speed"]
                and self._ready("swipe", 0.6)):
            dx, dy = cx - self.enter_pos[0], cy - self.enter_pos[1]
            n = math.hypot(dx, dy)
            if n < 1.0:
                dx, dy = s.cursor_v
                n = math.hypot(dx, dy) or 1.0
            pet.knock(dx / n, dy / n, sp, self.enter_pos)

        # 쓰다듬기
        if inside and 40.0 < sp < 1500.0:
            self.pet_time += dt
            self.out_time = 0.0
        elif not inside:
            self.out_time += dt
            if self.out_time > 0.5:
                self.pet_time = 0.0
        if inside and self.pet_time > c["pet_time"]:
            pet.petted(dt)

        # 깜짝: 아주 빠른 커서가 가까이 지나간다
        if not inside and 1.2 * r < d < 3.2 * r and sp > c["whoosh_speed"] and self._ready("whoosh", 3.0):
            pet.startle()

        # 빙빙 돌리기
        if 1.3 * r < d < 7.0 * r:
            a = math.atan2(cy - b.y, cx - b.x)
            if self._angle is not None:
                da = (a - self._angle + math.pi) % (2 * math.pi) - math.pi
                if da:
                    self.turns.append((self.t, da))
            self._angle = a
        else:
            self._angle = None
        while self.turns and self.t - self.turns[0][0] > 4.0:
            self.turns.popleft()
        if abs(sum(da for _, da in self.turns)) > 2 * math.pi * c["circle_turns"] and self._ready("circle", 6.0):
            self.turns.clear()
            pet.get_dizzy()
        self.inside = inside
