"""모니터를 덮는 투명 오버레이 창: 루프, 마우스 입력, 클릭 통과. 그리기는 render·effects가 맡는다.

방울이가 없는 곳에서는 WS_EX_TRANSPARENT를 켜서 클릭이 아래 창으로 넘어가게 하고,
커서가 방울이 위에 올라오면 끈다.
"""
import json
import math
import os
import time

import pywintypes
import win32con
import win32gui
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QWidget

import effects
from behavior import SLEEP, Senses
from glass import GlassEdges, clip_under, is_glass
from pet import Pet
from physics import World
from browser_url import UrlReader
from reactions import Reactions
from render import draw_pet, draw_zzz, make_icon  # noqa: F401  (make_icon은 main이 쓴다)

DT = 1.0 / 60.0


# ---------------------------------------------------------------- 오버레이
class Overlay(QWidget):
    """방울이 한 마리를 그리는 투명 오버레이."""

    def __init__(self, cfg, env, debug_log=None, spawn=None, force_reaction=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.cfg = cfg
        self.env = env
        self.paused = False
        self.platforms = []
        self._held = False
        self._press = None
        self._transparent = None
        self._hover = False
        self._hwnd = None
        self._acc = 0.0
        self._last = time.perf_counter()
        self._fast = None
        self.senses = Senses()
        self.reactions = Reactions(cfg["reactions"])
        self.force_reaction = force_reaction
        self.context = ("", "", "")   # 활성 창 (프로세스 이름, 제목, 브라우저면 주소)
        self.urls = UrlReader()
        self._cursor_prev = None
        self._idle_next = 0.0
        self.assistant = None         # 비서 (main이 붙인다)
        self.heartbeat = None         # 멈춤 지킴이에게 "잘 돌고 있다"고 알리는 함수 (main이 붙인다)
        self._wall = 0.0              # 지난 프레임의 시계 시각 (잠들었다 깨어난 것을 알아챈다)
        self._err_next = 0.0
        self._click_timer = QTimer(self)   # 한 번 클릭이면 비서 창을 연다 (더블클릭이면 취소)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(lambda: self.assistant and self.assistant.toggle_panel())

        self.window_platforms = []    # 창 윗변
        self.glass_platforms = []     # OneGlass 유리 윗변 (독 캡슐·패널)
        self.glass = GlassEdges()
        self.world = World(0, 0, 100, 100, live=self._live)
        self._screen = QGuiApplication.primaryScreen()
        self._apply_geometry()
        self._screen.availableGeometryChanged.connect(self._on_geometry)
        QGuiApplication.instance().primaryScreenChanged.connect(self._on_primary_screen)
        self.pet = self._new_pet(spawn)

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.env_timer = QTimer(self)
        self.env_timer.timeout.connect(self._refresh_windows)
        self.top_timer = QTimer(self)
        self.top_timer.timeout.connect(self._keep_on_top)
        self.context_timer = QTimer(self)
        self.context_timer.timeout.connect(self._poll_context)
        self.glass_timer = QTimer(self)
        self.glass_timer.timeout.connect(self._poll_glass)

        self._log = None
        self._log_next = 0.0
        if debug_log:
            os.makedirs(os.path.dirname(os.path.abspath(debug_log)), exist_ok=True)
            self._log = open(debug_log, "w", encoding="utf-8")

    def _new_pet(self, spawn):
        """커서 바로 위 화면 꼭대기에서 떨어지게 한다 (켜자마자 눈에 띄게). spawn=(x, y)면 그 자리에서."""
        if spawn:
            return Pet(float(spawn[0]), float(spawn[1]), self.cfg)
        return Pet(*self._drop_point(), self.cfg)

    def _drop_point(self):
        w = self.world
        r = self.cfg["pet"]["radius"]
        pos = QCursor.pos()
        x = min(max(float(pos.x()), w.left + 2 * r), w.right - 2 * r)
        return x, float(w.top + r + 10)

    def summon(self):
        """방울이를 커서 쪽으로 불러온다 (트레이 아이콘 클릭·메뉴). 숨겨져 있었으면 다시 보인다."""
        if not self.isVisible():
            self.show()
        self.paused = False
        pet = self.pet
        if self._held and not (QGuiApplication.mouseButtons() & Qt.LeftButton):
            self._held = False              # 잠금 화면·권한 창 때문에 마우스 뗌을 놓쳤다: 잡힌 채로 굳어 부를 수 없던 문제
            self._hover = None
            pet.release(time.perf_counter(), throw=False)
        if self._held:
            return
        x, y = self._drop_point()
        b = pet.body
        b.ground, b.wall = None, 0
        b.x, b.y, b.vx, b.vy = x, y, 0.0, 0.0
        pet.behavior.on_release()
        pet.say("hello", force=True)
        pet.dirty = True
        self._raise_top()
        self._set_rate(True)

    def _raise_top(self):
        self._keep_on_top()
        self.raise_()

    def _rescue(self):
        """화면 배치가 바뀌는 등으로 방울이가 화면 밖에 있으면 커서 쪽으로 데려온다."""
        b, w, r = self.pet.body, self.world, self.pet.radius
        if self._held:
            return
        if not (w.left - 2 * r <= b.x <= w.right + 2 * r and w.top - 4 * r <= b.y <= w.floor + 2 * r):
            self.summon()

    # ---- 화면 ----
    def _on_geometry(self, _rect=None):
        self._apply_geometry()
        if hasattr(self, "pet"):
            self._rescue()

    def _on_primary_screen(self, screen):
        """모니터를 꽂거나 빼서 주 모니터가 바뀌었다."""
        try:
            self._screen.availableGeometryChanged.disconnect(self._on_geometry)
        except (RuntimeError, TypeError):
            pass
        self._screen = screen
        screen.availableGeometryChanged.connect(self._on_geometry)
        self._on_geometry()

    def _apply_geometry(self):
        g = self._screen.availableGeometry()
        self.setGeometry(g)
        self.env.dpr = self._screen.devicePixelRatio()
        w = self.world
        w.left, w.top, w.right, w.floor = g.left(), g.top(), g.left() + g.width(), g.top() + g.height()

    def showEvent(self, e):
        super().showEvent(e)
        self._hwnd = int(self.winId())
        self.env.exclude.add(self._hwnd)
        ex = win32gui.GetWindowLong(self._hwnd, win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(self._hwnd, win32con.GWL_EXSTYLE,
                               ex | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOOLWINDOW)
        self._set_transparent(True)
        self._last = time.perf_counter()
        self._set_rate(True)
        if self.cfg["windows"]["enabled"]:
            self.env_timer.start(int(1000 / self.cfg["windows"]["refresh_hz"]))
            self._refresh_windows()
        if self.cfg["glass"]["enabled"]:
            self.glass_timer.start(max(50, int(self.cfg["glass"]["poll_ms"])))
            self._poll_glass()
        self.top_timer.start(3000)
        self.context_timer.start(1000)
        self._raise_top()
        self._poll_context()
        self.pet.say("hello", force=True)

    def _poll_context(self):
        """활성 창을 보고 반응을 고른다 (1초마다)."""
        if self.force_reaction is not None:
            self.senses.reaction = self.force_reaction or None
            return
        try:
            if hasattr(self.env, "foreground_window"):
                proc, title, hwnd = self.env.foreground_window()
                url = self.urls.get(hwnd, title) if self.reactions.wants_url(proc) else ""
                self.context = (proc, title, url)
            else:
                self.context = tuple(self.env.foreground()) + ("",)
        except Exception:
            return
        self.senses.reaction = self.reactions.match(*self.context)
        if self.assistant:               # 일하는 흐름을 보고 응원한다
            override = self.assistant.on_context(self.senses, self.context)
            if override:
                self.senses.reaction = override

    def wake_loop(self):
        """가만히 있어 느리게 돌던 루프를 바로 깨운다 (말풍선·알림이 곧바로 보이게)."""
        self._set_rate("calm" if self._fast in (False, "sleep") else self._fast)

    def _sense(self, now, frame):
        """커서 위치·속도, 입력 없는 시간, 시각."""
        s = self.senses
        pos = QCursor.pos()
        cur = (float(pos.x()), float(pos.y()))
        if self._cursor_prev is not None and frame > 0:
            vx = (cur[0] - self._cursor_prev[0]) / frame
            vy = (cur[1] - self._cursor_prev[1]) / frame
            k = min(1.0, frame / 0.08)
            s.cursor_v = (s.cursor_v[0] + (vx - s.cursor_v[0]) * k, s.cursor_v[1] + (vy - s.cursor_v[1]) * k)
            s.cursor_speed = math.hypot(*s.cursor_v)
        self._cursor_prev = cur
        s.cursor = cur
        if now >= self._idle_next:
            self._idle_next = now + 0.5
            s.idle_seconds = self.env.idle_seconds()
            s.hour = time.localtime().tm_hour

    def _keep_on_top(self):
        if self.isVisible():
            self._rescue()
        if self._hwnd and self.isVisible():
            try:
                win32gui.SetWindowPos(self._hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
            except pywintypes.error:      # 창이 막 사라지는 중이면 다음 번에
                pass

    def _set_transparent(self, on):
        if on == self._transparent or not self._hwnd:
            return
        try:
            ex = win32gui.GetWindowLong(self._hwnd, win32con.GWL_EXSTYLE)
            ex = ex | win32con.WS_EX_TRANSPARENT if on else ex & ~win32con.WS_EX_TRANSPARENT
            win32gui.SetWindowLong(self._hwnd, win32con.GWL_EXSTYLE, ex)
        except pywintypes.error:
            return
        self._transparent = on

    def set_paused(self, on):
        self.paused = on
        self._last = time.perf_counter()

    def set_size(self, radius):
        """방울이 크기를 바꾼다. 서 있던 자리(발밑 높이)는 그대로 두고 새로 내려앉는다."""
        old = self.pet
        if radius == old.radius:
            return
        self.cfg["pet"]["radius"] = radius
        b, w = old.body, self.world
        bottom = b.ground.y if b.ground is not None else b.bottom
        x = min(max(b.x, w.left + radius), w.right - radius)
        y = max(bottom - radius - 0.5, w.top + radius)
        pet = Pet(x, y, self.cfg)
        pet.soft.poke(0.0, -radius, strength=250.0)      # 바뀌면서 한 번 출렁
        if old.last_rect:
            self.update(old.last_rect)
        self._held = False
        self.pet = pet
        self._set_rate(True)

    # ---- 루프 ----
    def _set_rate(self, fast):
        """fast: True(날거나 잡힘·커서 올림, 60fps), 'calm'(땅 위에서 걷기·출렁임, 30fps),
        False(가만히, 20fps), 'sleep'(잠, 8fps)."""
        if fast == self._fast and self.timer.isActive():
            return
        self._fast = fast
        loop = self.cfg["loop"]
        fps = {True: loop["fps"], "calm": loop["calm_fps"], "sleep": loop["sleep_fps"]}.get(fast, loop["idle_fps"])
        self.timer.start(max(1, int(1000 / fps)))

    def _live(self, key):
        """탄 면의 지금 위치: 유리는 마지막으로 읽은 glass-edges.json에서, 창은 Win32에서."""
        if is_glass(key):
            return next((pl for pl in self.glass_platforms if pl.key == key), None)
        return self.env.live(key) if self.cfg["windows"]["enabled"] else None

    def _refresh_windows(self):
        try:
            self.window_platforms = self.env.platforms(self.cfg["windows"]["min_width"], self.world.top + 4)
        except Exception:
            return
        self._merge_platforms()

    def _merge_platforms(self):
        """창 윗변(유리에 가려진 곳은 잘라 냄)과 유리 윗변을 합친다."""
        wins = self.window_platforms
        if self.glass_platforms:
            wins = clip_under(wins, self.glass.rects(self.env.dpr))
        self.platforms = wins + self.glass_platforms
        self.world.platforms = self.platforms
        self.pet.check_support(self.platforms)

    def _poll_glass(self):
        """OneGlass가 내보내는 유리 테두리 파일을 본다 (바뀌었을 때만 다시 읽는다)."""
        g = self.cfg["glass"]
        if not g["enabled"]:
            changed = bool(self.glass_platforms)
            self.glass_platforms = []
        else:
            try:
                self.glass.poll()
                new = self.glass.platforms(self.env.dpr, g["max_slope"])
            except Exception:
                return
            changed = new != self.glass_platforms
            if changed:
                appeared = [pl for pl in new if pl.key not in {q.key for q in self.glass_platforms}]
                self.glass_platforms = new
                if appeared and g.get("hop_up", True):
                    self._hop_onto(appeared)
        if changed:
            self._merge_platforms()

    def _hop_onto(self, platforms):
        """바닥에 서 있는데 독이 몸 밑으로 올라왔다: 폴짝 뛰어 그 위에 올라탄다 (자고 있으면 그대로)."""
        pet = self.pet
        b = pet.body
        if (self._held or self.paused or b.ground is None or b.ground.key != "floor"
                or pet.behavior.state == SLEEP or pet.hold_still):
            return
        for pl in platforms:
            lo, hi = pl.span(b.r)
            if lo <= b.x <= hi and pl.y < b.bottom and b.y - b.r < pl.y + 2 * pl.rc + 1:
                g = self.cfg["physics"]["gravity"]
                b.ground = None
                b.vx = 0.0
                b.vy = -math.sqrt(2.0 * g * (b.bottom - pl.y + 0.6 * b.r))
                pet.behavior.on_release()
                pet.soft.kick(0.0, 90.0, pet.soft.pos[:, 1] < 0)
                pet.dirty = True
                self._set_rate(True)
                return

    def set_glass(self, on):
        """트레이 메뉴: 유리 위 걷기를 켜고 끈다."""
        self.cfg["glass"]["enabled"] = bool(on)
        if on:
            self.glass_timer.start(max(50, int(self.cfg["glass"]["poll_ms"])))
        else:
            self.glass_timer.stop()
        self._poll_glass()

    def _tick(self):
        if self.heartbeat:
            self.heartbeat()
        wall = time.time()
        if self._wall and wall - self._wall > 30:     # 컴퓨터가 잠들었다 깨어났다: 화면이 자리 잡으면 불러온다
            QTimer.singleShot(3000, self._after_resume)
        self._wall = wall
        try:
            self._frame()
        except Exception:
            self._recover()

    def _after_resume(self):
        if self.isVisible() and not self.paused and not self._held:
            self.summon()

    def _recover(self):
        """한 프레임에서 오류가 나면 기록하고 방울이를 새로 만든다 (같은 오류로 계속 멈춰 있지 않게)."""
        import sys
        now = time.perf_counter()
        if now >= self._err_next:                     # 같은 오류가 매 프레임 나도 기록은 1분에 한 번
            self._err_next = now + 60.0
            sys.excepthook(*sys.exc_info())
        self._held = False
        self._acc = 0.0
        self.pet = self._new_pet(None)
        self.pet.dirty = True
        self.update()

    def _frame(self):
        now = time.perf_counter()
        frame = min(now - self._last, 0.25)
        self._last = now
        pet = self.pet
        self._sense(now, frame)
        if not self.paused:
            self._acc += frame
            steps = 0
            while self._acc >= DT and steps < 8:
                pet.step(DT, self.world, self.senses)
                self._acc -= DT
                steps += 1
            if steps == 8:
                self._acc = 0.0
        if pet.dirty:
            x1, y1, x2, y2 = self._area(pet)
            rect = QRect(int(x1 - self.x()), int(y1 - self.y()), int(x2 - x1) + 2, int(y2 - y1) + 2)
            self.update(rect.united(pet.last_rect) if pet.last_rect else rect)
            pet.last_rect = rect
            pet.dirty = False
        hover = self._update_click_through()
        if self.paused or pet.is_quiet() and not hover:
            self._set_rate("sleep" if pet.behavior.state == SLEEP and not self.paused else False)
        elif hover or not pet.is_calm():
            self._set_rate(True)
        else:
            self._set_rate("calm")
        self._write_log(now)

    def _update_click_through(self):
        if self._held:
            self._set_transparent(False)
            return True
        pos = QCursor.pos()
        over = self.isVisible() and self.pet.contains(pos.x(), pos.y())
        self._set_transparent(not over)
        if over != self._hover:
            self._hover = over
            self.setCursor(Qt.OpenHandCursor if over else Qt.ArrowCursor)
        return over

    # ---- 마우스 ----
    def mousePressEvent(self, e):
        gp = e.globalPosition()
        if not self.pet.contains(gp.x(), gp.y()):
            self._set_transparent(True)
            return
        if e.button() == Qt.LeftButton:
            t = time.perf_counter()
            self._held = True
            self._press = (t, gp.x(), gp.y())
            self.pet.grab(gp.x(), gp.y(), t)
            self.setCursor(Qt.ClosedHandCursor)
            self._set_rate(True)
        elif e.button() == Qt.RightButton and hasattr(self, "context_menu"):
            self.context_menu.popup(QCursor.pos())

    def mouseDoubleClickEvent(self, e):
        gp = e.globalPosition()
        if e.button() == Qt.LeftButton and self.pet.contains(gp.x(), gp.y()):
            self._click_timer.stop()
            if self.assistant and self.assistant.panel.isVisible():
                self.assistant.panel.hide()
            self.pet.cheer()
            self._set_rate(True)

    def mouseMoveEvent(self, e):
        gp = e.globalPosition()
        if self._held:
            self.pet.drag(gp.x(), gp.y(), time.perf_counter())
        else:
            self._update_click_through()

    def mouseReleaseEvent(self, e):
        if not self._held or e.button() != Qt.LeftButton:
            return
        t = time.perf_counter()
        gp = e.globalPosition()
        pet, (t0, x0, y0) = self.pet, self._press
        self._held = False
        self._hover = None
        pet.drag(gp.x(), gp.y(), t)
        if t - t0 < 0.25 and math.hypot(gp.x() - x0, gp.y() - y0) < 6:
            pet.release(t, throw=False)
            pet.poke(gp.x(), gp.y())
            if self.assistant:
                self._click_timer.start(0)      # 바로 연다 (더블클릭이면 닫고 공중제비)
        else:
            pet.release(t)
        self._update_click_through()

    # ---- 그리기 ----
    def _area(self, pet):
        """다시 그려야 할 영역: 방울이·효과·말풍선."""
        x1, y1, x2, y2 = pet.bounds(margin=6)
        r = effects.bubble_rect(pet, self.devicePixelRatioF(), self.world)
        if r is not None:
            x1, y1 = min(x1, r.left() - 2), min(y1, r.top() - 2)
            x2, y2 = max(x2, r.right() + 2), max(y2, r.bottom() + 2)
        return x1, y1, x2, y2

    def paintEvent(self, e):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(e.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        ox, oy = self.x(), self.y()
        pet = self.pet
        x1, y1, x2, y2 = self._area(pet)
        if QRectF(e.rect()).intersects(QRectF(x1 - ox, y1 - oy, x2 - x1, y2 - y1)):
            self._draw_sprite(p, pet, ox, oy, pet.bounds(margin=6))
            if pet.fx:
                effects.draw_particles(p, pet.fx.parts, ox, oy)
            effects.draw_marks(p, pet, ox, oy)
            effects.draw_badge(p, pet, ox, oy)
            effects.draw_bubble(p, pet, self.devicePixelRatioF(), self.world, ox, oy)
        p.end()

    def _draw_sprite(self, p, pet, ox, oy, bounds):
        """방울이를 작은 그림판에 그린 뒤 오버레이에 찍는다.

        오버레이(겹친 업데이트 영역으로 잘리는 큰 화면)에 바로 그리는 것보다 싸다.
        모양이 그대로면(창에 실려 갈 때 등) 다시 그리지 않고 옮겨 찍기만 한다.
        """
        b = pet.body
        key = None
        if not pet.soft.awake:
            sup = None if pet.support_y is None else round(pet.support_y - b.y, 1)
            bh = pet.behavior
            key = (pet.soft.pos.tobytes(), pet.face, round(pet.look * 4), round(pet.look_y * 4), sup, pet.hat,
                   pet.prop, bh.beat, round(bh.kernel, 2), round(pet.angle, 1), pet.tint, int(pet.clock * 4)
                   if pet.prop in ("book", "notebook", "brush", "letter") or pet.hat else 0)
        if key is None or pet.sprite is None or pet.sprite[0] != key:
            x1, y1, x2, y2 = bounds
            dpr = self.devicePixelRatioF()
            w, h = math.ceil((x2 - x1) * dpr), math.ceil((y2 - y1) * dpr)
            img = pet.sprite[1] if pet.sprite else None
            if img is None or img.width() < w or img.height() < h:
                img = QImage(w + 32, h + 32, QImage.Format_ARGB32_Premultiplied)
                img.setDevicePixelRatio(dpr)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            draw_pet(q, pet, x1, y1, pet.support_y)
            q.end()
            pet.sprite = (key, img, x1 - b.x, y1 - b.y)
        _, img, dx, dy = pet.sprite
        x, y = b.x + dx - ox, b.y + dy - oy
        k = pet.breath
        if k == 1.0:
            p.drawImage(QPointF(x, y), img)
        else:                                  # 숨쉬기: 바닥을 기준으로 세로로 늘었다 줄었다
            dpr = img.devicePixelRatio()
            w, h = img.width() / dpr, img.height() / dpr
            ax, ay = b.x - ox, b.y + b.r - oy
            kx = 1.0 - 0.5 * (k - 1.0)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(ax + (x - ax) * kx, ay + (y - ay) * k, w * kx, h * k), img)
        if pet.behavior.sleep_phase == "sleep":
            draw_zzz(p, pet, ox, oy)

    # ---- 디버그 기록 ----
    def _write_log(self, now):
        if self._log is None or now < self._log_next:
            return
        self._log_next = now + 0.1
        pt = self.pet
        rec = {
            "t": round(now, 3),
            "transparent": self._transparent,
            "fast": self._fast,
            "context": list(self.context),
            "world": [self.world.left, self.world.top, self.world.right, self.world.floor],
            "platforms": [[pl.key if is_glass(pl.key) else int(pl.key), round(pl.y, 1), round(pl.x1, 1),
                           round(pl.x2, 1)] for pl in self.platforms],
            "pet": {
                "x": round(pt.body.x, 1), "y": round(pt.body.y, 1),
                "vx": round(pt.body.vx, 1), "vy": round(pt.body.vy, 1),
                "state": pt.behavior.state,
                "face": list(pt.face[:2]),
                "emote": pt.emote,
                "wall": pt.body.wall,
                "activity": pt.behavior.activity,
                "reaction": pt.behavior.reaction,
                "ground": None if pt.body.ground is None else (
                    pt.body.ground.key if isinstance(pt.body.ground.key, str) else int(pt.body.ground.key)),
                "size": [round(v, 1) for v in pt.soft.size()],
            },
        }
        self._log.write(json.dumps(rec) + "\n")
        self._log.flush()

    def closeEvent(self, e):
        if self._log:
            self._log.close()
            self._log = None
        super().closeEvent(e)
