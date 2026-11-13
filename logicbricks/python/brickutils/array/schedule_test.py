import unittest
import datetime as dt
import pandas as pd
from .schedule import handle, input_fixtures


# The same test cases run against both copies of this brick, in brickutils
# (brickutils/array/schedule_test.py) and in examples (examples/tests/test_schedule.py): keep them
# identical.

UTC = dt.timezone.utc


def utc(*args):
    '''A tz-aware UTC datetime, the way the worker delivers datetime inputs.'''
    return dt.datetime(*args, tzinfo=UTC)


def timestamps(*values):
    return [pd.Timestamp(value, tz='UTC') for value in values]


def today():
    return pd.Timestamp.now(tz='UTC').floor('D')


class TestSchedule(unittest.TestCase):

    def assert_utc(self, result):
        for timestamp in result:
            self.assertIsInstance(timestamp, pd.Timestamp)
            self.assertEqual(str(timestamp.tz), 'UTC')

    def test_daily_from_start_to_end(self):
        # start and end are floored to the day; the end is included
        result = handle(utc(2023, 9, 1, 12), utc(2023, 9, 10, 12))
        self.assertEqual(result, list(pd.date_range('2023-09-01', '2023-09-10', freq='D', tz='UTC')))
        self.assert_utc(result)

    def test_dates_and_times_without_time_zone_are_utc(self):
        expected = timestamps('2016-01-01', '2016-01-02', '2016-01-03')
        self.assertEqual(handle(dt.date(2016, 1, 1), dt.date(2016, 1, 3)), expected)
        self.assertEqual(handle(dt.datetime(2016, 1, 1), dt.datetime(2016, 1, 3)), expected)
        self.assertEqual(handle(pd.Timestamp('2016-01-01'), pd.Timestamp('2016-01-03')), expected)
        self.assertEqual(handle(utc(2016, 1, 1), utc(2016, 1, 3)), expected)

    def test_other_time_zones_are_converted_to_utc(self):
        plus_two = dt.timezone(dt.timedelta(hours=2))
        # 2023-09-02 01:00+02:00 is 2023-09-01 23:00 UTC
        result = handle(dt.datetime(2023, 9, 2, 1, tzinfo=plus_two), dt.datetime(2023, 9, 4, 1, tzinfo=plus_two))
        self.assertEqual(result, timestamps('2023-09-01', '2023-09-02', '2023-09-03'))

    def test_start_without_end_runs_to_now(self):
        before = today()
        result = handle(start_timestamp=(before - pd.Timedelta(days=9)).to_pydatetime())
        after = today()
        self.assertEqual(result[0], before - pd.Timedelta(days=9))
        self.assertIn(result[-1], (before, after))
        self.assertEqual(len(result), (result[-1] - result[0]).days + 1)
        self.assert_utc(result)

    def test_start_without_end_accepts_a_start_without_time_zone(self):
        start = dt.datetime.now(UTC).replace(tzinfo=None) - dt.timedelta(days=3)
        result = handle(start_timestamp=start)
        self.assertIn(len(result), (4, 5))
        self.assert_utc(result)

    def test_end_without_start_counts_n_steps_back(self):
        result = handle(end_timestamp=utc(2023, 1, 10, 15), n_steps=5)
        self.assertEqual(result, timestamps('2023-01-06', '2023-01-07', '2023-01-08', '2023-01-09', '2023-01-10'))

    def test_no_start_and_no_end_counts_back_from_now(self):
        before = today()
        result = handle(n_steps=3)
        after = today()
        self.assertIn(result[-1], (before, after))
        self.assertEqual(result, [result[-1] - pd.Timedelta(days=2), result[-1] - pd.Timedelta(days=1), result[-1]])
        self.assert_utc(result)

    def test_n_steps_is_ignored_with_a_start(self):
        result = handle(utc(2023, 1, 1), utc(2023, 1, 10), n_steps=3)
        self.assertEqual(len(result), 10)

    def test_hours_minutes_and_seconds(self):
        result = handle(utc(2023, 1, 1), utc(2023, 1, 10), frequency_unit='h', frequency_step=2)
        self.assertEqual(result, list(pd.date_range('2023-01-01', '2023-01-10', freq='2h', tz='UTC')))
        result = handle(utc(2023, 1, 1, 0, 0, 30), utc(2023, 1, 1, 0, 3, 10), frequency_unit='min')
        self.assertEqual(result, timestamps('2023-01-01 00:00', '2023-01-01 00:01', '2023-01-01 00:02', '2023-01-01 00:03'))
        result = handle(utc(2023, 1, 1, 0, 0, 0, 500000), utc(2023, 1, 1, 0, 1), frequency_unit='s', frequency_step=20)
        self.assertEqual(result, timestamps('2023-01-01 00:00:00', '2023-01-01 00:00:20', '2023-01-01 00:00:40', '2023-01-01 00:01:00'))

    def test_weekly(self):
        result = handle(dt.date(2016, 1, 1), dt.date(2016, 2, 1), frequency_unit='W')
        self.assertEqual(result, timestamps('2016-01-01', '2016-01-08', '2016-01-15', '2016-01-22', '2016-01-29'))

    def test_every_two_weeks_back_from_the_end(self):
        result = handle(end_timestamp=utc(2016, 2, 1, 9), frequency_unit='W', frequency_step=2, n_steps=3)
        self.assertEqual(result, timestamps('2016-01-04', '2016-01-18', '2016-02-01'))

    def test_monthly_keeps_the_day_of_the_month(self):
        result = handle(utc(2016, 1, 31), utc(2016, 5, 31), frequency_unit='M')
        self.assertEqual(result, timestamps('2016-01-31', '2016-02-29', '2016-03-31', '2016-04-30', '2016-05-31'))

    def test_monthly_back_from_the_end(self):
        result = handle(end_timestamp=utc(2016, 3, 31, 18), frequency_unit='M', n_steps=3)
        self.assertEqual(result, timestamps('2016-01-31', '2016-02-29', '2016-03-31'))

    def test_quarterly(self):
        result = handle(dt.date(2016, 1, 1), dt.date(2016, 12, 31), frequency_unit='M', frequency_step=3)
        self.assertEqual(result, timestamps('2016-01-01', '2016-04-01', '2016-07-01', '2016-10-01'))

    def test_unit_aliases_and_default_unit(self):
        start, end = utc(2023, 1, 1), utc(2023, 1, 1, 3)
        self.assertEqual(handle(start, end, frequency_unit='H'), handle(start, end, frequency_unit='h'))
        self.assertEqual(handle(start, end, frequency_unit='T'), handle(start, end, frequency_unit='min'))
        self.assertEqual(handle(utc(2023, 1, 1), utc(2023, 1, 3), frequency_unit=None), timestamps('2023-01-01', '2023-01-02', '2023-01-03'))

    def test_a_step_below_one_is_rejected(self):
        for step in (0, -1, 1.5):
            with self.assertRaisesRegex(ValueError, 'frequency_step'):
                handle(utc(2023, 1, 1), utc(2023, 1, 10), frequency_step=step)
        # without a start, a step of 0 used to loop forever
        with self.assertRaisesRegex(ValueError, 'frequency_step'):
            handle(end_timestamp=utc(2023, 1, 10), frequency_step=0)

    def test_n_steps_below_one_without_a_start_is_rejected(self):
        for n_steps in (0, -2, None):
            with self.assertRaisesRegex(ValueError, 'n_steps'):
                handle(end_timestamp=utc(2023, 1, 10), n_steps=n_steps)

    def test_an_unknown_unit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'frequency_unit'):
            handle(utc(2023, 1, 1), utc(2023, 1, 10), frequency_unit='fortnight')

    def test_a_start_after_the_end_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'after'):
            handle(utc(2023, 1, 10), utc(2023, 1, 1))

    def test_input_fixtures(self):
        result = handle(**input_fixtures)
        self.assertEqual(result, timestamps('2024-01-01', '2024-01-15', '2024-01-29', '2024-02-12', '2024-02-26', '2024-03-11', '2024-03-25'))
