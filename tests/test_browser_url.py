"""브라우저 주소 읽기: 스레드에서 UI 자동화가 준비되는지 (COM 모드 충돌로 조용히 꺼지던 문제)."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import win32gui  # noqa: E402

from browser_url import UrlReader  # noqa: E402


class UrlReaderTest(unittest.TestCase):
    def test_worker_starts_and_answers(self):
        r = UrlReader()
        desk = win32gui.GetDesktopWindow()          # 처음 묻는 창: 기다리지 않고 빈 값부터
        self.assertEqual(r.get(desk, "x"), "")
        end = time.time() + 10
        while time.time() < end and (desk, "x") not in r._cache and r.ok:
            time.sleep(0.05)
        self.assertTrue(r.ok, "UI 자동화를 준비하지 못했다")
        self.assertIn((desk, "x"), r._cache, "주소를 읽어 오지 않았다")
        self.assertIsInstance(r.get(desk, "x"), str)

    def test_no_window_no_work(self):
        r = UrlReader()
        self.assertEqual(r.get(0, "x"), "")
        self.assertIsNone(r._thread)


if __name__ == "__main__":
    unittest.main()
