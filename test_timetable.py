import unittest
from datetime import datetime, timedelta, timezone
from timetable import plan, timely, other_session


def at(day):
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc)


class TimerTests(unittest.TestCase):
    def test_complete_seoul_winter_and_summer_us_sessions(self):
        for when in ("2026-12-31T00:00", "2026-12-31T14:30", "2026-07-08T13:30"):
            start = at(when)
            for lead in (0, 12, 35, 48, 60):
                with self.subTest(opening=when, lead=lead):
                    now = start - timedelta(minutes=lead)
                    due = []
                    for hour in range(8):
                        slots, more = plan(now, not hour)
                        due.extend(slot["due"] for slot in slots)
                        if not more:
                            break
                        now += timedelta(hours=1)
                    self.assertFalse(more)
                    self.assertEqual(len(due), 79)
                    self.assertTrue(0 <= due[0] - start.timestamp() < 300)
                    self.assertTrue(0 <= due[-1] - (start.timestamp()+390*60) < 300)
                    self.assertTrue(all(b-a == 300 for a, b in zip(due, due[1:])))

    def test_start_during_session_and_resume_after_hour(self):
        now = at("2026-12-31T03:11:28")
        slots, more = plan(now, True)
        self.assertTrue(more)
        self.assertEqual([s["minutes"] for s in slots], list(range(0, 61, 5)))
        self.assertEqual(slots[1]["timer"], "market-wait-05m")
        next_hour, more = plan(now+timedelta(hours=1, seconds=15), False)
        self.assertEqual(next_hour[0]["due"]-slots[-1]["due"], 315)
        self.assertEqual(plan(at("2026-12-31T06:28"), True)[1], False)
        self.assertEqual(plan(at("2026-12-31T06:28"), True)[0][-1]["minutes"], 5)

    def test_closed_and_manual(self):
        for text in ("2026-12-31T06:46", "2026-12-31T12:30", "2026-07-11T00:30", "2026-07-11T13:40"):
            self.assertEqual(plan(at(text), True), ([], False))
            self.assertEqual(len(plan(at(text), True, manual=True)[0]), 1)

    def test_duplicate_and_expired_jobs(self):
        for status, expected in (("waiting", True), ("in_progress", True), ("completed", False)):
            r = {"id": 5, "event": "push", "status": status}
            self.assertEqual(other_session([r], 6), expected)
            self.assertFalse(other_session([r], 5))
        self.assertTrue(timely(300, 310))
        self.assertFalse(timely(300, 15))
        self.assertFalse(timely(300, 595))
