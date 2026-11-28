"""M2 endpoint client policy for the plain-27B endpoint (writer, writer re-write, judge). Reviewer simplification (26 Nov): NO control
file - the endpoint is used whenever it answers.

- Per-person cap: max_in_flight_per_person (default 2) lock-file slots under WORK/locks/endpoint (fcntl, released when the process dies).
- Retry: exponential backoff (2 s, 4 s, ... max 120 s, jittered) on a refused connection, an unreachable host, a timeout, HTTP 429 or any 5xx;
  after `retries` the call raises EndpointWait - the step machine prints WAIT and the same step is run again later (never skipped, never
  failed). Any other HTTP error (400, 401, 404 ...) is a real error and is raised.
The key is never read here; argus_client passes it through."""
from __future__ import annotations

import os
import random
import socket
import time
import urllib.error

import kitpaths as _KP


class EndpointWait(Exception):
    """The endpoint does not answer now; the step waits and is re-run."""


def config():
    import tomllib
    p = os.path.join(_KP.REPO, "endpoints.toml")
    return tomllib.load(open(p, "rb")).get("endpoint", {}) if os.path.exists(p) else {}


ENV_NAMES = ("PREFILL_27B_URL", "PREFILL_27B_KEY", "PREFILL_27B_MODEL")


def dotenv(path=None):
    """The kit root's .env (user decision 27 Nov: teammates configure the shared perf 27B there; it is git-ignored, the kit ships
    .env.example with the names only). KEY=VALUE lines; values are never printed or logged. The process environment wins over .env."""
    path = path or os.path.join(_KP.REPO, ".env")
    out = {}
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.replace("export ", "").strip()] = v.strip().strip('"').strip("'")
    return out


def setting(name, default=""):
    return os.environ.get(name) or dotenv().get(name) or default


def cap():
    """In-flight calls allowed for THIS person: min(per-person cap, total cap). Perf is shared with prefill (user decision 27 Nov):
    per-person default 2; the total (all contributors) is configurable in endpoints.toml or $PREFILL_27B_MAX_IN_FLIGHT_TOTAL - the
    coordinator keeps persons x per-person <= total."""
    per = int(setting("PREFILL_27B_MAX_IN_FLIGHT_PER_PERSON") or config().get("max_in_flight_per_person", 2) or 2)
    total = int(setting("PREFILL_27B_MAX_IN_FLIGHT_TOTAL") or config().get("max_in_flight_total", 12) or 12)
    return max(1, min(per, total))


def _transient(e):
    if isinstance(e, urllib.error.HTTPError):
        return e.code == 429 or e.code >= 500
    return isinstance(e, (TimeoutError, socket.timeout, urllib.error.URLError, ConnectionError))


def call(post, url, key, body, timeout, retries=5, base=2.0, sleep=time.sleep):
    """per-person slot -> post with backoff. Returns (response, slot)."""
    import argus_client as A
    gate = os.path.join(_KP.WORK, "locks", "endpoint")
    last = None
    for attempt in range(retries + 1):
        try:
            with A.slot(gate, slots=range(cap())) as s:
                return post(url, key, body, timeout), s
        except Exception as e:                                   # noqa: BLE001 - classified below
            if not _transient(e):
                raise
            last = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
        if attempt < retries:
            sleep(min(120.0, base * (2 ** attempt)) * (0.5 + random.random() / 2))
    raise EndpointWait(f"the endpoint did not answer ({last}) after {retries} retries")
