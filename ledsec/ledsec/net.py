"""HTTP helpers.

All network work happens on the fetch thread. The render loop must never block
on a socket, or the scroll stutters.
"""
from __future__ import annotations

import logging

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)


def session(user_agent: str) -> requests.Session:
    s = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=8)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    s.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
    return s


def get_json(sess, url, timeout=20, headers=None, params=None):
    resp = sess.get(url, timeout=timeout, headers=headers, params=params)
    resp.raise_for_status()
    return resp.json()


def get_text(sess, url, timeout=20, headers=None):
    resp = sess.get(url, timeout=timeout, headers=headers)
    resp.raise_for_status()
    return resp.text
