"""A small client for the Celcat Calendar web API.

Celcat Calendar has no documented public API. The endpoints below are the
ones the Celcat web app itself calls; they were found by watching its network
traffic in the browser's developer tools. A request sequence that works:

    GET  /cal/?r=<share token>          -> session cookie
    POST /cal/session  {}               -> server-side calendar session
    GET  /cal/resources/ids?1000=<id>.. -> select modules (resource type 1000 = module)
    GET  /cal/events?<id>=1000..        -> every event of the selected modules, as JSON

No browser and no login are needed: the share token is the same one that is
in a "share timetable" link.
"""

from __future__ import annotations

import time
from urllib.parse import urlparse

import requests

from .tls import build_ca_bundle

MODULE = "1000"                  # Celcat resource type for a module (subject)
USER_AGENT = "Mozilla/5.0 (compatible; celcat-timetable-tracker/1.0)"


class CelcatError(RuntimeError):
    """Celcat could not be reached or returned something unusable."""


class CelcatClient:
    def __init__(self, base_url: str, share_token: str, module_ids, session: requests.Session | None = None,
                 retries: int = 3, backoff_seconds: float = 20):
        self.base_url = base_url
        self.share_token = share_token
        self.module_ids = list(module_ids)
        self.retries = retries
        self.backoff = backoff_seconds
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Referer": f"{base_url}?r={share_token}",
        })

    def _ensure_tls(self) -> None:
        """If the server's certificate chain is incomplete, complete it (verification stays on)."""
        try:
            self.session.get(self.base_url, params={"r": self.share_token}, timeout=30)
        except requests.exceptions.SSLError:
            host = urlparse(self.base_url).hostname
            self.session.verify = str(build_ca_bundle(host))
            print(f"{host}: incomplete certificate chain, missing intermediate downloaded via AIA")

    def fetch(self) -> dict:
        """Return Celcat's raw JSON for all configured modules."""
        self._ensure_tls()
        s, base, last_error = self.session, self.base_url, ""
        for attempt in range(1, self.retries + 1):
            try:
                s.get(base, params={"r": self.share_token}, timeout=30)
                s.post(base + "session", json={}, timeout=30)
                s.get(base + "resources/ids", params=[(MODULE, m) for m in self.module_ids], timeout=30)
                r = s.get(base + "events", params=[(m, MODULE) for m in self.module_ids], timeout=60)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    return r.json()
                last_error = f"events endpoint returned HTTP {r.status_code} ({len(r.text)} bytes)"
            except requests.RequestException as exc:
                last_error = f"connection error: {exc}"
            if attempt < self.retries:
                time.sleep(self.backoff * attempt)
        raise CelcatError(last_error)
