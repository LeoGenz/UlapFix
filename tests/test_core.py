import json
import subprocess

import pytest

from ulapfix import coords, find, scan, sun
from ulapfix.cli import detect
from ulapfix.clues import classify
from ulapfix.core import UlapError, case_dir

TOKYO = (35.6586, 139.7454)


def test_detect(photo):
    assert detect(str(photo)) == "scan"
    assert detect("https://example.com/a.jpg") == "url"
    assert detect("35.6586, 139.7454") == "pin"
    assert detect("-33.8568, 151.2153") == "pin"
    with pytest.raises(UlapError):
        detect("nonsense")


@pytest.mark.parametrize("text", [
    "35.6586, 139.7454",
    "35.6586N 139.7454E",
    "E139.7454 N35.6586",
    "35°39'30.96\"N 139°44'43.44\"E",
    "35°39.516'N, 139°44.724'E",
])
def test_parse_formats(text):
    assert coords.parse_coords(text) == pytest.approx(TOKYO, abs=1e-4)


def test_round_trips():
    values = dict(coords.formats(*TOKYO))
    for key in ("DMS", "DDM", "UTM", "Plus Code"):
        assert coords.parse_coords(values[key]) == pytest.approx(TOKYO, abs=1e-4)


@pytest.mark.parametrize("text", ["91, 0", "0, 181", "10 70', 20", "hello"])
def test_bad_coords(text):
    with pytest.raises(UlapError):
        coords.parse_coords(text)


def test_geometry():
    end = coords.destination(TOKYO, 1000, 90)
    assert coords.haversine(TOKYO, end) == pytest.approx(1000, abs=0.1)
    assert coords.bearing(TOKYO, end) == pytest.approx(90, abs=0.1)
    a, b, target = (14.60, 120.98), (14.60, 121.02), (14.62, 121.00)
    hit = coords.triangulate(a, coords.bearing(a, target), b, coords.bearing(b, target))
    assert hit == pytest.approx(target, abs=1e-5)
    with pytest.raises(UlapError):
        coords.triangulate(a, 225, b, 135)


def test_flag_template():
    assert coords.format_flag("flag{{lat:.4f},{lon:.4f}}", *TOKYO) == "flag{35.6586,139.7454}"


def test_gps_and_scan(photo):
    assert scan.gps_decimal((33, 30, 0), "S") == -33.5
    result = scan.scan(photo, use_strings=True)
    assert (result.markers[0].lat, result.markers[0].lon) == pytest.approx(TOKYO, abs=1e-4)
    assert "Flag match: RAIJIN{hidden_in_tail}" in result.clues
    assert ("Make", "TestCam") in result.facts


def test_exiftool_is_called_safely(monkeypatch, photo):
    seen = {}

    def fake(args, **kwargs):
        seen.update(kwargs, args=args)
        return subprocess.CompletedProcess(args, 0, json.dumps([{"Software": "x"}]), "")

    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/exiftool")
    monkeypatch.setattr(subprocess, "run", fake)
    assert scan.run_exiftool(photo) == {"Software": "x"}
    assert seen["shell"] is False and seen["args"][-1] == str(photo)


def test_broken_file(tmp_path):
    path = tmp_path / "broken.jpg"
    path.write_bytes(b"\xff\xd8\xff garbage")
    assert any("Not a readable image" in w for w in scan.scan(path).warnings)


def test_clues():
    text = "Привет ramen.jp +81 3 1234 5678 ₱100 〒105-0011 14.5995, 120.9842"
    found = " | ".join(classify(text))
    for expected in ("Cyrillic", "Japan", "+81", "Philippine", "postcode", "14.5995"):
        assert expected in found


def test_query():
    query = find.build_query("area(id:1)->.a;", ["cafe", "shop=bakery"], 120, 5)
    assert 'nwr["amenity"="cafe"](area.a)->.m;' in query
    assert 'nwr["shop"="bakery"](around.m:120)->.n1;' in query
    assert "nwr.m(around.n1:120)->.m;" in query and ".m out center 5;" in query
    for bad in ('a="b"]; out', "unknownthing"):
        with pytest.raises(UlapError):
            find.tag_filter(bad)


def test_preview_sends_nothing():
    result = find.find("Tokyo", ["cafe"], preview=True)
    assert "geocodeArea:Tokyo" in result.details["query"]
    assert result.links[0][1].startswith("https://overpass-turbo.eu/?Q=")


class Reply:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_find_dedupes_and_caches(monkeypatch):
    calls = []
    element = {"type": "node", "id": 1, "lat": 1.0, "lon": 2.0, "tags": {"name": "A"}}
    geo = [{"osm_type": "relation", "osm_id": "5"}]
    monkeypatch.setattr("requests.get", lambda *a, **k: Reply(geo))

    def post(url, **kwargs):
        calls.append(kwargs["timeout"])
        return Reply({"elements": [element, {**element, "id": 2}]})

    monkeypatch.setattr("requests.post", post)
    for _ in range(2):
        assert len(find.find("Town", ["cafe"]).markers) == 1
    assert calls == [75]


def test_sun_forward_and_reverse():
    when = sun.parse_time("2026-03-20T03:00:00+00:00")
    azimuth, elevation = sun.position(14.6, 121.0, when)
    assert elevation > 60
    shadow = (azimuth + 180) % 360
    by_time = sun.sun(14.6, 121.0, day="2026-03-20", shadow=shadow, tol=2)
    assert by_time.facts
    region = sun.sun(time="2026-03-20T03:00Z", shadow=shadow, tol=3, step=10)
    assert region.markers
    with pytest.raises(UlapError):
        sun.parse_time("2026-03-20T03:00")


@pytest.mark.parametrize("name", ["../x", "/etc", "a/b", "..", ""])
def test_case_traversal(name):
    with pytest.raises(UlapError):
        case_dir(name)


def test_binary_noise_is_not_a_flag():
    data = "pc{�h=.J} ׍ ab{éééé} ok{real_flag}".encode()
    assert scan.scan_strings(data, None)[0] == ["ok{real_flag}"]
