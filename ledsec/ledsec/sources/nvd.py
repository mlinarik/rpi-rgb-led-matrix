"""Optional NVD feed for a broader CWE picture than the GitHub advisories give.

Off by default: without an API key NVD allows only 5 requests per 30s, and the
advisory-derived histogram is good enough for a wall board.
"""
from __future__ import annotations

import datetime as dt
import logging
from collections import Counter

from .. import net
from .base import Source

log = logging.getLogger(__name__)

URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"


class NvdSource(Source):
    name = "nvd"

    def applies(self, cfg) -> bool:
        return bool(cfg.get("data.enable_nvd", False))

    def fetch(self, ctx):
        end = dt.datetime.now(dt.timezone.utc)
        start = end - dt.timedelta(days=7)
        headers = {}
        key = (ctx.cfg.get("data.nvd_api_key") or "").strip()
        if key:
            headers["apiKey"] = key

        params = {
            "pubStartDate": start.strftime("%Y-%m-%dT%H:%M:%S.000"),
            "pubEndDate": end.strftime("%Y-%m-%dT%H:%M:%S.000"),
            "resultsPerPage": 2000,
        }
        payload = net.get_json(ctx.session, URL, timeout=max(ctx.timeout, 40),
                               headers=headers, params=params)

        cwe_counter = Counter()
        sev_counter = Counter()
        daily = Counter()
        vulns = payload.get("vulnerabilities") or []
        for wrapper in vulns:
            cve = wrapper.get("cve") or {}
            for weakness in cve.get("weaknesses") or []:
                for desc in weakness.get("description") or []:
                    val = desc.get("value") or ""
                    if val.startswith("CWE-"):
                        cwe_counter[val] += 1
            metrics = cve.get("metrics") or {}
            for key_name in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
                entries = metrics.get(key_name) or []
                if entries:
                    data = entries[0].get("cvssData") or {}
                    sev = data.get("baseSeverity") or entries[0].get("baseSeverity") or "UNKNOWN"
                    sev_counter[str(sev).upper()] += 1
                    break
            published = (cve.get("published") or "")[:10]
            if published:
                daily[published] += 1

        ordered_days = []
        for i in range(6, -1, -1):
            day = (end - dt.timedelta(days=i)).strftime("%Y-%m-%d")
            ordered_days.append(daily.get(day, 0))

        return {
            "total_7d": payload.get("totalResults", len(vulns)),
            "cwe_counts": cwe_counter.most_common(12),
            "by_severity": dict(sev_counter),
            "daily": ordered_days,
        }
