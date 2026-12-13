# UlapFix user guide

UlapFix is an open-source Python command line tool for **CTF OSINT and geolocation (GEOINT)**
challenges, made by **UL4P**.

**Contents:** [Install](#install) · [Quick start](#quick-start) · [Which command?](#which-command-do-i-need) ·
[scan](#scan) · [find](#find) · [sun](#sun) · [pin](#pin) · [Output and saving](#output-and-saving) ·
[Settings](#settings) · [Troubleshooting](#troubleshooting) · [FAQ](#faq)

## Install

You need Python 3.11 or newer.

The quickest way is from PyPI:

```bash
pip install ulapfix            # or: pipx install ulapfix
pip install "ulapfix[ocr,geo]"  # with the optional extras
```

To update, run `pip install -U ulapfix` (or `pipx upgrade ulapfix`).

### From source

For development or unreleased changes, you also need Git.

```bash
git clone https://github.com/LeoGenz/UlapFix
cd UlapFix
```

Linux or macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
```

Optional extras, run from the `UlapFix` folder:

| Command | Adds |
|---|---|
| `pip install -e ".[ocr]"` | Text reading from images (also needs the Tesseract program) |
| `pip install -e ".[geo]"` | MGRS coordinates |
| `pip install -e ".[dev]"` | Tests and linting |

Optional programs on Kali or Debian:

```bash
sudo apt install libimage-exiftool-perl tesseract-ocr
```

**Update a source install:** `git pull`, then `pip install -e .` again.
**Missing extra?** Installed from PyPI: `pip install "ulapfix[ocr,geo]"`.
With pipx: `pipx install --force "ulapfix[ocr,geo]"`.

**Uninstall:** `pip uninstall ulapfix`.

## Quick start

```bash
ulapfix                        # numbered menu
ulapfix clue.jpg               # scan an image
ulapfix "35.6586, 139.7454"    # convert coordinates and get map links
ulapfix --help                 # list commands
ulapfix pin --help             # options for one command
```

Quote coordinates and paths that contain spaces.

## Which command do I need?

| I have... | Use |
|---|---|
| An image file | `ulapfix scan clue.jpg --strings --ocr` |
| An image URL | `ulapfix https://example.com/clue.jpg` (prints reverse image search links) |
| Landmarks near each other | `ulapfix find "Tokyo" cafe fountain` |
| A shadow, or a place and time | `ulapfix sun` |
| Coordinates to convert or format as a flag | `ulapfix pin` |
| Two compass sightings of one object | `ulapfix pin --triangulate` |

## scan

```bash
ulapfix scan clue.jpg
ulapfix scan clue.jpg --ocr --thumb --strings --save case1
ulapfix scan clue.jpg --flag-regex 'nite\{[^}]+\}'
```

| Option | What it does |
|---|---|
| `--ocr` | Reads text and looks for scripts, domains, phone codes, currencies and postcodes |
| `--thumb` | Extracts the embedded JPEG thumbnail (add `--save` to write it) |
| `--strings` | Searches the file for flags, URLs and coordinate text |
| `--flag-regex` | Uses your own flag pattern (turns on `--strings`) |

It reads EXIF, XMP and IPTC data, and shows GPS coordinates and a map when they exist.
Screenshots and many social media images have **no GPS data**, so use the reverse image links.
UlapFix does not recognise places from the picture itself.

## find

Searches OpenStreetMap for places where several landmarks are close together.

```bash
ulapfix find "Tokyo" cafe train_station fountain --within 120
ulapfix find "Cebu City" pharmacy bank shop=bakery --limit 20
ulapfix find "Tokyo" cafe fountain --preview
ulapfix find "14.55,120.97,14.62,121.02" church school
```

- The **first** clue is the anchor: every other clue must be within `--within` metres of it
  (default 150).
- The area is a place name or a box written as `south,west,north,east`.
- Clues are [keywords](../README.md#find-keywords) or OSM `key=value` tags, such as
  `addr:housenumber=480`.
- `--preview` prints the query and an Overpass Turbo link without sending anything.
- OpenStreetMap is incomplete, so no match does not prove a place is wrong.

## sun

Place and time to shadow:

```bash
ulapfix sun --lat 14.5995 --lon 120.9842 --time 2026-06-21T15:00+08:00
```

Shadow to time of day:

```bash
ulapfix sun --lat 14.5995 --lon 120.9842 --date 2026-06-21 --utc-offset 8 --shadow 109 --ratio 0.96
```

Shadow to possible region:

```bash
ulapfix sun --time 2026-06-21T07:00Z --shadow 109 --ratio 0.96
```

- `--shadow` is the compass direction the shadow **points to** (0 north, 90 east).
- `--ratio` is shadow length divided by object height.
- `--tol` (degrees, default 5) and `--ratio-tol` (default 0.1) widen the match.
- `--step` sets the region grid spacing (default 5 degrees).
- `--time` must include `Z` or an offset.

## pin

```bash
ulapfix pin "35.6586, 139.7454"
ulapfix pin "35.6586, 139.7454" --flag 'nite{{lat:.4f},{lon:.4f}}'
ulapfix pin "35.6586, 139.7454" --to "34.7025, 135.4959"
ulapfix pin "35.6586, 139.7454" --project 500 90
ulapfix pin --triangulate "14.60,120.98,45" "14.60,121.02,315"
ulapfix pin --ring "14.5995,120.9842,500"
```

- **Input:** decimal degrees, DMS, DDM, UTM, full Plus Codes, and MGRS with the `geo` extra.
- `--to` gives distance and bearings. `--project` takes metres, then bearing.
- `--triangulate` takes two `lat,lon,bearing` sightings. `--ring` can be repeated.
- `--flag` fills `{lat}`, `{lon}`, `{pluscode}` and `{mgrs}`. Other braces stay as typed.
  Check the challenge for the required number of decimals.

## Output and saving

Every command accepts:

| Option | What it does |
|---|---|
| `--open` | Opens the map, or the first links, in your browser |
| `--save NAME` | Writes to `cases/NAME/` |
| `--json` | Prints JSON for scripts |
| `--no-banner` | Hides the header |
| `--verbose` | Shows raw metadata and queries |

Without `--save`, `map.html` is written to the current folder and replaced on the next run.
With `--save`, you get `results.json`, `summary.md` and, if there are locations, `map.html`.

## Settings

Set these as environment variables. UlapFix does not load `.env` files.

| Variable | Purpose |
|---|---|
| `ULAPFIX_OVERPASS_URL` | Main Overpass server |
| `ULAPFIX_OVERPASS_MIRROR` | Backup Overpass server |
| `ULAPFIX_CACHE_DIR` | Cache folder (default `~/.cache/ulapfix`, kept for one day) |

## Troubleshooting

| Problem | Fix |
|---|---|
| `ulapfix: command not found` | Activate the virtual environment, or run `python -m ulapfix` |
| PowerShell blocks `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate |
| `Not a file, image URL or coordinate pair` | Check the path and quote it |
| `install exiftool for deeper metadata` | Optional; install it with the command under [Install](#install) |
| `OCR needs ...` | Install the `ocr` extra and Tesseract |
| `Got unexpected extra argument` | Put quotes around coordinates, paths and flag templates |
| `No place found` | Add the country, such as `"Springfield, USA"`, or use a box |
| `Could not look up the area` or `Overpass query failed` | Check your connection, wait a minute, use a smaller area, or try `--preview` |
| The flag has the wrong number of decimals | Change `.4f` to the precision you need |
| `No time matches` | Widen `--tol`, and check `--date` and `--utc-offset` |

## FAQ

**Is it free?** Yes. It is MIT licensed and needs no API keys.

**Can it tell me where a photo was taken?** Only if the file has GPS data. Otherwise it gives
you clues, search links and tools to test your own guess.

**Does it upload my images?** No. It reads them locally. You choose whether to upload them to a
reverse image site.

**What goes over the internet?** `find` sends the area name to Nominatim and the query to
Overpass. Opening `map.html` loads map files from third-party servers.

**Does it work offline?** `scan`, `sun` and `pin` run offline; their links and map tiles need a
connection.

**Can I use it in a live CTF?** Follow that event's rules, including its rules on tools and AI.

**Can I use it to find a person?** No. It is only for authorized CTFs, OSINT education and
public-source verification.

**Where do I report a bug or ask something not covered here?**
[Open an issue](https://github.com/LeoGenz/UlapFix/issues) with the command you ran and the
error. Remove private data first.
