"""4단계 행동·맥락 반응 테스트 (화면 없이).

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from behavior import CHASE, FLEE, IDLE, JUMP, SIT, SLEEP, WALK, Senses  # noqa: E402
from config import DEFAULTS  # noqa: E402
from pet import Pet  # noqa: E402
from physics import World, ballistic  # noqa: E402
from reactions import Reactions  # noqa: E402
from test_sim import FakeWindow, make_cfg  # noqa: E402

DT = 1.0 / 60.0


def run(pet, world, seconds, senses=None, each=None):
    for _ in range(int(seconds / DT)):
        pet.step(DT, world, senses)
        if each:
            each(pet)


def settled(cfg, x=500.0, world=None, seed=1):
    world = world or World(0, 0, 1200, 800)
    pet = Pet(x, 800 - cfg["pet"]["radius"] - 1, cfg, random.Random(seed))
    run(pet, world, 1.0)
    return pet, world


class JumpTest(unittest.TestCase):
    def test_ballistic_reaches_target(self):
        g = 2400.0
        x, y = 100.0, 700.0
        vx, vy = ballistic(x, y, 340.0, 520.0, g, 40.0)
        best = 1e9
        for _ in range(2000):
            vy += g * 1e-3
            x += vx * 1e-3
            y += vy * 1e-3
            if vy > 0:
                best = min(best, math.hypot(x - 340.0, y - 520.0))
        self.assertLess(best, 3.0)

    def test_jumps_up_onto_nearby_window(self):
        win = FakeWindow(640, 300, 700)            # 바닥(800)보다 160px 높은 창
        world = World(0, 0, 1200, 800, platforms=[win.pl], live=win.live)
        cfg = make_cfg(only="jump")
        pet, _ = settled(cfg, x=180.0, world=world)
        states = set()
        run(pet, world, 6.0, each=lambda p: states.add(p.behavior.state))
        self.assertIn(JUMP, states)
        self.assertEqual(pet.body.ground.key, 1, "옆의 높은 창 위로 뛰어올라야 한다")

    def test_hops_in_place_without_targets(self):
        cfg = make_cfg(only="jump")
        pet, world = settled(cfg)
        airborne = []
        run(pet, world, 8.0, each=lambda p: airborne.append(p.body.ground is None))
        self.assertTrue(any(airborne))
        self.assertEqual(pet.body.ground.key, "floor")


class SleepTest(unittest.TestCase):
    def test_dozes_then_sleeps_when_user_idle_and_wakes_on_input(self):
        pet, world = settled(make_cfg())
        s = Senses(idle_seconds=200.0)
        run(pet, world, 1.0, s)
        self.assertEqual((pet.behavior.state, pet.face.eyes), (SLEEP, "drowsy"))
        run(pet, world, 6.0, s)
        self.assertEqual((pet.behavior.sleep_phase, pet.face.eyes), ("sleep", "sleep"))
        breaths = []
        run(pet, world, 3.2, s, lambda p: breaths.append(p.breath))
        self.assertGreater(max(breaths) - min(breaths), 0.04, "숨을 쉰다")
        run(pet, world, 0.5, Senses(idle_seconds=0.2))
        self.assertEqual(pet.behavior.state, IDLE, "사용자가 돌아오면 깬다")

    def test_sleeps_at_night_and_poke_wakes(self):
        pet, world = settled(make_cfg())
        night = Senses(hour=1)
        run(pet, world, 7.0, night)
        self.assertEqual(pet.behavior.sleep_phase, "sleep")
        pet.poke(pet.body.x, pet.body.y - pet.radius)
        run(pet, world, 0.1, night)
        self.assertNotEqual(pet.behavior.state, SLEEP)
        run(pet, world, 20.0, night)
        self.assertNotEqual(pet.behavior.state, SLEEP, "깨운 뒤 잠깐은 다시 자지 않는다")

    def test_daytime_active_user_stays_awake(self):
        pet, world = settled(make_cfg(walk=True))
        states = set()
        run(pet, world, 30.0, Senses(hour=14, idle_seconds=5.0), lambda p: states.add(p.behavior.state))
        self.assertNotIn(SLEEP, states)


class CursorTest(unittest.TestCase):
    def _cursor_run(self, flee_chance):
        cfg = make_cfg()
        cfg["behavior"]["flee_chance"] = flee_chance
        pet, world = settled(cfg)
        x0 = pet.body.x
        s = Senses(cursor=(x0 + 200.0, 760.0), cursor_speed=800.0)
        states = set()
        run(pet, world, 2.0, s, lambda p: states.add(p.behavior.state))
        return pet, x0, states

    def test_chases_fast_cursor(self):
        pet, x0, states = self._cursor_run(0.0)
        self.assertIn(CHASE, states)
        self.assertGreater(pet.body.x - x0, 60, "커서 쪽으로 간다")

    def test_flees_fast_cursor(self):
        pet, x0, states = self._cursor_run(1.0)
        self.assertIn(FLEE, states)
        self.assertLess(pet.body.x - x0, -60, "커서 반대쪽으로 도망간다")

    def test_ignores_slow_cursor(self):
        pet, world = settled(make_cfg())
        states = set()
        run(pet, world, 2.0, Senses(cursor=(pet.body.x + 150, 760.0), cursor_speed=50.0),
            lambda p: states.add(p.behavior.state))
        self.assertFalse(states & {CHASE, FLEE})


class ReactionTest(unittest.TestCase):
    def setUp(self):
        self.rules = Reactions(DEFAULTS["reactions"])

    def test_rule_matching(self):
        m = self.rules.match
        self.assertEqual(m("Code.exe", "main.py - DesktopPet - Visual Studio Code"), "focus")
        self.assertEqual(m("HWP.EXE", "보고서.hwp"), "typing")
        self.assertEqual(m("chrome.exe", "고양이 영상 - YouTube - Chrome"), "popcorn")
        self.assertEqual(m("msedge.exe", "YouTube"), "popcorn")
        self.assertIsNone(m("chrome.exe", "Google 검색 - Chrome"))
        self.assertIsNone(m("unknown.exe", "YouTube 메모.txt"))
        self.assertIsNone(m("", ""))

    def _react(self, reaction, seconds=4.0):
        pet, world = settled(make_cfg(walk=True), seed=7)
        seen = {"activity": set(), "expr": set(), "state": set(), "kernel": False}

        def look(p):
            seen["activity"].add(p.behavior.activity)
            seen["expr"].add(p.face.eyes)
            seen["state"].add(p.behavior.state)
            seen["kernel"] |= p.behavior.kernel > 0
        run(pet, world, seconds, Senses(reaction=reaction), look)
        return pet, seen

    def test_vscode_focus_wears_glasses(self):
        pet, seen = self._react("focus")
        self.assertEqual(pet.face.eyewear, "glasses")
        self.assertIn("focus", seen["expr"])

    def test_hwp_typing_on_keyboard(self):
        pet, seen = self._react("typing")
        self.assertIn(SIT, seen["state"], "바로 앉아서")
        self.assertIn("typing", seen["activity"])
        self.assertGreater(pet.behavior.beat, 10, "계속 두드린다")

    def test_youtube_popcorn(self):
        pet, seen = self._react("popcorn")
        self.assertIn("popcorn", seen["activity"])
        self.assertTrue(seen["kernel"], "팝콘을 먹는다")

    def test_reactions_differ(self):
        acts = {r: (self._react(r)[1]["activity"] - {None}, self._react(r)[0].face.eyewear)
                for r in ("focus", "typing", "popcorn", None)}
        self.assertEqual(len({(frozenset(a), g) for a, g in acts.values()}), 4)


class MixTest(unittest.TestCase):
    def test_wanders_through_states_on_its_own(self):
        win = FakeWindow(620, 350, 800)
        world = World(0, 0, 1200, 800, platforms=[win.pl], live=win.live)
        pet, _ = settled(DEFAULTS, x=250.0, world=world, seed=11)
        states = set()
        run(pet, world, 120.0, Senses(hour=14, idle_seconds=1.0), lambda p: states.add(p.behavior.state))
        self.assertTrue({IDLE, WALK, SIT, JUMP} <= states, states)


if __name__ == "__main__":
    unittest.main()
