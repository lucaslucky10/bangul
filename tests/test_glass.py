"""OneGlass 유리 테두리 위 걷기: 파일 읽기, 둥근 모서리 둘레 경로, 올라타기·사라지면 떨어지기.

    .venv\\Scripts\\python.exe -m unittest tests.test_glass -v
"""
import json
import math
import os
import random
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from glass import GlassEdges, clip_under  # noqa: E402
from pet import Pet  # noqa: E402
from physics import Platform, World  # noqa: E402
from test_sim import DT, make_cfg  # noqa: E402

SAMPLE = {"version": 1, "updated": "2026-11-23T02:18:43.733+09:00", "scale": 1.75, "surfaces": [
    {"id": "dock.left", "kind": "dock", "x": 18, "y": 1699, "w": 252, "h": 91, "r": 46},
    {"id": "dock.apps", "kind": "dock", "x": 1024, "y": 1699, "w": 542, "h": 91, "r": 46},
]}
DPR = 1.75
FLOOR = 1800 / DPR


class FileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "glass-edges.json")
        self.alive = True
        self.g = GlassEdges(self.path, alive=lambda: self.alive, alive_every=0.0)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)
        st = os.stat(self.path)                      # 같은 시각에 두 번 써도 바뀐 것으로 보이게
        os.utime(self.path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))

    def test_missing_file_means_no_glass(self):
        self.assertFalse(self.g.poll(0))
        self.assertEqual(self.g.platforms(DPR), [])

    def test_reads_physical_and_converts_to_logical(self):
        self.write(json.dumps(SAMPLE))
        self.assertTrue(self.g.poll(0))
        pls = self.g.platforms(DPR)
        self.assertEqual([p.key for p in pls], ["glass:dock.left", "glass:dock.apps"])
        apps = pls[1]
        self.assertAlmostEqual(apps.y, 1699 / DPR)
        self.assertAlmostEqual(apps.x1, 1024 / DPR)
        self.assertAlmostEqual(apps.x2, (1024 + 542) / DPR)
        self.assertAlmostEqual(apps.rc, 91 / 2 / DPR, msg="반경은 높이의 절반을 넘지 않는다")
        self.assertFalse(self.g.poll(0), "그대로면 바뀐 게 없다")

    def test_broken_json_keeps_last_good(self):
        self.write(json.dumps(SAMPLE))
        self.g.poll(0)
        self.write('{"version":1,"surfaces":[{"id":"dock.le')
        self.assertFalse(self.g.poll(1))
        self.assertEqual(len(self.g.platforms(DPR)), 2)

    def test_dock_hidden_and_oneglass_gone(self):
        self.write(json.dumps(SAMPLE))
        self.g.poll(0)
        self.write(json.dumps(dict(SAMPLE, surfaces=[])))
        self.assertTrue(self.g.poll(1))
        self.assertEqual(self.g.platforms(DPR), [])
        self.write(json.dumps(SAMPLE))
        self.g.poll(2)
        self.alive = False                            # 파일은 남았지만 OneGlass가 꺼졌다
        self.assertTrue(self.g.poll(3))
        self.assertEqual(self.g.platforms(DPR), [])

    def test_clip_window_edge_under_panel(self):
        win = Platform(7, 500.0, 100.0, 900.0)
        out = clip_under([win], [("glass:panel.x", 300.0, 450.0, 600.0, 800.0)])
        self.assertEqual([(p.x1, p.x2) for p in out], [(100.0, 300.0), (600.0, 900.0)])
        self.assertIs(clip_under([win], [("glass:dock", 0, 900, 999, 950)])[0], win)


def capsule(slope=60.0):
    s = SAMPLE["surfaces"][1]
    rc = s["r"] / DPR
    return Platform("glass:dock.apps", s["y"] / DPR, s["x"] / DPR, (s["x"] + s["w"]) / DPR,
                    rc=rc, slope=math.radians(slope))


class PathTest(unittest.TestCase):
    def test_perimeter_path_follows_rounded_corner(self):
        pl, r = capsule(), 34.0
        lo, hi = pl.span(r)
        a = pl.x1 + pl.rc                             # 왼쪽 모서리 호의 중심
        self.assertLess(lo, a)
        self.assertGreater(hi, pl.x2 - pl.rc)
        self.assertEqual(pl.contact((pl.x1 + pl.x2) / 2, r), pl.y)
        prev = pl.y
        for i in range(11):                           # 왼쪽 어깨: 바깥으로 갈수록 내려가고, 몸 중심은 호에서 rc+r
            x = a - (a - lo) * i / 10
            c = pl.contact(x, r)
            self.assertGreaterEqual(c, prev - 1e-9)
            prev = c
            cy = c - r
            self.assertAlmostEqual(math.hypot(x - a, cy - (pl.y + pl.rc)), pl.rc + r, places=6)
            self.assertLessEqual(pl.tilt(x, r), 0.0)
        self.assertAlmostEqual(pl.tilt(lo, r), -math.radians(60), places=6)
        self.assertIsNone(pl.contact(lo - 1, r))
        self.assertGreater(pl.tilt(hi, r), 0.0)

    def test_flat_platform_unchanged(self):
        pl = Platform(1, 300.0, 100.0, 400.0)
        self.assertEqual(pl.span(34), (100.0, 400.0))
        self.assertEqual(pl.contact(250, 34), 300.0)
        self.assertIsNone(pl.contact(401, 34))
        self.assertEqual(pl.tilt(250, 34), 0.0)


def walker(turn):
    """쉬지 않고 오래 걷는 방울이 설정. turn: 어깨 끝에서 돌아설 확률."""
    cfg = make_cfg(only="walk")
    cfg["behavior"]["edge_turn_chance"] = turn
    cfg["behavior"]["walk_time"] = [60.0, 60.0]
    cfg["behavior"]["idle_time"] = [0.1, 0.2]
    return cfg


class RideTest(unittest.TestCase):
    def setUp(self):
        self.pl = capsule()
        self.visible = True
        self.world = World(0, 0, 2880 / DPR, FLOOR, live=self.live)
        self.world.platforms = [self.pl]

    def live(self, key):
        return self.pl if self.visible and key == self.pl.key else None

    def test_lands_walks_around_shoulder_and_falls_when_dock_hides(self):
        cfg = walker(1.0)                             # 어깨 끝에서 늘 돌아선다
        pet = Pet((self.pl.x1 + self.pl.x2) / 2, 700, cfg, random.Random(4))
        for _ in range(int(2.0 / DT)):
            pet.step(DT, self.world)
        self.assertEqual(pet.body.ground.key, "glass:dock.apps", "독 캡슐 위에 내려앉는다")
        self.assertAlmostEqual(pet.body.bottom, self.pl.y, places=3)
        lowest, tilt = 0.0, 0.0
        for _ in range(int(40.0 / DT)):
            pet.step(DT, self.world)
            b = pet.body
            self.assertIs(b.ground and b.ground.key, "glass:dock.apps", "돌아서면서 캡슐 위에 남는다")
            lowest = max(lowest, b.bottom - self.pl.y)
            tilt = max(tilt, abs(pet.angle))
        self.assertGreater(lowest, 5.0, "둥근 끝을 따라 어깨로 내려간다")
        self.assertGreater(tilt, 5.0, "어깨에서는 비탈만큼 기운다")
        self.visible = False                          # 독이 숨었다
        self.world.platforms = []
        for _ in range(int(3.0 / DT)):
            pet.step(DT, self.world)
        self.assertEqual(pet.body.ground.key, "floor")
        self.assertAlmostEqual(pet.angle, 0.0, places=3)

    def test_walks_off_shoulder_along_slope(self):
        cfg = walker(0.0)                             # 어깨 끝에서 미끄러져 내린다
        pet = Pet(self.pl.x1 + self.pl.rc + 5, 700, cfg, random.Random(5))
        pet.behavior.dir = -1
        left = False
        for _ in range(int(30.0 / DT)):
            pet.step(DT, self.world)
            if pet.last_event == "edge":
                left = True
                self.assertGreater(pet.body.vy, 0.0, "비탈 방향(아래)으로 떠난다")
                break
        self.assertTrue(left)

    def test_glass_jump_targets_weighted_down(self):
        cfg = make_cfg()
        pet = Pet((self.pl.x1 + self.pl.x2) / 2, FLOOR - 34, cfg, random.Random(6))
        pet.body.ground = self.world.floor_platform()
        targets = pet.behavior._jump_targets(pet, self.world)
        glass = [t for t in targets if t[1] is not None and t[1].rc > 0]
        self.assertEqual(len(glass), 1)
        self.assertAlmostEqual(glass[0][0], 2.0 * cfg["behavior"]["glass_jump"])
        xt = glass[0][2]
        self.assertTrue(self.pl.x1 + self.pl.rc <= xt <= self.pl.x2 - self.pl.rc, "평평한 윗부분을 노린다")
        self.assertTrue(any(t[1] is None for t in targets), "그 자리에서 폴짝할 수도 있다")


if __name__ == "__main__":
    unittest.main()
