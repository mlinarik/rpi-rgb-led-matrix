from __future__ import annotations

import logging

log = logging.getLogger(__name__)


class FetchContext:
    """Everything a source needs, including whatever earlier sources produced."""

    def __init__(self, session, cfg, results):
        self.session = session
        self.cfg = cfg
        self.results = results

    @property
    def timeout(self) -> int:
        return int(self.cfg.get("data.http_timeout", 20))

    def github_headers(self) -> dict:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        token = (self.cfg.get("data.github_token") or "").strip()
        if token:
            headers["Authorization"] = "Bearer " + token
        return headers


class Source:
    name = "source"
    enabled = True

    def applies(self, cfg) -> bool:
        return True

    def fetch(self, ctx: FetchContext) -> dict:
        raise NotImplementedError
