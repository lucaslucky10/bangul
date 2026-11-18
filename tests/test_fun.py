"""업그레이드: 벽 타기, 철퍽·회전, 마우스 놀이, 말풍선, 많은 앱 반응, 시간대 색 (화면 없이).

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import copy
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from behavior import CLIMB, DIZZY, FALL, SLEEP, Senses  # noqa: E402
from config import DEFAULTS  # noqa: E402
from pet import Pet  # noqa: E402
from physics import World  # noqa: E402
from reactions import DEFAULT_RULES, REACTIONS, Reactions  # noqa: E402
from render import tint_for_hour  # noqa: E402
from test_sim import FakeWindow, make_cfg  # noqa: E402

DT = 1.0 / 60.0
W = (0, 0, 1200, 800)


def run(pet, world, seconds, senses=None, each=None):
    for _ in range(int(seconds / DT)):
        pet.step(DT, world, senses)
        if each:
            each(pet)


def settled(cfg=None, x=500.0, world=None, seed=1):
    cfg = cfg or make_cfg()
    world = world or World(*W)
    pet = Pet(x, 800 - cfg["pet"]["radius"] - 1, cfg, random.Random(seed))
    run(pet, world, 1.0)
    return pet, world


def quiet_speech(cfg):
    cfg["speech"]["chance"] = 1.0
    cfg["speech"]["min_gap"] = 0.0
    return cfg


class WallTest(unittest.TestCase):
    def test_placing_next_to_wall_sticks_and_crawls(self):
        cfg = make_cfg()
        pet, world = settled(cfg, x=600.0)
        x0, y0 = pet.body.x, pet.body.y
        pet.grab(x0, y0, 0.0)
        for i in range(1, 31):                    # 오른쪽 벽 가운데로 천천히 끌어다 놓는다
            pet.drag(x0 + i * 19, y0 - i * 10, i * 0.05)
            pet.step(DT, world)
        pet.release(1.5)
        self.assertEqual(pet.body.wall, 1, "벽에 갖다 놓으면 붙는다")
        self.assertEqual(pet.behavior.state, CLIMB)
        ys = []
        run(pet, world, 20.0, each=lambda p: ys.append((p.body.y, p.body.wall)))
        on_wall = [y for y, w in ys if w]
        self.assertGreater(max(on_wall) - min(on_wall), 30, "벽을 따라 오르내린다")

    def test_comes_down_or_lets_go_eventually(self):
        cfg = make_cfg()
        cfg["behavior"]["wall_time"] = [2.0, 2.0]
        for letgo, expect in ((0.0, "내려온다"), (1.0, "놓친다")):
            cfg["behavior"]["wall_letgo_chance"] = letgo
            pet, world = settled(copy.deepcopy(cfg), x=600.0)
            pet.body.ground = None
            pet.body.y = 400.0
            pet.stick_to_wall(-1)
            states = []
            run(pet, world, 25.0, each=lambda p: states.append(p.behavior.state))
            self.assertEqual(pet.body.ground.key, "floor", expect)
            self.assertEqual(pet.body.wall, 0)
            if letgo:
                self.assertIn(FALL, states)

    def test_walking_into_wall_can_climb(self):
        cfg = make_cfg(only="walk")
        cfg["behavior"]["climb_chance"] = 1.0
        pet, world = settled(cfg, x=1100.0)
        pet.behavior.dir = 1
        walls = []
        run(pet, world, 8.0, each=lambda p: walls.append(p.body.wall))
        self.assertIn(1, walls, "걷다가 벽을 만나 타고 오른다")
        self.assertLess(min(p for p in [pet.body.y]), 800)

    def test_slow_throw_into_wall_sticks(self):
        cfg = make_cfg()
        cfg["fun"]["wall_stick_chance"] = 1.0
        world = World(*W)
        pet = Pet(900, 300, cfg, random.Random(2))
        pet.body.vx, pet.body.vy = 500.0, -100.0
        run(pet, world, 1.0)
        self.assertEqual(pet.body.wall, 1)


class ImpactTest(unittest.TestCase):
    def test_hard_landing_splats(self):
        cfg = quiet_speech(make_cfg())
        world = World(*W)
        pet = Pet(500, 100, cfg, random.Random(3))
        pet.body.vy = 2600.0
        drops = []
        run(pet, world, 0.5, each=lambda p: drops.append(sum(q.kind == "drop" for q in p.fx.parts)))
        self.assertGreaterEqual(max(drops), 6, "물방울이 튄다")
        self.assertIsNotNone(pet.bubble)

    def test_very_hard_hit_makes_dizzy(self):
        cfg = make_cfg()
        world = World(*W)
        pet = Pet(500, 100, cfg, random.Random(3))
        pet.body.vy = 3200.0
        run(pet, world, 0.4)
        self.assertEqual(pet.emote, "dizzy")
        self.assertIn("stars", pet.marks)

    def test_thrown_pet_spins_then_rights_itself(self):
        cfg = make_cfg()
        cfg["fun"]["wall_stick_speed"] = 0.0
        pet, world = settled(cfg, x=300.0)
        pet.grab(300, 700, 0.0)
        for i in range(1, 11):
            pet.drag(300 + i * 15, 700 - i * 15, i * 0.01)
            pet.step(DT, world)
        pet.release(0.1)
        angles = []
        run(pet, world, 0.4, each=lambda p: angles.append(p.angle))
        self.assertGreater(max(abs(a) for a in angles), 30, "공중에서 돈다")
        run(pet, world, 4.0)
        self.assertAlmostEqual(pet.angle, 0.0, delta=0.5, msg="내려앉으면 바로 선다")


class CursorPlayTest(unittest.TestCase):
    def test_swipe_through_knocks_it(self):
        pet, world = settled()
        b = pet.body
        x0 = b.x
        path = [(b.x - 100, b.y), (b.x - 10, b.y), (b.x + 120, b.y)]
        for cx, cy in path:
            pet.step(DT, world, Senses(cursor=(cx, cy), cursor_v=(5000.0, 0.0), cursor_speed=5000.0))
        self.assertIsNone(pet.body.ground, "밀려서 뜬다")
        run(pet, world, 1.5)
        self.assertGreater(pet.body.x - x0, 40, "커서가 간 쪽으로 밀린다")

    def test_petting_makes_it_happy(self):
        pet, world = settled()
        b = pet.body
        hearts = []
        for i in range(90):                       # 머리를 좌우로 문지른다
            cx = b.x + 0.4 * b.r * math.sin(i * 0.3)
            pet.step(DT, world, Senses(cursor=(cx, b.y - 0.3 * b.r), cursor_v=(300.0, 0.0), cursor_speed=300.0))
            hearts.append(sum(q.kind == "heart" for q in pet.fx.parts))
        self.assertEqual(pet.emote, "petted")
        self.assertEqual(pet.face.eyes, "happy")
        self.assertGreater(max(hearts), 0)

    def test_circling_cursor_makes_dizzy(self):
        pet, world = settled()
        b = pet.body
        for i in range(200):                      # 3바퀴 이상
            a = i * 0.1
            pet.step(DT, world, Senses(cursor=(b.x + 3 * b.r * math.cos(a), b.y + 3 * b.r * math.sin(a)),
                                       cursor_v=(400.0, 0.0), cursor_speed=400.0))
        self.assertEqual(pet.emote, "dizzy")
        states = set()
        run(pet, world, 1.0, each=lambda p: states.add(p.behavior.state))
        self.assertIn(DIZZY, states, "비틀거린다")

    def test_fast_cursor_nearby_startles(self):
        pet, world = settled()
        b = pet.body
        pet.step(DT, world, Senses(cursor=(b.x + 2.0 * b.r, b.y), cursor_v=(0.0, 3000.0), cursor_speed=3000.0))
        self.assertIn("exclaim", pet.marks)
        self.assertIsNone(pet.body.ground, "폴짝 뛴다")

    def test_shaking_makes_dizzy_then_angry(self):
        cfg = quiet_speech(make_cfg())
        pet, world = settled(cfg)
        for rnd in range(2):
            pet.grab(pet.body.x, pet.body.y, 0.0)
            for i in range(40):
                pet.drag(500 + (60 if i % 4 < 2 else -60), 400, i * 0.016)
                pet.step(DT, world)
            pet.release(1.0, throw=False)
            self.assertEqual(pet.emote, "dizzy")
            run(pet, world, 4.0)
        self.assertEqual(pet.emote, "angry", "두 번째로 흔들면 화낸다")
        self.assertIn("anger", pet.marks)

    def test_double_click_cheer(self):
        pet, world = settled()
        pet.cheer()
        self.assertEqual(pet.emote, "joy")
        tops = []
        run(pet, world, 1.0, each=lambda p: tops.append(p.body.y))
        self.assertLess(min(tops), 800 - 100, "높이 뛴다")


class SpeechTest(unittest.TestCase):
    def test_bubble_has_gap(self):
        cfg = make_cfg()
        cfg["speech"]["chance"] = 1.0
        pet, world = settled(cfg)
        pet._say_cool = 0.0
        pet.say("hello")
        first = pet.bubble[0]
        pet.say("cheer")
        self.assertEqual(pet.bubble[0], first, "바로 다른 말을 덮어쓰지 않는다")
        run(pet, world, 3.0)
        self.assertIsNone(pet.bubble, "잠시 뒤 사라진다")

    def test_can_turn_off(self):
        cfg = make_cfg()
        cfg["speech"]["enabled"] = False
        pet, _ = settled(cfg)
        pet.say("hello", force=True)
        self.assertIsNone(pet.bubble)


class ManyReactionsTest(unittest.TestCase):
    def setUp(self):
        self.m = Reactions({"rules": DEFAULT_RULES}).match

    def test_programs(self):
        cases = {
            ("Spotify.exe", "Spotify Premium"): "music",
            ("chrome.exe", "Lo-fi - YouTube Music"): "music",
            ("chrome.exe", "고양이 영상 - YouTube - Chrome"): "popcorn",
            ("msedge.exe", "넷플릭스 - Microsoft Edge"): "popcorn",
            ("League of Legends.exe", "League of Legends"): "gaming",
            ("KakaoTalk.exe", "카카오톡"): "chat",
            ("Discord.exe", "#general - Discord"): "chat",
            ("Zoom.exe", "Zoom 회의"): "meeting",
            ("Photoshop.exe", "그림.psd"): "drawing",
            ("EXCEL.EXE", "가계부.xlsx - Excel"): "sheet",
            ("Acrobat.exe", "논문.pdf"): "reading",
            ("WindowsTerminal.exe", "PowerShell"): "terminal",
            ("claude.exe", "Claude"): "ai",
            ("chrome.exe", "ChatGPT"): "ai",
            ("chrome.exe", "쿠팡! - Chrome"): "shopping",
            ("OUTLOOK.EXE", "받은 편지함"): "mail",
            ("ONENOTE.EXE", "필기"): "study",
            ("Code.exe", "main.py"): "focus",
            ("Hwp.exe", "보고서.hwp"): "typing",
            ("chrome.exe", "pet.py - GitHub"): "focus",
            ("chrome.exe", "Google 검색"): None,
            ("explorer.exe", ""): None,
        }
        for (proc, title), want in cases.items():
            self.assertEqual(self.m(proc, title), want, (proc, title))

    def test_claude_and_gpt_look_the_same(self):
        """Claude든 ChatGPT든 (앱·Codex·웹 모두) 같은 'AI랑 같이 일하기' 반응."""
        for proc, title, url in (("claude.exe", "Claude", ""), ("ChatGPT.exe", "ChatGPT", ""), ("Codex.exe", "Codex", ""),
                                 ("chrome.exe", "새 대화 - Claude - Chrome", ""), ("chrome.exe", "ChatGPT - Chrome", ""),
                                 # ChatGPT 대화 화면은 제목에 사이트 이름이 없다: 주소로 안다
                                 ("chrome.exe", "파이썬 리스트 정렬 - Chrome", "chatgpt.com/c/68ab12"),
                                 ("msedge.exe", "유튜브 추천 알고리즘 설명 - Edge", "https://chatgpt.com/c/1"),
                                 ("whale.exe", "보고서 다듬기", "gemini.google.com/app/1")):
            self.assertEqual(self.m(proc, title, url), "ai", (proc, title, url))
        self.assertEqual(self.m("chrome.exe", "파이썬 리스트 정렬 - Chrome", "www.google.com/search?q=x"), None)
        info = REACTIONS["ai"]
        self.assertEqual((info["prop"], info["fx"]), ("keyboard", "zap"))

    def test_keeps_talking_about_the_same_task(self):
        """같은 일을 계속하면 그 일에 맞춘 말을 가끔 다시 한다 (처음 한 번으로 끝나지 않는다)."""
        from lines import LINES
        cfg = quiet_speech(make_cfg())
        cfg["behavior"]["chatter_time"] = [4.0, 5.0]
        pet, world = settled(cfg, seed=4)
        said = []
        run(pet, world, 16.0, Senses(reaction="ai"),
            lambda p: p.bubble and p.bubble[0] in LINES["ai"] and (not said or said[-1] != id(p.bubble)) and said.append(id(p.bubble)))
        self.assertGreaterEqual(len(said), 3, said)

    def test_url_only_read_for_browsers(self):
        r = Reactions({"rules": DEFAULT_RULES})
        self.assertTrue(r.wants_url("chrome.exe"))
        self.assertTrue(r.wants_url("MSEDGE.EXE"))
        self.assertFalse(r.wants_url("Code.exe"))
        self.assertFalse(r.wants_url("KakaoTalk.exe"))

    def test_every_rule_points_to_a_known_reaction(self):
        for r in DEFAULT_RULES:
            self.assertIn(r["reaction"], REACTIONS)

    def test_each_reaction_looks_different(self):
        looks = {}
        for name in REACTIONS:
            pet, world = settled(make_cfg(walk=True), seed=5)
            seen = {"prop": set(), "eyes": set()}
            run(pet, world, 4.0, Senses(reaction=name),
                lambda p: (seen["prop"].add(p.prop), seen["eyes"].add(p.face.eyes)))
            f = pet.face
            looks[name] = (frozenset(seen["prop"] - {None}), pet.hat, f.eyewear, REACTIONS[name].get("fx"),
                           REACTIONS[name].get("mark"))
            info = REACTIONS[name]
            if info.get("prop"):
                self.assertIn(info["prop"], seen["prop"], name)
            if info.get("hat"):
                self.assertEqual(pet.hat, info["hat"], name)
        self.assertEqual(len(set(looks.values())), len(REACTIONS), "반응마다 생김새가 다르다")


class LookTest(unittest.TestCase):
    def test_eyes_follow_cursor(self):
        pet, world = settled()
        b = pet.body
        run(pet, world, 0.5, Senses(cursor=(b.x - 200, b.y - 200), cursor_speed=10.0))
        self.assertLess(pet.look, -0.5)
        self.assertLess(pet.look_y, -0.5)
        run(pet, world, 0.5, Senses(cursor=(b.x + 200, b.y + 100), cursor_speed=10.0))
        self.assertGreater(pet.look, 0.5)
        self.assertGreater(pet.look_y, 0.3)

    def test_time_tint(self):
        self.assertEqual([tint_for_hour(h) for h in (7, 12, 18, 23, 2)],
                         ["morning", "day", "evening", "night", "night"])
        pet, world = settled()
        run(pet, world, 0.1, Senses(hour=19))
        self.assertEqual(pet.tint, "evening")

    def test_sleeping_face_hides_glasses(self):
        pet, world = settled()
        run(pet, world, 8.0, Senses(hour=2, reaction="focus"))
        self.assertEqual(pet.behavior.state, SLEEP)
        self.assertIsNone(pet.face.eyewear)


if __name__ == "__main__":
    unittest.main()
