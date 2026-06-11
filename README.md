# Qosmic runtime audit harness + eval — how to run

URL in → CRO audit out, plus a two-layer eval that scores any audit for any Shopify
store. The harness is deliberately thin (Claude Code skills + minimal Python); the
weight is in the eval loop. See `EVAL_LOOP.md` for the autonomy story and
`target_report.md` for the calibration bar.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium      # or rely on the installed system Chrome (channel="chrome")
export ANTHROPIC_API_KEY=sk-...  # only needed for the Layer 2 judge
```

## Run an audit (the three phases)

The runtime is "a coding agent + the skills in `.claude/skills/`." A coding agent reads
`CLAUDE.md`, then:

```bash
# Phase 1 — crawl: discover surfaces from the store's own sitemap/nav, screenshot them
python harness/crawl.py https://zenrojas.com
#   → artifacts/zenrojas.com/manifest.json (+ screenshots/)

# Phases 2-3 — reason + write: the agent follows .claude/skills/qosmic-reason and
#   qosmic-write over the manifest to produce sample_output/<host>_audit.md
#   (thesis-first, 10 experiments across 5 pillars, every claim citing an artifact).
```

`harness/schema.py` is the single source of truth for the report shape, shared by the
writer and the eval so they can't drift.

## Score an audit (the eval — runs on any store, seen or unseen)

```bash
python eval/run_eval.py sample_output/zenrojas.com_audit.md https://zenrojas.com
```

- **Layer 1 (objective, no key):** re-verifies citations resolve, 5/5 pillar coverage,
  schema completeness, technical-check claims (independent re-fetch; only over-claiming
  is penalized), and URL groundedness.
- **Layer 2 (subjective, needs key):** a rubric judge (`eval/rubric.yaml`) scores thesis
  quality, hypothesis sharpness, falsifiability, journey-shape fit — grounded by Layer 1
  and calibrated against `target_report.md`. Without a key it reports "not run" rather
  than faking scores.

## See the loop in action

```bash
python eval/demo_self_improvement.py sample_output/zenrojas.com_audit.md https://zenrojas.com
```

Takes a real audit, injects the regressions the harness actually makes (dropped pillar,
broken citation, over-claimed tech check), and shows Layer 1 catching each (100% → 48%)
— the feedback signal the autonomy loop runs on.

## What's here

```
CLAUDE.md                     entry point: how an agent becomes the audit agent
.claude/skills/qosmic-*/      crawl / reason / write skills (the harness)
harness/crawl.py              Playwright surface discovery + screenshots
harness/schema.py             shared report/experiment schema + validators
harness/competitors.py        light competitor suggester
eval/layer1_verifiable.py     objective checks (the ungameable floor)
eval/layer2_judge.py          rubric judge (Anthropic SDK)
eval/rubric.yaml              the scoring rubric — the artifact that grows over time
eval/run_eval.py              orchestrates both layers → score card
eval/demo_self_improvement.py the loop, demonstrated on real output
sample_output/                generated audits for gingerpeople + zenrojas (pass all Layer 1 gates)
artifacts/                    crawl outputs (manifests + screenshots)
EVAL_LOOP.md                  how the eval becomes autonomous + self-learning
```

## Verified end-to-end

- Crawl runs on both `gingerpeople.com` (bot-protected; stealth + retry + headed
  fallback) and `zenrojas.com` (clean) — 10 surfaces each, no store-specific code.
- Both generated audits pass **all deterministic Layer 1 gates**: exactly 10
  experiments, all 5 pillars, complete schema, and every local screenshot citation
  resolves. On a live local run with network they reach **100%**; the two
  network-dependent checks (live tech re-verification, cited-URL liveness) depend on
  network and the store's bot protection, and the eval reports them **separately** —
  marking them *inconclusive* (excluded from the score) rather than faking a result
  when it can't reach the store. Re-run locally before quoting a number.
- The eval scores the anchor `target_report.md` at **83%** (only failing
  `citations_resolve`, because its screenshots live in Qosmic's internal infra, not on
  disk here) — evidence the eval re-verifies rather than rubber-stamps.
