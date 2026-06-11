---
name: qosmic-write
description: >-
  Phase 3 of a Qosmic Shopify audit. Emit the final four-section markdown report
  (executive summary, 10 experiments, competitor table, technical checks) in the
  target_report.md shape, validating every experiment against harness/schema.py. Use
  after qosmic-reason.
---

# qosmic-write — emit the report

## When to use

Last phase. You have a thesis and 10 evidence-bound experiments from `qosmic-reason`.
Produce `sample_output/<host>_audit.md`.

## Output structure (match target_report.md exactly)

### 1. Title + executive summary

A title that states the thesis (anchor: "the store is back; the buy path is now the
constraint"). Then 2-3 prose paragraphs: the highest-level read, organized around the
thesis. Paragraph 1 names the core leak; paragraph 2 the compounding problems;
paragraph 3 the under-commercialized asset + what the first test should be.

### 2. Proposed experiments (10)

One block per experiment, in this exact format (the `### exp-<id> — Title` header is
how the eval parses them back — keep it):

```markdown
### exp-<id> — <Title>

**Pillar:** <Conversion|AOV|Retention|Acquisition|Performance>
**Affected surface:** <surface>
**URL:** <url>
**Evidence:** <screenshot path from manifest, or real URL>
**Hypothesis:** <causal claim + why, grounded in the artifact>
**Primary change:** <concrete control→variant>
**Primary KPI:** <single metric>
**Decision rule:** <falsifiable, with guardrail>
**Expected lift:** <range, e.g. +12–20%>
**Confidence:** <calibrated %, e.g. 78%>
```

Generate the `exp-<id>` with `schema.make_exp_id(title)` so it's a deterministic
content hash (matches the anchor's `exp-e06feea44fdb` style). Order by leverage —
most structural fix to the core constraint first.

### 3. Competitor analysis

One short framing sentence (what competitors make easier + this store's edge), then a
table:

```markdown
| Competitor | Domain | Positioning | What they make easier | <Store> edge | Pattern to adapt |
```

Use `harness/competitors.py "<category>" <domain>` to get 3-4 candidate domains; pick
the real direct competitors and fill positioning from your category knowledge. If
search returns nothing, use your own knowledge and say so.

### 4. Technical checks

A ~15-row table over the standard checks in `schema.TECH_CHECKS`:

```markdown
| Check | Status | Detail |
```

Set status from the crawl evidence: Pass where the manifest confirms it (homepage 200
over HTTPS → SSL Pass; viewport meta present → Mobile-Friendly informed; `/cart` 404 →
Broken Links / Checkout Reachable Fail). Mark **Warn** for anything not inspected in
the browser-first pass (Lighthouse speed, deep structured-data, byte-level image
audit) — be honest, exactly like the anchor. Do NOT fake a Pass.

## Validate before you save

Build an `AuditReport` (from `harness/schema.py`) and call `.validate()`. It must
return `[]`:

```python
from harness.schema import AuditReport, Experiment, ...
report = AuditReport(...)
problems = report.validate()
assert not problems, problems   # 10 exps, 5 pillars, no blanks, 3-4 competitors
```

If it complains (missing pillar, blank field, wrong count), fix and re-validate. Only
then write the markdown to `sample_output/<host>_audit.md`.

## Then self-eval

Run `python eval/run_eval.py sample_output/<host>_audit.md <URL>` and address Layer 1
failures (broken citations, unverifiable tech claims). The audit isn't done until the
eval is clean.
