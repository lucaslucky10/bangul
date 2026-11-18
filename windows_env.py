"""pywin32로 바탕화면 환경을 읽는다: 보이는 최상위 창, 탄 창의 지금 위치, 활성 창.

Win32는 물리 픽셀을 돌려주므로 Qt 논리 픽셀로 바꿔서 넘긴다 (주 모니터 기준).
"""
import ctypes
from ctypes import wintypes

import win32con
import win32gui
import win32process

from physics import Platform

_dwmapi = ctypes.WinDLL("dwmapi")
_user32 = ctypes.WinDLL("user32")
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

# 바탕화면·작업표시줄처럼 올라설 창이 아닌 것
_SKIP_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow",
    "TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow",
}


def _frame_rect(hwnd):
    """그림자·투명 테두리를 뺀 실제로 보이는 창 사각형."""
    r = wintypes.RECT()
    if _dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS,
                                     ctypes.byref(r), ctypes.sizeof(r)) == 0:
        return r.left, r.top, r.right, r.bottom
    return win32gui.GetWindowRect(hwnd)


def _cloaked(hwnd):
    v = ctypes.c_int(0)
    _dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    return v.value != 0


def top_edge_platforms(rects, min_width, top_limit):
    """z순서(위에서부터)의 (hwnd, l, t, r, b) 목록에서 위쪽 창에 가려지지 않은 윗변 구간을 만든다."""
    out = []
    for i, (hwnd, l, t, r, b) in enumerate(rects):
        if r - l < min_width or t <= top_limit:
            continue
        segs = [(l, r)]
        for (_, hl, ht, hr, hb) in rects[:i]:
            if not (ht < t + 1 and hb > t + 1):
                continue
            nxt = []
            for a, z in segs:
                if hr <= a or hl >= z:
                    nxt.append((a, z))
                    continue
                if hl > a:
                    nxt.append((a, hl))
                if hr < z:
                    nxt.append((hr, z))
            segs = nxt
            if not segs:
                break
        out.extend(Platform(hwnd, t, a, z) for a, z in segs if z - a >= 24)
    return out


class WindowEnv:
    def __init__(self):
        self.exclude = set()   # 자기 오버레이 등
        self.dpr = 1.0         # 물리 픽셀 / 논리 픽셀

    def _usable(self, hwnd):
        if hwnd in self.exclude or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            return False
        ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if ex & win32con.WS_EX_TRANSPARENT:
            return False
        if ex & win32con.WS_EX_TOOLWINDOW and not ex & win32con.WS_EX_APPWINDOW:
            return False
        if _user32.GetWindowTextLengthW(wintypes.HWND(hwnd)) == 0:
            return False
        if win32gui.GetClassName(hwnd) in _SKIP_CLASSES:
            return False
        return not _cloaked(hwnd)

    def _logical(self, rect):
        s = self.dpr
        l, t, r, b = rect
        return l / s, t / s, r / s, b / s

    def visible_windows(self):
        """보이는 최상위 창들을 z순서(맨 위부터)로: [(hwnd, l, t, r, b), ...] 논리 픽셀."""
        hwnds = []
        win32gui.EnumWindows(lambda h, acc: acc.append(h) or True, hwnds)
        out = []
        for h in hwnds:
            try:
                if self._usable(h):
                    l, t, r, b = self._logical(_frame_rect(h))
                    if r - l > 1 and b - t > 1:
                        out.append((h, l, t, r, b))
            except Exception:   # 그 사이 닫힌 창
                continue
        return out

    def platforms(self, min_width, top_limit):
        return top_edge_platforms(self.visible_windows(), min_width, top_limit)

    def live(self, hwnd):
        """탄 창의 지금 윗변. 닫히거나 최소화·숨김이면 None."""
        try:
            if not win32gui.IsWindow(hwnd) or not self._usable(hwnd):
                return None
            l, t, r, b = self._logical(_frame_rect(hwnd))
        except Exception:
            return None
        return Platform(hwnd, t, l, r)

    @staticmethod
    def idle_seconds():
        """사용자가 마지막으로 키보드·마우스를 쓴 뒤 지난 시간 (s)."""
        import win32api
        return max(0.0, (win32api.GetTickCount() - win32api.GetLastInputInfo()) / 1000.0)

    @staticmethod
    def foreground():
        """(프로세스 이름, 창 제목). 4단계 맥락 반응에서 쓴다."""
        return WindowEnv.foreground_window()[:2]

    @staticmethod
    def foreground_window():
        """(프로세스 이름, 창 제목, hwnd)."""
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return "", "", 0
        title = win32gui.GetWindowText(hwnd)
        try:
            import win32api
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            h = win32api.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
            try:
                name = win32process.GetModuleFileNameEx(h, 0)
            finally:
                win32api.CloseHandle(h)
            return name.rsplit("\\", 1)[-1], title, hwnd
        except Exception:
            return "", title, hwnd
