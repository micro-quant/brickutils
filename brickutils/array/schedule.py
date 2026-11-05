import pandas as pd
import datetime as dt

# The same brick lives in brickutils (array/schedule.py) and in examples (utils/array/schedule.py),
# and the two libraries can't import each other: keep both copies, and their tests, identical.

UNITS = ('s', 'min', 'h', 'D', 'W', 'M')
UNIT_ALIASES = {'S': 's', 'T': 'min', 'H': 'h', 'd': 'D'}


def format_frequency_unit(frequency_unit: str) -> str:
    if frequency_unit is None:
        return 'D'
    unit = UNIT_ALIASES.get(frequency_unit, frequency_unit)
    if unit not in UNITS:
        raise ValueError("frequency_unit must be one of %s, got %r" % (", ".join(UNITS), frequency_unit))
    return unit


def positive_int(value, name: str) -> int:
    try:
        valid = int(value) == value and value >= 1
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise ValueError("%s must be a whole number of at least 1, got %r" % (name, value))
    return int(value)


def to_utc(timestamp) -> pd.Timestamp:
    '''Reads a date, datetime or string as a UTC pd.Timestamp; a time without a time zone is taken as UTC.'''
    timestamp = pd.Timestamp(timestamp)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize('UTC')
    return timestamp.tz_convert('UTC')


def align(timestamp: pd.Timestamp, frequency_unit: str) -> pd.Timestamp:
    '''Floors to the frequency unit; weekly and monthly schedules are floored to midnight.'''
    return timestamp.floor('D' if frequency_unit in ('W', 'M') else frequency_unit)


def shift(timestamp: pd.Timestamp, frequency_unit: str, n: int) -> pd.Timestamp:
    if frequency_unit == 'M':
        return timestamp + pd.DateOffset(months=n)
    if frequency_unit == 'W':
        return timestamp + pd.Timedelta(weeks=n)
    return timestamp + pd.Timedelta(n, frequency_unit)


def handle(start_timestamp:dt.datetime=None, end_timestamp:dt.datetime=None, frequency_unit:str='D', frequency_step:int=1, n_steps:int=10) -> list[pd.Timestamp]:
    '''
    Returns evenly spaced timestamps in UTC, from a start to an end.

    The timestamps are tz-aware UTC pd.Timestamps. A date, or a time without a time zone, is read
    as UTC; a time in another time zone is converted to UTC. Start and end are floored to the
    frequency unit (to midnight for weekly and monthly schedules), and the timestamps run from the
    start in steps of frequency_step units, up to and including the end. A monthly schedule keeps
    the start's day of the month, or takes the month's last day when the month is shorter.

    Args:
        start_timestamp (dt.datetime, optional): The first timestamp. When omitted, the schedule
            counts n_steps timestamps back from the end. Defaults to None.
        end_timestamp (dt.datetime, optional): The latest possible timestamp. Defaults to the
            current time in UTC.
        frequency_unit (str, optional): 's' (second), 'min' (minute), 'h' (hour), 'D' (day),
            'W' (week) or 'M' (calendar month). Defaults to 'D'.
        frequency_step (int, optional): The number of units between two timestamps, at least 1.
            Defaults to 1.
        n_steps (int, optional): The number of timestamps to return when start_timestamp is
            omitted, at least 1. Ignored when start_timestamp is given, because the schedule then
            runs from the start to the end. Defaults to 10.

    Returns:
        list[pd.Timestamp]: The timestamps, oldest first.

    Raises:
        ValueError: if the start is after the end, frequency_step is below 1, n_steps is below 1
            when there is no start, or frequency_unit isn't one of the units above.
    '''
    frequency_unit = format_frequency_unit(frequency_unit)
    frequency_step = 1 if frequency_step is None else positive_int(frequency_step, 'frequency_step')
    if end_timestamp is None:
        end = pd.Timestamp.now(tz='UTC')
    else:
        end = to_utc(end_timestamp)
    end = align(end, frequency_unit)

    if start_timestamp is None:
        n_steps = positive_int(n_steps, 'n_steps')
        return [shift(end, frequency_unit, -frequency_step * k) for k in reversed(range(n_steps))]

    start = align(to_utc(start_timestamp), frequency_unit)
    if start > end:
        raise ValueError("start timestamp %s is after end timestamp %s" % (start, end))
    timestamps = []
    k = 0
    timestamp = start
    while timestamp <= end:
        timestamps.append(timestamp)
        k += 1
        timestamp = shift(start, frequency_unit, frequency_step * k)
    return timestamps


input_fixtures = dict(
    start_timestamp=dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc),
    end_timestamp=dt.datetime(2024, 3, 31, tzinfo=dt.timezone.utc),
    frequency_unit='W',
    frequency_step=2,
    n_steps=10,
)
