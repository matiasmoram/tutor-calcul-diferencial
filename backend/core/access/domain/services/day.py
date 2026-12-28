from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

COURSE_TIME = ZoneInfo("Europe/Madrid")


def day_of(at: float) -> tuple[float, float]:
    """When the course's day that `at` belongs to starts and ends. Two days a year have 23 or 25 hours."""
    midnight = datetime.fromtimestamp(at, COURSE_TIME).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.timestamp(), (midnight + timedelta(days=1)).timestamp()
