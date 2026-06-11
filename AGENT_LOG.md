# AGENT_LOG

Honest record of how this was built: time per part, how I drove the coding agent, where
it drove vs. where I took the wheel, and what I deliberately cut. The whole thing was
built through Claude Code.

## Time per part

| Part | Spent | Notes |
|---|---|---|
| Recon + plan | ~0.5h | Read README + `target_report.md`; grounded against both stores (found gingerpeople 403s plain fetches, zenrojas transacts); agreed the thin-harness/deep-eval architecture in plan mode |
| Part 1 — runtime harness | ~1.5h | `crawl.py` (incl. bot-protection handling), `schema.py`, `competitors.py`, the three skills, `CLAUDE.md` |
| Part 2 — eval system | ~1.5h | Layer 1 + Layer 2 + `rubric.yaml` + orchestrator + self-improvement demo; calibrated against the anchor |
| Sample audits + writeups | ~0.5h | Generated both audits from real crawl artifacts; `EVAL_LOOP.md`, README, this log |
| **Total** | **~4h** (ceiling 5h) | |

## How I drove the agent (and where I took the wheel)

**Agent drove** (I reviewed, didn't hand-write):
- Crawl plumbing — Playwright surface discovery, screenshots, manifest.
- All of the eval Python — Layer 1 checks, the rubric-judge scaffold, the orchestrator.
- First drafts of both audits from the crawl artifacts.

**I took the wheel on** (the decisions that needed judgment):
- **Strategy:** thin harness, deep eval — I stopped the agent from over-investing in the
  crawler when the brief weights the eval loop heavier. Deliberate scope cuts (below).
- **The eval's core idea:** two layers — objective verifiable checks anchoring a
  calibrated rubric judge — instead of "just use an LLM as a judge."
- **The calibration fix:** my eval first scored the anchor at 56%. I caught that it was
  *penalizing honesty* (an honest "Warn" counted as a contradiction with a verified
  "Pass") and re-defined the check to penalize only *over*-claiming. The anchor moved to
  a correct 83%.
- **Bot-protection handling:** gingerpeople 403s plain fetches and rate-limits the
  browser; I directed the discovery-through-the-browser + warmup-retry + headed-fallback
  approach rather than accepting a 2-surface crawl.
- **Thesis-first audits:** I made the agent form one store-level thesis from the
  screenshots *before* writing experiments, so the audits have a spine instead of being
  10 generic CRO tips.

## Representative prompts I used

The prompts that drove the build, in arc order (lightly condensed):

1. *"Analyse the case study and tell me what it's actually asking and where the points
   are before we build anything."*
2. *"Plan this as thin harness, deep eval. Hybrid: Claude Code skills for the harness,
   Python for the eval. Full build, ready to execute."*
3. *"Build the crawl phase: discover surfaces from the store's own sitemap + nav, never
   hardcode paths; screenshot each; emit a manifest. It has to work on a bot-protected
   store, not just a clean one."*
4. *"The eval has to score audits for stores it's never seen. Split it: objective checks
   in code, a rubric judge for taste, and make the judge calibrate against the anchor."*
5. *"My eval scores the anchor at 56% — that's wrong, the anchor is the gold standard.
   Find why and fix the calibration."*
6. *"Generate the zenrojas audit grounded in the actual screenshots — form one thesis
   first, then derive the 10 experiments across all 5 pillars. No generic tips."*
7. *"Show the eval loop working on real output, not a contrived bug — degrade a real
   audit, prove the eval catches it."*

## Deliberate scope cuts (built as pattern, not silently dropped)

- **Layer 1:** Lighthouse page speed, full broken-link crawl, deep JSON-LD validation —
  pattern shown on the cheap checks; expensive ones marked Warn + TODO in code.
- **Crawl:** desktop-only screenshots; mobile via a cheap viewport-meta check (matches
  the anchor's browser-first, mobile-as-Warn stance).
- **Competitors:** keyless search suggester + agent category knowledge, not a discovery
  engine.
- **Surfaces:** representative set (≤2 PDPs / ≤2 collections + cart + content), not an
  exhaustive crawl.
- **Layer 2 judge:** optional, runs when `ANTHROPIC_API_KEY` is set. The code reports
  "not run" rather than faking scores if no key is present. In my final local run I set a
  key, executed the judge, and committed the generated scorecard.

## Verified results

- Crawl runs on both `gingerpeople.com` (bot-protected) and `zenrojas.com` (clean) — 10
  surfaces each, no store-specific code.
- Both generated audits pass the core deterministic Layer 1 gates: 10 experiments, all 5
  pillars, complete schema, and local screenshot citations resolving. With the stores
  healthy, both score in the mid-90s overall (gingerpeople ~98%, zenrojas ~96%). The two
  network-dependent checks (live URL liveness and technical re-verification) are reported
  separately and may pass, fail, or go inconclusive depending on bot protection and store
  availability — in one earlier Zen Rojas run the store returned 503s and the eval flagged
  the live-site mismatch, which is exactly the re-verify-don't-trust behavior I wanted, not
  a flaw in the audit.
- The eval scores the anchor `target_report.md` at **83%** — only `citations_resolve`
  fails, because its screenshots live in Qosmic's internal infra, not on disk here. That
  the anchor *doesn't* score 100% is the point: the eval re-verifies rather than rubber-stamps.
- The self-improvement demo catches three seeded regressions (dropped pillar, broken
  citation, over-claimed tech check): 100% → 48%.

## The honest gap

The eval measures audit **quality**, not market **correctness**. It can prove an
experiment is well-formed, grounded, falsifiable, and on-thesis — it cannot prove the
proposed change actually lifts revenue. Closing that needs real merchant lift data as
the ultimate label (see `EVAL_LOOP.md`).
