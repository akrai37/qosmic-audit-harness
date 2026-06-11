"""
competitors.py — light competitor discovery for the audit's competitor table.

Deliberately thin (a logged scope cut): this is NOT a discovery engine. It surfaces
3-4 candidate competitor domains from a keyword search so the reason/write phase has
real names to anchor the comparison table, instead of inventing them. The actual
positioning analysis is done by the agent in the write phase.

Two modes:
  * `suggest_from_search()` — keyless DuckDuckGo HTML search, best-effort.
  * If search yields nothing (network/blocked), the writer falls back to the agent's
    own category knowledge — and notes that it did, per "cite everything / be honest".

Usage:
    python harness/competitors.py "organic loose leaf tea" zenrojas.com
"""

from __future__ import annotations

import re
import sys
from urllib.parse import urlparse

import requests

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"

# Aggregators / marketplaces / the store itself are not useful "competitor brands".
_EXCLUDE = (
    "amazon.", "walmart.", "ebay.", "etsy.", "target.", "wikipedia.", "reddit.",
    "youtube.", "facebook.", "instagram.", "pinterest.", "tiktok.", "shopify.",
    "google.", "yelp.", "trustpilot.", "duckduckgo.", "bing.",
)


def suggest_from_search(category: str, store_domain: str, limit: int = 4) -> list[str]:
    """Return up to `limit` candidate competitor domains for a category.

    Best-effort and keyless; returns [] on any failure so the caller can fall back.
    """
    store_host = urlparse("//" + store_domain.replace("https://", "").replace("http://", "")).path or store_domain
    store_host = store_host.replace("www.", "").strip("/")
    query = f"{category} brands like {store_host}"
    try:
        r = requests.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={"User-Agent": UA},
            timeout=15,
        )
        if r.status_code != 200:
            return []
    except requests.RequestException:
        return []

    # DuckDuckGo HTML wraps real result URLs in a redirect; pull host names out.
    hosts = re.findall(r"uddg=https?%3A%2F%2F([^%&]+)", r.text)
    hosts += re.findall(r'href="https?://([^/"]+)/', r.text)

    out: list[str] = []
    for h in hosts:
        h = h.lower().replace("www.", "")
        if store_host.split(".")[0] in h:
            continue
        if any(x in h for x in _EXCLUDE):
            continue
        if "." not in h or h in out:
            continue
        out.append(h)
        if len(out) >= limit:
            break
    return out


if __name__ == "__main__":
    category = sys.argv[1] if len(sys.argv) > 1 else "organic loose leaf tea"
    domain = sys.argv[2] if len(sys.argv) > 2 else "zenrojas.com"
    found = suggest_from_search(category, domain)
    print(f"Candidate competitors for {domain} ({category}):")
    for d in found:
        print("  -", d)
    if not found:
        print("  (none — writer falls back to the agent's category knowledge, noted in the report)")
