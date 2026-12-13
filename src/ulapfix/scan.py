"""Image metadata, strings and OCR triage."""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from PIL import ExifTags, Image, IptcImagePlugin

from ulapfix import coords
from ulapfix.clues import COORD_TEXT, URL, classify
from ulapfix.core import Marker, Result, UlapError

MAX_BYTES = 50 * 1024 * 1024
# Printable ASCII only, so compressed image bytes are not reported as flags.
DEFAULT_FLAG = r"[A-Za-z0-9_]{2,20}\{[\x20-\x7a\x7c\x7e]{4,120}\}"


def url_links(url: str) -> list[tuple[str, str]]:
    q = quote(url, safe="")
    return [
        ("Google Lens", f"https://lens.google.com/uploadbyurl?url={q}"),
        ("Yandex Images", f"https://yandex.com/images/search?rpt=imageview&url={q}"),
        ("Bing Visual", f"https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:{q}"),
        ("TinEye", f"https://tineye.com/search?url={q}"),
    ]


UPLOAD_LINKS = [
    ("Google Lens (upload)", "https://lens.google.com/"),
    ("Yandex Images (upload)", "https://yandex.com/images/"),
    ("Bing Visual Search (upload)", "https://www.bing.com/visualsearch"),
    ("TinEye (upload)", "https://tineye.com/"),
]


def gps_decimal(values: Any, ref: Any) -> float:
    """Convert EXIF degrees/minutes/seconds rationals to signed decimal degrees."""
    deg, minutes, seconds = (float(v) for v in values)
    result = deg + minutes / 60 + seconds / 3600
    if isinstance(ref, bytes):
        ref = ref.decode("ascii", "ignore")
    return -result if str(ref).strip("\x00 ").upper() in ("S", "W") else result


def parse_gps(gps: dict[int, Any]) -> tuple[float, float] | None:
    try:
        lat = gps_decimal(gps[2], gps.get(1, "N"))
        lon = gps_decimal(gps[4], gps.get(3, "E"))
        return coords.check(lat, lon)
    except (KeyError, TypeError, ValueError, ZeroDivisionError, UlapError):
        return None


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        for prefix in (b"ASCII\0\0\0", b"UNICODE\0"):
            if value.startswith(prefix):
                encoding = "utf-16" if prefix.startswith(b"UNI") else "ascii"
                value = value[len(prefix):].decode(encoding, "replace")
                break
        else:
            value = value.decode("utf-8", "replace")
    return str(value).replace("\x00", "").strip()[:500]


def read_exif(image: Image.Image) -> tuple[dict[str, str], dict[int, Any]]:
    exif = image.getexif()
    tags: dict[str, str] = {}
    for ifd in (exif, exif.get_ifd(ExifTags.IFD.Exif)):
        for key, value in ifd.items():
            name = ExifTags.TAGS.get(key, str(key))
            if name not in ("ExifOffset", "GPSInfo", "MakerNote"):
                tags[name] = _text(value)
    return tags, dict(exif.get_ifd(ExifTags.IFD.GPSInfo))


def thumbnail(image: Image.Image) -> bytes | None:
    raw = image.info.get("exif", b"")
    tiff = raw[6:] if raw.startswith(b"Exif\0\0") else raw
    ifd1 = image.getexif().get_ifd(ExifTags.IFD.IFD1)
    offset, length = ifd1.get(513), ifd1.get(514)
    if not offset or not length:
        return None
    blob = tiff[offset : offset + length]
    return blob if blob.startswith(b"\xff\xd8") else None


def xmp_packet(data: bytes) -> str:
    match = re.search(rb"<x:xmpmeta.*?</x:xmpmeta>", data, re.S)
    return match[0].decode("utf-8", "replace")[:20000] if match else ""


def iptc(image: Image.Image) -> dict[str, str]:
    info = IptcImagePlugin.getiptcinfo(image) or {}
    names = {(2, 5): "Title", (2, 25): "Keywords", (2, 80): "Byline", (2, 90): "City",
             (2, 101): "Country", (2, 120): "Caption"}
    out = {}
    for key, label in names.items():
        if key in info:
            value = info[key]
            out[label] = ", ".join(map(_text, value)) if isinstance(value, list) else _text(value)
    return out


def run_exiftool(path: Path) -> dict[str, Any] | None:
    binary = shutil.which("exiftool")
    if not binary:
        return None
    try:
        done = subprocess.run(
            [binary, "-j", "-n", str(path.resolve())],
            capture_output=True, text=True, errors="replace", timeout=30, shell=False,
        )
        return json.loads(done.stdout)[0]
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        return {}


def strings(data: bytes) -> list[str]:
    found = [m.decode("utf-8", "replace") for m in re.findall(rb"[\x20-\x7e\x80-\xf4]{4,}", data)]
    found += [m.decode("utf-16-le") for m in re.findall(rb"(?:[\x20-\x7e]\x00){4,}", data)]
    return found


def scan_strings(data: bytes, flag_regex: str | None) -> tuple[list[str], list[str], list[str]]:
    try:
        pattern = re.compile(flag_regex or DEFAULT_FLAG)
    except re.error as exc:
        raise UlapError(f"Invalid --flag-regex: {exc}") from exc
    joined = "\n".join(strings(data))
    flags = [m[0] for m in pattern.finditer(joined)]
    return (
        list(dict.fromkeys(flags))[:20],
        list(dict.fromkeys(URL.findall(joined)))[:20],
        list(dict.fromkeys(COORD_TEXT.findall(joined)))[:20],
    )


def _threshold(gray: Image.Image) -> Image.Image:
    try:
        import cv2
        import numpy
    except ImportError:
        return gray.point(lambda p: 255 if p > 128 else 0)
    array = cv2.adaptiveThreshold(
        numpy.array(gray), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10
    )
    return Image.fromarray(array)


def ocr(image: Image.Image) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        hint = 'OCR needs an extra. In the UlapFix folder run: pip install -e ".[ocr]"'
        raise UlapError(hint) from exc
    if not shutil.which("tesseract"):
        raise UlapError("OCR needs the tesseract program (apt install tesseract-ocr).")
    from PIL import ImageEnhance, ImageOps

    gray = ImageOps.grayscale(image)
    scale = min(2.0, 4000 / max(gray.size))
    if scale > 1:
        gray = gray.resize((int(gray.width * scale), int(gray.height * scale)))
    contrast = ImageEnhance.Contrast(gray).enhance(2.0)
    lines: dict[str, None] = {}
    for variant in (gray, contrast, _threshold(contrast), ImageOps.invert(contrast)):
        try:
            text = pytesseract.image_to_string(variant, timeout=60)
        except Exception as exc:  # pytesseract raises several unrelated types
            raise UlapError(f"OCR failed: {exc}") from exc
        lines.update(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
    return "\n".join(lines)


def _timestamps(tags: dict[str, str], gps: dict[int, Any]) -> list[str]:
    stamps = {
        k: tags[k] for k in ("DateTime", "DateTimeOriginal", "DateTimeDigitized") if tags.get(k)
    }
    notes = []
    if len(set(stamps.values())) > 1:
        notes.append("Timestamps differ: " + ", ".join(f"{k}={v}" for k, v in stamps.items()))
    try:
        hours, minutes, seconds = (int(float(v)) for v in gps[7])
        utc = datetime.strptime(_text(gps[29]), "%Y:%m:%d").replace(
            hour=hours, minute=minutes, second=seconds
        )
        local = datetime.strptime(stamps["DateTimeOriginal"], "%Y:%m:%d %H:%M:%S")
        offset = (local - utc).total_seconds() / 3600
        notes.append(f"Camera clock minus GPS UTC: {offset:+.2f} h (possible time zone)")
    except (KeyError, ValueError, TypeError):
        pass
    return notes


def scan(
    path: Path, use_ocr: bool = False, thumb: bool = False,
    use_strings: bool = False, flag_regex: str | None = None,
) -> Result:
    if not path.is_file():
        raise UlapError(f"File not found: {path}")
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    result = Result(f"Scan {path.name}")
    if len(data) > MAX_BYTES:
        result.warnings.append("File is over 50 MB; only the first 50 MB was searched.")
        data = data[:MAX_BYTES]

    tags: dict[str, str] = {}
    gps: dict[int, Any] = {}
    position = None
    try:
        with Image.open(io.BytesIO(data)) as image:
            result.facts.append(("Image", f"{image.format} {image.width}x{image.height}"))
            for step in ("exif", "iptc", "thumb", "comment", "ocr"):
                try:
                    if step == "exif":
                        tags, gps = read_exif(image)
                        position = parse_gps(gps)
                    elif step == "iptc":
                        result.facts += [(f"IPTC {k}", v) for k, v in iptc(image).items()]
                    elif step == "thumb" and thumb:
                        blob = thumbnail(image)
                        if blob:
                            result.attachments["thumbnail.jpg"] = blob
                            result.clues.append(f"Embedded thumbnail found ({len(blob)} bytes)")
                        else:
                            result.warnings.append("No embedded JPEG thumbnail.")
                    elif step == "comment" and image.info.get("comment"):
                        result.facts.append(("Comment", _text(image.info["comment"])))
                    elif step == "ocr" and use_ocr:
                        text = ocr(image)
                        result.details["ocr_text"] = text
                        result.clues += classify(text) or ["OCR found no location clues"]
                except UlapError as exc:
                    result.warnings.append(str(exc))
                except Exception as exc:  # crafted CTF files can break parsers anywhere
                    result.warnings.append(f"Could not read {step}: {type(exc).__name__}")
    except Exception as exc:  # not an image, truncated, or decompression bomb
        result.warnings.append(f"Not a readable image ({type(exc).__name__}).")

    tool = run_exiftool(path)
    if tool is None:
        result.warnings.append("Optional: install exiftool for deeper metadata.")
    elif tool:
        result.details["exiftool"] = tool
        if not position and "GPSLatitude" in tool and "GPSLongitude" in tool:
            try:
                position = coords.check(float(tool["GPSLatitude"]), float(tool["GPSLongitude"]))
            except (ValueError, TypeError, UlapError):
                result.warnings.append("exiftool reported unusable GPS values.")
        for key in ("Comment", "UserComment", "ImageDescription", "Make", "Model", "Software"):
            if key in tool:
                tags.setdefault(key, _text(tool[key]))

    for key in ("Make", "Model", "LensModel", "Software", "DateTimeOriginal", "OffsetTimeOriginal",
                "Artist", "Copyright", "ImageDescription", "UserComment"):
        if tags.get(key):
            result.facts.append((key, tags[key]))
    result.clues += _timestamps(tags, gps)
    if tags:
        result.details["exif"] = tags
    if xmp := xmp_packet(data):
        result.details["xmp"] = xmp
        result.clues.append("XMP packet present (see --verbose)")
        result.clues += classify(xmp)
    if data.startswith(b"\x89PNG") and data.partition(b"IEND\xaeB`\x82")[2]:
        result.clues.append("Extra data after PNG end marker")
    if not data.startswith(b"PK") and b"PK\x03\x04" in data:
        result.clues.append("ZIP signature inside file (possible polyglot)")

    if position:
        lat, lon = position
        result.facts = coords.formats(lat, lon)[:2] + result.facts
        result.markers.append(Marker(lat, lon, path.name))
        result.links += coords.pivot_links(lat, lon)
    else:
        result.clues.append("No GPS coordinates in metadata")
    result.links += UPLOAD_LINKS

    if use_strings:
        flags, urls, pairs = scan_strings(data, flag_regex)
        result.clues += [f"Flag match: {f}" for f in flags]
        result.clues += [f"URL: {u}" for u in urls]
        result.clues += [f"Coordinate string: {p}" for p in pairs]
    result.clues = list(dict.fromkeys(result.clues))
    return result
