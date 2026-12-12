"""Interactive Folium map output."""

from __future__ import annotations

import html
from pathlib import Path

import folium
from folium.plugins import MarkerCluster

from ulapfix.core import Result

ESRI = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
TOPO = "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png"


def safe_label(text: str) -> str:
    """Escape untrusted text for HTML and for Folium's JavaScript templates."""
    escaped = html.escape(text)
    for char in "`${}\\":
        escaped = escaped.replace(char, f"&#{ord(char)};")
    return escaped


def build_map(result: Result, path: Path) -> None:
    points = [(m.lat, m.lon) for m in result.markers]
    points += [(lat, lon) for lat, lon, _ in result.rings]
    points += [p for line in result.lines for p in line]
    fmap = folium.Map(location=points[0], zoom_start=15, tiles=None)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap").add_to(fmap)
    folium.TileLayer(ESRI, attr="Esri", name="Esri Satellite", show=False).add_to(fmap)
    folium.TileLayer(TOPO, attr="OpenTopoMap", name="OpenTopoMap", show=False).add_to(fmap)
    cluster = MarkerCluster(name="Markers").add_to(fmap)
    for marker in result.markers:
        label = safe_label(f"{marker.label} ({marker.lat:.6f}, {marker.lon:.6f})")
        folium.Marker((marker.lat, marker.lon), popup=label, tooltip=label).add_to(cluster)
    for lat, lon, radius in result.rings:
        folium.Circle((lat, lon), radius=radius, popup=f"{radius:g} m", fill=False).add_to(fmap)
    for line in result.lines:
        folium.PolyLine(line, color="red").add_to(fmap)
    folium.LatLngPopup().add_to(fmap)
    folium.LayerControl().add_to(fmap)
    if len(set(points)) > 1:
        fmap.fit_bounds([
            (min(p[0] for p in points), min(p[1] for p in points)),
            (max(p[0] for p in points), max(p[1] for p in points)),
        ])
    fmap.save(str(path))
