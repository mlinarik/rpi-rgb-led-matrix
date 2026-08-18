"""Headline pulse from a handful of RSS feeds.

Only titles are used - they scroll in the ticker and seed the AppSec Pulse
headline line.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
from urllib.parse import urlparse

from .. import net
from .base import Source

log = logging.getLogger(__name__)

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    text = TAG_RE.sub(" ", text or "")
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'),
                 ("&#39;", "'"), ("&apos;", "'"), ("&nbsp;", " ")):
        text = text.replace(a, b)
    return WS_RE.sub(" ", text).strip()


def _parse(xml: str, source_name: str):
    try:
        import feedparser
    except ImportError:
        feedparser = None

    out = []
    if feedparser is not None:
        parsed = feedparser.parse(xml)
        for entry in parsed.entries[:12]:
            published = ""
            if getattr(entry, "published_parsed", None):
                published = dt.datetime(*entry.published_parsed[:6]).isoformat()
            out.append({
                "title": _clean(getattr(entry, "title", "")),
                "source": source_name,
                "published": published,
            })
        return out

    # Minimal fallback so the board still works without feedparser installed.
    for match in re.finditer(r"<(?:item|entry)\b.*?</(?:item|entry)>", xml, re.S | re.I):
        block = match.group(0)
        title = re.search(r"<title[^>]*>(.*?)</title>", block, re.S | re.I)
        if title:
            out.append({"title": _clean(title.group(1)), "source": source_name, "published": ""})
        if len(out) >= 12:
            break
    return out


class NewsSource(Source):
    name = "news"

    def applies(self, cfg) -> bool:
        return bool(cfg.get("data.feeds"))

    def fetch(self, ctx):
        items = []
        for url in ctx.cfg.get("data.feeds") or []:
            host = urlparse(url).netloc.replace("www.", "").split(".")[0].upper()
            try:
                xml = net.get_text(ctx.session, url, timeout=ctx.timeout)
                items.extend(_parse(xml, host)[:6])
            except Exception as exc:
                log.warning("feed %s failed: %s", url, exc)

        seen = set()
        unique = []
        for item in items:
            key = item["title"].lower()[:60]
            if key and key not in seen:
                seen.add(key)
                unique.append(item)

        unique.sort(key=lambda i: i.get("published") or "", reverse=True)
        return {"items": unique[:24], "count": len(unique)}
