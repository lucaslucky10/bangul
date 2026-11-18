"""비서: 시각 알아듣기, 말 가르기, 일정 알림 단계, 응원 (화면 없이).

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import os
import random
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from assistant import DEFAULTS, Coach, Store, route  # noqa: E402
from timeparse import describe, parse, until  # noqa: E402

NOW = datetime(2026, 11, 15, 13, 10)        # 일요일 낮
T0 = NOW.timestamp()


def at(text):
    p = parse(text, NOW)
    return p and (p.at.strftime("%m-%d %H:%M"), p.repeat, p.rest)


class TimeParse(unittest.TestCase):
    def test_common(self):
        self.assertEqual(at("내일 3시에 치과 알려줘"), ("11-16 15:00", "none", "치과"))
        self.assertEqual(at("30분 뒤에 빨래 꺼내라고 알려줘"), ("11-15 13:40", "none", "빨래 꺼내"))
        self.assertEqual(at("11/20 9시 수학 수행평가"), ("11-20 09:00", "none", "수학 수행평가"))
        self.assertEqual(at("11월 22일 23:55 국어 감상문 마감 알려줘"), ("11-22 23:55", "none", "국어 감상문 마감"))
        self.assertEqual(at("모레 오후 4시 30분에 동아리 회의 있다고 알려줘"), ("11-17 16:30", "none", "동아리 회의"))
        self.assertEqual(at("2시간 뒤 약 먹기"), ("11-15 15:10", "none", "약 먹기"))
        self.assertEqual(at("오늘 저녁 화학 과제 알려줘"), ("11-15 19:00", "none", "화학 과제"))
        self.assertEqual(at("밤 11시 일기 쓰기 알려줘"), ("11-15 23:00", "none", "일기 쓰기"))

    def test_weekdays(self):
        self.assertEqual(at("금요일 7시 반 물리 보고서 제출 까먹지 않게 해줘")[0], "11-20 07:30")
        self.assertEqual(at("다음 주 화요일 생명과학 발표 일정 추가"), ("11-17 00:00", "none", "생명과학 발표"))   # 날짜만: 그날 하루
        self.assertFalse(parse("다음 주 화요일 생명과학 발표", NOW).has_time)
        self.assertTrue(parse("내일 3시 치과", NOW).has_time)
        self.assertEqual(at("일요일 1시 약속 알려줘")[0], "11-22 13:00")      # 오늘(일) 1시는 지났다 → 다음 주

    def test_repeat(self):
        self.assertEqual(at("매일 22시 영어 단어 외우기 리마인드"), ("11-15 22:00", "daily", "영어 단어 외우기"))
        self.assertEqual(at("평일 아침 7시 20분 기상 알림"), ("11-16 07:20", "weekdays", "기상"))
        self.assertEqual(at("매주 수요일 6시 동아리 알려줘"), ("11-18 18:00", "weekly", "동아리"))

    def test_passed_time_goes_tomorrow(self):
        self.assertEqual(at("오후 12시 반 점심 약속 알려줘")[0], "11-16 12:30")

    def test_durations_are_not_clock_times(self):
        # "2시간 공부"의 '시간'을 2시로 읽던 문제
        self.assertEqual(at("내일 2시간 공부하기 알려줘"), ("11-16 00:00", "none", "2시간 공부하기"))
        self.assertFalse(parse("금요일까지 봉사 4시간 채우기", NOW).has_time)
        self.assertEqual(at("한 시간 뒤에 알려줘")[0], "11-15 14:10")
        self.assertEqual(at("1시간 30분 뒤 회의")[0], "11-15 14:40")

    def test_today_keeps_today(self):
        early = datetime(2026, 11, 18, 10, 0)                       # 수요일 오전
        self.assertEqual(parse("오늘 9시에 약 먹기 알려줘", early).at.strftime("%m-%d %H:%M"), "11-18 21:00")
        self.assertEqual(parse("11월 18일 9시 회의 알려줘", early).at.strftime("%m-%d %H:%M"), "11-18 21:00")
        self.assertIsNone(parse("오늘 3시 알려줘", datetime(2026, 11, 20, 16, 0)))   # 이미 지났다: 내일로 옮기지 않고 넘긴다
        self.assertEqual(parse("7시에 깨워줘", datetime(2026, 11, 18, 23, 0)).at.strftime("%m-%d %H:%M"), "11-19 07:00")

    def test_night_after_midnight(self):
        self.assertEqual(at("밤 1시에 알려줘")[0], "11-16 01:00")
        self.assertEqual(at("내일 밤 12시 마감 알려줘")[0], "11-17 00:00")
        self.assertEqual(at("오늘 밤 12시 마감")[0], "11-16 00:00")
        self.assertEqual(at("밤 11시 일기")[0], "11-15 23:00")

    def test_dates(self):
        self.assertEqual(at("2026-12-08 시험 알려줘"), ("12-08 00:00", "none", "시험"))
        self.assertEqual(at("다음 달 25일 여행 알려줘")[0], "12-25 00:00")
        self.assertEqual(at("일주일 뒤 3시에 회의 알려줘")[0], "11-22 15:00")
        self.assertEqual(at("2주 뒤 발표 알려줘")[0], "11-29 00:00")
        self.assertEqual(at("31일 3시에 회식 알려줘")[0], "12-31 15:00")     # 11월은 30일까지
        self.assertEqual(at("내일 수학 3.5단원 숙제 알려줘"), ("11-16 00:00", "none", "수학 3.5단원 숙제"))
        self.assertEqual(at("1/2 분량 끝내기 내일 알려줘")[0], "11-16 00:00")
        self.assertIsNone(parse("매월 1일 용돈 알려줘", NOW))               # 달마다 반복은 Claude에게
        self.assertIsNone(parse("99999999999분 뒤 알려줘", NOW))
        self.assertEqual(at("30분 뒤 빨래 알려줘")[2], "빨래")              # 끝 글자 '래'를 떼던 문제

    def test_not_a_time(self):
        self.assertIsNone(parse("유튜브에서 고양이 영상 찾아줘", NOW))
        self.assertIsNone(parse("수학 공지 요약해 줘", NOW))

    def test_words(self):
        self.assertEqual(describe(datetime(2026, 11, 16, 9, 0), NOW), "내일 09:00")
        self.assertEqual(describe(datetime(2026, 11, 22, 23, 55), NOW), "11/22(일) 23:55")
        self.assertEqual(until(datetime(2026, 11, 15, 15, 20), NOW), "2시간 10분")
        self.assertEqual(until(datetime(2026, 11, 18, 15, 20), NOW), "3일")


class Route(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(route("집중 25분", NOW), {"kind": "timer", "minutes": 25})
        self.assertEqual(route("40분 타이머", NOW)["minutes"], 40)
        self.assertEqual(route("타이머 취소", NOW)["kind"], "timer_off")
        self.assertEqual(route("집중 그만", NOW)["kind"], "timer_off")
        self.assertEqual(route("타이머 남은 시간", NOW)["kind"], "timer_left")
        self.assertEqual(route("남은 시간?", NOW)["kind"], "timer_left")
        self.assertEqual(route("오늘 일정", NOW)["kind"], "list")
        r = route("내일 3시에 치과 알려줘", NOW)
        self.assertEqual((r["kind"], r["text"], r["at"].hour), ("remind", "치과", 15))
        self.assertEqual(route("7시에 깨워줘", NOW)["text"], "일어날 시간!")

    def test_dates_are_remembered_without_asking(self):
        for text, day, kept in (("기말고사 12월 8일부터야", "12-08", "기말고사 12월 8일부터야"),
                                ("금요일까지 물리 보고서 내야 해", "11-20", "금요일까지 물리 보고서 내야 해"),
                                ("12월 24일 방학식", "12-24", "12월 24일 방학식"),
                                ("22일까지 국어 감상문 기억해줘", "11-22", "22일까지 국어 감상문")):
            r = route(text, NOW)
            self.assertEqual((r["kind"], r["at"].strftime("%m-%d"), r["allday"], r["text"]), ("remind", day, True, kept), text)
        r = route("내일 3시 치과", NOW)                       # 시각이 있으면 그 시각에 알린다
        self.assertEqual((r["kind"], r["allday"], r["text"]), ("remind", False, "치과"))
        for text in ("내일 날씨 어때", "오늘 저녁 뭐 먹지", "금요일 시험 범위 정리해줘", "12월 8일이 무슨 요일이야?"):
            self.assertEqual(route(text, NOW)["kind"], "chat", text)

    def test_time_only_is_remembered_and_questions_are_not(self):
        r = route("30분 뒤 빨래", NOW)
        self.assertEqual((r["kind"], r["text"], r["allday"]), ("remind", "빨래", False))
        self.assertEqual(route("3시에 치과", NOW)["kind"], "remind")
        for text in ("내일 날씨 알려줘", "오늘 급식 알려줘"):
            self.assertEqual(route(text, NOW)["kind"], "chat", text)

    def test_other_talk_gets_a_reply(self):
        for text in ("유튜브에서 고양이 영상 찾아줘", "내일 3시까지 낼 물리 보고서 자료 찾아줘"):
            self.assertEqual(route(text, NOW), {"kind": "chat", "text": text, "mood": "chat_unknown"}, text)
        self.assertEqual(route("안녕 방울아", NOW)["mood"], "chat_hi")
        self.assertEqual(route("고마워!", NOW)["mood"], "chat_thanks")
        self.assertEqual(route("너 귀여워", NOW)["mood"], "chat_love")
        self.assertEqual(route("뭐해?", NOW)["mood"], "chat_what")
        # 알려 달라고는 했는데 시각을 모르겠으면 정확한 시각을 다시 물어본다
        self.assertEqual(route("물리 수행 전날 저녁에 알려줘", NOW)["kind"], "hard")
        self.assertEqual(route("시험 끝나면 알려줘", NOW)["kind"], "hard")

    def test_every_reply_has_lines(self):
        from lines import LINES
        for key in ("chat_hi", "chat_thanks", "chat_love", "chat_what", "chat_unknown"):
            self.assertTrue(LINES.get(key), key)


class Reminders(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="bangul-test-")
        self.store = Store(self.dir)
        self.cfg = dict(DEFAULTS)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def stages(self, now):
        return [(r["text"], s) for r, s in self.store.due(self.cfg, now)]

    def test_due_then_nag_until_done(self):
        r = self.store.add("치과", T0 + 3600, now=T0)
        self.assertEqual(self.stages(T0 + 60), [])
        self.assertEqual(self.stages(T0 + 3600 - 500), [("치과", "pre")])          # 10분 전 미리
        self.assertEqual(self.stages(T0 + 3600 - 400), [])
        self.assertEqual(self.stages(T0 + 3601), [("치과", "due")])
        self.assertEqual(self.stages(T0 + 3700), [])
        self.assertEqual(len(self.store.pending(T0 + 3700)), 1)
        self.assertEqual(self.stages(T0 + 3601 + 301), [("치과", "nag")])          # 확인 안 하면 5분 뒤 다시
        self.store.snooze(r["id"], 60, now=T0 + 4000)
        self.assertEqual(self.stages(T0 + 4000 + 1800), [])                        # 미룬 동안은 조용
        self.assertEqual(self.stages(T0 + 4000 + 3900), [("치과", "nag")])
        self.store.complete(r["id"], now=T0 + 9000)
        self.assertEqual(self.stages(T0 + 99999), [])
        self.assertEqual(self.store.pending(), [])

    def test_date_only_entry(self):
        day = datetime(2026, 11, 20).timestamp()
        r = self.store.add("금요일까지 물리 보고서 내야 해", day, now=T0, allday=True)
        self.assertEqual(self.stages(T0 + 3600), [])
        self.assertEqual([s for _, s in self.stages(day - 3 * 3600)], ["eve"])        # 전날 저녁
        self.assertEqual(self.stages(day + 3600), [])
        self.assertEqual([s for _, s in self.stages(day + 9 * 3600)], ["day"])        # 그날 아침
        self.assertEqual(self.stages(day + 12 * 3600), [])                             # 조르지 않는다
        self.assertEqual(self.store.pending(day + 12 * 3600), [])
        self.stages(day + 86400 + 10)
        self.assertTrue(r["done"])                                                     # 날이 지나면 지난 일정으로

    def test_document(self):
        self.store.add("치과", datetime(2026, 11, 16, 15, 0), now=T0)
        self.store.add("기말고사 12월 8일부터야", datetime(2026, 12, 8), now=T0, allday=True)
        old = self.store.add("지난 약속", T0 - 86400, now=T0 - 2 * 86400)
        self.store.complete(old["id"], now=T0)
        doc = open(self.store.doc_path, encoding="utf-8").read()
        self.assertIn("| 2026-11-16 (월) | 15:00 | 치과 |", doc)
        self.assertIn("| 2026-12-08 (화) | 종일 | 기말고사 12월 8일부터야 |", doc)
        self.assertLess(doc.index("치과"), doc.index("기말고사"))
        self.assertGreater(doc.index("지난 약속"), doc.index("## 지난 일정"))

    def test_short_notice_has_no_pre_alert(self):
        self.store.add("빨래", T0 + 600, now=T0)
        self.assertEqual(self.stages(T0 + 300), [])
        self.assertEqual(self.stages(T0 + 601), [("빨래", "due")])

    def test_repeat_moves_to_next(self):
        r = self.store.add("영어 단어", datetime(2026, 11, 15, 22, 0), repeat="daily", now=T0)
        self.store.complete(r["id"], now=datetime(2026, 11, 15, 22, 5).timestamp())
        self.assertEqual(datetime.fromtimestamp(r["at"]), datetime(2026, 11, 16, 22, 0))
        self.assertFalse(r["done"])
        w = self.store.add("기상", datetime(2026, 11, 20, 7, 20), repeat="weekdays", now=T0)     # 금요일
        self.store.complete(w["id"], now=datetime(2026, 11, 20, 7, 30).timestamp())
        self.assertEqual(datetime.fromtimestamp(w["at"]), datetime(2026, 11, 23, 7, 20))          # 다음 월요일

    def test_saved_and_loaded(self):
        self.store.add("치과", T0 + 3600, now=T0)
        again = Store(self.dir)
        self.assertEqual([r["text"] for r in again.upcoming(T0)], ["치과"])


class Cheer(unittest.TestCase):
    def run_coach(self, script, cfg=None):
        """script: [(분, 반응, 입력 없는 시간)] 구간들을 1초씩 돌려 나온 응원을 모은다."""
        coach = Coach(cfg or dict(DEFAULTS), random.Random(3))
        t = datetime(2026, 11, 16, 16, 0).timestamp()
        out = []
        for minutes, reaction, idle in script:
            for _ in range(int(minutes * 60)):
                t += 1
                said = coach.tick(t, reaction, idle, hour=datetime.fromtimestamp(t).hour)
                if said:
                    out.append((said[0], said[1].get("m"), coach.minutes))
        return out

    def test_milestones(self):
        keys = [k for k, _, _ in self.run_coach([(125, "focus", 2)]) if k != "cheer_start"]
        self.assertEqual(keys, ["cheer_25", "cheer_50", "cheer_long", "cheer_long"])

    def test_break_resets_flow(self):
        out = self.run_coach([(26, "typing", 2), (8, "popcorn", 2), (26, "typing", 2)])
        self.assertEqual([k for k, _, _ in out if k == "cheer_25"], ["cheer_25", "cheer_25"])

    def test_short_distraction_keeps_flow(self):
        out = self.run_coach([(20, "focus", 2), (3, "chat", 2), (10, "focus", 2)])
        self.assertEqual([m for k, m, _ in out if k == "cheer_25"], [25])

    def test_idle_is_not_work(self):
        out = self.run_coach([(40, "focus", 500)])
        self.assertEqual(out, [])

    def test_back_after_away(self):
        out = self.run_coach([(5, "focus", 2), (15, "focus", 900), (1, "focus", 2)])
        self.assertIn("cheer_back", [k for k, _, _ in out])

    def test_can_turn_off(self):
        cfg = dict(DEFAULTS, cheer=False)
        self.assertEqual(self.run_coach([(60, "focus", 2)], cfg), [])


if __name__ == "__main__":
    unittest.main()
