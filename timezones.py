"""Parsing and formatting of player time zones.

A stored zone is either an IANA name ("Europe/Moscow") or a fixed offset ("UTC+03:00").
"""
import re
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Optional
from zoneinfo import ZoneInfo, available_timezones

# (zone, English city, Russian city) offered as buttons.
POPULAR = [
    ("America/Los_Angeles", "Los Angeles", "Лос-Анджелес"),
    ("America/New_York", "New York", "Нью-Йорк"),
    ("America/Sao_Paulo", "São Paulo", "Сан-Паулу"),
    ("Europe/London", "London", "Лондон"),
    ("Europe/Berlin", "Berlin", "Берлин"),
    ("Europe/Kyiv", "Kyiv", "Киев"),
    ("Europe/Moscow", "Moscow", "Москва"),
    ("Asia/Dubai", "Dubai", "Дубай"),
    ("Asia/Yekaterinburg", "Yekaterinburg", "Екатеринбург"),
    ("Asia/Omsk", "Omsk", "Омск"),
    ("Asia/Novosibirsk", "Novosibirsk", "Новосибирск"),
    ("Asia/Shanghai", "Beijing", "Пекин"),
    ("Asia/Tokyo", "Tokyo", "Токио"),
    ("Asia/Vladivostok", "Vladivostok", "Владивосток"),
    ("UTC", "UTC", "UTC"),
]

_OFFSET = re.compile(r"^(?:utc|gmt)?\s*([+-])\s*(\d{1,2})(?::?([0-5]\d))?$", re.IGNORECASE)

# City or full zone name (lower case) -> IANA name.
_NAMES = {}
for _zone in sorted(available_timezones()):
    _NAMES[_zone.lower()] = _zone
    if "/" in _zone and not _zone.startswith(("Etc/", "posix/", "right/")):
        _NAMES.setdefault(_zone.rsplit("/", 1)[1].replace("_", " ").lower(), _zone)
for _zone, _en, _ru in POPULAR:
    _NAMES[_en.lower()] = _NAMES[_ru.lower()] = _zone
_NAMES.update({
    "питер": "Europe/Moscow", "санкт-петербург": "Europe/Moscow", "минск": "Europe/Minsk",
    "алматы": "Asia/Almaty", "астана": "Asia/Almaty", "ташкент": "Asia/Tashkent",
    "тбилиси": "Asia/Tbilisi", "баку": "Asia/Baku", "ереван": "Asia/Yerevan",
    "красноярск": "Asia/Krasnoyarsk", "иркутск": "Asia/Irkutsk", "самара": "Europe/Samara",
    "калининград": "Europe/Kaliningrad", "кiев": "Europe/Kyiv", "київ": "Europe/Kyiv",
})


def parse_zone(text: str) -> Optional[str]:
    """Turn a city, IANA name or UTC offset typed by a player into a stored zone."""
    text = " ".join(text.split())
    match = _OFFSET.match(text)
    if match:
        sign, hours, minutes = match.group(1), int(match.group(2)), int(match.group(3) or 0)
        total = (hours * 60 + minutes) * (-1 if sign == "-" else 1)
        if not -12 * 60 <= total <= 14 * 60:
            return None
        return f"UTC{sign}{hours:02d}:{minutes:02d}"
    if text.lower() in ("utc", "gmt"):
        return "UTC"
    return _NAMES.get(text.lower())


def get_zone(stored: Optional[str]) -> tzinfo:
    """tzinfo for a stored zone; UTC when unset or no longer known."""
    if not stored or stored == "UTC":
        return timezone.utc
    match = _OFFSET.match(stored)
    if match:
        sign = -1 if match.group(1) == "-" else 1
        return timezone(sign * timedelta(hours=int(match.group(2)), minutes=int(match.group(3) or 0)))
    try:
        return ZoneInfo(stored)
    except (KeyError, ValueError):
        return timezone.utc


def utc_offset(stored: Optional[str]) -> str:
    """Current offset of a zone, e.g. "UTC+3" or "UTC+5:30"."""
    total = int(datetime.now(get_zone(stored)).utcoffset().total_seconds()) // 60
    hours, minutes = divmod(abs(total), 60)
    return f"UTC{'-' if total < 0 else '+'}{hours}" + (f":{minutes:02d}" if minutes else "")


def local_date(stored: Optional[str], now: float) -> date:
    return datetime.fromtimestamp(now, get_zone(stored)).date()


def seconds_until_day_after(day: date, stored: Optional[str], now: float) -> int:
    """Seconds until 00:00 local time at the end of `day`."""
    midnight = datetime.combine(day + timedelta(days=1), time(), tzinfo=get_zone(stored))
    return max(0, int(midnight.timestamp() - now))
