"""화면 없이 돌리는 물리·행동 테스트.

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import copy
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import DEFAULTS  # noqa: E402
from pet import Pet  # noqa: E402
from physics import Platform, ThrowEstimator, World  # noqa: E402
from windows_env import top_edge_platforms  # noqa: E402

DT = 1.0 / 60.0


def make_cfg(walk=False, only=None):
    """walk=False면 가만히만 있는다. only를 주면 그 상태만 고른다."""
    cfg = copy.deepcopy(DEFAULTS)
    w = cfg["behavior"]["weights"]
    if only:
        for k in w:
            w[k] = 1.0 if k == only else 0.0
    elif not walk:
        for k in w:
            w[k] = 1.0 if k == "idle" else 0.0
    return cfg


def run(pet, world, seconds, each=None):
    for _ in range(int(seconds / DT)):
        pet.step(DT, world)
        if each:
            each(pet)


class FakeWindow:
    """World.live 대신 쓰는 움직이는 창."""

    def __init__(self, y, x1, x2):
        self.pl = Platform(1, y, x1, x2)
        self.alive = True

    def live(self, key):
        return Platform(key, self.pl.y, self.pl.x1, self.pl.x2) if self.alive and key == 1 else None

    def move(self, dx, dy):
        self.pl = Platform(1, self.pl.y + dy, self.pl.x1 + dx, self.pl.x2 + dx)


class DropTest(unittest.TestCase):
    def test_falls_bounces_and_rests_on_floor(self):
        world = World(0, 0, 1000, 600)
        pet = Pet(500, 50, make_cfg(), random.Random(1))
        bounces = []
        run(pet, world, 4.0, lambda p: bounces.append(p.body.vy < 0 and p.body.ground is None))
        self.assertIs(pet.body.ground.key, "floor")
        self.assertAlmostEqual(pet.body.bottom, 600, places=3)
        ups = sum(1 for a, b in zip(bounces, bounces[1:]) if b and not a)
        self.assertGreaterEqual(ups, 2, "적어도 두 번은 튕겨야 한다")
        self.assertFalse(pet.soft.awake, "멈춘 뒤에는 소프트바디가 잠든다")

    def test_squash_then_recover(self):
        world = World(0, 0, 1000, 600)
        pet = Pet(500, 50, make_cfg(), random.Random(1))
        ratios = []
        run(pet, world, 3.0, lambda p: ratios.append(p.soft.size()[1] / p.soft.size()[0]))
        self.assertLess(min(ratios), 0.8, "착지할 때 납작해져야 한다")
        self.assertGreater(ratios[-1], 0.85, "다시 둥글게 돌아와야 한다")
        self.assertAlmostEqual(pet.soft.area() / pet.soft.area0, 1.0, delta=0.05)


class ThrowTest(unittest.TestCase):
    def test_estimator_uses_last_100ms(self):
        est = ThrowEstimator(0.1)
        for i in range(30):            # 처음엔 느리게, 마지막 0.1초는 오른쪽으로 2000 px/s
            t = i * 0.01
            x = i * 1.0 if i < 20 else 19 + (i - 19) * 20.0
            est.add(t, x, 100.0)
        vx, vy = est.velocity(0.29)
        self.assertAlmostEqual(vx, 2000, delta=150)
        self.assertAlmostEqual(vy, 0, delta=1)

    def test_still_cursor_drops_without_speed(self):
        est = ThrowEstimator(0.1)
        est.add(0.0, 0, 0)
        est.add(0.05, 50, 0)
        self.assertEqual(est.velocity(0.5), (0.0, 0.0))

    def test_throw_hits_wall_and_bounces(self):
        world = World(0, 0, 1000, 600)
        pet = Pet(300, 300, make_cfg(), random.Random(2))
        pet.grab(300, 300, 0.0)
        for i in range(1, 11):         # 0.1초 동안 오른쪽 위로 3000, -600 px/s
            t = i * 0.01
            pet.drag(300 + 3000 * t, 300 - 600 * t, t)
            pet.step(DT, world)
        pet.release(0.1)
        self.assertAlmostEqual(pet.body.vx, 3000, delta=200)
        hit = []
        run(pet, world, 1.0, lambda p: hit.append(p.body.vx < 0))
        self.assertTrue(any(hit), "오른쪽 벽에 맞고 튕겨 나와야 한다")
        run(pet, world, 4.0)
        self.assertEqual(pet.body.ground.key, "floor")

    def test_held_pet_dangles(self):
        world = World(0, 0, 1000, 600)
        pet = Pet(300, 300, make_cfg(), random.Random(3))
        top = pet.body.y - pet.radius
        pet.grab(300, top + 2, 0.0)
        run(pet, world, 1.0)
        w, h = pet.soft.size()
        self.assertGreater(h, w, "윗부분을 잡으면 아래로 늘어진다")


class WindowRideTest(unittest.TestCase):
    def setUp(self):
        self.win = FakeWindow(300, 200, 700)
        self.world = World(0, 0, 1200, 800, platforms=[self.win.pl], live=self.win.live)
        self.pet = Pet(400, 50, make_cfg(), random.Random(4))
        run(self.pet, self.world, 2.0)

    def test_lands_on_window_top(self):
        self.assertEqual(self.pet.body.ground.key, 1)
        self.assertAlmostEqual(self.pet.body.bottom, 300, places=3)

    def test_moves_with_window(self):
        x0 = self.pet.body.x
        for _ in range(60):            # 1초에 오른쪽 240, 위로 60
            self.win.move(4, -1)
            self.world.platforms = [self.win.pl]
            self.pet.step(DT, self.world)
        self.assertEqual(self.pet.body.ground.key, 1)
        self.assertAlmostEqual(self.pet.body.x - x0, 240, delta=15)
        self.assertAlmostEqual(self.pet.body.bottom, 240, places=3)

    def test_steppy_slow_drag_does_not_slip(self):
        x0 = self.pet.body.x
        for i in range(60):            # 30Hz로 띄엄띄엄 움직이는 창 (평균 150 px/s)
            if i % 2 == 0:
                self.win.move(5, 0)
            self.world.platforms = [self.win.pl]
            self.pet.step(DT, self.world)
        self.assertAlmostEqual(self.pet.body.x - x0, 150, delta=3)

    def test_fast_jerk_slides(self):
        x0 = self.pet.body.x
        self.win.move(80, 0)           # 한 프레임에 80px (4800 px/s)
        run(self.pet, self.world, 0.5)
        self.assertEqual(self.pet.body.ground.key, 1)
        self.assertLess(self.pet.body.x - x0, 60, "급하게 움직이면 창 위에서 미끄러진다")

    def test_relands_on_window_moving_down(self):
        for _ in range(10):            # 창을 아래로 휙 내린다 (2400 px/s, 300 → 700)
            self.win.move(0, 40)
            self.pet.step(DT, self.world)
        self.assertIsNone(self.pet.body.ground)
        run(self.pet, self.world, 1.5)  # 창 목록(platforms)은 갱신하지 않아도
        self.assertEqual(self.pet.body.ground.key, 1, "멈춘 창에 다시 내려앉는다")

    def test_falls_when_window_minimized(self):
        self.win.alive = False
        self.world.platforms = []
        run(self.pet, self.world, 2.0)
        self.assertEqual(self.pet.body.ground.key, "floor")

    def test_falls_when_window_drops_fast(self):
        for _ in range(3):             # 한 프레임에 60px씩 아래로 (3600 px/s)
            self.win.move(0, 60)
            self.pet.step(DT, self.world)
        self.assertIsNone(self.pet.body.ground)

    def test_falls_when_covered(self):
        self.pet.check_support([])
        self.assertIsNotNone(self.pet.body.ground)   # 한 번은 봐준다
        self.pet.check_support([])
        self.assertIsNone(self.pet.body.ground)


class WalkTest(unittest.TestCase):
    def test_walks_and_stays_on_screen(self):
        cfg = make_cfg(only="walk")
        cfg["behavior"]["edge_turn_chance"] = 1.0
        world = World(0, 0, 400, 400)
        pet = Pet(200, 300, cfg, random.Random(5))
        xs = []
        run(pet, world, 30.0, lambda p: xs.append(p.body.x))
        self.assertGreater(max(xs) - min(xs), 100, "걸어 다녀야 한다")
        self.assertGreaterEqual(min(xs), pet.radius - 1e-6)
        self.assertLessEqual(max(xs), 400 - pet.radius + 1e-6)

    def test_turns_at_window_edge(self):
        cfg = make_cfg(only="walk")
        cfg["behavior"]["edge_turn_chance"] = 1.0
        win = FakeWindow(300, 300, 500)
        world = World(0, 0, 1200, 800, platforms=[win.pl], live=win.live)
        pet = Pet(400, 200, cfg, random.Random(6))
        run(pet, world, 30.0)
        self.assertEqual(pet.body.ground.key, 1, "모서리에서 돌아서서 창 위에 남는다")


class OcclusionTest(unittest.TestCase):
    def test_top_edge_split_by_higher_window(self):
        rects = [
            (2, 300, 100, 500, 400),   # 위쪽 창: 아래 창의 윗변(y=200) 가운데를 덮는다
            (1, 100, 200, 800, 600),
        ]
        pls = top_edge_platforms(rects, 50, 0)
        segs = sorted((p.key, p.x1, p.x2) for p in pls)
        self.assertEqual(segs, [(1, 100, 300), (1, 500, 800), (2, 300, 500)])

    def test_fully_covered_window_has_no_platform(self):
        rects = [(2, 0, 0, 1000, 800), (1, 100, 200, 800, 600)]
        self.assertEqual([p.key for p in top_edge_platforms(rects, 50, 10)], [])


if __name__ == "__main__":
    unittest.main()
