# 🧭 UlapFix: OSINT and geolocation tool for CTFs

**From a CTF photo or clue to coordinates, map and pivot links in one command.** By **UL4P**.

UlapFix is a free, open-source Python CLI for **CTF OSINT** and **GEOINT**: image EXIF and GPS
metadata, OCR clues, OpenStreetMap proximity search, sun and shadow chronolocation, coordinate
conversion and reverse image search links.

📖 **[Full user guide, troubleshooting and FAQ](https://github.com/LeoGenz/UlapFix/blob/main/docs/GUIDE.md)**

## Install

Needs Python 3.11 or newer.

```bash
pip install ulapfix              # extras: pip install "ulapfix[ocr,geo]"
```

On Kali or Debian, system Python blocks global installs, so use [pipx](https://pipx.pypa.io/):
`pipx install ulapfix`. To work on the code, clone the repo and run `pip install -e ".[dev]"`.

Optional, on Kali or Debian:

```bash
sudo apt install libimage-exiftool-perl tesseract-ocr
```

## Cheat sheet

```bash
ulapfix                                   # numbered interactive menu
ulapfix clue.jpg                          # auto: scan the image
ulapfix "35.6586, 139.7454"               # auto: convert, links, map.html
ulapfix https://example.com/clue.jpg      # auto: reverse image search links

ulapfix scan clue.jpg --ocr --thumb --strings --save case1
ulapfix find "Tokyo" cafe train_station fountain --within 120
ulapfix find "Tokyo" cafe fountain --preview
ulapfix sun --lat 14.5995 --lon 120.9842 --time 2026-06-21T15:00+08:00
ulapfix sun --lat 14.5995 --lon 120.9842 --date 2026-06-21 --utc-offset 8 --shadow 109 --ratio 0.96
ulapfix sun --time 2026-06-21T07:00Z --shadow 109 --ratio 0.96
ulapfix pin "35.6586, 139.7454" --flag 'flag{{lat:.4f},{lon:.4f}}'
ulapfix pin "35.6586, 139.7454" --to "34.7025, 135.4959"
ulapfix pin "35.6586, 139.7454" --project 500 90
ulapfix pin --triangulate "14.60,120.98,45" "14.60,121.02,315"
ulapfix pin --ring "14.5995,120.9842,500"
```

Every command also takes `--open`, `--save <case_name>`, `--json`, `--no-banner` and `--verbose`.
`--save` writes `results.json`, `summary.md` and, when there are locations, `map.html` to
`cases/<case_name>/`. Without it, `map.html` goes in the current folder.

## Find keywords

In `find`, every other clue must be within `--within` metres (default 150) of the **first** one.
Raw OSM tags such as `shop=bakery` also work. `--preview` sends nothing.

| Keyword | OSM tag |
|---|---|
| cafe, restaurant, pharmacy, hospital, school, bank, atm, fountain, parking | `amenity=<keyword>` |
| gas_station | `amenity=fuel` |
| church, mosque, temple | `amenity=place_of_worship` + `religion` |
| hotel | `tourism=hotel` |
| park, stadium | `leisure=<keyword>` |
| bridge, tower, lighthouse | `man_made=<keyword>` |
| roundabout | `junction=roundabout` |
| bus_stop | `highway=bus_stop` |
| tram_stop | `railway=tram_stop` |
| train_station | `railway=station` |
| subway | `station=subway` |
| airport | `aeroway=aerodrome` |
| statue | `artwork_type=statue` |
| cemetery | `landuse=cemetery` |
| beach | `natural=beach` |
| river | `waterway=river` |
| railway | `railway=rail` |

## Notes

- `find` sends your area name to Nominatim and your query to Overpass, then caches both for a day.
- Opening `map.html` loads map tiles and scripts from third-party servers.
- SunCalc links use the wall-clock time you typed; SunCalc reads it as the location's local time.
- OCR and text clues are leads to check, not proof.

## Responsible use

For authorized CTF competitions, OSINT education and public-source verification only.
Do not use it to locate, track or profile real people.

## License

MIT, © **UL4P**.
