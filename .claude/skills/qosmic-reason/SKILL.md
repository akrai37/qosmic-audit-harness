---
name: qosmic-reason
description: >-
  Phase 2 of a Qosmic Shopify audit. Over the crawl manifest, form ONE store-level
  thesis, then derive exactly 10 evidence-bound experiments that ladder to it,
  spanning all 5 pillars (Conversion, AOV, Retention, Acquisition, Performance). Use
  after qosmic-crawl and before qosmic-write.
---

# qosmic-reason — from artifacts to a thesis and 10 experiments

## When to use

After `qosmic-crawl`. You have `artifacts/<host>/manifest.json` with screenshots and
text. You need the reasoning that becomes the report.

## The order matters: thesis FIRST, experiments SECOND

This is the difference between a real audit and 10 generic CRO tips. Do not start by
listing ideas.

### Step 1 — Read the artifacts and infer the store

Go surface by surface in the manifest. For each, note what you can *see in the
screenshot/text*:

- **Journey shape.** Does it transact (prices + add-to-cart + working cart) or is it
  retailer-routed (no checkout, `/cart` 404, "find a store")? This changes every
  experiment. zenrojas transacts; gingerpeople is retailer-routed. Infer, don't assume.
- **The proof and the leak.** Where does the store create intent (reviews, awards,
  "#1 selling", health claims, strong content) and where does that intent hit
  friction or a dead end (no buying box, empty Where-To-Buy, 404, choice overload)?
- **The under-commercialized asset.** Recipes, education, blog, bulk — content that
  pulls traffic but isn't wired to a purchase.

### Step 2 — Write ONE thesis sentence

The single highest-level diagnosis, the spine the experiments serve. It names the
asset and the constraint. Examples of the right altitude:

- gingerpeople (anchor): *"Ginger People has the proof; the purchase handoff is
  leaking the demand."*
- a transacting store might be: *"Strong product trust, but the path from category to
  cart asks the shopper to do too much decoding."*

If you can't write this sentence, you haven't read the artifacts hard enough.

### Step 3 — Derive 10 experiments that ladder to the thesis

Each must directly serve or test the thesis. Order them by leverage — the most
structural fix to the core constraint first (the anchor leads with the buying box,
Where-To-Buy, and `/cart`, then moves outward to merchandising and acquisition).

## The 5 pillars — all must appear across the 10

| Pillar | What it moves | Typical experiment |
|---|---|---|
| **Conversion** | % of sessions that buy / take the key action | buying box, clearer PDP, fixed dead-end page |
| **AOV** | average order value | bundles, kits, sampler packs, cross-sell |
| **Retention** | repeat purchase / subscription | routines, reorder, subscribe, post-purchase |
| **Acquisition** | new qualified traffic landing well | need-based landing pages, SEO content surfaces |
| **Performance** | technical/UX speed & reachability | fix 404s, speed, broken paths, image weight |

Aim for roughly 2 per pillar; never zero in any. A retailer-routed store still has
AOV (kits to find in-store) and Retention (routines) plays — adapt, don't skip.

## The 11-field schema (every experiment, no blanks)

Defined in `harness/schema.py`. Each experiment needs:

- **title** — short, action-first ("Add a buying box to every product")
- **pillar** — one of the 5
- **surface** — the page/area affected ("GIN GINS Original PDP")
- **url** — the real URL (mark "(new)" if proposing a new page)
- **evidence** — a real screenshot path from the manifest, or a real URL. MUST resolve.
- **hypothesis** — the causal claim + WHY, grounded in what the artifact shows. Name
  the mechanism ("the page creates intent through proof but the next action is ambiguous").
- **primary_change** — the concrete control→variant change. Specific enough to build.
- **primary_kpi** — the single metric that decides it ("outbound retailer click rate")
- **decision_rule** — falsifiable, with a guardrail ("Ship if KPI improves *without*
  hurting bounce/CVR")
- **expected_lift** — a range ("+12–20%")
- **confidence** — a calibrated % (be honest: structural fixes to obvious dead-ends
  ~80%+, speculative acquisition plays ~70%)

## Quality bar before you hand off to qosmic-write

- Thesis written and every experiment ladders to it.
- All 5 pillars present; ~10 experiments; no blank fields.
- Every `evidence` cites a manifest artifact you actually looked at.
- Hypotheses describe what's *in the screenshot*, not what you imagine. No speculation.
- Confidence values vary and are justified by evidence strength.
