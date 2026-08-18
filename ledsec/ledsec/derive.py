"""Turn raw feed payloads into exactly what each screen needs.

Kept separate from the sources so a screen never has to know which API a
number came from, and so the whole board can be driven from cached JSON.
"""
from __future__ import annotations

import datetime as dt
import hashlib

from .cwe_names import short as cwe_short

SEV_RANK = {"CRITICAL": 4, "HIGH": 3, "MODERATE": 2, "MEDIUM": 2, "LOW": 1, "UNKNOWN": 0}

#: The time windows the AppSec Pulse screen steps through, in order.
PULSE_WINDOWS = ["24h", "7d", "30d", "1y"]

#: Suffix shown on the count tiles, and the label on the volume sparkline.
WINDOW_LABEL = {"24h": "24H", "7d": "7D", "30d": "30D", "1y": "1Y"}
WINDOW_SERIES_LABEL = {
    "24h": "24-HOUR VOLUME",
    "7d": "7-DAY VOLUME",
    "30d": "30-DAY VOLUME",
    "1y": "12-MONTH VOLUME",
}

#: Which KEV counter backs each window. KEV carries every dateAdded back to
#: 2021, so all four are exact with no extra requests.
_KEV_WINDOW_KEY = {"24h": "added_24h", "7d": "added_7d", "30d": "added_30d",
                   "1y": "added_365d"}
_KEV_SERIES = {"24h": "daily", "7d": "daily", "30d": "daily", "1y": "monthly"}


def _epss_for(data, cve):
    row = ((data.get("epss") or {}).get("by_cve") or {}).get(cve or "")
    if not row:
        return 0.0, 0.0
    return float(row.get("epss", 0)), float(row.get("percentile", 0))


def pulse(data: dict) -> dict:
    kev = data.get("kev") or {}
    adv = data.get("advisories") or {}
    epss = data.get("epss") or {}
    news = data.get("news") or {}
    nvd = data.get("nvd") or {}

    spark = adv.get("daily") or nvd.get("daily") or kev.get("daily") or []
    headline = ""
    items = news.get("items") or []
    if items:
        headline = items[0].get("title", "")

    return {
        "advisories_24h": adv.get("count_24h", 0),
        "advisories_7d": adv.get("count_7d", 0),
        "kev_total": kev.get("total", 0),
        "kev_7d": kev.get("added_7d", 0),
        "kev_24h": kev.get("added_24h", 0),
        "crit_high_pct": adv.get("crit_high_pct", 0),
        "avg_epss": epss.get("avg", 0.0),
        "top_epss": (epss.get("top") or [{}])[0].get("epss", 0.0),
        "ransomware": kev.get("ransomware_total", 0),
        "spark": spark[-14:],
        "headline": headline,
        "catalog": kev.get("catalog_version", ""),
    }


def pulse_window(data: dict, window: str) -> dict | None:
    """The four pulse tiles for one time window.

    Returns None when the window has no advisory data behind it yet - the 1y
    block is walked on a slow cadence, so it is legitimately absent on a cold
    first boot rather than zero.
    """
    adv = data.get("advisories") or {}
    kev = data.get("kev") or {}
    block = (adv.get("windows") or {}).get(window)
    if not block:
        return None

    kev_count = kev.get(_KEV_WINDOW_KEY.get(window, "added_24h"))
    kev_series = kev.get(_KEV_SERIES.get(window, "daily")) or []
    if window == "7d":
        kev_series = kev_series[-7:]

    return {
        "window": window,
        "label": WINDOW_LABEL.get(window, window.upper()),
        "series_label": WINDOW_SERIES_LABEL.get(window, "VOLUME"),
        "advisories": block.get("count", 0),
        "crit_high_pct": block.get("crit_high_pct", 0),
        "series": block.get("series") or [],
        "kev": kev_count if kev_count is not None else 0,
        "kev_known": kev_count is not None,
        "partial": bool(block.get("partial")),
    }


def pulse_windows(data: dict, windows=None) -> list:
    """Every configured window that actually has data, in order."""
    out = []
    for name in (windows or PULSE_WINDOWS):
        block = pulse_window(data, name)
        if block:
            out.append(block)
    return out


def oss_list(data: dict, limit: int = 10) -> list:
    adv = data.get("advisories") or {}
    out = []
    for item in (adv.get("items") or []):
        if not item.get("package"):
            continue
        score, _ = _epss_for(data, item.get("cve"))
        out.append(dict(item, epss=score))
        if len(out) >= limit:
            break
    out.sort(key=lambda i: (SEV_RANK.get(i["severity"], 0), i.get("score") or 0), reverse=True)
    return out


def kev_list(data: dict, limit: int = 8) -> list:
    kev = data.get("kev") or {}
    out = []
    for entry in (kev.get("recent") or [])[:limit]:
        score, pct = _epss_for(data, entry.get("cve"))
        out.append(dict(entry, epss=score, percentile=pct))
    return out


def exploit_risk(data: dict, limit: int = 8) -> list:
    """Highest exploitation probability among what is landing right now.

    The global EPSS leaderboard is a fixed wall of 2023-era CVEs pinned at
    ~100%, which tells a wall board nothing. Ranking only the CVEs that KEV and
    the advisory feed just surfaced makes the screen move with the week.
    """
    epss = data.get("epss") or {}
    by_cve = epss.get("by_cve") or {}
    kev_recent = {e.get("cve") for e in (data.get("kev") or {}).get("recent") or [] if e.get("cve")}
    adv_cves = {i.get("cve") for i in (data.get("advisories") or {}).get("items") or [] if i.get("cve")}

    rows = []
    for cve in kev_recent | adv_cves:
        row = by_cve.get(cve)
        if not row:
            continue
        rows.append({
            "cve": cve,
            "epss": float(row.get("epss", 0)),
            "percentile": float(row.get("percentile", 0)),
            "kev": cve in kev_recent,
        })
    rows.sort(key=lambda r: r["epss"], reverse=True)

    if not rows:
        rows = [{
            "cve": r.get("cve", ""),
            "epss": float(r.get("epss", 0)),
            "percentile": float(r.get("percentile", 0)),
            "kev": r.get("cve") in kev_recent,
        } for r in (epss.get("top") or [])]

    return rows[:limit]


def cwe_trends(data: dict, limit: int = 5) -> list:
    adv = data.get("advisories") or {}
    nvd = data.get("nvd") or {}
    counts = nvd.get("cwe_counts") or adv.get("cwe_counts") or []
    names = adv.get("cwe_names") or {}
    counts = [c for c in counts if str(c[0]).startswith("CWE-")][:limit]
    top = counts[0][1] if counts else 1
    total = sum(c[1] for c in (nvd.get("cwe_counts") or adv.get("cwe_counts") or [])) or 1
    return [{
        "id": cid,
        "name": cwe_short(cid, names.get(cid, "")),
        "count": n,
        "frac": n / float(top or 1),
        "pct": round(100.0 * n / total),
    } for cid, n in counts]


def threat_of_day(data: dict, today: dt.date | None = None) -> dict | None:
    """One spotlight item per day.

    Ranked by exploitation probability, confirmed exploitation and severity,
    then pinned for the day by hashing the date so it does not flip every
    refresh cycle.
    """
    today = today or dt.date.today()
    candidates = []

    for entry in kev_list(data, limit=12):
        score = 0.55 * entry.get("epss", 0) + 0.35
        if entry.get("ransomware"):
            score += 0.15
        candidates.append({
            "cve": entry.get("cve", ""),
            "title": (entry.get("name") or "").strip(),
            "vendor": entry.get("vendor", ""),
            "product": entry.get("product", ""),
            "desc": entry.get("desc", ""),
            "severity": "CRITICAL" if entry.get("ransomware") else "HIGH",
            "epss": entry.get("epss", 0.0),
            "percentile": entry.get("percentile", 0.0),
            "kev": True,
            "ransomware": bool(entry.get("ransomware")),
            "due": entry.get("due", ""),
            "_score": score,
        })

    for item in oss_list(data, limit=20):
        score = 0.55 * item.get("epss", 0) + 0.06 * SEV_RANK.get(item["severity"], 0)
        candidates.append({
            "cve": item.get("cve") or item.get("ghsa", ""),
            "title": item.get("summary", ""),
            "vendor": item.get("ecosystem", ""),
            "product": item.get("package", ""),
            "desc": item.get("summary", ""),
            "severity": item["severity"],
            "epss": item.get("epss", 0.0),
            "percentile": 0.0,
            "kev": False,
            "ransomware": False,
            "due": "",
            "_score": score,
        })

    if not candidates:
        return None

    candidates.sort(key=lambda c: c["_score"], reverse=True)
    pool = candidates[:5]
    seed = int(hashlib.sha256(today.isoformat().encode()).hexdigest()[:8], 16)
    chosen = pool[seed % len(pool)]
    chosen.pop("_score", None)
    return chosen


def ticker(data: dict, limit: int = 14) -> list:
    """One-line items for the always-running bottom strip."""
    out = []
    kev = data.get("kev") or {}
    if kev.get("added_7d"):
        out.append("KEV +%d THIS WEEK / %d TOTAL" % (kev["added_7d"], kev.get("total", 0)))
    for entry in (kev.get("recent") or [])[:4]:
        tag = " [RANSOMWARE]" if entry.get("ransomware") else ""
        out.append("KEV %s %s %s%s" % (entry.get("cve", ""), entry.get("vendor", ""),
                                       entry.get("product", ""), tag))
    for row in exploit_risk(data, limit=3):
        out.append("EPSS %s %.0f%%" % (row["cve"], row["epss"] * 100))
    for item in oss_list(data, limit=4):
        out.append("%s %s %s %s" % (item.get("ecosystem", "").upper(), item.get("package", ""),
                                    item.get("severity", ""), item.get("cve") or item.get("ghsa", "")))
    for item in ((data.get("news") or {}).get("items") or [])[:5]:
        out.append("%s: %s" % (item.get("source", "NEWS"), item.get("title", "")))
    return [t.strip() for t in out if t.strip()][:limit]
