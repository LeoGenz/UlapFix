"""Command line interface, auto-detection and interactive menu."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Optional
from urllib.parse import urlparse

import typer
from rich.markup import escape
from rich.prompt import Prompt
from typer.core import TyperGroup

from ulapfix import coords
from ulapfix import scan as scanning
from ulapfix import sun as solar
from ulapfix.core import BANNER, Options, Result, UlapError, console, emit
from ulapfix.find import KEYWORDS, find

COMMANDS = ("scan", "find", "sun", "pin", "auto")


def detect(target: str) -> str:
    """Classify a bare target as 'url', 'scan' or 'pin'."""
    if urlparse(target).scheme.lower() in ("http", "https"):
        return "url"
    try:
        if Path(target).is_file():
            return "scan"
    except OSError:
        pass
    try:
        coords.parse_coords(target)
        return "pin"
    except UlapError as exc:
        raise UlapError(f"Not a file, image URL or coordinate pair: {target!r}") from exc


class SmartGroup(TyperGroup):
    """Route `ulapfix <target>` to the hidden auto command."""

    def parse_args(self, ctx, args):
        if args and args[0] not in COMMANDS:
            meta = {"--help", "--install-completion", "--show-completion"}
            if not meta & set(args):
                args = ["auto", *args]
        return super().parse_args(ctx, args)


app = typer.Typer(
    cls=SmartGroup, add_completion=False, pretty_exceptions_show_locals=False,
    help="CTF OSINT and geolocation helper. Run with no arguments for a menu, "
    "or pass a file, image URL or coordinates.",
)

Open = Annotated[bool, typer.Option("--open", help="Open the map or links in a browser.")]
Save = Annotated[Optional[str], typer.Option("--save", help="Save into cases/<name>/.")]
Json = Annotated[bool, typer.Option("--json", help="Print JSON.")]
NoBanner = Annotated[bool, typer.Option("--no-banner", help="Hide the header.")]
Verbose = Annotated[bool, typer.Option("--verbose", help="Show raw details.")]


def run(make: Callable[[], Result], options: Options) -> None:
    try:
        emit(make(), options)
    except (UlapError, OSError) as exc:
        console.print(f"[red]Error:[/] {escape(str(exc))}")
        raise typer.Exit(1) from exc


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        menu()


@app.command()
def scan(
    file: Annotated[str, typer.Argument(help="Image file (or image URL).")],
    ocr: Annotated[bool, typer.Option("--ocr", help="Read text with local OCR.")] = False,
    thumb: Annotated[bool, typer.Option("--thumb", help="Extract the thumbnail.")] = False,
    strings: Annotated[bool, typer.Option("--strings", help="Search embedded strings.")] = False,
    flag_regex: Annotated[Optional[str], typer.Option(help="Custom flag pattern.")] = None,
    open_: Open = False, save: Save = None, as_json: Json = False,
    no_banner: NoBanner = False, verbose: Verbose = False,
) -> None:
    """Extract metadata, GPS and clues from an image."""
    def make() -> Result:
        if urlparse(file).scheme.lower() in ("http", "https"):
            return Result("Image URL", links=scanning.url_links(file))
        return scanning.scan(Path(file), ocr, thumb, strings or bool(flag_regex), flag_regex)

    run(make, Options(open_, save, as_json, no_banner, verbose))


@app.command(name="find")
def find_command(
    area: Annotated[str, typer.Argument(help="Place name or south,west,north,east.")],
    clue: Annotated[list[str], typer.Argument(help="Keywords or key=value tags.")],
    within: Annotated[int, typer.Option(help="Metres between clues.")] = 150,
    limit: Annotated[int, typer.Option(help="Maximum results.")] = 50,
    preview: Annotated[bool, typer.Option("--preview", help="Show the query only.")] = False,
    open_: Open = False, save: Save = None, as_json: Json = False,
    no_banner: NoBanner = False, verbose: Verbose = False,
) -> None:
    """Find places in OpenStreetMap where several landmarks are close together."""
    run(lambda: find(area, clue, within, limit, preview),
        Options(open_, save, as_json, no_banner, verbose))


@app.command(name="sun")
def sun_command(
    lat: Annotated[Optional[float], typer.Option()] = None,
    lon: Annotated[Optional[float], typer.Option()] = None,
    time: Annotated[Optional[str], typer.Option(help="ISO-8601 with Z or offset.")] = None,
    date: Annotated[Optional[str], typer.Option(help="YYYY-MM-DD, with --shadow.")] = None,
    shadow: Annotated[Optional[float], typer.Option(help="Shadow bearing 0-360.")] = None,
    tol: Annotated[float, typer.Option(help="Bearing tolerance.")] = 5,
    ratio: Annotated[Optional[float], typer.Option(help="Shadow length / height.")] = None,
    ratio_tol: Annotated[float, typer.Option(help="Ratio tolerance.")] = 0.1,
    utc_offset: Annotated[float, typer.Option(help="Zone of --date, hours.")] = 0,
    step: Annotated[float, typer.Option(help="Region grid spacing, degrees.")] = 5,
    open_: Open = False, save: Save = None, as_json: Json = False,
    no_banner: NoBanner = False, verbose: Verbose = False,
) -> None:
    """Sun and shadow check: forwards, or backwards from a shadow."""
    run(lambda: solar.sun(lat, lon, time, date, shadow, tol, ratio, ratio_tol, utc_offset, step),
        Options(open_, save, as_json, no_banner, verbose))


@app.command(name="pin", context_settings={"ignore_unknown_options": True})
def pin_command(
    where: Annotated[Optional[str], typer.Argument(metavar="[COORDS]")] = None,
    to: Annotated[Optional[str], typer.Option(help="Measure to these coordinates.")] = None,
    project: Annotated[Optional[tuple[float, float]], typer.Option(
        help="DISTANCE_M BEARING_DEG")] = None,
    triangulate: Annotated[Optional[tuple[str, str]], typer.Option(
        help='Two "lat,lon,bearing" sightings.')] = None,
    ring: Annotated[Optional[list[str]], typer.Option(help='"lat,lon,radius_m"')] = None,
    flag: Annotated[Optional[str], typer.Option(help="e.g. 'flag{{lat:.4f},{lon:.4f}}'")] = None,
    open_: Open = False, save: Save = None, as_json: Json = False,
    no_banner: NoBanner = False, verbose: Verbose = False,
) -> None:
    """Convert, measure, project and triangulate coordinates."""
    run(lambda: coords.pin(where, to, project or None, triangulate or None, ring, flag),
        Options(open_, save, as_json, no_banner, verbose))


@app.command(hidden=True, context_settings={"ignore_unknown_options": True})
def auto(
    target: str,
    open_: Open = False, save: Save = None, as_json: Json = False,
    no_banner: NoBanner = False, verbose: Verbose = False,
) -> None:
    """Detect what the target is and handle it."""
    def make() -> Result:
        kind = detect(target)
        if kind == "url":
            return Result("Image URL", links=scanning.url_links(target))
        if kind == "scan":
            return scanning.scan(Path(target), use_strings=True)
        return coords.pin(target)

    run(make, Options(open_, save, as_json, no_banner, verbose))


def ask(label: str, default: str = "") -> str:
    return Prompt.ask(label, default=default, show_default=bool(default)).strip()


def _menu_action(choice: str) -> Result:
    if choice == "1":
        path = Path(ask("Path to the image").strip("\"'")).expanduser()
        use_ocr = ask("Read text in the image with OCR? (y/n)", "n").lower() == "y"
        return scanning.scan(path, use_ocr=use_ocr, use_strings=True)
    if choice == "2":
        area = ask("Which city or area?")
        console.print("Keywords: " + ", ".join(KEYWORDS))
        clues = ask("Nearby things, separated by spaces").split()
        return find(area, clues, int(ask("Within how many metres?", "150")))
    if choice == "3":
        lat = float(ask("Latitude"))
        lon = float(ask("Longitude"))
        if ask("Do you know the exact time? (y/n)", "y").lower() == "y":
            return solar.sun(lat, lon, ask("Time, e.g. 2026-06-21T12:00+08:00"))
        return solar.sun(
            lat, lon, day=ask("Date (YYYY-MM-DD)"),
            utc_offset=float(ask("UTC offset in hours", "0")),
            shadow=float(ask("Which compass bearing does the shadow point? (0-360)")),
        )
    if choice == "4":
        if ask("Triangulate from two sightings? (y/n)", "n").lower() == "y":
            first = ask("Sighting 1 as lat,lon,bearing")
            return coords.pin(sightings=(first, ask("Sighting 2 as lat,lon,bearing")))
        return coords.pin(ask("Coordinates (any common format)"))
    target = ask("Coordinates or image URL")
    if urlparse(target).scheme.lower() in ("http", "https"):
        return Result("Image URL", links=scanning.url_links(target))
    return coords.pin(target)


def menu() -> None:
    console.print(f"[bold blue]{BANNER}[/]")
    while True:
        console.print(
            "\n 1. Scan an image\n 2. Find a place using nearby clues (OpenStreetMap)\n"
            " 3. Sun and shadow check\n 4. Convert or triangulate coordinates\n"
            " 5. Open quick map and recon links\n q. Quit"
        )
        try:
            choice = ask("Choose").lower()
            if choice in ("q", "quit", "exit"):
                return
            if choice not in ("1", "2", "3", "4", "5"):
                console.print("Type a number from 1 to 5, or q.")
                continue
            emit(_menu_action(choice), Options(open_=choice == "5", no_banner=True))
        except (KeyboardInterrupt, EOFError):
            console.print()
            return
        except (UlapError, OSError, ValueError) as exc:
            console.print(f"[red]Error:[/] {escape(str(exc))}")


if __name__ == "__main__":
    sys.exit(app())
