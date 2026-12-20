"""HTTP GET with retries for official publisher files.

Transient timeouts, TLS resets, HTTP 429, and 5xx responses are retried.
A 403 is retried with a browser TLS fingerprint, because some agency edges
reject plain urllib. The last error is raised so the caller can keep the
previous saved file.
"""
from __future__ import annotations

import ssl
import time
import urllib.error
import urllib.request

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
RETRY_HTTP = {403, 408, 425, 429, 500, 502, 503, 504}


def _via_cffi(url, timeout, headers):
    from curl_cffi import requests as creq

    response = creq.get(url, impersonate="chrome", timeout=timeout, headers=headers)
    if response.status_code >= 400:
        raise urllib.error.HTTPError(url, response.status_code, "browser fetch failed", hdrs=None, fp=None)
    return response.content


def get_bytes(
    url,
    timeout=90,
    headers=None,
    context=None,
    attempts=4,
    accept="*/*",
):
    """Return the response body. Raises the last error after retries."""
    hdrs = {"User-Agent": DEFAULT_UA, "Accept": accept}
    if headers:
        hdrs.update(headers)
    last = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 403:
                try:
                    return _via_cffi(url, timeout, hdrs)
                except Exception as cffi_exc:  # noqa: BLE001
                    last = cffi_exc
            if exc.code not in RETRY_HTTP or attempt == attempts:
                raise
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, ConnectionError, OSError) as exc:
            last = exc
            if attempt == attempts:
                try:
                    return _via_cffi(url, timeout, hdrs)
                except Exception:
                    raise exc
        wait = min(20, 4 * attempt)
        print(f"  retry {attempt}/{attempts} {url} ({last}) in {wait}s", flush=True)
        time.sleep(wait)
    raise last
