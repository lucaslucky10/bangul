"""한국어로 적은 시각을 알아듣는다 ("내일 오후 3시 반", "금요일 7시", "30분 뒤", "11/20 9시", "매일 22시").

parse(text, now) → Parsed(at, repeat, rest, has_time, has_date) | None
  has_time이 False면 날짜만 말한 것(그날 0시로 둔다), has_date가 False면 시각만 말한 것
  at: datetime, repeat: none|daily|weekdays|weekly, rest: 시각 표현을 뺀 나머지 글(알릴 내용)
AI를 쓰지 않는 가벼운 규칙이라, 못 알아들으면 None을 돌려주고 호출한 쪽이 Claude에게 넘긴다.
"""
import re
from collections import namedtuple
from datetime import datetime, timedelta

Parsed = namedtuple("Parsed", "at repeat rest has_time has_date", defaults=(True, False))

WEEKDAYS = "월화수목금토일"
_NUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10,
        "열한": 11, "열두": 12}
_AMPM = r"(오전|오후|아침|점심|낮|저녁|밤|새벽)"
_HOUR = r"(\d{1,2}|열두|열한|열|아홉|여덟|일곱|여섯|다섯|네|세|두|한)"


def _int(s):
    return _NUM[s] if s in _NUM else int(s)


def _take(text, pattern):
    """pattern에 맞는 첫 부분을 text에서 떼어 (match, 남은 글)을 돌려준다."""
    m = re.search(pattern, text)
    if not m:
        return None, text
    return m, text[:m.start()] + " " + text[m.end():]


def _hour24(h, ampm, minute, now, day_given):
    """오전·오후가 없을 때 사람이 보통 뜻하는 시각을 고른다. day_given: 다른 날을 말했거나 반복이면 True(오늘 기준으로 저녁을 고르지 않는다)."""
    if h > 24 or minute > 59:
        return None
    if h >= 13 or h == 0:
        return h % 24
    if ampm in ("오후", "저녁", "밤", "낮", "점심"):
        if ampm == "밤" and (h == 12 or h <= 5):
            return 0 if h == 12 else h   # "밤 12시"·"밤 1시": 자정을 넘긴 시각 (날짜는 parse가 하루 넘긴다)
        if ampm in ("낮", "점심") and h >= 11:
            return h
        return h if h == 12 else h + 12
    if ampm in ("오전", "아침", "새벽"):
        return 0 if h == 12 else h
    if h == 12:
        return 12
    if h <= 6:                       # "3시" → 오후 3시 (학생이 새벽 3시를 말할 일은 드물다)
        return h + 12
    # 7~11시: 오전으로 보되, 오늘 이미 지났고 저녁이 아직 남았으면 저녁으로
    if not day_given and now.replace(hour=h, minute=minute, second=0, microsecond=0) <= now < \
            now.replace(hour=h + 12, minute=minute, second=0, microsecond=0):
        return h + 12
    return h


def parse(text, now=None):
    now = now or datetime.now()
    s = " " + re.sub(r"\s+", " ", text.strip()) + " "
    repeat = "none"
    weekly_day = None
    if re.search(r"매월|매달|달마다|매년|해마다", s):
        return None                   # 달·해 단위 반복은 여기서 못 한다 (한 번짜리로 잘못 넣지 않는다)

    # ---- 반복
    m, s = _take(s, r"매주\s*([월화수목금토일])요일(?:마다)?")
    if m:
        repeat, weekly_day = "weekly", WEEKDAYS.index(m.group(1))
    else:
        m, s = _take(s, r"(매일|날마다|평일마다|평일에?|주중마다|주중에?)(?:마다)?")
        if m:
            repeat = "daily" if m.group(1) in ("매일", "날마다") else "weekdays"

    # ---- "N분 뒤", "N시간 (M분) 뒤", "N일 뒤"
    m, s2 = _take(s, r"(?<![가-힣\d])" + _HOUR + r"\s*시간\s*(?:(\d+)\s*분|(반))?\s*(?:뒤|후|있다가?|이따가?)(?:에)?")
    if m:
        delta = timedelta(hours=_int(m.group(1)), minutes=int(m.group(2) or (30 if m.group(3) else 0)))
        if delta > _MAX_AHEAD:
            return None
        return Parsed((now + delta).replace(second=0, microsecond=0), "none", _rest(s2))
    m, s2 = _take(s, r"(?<![가-힣])반\s*시간\s*(?:뒤|후|있다가?|이따가?)(?:에)?")
    if m:
        return Parsed((now + timedelta(minutes=30)).replace(second=0, microsecond=0), "none", _rest(s2))
    m, s2 = _take(s, r"(\d+)\s*분\s*(?:뒤|후|있다가?|이따가?)(?:에)?")
    if m:
        if int(m.group(1)) > 60 * 24 * 366:
            return None
        return Parsed((now + timedelta(minutes=int(m.group(1)))).replace(microsecond=0), "none", _rest(s2))
    m, s2 = _take(s, r"(\d+)\s*초\s*(?:뒤|후)(?:에)?")
    if m and int(m.group(1)) <= 86400 * 366:
        return Parsed((now + timedelta(seconds=int(m.group(1)))).replace(microsecond=0), "none", _rest(s2))

    # ---- 날짜
    day = None                        # date
    soft_today = False                # "이따"처럼 날짜를 딱 집지 않은 오늘
    m, s2 = _take(s, r"(\d+)\s*일\s*(?:뒤|후)(?:에)?")
    if m and int(m.group(1)) <= 3660:
        day, s = (now + timedelta(days=int(m.group(1)))).date(), s2
    if day is None:                   # "일주일 뒤", "2주 뒤", "한 주 뒤"
        m, s2 = _take(s, r"(?<![가-힣\d])(?:(\d{1,2})\s*주일?|(일주일|한\s*주|이\s*주일?|두\s*주))\s*(?:뒤|후)(?:에)?")
        if m:
            weeks = int(m.group(1)) if m.group(1) else (2 if m.group(2)[0] in "이두" else 1)
            day, s = (now + timedelta(days=7 * weeks)).date(), s2
    if day is None:                   # "다음 달 25일", "이번 달 30일"
        m, s2 = _take(s, r"(다음|이번)\s*달\s*(\d{1,2})\s*일")
        if m:
            y, mo = now.year, now.month + (1 if m.group(1) == "다음" else 0)
            if mo > 12:
                y, mo = y + 1, 1
            try:
                day, s = datetime(y, mo, int(m.group(2))).date(), s2
            except ValueError:
                return None           # 없는 날짜 ("다음 달 31일")
    if day is None:
        m, s2 = _take(s, r"(?:(\d{4})\s*년\s*)?(\d{1,2})\s*월\s*(\d{1,2})\s*일")
        if not m:
            m, s2 = _take(s, r"(?<![\d:.\-/])(\d{4})-(\d{1,2})-(\d{1,2})(?![\d:])")      # 2026-12-08
        if not m:
            # 11/20, 11.20, 2026.11.20 — "3.5단원"·"1/2 분량" 같은 숫자는 날짜가 아니다
            m, s2 = _take(s, r"(?<![\d:./\-])(?:(\d{4})[./])?(\d{1,2})[/.](\d{1,2})(?![\d:./%])"
                             r"(?!\s*(?:단원|분량|장|쪽|페이지|점|배|개|명|번|회|차|권|과|학년|반|조|퍼|프로|도|kg|cm|km|mm|ml|g\b|m\b|L\b))")
        if m:
            try:
                y = int(m.group(1)) if m.group(1) else now.year
                d = datetime(y, int(m.group(2)), int(m.group(3))).date()
                if not m.group(1) and d < now.date():
                    d = d.replace(year=y + 1)
                day, s = d, s2
            except ValueError:
                pass
    if day is None:
        m, s2 = _take(s, r"(다다음|다음|이번)\s*주\s*([월화수목금토일])요일")
        if m:
            base = now.date() - timedelta(days=now.weekday())             # 이번 주 월요일
            weeks = {"이번": 0, "다음": 1, "다다음": 2}[m.group(1)]
            day, s = base + timedelta(days=7 * weeks + WEEKDAYS.index(m.group(2))), s2
    if day is None:
        m, s2 = _take(s, r"(?<![가-힣])([월화수목금토일])요일")
        if m:
            ahead = (WEEKDAYS.index(m.group(1)) - now.weekday()) % 7
            day, s = now.date() + timedelta(days=ahead), s2
            day_is_weekday_today = ahead == 0
        else:
            day_is_weekday_today = False
    else:
        day_is_weekday_today = False
    if day is None:
        for word, n in (("글피", 3), ("내일모레", 2), ("모레", 2), ("내일", 1), ("오늘", 0), ("이따가", 0), ("이따", 0)):
            m, s2 = _take(s, r"(?<![가-힣])" + word)
            if m:
                day, s = now.date() + timedelta(days=n), s2
                soft_today = word.startswith("이따")
                break
    if day is None:
        m, s2 = _take(s, r"(?<![\d가-힣])(\d{1,2})\s*일(?![가-힣]*(?:동안|간|째))(?=\s|에|까지|날)")
        if m and 1 <= int(m.group(1)) <= 31:
            want, y, mo = int(m.group(1)), now.year, now.month
            for _ in range(4):                  # 이번 달에 없거나 지난 날이면 그 날짜가 있는 다음 달로 ("31일"을 30일까지인 달에 말했을 때)
                try:
                    d = datetime(y, mo, want).date()
                    if d >= now.date():
                        day, s = d, s2
                        break
                except ValueError:
                    pass
                y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)

    # ---- 시각
    hour = minute = None
    ampm = None
    m, s2 = _take(s, _AMPM + r"?\s*(?<![\d])(\d{1,2}):(\d{2})(?!\d)")
    if m:
        ampm, hour, minute, s = m.group(1), int(m.group(2)), int(m.group(3)), s2
    else:
        # "2시간 공부"·"한 시간"의 '시간'은 시각이 아니다. 숫자 앞에 다른 숫자·날짜 구분자가 붙어 있어도 아니다("2026-12-08 시험")
        m, s2 = _take(s, _AMPM + r"?\s*(?<![\d\-./])" + _HOUR + r"\s*시(?!\s*간)\s*(?:(\d{1,2})\s*분|(반))?")
        if m:
            ampm, hour = m.group(1), _int(m.group(2))
            minute = int(m.group(3)) if m.group(3) else (30 if m.group(4) else 0)
            s = s2
    if hour is None:
        for word, (h, mi) in (("정오", (12, 0)), ("자정", (0, 0)), ("아침", (8, 0)), ("점심", (12, 30)),
                              ("저녁", (19, 0)), ("밤", (22, 0)), ("새벽", (6, 0))):
            m, s2 = _take(s, r"(?<![가-힣])" + word + r"(?![가-힣]*밥)")
            if m:
                hour, minute, s = h, mi, s2
                if word == "자정" and day is not None:
                    day = day + timedelta(days=1)
                break
    else:
        # 날짜를 말했어도 그게 오늘이면 "9시"는 아직 남은 저녁 9시일 수 있다 ("오늘 9시에 약"을 오전 10시에)
        other_day = (day is not None and day != now.date()) or repeat != "none"
        h24 = _hour24(hour, ampm, minute, now, other_day)
        if h24 is None:
            return None
        if ampm == "밤" and (hour == 12 or hour <= 5) and day is not None and not soft_today:
            day = day + timedelta(days=1)       # "내일 밤 12시"·"토요일 밤 1시"는 그날 밤을 넘긴 새벽
        hour = h24

    if day is None and hour is None and repeat == "none":
        return None
    has_time, has_date = hour is not None, day is not None
    if hour is None:
        hour, minute = 0, 0                     # 날짜만 있으면 그날 하루 (0시)
    if day is None:
        day = now.date()
    at = datetime(day.year, day.month, day.day, hour, minute)

    # ---- 지난 시각이면 다음 번으로
    if repeat == "weekly":
        ahead = (weekly_day - at.weekday()) % 7
        at += timedelta(days=ahead)
        if at <= now:
            at += timedelta(days=7)
    elif repeat in ("daily", "weekdays"):
        at = next_time(at - timedelta(days=1), repeat, now)
    elif at <= now and has_time:
        if day == now.date() and day_is_weekday_today:
            at += timedelta(days=7)             # "금요일 3시"를 금요일 4시에 말하면 다음 주 금요일
        elif not has_date or soft_today:
            at += timedelta(days=1)             # "7시에 깨워줘"를 밤에 말하면 내일
        elif day == now.date():
            return None                         # "오늘 3시"인데 이미 지났다: 멋대로 내일로 옮기지 않고 되묻게 넘긴다
    if re.search(r"(?<![가-힣])(?:다음|이번|다다음)\s*(?:주|달)(?![가-힣])|\d\s*(?:주일?|개월|달)\s*(?:뒤|후)", s):
        return None                             # 알아듣지 못한 날짜 말이 남아 있다 ("다음 주에", "3개월 뒤")
    return Parsed(at, repeat, _rest(s), has_time, has_date)


def next_time(at, repeat, now):
    """반복 일정의 다음 시각 (at보다 뒤이고 now보다 뒤인 첫 번째)."""
    step = {"daily": 1, "weekdays": 1, "weekly": 7}.get(repeat)
    if not step:
        return at
    nxt = at + timedelta(days=step)
    while nxt <= now or (repeat == "weekdays" and nxt.weekday() >= 5):
        nxt += timedelta(days=step)
    return nxt


_MAX_AHEAD = timedelta(days=366 * 5)

_FILLER = [
    r"(?:라고|이라고|하라고|하자고|한다고|있다고|해야\s*한다고|해야\s*된다고)?\s*(?:좀\s*)?(?:알려\s*줘요?|알려\s*줄래|알려\s*주세요|말해\s*줘|"
    r"리마인드\s*(?:해\s*줘|해줘요?|좀)?|리마인더|알림\s*(?:해\s*줘|줘|설정|맞춰\s*줘)?|알람\s*(?:해\s*줘|맞춰\s*줘|설정)?|"
    r"깨워\s*줘|기억해\s*(?:줘|둬)|상기시켜\s*줘)",
    r"(?:까먹지|잊지|잊어버리지)\s*(?:않게|않도록|말게|마)(?:\s*해\s*줘)?",
    r"일정\s*(?:추가|등록|잡아\s*줘|넣어\s*줘)(?:\s*해\s*줘)?",
    r"^\s*(?:일정|리마인드|알림|할\s*일)\s*[:：]?\s+",
    r"(?:부탁해|부탁|해\s*줘|줘)\s*$",
    r"(?:기억해\s*(?:줘|둬|놔)?|적어\s*(?:줘|둬|놔)|메모해\s*(?:줘|둬)?)\s*$",
]


def _rest(s):
    """시각 표현과 '알려줘' 같은 말을 뺀 나머지를 알릴 내용으로 다듬는다."""
    for pat in _FILLER:
        s = re.sub(pat, " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^(?:에는?|에도|까지는?|부터|쯤에?|경에?|날에?|마다)(?:\s+|$)", "", s)  # 떼어 낸 시각에 붙어 있던 조사
    s = re.sub(r"\s+(?:에는?|에|쯤|경)\s+", " ", s)
    s = re.sub(r"^(?:나한테|나에게|내게|저한테)\s+", "", s)
    s = re.sub(r"\s*(?:라고|이라고|하라고|한다고|다고)$", "", s)
    s = re.sub(r"\s*(?:이야|이에요|예요|이래|이다|(?<![분심광평시])야)$", "", s)   # "기말고사야" → "기말고사" ("빨래"·"노래"·"분야"는 그대로)
    s = re.sub(r"(?<=[가-힣]{2})\s+(?:임|래)$", "", s)
    s = re.sub(r"\s+(?:있어|있음|있대|있다|해|함|한대)$", "", s)
    s = re.sub(r"\s+(?:을|를|은|는|이|가)$", "", s)
    return s.strip(" ,.!~")


def describe(at, now=None):
    """'오늘 15:00', '내일 09:00', '11/22(일) 23:55' 같은 짧은 표기."""
    now = now or datetime.now()
    days = (at.date() - now.date()).days
    hm = f"{at.hour:02d}:{at.minute:02d}"
    if days == 0:
        return f"오늘 {hm}"
    if days == 1:
        return f"내일 {hm}"
    if days == 2:
        return f"모레 {hm}"
    if days == -1:
        return f"어제 {hm}"
    return f"{at.month}/{at.day}({WEEKDAYS[at.weekday()]}) {hm}"


def until(at, now=None):
    """남은 시간을 말로: '2시간 10분', '3일'."""
    now = now or datetime.now()
    sec = int((at - now).total_seconds())
    if sec < 0:
        return "지남"
    if sec < 3600:
        return f"{max(1, round(sec / 60))}분"
    if sec < 86400:
        h, m = sec // 3600, (sec % 3600) // 60
        return f"{h}시간 {m}분" if m and h < 6 else f"{h}시간"
    return f"{sec // 86400}일"
