"""Palette tuned for LED panels: low-fatigue, never full-white, never full-sat.

LED matrices are punishingly bright at the top of the range and blue/green
read hotter than red at the same 8-bit value, so every colour here is
pre-attenuated rather than relying on panel brightness alone.
"""
from __future__ import annotations

RGB = tuple

BG = (3, 5, 9)
BG_TILE = (10, 14, 21)
FG = (196, 208, 222)
FG_BRIGHT = (226, 234, 244)
DIM = (98, 112, 132)
DIMMER = (46, 56, 70)
RULE = (26, 34, 46)

# One accent per scene. Keeps each screen instantly identifiable.
ACCENT = {
    "appsec_pulse": (52, 190, 216),   # cyan
    "oss_vulns": (150, 124, 236),     # violet
    "new_kev": (228, 96, 44),         # ember
    "exploit_risk": (224, 78, 118),   # magenta
    "cwe_trends": (62, 190, 142),     # jade
    "threat_of_day": (230, 176, 62),  # gold
    "boot": (52, 190, 216),
}

SEVERITY = {
    "CRITICAL": (226, 74, 74),
    "HIGH": (226, 124, 48),
    "MODERATE": (206, 184, 66),
    "MEDIUM": (206, 184, 66),
    "LOW": (78, 168, 112),
    "UNKNOWN": DIM,
}

ECOSYSTEM = {
    "npm": (206, 84, 84),
    "pip": (74, 150, 214),
    "PyPI": (74, 150, 214),
    "maven": (196, 128, 66),
    "go": (72, 182, 202),
    "rubygems": (198, 74, 88),
    "nuget": (124, 118, 208),
    "packagist": (146, 118, 196),
    "composer": (146, 118, 196),
    "crates.io": (198, 140, 90),
    "rust": (198, 140, 90),
    "swift": (216, 108, 72),
    "hex": (150, 124, 200),
    "pub": (66, 168, 200),
    "actions": (130, 142, 160),
    "other": DIM,
}

ECO_SHORT = {
    "npm": "NPM",
    "pip": "PIP",
    "pypi": "PIP",
    "maven": "MVN",
    "go": "GO",
    "rubygems": "GEM",
    "nuget": "NUG",
    "packagist": "PHP",
    "composer": "PHP",
    "crates.io": "CRT",
    "rust": "CRT",
    "swift": "SWF",
    "hex": "HEX",
    "pub": "PUB",
    "actions": "GHA",
}


def severity(name: str) -> RGB:
    return SEVERITY.get((name or "").upper(), SEVERITY["UNKNOWN"])


def ecosystem(name: str) -> RGB:
    key = (name or "").lower()
    for k, v in ECOSYSTEM.items():
        if k.lower() == key:
            return v
    return ECOSYSTEM["other"]


def eco_short(name: str) -> str:
    return ECO_SHORT.get((name or "").lower(), (name or "?")[:3].upper())


def scale(color: RGB, factor: float) -> RGB:
    return tuple(max(0, min(255, int(round(c * factor)))) for c in color)


def mix(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def risk_color(score: float) -> RGB:
    """0..1 exploit-likelihood -> jade / amber / ember ramp."""
    if score >= 0.6:
        return mix((226, 124, 48), (226, 74, 74), (score - 0.6) / 0.4)
    if score >= 0.2:
        return mix((206, 184, 66), (226, 124, 48), (score - 0.2) / 0.4)
    return mix((78, 168, 112), (206, 184, 66), score / 0.2)
