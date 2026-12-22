"""
Días hábiles en Colombia para los plazos de la Ley 1581: excluye sábados,
domingos y festivos nacionales (incluidos los trasladados a lunes, Ley 51 de 1983).
"""
from datetime import date, timedelta
from functools import lru_cache

import holidays


@lru_cache(maxsize=16)
def _holidays(year):
    return dict(holidays.Colombia(years=year))


def holiday_name(day: date):
    """Nombre del festivo nacional, o None si no lo es."""
    name = _holidays(day.year).get(day)
    return name.replace(' (observado)', '') if name else None


def is_business_day(day: date) -> bool:
    return day.weekday() < 5 and day not in _holidays(day.year)


def add_business_days(start: date, days: int) -> date:
    """El día hábil número `days` contado desde el día siguiente a `start`."""
    if days < 1:
        raise ValueError('days debe ser positivo')
    current, counted = start, 0
    while counted < days:
        current += timedelta(days=1)
        if is_business_day(current):
            counted += 1
    return current


def business_days_left(today: date, due: date) -> int:
    """Días hábiles que faltan hasta `due` (0 = vence hoy; negativo = vencida hace N días hábiles)."""
    if due == today:
        return 0
    step = 1 if due > today else -1
    current, count = today, 0
    while current != due:
        current += timedelta(days=step)
        if is_business_day(current):
            count += 1
    return count * step
