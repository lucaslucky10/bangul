"""5단계: 설정 저장, 크기 조절, 자동 실행 테스트.

자동 실행 테스트는 실제 항목(Bangul)이 아니라 BangulTest라는 이름으로 넣었다가 지운다.
"""
import copy
import json
import os
import shutil
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import autostart  # noqa: E402
from config import DEFAULTS, load_config, save_setting  # noqa: E402

TMP = os.path.join(ROOT, "logs", "test_settings")
DT = 1.0 / 60.0


class SaveSettingTest(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.path = os.path.join(TMP, "config.json")

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def test_changes_only_that_value(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"pet": {"radius": 34, "points": 20}, "physics": {"gravity": 1234.0}}, f)
        self.assertTrue(save_setting(["pet", "radius"], 44, self.path))
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data, {"pet": {"radius": 44, "points": 20}, "physics": {"gravity": 1234.0}})
        cfg = load_config(self.path)
        self.assertEqual((cfg["pet"]["radius"], cfg["physics"]["gravity"]), (44, 1234.0))

    def test_does_not_overwrite_broken_file(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{ 고장난 파일")
        self.assertFalse(save_setting(["pet", "radius"], 44, self.path))
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{ 고장난 파일")


class AutostartTest(unittest.TestCase):
    NAME = "BangulTest"

    def tearDown(self):
        autostart.set_enabled(False, self.NAME)

    def test_register_and_remove(self):
        self.assertIsNone(autostart.registered(self.NAME))
        autostart.set_enabled(True, self.NAME)
        self.assertEqual(autostart.registered(self.NAME), autostart.command())
        autostart.set_enabled(False, self.NAME)
        self.assertIsNone(autostart.registered(self.NAME))
        autostart.set_enabled(False, self.NAME)      # 없어도 오류 없이

    def test_command_runs_this_project_without_console(self):
        cmd = autostart.command()
        self.assertIn("pythonw.exe", cmd)
        self.assertIn(os.path.join(ROOT, "main.py"), cmd)


class SizeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_resize_keeps_footing_and_lands(self):
        from overlay import Overlay
        from windows_env import WindowEnv

        cfg = copy.deepcopy(DEFAULTS)
        cfg["windows"]["enabled"] = False
        ov = Overlay(cfg, WindowEnv())
        w = ov.world
        ov.pet = ov._new_pet((500.0, w.floor - 200))
        for _ in range(120):
            ov.pet.step(DT, w)
        x0 = ov.pet.body.x
        for r in (56, 26, 44):
            ov.set_size(r)
            self.assertEqual(ov.pet.radius, r)
            for _ in range(60):
                ov.pet.step(DT, w)
            self.assertEqual(ov.pet.body.ground.key, "floor")
            self.assertAlmostEqual(ov.pet.body.bottom, w.floor, places=3)
            self.assertAlmostEqual(ov.pet.body.x, x0, delta=1.0)
            self.assertAlmostEqual(ov.pet.soft.area() / ov.pet.soft.area0, 1.0, delta=0.06)
        ov.deleteLater()

    def _overlay(self):
        from overlay import Overlay
        from windows_env import WindowEnv
        cfg = copy.deepcopy(DEFAULTS)
        cfg["windows"]["enabled"] = False
        return Overlay(cfg, WindowEnv())

    def test_summon_brings_pet_to_cursor_and_unhides(self):
        from PySide6.QtGui import QCursor
        ov = self._overlay()
        w = ov.world
        ov.pet = ov._new_pet((w.left + 50.0, w.floor - 40))
        ov.hide()
        ov.paused = True
        ov.summon()
        cx = min(max(QCursor.pos().x(), w.left + 2 * ov.pet.radius), w.right - 2 * ov.pet.radius)
        self.assertTrue(ov.isVisible())
        self.assertFalse(ov.paused)
        self.assertAlmostEqual(ov.pet.body.x, cx, delta=1.0)
        self.assertLess(ov.pet.body.y, w.top + 3 * ov.pet.radius, "화면 꼭대기에서 떨어진다")
        self.assertIsNotNone(ov.pet.bubble)
        ov.deleteLater()

    def test_rescue_when_off_screen(self):
        ov = self._overlay()
        w = ov.world
        ov.pet.body.x, ov.pet.body.y = w.right + 500.0, w.floor + 300.0
        ov._rescue()
        self.assertTrue(w.left <= ov.pet.body.x <= w.right)
        self.assertTrue(w.top <= ov.pet.body.y <= w.floor)
        ov.deleteLater()


if __name__ == "__main__":
    unittest.main()
