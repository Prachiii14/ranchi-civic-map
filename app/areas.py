"""Neighbourhoods of Ranchi, found by the nearest centre point.

IMPORTANT: these centre points are approximate and are NOT official ward boundaries.
A report is placed in the nearest listed area, or in "other" when none is within MAX_M.
Edit the list to add areas or fix a position; nothing else needs to change.
"""
from __future__ import annotations

from .geo import haversine_m

MAX_M = 4000

# key, English name, Hindi name, latitude, longitude
AREAS = [
    ("main_road", "Main Road", "मेन रोड", 23.3703, 85.3235),
    ("lalpur", "Lalpur", "लालपुर", 23.3610, 85.3230),
    ("chutia", "Chutia", "चुटिया", 23.3660, 85.3380),
    ("kokar", "Kokar", "कोकर", 23.3400, 85.3380),
    ("doranda", "Doranda", "डोरंडा", 23.3380, 85.3150),
    ("harmu", "Harmu", "हरमू", 23.3660, 85.3040),
    ("hinoo", "Hinoo", "हिनू", 23.3600, 85.2950),
    ("ashok_nagar", "Ashok Nagar", "अशोक नगर", 23.3780, 85.3380),
    ("morabadi", "Morabadi", "मोराबादी", 23.3930, 85.3370),
    ("bariatu", "Bariatu", "बरियातू", 23.3980, 85.3400),
    ("kanke_road", "Kanke Road", "कांके रोड", 23.4060, 85.3190),
    ("kanke", "Kanke", "कांके", 23.4290, 85.3270),
    ("argora", "Argora", "अरगोड़ा", 23.3900, 85.3040),
    ("ratu_road", "Ratu Road", "रातू रोड", 23.3820, 85.2860),
    ("hatia", "Hatia", "हटिया", 23.3280, 85.2900),
    ("dhurwa", "Dhurwa", "धुर्वा", 23.3180, 85.2780),
    ("namkum", "Namkum", "नामकुम", 23.3040, 85.3560),
]
OTHER = ("other", "Other parts of Ranchi", "रांची के अन्य हिस्से")


def area_key(lat: float, lon: float, max_m: float = MAX_M) -> str:
    best, best_d = OTHER[0], None
    for key, _en, _hi, alat, alon in AREAS:
        d = haversine_m(lat, lon, alat, alon)
        if best_d is None or d < best_d:
            best, best_d = key, d
    return best if best_d is not None and best_d <= max_m else OTHER[0]


def area_names() -> dict:
    out = {k: {"en": en, "hi": hi} for k, en, hi, _la, _lo in AREAS}
    out[OTHER[0]] = {"en": OTHER[1], "hi": OTHER[2]}
    return out
