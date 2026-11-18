"""브라우저 주소창의 주소를 읽는다 (Windows UI 자동화).

ChatGPT·Gemini처럼 대화 화면에서 창 제목에 사이트 이름이 안 나오는 곳도 알아보려고 쓴다.
주소는 화면 루프와 따로 도는 스레드에서 읽는다(브라우저가 늦게 대답해도 방울이가 멈추지 않게).
get()은 기다리지 않는다: 이미 읽어 둔 주소를 돌려주고, 처음 보는 창이면 읽어 오라고 맡겨 둔 뒤 ""를 돌려준다.
브라우저가 처음 물음에는 빈 값을 주기도 해서(페이지를 불러오는 중 등), 빈 값은 몇 초 뒤 다시 묻는다.
"""
import queue
import threading
import time

RETRY = 3.0        # 빈 주소를 받으면 이 시간(초) 뒤 다시 묻는다
TRIES = 4


class UrlReader:
    def __init__(self, limit=64):
        self._cache = {}             # (hwnd, 제목) → [주소, 읽은 시각, 물은 횟수]
        self._limit = limit
        self._jobs = queue.Queue()
        self._asked = set()
        self._lock = threading.Lock()
        self._thread = None
        self.ok = True               # UI 자동화를 못 쓰는 컴퓨터면 False가 되고 더는 묻지 않는다

    def get(self, hwnd, title):
        if not self.ok or not hwnd:
            return ""
        key = (hwnd, title)
        with self._lock:
            hit = self._cache.get(key)
            if hit and (hit[0] or hit[2] >= TRIES or time.monotonic() - hit[1] < RETRY):
                return hit[0]
            if key in self._asked:
                return hit[0] if hit else ""
            self._asked.add(key)
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="browser-url", daemon=True)
            self._thread.start()
        self._jobs.put(key)
        return hit[0] if hit else ""

    def _run(self):
        try:
            import comtypes            # 불러오는 순간 이 스레드의 COM을 준비한다 (따로 CoInitializeEx하면 모드 충돌)
            import comtypes.client
            try:
                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            except OSError:
                pass
            try:
                from comtypes.gen import UIAutomationClient as U
            except ImportError:
                comtypes.client.GetModule("UIAutomationCore.dll")
                from comtypes.gen import UIAutomationClient as U
            uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
            edit = uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_EditControlTypeId)
        except Exception:
            self.ok = False
            return
        while True:
            key = self._jobs.get()
            while not self._jobs.empty():          # 밀려 있으면 가장 최근 창만 본다
                with self._lock:
                    self._asked.discard(key)
                key = self._jobs.get()
            url = ""
            try:
                el = uia.ElementFromHandle(key[0])
                box = el.FindFirst(U.TreeScope_Descendants, edit)   # 주소창이 웹 페이지보다 앞에 있다
                if box:
                    url = str(box.GetCurrentPropertyValue(U.UIA_ValueValuePropertyId) or "")
            except Exception:
                url = ""
            with self._lock:
                self._asked.discard(key)
                old = self._cache.pop(key, None)
                if len(self._cache) >= self._limit:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = [url.strip().lower(), time.monotonic(), (old[2] if old else 0) + 1]
