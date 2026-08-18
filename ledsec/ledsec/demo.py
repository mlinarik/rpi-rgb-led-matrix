"""Synthetic payloads so the board can be designed and reviewed off-Pi.

Shapes match the live sources exactly, so anything that renders here renders
the same against real feeds.
"""
from __future__ import annotations

import datetime as dt
import random

KEV_ROWS = [
    ("CVE-2026-21042", "Fortinet", "FortiOS", "Fortinet FortiOS Out-of-Bounds Write", True),
    ("CVE-2026-3117", "Ivanti", "Connect Secure", "Ivanti Connect Secure Command Injection", True),
    ("CVE-2026-1888", "Microsoft", "Windows", "Windows CLFS Privilege Escalation", False),
    ("CVE-2026-0932", "Apache", "Struts", "Apache Struts Deserialization RCE", True),
    ("CVE-2026-4471", "Cisco", "IOS XE", "Cisco IOS XE Web UI Authentication Bypass", False),
    ("CVE-2026-2210", "VMware", "vCenter Server", "VMware vCenter Heap Overflow", False),
    ("CVE-2026-5510", "Progress", "MOVEit Transfer", "MOVEit Transfer SQL Injection", True),
    ("CVE-2026-6001", "Google", "Chromium V8", "Chromium V8 Type Confusion", False),
]

ADVISORY_ROWS = [
    ("npm", "next", "CRITICAL", 9.1, "CWE-918", "Server-side request forgery in image optimizer"),
    ("pip", "langchain-core", "HIGH", 8.2, "CWE-94", "Template injection allows code execution"),
    ("maven", "org.apache.commons:commons-text", "HIGH", 7.5, "CWE-1333", "Regex denial of service in lookup"),
    ("go", "github.com/gin-gonic/gin", "MODERATE", 6.1, "CWE-444", "Request smuggling via header parsing"),
    ("npm", "vite", "HIGH", 7.8, "CWE-22", "Path traversal in dev server file handler"),
    ("rubygems", "rack", "MODERATE", 5.9, "CWE-400", "Unbounded multipart parsing exhausts memory"),
    ("nuget", "System.Text.Json", "HIGH", 7.3, "CWE-502", "Unsafe polymorphic deserialization"),
    ("pip", "pillow", "CRITICAL", 9.4, "CWE-787", "Out-of-bounds write in TIFF decoder"),
    ("composer", "symfony/http-foundation", "MODERATE", 6.4, "CWE-601", "Open redirect via forwarded host"),
    ("crates.io", "tokio", "HIGH", 7.1, "CWE-362", "Race condition in task shutdown path"),
]

HEADLINES = [
    ("CISA", "CISA adds three actively exploited flaws to the KEV catalog"),
    ("THEHACKERNEWS", "Supply chain attack backdoors popular npm build plugin"),
    ("BLEEPINGCOMPUTER", "Ransomware crew exploits edge VPN bug within 48 hours of disclosure"),
    ("PORTSWIGGER", "New research: bypassing WAFs with parser differentials"),
    ("CISA", "Joint advisory details prototype pollution in enterprise SaaS"),
]


def build(seed: int = 7) -> dict:
    rng = random.Random(seed)
    today = dt.date.today()
    now = dt.datetime.now(dt.timezone.utc)

    kev_recent = []
    for i, (cve, vendor, product, name, ransom) in enumerate(KEV_ROWS):
        added = today - dt.timedelta(days=i // 2)
        kev_recent.append({
            "cve": cve, "vendor": vendor, "product": product, "name": name,
            "desc": name + ". Apply vendor mitigations or discontinue use.",
            "action": "Apply mitigations per vendor instructions.",
            "added": added.isoformat(),
            "due": (added + dt.timedelta(days=21)).isoformat(),
            "ransomware": ransom, "cwes": [],
        })

    kev = {
        "total": 1387, "catalog_version": today.strftime("%Y.%m.%d"),
        "released": now.isoformat(), "recent": kev_recent,
        "added_24h": 2, "added_7d": 6, "added_30d": 19, "added_365d": 187,
        "ransomware_total": 412, "overdue": 27,
        "daily": [rng.choice([0, 0, 1, 1, 2, 3]) for _ in range(30)],
        "monthly": [rng.randint(8, 26) for _ in range(12)],
    }

    items = []
    for i, (eco, pkg, sev, score, cwe, summary) in enumerate(ADVISORY_ROWS):
        items.append({
            "ghsa": "GHSA-%04x-%04x-%04x" % (rng.randrange(65536), rng.randrange(65536),
                                             rng.randrange(65536)),
            "cve": "CVE-2026-%d" % (30000 + i * 137),
            "severity": sev, "summary": summary, "ecosystem": eco, "package": pkg,
            "range": "< %d.%d.%d" % (rng.randint(1, 9), rng.randint(0, 20), rng.randint(0, 9)),
            "patched": "", "affected_count": rng.randint(1, 3), "score": score,
            "cwes": [cwe], "published": (now - dt.timedelta(hours=6 * i)).isoformat(),
            "age_h": 6.0 * i,
        })

    cwe_counts = [("CWE-79", 34), ("CWE-787", 27), ("CWE-22", 21), ("CWE-918", 16),
                  ("CWE-502", 14), ("CWE-1333", 11), ("CWE-89", 9)]

    advisories = {
        "items": items, "fetched": len(items),
        "count_24h": 14, "count_7d": 63, "count_30d": 291,
        "crit_high_pct": 58,
        "by_severity": {"CRITICAL": 12, "HIGH": 25, "MODERATE": 20, "LOW": 6},
        "by_ecosystem": [("npm", 24), ("pip", 15), ("maven", 9), ("go", 7)],
        "cwe_counts": cwe_counts, "cwe_names": {},
        "daily": [rng.randint(6, 22) for _ in range(14)],
        "windows": {
            "24h": {"count": 14, "crit_high_pct": 64,
                    "series": [rng.randint(0, 3) for _ in range(24)]},
            "7d": {"count": 63, "crit_high_pct": 58,
                   "series": [rng.randint(4, 16) for _ in range(7)]},
            "30d": {"count": 291, "crit_high_pct": 54,
                    "series": [rng.randint(4, 18) for _ in range(30)]},
            "1y": {"count": 3648, "crit_high_pct": 51,
                   "series": [rng.randint(210, 380) for _ in range(12)]},
        },
        "year": {"count": 3648, "monthly": [rng.randint(210, 380) for _ in range(12)],
                 "crit_high_pct": 51, "fetched_at": now.timestamp(), "partial": False},
    }

    top = []
    for i, row in enumerate(KEV_ROWS):
        top.append({"cve": row[0], "epss": round(0.975 - i * 0.031, 4),
                    "percentile": round(0.999 - i * 0.004, 4)})
    by_cve = {r["cve"]: r for r in top}
    for i, item in enumerate(items):
        by_cve[item["cve"]] = {"cve": item["cve"],
                               "epss": round(max(0.001, 0.42 - i * 0.035), 4),
                               "percentile": round(max(0.05, 0.93 - i * 0.05), 4)}

    epss = {"top": top, "by_cve": by_cve, "avg": 0.0642, "scored": len(by_cve)}

    news = {"items": [{"title": t, "source": s,
                       "published": (now - dt.timedelta(hours=i)).isoformat()}
                      for i, (s, t) in enumerate(HEADLINES)], "count": len(HEADLINES)}

    return {"kev": kev, "advisories": advisories, "epss": epss, "news": news}
