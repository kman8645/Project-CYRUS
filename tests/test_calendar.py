import importlib.util
import unittest
from datetime import date
from unittest import mock

from cyrus import calendar_feed, config, plugins

HAVE_LIBS = importlib.util.find_spec("recurring_ical_events") is not None

ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:test
BEGIN:VEVENT
UID:1
DTSTART:20261207T150000
DTEND:20261207T160000
RRULE:FREQ=WEEKLY;BYDAY=MO
SUMMARY:Robotics club
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;VALUE=DATE:20261214
SUMMARY:Project due
END:VEVENT
END:VCALENDAR
"""


class CalendarTest(unittest.TestCase):
    def test_days(self):
        thursday = date(2026, 12, 10)
        self.assertEqual(calendar_feed.day_range("tomorrow", thursday)[0], date(2026, 12, 11))
        self.assertEqual(calendar_feed.day_range("monday", thursday)[0], date(2026, 12, 14))
        self.assertEqual(calendar_feed.day_range("this week", thursday)[1], 7)

    def test_not_connected(self):
        loaded = plugins.load_all(config.PLUGIN_DIR)[0]
        with mock.patch.object(calendar_feed, "connected", return_value=False):
            self.assertEqual(loaded["calendar"].run(), "No calendar connected yet.")

    @unittest.skipUnless(HAVE_LIBS, "run with .venv/bin/python")
    def test_reads_repeating_and_all_day_events(self):
        found = calendar_feed.events(ICS, date(2026, 12, 14), 1)
        self.assertEqual([(all_day, title) for _, all_day, title in found],
                         [(True, "Project due"), (False, "Robotics club")])
        self.assertEqual(calendar_feed.events(ICS, date(2026, 12, 15), 1), [])


if __name__ == "__main__":
    unittest.main()
