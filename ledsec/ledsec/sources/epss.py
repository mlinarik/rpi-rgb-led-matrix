"""FIRST.org EPSS - probability a CVE is exploited in the next 30 days.

Two jobs: the global top-risk leaderboard, and per-CVE enrichment for the CVEs
that KEV and the advisory feed already surfaced.
"""
from __future__ import annotations

import logging

from .. import net
from .base import Source

log = logging.getLogger(__name__)

URL = "https://api.first.org/data/v1/epss"
CHUNK = 80


def _rows(payload):
    out = []
    for row in (payload or {}).get("data") or []:
        try:
            out.append({
                "cve": row.get("cve", ""),
                "epss": float(row.get("epss", 0) or 0),
                "percentile": float(row.get("percentile", 0) or 0),
            })
        except (TypeError, ValueError):
            continue
    return out


class EpssSource(Source):
    name = "epss"

    def fetch(self, ctx):
        top = []
        try:
            payload = net.get_json(ctx.session, URL, timeout=ctx.timeout,
                                   params={"order": "!epss", "limit": 60})
            top = _rows(payload)
        except Exception as exc:
            log.warning("EPSS leaderboard unavailable: %s", exc)

        # Enrich whatever the other feeds turned up.
        wanted = []
        kev = ctx.results.get("kev") or {}
        for entry in kev.get("recent") or []:
            if entry.get("cve"):
                wanted.append(entry["cve"])
        adv = ctx.results.get("advisories") or {}
        for item in adv.get("items") or []:
            if item.get("cve"):
                wanted.append(item["cve"])

        seen = set()
        wanted = [c for c in wanted if not (c in seen or seen.add(c))][:240]

        by_cve = {r["cve"]: r for r in top}
        for i in range(0, len(wanted), CHUNK):
            chunk = wanted[i:i + CHUNK]
            try:
                payload = net.get_json(ctx.session, URL, timeout=ctx.timeout,
                                       params={"cve": ",".join(chunk), "limit": CHUNK})
                for row in _rows(payload):
                    by_cve[row["cve"]] = row
            except Exception as exc:
                log.warning("EPSS enrichment chunk failed: %s", exc)
                break

        scored = [r for r in by_cve.values() if r["epss"] > 0]
        # Average only over the CVEs the other feeds surfaced. Including the
        # leaderboard would pin it near 1.0 and say nothing.
        enriched = [by_cve[c]["epss"] for c in wanted
                    if c in by_cve and by_cve[c]["epss"] > 0]
        avg = sum(enriched) / len(enriched) if enriched else 0.0

        # If the leaderboard endpoint refused the sort parameter, synthesise
        # the leaderboard from whatever we did manage to score.
        if not top:
            top = sorted(scored, key=lambda r: r["epss"], reverse=True)[:60]

        return {
            "top": top[:20],
            "by_cve": by_cve,
            "avg": round(avg, 4),
            "scored": len(scored),
        }
