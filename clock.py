"""The college's local time. India has no daylight saving, so a fixed offset is enough."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def now():
    return datetime.now(IST)
