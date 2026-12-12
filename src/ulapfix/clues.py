"""Geolocation clue classifiers for free text."""

from __future__ import annotations

import re
import unicodedata

SCRIPTS = {
    "CYRILLIC": "Cyrillic (Russian, Ukrainian, Bulgarian, Serbian...)",
    "GREEK": "Greek",
    "ARABIC": "Arabic script",
    "HEBREW": "Hebrew",
    "THAI": "Thai",
    "HANGUL": "Hangul (Korean)",
    "HIRAGANA": "Hiragana (Japanese)",
    "KATAKANA": "Katakana (Japanese)",
    "CJK": "Han characters (Chinese or Japanese)",
    "DEVANAGARI": "Devanagari (Hindi, Nepali...)",
    "BENGALI": "Bengali",
    "TAMIL": "Tamil",
    "GEORGIAN": "Georgian",
    "ARMENIAN": "Armenian",
    "KHMER": "Khmer",
    "LAO": "Lao",
    "MYANMAR": "Burmese",
}
CCTLDS = {
    "ar": "Argentina", "at": "Austria", "au": "Australia", "be": "Belgium", "br": "Brazil",
    "ca": "Canada", "ch": "Switzerland", "cl": "Chile", "cn": "China", "cz": "Czechia",
    "de": "Germany", "dk": "Denmark", "es": "Spain", "fi": "Finland", "fr": "France",
    "gr": "Greece", "hk": "Hong Kong", "hu": "Hungary", "id": "Indonesia", "ie": "Ireland",
    "il": "Israel", "in": "India", "it": "Italy", "jp": "Japan", "kr": "South Korea",
    "mx": "Mexico", "my": "Malaysia", "nl": "Netherlands", "no": "Norway", "nz": "New Zealand",
    "ph": "Philippines", "pl": "Poland", "pt": "Portugal", "ro": "Romania", "ru": "Russia",
    "se": "Sweden", "sg": "Singapore", "th": "Thailand", "tr": "Turkey", "tw": "Taiwan",
    "ua": "Ukraine", "uk": "United Kingdom", "vn": "Vietnam", "za": "South Africa",
}
PHONE = {
    "1": "US/Canada", "7": "Russia/Kazakhstan", "30": "Greece", "31": "Netherlands",
    "32": "Belgium", "33": "France", "34": "Spain", "39": "Italy", "41": "Switzerland",
    "43": "Austria", "44": "United Kingdom", "49": "Germany", "52": "Mexico", "55": "Brazil",
    "60": "Malaysia", "61": "Australia", "62": "Indonesia", "63": "Philippines",
    "64": "New Zealand", "65": "Singapore", "66": "Thailand", "81": "Japan",
    "82": "South Korea", "84": "Vietnam", "86": "China", "90": "Turkey", "91": "India",
    "351": "Portugal", "353": "Ireland", "380": "Ukraine", "852": "Hong Kong", "886": "Taiwan",
    "971": "United Arab Emirates",
}
CURRENCY = {
    "€": "Euro", "£": "Pound sterling", "¥": "Yen or yuan", "₱": "Philippine peso",
    "₩": "Korean won", "₹": "Indian rupee", "₽": "Russian ruble", "₺": "Turkish lira",
    "₫": "Vietnamese dong", "฿": "Thai baht", "₴": "Ukrainian hryvnia", "₪": "Israeli shekel",
    "zł": "Polish zloty", "R$": "Brazilian real",
}
POSTAL = {
    "Japan-style postcode": r"〒\s?\d{3}-?\d{4}",
    "UK-style postcode": r"\b[A-Z]{1,2}\d[A-Z\d]?\s\d[A-Z]{2}\b",
    "Canada-style postcode": r"\b[A-Z]\d[A-Z]\s\d[A-Z]\d\b",
    "Netherlands-style postcode": r"\b[1-9]\d{3}\s[A-Z]{2}\b",
    "US ZIP+4 / state ZIP": r"\b[A-Z]{2}\s\d{5}(?:-\d{4})?\b",
    "Poland-style postcode": r"\b\d{2}-\d{3}\b",
}
COORD_TEXT = re.compile(r"[-+]?\d{1,2}\.\d{3,}\s*[,;]\s*[-+]?\d{1,3}\.\d{3,}")
URL = re.compile(r"https?://[^\s\"'<>\x00]{3,300}")
DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+([a-z]{2})\b", re.I)


def scripts_in(text: str) -> list[str]:
    found = []
    for char in text:
        if char.isascii() or not char.isalpha():
            continue
        head = unicodedata.name(char, "").split(" ")[0]
        label = SCRIPTS.get(head)
        if label and label not in found:
            found.append(label)
    return found


def classify(text: str) -> list[str]:
    """Return human-readable hints. These are leads to verify, not proof."""
    clues = [f"Script: {name}" for name in scripts_in(text)]
    for suffix in dict.fromkeys(s.lower() for s in DOMAIN.findall(text)):
        if suffix in CCTLDS:
            clues.append(f"Domain .{suffix}: {CCTLDS[suffix]}")
    for match in re.finditer(r"\+(\d[\d ()-]{6,16}\d)", text):
        digits = re.sub(r"\D", "", match[1])
        for size in (3, 2, 1):
            if digits[:size] in PHONE:
                clues.append(f"Phone +{digits[:size]}: {PHONE[digits[:size]]}")
                break
    clues += [f"Currency {sym}: {name}" for sym, name in CURRENCY.items() if sym in text]
    for name, pattern in POSTAL.items():
        if match := re.search(pattern, text):
            clues.append(f"{name}: {match[0]}")
    clues += [f"Coordinates in text: {c}" for c in COORD_TEXT.findall(text)]
    return list(dict.fromkeys(clues))
