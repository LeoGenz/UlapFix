"""Coordinate parsing, conversion, geometry and pivot links."""

from __future__ import annotations

import math
import re
from urllib.parse import quote

from openlocationcode import openlocationcode as olc
from pyproj import Transformer

from ulapfix.core import Marker, Result, UlapError

EARTH_RADIUS = 6_371_008.8
_ANGLE = (
    r"(?P<{p}pre>[NSEW])?\s*(?P<{p}deg>[+-]?\d{{1,3}}(?:\.\d+)?)\s*[°d]?\s*"
    r"(?:(?P<{p}min>\d{{1,2}}(?:\.\d+)?)\s*['′m]\s*)?"
    r"(?:(?P<{p}sec>\d{{1,2}}(?:\.\d+)?)\s*(?:[\"″s]|'')\s*)?(?P<{p}post>[NSEW])?"
)
PAIR = re.compile(
    r"\s*" + _ANGLE.format(p="a") + r"(?:\s*[,;]\s*|\s+)" + _ANGLE.format(p="b") + r"\s*", re.I
)
UTM = re.compile(
    r"\s*(\d{1,2})\s*([C-HJ-NP-X])\s+(\d{5,7}(?:\.\d+)?)\s+(\d{1,8}(?:\.\d+)?)\s*", re.I
)


def check(lat: float, lon: float) -> tuple[float, float]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise UlapError(f"Out of range: latitude {lat}, longitude {lon}.")
    return lat, lon


def check_bearing(bearing: float) -> float:
    if not 0 <= bearing <= 360:
        raise UlapError("Bearings must be between 0 and 360 degrees.")
    return bearing


def _angle(match: re.Match[str], p: str) -> tuple[float, str]:
    pre, post = match[f"{p}pre"], match[f"{p}post"]
    hemi = (post or pre or "").upper()
    raw = match[f"{p}deg"]
    minutes, seconds = float(match[f"{p}min"] or 0), float(match[f"{p}sec"] or 0)
    if minutes >= 60 or seconds >= 60:
        raise UlapError("Minutes and seconds must be below 60.")
    value = abs(float(raw)) + minutes / 60 + seconds / 3600
    if raw.startswith("-") or hemi in ("S", "W"):
        value = -value
    return value, hemi


def parse_coords(text: str) -> tuple[float, float]:
    """Parse DD, DMS, DDM, full Plus Code, UTM or (optionally) MGRS."""
    text = text.strip()
    if olc.isValid(text) and olc.isFull(text):
        area = olc.decode(text)
        return area.latitudeCenter, area.longitudeCenter
    if match := UTM.fullmatch(text):
        zone, band = int(match[1]), match[2].upper()
        if not 1 <= zone <= 60:
            raise UlapError("UTM zone must be 1-60.")
        epsg = (32600 if band >= "N" else 32700) + zone
        to_wgs = Transformer.from_crs(epsg, 4326, always_xy=True)
        lon, lat = to_wgs.transform(float(match[3]), float(match[4]))
        return check(lat, lon)
    if match := PAIR.fullmatch(text):
        first, first_h = _angle(match, "a")
        second, second_h = _angle(match, "b")
        if first_h in ("E", "W") or second_h in ("N", "S"):
            first, second = second, first
        return check(first, second)
    if re.fullmatch(r"\d{1,2}[C-X][A-Z]{2}(\d\d){1,5}", text.replace(" ", ""), re.I):
        try:
            import mgrs
        except ImportError as exc:
            hint = 'MGRS needs an extra. In the UlapFix folder run: pip install -e ".[geo]"'
            raise UlapError(hint) from exc
        lat, lon = mgrs.MGRS().toLatLon(text.replace(" ", "").upper())
        return check(lat, lon)
    raise UlapError(f"Could not read coordinates from: {text!r}")


def to_dms(value: float, positive: str, negative: str) -> str:
    total = round(abs(value) * 3600, 2)
    deg, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{int(deg)}°{int(minutes):02d}'{seconds:05.2f}\"{positive if value >= 0 else negative}"


def to_ddm(value: float, positive: str, negative: str) -> str:
    deg, minutes = divmod(round(abs(value) * 60, 5), 60)
    return f"{int(deg)}°{minutes:08.5f}'{positive if value >= 0 else negative}"


def to_utm(lat: float, lon: float) -> str | None:
    if not -80 <= lat <= 84:
        return None
    zone = min(int((lon + 180) // 6) + 1, 60)
    if 56 <= lat < 64 and 3 <= lon < 12:
        zone = 32
    if lat >= 72 and 0 <= lon < 42:
        zone = 31 if lon < 9 else 33 if lon < 21 else 35 if lon < 33 else 37
    band = "CDEFGHJKLMNPQRSTUVWX"[min(int((lat + 80) // 8), 19)]
    epsg = (32600 if lat >= 0 else 32700) + zone
    east, north = Transformer.from_crs(4326, epsg, always_xy=True).transform(lon, lat)
    return f"{zone}{band} {east:.0f} {north:.0f}"


def to_mgrs(lat: float, lon: float) -> str | None:
    try:
        import mgrs
    except ImportError:
        return None
    return mgrs.MGRS().toMGRS(lat, lon)


def formats(lat: float, lon: float) -> list[tuple[str, str]]:
    rows = [
        ("DD", f"{lat:.6f}, {lon:.6f}"),
        ("DMS", f"{to_dms(lat, 'N', 'S')} {to_dms(lon, 'E', 'W')}"),
        ("DDM", f"{to_ddm(lat, 'N', 'S')} {to_ddm(lon, 'E', 'W')}"),
        ("UTM", to_utm(lat, lon)),
        ("Plus Code", olc.encode(lat, lon, 11)),
        ("MGRS", to_mgrs(lat, lon)),
    ]
    return [(name, value) for name, value in rows if value]


def street_view(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lon:.6f}"


def pivot_links(lat: float, lon: float) -> list[tuple[str, str]]:
    a, o = f"{lat:.6f}", f"{lon:.6f}"
    return [
        ("Google Maps", f"https://www.google.com/maps/search/?api=1&query={a},{o}"),
        ("Street View", street_view(lat, lon)),
        ("Mapillary", f"https://www.mapillary.com/app/?lat={a}&lng={o}&z=17"),
        ("KartaView", f"https://kartaview.org/map/@{a},{o},17z"),
        ("Google Earth", f"https://earth.google.com/web/@{a},{o},0a,800d,35y,0h,0t,0r"),
        ("OpenStreetMap", f"https://www.openstreetmap.org/?mlat={a}&mlon={o}#map=17/{a}/{o}"),
        ("Bing Maps", f"https://www.bing.com/maps?cp={a}~{o}&lvl=17"),
        ("PeakVisor", f"https://peakvisor.com/panorama.html?lat={a}&lng={o}"),
        ("SunCalc", f"https://www.suncalc.org/#/{quote(a)},{quote(o)},17"),
    ]


def haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2
    h += math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS * math.asin(min(1.0, math.sqrt(h)))


def bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2)
    x -= math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return math.degrees(math.atan2(y, x)) % 360


def destination(point: tuple[float, float], distance: float, brg: float) -> tuple[float, float]:
    lat1, lon1, theta = map(math.radians, (*point, brg))
    delta = distance / EARTH_RADIUS
    lat2 = math.asin(
        math.sin(lat1) * math.cos(delta) + math.cos(lat1) * math.sin(delta) * math.cos(theta)
    )
    lon2 = lon1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(lat1),
        math.cos(delta) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180


def _vector(lat: float, lon: float) -> tuple[float, float, float]:
    p, q = math.radians(lat), math.radians(lon)
    return math.cos(p) * math.cos(q), math.cos(p) * math.sin(q), math.sin(p)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def triangulate(
    p1: tuple[float, float], brg1: float, p2: tuple[float, float], brg2: float
) -> tuple[float, float]:
    """Intersect two great-circle sight lines, only in the forward direction."""
    normals, rays = [], []
    for point, brg in ((p1, brg1), (p2, brg2)):
        origin = _vector(*point)
        ahead = _vector(*destination(point, 1000, brg))
        normals.append(_cross(origin, ahead))
        rays.append((origin, ahead))
    line = _cross(*normals)
    norm = math.sqrt(_dot(line, line))
    if norm < 1e-12:
        raise UlapError("Those bearings lie on the same line; they do not cross at one point.")
    for sign in (1, -1):
        x = tuple(sign * v / norm for v in line)
        forward = all(
            _dot(_cross(origin, x), _cross(origin, ahead)) > 0 and _dot(origin, x) > 0
            for origin, ahead in rays
        )
        if forward:
            return math.degrees(math.asin(x[2])), math.degrees(math.atan2(x[1], x[0]))
    raise UlapError("The two sight lines do not intersect ahead of both observers.")


def format_flag(template: str, lat: float, lon: float) -> str:
    """Fill {lat}, {lon}, {pluscode} and {mgrs}; every other brace stays literal."""
    values = {
        "lat": lat, "lon": lon,
        "pluscode": olc.encode(lat, lon, 11), "mgrs": to_mgrs(lat, lon),
    }

    def replace(match: re.Match[str]) -> str:
        try:
            return format(values[match[1]] or "", match[2] or "")
        except ValueError as exc:
            raise UlapError(f"Bad number format in flag template: {match[0]}") from exc

    return re.sub(r"\{(lat|lon|pluscode|mgrs)(?::([^{}]*))?\}", replace, template)


def _numbers(text: str, count: int, usage: str) -> list[float]:
    try:
        values = [float(v) for v in text.split(",")]
    except ValueError as exc:
        raise UlapError(f"Expected {usage}, got {text!r}.") from exc
    if len(values) != count:
        raise UlapError(f"Expected {usage}, got {text!r}.")
    return values


def pin(
    coords: str | None = None,
    to: str | None = None,
    project: tuple[float, float] | None = None,
    sightings: tuple[str, str] | None = None,
    rings: list[str] | None = None,
    flag: str | None = None,
) -> Result:
    result = Result("Pin")
    start = parse_coords(coords) if coords else None
    best = start
    if start:
        result.markers.append(Marker(*start, "Start"))
    if (to or project) and not start:
        raise UlapError("--to and --project need starting coordinates.")
    if to and start:
        end = parse_coords(to)
        result.markers.append(Marker(*end, "Target"))
        result.lines.append([start, end])
        result.facts += [
            ("Distance", f"{haversine(start, end):.1f} m"),
            ("Forward bearing", f"{bearing(start, end):.2f}°"),
            ("Back bearing", f"{bearing(end, start):.2f}°"),
        ]
    if project and start:
        distance, brg = project
        if not 0 < distance <= 20_000_000:
            raise UlapError("Distance must be positive (metres).")
        best = destination(start, distance, check_bearing(brg))
        result.markers.append(Marker(*best, "Projected"))
        result.lines.append([start, best])
        result.facts.append(("Projected", f"{best[0]:.6f}, {best[1]:.6f}"))
    if sightings:
        parsed = []
        for index, text in enumerate(sightings, 1):
            lat, lon, brg = _numbers(text, 3, '"lat,lon,bearing"')
            parsed.append((check(lat, lon), check_bearing(brg)))
            result.markers.append(Marker(lat, lon, f"Observer {index}"))
        best = triangulate(*parsed[0], *parsed[1])
        result.markers.append(Marker(*best, "Intersection"))
        for point, brg in parsed:
            reach = haversine(point, best) * 1.2
            result.lines.append([point, destination(point, reach, brg)])
        result.facts.append(("Intersection", f"{best[0]:.6f}, {best[1]:.6f}"))
    for text in rings or []:
        lat, lon, radius = _numbers(text, 3, '"lat,lon,radius_m"')
        check(lat, lon)
        if not 0 < radius <= 20_000_000:
            raise UlapError("Ring radius must be positive (metres).")
        result.rings.append((lat, lon, radius))
        best = best or (lat, lon)
    if not best:
        raise UlapError("Give coordinates, --triangulate or --ring.")
    result.facts = formats(*best) + result.facts
    if flag:
        result.facts.insert(0, ("Flag", format_flag(flag, *best)))
    result.links = pivot_links(*best)
    return result
