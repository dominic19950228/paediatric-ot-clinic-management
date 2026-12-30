"""Sydney calendar-date boundary helpers for clinic scheduling."""

from datetime import date, datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo

_SYDNEY_TIMEZONE = ZoneInfo("Australia/Sydney")
_DATE_PATTERN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
    re.ASCII,
)


def sydney_day_bounds(
    value: str,
) -> tuple[datetime, datetime]:
    """Return the UTC boundaries for one Sydney calendar day.

    ``value`` must be a strict ASCII ``YYYY-MM-DD`` calendar date. The
    returned tuple contains timezone-aware UTC datetimes for midnight at the
    start of that day in the Australia/Sydney timezone and midnight at the
    start of the following Sydney calendar day. The interval is
    start-inclusive and end-exclusive.

    Raises ``ValueError`` when ``value`` is not a valid date in the required
    format or when either boundary cannot be represented as a UTC datetime.
    """
    if not isinstance(value, str) or _DATE_PATTERN.fullmatch(value) is None:
        raise ValueError("value must be a date string in YYYY-MM-DD format")

    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("value must be a valid calendar date") from exc

    try:
        following_day = day + timedelta(days=1)
        start_local = datetime.combine(
            day,
            time.min,
            tzinfo=_SYDNEY_TIMEZONE,
        )
        end_local = datetime.combine(
            following_day,
            time.min,
            tzinfo=_SYDNEY_TIMEZONE,
        )
        start_utc = start_local.astimezone(timezone.utc)
        end_utc = end_local.astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValueError(
            "date boundaries are outside the supported datetime range"
        ) from exc

    return start_utc, end_utc
