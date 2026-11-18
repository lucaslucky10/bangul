"""방울이 비서의 머리: 일정 저장과 알림 판단, 말 알아듣기, 응원.

화면(Qt)은 assistant_ui.py에 있고, 여기는 화면 없이 테스트할 수 있다. AI도 인터넷도 쓰지 않는다.
- Store     data/assistant.json 에 일정을 둔다
- route     적은 말이 일정인지, 타이머인지, 그냥 하는 말인지 가른다
- Coach     일하는 시간을 보고 응원할 때를 고른다
"""
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime

from timeparse import next_time, parse

DEFAULTS = {
    "enabled": True,
    "cheer": True,                 # 일할 때 응원
    "cheer_gap": 12,               # 응원 사이 최소 간격 (분)
    "milestones": [25, 50, 80, 120, 180],   # 이만큼 이어서 일하면 한마디 (분)
    "nag_minutes": 5,              # 확인하지 않은 일정을 다시 알리는 간격 (분)
    "pre_minutes": 10,             # 일정 몇 분 전에 미리 한마디
    "brief": True,                 # 하루 첫 사용 때 오늘 일정 알려 주기
    "toast": True,                 # 윈도우 알림도 같이
}
WORK = {"focus", "typing", "sheet", "reading", "terminal", "drawing", "study", "ai", "meeting", "mail"}


# ---------------------------------------------------------------- 일정
class Store:
    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, "assistant.json")
        self.doc_path = os.path.join(folder, "일정 기억.md")
        self.data = {"reminders": [], "notified": {}, "last_brief": "", "history": []}
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = f.read()
        except OSError:
            return
        try:
            d = json.loads(raw)
        except ValueError:
            d = None
        if not isinstance(d, dict):
            if raw.strip():                 # 깨진 파일: 다음 저장이 빈 일정으로 덮어쓰기 전에 옆에 남겨 둔다
                try:
                    with open(self.path + time.strftime(".corrupt-%Y%m%d-%H%M%S"), "w", encoding="utf-8") as f:
                        f.write(raw)
                except OSError:
                    pass
            return
        self.data.update(d)
        if not isinstance(self.data.get("reminders"), list):
            self.data["reminders"] = []
        good = []
        for r in self.data["reminders"]:    # 손으로 고쳤거나 옛 판이 쓴 기록에 빠진 칸이 있어도 알림이 멈추지 않게
            if not isinstance(r, dict) or not isinstance(r.get("at"), (int, float)):
                continue
            r.setdefault("id", uuid.uuid4().hex[:8])
            r.setdefault("text", "알림")
            r.setdefault("repeat", "none")
            r.setdefault("source", "user")
            r.setdefault("done", False)
            r.setdefault("fired", [])
            r.setdefault("snooze", 0)
            r.setdefault("nagged", 0)
            r.setdefault("allday", False)
            r.setdefault("created", int(r["at"]))
            good.append(r)
        self.data["reminders"] = good

    def save(self):
        try:
            os.makedirs(self.folder, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())        # 전원이 나가도 반쯤 쓰인 파일로 바뀌지 않게
            os.replace(tmp, self.path)
        except OSError:
            pass
        self.write_doc()

    def write_doc(self, now=None):
        """기억하고 있는 일정을 사람이 읽는 문서(일정 기억.md)로 적어 둔다. 일정이 바뀔 때마다 새로 쓴다."""
        now = datetime.fromtimestamp(now) if now else datetime.now()
        days = "월화수목금토일"
        rep_word = {"daily": "매일", "weekdays": "평일마다", "weekly": "매주"}
        src_word = {"user": "방울이", "timer": "타이머"}

        def row(r, extra=""):
            at = datetime.fromtimestamp(r["at"])
            date = f"{at.year}-{at.month:02d}-{at.day:02d} ({days[at.weekday()]})"
            clock = "종일" if r.get("allday") else f"{at.hour:02d}:{at.minute:02d}"
            note = " · ".join(x for x in (rep_word.get(r.get("repeat")), extra) if x)
            text = str(r["text"]).replace("|", "/").replace("\n", " ")
            return f"| {date} | {clock} | {text} | {note} | {src_word.get(r.get('source'), '')} |"

        head = "| 날짜 | 시각 | 내용 | 비고 | 알려 준 곳 |\n|---|---|---|---|---|"
        live = sorted((r for r in self.reminders if not r["done"] and r["source"] != "timer"), key=lambda r: r["at"])
        mine = live
        past = sorted((r for r in self.reminders if r["done"] and r["source"] != "timer"),
                      key=lambda r: r["at"], reverse=True)[:80]
        out = ["# 방울이가 기억하는 일정", "",
               f"마지막 갱신 {now:%Y-%m-%d %H:%M}. 방울이에게 날짜를 말하면 여기에 적힌다. "
               "이 문서는 방울이가 자동으로 다시 쓰므로, 고치거나 지울 때는 방울이에게 말하거나 방울이 창에서 완료(✓)를 누른다.", "",
               "## 다가오는 일정", ""]
        out += [head] + [row(r, "확인 안 함" if "due" in r["fired"] else "") for r in mine] if mine else ["없음"]
        out += ["", "## 지난 일정", ""]
        out += [head] + [row(r) for r in past] if past else ["없음"]
        try:
            tmp = self.doc_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
            os.replace(tmp, self.doc_path)
        except OSError:
            pass

    @property
    def reminders(self):
        return self.data["reminders"]

    def get(self, rid):
        return next((r for r in self.reminders if r["id"] == rid), None)

    def add(self, text, at, repeat="none", source="user", key=None, url=None, rid=None, now=None, allday=False):
        at = int(at.timestamp() if isinstance(at, datetime) else at)
        r = {"id": rid or uuid.uuid4().hex[:8], "text": (text or "").strip()[:200] or "알림", "at": at,
             "repeat": repeat if repeat in ("daily", "weekdays", "weekly") else "none", "source": source,
             "key": key, "url": url, "done": False, "fired": [], "snooze": 0, "nagged": 0, "allday": bool(allday),
             "created": int(now or time.time())}
        self.reminders.append(r)
        self.save()
        return r

    def remove(self, rid):
        n = len(self.reminders)
        self.data["reminders"] = [r for r in self.reminders if r["id"] != rid]
        if len(self.reminders) != n:
            self.save()
            return True
        return False

    def complete(self, rid, now=None):
        """확인했다. 반복 일정은 다음 번으로 넘기고, 아니면 끝낸다."""
        r = self.get(rid)
        if not r:
            return
        now = now or time.time()
        if r["repeat"] != "none":
            nxt = next_time(datetime.fromtimestamp(r["at"]), r["repeat"], datetime.fromtimestamp(now))
            r.update(at=int(nxt.timestamp()), fired=[], snooze=0, nagged=0)
        else:
            r.update(done=True, done_at=int(now))
        self.save()

    def snooze(self, rid, minutes, now=None):
        r = self.get(rid)
        if r:
            now = now or time.time()
            r["snooze"] = int(now + minutes * 60)      # 이 시각이 되면 바로 다시 알린다
            r["nagged"] = 0
            self.save()

    def upcoming(self, now=None, limit=8):
        """아직 끝나지 않은 일정 (가까운 순). 지나고 확인 안 한 것이 맨 앞."""
        now = now or time.time()
        live = [r for r in self.reminders if not r["done"]]
        return sorted(live, key=lambda r: r["at"])[:limit]

    def pending(self, now=None):
        """알릴 시각이 지났는데 아직 확인하지 않은 일정."""
        now = now or time.time()
        return [r for r in self.reminders if not r["done"] and "due" in r["fired"]]

    def prune(self, now=None):
        """끝난 지 오래된 일정은 지운다."""
        now = now or time.time()
        keep = [r for r in self.reminders if not r["done"] or now - r.get("done_at", now) < 365 * 86400]   # 지난 일정도 한 해는 기억한다
        if len(keep) != len(self.reminders):
            self.data["reminders"] = keep
            self.save()
        note = self.data["notified"]
        if len(note) > 600:
            for k in sorted(note, key=note.get)[:len(note) - 400]:
                del note[k]

    # ---- 알릴 것 고르기
    def due(self, cfg, now=None):
        """지금 알려야 할 것들: [(일정, 단계)]. 단계: pre(미리) | due(시각) | nag(다시) | eve·day(날짜만 있는 일정)."""
        now = now or time.time()
        out = []
        changed = False
        for r in self.reminders:
            if r["done"]:
                continue
            left = r["at"] - now
            if r.get("allday"):                        # 날짜만 있는 일정: 전날 저녁과 그날 아침에 한 번씩 알려 주고, 날이 지나면 끝난다
                eve, morning, end = r["at"] - 4 * 3600, r["at"] + 8 * 3600, r["at"] + 86400
                if now >= end:
                    if r["repeat"] != "none":
                        nxt = next_time(datetime.fromtimestamp(r["at"]), r["repeat"], datetime.fromtimestamp(now - 86400))
                        r.update(at=int(nxt.timestamp()), fired=[])
                    else:
                        r.update(done=True, done_at=int(now))
                    changed = True
                elif now >= morning and "day" not in r["fired"]:
                    r["fired"] += [s for s in ("eve", "day") if s not in r["fired"]]
                    out.append((r, "day"))
                    changed = True
                elif eve <= now < r["at"] and "eve" not in r["fired"] and r["created"] < eve:
                    r["fired"].append("eve")
                    out.append((r, "eve"))
                    changed = True
                continue
            if left <= 0:
                if "due" not in r["fired"]:
                    r["fired"].append("due")
                    r["nagged"] = int(now)
                    out.append((r, "due"))
                    changed = True
                elif now >= r["snooze"] and now - r["nagged"] >= cfg["nag_minutes"] * 60:
                    r["nagged"] = int(now)
                    out.append((r, "nag"))
                    changed = True
            elif (left <= cfg["pre_minutes"] * 60 and "pre" not in r["fired"]
                  and r["at"] - r["created"] >= 3 * cfg["pre_minutes"] * 60):
                r["fired"].append("pre")
                out.append((r, "pre"))
                changed = True
        if changed:
            self.save()
        return out

    def log(self, kind, title, body="", **extra):
        """지난 알림 (비서 창의 '최근'에 보인다)."""
        h = self.data["history"]
        h.append({"t": int(time.time()), "kind": kind, "title": title[:120], "body": body[:600], **extra})
        del h[:-30]
        self.save()


# ---------------------------------------------------------------- 말 알아듣기
_REMIND = re.compile(r"알려|리마인드|리마인더|알림|알람|까먹|잊지|잊어버리지|기억해|깨워|일정\s*(추가|등록|잡아|넣어)|^\s*(일정|할\s*일)\s*[:：]")
_ASKING = re.compile(r"날씨|기온|미세먼지|급식|시간표|뉴스|환율|주가|점수|결과|뭐\s*(?:있|해|야|지|먹)|언제|어디|몇\s*시|누구|\?")
_TIMER_OFF = re.compile(r"^\s*(?:타이머|집중|뽀모도로)\s*(?:취소|중지|끄기|꺼\s*줘|그만|끝)(?:\s*해\s*줘)?\s*$")
_TIMER_LEFT = re.compile(r"^\s*(?:타이머|집중|뽀모도로)\s*(?:남은\s*시간|얼마나?\s*남았\S*|언제\s*끝나\S*)\s*\??\s*$|^\s*남은\s*시간\s*\??\s*$")
_TIMER = re.compile(r"^\s*(?:(?:타이머|집중|뽀모도로|공부)\s*(\d+)\s*분?|(\d+)\s*분\s*(?:타이머|집중|공부)(?:\s*(?:시작|해\s*줘|맞춰\s*줘))?)\s*$")
_LIST = re.compile(r"^\s*(오늘\s*)?(일정|할\s*일|스케줄|뭐\s*있어|뭐\s*해야\s*(해|돼))\s*(보여\s*줘|알려\s*줘|뭐야|은|는)?\s*\??\s*$")
# 규칙으로는 못 푸는 시각("전날 저녁", "끝나면"): 일정으로 적지 않고 정확한 시각을 다시 물어본다
_HARD = re.compile(r"전날|전\s*날|하루\s*전|이틀\s*전|\d+\s*(?:일|시간|분)\s*전|끝나면|끝나고|되면|직전|마감\s*전")
# 시키는 일이나 질문 (이런 말은 날짜가 들어 있어도 일정으로 적지 않는다)
_TASKY = re.compile(r"찾아|검색|요약|정리|열어|만들어|보내|다운|받아\s*줘|알아봐|확인해|조사|번역|써\s*줘|해\s*줘|줄래|\?|뭐|언제|어디|몇|어때|어떻게|날씨|왜")
_TAIL = re.compile(r"\s*(?:(?:라고|이라고|다고)?\s*(?:좀\s*)?(?:알려\s*줘|기억해\s*(?:줘|둬|놔)?|적어\s*(?:줘|둬|놔)|메모해\s*(?:줘|둬)?|일정\s*(?:추가|등록)(?:\s*해\s*줘)?|"
                   r"(?:까먹지|잊지)\s*(?:않게|않도록)(?:\s*해\s*줘)?|리마인드(?:\s*해\s*줘)?))\s*[.!~]*$")
_HI = re.compile(r"^\s*(안녕|하이|ㅎㅇ|반가워|hi|hello)", re.I)
_THANKS = re.compile(r"고마워|고맙|감사|땡큐|ㄱㅅ|thank", re.I)
_LOVE = re.compile(r"사랑해|좋아해|귀여워|귀엽|최고")
_WHAT = re.compile(r"뭐\s*해|뭐\s*하고\s*있|심심")


def route(text, now=None):
    """적은 말을 가른다 → {"kind": timer|timer_off|timer_left|remind|list|hard|chat, ...}"""
    now = now or datetime.now()
    text = (text or "").strip()
    if not text:
        return {"kind": "none"}
    if _TIMER_OFF.match(text):
        return {"kind": "timer_off"}
    if _TIMER_LEFT.match(text):
        return {"kind": "timer_left"}
    m = _TIMER.match(text)
    if m:
        return {"kind": "timer", "minutes": max(1, min(600, int(m.group(1) or m.group(2))))}
    if _LIST.match(text):
        return {"kind": "list"}
    hard = bool(_HARD.search(text))
    if not hard:
        p = parse(text, now)
        asked = bool(_REMIND.search(text))
        # 알려 달라고 했거나, 날짜가 든 말인데 시키는 일·질문이 아니면("기말고사 12월 8일부터야") 기억해 둔다
        if p and asked and not p.has_time and _ASKING.search(text):
            p = None                                    # "내일 날씨 알려줘"·"오늘 급식 알려줘"는 일정이 아니라 물어보는 말
        if p and (asked or ((p.has_date or p.has_time) and p.rest and not _TASKY.search(text))):
            title = p.rest
            if not p.has_time:
                # 날짜만 있는 말은 뜻이 바뀌지 않게 말한 그대로 적는다 ("금요일까지"의 '까지', "8일부터"의 '부터')
                title = _TAIL.sub("", text).strip(" ,.!~") or title
            if not title:
                title = "일어날 시간!" if "깨워" in text else "알림"
            return {"kind": "remind", "at": p.at, "repeat": p.repeat, "text": title, "allday": not p.has_time}
    if hard and _REMIND.search(text):
        return {"kind": "hard", "text": text}           # "시험 전날 알려줘": 정확한 시각을 다시 물어본다
    return {"kind": "chat", "text": text, "mood": _mood(text)}


def _mood(text):
    """그냥 하는 말에 어떤 대사로 대답할지 (lines.py의 chat_*)."""
    for key, rx in (("chat_thanks", _THANKS), ("chat_love", _LOVE), ("chat_hi", _HI), ("chat_what", _WHAT)):
        if rx.search(text):
            return key
    return "chat_unknown"


# ---------------------------------------------------------------- 응원
class Coach:
    """일하는 흐름을 보고 응원할 때를 고른다. tick이 대사 열쇠(lines.py)와 값을 돌려준다."""

    def __init__(self, cfg, rng):
        self.cfg = cfg
        self.rng = rng
        self.work_since = None       # 이어서 일하기 시작한 시각
        self.last_work = 0.0
        self.away_since = None
        self.last_cheer = 0.0
        self.done = set()            # 이번 흐름에서 이미 말한 고비 (분)
        self.night_day = None
        self.minutes = 0

    def tick(self, now, reaction, idle, hour=None):
        if not self.cfg["cheer"]:
            return None
        active = idle < 90
        working = active and reaction in WORK
        gap = self.cfg["cheer_gap"] * 60
        if not active:
            if self.away_since is None:
                self.away_since = now - idle
        said = None
        if working:
            came_back = self.away_since is not None and now - self.away_since >= 600
            self.away_since = None
            if self.work_since is None:
                self.work_since = now
                self.done.clear()
                if now - self.last_cheer >= gap:
                    if came_back:
                        said = ("cheer_back", {})
                    elif self.rng.random() < 0.5:
                        said = ("cheer_start", {})
            self.last_work = now
        elif active:
            self.away_since = None
        if self.work_since is not None and now - self.last_work > 300:
            self.work_since = None                   # 5분 넘게 딴짓·자리 비움: 흐름이 끊겼다
        if self.work_since is None:
            self.minutes = 0
        else:
            self.minutes = int((now - self.work_since) / 60)
        if said is None and working:
            for m in self.cfg["milestones"]:
                if self.minutes >= m and m not in self.done:
                    self.done.add(m)
                    if self.minutes < m + 5:         # 방금 넘었을 때만
                        key = "cheer_25" if m <= 30 else ("cheer_50" if m <= 60 else "cheer_long")
                        said = (key, {"m": m})
            hour = datetime.fromtimestamp(now).hour if hour is None else hour
            day = datetime.fromtimestamp(now - 6 * 3600).date()       # 새벽은 전날 밤으로 친다
            if said is None and (hour >= 23 or hour < 3) and self.night_day != day and self.minutes >= 10 \
                    and now - self.last_cheer >= gap:
                self.night_day = day
                said = ("cheer_night", {})
        if said:
            self.last_cheer = now
        return said


# ---------------------------------------------------------------- 파일 열기
def start_file(path):
    """파일·프로그램을 연다. 윈도우 셸이 늦게 돌아와도(검사·연결 프로그램 고르기 등) 부른 쪽(화면)이 멈추지 않게
    다른 스레드에서 연다."""
    def work():
        import ctypes
        ole = ctypes.windll.ole32
        ok = ole.CoInitializeEx(None, 0x2 | 0x4) >= 0      # 셸 확장이 COM을 쓸 수 있게 (APARTMENTTHREADED | DISABLE_OLE1DDE)
        try:
            os.startfile(path)
        except OSError:
            pass
        finally:
            if ok:
                ole.CoUninitialize()
    threading.Thread(target=work, name="start-file", daemon=True).start()
