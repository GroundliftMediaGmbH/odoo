import unittest
from datetime import datetime, timezone, timedelta
from ..models.period import expiry

UTC = timezone.utc

class TestPeriod(unittest.TestCase):
    def test_calendar_daily(self):
        self.assertEqual(expiry('daily', datetime(2026, 12, 6, 13, tzinfo=UTC)), datetime(2026, 12, 6, 23, tzinfo=UTC))
    def test_sunday(self):
        self.assertEqual(expiry('weekly', datetime(2026, 12, 6, 13, tzinfo=UTC)), datetime(2026, 12, 6, 23, tzinfo=UTC))
    def test_monday(self):
        self.assertEqual(expiry('weekly', datetime(2026, 12, 7, 9, tzinfo=UTC)), datetime(2026, 12, 13, 23, tzinfo=UTC))
    def test_spring_dst(self):
        start = datetime(2026, 3, 28, 23, tzinfo=UTC)
        self.assertEqual(expiry('daily', start) - start, timedelta(hours=23))
    def test_autumn_dst(self):
        start = datetime(2026, 10, 24, 22, tzinfo=UTC)
        self.assertEqual(expiry('daily', start) - start, timedelta(hours=25))
    def test_rolling(self):
        start = datetime(2026, 3, 28, 23, tzinfo=UTC)
        self.assertEqual(expiry('24h', start)-start, timedelta(hours=24))
        self.assertEqual(expiry('7d', start)-start, timedelta(days=7))
    def test_naive_utc(self):
        self.assertEqual(expiry('daily', datetime(2026, 12, 6, 13)), datetime(2026, 12, 6, 23, tzinfo=UTC))
