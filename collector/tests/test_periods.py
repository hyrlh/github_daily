from datetime import date, datetime
import unittest

from collector.periods import format_period_label, period_bounds, period_key
from collector.models import Period


class PeriodTests(unittest.TestCase):
    def setUp(self):
        self.at = datetime.fromisoformat("2026-12-26T15:30:00+08:00")

    def test_daily(self):
        start, end = period_bounds(Period.DAILY, self.at)
        self.assertEqual(start.isoformat(), "2026-12-26T00:00:00+08:00")
        self.assertEqual(end.isoformat(), "2026-12-27T00:00:00+08:00")

    def test_week_starts_monday(self):
        start, end = period_bounds(Period.WEEKLY, self.at)
        self.assertEqual(start.date(), date(2026, 12, 21))
        self.assertEqual((end - start).days, 7)

    def test_month_and_year(self):
        month_start, month_end = period_bounds(Period.MONTHLY, self.at)
        year_start, year_end = period_bounds(Period.YEARLY, self.at)
        self.assertEqual(month_start.date(), date(2026, 12, 1))
        self.assertEqual(month_end.date(), date(2027, 1, 1))
        self.assertEqual(year_start.date(), date(2026, 1, 1))
        self.assertEqual(year_end.date(), date(2027, 1, 1))

    def test_key_and_label(self):
        self.assertEqual(period_key(Period.WEEKLY, self.at), "2026-12-21")
        self.assertEqual(format_period_label(Period.DAILY, self.at), "2026-12-26")
