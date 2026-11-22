"""OneGlass 유리 테두리: 독 캡슐·열린 패널을 창 윗변처럼 올라설 수 있는 면으로 만든다.

OneGlass(바탕화면 셸)는 지금 보이는 유리의 사각형과 모서리 반경을
%LOCALAPPDATA%\\OneGlass\\glass-edges.json에 바뀔 때만 써 둔다 (물리 픽셀, 임시 파일에 쓰고 바꿔치기):

    {"version":1, "scale":1.75, "surfaces":[{"id":"dock.apps","kind":"dock","x":1024,"y":1699,"w":542,"h":91,"r":46}, ...]}

독이 숨으면 surfaces가 비고, 파일이 없으면 OneGlass가 없는 것이다 (그럼 아무 일도 하지 않는다).
파일을 읽다 깨진 내용이 나오면 마지막으로 제대로 읽은 것을 그대로 쓴다.
OneGlass가 꺼지면 파일이 남아 있어도 유리는 없는 것으로 본다 (몇 초마다 프로세스를 확인).
"""
import json
import math
import os
import time

from physics import Platform

PREFIX = "glass:"


def default_path():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "OneGlass", "glass-edges.json")


def is_glass(key):
    return isinstance(key, str) and key.startswith(PREFIX)


class _OneGlassProcess:
    """OneGlass.exe가 살아 있는지. 찾은 PID를 기억해 두고 그 PID만 확인한다 (싸게)."""

    def __init__(self):
        self.pid = None

    @staticmethod
    def _alive(pid):
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)           # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = ctypes.c_ulong(0)
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)

    @staticmethod
    def _find():
        import win32api
        import win32process
        for pid in win32process.EnumProcesses():
            try:
                h = win32api.OpenProcess(0x1000, False, pid)
            except Exception:
                continue
            try:
                name = win32process.GetModuleFileNameEx(h, 0).rsplit("\\", 1)[-1].lower()
            except Exception:
                continue
            finally:
                win32api.CloseHandle(h)
            if name == "oneglass.exe":
                return pid
        return None

    def __call__(self):
        try:
            if self.pid is not None and self._alive(self.pid):
                return True
            self.pid = self._find()
            return self.pid is not None
        except Exception:
            return True                                  # 확인할 수 없으면 파일을 믿는다


class GlassEdges:
    """glass-edges.json을 지켜보고 지금 보이는 유리 면(논리 픽셀 Platform)을 돌려준다."""

    def __init__(self, path=None, alive=None, alive_every=3.0):
        self.path = path or default_path()
        self.alive = alive if alive is not None else _OneGlassProcess()
        self.alive_every = alive_every
        self._stamp = None          # (mtime_ns, size): 바뀌었을 때만 다시 읽는다
        self._good = []             # 마지막으로 제대로 읽은 surfaces (물리 픽셀)
        self._running = True
        self._alive_next = 0.0
        self.surfaces = []          # 지금 쓰는 surfaces (OneGlass가 꺼졌으면 [])

    def poll(self, now=None):
        """파일·프로세스를 확인한다. 보이는 유리가 바뀌었으면 True."""
        now = time.monotonic() if now is None else now
        before = self.surfaces
        try:
            st = os.stat(self.path)
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if stamp is None:
            self._stamp, self._good = None, []           # 파일이 없다: OneGlass가 없다 (예전 그대로)
        elif stamp != self._stamp:
            got = self._read()
            if got is not None:
                self._stamp, self._good = stamp, got     # 깨진 내용이면 stamp를 그대로 둬서 다음에 다시 읽는다
                self._alive_next = 0.0                   # 새로 썼으면 살아 있는지 바로 다시 본다
        if self._good and now >= self._alive_next:
            self._alive_next = now + self.alive_every
            self._running = bool(self.alive())
        self.surfaces = self._good if self._running else []
        return self.surfaces != before

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            out = []
            for s in data.get("surfaces") or []:
                v = {k: float(s[k]) for k in ("x", "y", "w", "h")}
                v["r"] = float(s.get("r") or 0.0)
                v["id"] = str(s.get("id") or f"{len(out)}")
                v["kind"] = str(s.get("kind") or "")
                if v["w"] > 1 and v["h"] > 1:
                    out.append(v)
            return out
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return None

    def platforms(self, dpr, max_slope_deg=60.0):
        """보이는 유리 면들의 윗변 (논리 픽셀). 양 끝은 모서리 반경만큼 둥글다."""
        s = dpr or 1.0
        slope = math.radians(max(0.0, min(85.0, max_slope_deg)))
        out = []
        for v in self.surfaces:
            x1, y, w, h = v["x"] / s, v["y"] / s, v["w"] / s, v["h"] / s
            rc = max(0.0, min(v["r"] / s, w / 2, h / 2))
            out.append(Platform(PREFIX + v["id"], y, x1, x1 + w, rc=rc, slope=slope))
        return out

    def rects(self, dpr):
        """유리 사각형 (key, l, t, r, b) 논리 픽셀: 그 뒤에 가려진 창 윗변을 잘라 내는 데 쓴다."""
        s = dpr or 1.0
        return [(PREFIX + v["id"], v["x"] / s, v["y"] / s, (v["x"] + v["w"]) / s, (v["y"] + v["h"]) / s)
                for v in self.surfaces]


def clip_under(platforms, rects, min_len=24.0):
    """유리(항상 맨 위)에 가려진 창 윗변 부분을 잘라 낸다."""
    if not rects:
        return platforms
    out = []
    for pl in platforms:
        segs = [(pl.x1, pl.x2)]
        for (_, l, t, r, b) in rects:
            if not (t < pl.y + 1 < b):
                continue
            nxt = []
            for a, z in segs:
                if r <= a or l >= z:
                    nxt.append((a, z))
                    continue
                if l > a:
                    nxt.append((a, l))
                if r < z:
                    nxt.append((r, z))
            segs = nxt
        if len(segs) == 1 and segs[0] == (pl.x1, pl.x2):
            out.append(pl)
        else:
            out.extend(Platform(pl.key, pl.y, a, z) for a, z in segs if z - a >= min_len)
    return out
