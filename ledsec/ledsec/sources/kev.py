"""CISA Known Exploited Vulnerabilities catalog."""
from __future__ import annotations

import datetime as dt
import logging

from .. import net
from .base import Source

log = logging.getLogger(__name__)

URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def _date(value: str):
    try:
        return dt.date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


class KevSource(Source):
    name = "kev"

    def fetch(self, ctx):
        raw = net.get_json(ctx.session, URL, timeout=ctx.timeout)
        vulns = raw.get("vulnerabilities") or []
        today = dt.date.today()

        entries = []
        for v in vulns:
            added = _date(v.get("dateAdded"))
            entries.append({
                "cve": v.get("cveID", ""),
                "vendor": v.get("vendorProject", ""),
                "product": v.get("product", ""),
                "name": v.get("vulnerabilityName", ""),
                "desc": v.get("shortDescription", ""),
                "action": v.get("requiredAction", ""),
                "added": v.get("dateAdded", ""),
                "due": v.get("dueDate", ""),
                "ransomware": str(v.get("knownRansomwareCampaignUse", "")).lower() == "known",
                "cwes": v.get("cwes") or [],
                "_added_ord": added.toordinal() if added else 0,
            })
        entries.sort(key=lambda e: e["_added_ord"], reverse=True)

        def added_within(days: int) -> int:
            cutoff = today - dt.timedelta(days=days)
            return sum(1 for e in entries if e["_added_ord"] and
                       dt.date.fromordinal(e["_added_ord"]) > cutoff)

        # 30-day add histogram, oldest first, for the pulse sparkline.
        daily = []
        for i in range(29, -1, -1):
            day = today - dt.timedelta(days=i)
            daily.append(sum(1 for e in entries if e["_added_ord"] == day.toordinal()))

        # 12 calendar months, oldest first, for the 1-year pulse window. The
        # catalog carries every dateAdded back to 2021, so this is exact.
        months = []
        cursor = today.replace(day=1)
        for _ in range(12):
            months.append((cursor.year, cursor.month))
            cursor = (cursor - dt.timedelta(days=1)).replace(day=1)
        months.reverse()
        slot = {ym: i for i, ym in enumerate(months)}
        monthly = [0] * 12
        for e in entries:
            if not e["_added_ord"]:
                continue
            day = dt.date.fromordinal(e["_added_ord"])
            i = slot.get((day.year, day.month))
            if i is not None:
                monthly[i] += 1

        overdue = 0
        for e in entries:
            due = _date(e["due"])
            if due and due < today:
                overdue += 1

        return {
            "total": raw.get("count", len(entries)),
            "catalog_version": raw.get("catalogVersion", ""),
            "released": raw.get("dateReleased", ""),
            "recent": [{k: v for k, v in e.items() if k != "_added_ord"} for e in entries[:16]],
            "added_24h": added_within(1),
            "added_7d": added_within(7),
            "added_30d": added_within(30),
            "added_365d": added_within(365),
            "monthly": monthly,
            "ransomware_total": sum(1 for e in entries if e["ransomware"]),
            "overdue": overdue,
            "daily": daily,
        }
