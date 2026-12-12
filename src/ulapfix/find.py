"""Plain-English OpenStreetMap proximity search."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from ulapfix import USER_AGENT, coords
from ulapfix.core import Marker, Result, UlapError

OVERPASS = "https://overpass-api.de/api/interpreter"
MIRROR = "https://overpass.kumi.systems/api/interpreter"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
CACHE_TTL = 24 * 3600


def _worship(religion: str) -> str:
    return f'["amenity"="place_of_worship"]["religion"~"^({religion})$"]'


def _tag(key: str, value: str) -> str:
    return f'["{key}"="{value}"]'


KEYWORDS: dict[str, str] = {
    **{k: _tag("amenity", k) for k in (
        "cafe", "restaurant", "pharmacy", "hospital", "school", "bank", "atm",
        "fountain", "parking",
    )},
    "gas_station": _tag("amenity", "fuel"),
    "hotel": _tag("tourism", "hotel"),
    "park": _tag("leisure", "park"),
    "stadium": _tag("leisure", "stadium"),
    "bridge": '["man_made"="bridge"]',
    "roundabout": _tag("junction", "roundabout"),
    "bus_stop": _tag("highway", "bus_stop"),
    "tram_stop": _tag("railway", "tram_stop"),
    "train_station": _tag("railway", "station"),
    "subway": _tag("station", "subway"),
    "airport": _tag("aeroway", "aerodrome"),
    "church": _worship("christian"),
    "mosque": _worship("muslim"),
    "temple": _worship("buddhist|hindu|shinto|taoist"),
    "tower": _tag("man_made", "tower"),
    "lighthouse": _tag("man_made", "lighthouse"),
    "statue": _tag("artwork_type", "statue"),
    "cemetery": _tag("landuse", "cemetery"),
    "beach": _tag("natural", "beach"),
    "river": _tag("waterway", "river"),
    "railway": _tag("railway", "rail"),
}


def tag_filter(clue: str) -> str:
    """Translate a keyword or a raw key=value tag to an Overpass filter."""
    word = clue.strip()
    if word.lower() in KEYWORDS:
        return KEYWORDS[word.lower()]
    if match := re.fullmatch(r'([A-Za-z0-9_:-]+)=([^"\\\[\]();]+)', word):
        return _tag(match[1], match[2])
    raise UlapError(f"Unknown clue {clue!r}. Use a keyword ({', '.join(KEYWORDS)}) or key=value.")


def build_query(area: str, clues: list[str], within: int, limit: int) -> str:
    """Anchor on the first clue and require every other clue within range of it."""
    if not clues:
        raise UlapError("Give at least one clue.")
    if within <= 0 or limit <= 0:
        raise UlapError("--within and --limit must be positive.")
    filters = [tag_filter(c) for c in clues]
    if area.startswith("bbox:"):
        head, scope = [], f"({area[5:]})"
    else:
        head, scope = [area], "(area.a)"
    lines = ["[out:json][timeout:60];", *head, f"nwr{filters[0]}{scope}->.m;"]
    for index, text in enumerate(filters[1:], 1):
        lines.append(f"nwr{text}(around.m:{within})->.n{index};")
        lines.append(f"nwr.m(around.n{index}:{within})->.m;")
    lines.append(f".m out center {limit};")
    return "\n".join(lines)


def parse_bbox(area: str) -> str | None:
    parts = area.split(",")
    if len(parts) != 4:
        return None
    try:
        south, west, north, east = (float(p) for p in parts)
    except ValueError:
        return None
    coords.check(south, west)
    coords.check(north, east)
    if south >= north:
        raise UlapError("Bounding box must be south,west,north,east.")
    return f"bbox:{south},{west},{north},{east}"


def preview_area(area: str) -> str:
    if box := parse_bbox(area):
        return box
    name = re.sub(r"[{};\n\r]", " ", area).strip()
    return f"{{{{geocodeArea:{name}}}}}->.a;"


def turbo_url(query: str) -> str:
    return f"https://overpass-turbo.eu/?Q={quote(query, safe='')}"


def cache_path(key: str) -> Path:
    root = os.environ.get("ULAPFIX_CACHE_DIR") or Path.home() / ".cache" / "ulapfix"
    return Path(root) / f"{hashlib.sha256(key.encode()).hexdigest()}.json"


def cached(key: str) -> Any | None:
    path = cache_path(key)
    try:
        if time.time() - path.stat().st_mtime < CACHE_TTL:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return None


def store(key: str, value: Any) -> None:
    path = cache_path(key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
    except OSError:
        pass  # caching is best effort


def geocode(area: str) -> str:
    """Turn a place name into an Overpass area or bounding box."""
    if box := parse_bbox(area):
        return box
    key = f"geocode:{area}"
    hits = cached(key)
    if hits is None:
        try:
            response = requests.get(
                NOMINATIM, params={"q": area, "format": "jsonv2", "limit": 1},
                headers={"User-Agent": USER_AGENT}, timeout=20,
            )
            response.raise_for_status()
            hits = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise UlapError(f"Could not look up the area: {exc}") from exc
        if hits:
            store(key, hits)
    if not hits:
        raise UlapError(f"No place found for {area!r}.")
    hit = hits[0]
    base = {"relation": 3_600_000_000, "way": 2_400_000_000}.get(hit.get("osm_type"))
    if base:
        return f"area(id:{base + int(hit['osm_id'])})->.a;"
    south, north, west, east = (float(v) for v in hit["boundingbox"])
    return f"bbox:{south},{west},{north},{east}"


def overpass(query: str) -> dict[str, Any]:
    if (hit := cached(query)) is not None:
        return hit
    endpoints = [
        os.environ.get("ULAPFIX_OVERPASS_URL") or OVERPASS,
        os.environ.get("ULAPFIX_OVERPASS_MIRROR") or MIRROR,
    ]
    error = "no response"
    for endpoint in endpoints:
        for attempt in range(2):
            try:
                response = requests.post(
                    endpoint, data={"data": query},
                    headers={"User-Agent": USER_AGENT}, timeout=75,
                )
                response.raise_for_status()
                payload = response.json()
                if "runtime error" in payload.get("remark", ""):
                    raise UlapError(f"Overpass: {payload['remark']} Try a smaller area.")
                store(query, payload)
                return payload
            except (requests.RequestException, ValueError) as exc:
                error = str(exc)
                if attempt == 0:
                    time.sleep(3)
    raise UlapError(f"Overpass query failed on both servers: {error}")


def hits_from(payload: dict[str, Any]) -> list[Marker]:
    seen: set[tuple] = set()
    markers = []
    for element in payload.get("elements", []):
        point = element.get("center", element)
        if "lat" not in point or "lon" not in point:
            continue
        name = element.get("tags", {}).get("name", f"{element.get('type')} {element.get('id')}")
        keys = {(element.get("type"), element.get("id")),
                (name, round(point["lat"], 4), round(point["lon"], 4))}
        if not keys & seen:
            markers.append(Marker(point["lat"], point["lon"], name))
        seen |= keys
    return markers


def find(
    area: str, clues: list[str], within: int = 150, limit: int = 50, preview: bool = False
) -> Result:
    result = Result(f"Find {', '.join(clues)} in {area}")
    if preview:
        query = build_query(preview_area(area), clues, within, limit)
        result.facts.append(("Overpass QL", "\n" + query))
        result.links.append(("Overpass Turbo", turbo_url(query)))
        result.details["query"] = query
        return result
    query = build_query(geocode(area), clues, within, limit)
    result.markers = hits_from(overpass(query))
    result.details["query"] = query
    result.facts.append(("Matches", f"{len(result.markers)} (within {within} m)"))
    for marker in result.markers[:15]:
        result.facts.append((marker.label, f"{marker.lat:.6f}, {marker.lon:.6f}"))
        result.links.append((f"Street View · {marker.label}",
                             coords.street_view(marker.lat, marker.lon)))
    result.links.append(("Overpass Turbo", turbo_url(query)))
    if not result.markers:
        result.warnings.append("No matches. Try a larger --within or fewer clues.")
    return result
