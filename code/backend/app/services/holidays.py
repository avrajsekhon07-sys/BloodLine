"""Major Indian public holidays and festivals, used as a calendar feature by the XGBoost forecaster.

A small hard-coded list is enough for a short-term demand model: fixed-date national holidays repeat
every year, and the main movable festivals are listed for 2024-2028. Dates of movable festivals
follow the usual national calendars; regional observance can differ by a day. Dates outside the
listed years fall back to the fixed-date holidays only.
"""
import datetime as dt

# (month, day) of fixed-date national holidays and widely observed days.
FIXED = {
    (1, 1),    # New Year's Day
    (1, 26),   # Republic Day
    (8, 15),   # Independence Day
    (10, 2),   # Gandhi Jayanti
    (12, 25),  # Christmas
}

# Movable festivals: Holi, Eid al-Fitr, Ganesh Chaturthi, Dussehra, Diwali.
MOVABLE = {
    2024: ["2024-03-25", "2024-04-11", "2024-09-07", "2024-10-12", "2024-11-01"],
    2025: ["2025-03-14", "2025-03-31", "2025-08-27", "2025-10-02", "2025-10-20"],
    2026: ["2026-03-04", "2026-03-21", "2026-09-14", "2026-10-20", "2026-11-08"],
    2027: ["2027-03-22", "2027-03-10", "2027-09-04", "2027-10-09", "2027-10-29"],
    2028: ["2028-03-11", "2028-02-27", "2028-08-23", "2028-09-27", "2028-10-17"],
}
_MOVABLE_DATES = {dt.date.fromisoformat(d) for days in MOVABLE.values() for d in days}

# Trauma and transfusion demand tends to rise around festivals (travel, road accidents), so the
# flag covers the day itself and one day either side.
WINDOW_DAYS = 1


def is_holiday(day) -> bool:
    """True if `day` (date, datetime or pandas Timestamp) is within WINDOW_DAYS of a listed holiday."""
    d = day.date() if hasattr(day, "date") and callable(day.date) else day
    for k in range(-WINDOW_DAYS, WINDOW_DAYS + 1):
        x = d + dt.timedelta(days=k)
        if (x.month, x.day) in FIXED or x in _MOVABLE_DATES:
            return True
    return False
