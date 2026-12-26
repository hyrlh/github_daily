from datetime import datetime
import unittest

from collector.models import Board, Period, RepositorySnapshot, Snapshot
from collector.rankings import build_report


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.now = "2026-12-26T08:15:00+08:00"
        self.old = Snapshot(
            captured_at="2026-12-19T08:15:00+08:00",
            repositories=[
                RepositorySnapshot(full_name="org/a", url="https://github.com/org/a", stars=100, forks=10),
                RepositorySnapshot(full_name="org/b", url="https://github.com/org/b", stars=200, forks=20),
            ],
        )
        self.current = Snapshot(
            captured_at=self.now,
            repositories=[
                RepositorySnapshot(full_name="org/a", url="https://github.com/org/a", stars=180, forks=20, description="A"),
                RepositorySnapshot(full_name="org/b", url="https://github.com/org/b", stars=240, forks=40, description="B"),
                RepositorySnapshot(full_name="org/fork", url="https://github.com/org/fork", stars=999, forks=999, is_fork=True),
            ],
            coverage={"source": "test"},
        )

    def test_heat_uses_period_star_delta_and_filters_forks(self):
        report = build_report(Period.WEEKLY, Board.HEAT, self.current, self.old)
        self.assertEqual([entry.repository for entry in report.entries], ["org/a", "org/b"])
        self.assertEqual(report.entries[0].star_delta, 80)
        self.assertTrue(report.entries[0].data_complete)

    def test_initial_snapshot_marks_delta_incomplete(self):
        report = build_report(Period.DAILY, Board.HEAT, self.current, None)
        self.assertIsNone(report.entries[0].star_delta)
        self.assertFalse(report.entries[0].data_complete)

    def test_popularity_and_fork_boards(self):
        popularity = build_report(Period.DAILY, Board.POPULARITY, self.current, self.old)
        forks = build_report(Period.DAILY, Board.FORKS, self.current, self.old)
        self.assertEqual(popularity.entries[0].repository, "org/b")
        self.assertEqual(forks.entries[0].repository, "org/b")

    def test_report_contains_bilingual_summary_shape(self):
        report = build_report(Period.DAILY, Board.HEAT, self.current, self.old)
        self.assertIn("zh", report.entries[0].summary)
        self.assertIn("en", report.entries[0].summary)
        self.assertEqual(report.ranking["primaryMetric"], "period star delta")
