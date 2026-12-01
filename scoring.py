from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from models import Bet, Race

LISBON_TZ = ZoneInfo("Europe/Lisbon")


def now_lisbon() -> datetime:
    return datetime.now(timezone.utc).astimezone(LISBON_TZ)


def race_day_midnight_lisbon(race: Race) -> datetime:
    """Devolve 00:00:00 do dia da corrida no fuso horário Europe/Lisbon."""
    race_local = race.race_start_utc.astimezone(LISBON_TZ)
    return datetime.combine(race_local.date(), time.min, tzinfo=LISBON_TZ)


def is_revealed(race: Race, reference_time: datetime | None = None) -> bool:
    """As apostas só ficam visíveis a partir das 00:00 do dia da corrida (Europe/Lisbon)."""
    current = reference_time or now_lisbon()
    return current >= race_day_midnight_lisbon(race)


def is_submission_late(race: Race, submitted_utc: datetime) -> bool:
    """Considera atraso qualquer submissão a partir das 00:00 do dia da corrida."""
    submitted_local = submitted_utc.astimezone(LISBON_TZ)
    return submitted_local >= race_day_midnight_lisbon(race)


def calculate_raw_points(bet: Bet, race: Race) -> int:
    """P1=5, P5=3, P10=2, Último classificado=1."""
    if not all([race.p1_official, race.p5_official, race.p10_official, race.last_classified_official]):
        raise ValueError("Resultados oficiais da corrida ainda não estão completos.")

    points = 0
    if bet.p1_pick.strip().upper() == race.p1_official.strip().upper():
        points += 5
    if bet.p5_pick.strip().upper() == race.p5_official.strip().upper():
        points += 3
    if bet.p10_pick.strip().upper() == race.p10_official.strip().upper():
        points += 2
    if bet.last_classified_pick.strip().upper() == race.last_classified_official.strip().upper():
        points += 1
    return points


def compute_late_penalties_for_season(season_bets_ordered: list[Bet]) -> None:
    """
    Recebe todas as apostas de um utilizador numa época, ordenadas cronologicamente
    por corrida/submissão, e atribui penalização incremental (-1, -2, -3...).
    """
    violation_count = 0
    for bet in season_bets_ordered:
        if bet.is_late:
            violation_count += 1
            bet.penalty_applied = -violation_count
        else:
            bet.penalty_applied = 0
