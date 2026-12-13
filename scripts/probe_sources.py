#!/usr/bin/env python3
"""Try official pages from this runner. Always exits 0. Prints what came back."""
from __future__ import annotations

import re
import urllib.error
import urllib.request

URLS = [
    ("mpob-root", "https://bepi.mpob.gov.my/"),
    ("mpob-summary-2026", "https://bepi.mpob.gov.my/stat/web_report1.php?val=202684"),
    ("mpob-summary-2025", "https://bepi.mpob.gov.my/stat/web_report1.php?val=202584"),
    ("mpob-excel", "https://bepi.mpob.gov.my/stat/web_report1.php?excel=Y&val=202684"),
    ("mpob-www", "https://www.mpob.gov.my/"),
    ("mpob-ticker", "https://bepi.mpob.gov.my/ticker/infoticker.php"),
    ("bage-informes", "https://www.bolsadecereales.com/estimaciones-informes"),
    ("bage-pas", "https://www.bolsadecereales.com/pas"),
    ("bage-home", "https://www.bolsadecereales.com/"),
    ("sk-report", "https://www.saskatchewan.ca/crop-report"),
    ("sk-stats", "https://www.saskatchewan.ca/business/agriculture-natural-resources-and-industry/agribusiness-farmers-and-ranchers/market-and-trade-statistics/crops-statistics/crop-report"),
    ("ab-report", "https://www.alberta.ca/crop-reports"),
    ("ab-alberta", "https://www.alberta.ca/alberta-crop-report"),
    ("mb-report", "https://www.gov.mb.ca/agriculture/crops/seasonal-reports/crop-report/"),
    ("mb-index", "https://www.gov.mb.ca/agriculture/crops/seasonal-reports/crop-report/index.html"),
]

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            blob = resp.read(250000)
            return resp.status, resp.headers.get("content-type", ""), blob, ""
    except urllib.error.HTTPError as exc:
        body = exc.read(4000)
        return exc.code, exc.headers.get("content-type", "") if exc.headers else "", body, ""
    except Exception as exc:
        return 0, "", b"", f"{type(exc).__name__}: {exc}"


def hints(blob: bytes):
    text = blob.decode("utf-8", "replace")
    low = text.lower()
    found = []
    for word in ("crude palm", "closing stock", "xlsx", ".xls", "excel", "pdf", "crop report", "good", "excellent", "seeded", "harvest", "table", "csv"):
        if word in low:
            found.append(word)
    links = re.findall(r'href="([^"]+\.(?:xlsx|xls|csv|pdf))"', text, re.I)
    return found[:12], links[:8], text[:240].replace("\n", " ")


def main():
    print("probe start", flush=True)
    for name, url in URLS:
        code, ctype, blob, err = fetch(url)
        words, links, sample = hints(blob)
        print(f"\n== {name} HTTP {code} {ctype} {len(blob)} bytes {err}", flush=True)
        print(f"   url {url}", flush=True)
        if words:
            print(f"   words {words}", flush=True)
        if links:
            print(f"   files {links}", flush=True)
        if sample.strip():
            print(f"   sample {sample[:180]}", flush=True)
    # A second pass with curl_cffi if the plain client was blocked.
    try:
        from curl_cffi import requests as creq
    except ImportError:
        print("\nno curl_cffi", flush=True)
        return
    print("\n== curl_cffi retry of the blocked ones", flush=True)
    for name, url in URLS:
        try:
            response = creq.get(url, impersonate="chrome", timeout=40)
            blob = response.content[:200000]
            words, links, sample = hints(blob)
            print(f"\n== cffi {name} HTTP {response.status_code} {len(blob)}", flush=True)
            if words:
                print(f"   words {words}", flush=True)
            if links:
                print(f"   files {links}", flush=True)
            print(f"   sample {sample[:180]}", flush=True)
        except Exception as exc:
            print(f"\n== cffi {name} FAIL {type(exc).__name__}: {exc}", flush=True)


if __name__ == "__main__":
    main()
