"""GitHub Advisory Database.

One endpoint feeds three screens: the OSS package list, the CWE histogram and
most of the AppSec pulse counters.
"""
from __future__ import annotations

import datetime as dt
import logging
from collections import Counter

from .. import net
from .base import Source

log = logging.getLogger(__name__)

URL = "https://api.github.com/advisories"
PAGES = 2  # 200 advisories is ~3-5 days of ecosystem traffic


def _dt(value: str):
    try:
        return dt.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None


class AdvisorySource(Source):
    name = "advisories"

    def fetch(self, ctx):
        headers = ctx.github_headers()
        raw = []
        for page in range(1, PAGES + 1):
            params = {
                "per_page": 100,
                "page": page,
                "sort": "published",
                "direction": "desc",
                "type": "reviewed",
            }
            batch = net.get_json(ctx.session, URL, timeout=ctx.timeout,
                                 headers=headers, params=params)
            if not isinstance(batch, list) or not batch:
                break
            raw.extend(batch)

        now = dt.datetime.now(dt.timezone.utc)
        items = []
        cwe_counter = Counter()
        cwe_names = {}
        eco_counter = Counter()
        sev_counter = Counter()
        count_24h = count_7d = 0

        for a in raw:
            published = _dt(a.get("published_at"))
            age_h = (now - published).total_seconds() / 3600.0 if published else 1e9
            severity = (a.get("severity") or "unknown").upper()
            vulns = a.get("vulnerabilities") or []
            pkg = vulns[0].get("package") or {} if vulns else {}
            ecosystem = pkg.get("ecosystem") or "other"
            cvss = a.get("cvss") or {}

            cwes = [c.get("cwe_id") for c in (a.get("cwes") or []) if c.get("cwe_id")]
            for c in a.get("cwes") or []:
                if c.get("cwe_id"):
                    cwe_names[c["cwe_id"]] = c.get("name") or ""

            items.append({
                "ghsa": a.get("ghsa_id", ""),
                "cve": a.get("cve_id") or "",
                "severity": severity,
                "summary": (a.get("summary") or "").strip(),
                "ecosystem": ecosystem,
                "package": pkg.get("name") or "",
                "range": (vulns[0].get("vulnerable_version_range") if vulns else "") or "",
                "patched": (vulns[0].get("first_patched_version") if vulns else "") or "",
                "affected_count": len(vulns),
                "score": cvss.get("score") or 0,
                "cwes": cwes,
                "published": a.get("published_at", ""),
                "age_h": round(age_h, 2),
            })

            sev_counter[severity] += 1
            eco_counter[ecosystem] += 1
            for c in cwes:
                cwe_counter[c] += 1
            if age_h <= 24:
                count_24h += 1
            if age_h <= 168:
                count_7d += 1

        # Advisories per day for the last 14 days (oldest first).
        daily = [0] * 14
        for it in items:
            bucket = int(it["age_h"] // 24)
            if 0 <= bucket < 14:
                daily[13 - bucket] += 1

        crit_high = sev_counter["CRITICAL"] + sev_counter["HIGH"]
        return {
            "items": items[:60],
            "fetched": len(items),
            "count_24h": count_24h,
            "count_7d": count_7d,
            "crit_high_pct": round(100.0 * crit_high / len(items)) if items else 0,
            "by_severity": dict(sev_counter),
            "by_ecosystem": eco_counter.most_common(8),
            "cwe_counts": cwe_counter.most_common(12),
            "cwe_names": cwe_names,
            "daily": daily,
        }
