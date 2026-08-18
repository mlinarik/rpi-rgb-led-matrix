"""GitHub Advisory Database.

One endpoint feeds four screens: the OSS package list, the CWE histogram, the
AppSec pulse counters and its 24h/7d/30d/1y windows.

Pagination note: this endpoint ignores `page=` entirely - requesting page 1 and
page 2 returns the identical 100 records - so every walk here follows the
cursor in the Link header instead. Using `page=` silently double-counts.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import time
from collections import Counter

from .base import Source

log = logging.getLogger(__name__)

URL = "https://api.github.com/advisories"
PAGE_SIZE = 100

# Reviewed advisories land at roughly 13/day, so 30 days is ~400 records. Both
# walks below are bounded by date rather than by page count - they stop as soon
# as they read past the window - so the counts are exact instead of silently
# truncated at the page budget. The caps are only a runaway guard.
BASE_DAYS = 30
BASE_PAGES = 12

# A year is ~11700 records, or ~120 requests. That cannot fit in GitHub's
# 60/hr unauthenticated ceiling, and attempting it would starve the base walk
# and take the other windows down with it - so by default the 1y window is
# only walked when a token is configured (5000/hr, where it is free). Set
# data.advisory_year to "always" to force it, "never" to disable.
YEAR_PAGES = 140
YEAR_REFRESH_S = 43200  # 12 hours

_NEXT_RE = re.compile(r'<([^>]+)>;\s*rel="next"')


def _dt(value: str):
    try:
        return dt.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def _next_link(header: str):
    match = _NEXT_RE.search(header or "")
    return match.group(1) if match else None


def _walk(ctx, headers, params, max_pages, stop_before=None):
    """Follow Link cursors. Returns (records, pages_read, exhausted).

    `exhausted` means we reached the end of the range rather than running out
    of page budget.
    """
    records = []
    next_url = None
    pages = 0
    for _ in range(max_pages):
        if next_url:
            resp = ctx.session.get(next_url, timeout=ctx.timeout, headers=headers)
        else:
            resp = ctx.session.get(URL, timeout=ctx.timeout, headers=headers, params=params)
        resp.raise_for_status()
        batch = resp.json()
        pages += 1
        if not isinstance(batch, list) or not batch:
            return records, pages, True
        records.extend(batch)

        if stop_before is not None:
            oldest = _dt(batch[-1].get("published_at"))
            if oldest and oldest < stop_before:
                return records, pages, True

        next_url = _next_link(resp.headers.get("Link"))
        if not next_url:
            return records, pages, True
    return records, pages, False


def _severity_of(advisory) -> str:
    return (advisory.get("severity") or "unknown").upper()


def _crit_high_pct(counter, total: int) -> int:
    if not total:
        return 0
    return round(100.0 * (counter["CRITICAL"] + counter["HIGH"]) / total)


class AdvisorySource(Source):
    name = "advisories"

    def fetch(self, ctx):
        headers = ctx.github_headers()
        now = dt.datetime.now(dt.timezone.utc)
        params = {"per_page": PAGE_SIZE, "sort": "published", "direction": "desc",
                  "type": "reviewed"}
        base_cutoff = now - dt.timedelta(days=BASE_DAYS)
        raw, pages, base_complete = _walk(ctx, headers, params, BASE_PAGES,
                                          stop_before=base_cutoff)
        log.info("advisories: %d records over %d page(s)%s", len(raw), pages,
                 "" if base_complete else " (page budget reached)")
        items = []
        cwe_counter = Counter()
        cwe_names = {}
        eco_counter = Counter()
        sev_counter = Counter()

        for a in raw:
            published = _dt(a.get("published_at"))
            age_h = (now - published).total_seconds() / 3600.0 if published else 1e9
            severity = _severity_of(a)
            vulns = a.get("vulnerabilities") or []
            pkg = (vulns[0].get("package") or {}) if vulns else {}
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

        windows = self._short_windows(items)
        if not base_complete:
            # The walk stopped on the page cap before reaching 30 days, so the
            # 30d total is an undercount. Drop it rather than show a wrong
            # number; 24h and 7d are still well inside what we read.
            windows.pop("30d", None)

        year = self._year_block(ctx, headers, now)
        if year and not year.get("partial"):
            windows["1y"] = {
                "count": year["count"],
                "crit_high_pct": year["crit_high_pct"],
                "series": year["monthly"],
            }

        payload = {
            "items": items[:60],
            "fetched": len(items),
            "count_24h": windows["24h"]["count"],
            "count_7d": windows["7d"]["count"],
            "count_30d": (windows.get("30d") or {}).get("count", len(items)),
            "crit_high_pct": _crit_high_pct(sev_counter, len(items)),
            "by_severity": dict(sev_counter),
            "by_ecosystem": eco_counter.most_common(8),
            "cwe_counts": cwe_counter.most_common(12),
            "cwe_names": cwe_names,
            "daily": ((windows.get("30d") or {}).get("series") or
                      windows["7d"]["series"])[-14:],
            "windows": windows,
        }
        if year:
            payload["year"] = year
        return payload

    def _short_windows(self, items) -> dict:
        """Exact 24h / 7d / 30d counts plus their volume series."""
        hourly = [0] * 24
        daily7 = [0] * 7
        daily30 = [0] * 30
        sev = {"24h": Counter(), "7d": Counter(), "30d": Counter()}
        totals = {"24h": 0, "7d": 0, "30d": 0}

        for item in items:
            age_h = item["age_h"]
            severity = item["severity"]
            if age_h <= 24:
                hourly[23 - min(23, int(age_h))] += 1
                totals["24h"] += 1
                sev["24h"][severity] += 1
            if age_h <= 24 * 7:
                daily7[6 - min(6, int(age_h // 24))] += 1
                totals["7d"] += 1
                sev["7d"][severity] += 1
            if age_h <= 24 * 30:
                daily30[29 - min(29, int(age_h // 24))] += 1
                totals["30d"] += 1
                sev["30d"][severity] += 1

        return {
            "24h": {"count": totals["24h"], "series": hourly,
                    "crit_high_pct": _crit_high_pct(sev["24h"], totals["24h"])},
            "7d": {"count": totals["7d"], "series": daily7,
                   "crit_high_pct": _crit_high_pct(sev["7d"], totals["7d"])},
            "30d": {"count": totals["30d"], "series": daily30,
                    "crit_high_pct": _crit_high_pct(sev["30d"], totals["30d"])},
        }

    def _year_block(self, ctx, headers, now):
        """Walk back a year, but only twice a day; carry the result forward.

        ~3600 records is 36+ requests, which would blow the unauthenticated
        60/hr budget if it ran on every 15-minute refresh.
        """
        previous = (ctx.results.get(self.name) or {}).get("year")
        mode = str(ctx.cfg.get("data.advisory_year", "auto")).lower()
        has_token = bool((ctx.cfg.get("data.github_token") or "").strip())
        if mode == "never" or (mode == "auto" and not has_token):
            if not has_token and mode == "auto":
                log.info("1y pulse window skipped: needs data.github_token "
                         "(~120 requests, over the 60/hr anonymous limit)")
            return previous

        interval = float(ctx.cfg.get("data.advisory_year_refresh_seconds", YEAR_REFRESH_S))
        if previous and (time.time() - previous.get("fetched_at", 0)) < interval:
            return previous

        cutoff = now - dt.timedelta(days=365)
        params = {"per_page": PAGE_SIZE, "sort": "published", "direction": "desc",
                  "type": "reviewed", "published": ">=%s" % cutoff.strftime("%Y-%m-%d")}
        try:
            raw, pages, exhausted = _walk(
                ctx, headers, params,
                int(ctx.cfg.get("data.advisory_year_pages", YEAR_PAGES)),
                stop_before=cutoff)
        except Exception as exc:
            # Usually GitHub's 60/hr unauthenticated ceiling. Keep whatever we
            # had rather than dropping the window mid-rotation.
            log.warning("advisory year walk failed: %s", exc)
            return previous
        months = []
        cursor = dt.date(now.year, now.month, 1)
        for _ in range(12):
            months.append((cursor.year, cursor.month))
            cursor = (cursor - dt.timedelta(days=1)).replace(day=1)
        months.reverse()
        index = {ym: i for i, ym in enumerate(months)}

        monthly = [0] * 12
        sev = Counter()
        total = 0
        for a in raw:
            published = _dt(a.get("published_at"))
            if not published or published < cutoff:
                continue
            total += 1
            sev[_severity_of(a)] += 1
            slot = index.get((published.year, published.month))
            if slot is not None:
                monthly[slot] += 1

        log.info("advisories year: %d records over %d page(s)%s",
                 total, pages, "" if exhausted else " (page budget reached)")
        return {
            "count": total,
            "monthly": monthly,
            "crit_high_pct": _crit_high_pct(sev, total),
            "by_severity": dict(sev),
            "fetched_at": time.time(),
            "pages": pages,
            "partial": not exhausted,
        }
