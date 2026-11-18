"""질량-스프링 외곽선.

질점 좌표는 방울이 강체 중심 기준 로컬 좌표다. 강체가 받는 가속도의 반대 방향 관성력과
중력을 질점에 걸어 주면, 착지할 때 납작해지고 던질 때 늘어나는 모양이 저절로 나온다.
"""
import math

import numpy as np


class SoftBody:
    def __init__(self, radius, n, cfg):
        self.n = n
        self.cfg = cfg
        self.radius = radius
        ang = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False) - np.pi / 2
        self.rest = np.stack([np.cos(ang), np.sin(ang)], axis=1) * radius
        self.pos = self.rest.copy()
        self.vel = np.zeros_like(self.pos)
        self._nxt = np.roll(np.arange(n), -1)   # 이웃 질점 번호
        self._prv = np.roll(np.arange(n), 1)
        self._nxt2 = np.roll(np.arange(n), -2)  # 한 칸 건너 이웃 (굽힘 저항)
        self._prv2 = np.roll(np.arange(n), 2)
        self.edge_len = 2.0 * radius * math.sin(math.pi / n)
        self.bend_len = 2.0 * radius * math.sin(2.0 * math.pi / n)
        self.area0 = self.area()
        self.awake = True
        self._still = 0.0
        self._sleep_acc = (0.0, 0.0)
        self.pin = None          # 잡힌 질점 번호
        self.pin_pos = None

    def area(self):
        x, y = self.pos[:, 0], self.pos[:, 1]
        return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))

    def size(self):
        mn, mx = self.pos.min(0), self.pos.max(0)
        return float(mx[0] - mn[0]), float(mx[1] - mn[1])

    def wake(self):
        self.awake = True
        self._still = 0.0

    def kick(self, vx, vy, mask=None):
        if mask is None:
            self.vel += (vx, vy)
        else:
            self.vel[mask] += (vx, vy)
        self.wake()

    def poke(self, lx, ly, strength=380.0):
        """(lx, ly) 근처 질점을 안쪽으로 밀어 출렁이게 한다."""
        c = self.pos.mean(0)
        out = self.pos - c
        out /= np.maximum(np.hypot(out[:, 0], out[:, 1]), 1e-6)[:, None]
        d = np.hypot(self.pos[:, 0] - lx, self.pos[:, 1] - ly)
        fall = np.exp(-(d / (0.7 * self.radius)) ** 2)
        self.vel -= out * (strength * fall)[:, None]
        self.wake()

    def pin_nearest(self, lx, ly):
        d = np.hypot(self.pos[:, 0] - lx, self.pos[:, 1] - ly)
        self.pin = int(np.argmin(d))
        self.pin_pos = self.pos[self.pin].copy()
        self.wake()

    def unpin(self):
        self.pin = None
        self.pin_pos = None
        self.wake()

    def step(self, dt, ax, ay, bounds=(None, None, None, None)):
        """ax, ay: 질점이 받는 바깥 가속도 (관성력 + 중력). bounds: 로컬 좌표의 xmin, xmax, ymin, ymax."""
        c = self.cfg
        lim = c["max_kick"] / dt
        a = math.hypot(ax, ay)
        if a > lim:
            ax, ay = ax * lim / a, ay * lim / a
        if not self.awake:
            if abs(ax - self._sleep_acc[0]) * dt < 2.0 and abs(ay - self._sleep_acc[1]) * dt < 2.0:
                return
            self.wake()

        sub = int(c["substeps"])
        h = dt / sub
        xmin, xmax, ymin, ymax = bounds
        fr = c["contact_friction"]
        scale = c["area_k"] / (self.n * self.edge_len * self.edge_len)
        ek, ed, rk = c["edge_k"], c["edge_damping"], c["radial_k"]
        nxt, prv = self._nxt, self._prv
        nxt2, prv2 = self._nxt2, self._prv2
        bk = c.get("bend_k", 0.0)
        acc = np.array((ax, ay))
        keep = max(0.0, 1.0 - c["damping"] * h)
        for _ in range(sub):
            p, v = self.pos, self.vel

            # 이웃 스프링 (+ 길이 방향 감쇠)
            d = p[nxt] - p
            L = np.sqrt(np.einsum("ij,ij->i", d, d)) + 1e-9
            u = d / L[:, None]
            rel = np.einsum("ij,ij->i", v[nxt] - v, u)
            fs = (ek * (L - self.edge_len) + ed * rel)[:, None] * u
            f = fs - fs[prv]

            # 굽힘 저항: 외곽선이 뾰족하게 접히지 않게
            if bk:
                d2 = p[nxt2] - p
                L2 = np.sqrt(np.einsum("ij,ij->i", d2, d2)) + 1e-9
                fb = (bk * (L2 - self.bend_len) / L2)[:, None] * d2
                f += fb - fb[prv2]

            # 중심 스프링
            cen = p.mean(0)
            r = p - cen
            rl = np.sqrt(np.einsum("ij,ij->i", r, r)) + 1e-9
            f -= (rk * (rl - self.radius) / rl)[:, None] * r
            f += acc - c["anchor_k"] * cen

            # 면적 보존: 면적의 기울기 방향으로 민다
            pn, pp = p[nxt], p[prv]
            area = 0.5 * float(np.sum(p[:, 0] * pn[:, 1] - pn[:, 0] * p[:, 1]))
            s = 0.5 * scale * (self.area0 - area)
            f[:, 0] += s * (pn[:, 1] - pp[:, 1])
            f[:, 1] += s * (pp[:, 0] - pn[:, 0])

            v += f * h
            v *= keep
            p += v * h

            if self.pin is not None:
                p[self.pin] = self.pin_pos
                v[self.pin] = 0.0
            if ymax is not None:
                m = p[:, 1] > ymax
                if m.any():
                    p[m, 1] = ymax
                    v[m, 1] = np.minimum(v[m, 1], 0.0)
                    v[m, 0] *= 1.0 - fr
            if ymin is not None:
                m = p[:, 1] < ymin
                if m.any():
                    p[m, 1] = ymin
                    v[m, 1] = np.maximum(v[m, 1], 0.0)
                    v[m, 0] *= 1.0 - fr
            if xmin is not None:
                m = p[:, 0] < xmin
                if m.any():
                    p[m, 0] = xmin
                    v[m, 0] = np.maximum(v[m, 0], 0.0)
                    v[m, 1] *= 1.0 - fr
            if xmax is not None:
                m = p[:, 0] > xmax
                if m.any():
                    p[m, 0] = xmax
                    v[m, 0] = np.minimum(v[m, 0], 0.0)
                    v[m, 1] *= 1.0 - fr

        if float(np.max(np.abs(self.vel))) < 3.0:
            self._still += dt
            if self._still > 0.25:
                self.awake = False
                self.vel[:] = 0.0
                self._sleep_acc = (ax, ay)
        else:
            self._still = 0.0
