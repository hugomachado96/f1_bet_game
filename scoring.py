from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LISBON = ZoneInfo("Europe/Lisbon")


def _as_utc(value: datetime) -> datetime:
    """Treat naive database datetimes as UTC and normalize aware values to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def race_day_midnight_lisbon(race):
    """Return midnight at the start of the race's local Lisbon calendar day."""
    race_start = _as_utc(race.race_start_utc).astimezone(LISBON)
    return datetime.combine(race_start.date(), datetime.min.time(), tzinfo=LISBON)


def now_lisbon() -> datetime:
    return datetime.now(LISBON)


def is_submission_late(race, submitted_at_utc: datetime) -> bool:
    """A submission is late at or after midnight Lisbon time on race day."""
    submitted = _as_utc(submitted_at_utc)
    deadline = race_day_midnight_lisbon(race).astimezone(timezone.utc)
    return submitted >= deadline


def is_revealed(race, now=None) -> bool:
    """Picks become visible at midnight Lisbon time on the race date."""
    current = _as_utc(now or datetime.now(timezone.utc))
    reveal_at = race_day_midnight_lisbon(race).astimezone(timezone.utc)
    return current >= reveal_at


def calculate_raw_points(bet, race) -> int:
    """Award points for each exact finishing-position prediction that matches."""
    score = 0
    scoring_fields = (
        ("p1_pick", "p1_official", 5),
        ("p5_pick", "p5_official", 3),
        ("p10_pick", "p10_official", 2),
        ("last_classified_pick", "last_classified_official", 1),
    )
    for pick_field, result_field, points in scoring_fields:
        pick = (getattr(bet, pick_field, "") or "").strip().upper()
        result = (getattr(race, result_field, "") or "").strip().upper()
        if pick and result and pick == result:
            score += points
    return score


def compute_late_penalties_for_season(bets) -> None:
    """Apply an escalating season penalty: late bets incur -1, -2, -3, ... points.

    The passed bets are expected in race/submission order. Re-running this function
    is safe because each penalty is recalculated from the current late flags.
    """
    late_number = 0
    for bet in bets:
        if bet.is_late:
            late_number += 1
            bet.penalty_applied = -late_number
        else:
            bet.penalty_applied = 0
