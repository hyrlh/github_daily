"""Calendar period helpers using China Standard Time."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .models import Period

TIMEZONE_NAME = "Asia/Shanghai"
TIMEZONE = ZoneInfo(TIMEZONE_NAME)


def as_local(value: datetime | date | None = None) -> datetime:
    if value is None:
        return datetime.now(TIMEZONE)
    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime.combine(value, time.min, TIMEZONE)
    if value.tzinfo is None:
        return value.replace(tzinfo=TIMEZONE)
    return value.astimezone(TIMEZONE)


def period_bounds(period: Period | str, at: datetime | date | None = None) -> tuple[datetime, datetime]:
    """Return an inclusive start and exclusive end for the local calendar period."""
    period = Period(period)
    current = as_local(at)
    day = current.date()
    if period is Period.DAILY:
        start_day = day
    elif period is Period.WEEKLY:
        start_day = day - timedelta(days=day.weekday())
    elif period is Period.MONTHLY:
        start_day = day.replace(day=1)
    else:
        start_day = day.replace(month=1, day=1)
    if period is Period.DAILY:
        end_day = start_day + timedelta(days=1)
    elif period is Period.WEEKLY:
        end_day = start_day + timedelta(days=7)
    elif period is Period.MONTHLY:
        end_day = (start_day.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        end_day = start_day.replace(year=start_day.year + 1)
    return as_local(start_day), as_local(end_day)


def period_key(period: Period | str, at: datetime | date | None = None) -> str:
    start, _ = period_bounds(period, at)
    return start.date().isoformat()


def previous_period_start(period: Period | str, at: datetime | date | None = None) -> datetime:
    start, _ = period_bounds(period, at)
    period = Period(period)
    if period is Period.DAILY:
        previous = start - timedelta(days=1)
    elif period is Period.WEEKLY:
        previous = start - timedelta(days=7)
    elif period is Period.MONTHLY:
        previous = (start.replace(day=1) - timedelta(days=1)).replace(day=1)
    else:
        previous = start.replace(year=start.year - 1)
    return previous


def format_period_label(period: Period | str, at: datetime | date | None = None) -> str:
    start, end = period_bounds(period, at)
    end_day = (end - timedelta(seconds=1)).date()
    if start.date() == end_day:
        return start.date().isoformat()
    return f"{start.date().isoformat()} – {end_day.isoformat()}"
