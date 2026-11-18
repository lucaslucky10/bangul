"""멈춤 지킴이·자동 실행 명령 테스트 (프로세스를 실제로 끝내거나 다시 띄우지는 않는다)."""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import autostart  # noqa: E402
import watchdog  # noqa: E402


class FakeDog(watchdog.Watchdog):
    def __init__(self, hang_after):
        super().__init__(["x"], os.path.join(ROOT, "logs", "test_watchdog"), hang_after)
        self.hung = []

    def _hang(self, seconds):           # 실제로는 hang.log를 쓰고 다시 띄운 뒤 끝낸다
        self.hung.append(seconds)


class WatchdogTest(unittest.TestCase):
    def test_quiet_loop_is_a_hang(self):
        dog = FakeDog(1.5)
        dog.start()
        time.sleep(3.2)
        dog.stop()
        self.assertEqual(len(dog.hung), 1)
        self.assertGreater(dog.hung[0], 1.5)

    def test_beating_loop_is_fine(self):
        dog = FakeDog(1.5)
        dog.start()
        end = time.time() + 3.2
        while time.time() < end:
            dog.beat()
            time.sleep(0.2)
        dog.stop()
        self.assertEqual(dog.hung, [])

    def test_stop_before_hang(self):
        dog = FakeDog(1.5)
        dog.start()
        dog.stop()                       # 꺼지는 중에는 멈춤으로 보지 않는다
        time.sleep(2.5)
        self.assertEqual(dog.hung, [])

    def test_off(self):
        dog = FakeDog(0)
        dog.start()
        self.assertIsNone(dog._thread)

    def test_dump_writes_all_threads(self):
        dog = watchdog.Watchdog(["x"], os.path.join(ROOT, "logs", "test_watchdog"), 15)
        path = os.path.join(dog.log_dir, "hang.log")
        if os.path.exists(path):
            os.remove(path)
        dog._dump(16.0)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("16초", text)
        self.assertIn("test_dump_writes_all_threads", text)

    def test_relaunch_command_drops_test_and_after_options(self):
        cmd = watchdog.relaunch_command(ROOT, ["--config", "c.json", "--test-hang", "2", "--after", "12",
                                               "--autostart", "--test-hang=3"])
        self.assertEqual(cmd[-3:], ["--config", "c.json", "--autostart"])
        self.assertTrue(cmd[0].lower().endswith(("pythonw.exe", "python.exe")))
        self.assertEqual(cmd[1], os.path.join(ROOT, "main.py"))

    def test_wait_for_missing_process_returns(self):
        t = time.time()
        watchdog.wait_for_exit(4_000_000, timeout=2)   # 없는 PID
        self.assertLess(time.time() - t, 1.0)


class AutostartCommandTest(unittest.TestCase):
    def test_autostart_flag(self):
        cmd = autostart.command()
        self.assertTrue(cmd.endswith(" --autostart"))
        self.assertIn("pythonw.exe", cmd)


if __name__ == "__main__":
    unittest.main()
