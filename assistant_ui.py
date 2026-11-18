"""방울이 비서의 화면: 비서 창(누르면 뜨는 입력 창), 알림 카드, 그리고 둘을 움직이는 Assistant.

방울이를 누르면 비서 창이 옆에 뜬다. 적은 말은 assistant.route가 갈라서 일정·타이머면 맡고,
그 밖의 말에는 방울이가 짧게 대답한다. 알림(일정·타이머)은 방울이 옆의 카드로 뜨고,
확인하지 않은 일정은 방울이 머리 위 숫자로 남아 몇 분마다 다시 알린다.
창은 뒤가 흐리게 비치는 유리(윈도우 아크릴)로 그린다.
"""
import ctypes
import random
import time
from datetime import datetime

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from assistant import Coach, Store, route, start_file
from lines import pick
from timeparse import describe, until

RAD = 8           # 윈도우 11이 깎아 주는 모서리와 같은 반지름
FONT = "Malgun Gothic"
BLUE, GREEN, AMBER, RED = "#1F6FD0", "#12845A", "#B96A00", "#D43A40"

QSS = f"""
QWidget {{ font-family: '{FONT}'; }}
QLabel {{ color: #14233A; background: transparent; }}
QLabel#tag {{ font-size: 10.5px; font-weight: 700; }}
QLabel#more {{ font-size: 10.5px; color: rgba(20,35,58,0.5); }}
QLabel#title {{ font-size: 13px; font-weight: 700; }}
QLabel#body {{ font-size: 11.5px; color: rgba(20,35,58,0.9); }}
QLabel#when {{ font-size: 11.5px; font-weight: 700; color: {BLUE}; }}
QLabel#late {{ font-size: 11.5px; font-weight: 700; color: {RED}; }}
QLabel#row {{ font-size: 12px; }}
QLabel#off {{ font-size: 11px; color: rgba(20,35,58,0.55); }}
QPushButton {{ font-size: 11.5px; border-radius: 8px; padding: 4px 10px; border: 1px solid rgba(255,255,255,0.75);
               background: rgba(255,255,255,0.42); color: #1B3A63; }}
QPushButton:hover {{ background: rgba(255,255,255,0.8); }}
QPushButton:pressed {{ background: rgba(255,255,255,0.95); }}
QPushButton#primary {{ background: rgba(31,111,208,0.92); border-color: rgba(255,255,255,0.35); color: white; font-weight: 700; }}
QPushButton#primary:hover {{ background: rgba(24,96,186,1.0); }}
QPushButton#x {{ border: none; background: transparent; color: rgba(20,35,58,0.45); padding: 0 1px; font-size: 11px; }}
QPushButton#x:hover {{ color: rgba(20,35,58,0.9); }}
QPushButton#mini {{ font-size: 11px; padding: 1px 6px; border-radius: 7px; min-width: 14px; }}
QPushButton#chip {{ font-size: 11px; padding: 3px 7px; border-radius: 10px; }}
QLineEdit {{ border: 1px solid rgba(255,255,255,0.8); border-radius: 9px; padding: 6px 9px; font-size: 12.5px;
             background: rgba(255,255,255,0.5); color: #14233A; selection-background-color: rgba(31,111,208,0.35); }}
QLineEdit:focus {{ border-color: rgba(31,111,208,0.85); background: rgba(255,255,255,0.78); }}
"""


class _Accent(ctypes.Structure):
    _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]


class _WcaData(ctypes.Structure):
    _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]


def glass(hwnd):
    """창 뒤를 흐리게 비치게 하고(아크릴) 모서리를 둥글게 깎는다. 되면 True."""
    try:
        accent = _Accent(4, 0, 0x30FFFFFF, 0)                 # 아크릴 + 옅은 흰 빛 (AABBGGRR)
        data = _WcaData(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p), ctypes.sizeof(accent))
        ok = ctypes.windll.user32.SetWindowCompositionAttribute(ctypes.c_void_p(hwnd), ctypes.byref(data))
        corner = ctypes.c_int(2)                              # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 33, ctypes.byref(corner), 4)
        return bool(ok)
    except Exception:
        return False


class Sheet(QWidget):
    """뒤가 흐리게 비치는 유리 창."""

    def __init__(self, focus):
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        if not focus:
            flags |= Qt.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        if not focus:
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(12, 10, 12, 11)
        self.box.setSpacing(5)
        self._glass = None

    def prepare(self):
        """창을 미리 만들어 유리 효과를 걸어 둔다 (처음 뜰 때 멈칫하지 않게)."""
        if self._glass is None:
            self._glass = glass(int(self.winId()))

    def showEvent(self, e):
        super().showEvent(e)
        self.prepare()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        tint = QLinearGradient(0, 0, 0, r.height())           # 위가 조금 더 밝은 유리
        a = 0.40 if self._glass else 0.90                     # 흐림 효과를 못 쓰면 덜 투명하게
        tint.setColorAt(0.0, QColor(255, 255, 255, int(255 * min(1.0, a + 0.16))))
        tint.setColorAt(1.0, QColor(244, 249, 255, int(255 * a)))
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        p.drawRoundedRect(r, RAD, RAD)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 190), 1.0))        # 유리 가장자리 빛
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), RAD, RAD)
        p.end()

    def place(self, pet, world, force=False):
        """방울이 옆에 놓는다 (화면 가운데 쪽으로, 화면 밖으로 나가지 않게).

        방울이가 뛰거나 들려 있는 동안에는 옮기지 않는다(창이 같이 흔들리면 버벅여 보인다).
        """
        w, h = self.width(), self.height()
        b = pet.body
        if not force and (b.ground is None or pet.held):
            return
        foot = b.ground.y if b.ground is not None else min(world.floor, b.y + b.r + 60)
        gap = 1.25 * b.r + 8
        left_half = b.x < (world.left + world.right) / 2
        x = b.x + gap if left_half else b.x - gap - w
        y = foot - h                                    # 아랫변을 방울이 발밑에 맞춘다
        x = min(max(x, world.left + 4), world.right - w - 4)
        y = min(max(y, world.top + 4), world.floor - h - 4)
        if force or abs(x - self.x()) > 3 or abs(y - self.y()) > 3:
            self.move(int(x), int(y))


def _day(at, now=None):
    """날짜만: '오늘', '내일', '12/8 화'."""
    now = now or datetime.now()
    days = (at.date() - now.date()).days
    return {0: "오늘", 1: "내일", 2: "모레"}.get(days) or f"{at.month}/{at.day} {'월화수목금토일'[at.weekday()]}"


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _clear(it.layout())


def _one_line(text, limit):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _answer(text, limit=280):
    """Claude의 답을 카드에 그대로 읽을 수 있게 다듬는다: 마크다운 기호를 떼고 줄을 정리한다."""
    import re
    s = str(text or "")
    s = re.sub(r"```.*?```", " ", s, flags=re.S)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)          # [글](주소) → 글
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"^\s*\|?[-:| ]{3,}\|?\s*$", "", s, flags=re.M)   # 표 구분줄
    s = re.sub(r"^\s{0,3}#{1,6}\s*", "", s, flags=re.M)
    s = re.sub(r"^\s*[-*•]\s+", "· ", s, flags=re.M)
    s = re.sub(r"[*_`]{1,3}", "", s).replace("|", " ")
    rows = [" ".join(r.split()) for r in s.splitlines()]
    s = "\n".join(r for r in rows if r)
    if len(s) > limit:
        s = s[:limit - 1].rstrip() + "…"
    return s


# ---------------------------------------------------------------- 알림 카드
class Card(Sheet):
    WIDTH = 226

    def __init__(self):
        super().__init__(focus=False)
        self.setFixedWidth(self.WIDTH + 24)
        top = QHBoxLayout()
        top.setSpacing(5)
        self.tag = QLabel(objectName="tag")
        self.more = QLabel(objectName="more")
        self.close_btn = QPushButton("✕", objectName="x")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        top.addWidget(self.tag)
        top.addStretch(1)
        top.addWidget(self.more)
        top.addWidget(self.close_btn)
        self.title = QLabel(objectName="title")
        self.body = QLabel(objectName="body")
        for lab in (self.title, self.body):
            lab.setWordWrap(True)
            lab.setFixedWidth(self.WIDTH)
            lab.setTextFormat(Qt.PlainText)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(5)
        self.box.addLayout(top)
        self.box.addWidget(self.title)
        self.box.addWidget(self.body)
        self.box.addSpacing(2)
        self.box.addLayout(self.buttons)
        self.close_btn.clicked.connect(lambda: self.on_close and self.on_close())
        self.on_close = None

    def set(self, n, more, on_action, on_close):
        self.on_close = on_close
        self.tag.setText(n["tag"])
        self.tag.setStyleSheet(f"color: {n.get('color', BLUE)};")
        self.more.setText(f"+{more}" if more else "")
        self.title.setText(_one_line(n["title"], 70))
        body = _answer(n.get("body")) if n.get("long") else _one_line(n.get("body"), 110)
        self.body.setText(body)
        self.body.setVisible(bool(body))
        _clear(self.buttons)
        for i, (label, key) in enumerate(n.get("actions") or []):
            btn = QPushButton(label, objectName="primary" if i == 0 else "")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: on_action(k))
            self.buttons.addWidget(btn)
        self.buttons.addStretch(1)
        self.box.activate()
        self.adjustSize()


# ---------------------------------------------------------------- 비서 창
class Panel(Sheet):
    WIDTH = 236

    def __init__(self, owner):
        super().__init__(focus=True)
        self.owner = owner
        self.setFixedWidth(self.WIDTH + 24)
        self.input = QLineEdit()
        self.input.setPlaceholderText("일정 · 타이머  (예: 내일 3시 치과)")
        self.input.returnPressed.connect(self._submit)
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(5)
        self.box.addWidget(self.input)
        self.box.addLayout(self.list)
        self.box.addLayout(self.chips)
        for label, text, tip in (("집중 25분", "집중 25분", "25분 집중 타이머"), ("일정", "일정", "다가오는 일정 말해 주기"),
                                 ("문서", None, "기억하는 일정 문서 열기")):
            chip = QPushButton(label, objectName="chip")
            chip.setCursor(Qt.PointingHandCursor)
            chip.setToolTip(tip)
            chip.clicked.connect((lambda _=False, t=text: self.owner.submit(t)) if text else
                                 (lambda _=False: (self.owner.open_doc(), self.hide())))
            self.chips.addWidget(chip)
        self.chips.addStretch(1)
    def _submit(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.owner.submit(text)

    def _row(self, when, text, button=None, late=False, tip=None):
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(1, 1, 0, 1)
        lay.setSpacing(6)
        used = 0
        if when:
            w = QLabel(when, objectName="late" if late else "when")
            w.setFixedWidth(68)
            lay.addWidget(w)
            used += 74
        if button:
            used += 30
        lab = QLabel(objectName="row")
        lab.setTextFormat(Qt.PlainText)
        font = QFont(FONT)
        font.setPixelSize(12)
        lab.setText(QFontMetrics(font).elidedText(" ".join(str(text).split()), Qt.ElideRight, self.WIDTH - used - 4))
        lab.setToolTip(tip or str(text))
        lab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay.addWidget(lab, 1)
        if button:
            label, hint, cb = button
            btn = QPushButton(label, objectName="mini")
            btn.setToolTip(hint)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, f=cb: f())
            lay.addWidget(btn)
        self.list.addWidget(row)

    def refresh(self):
        o = self.owner
        now = time.time()
        dnow = datetime.now()
        _clear(self.list)
        for r in o.store.upcoming(now, limit=5):
            at = datetime.fromtimestamp(r["at"])
            days = (at.date() - dnow.date()).days
            text = r["text"]
            btn = ("✓", "완료", lambda r=r: (o.store.complete(r["id"]), o.card_done(r["id"]), self.refresh()))
            when = _day(at, dnow) if r.get("allday") or days > 1 else (at.strftime("%H:%M") if days == 0 else describe(at, dnow))
            self._row(when, text, btn, late=r["at"] <= now and not r.get("allday"), tip=f"{r['text']}\n{_day(at, dnow) if r.get('allday') else describe(at, dnow)}")
        if not o.store.upcoming(now, limit=1):
            self._row("", "일정 없음 · 예: 30분 뒤 빨래, 매일 22시 단어")
        self.box.activate()
        self.adjustSize()

    def event(self, e):
        if e.type() == QEvent.WindowDeactivate:
            self.hide()
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)


# ---------------------------------------------------------------- 비서
class Assistant(QObject):
    def __init__(self, overlay, cfg, tray=None, data_dir=None, rng=None):
        super().__init__(overlay)
        self.overlay = overlay
        self.cfg = cfg["assistant"]
        self.tray = tray
        self.rng = rng or random.Random()
        self.store = Store(data_dir)
        self.store.write_doc()                 # 일정 문서를 지금 상태로 맞춰 둔다
        self.coach = Coach(self.cfg, self.rng)
        self.card = Card()
        self.panel = Panel(self)
        self.notices = []              # 보여 줄 알림 (맨 앞이 지금 카드)
        self._card_until = 0.0
        self._ticks = 0
        self._started = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self.follow = QTimer(self)             # 창이 떠 있는 동안만 돈다
        self.follow.timeout.connect(self._follow)
        self.card.prepare()
        self.panel.prepare()

    @property
    def pet(self):
        return self.overlay.pet

    def close(self):
        self.timer.stop()
        self.follow.stop()
        self.card.close()
        self.panel.close()

    # ---- 말하기·주목
    def say(self, text, duration=4.5):
        self.pet.say_text(text, duration)
        self.overlay.wake_loop()

    def toast(self, title, body):
        if self.cfg["toast"] and self.tray is not None:
            try:
                self.tray.showMessage(title, _one_line(body, 200), QSystemTrayIcon.Information, 8000)
            except RuntimeError:
                pass

    # ---- 비서 창
    def toggle_panel(self):
        if self.panel.isVisible():
            self.panel.hide()
            return
        self.panel.refresh()
        self.panel.place(self.pet, self.overlay.world, force=True)
        self.panel.show()
        self._hold()
        self.panel.raise_()
        self.panel.activateWindow()
        try:
            import win32gui
            win32gui.SetForegroundWindow(int(self.panel.winId()))
        except Exception:
            pass
        self.panel.input.setFocus()

    def submit(self, text):
        """비서 창에 적은 말을 처리한다."""
        try:
            r = route(text)
        except Exception:                   # 터무니없는 숫자 등으로 해석이 실패해도 방울이가 멈추지 않게
            r = {"kind": "chat", "text": (text or "").strip(), "mood": "chat_unknown"}
        kind = r["kind"]
        if kind == "none":
            return
        if kind == "list":
            items = self.store.upcoming(limit=3)
            if not items:
                self.say("일정 없음")
            else:
                now = datetime.now()
                self.say("\n".join(f"{describe(datetime.fromtimestamp(i['at']), now)}  {_one_line(i['text'], 20)}" for i in items), 7.0)
            return
        if kind in ("timer_off", "timer_left"):
            timers = sorted((x for x in self.store.reminders if x.get("source") == "timer" and not x.get("done")), key=lambda x: x["at"])
            if not timers:
                self.say("돌고 있는 타이머 없음")
            elif kind == "timer_left":
                self.say("타이머 " + until(datetime.fromtimestamp(timers[0]["at"])) + " 남음", 4.0)
            else:
                for x in timers:
                    self.store.remove(x["id"])
                self.say("타이머 껐어")
            return
        self.panel.hide()
        if kind == "timer":
            m = r["minutes"]
            self.store.add(f"집중 {m}분 끝! 잠깐 쉬자", time.time() + m * 60, source="timer")
            self.say(f"집중 {m}분 시작!")
        elif kind == "remind":
            self.store.add(r["text"], r["at"], r["repeat"], allday=r.get("allday", False))
            rep = {"daily": "매일 ", "weekdays": "평일마다 ", "weekly": "매주 "}.get(r["repeat"], "")
            when = _day(r["at"]) if r.get("allday") else describe(r["at"])
            self.say(f"{rep}{when}  {_one_line(r['text'], 22)}", 5.0)
            self.pet.set_emote("joy", 1.2)
        elif kind == "hard":
            self.say("언제인지 정확히 말해 줘!\n예: 12월 7일 저녁 8시에 알려줘", 5.0)
        elif kind == "chat":
            self.say(pick(self.rng, r.get("mood", "chat_unknown")) or "헤헤", 5.0)
            if r.get("mood") in ("chat_love", "chat_thanks", "chat_hi"):
                self.pet.set_emote("joy", 1.2)

    def open_doc(self):
        """기억하고 있는 일정 문서를 연다 (트레이·오른쪽 클릭 메뉴). 여는 프로그램이 늦게 떠도 방울이가 멈추지 않게
        다른 스레드에서 연다."""
        import os
        self.store.write_doc()
        if os.path.exists(self.store.doc_path):
            start_file(self.store.doc_path)
        else:
            self.say("문서를 못 열었어")

    # ---- 알림 카드
    def push(self, n, front=False):
        n.setdefault("id", f"n{time.time():.3f}{self.rng.random():.3f}")
        if n.get("rid") and any(x.get("rid") == n["rid"] for x in self.notices):
            return
        if front and self.notices:                 # 급한 것(일정 시각)은 지금 카드보다 먼저 보인다
            self.notices.insert(0, n)
            self._show_card()
            return
        self.notices.append(n)
        if not self.card.isVisible():
            self._show_card()
        else:
            self._refresh_more()

    def _refresh_more(self):
        more = len(self.notices) - 1
        self.card.more.setText(f"외 {more}개" if more > 0 else "")

    def _show_card(self):
        if not self.notices:
            self.card.hide()
            return
        n = self.notices[0]
        self.card.set(n, len(self.notices) - 1, lambda key, n=n: self._act(n, key), lambda n=n: self._act(n, "close"))
        self.card.place(self.pet, self.overlay.world, force=True)
        self.card.show()
        self.card.raise_()
        self._hold()
        self._card_until = time.time() + n["ttl"] if n.get("ttl") else 0.0

    def _next_card(self):
        if self.notices:
            self.notices.pop(0)
        self._show_card()

    def card_done(self, rid):
        """비서 창에서 끝낸 일정의 카드는 치운다."""
        showing = bool(self.notices) and self.notices[0].get("rid") == rid and self.card.isVisible()
        self.notices = [n for i, n in enumerate(self.notices) if n.get("rid") != rid or (i == 0 and showing)]
        if showing:
            self._next_card()

    def _act(self, n, key):
        rid = n.get("rid")
        if key == "done" and rid:
            self.store.complete(rid)
            self.pet.set_emote("joy", 1.0)
        elif key == "s10" and rid:
            self.store.snooze(rid, 10)
        elif key == "s60" and rid:
            self.store.snooze(rid, 60)
        elif key == "close" and rid and n.get("kind") == "reminder":
            self.store.snooze(rid, self.cfg["nag_minutes"])       # 닫기만 하면 조금 뒤에 다시 알린다
        self._next_card()

    def _hold(self):
        """창이 떠 있는 동안 방울이를 제자리에 두고, 창이 방울이 옆을 지키게 한다."""
        self.pet.hold_still = True
        if not self.follow.isActive():
            self.follow.start(120)

    def _follow(self):
        pet = self.pet
        vis = self.card.isVisible() or self.panel.isVisible()
        pet.hold_still = vis
        if not vis:
            self.follow.stop()
            return
        if self.card.isVisible():
            self.card.place(pet, self.overlay.world)
        if self.panel.isVisible():
            self.panel.place(pet, self.overlay.world)

    # ---- 1초마다
    def _tick(self):
        self._ticks += 1
        now = time.time()
        for r, stage in self.store.due(self.cfg, now):
            self._remind(r, stage, now)
        if self.card.isVisible() and self._card_until and now > self._card_until:
            n = self.notices[0] if self.notices else None
            if n and n.get("kind") == "reminder":
                self.store.snooze(n["rid"], self.cfg["nag_minutes"])
            self._next_card()
        badge = len(self.store.pending(now))
        if badge != self.pet.badge:
            self.pet.badge = badge
            self.pet.dirty = True
            self.overlay.wake_loop()
        if self.cfg["brief"] and now - self._started > 15:
            self._brief(now)
        if self._ticks % 900 == 0:
            self.store.prune(now)

    def _remind(self, r, stage, now):
        at = datetime.fromtimestamp(r["at"])
        if stage == "pre":
            self.say(f"{until(at)} 뒤  {_one_line(r['text'], 22)}", 5.0)
            self.pet.attention()
            return
        if stage in ("eve", "day"):                  # 날짜만 있는 일정: 전날 저녁·그날 아침
            self.push({"kind": "info", "tag": "내일" if stage == "eve" else "오늘", "color": BLUE, "title": r["text"],
                       "body": "", "actions": [("확인", "ok")], "ttl": 90})
            self.toast(("내일: " if stage == "eve" else "오늘: ") + r["text"], "")
            self.pet.attention(strong=True)
            return
        late = now - r["at"] > 3600 and stage == "due"
        n = {"kind": "reminder", "rid": r["id"], "tag": "놓친 일정" if late else "일정", "color": RED if late else BLUE,
             "title": r["text"], "body": describe(at) if late else "",
             "actions": [("완료", "done"), ("10분", "s10"), ("1시간", "s60")], "ttl": 60}
        self.push(n, front=True)
        self.pet.attention(strong=True)
        if stage == "due":
            self.toast("방울이: " + r["text"], describe(at))
            self.say(_one_line(r["text"], 26), 6.0)
        else:
            self.say(_one_line(r["text"], 26), 5.0)

    def _brief(self, now):
        today = datetime.fromtimestamp(now)
        key = today.strftime("%Y-%m-%d")
        if self.store.data["last_brief"] == key or today.hour < 5 or self.overlay.senses.idle_seconds > 60:
            return
        self.store.data["last_brief"] = key
        self.store.save()
        end = today.replace(hour=23, minute=59, second=59).timestamp()
        todays = [r for r in self.store.upcoming(now, limit=30) if r["at"] <= end]
        if not todays:
            return
        def _hm(r):                         # 오늘 것은 시각만, 밀린 것은 날짜까지 ("11/10(화) 09:00"의 앞 세 글자를 자르던 문제)
            d = datetime.fromtimestamp(r["at"])
            return f"{d:%H:%M}" if d.date() == today.date() else describe(d, today)
        lines = [("" if r.get("allday") else _hm(r) + " ") + _one_line(r['text'], 30) for r in todays[:3]]
        self.push({"kind": "info", "tag": "오늘", "color": BLUE, "title": f"오늘 {len(todays)}개",
                   "body": " · ".join(lines), "actions": [("확인", "ok")], "ttl": 25})

    # ---- 오버레이가 1초마다 부른다: 일하는 흐름을 보고 응원한다
    def on_context(self, senses, context=("", "")):
        now = time.time()
        said = self.coach.tick(now, senses.reaction, senses.idle_seconds, senses.hour)
        if said and not self.card.isVisible() and not self.panel.isVisible():
            key, kw = said
            text = (pick(self.rng, key) or "").format(**kw)
            if key in ("cheer_25", "cheer_50", "cheer_long"):
                nxt = next((r for r in self.store.upcoming(now, limit=20) if 0 < r["at"] - now < 36 * 3600), None)
                if nxt and self.rng.random() < 0.7:
                    text += f"\n{_one_line(nxt['text'], 18)} {until(datetime.fromtimestamp(nxt['at']))} 남았어"
            if text:
                self.say(text, 5.5)
                self.pet.set_emote("joy", 1.0)
        return None
