---
name: qosmic-crawl
description: >-
  Phase 1 of a Qosmic Shopify audit. Given a storefront URL, capture a
  representative set of surfaces (homepage, PDPs, collections, cart, key content
  pages) as screenshots + text into artifacts/<host>/manifest.json. Use this first,
  before reasoning, whenever you are asked to audit a Shopify store.
---

# qosmic-crawl — capture the storefront

## When to use

First phase of any audit. You have a Shopify URL and no artifacts yet.

## Run it

```bash
python harness/crawl.py <STORE_URL>
# options: --max-products N (default 2), --max-collections N (default 2)
#          --headed         (visible browser; beats stricter bot protection)
```

This drives the installed system Chrome via Playwright. It:

1. **Discovers surfaces from the store's own structure** — homepage nav first, then
   `/sitemap.xml` as augmentation. Classifies links into roles (product, collection,
   content) by loose URL patterns so it generalizes beyond clean Shopify paths. The
   `/cart` URL is always probed (it's a universal Shopify destination; a 404 there is
   itself a finding).
2. **Captures each surface**: full-page desktop screenshot, rendered page text, final
   URL, HTTP status, and cheap signals (viewport meta present, JSON-LD present).

## Output — `artifacts/<host>/manifest.json`

```jsonc
{
  "store_url": "https://example.com",
  "surfaces": [
    {
      "role": "product",
      "requested_url": "...",
      "final_url": "...",
      "status": 200,
      "screenshot": "artifacts/example.com/screenshots/01-product-....png",
      "text": "rendered text (truncated)",
      "has_viewport_meta": true,
      "has_jsonld": false,
      "title": "..."
    }
  ]
}
```

## What to check before moving on

- Did the homepage and at least one PDP and one collection capture at status 200?
- If most surfaces are blocked (status 403/None), re-run with `--headed` — the harness
  also auto-retries headed when a headless pass is >50% blocked.
- Note any non-200 surfaces: a 404 on `/cart`, an empty Where-To-Buy page, etc. These
  are *findings*, not just errors — carry them into `qosmic-reason`.

The screenshot paths in the manifest are what every experiment's `evidence` field
cites. No artifact, no claim.
