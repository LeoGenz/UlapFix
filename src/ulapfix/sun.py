"""Sun position and shadow chronolocation."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from astral import Observer
from astral import sun as astro

from ulapfix import coords
from ulapfix.core import Marker, Result, UlapError


def parse_time(text: str) -> datetime:
    try:
        when = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise UlapError("Use ISO-8601, e.g. 2026-06-21T12:00+08:00") from exc
    if when.tzinfo is None:
        raise UlapError("Add a time zone: Z for UTC, or an offset such as +08:00.")
    return when


def position(lat: float, lon: float, when: datetime) -> tuple[float, float]:
    """Return (azimuth, elevation) in degrees."""
    observer = Observer(lat, lon)
    return astro.azimuth(observer, when), astro.elevation(observer, when)


def angle_gap(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def suncalc(lat: float, lon: float, when: datetime) -> str:
    return f"https://www.suncalc.org/#/{lat:.5f},{lon:.5f},17/{when:%Y.%m.%d}/{when:%H:%M}/1/3"


def matches(
    lat: float, lon: float, when: datetime, shadow: float, tol: float,
    ratio: float | None, ratio_tol: float,
) -> bool:
    azimuth, elevation = position(lat, lon, when)
    if elevation <= 0 or angle_gap((azimuth + 180) % 360, shadow) > tol:
        return False
    return ratio is None or abs(1 / math.tan(math.radians(elevation)) - ratio) <= ratio_tol


def forward(lat: float, lon: float, when: datetime) -> Result:
    azimuth, elevation = position(lat, lon, when)
    result = Result("Sun: place + time")
    result.facts += [("Sun azimuth", f"{azimuth:.2f}°"), ("Sun elevation", f"{elevation:.2f}°")]
    if elevation > 0:
        result.facts += [
            ("Shadow direction", f"{(azimuth + 180) % 360:.2f}°"),
            ("Shadow of 1 m object", f"{1 / math.tan(math.radians(elevation)):.2f} m"),
        ]
    else:
        result.warnings.append("The sun is below the horizon: no sun shadow.")
    observer = Observer(lat, lon)
    for label, func in (("Sunrise", astro.sunrise), ("Solar noon", astro.noon),
                        ("Sunset", astro.sunset)):
        try:
            moment = func(observer, date=when.date(), tzinfo=when.tzinfo)
            result.facts.append((label, f"{moment:%H:%M %z}"))
        except ValueError:
            result.facts.append((label, "none on this date (polar day or night)"))
    result.links.append(("SunCalc", suncalc(lat, lon, when)))
    result.markers.append(Marker(lat, lon, "Observer"))
    return result


def sun(
    lat: float | None = None, lon: float | None = None, time: str | None = None,
    day: str | None = None, shadow: float | None = None, tol: float = 5,
    ratio: float | None = None, ratio_tol: float = 0.1, utc_offset: float = 0, step: float = 5,
) -> Result:
    if (lat is None) != (lon is None):
        raise UlapError("Give both --lat and --lon.")
    if lat is not None and lon is not None:
        coords.check(lat, lon)
    if shadow is None:
        if lat is None or lon is None or not time:
            raise UlapError("Give --lat, --lon and --time, or use --shadow.")
        return forward(lat, lon, parse_time(time))
    coords.check_bearing(shadow)
    if tol <= 0 or ratio_tol <= 0 or (ratio is not None and ratio <= 0):
        raise UlapError("Tolerances and --ratio must be positive.")

    if lat is not None and lon is not None and day:
        if not -12 <= utc_offset <= 14:
            raise UlapError("--utc-offset must be between -12 and 14.")
        try:
            chosen = date.fromisoformat(day)
        except ValueError as exc:
            raise UlapError("Use --date YYYY-MM-DD.") from exc
        zone = timezone(timedelta(hours=utc_offset))
        start = datetime(chosen.year, chosen.month, chosen.day, tzinfo=zone)
        windows: list[list[datetime]] = []
        for minute in range(0, 24 * 60, 2):
            when = start + timedelta(minutes=minute)
            if matches(lat, lon, when, shadow, tol, ratio, ratio_tol):
                if windows and when - windows[-1][1] <= timedelta(minutes=2):
                    windows[-1][1] = when
                else:
                    windows.append([when, when])
        result = Result("Sun: shadow to time")
        for first, last in windows:
            middle = first + (last - first) / 2
            result.facts.append(("Match", f"{first:%H:%M} to {last:%H:%M %z}"))
            result.links.append((f"SunCalc {middle:%H:%M}", suncalc(lat, lon, middle)))
        if not windows:
            result.warnings.append("No time matches. Widen --tol or check --date/--utc-offset.")
        else:
            result.markers.append(Marker(lat, lon, "Observer"))
        return result

    if time and lat is None:
        if not 1 <= step <= 30:
            raise UlapError("--step must be between 1 and 30 degrees.")
        when = parse_time(time)
        found = []
        for i in range(int(170 / step) + 1):
            for j in range(int(360 / step)):
                point = (-85 + i * step, -180 + j * step)
                if matches(*point, when, shadow, tol, ratio, ratio_tol):
                    found.append(point)
        result = Result("Sun: shadow to region")
        result.facts.append(("Candidate grid points", str(len(found))))
        if found:
            lats, lons = [p[0] for p in found], [p[1] for p in found]
            result.facts += [("Latitude range", f"{min(lats):g} to {max(lats):g}"),
                             ("Longitude range", f"{min(lons):g} to {max(lons):g}")]
            result.markers = [Marker(a, o, "Candidate") for a, o in found]
            for point in found[:: max(1, len(found) // 5)][:5]:
                result.links.append((f"SunCalc {point[0]:g},{point[1]:g}", suncalc(*point, when)))
            if ratio is None:
                result.warnings.append("Add --ratio to narrow the region a lot.")
        else:
            result.warnings.append("No candidates. Widen --tol or use a smaller --step.")
        return result
    raise UlapError("With --shadow, give --lat/--lon + --date, or --time alone.")
