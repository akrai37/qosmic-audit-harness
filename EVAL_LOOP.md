# EVAL_LOOP — how the eval becomes autonomous and self-learning

The runtime harness is replaceable; the eval loop is the moat. Its job is to let a few
humans trust a flood of agent-written audits without reading each one. Here is how it
gets there.

## The two layers, and why they enable autonomy

- **Layer 1 — verifiable (no LLM, ungameable).** Re-derives the facts instead of
  trusting the report: do cited screenshots exist, are all 5 pillars covered, is the
  schema complete, do the technical-check claims survive an independent re-fetch (we
  only penalize *over*-claiming), are cited URLs live or legitimately-broken-by-design.
  This layer needs no human and no model — it is the floor that can never regress.
- **Layer 2 — subjective (rubric judge).** Scores taste — thesis quality, hypothesis
  sharpness, falsifiability, journey-shape fit — against explicit 1–5 anchors in
  `rubric.yaml`. It is *grounded* by Layer 1's facts (it can't praise a report whose
  citations are broken) and *calibrated* against `target_report.md` (if the anchor
  scores below its expected minimum, the judge itself is drifting and says so).

The split is what makes the loop self-improving: Layer 1 is the objective signal that
keeps Layer 2 honest, and `rubric.yaml` is a **data file the system edits to get
smarter without touching code.**

## The flywheel

```
audits ─▶ eval (L1 facts + L2 rubric) ─▶ scored + failure-tagged
   ▲                                              │
   │                                              ▼
harness patch  ◀── cluster failures into patterns ─▶ new rubric item / few-shot
```

1. Every audit is scored and its failures tagged (missing pillar, broken citation,
   off-thesis, wrong journey shape, overclaimed tech check).
2. Failures **cluster** into recurring patterns across stores.
3. Each cluster becomes a concrete, durable fix:
   - a new **Layer 1 check** (objective, permanent), or
   - a new **`rubric.yaml` dimension/anchor** (the judge learns a new taste), or
   - a new **few-shot example** fed back into the reason/write skill (the harness stops
     making the mistake).
4. The patched harness produces better audits → the next round's failures are new and
   higher-order. The floor ratchets up and never falls.

## Where humans enter — and how that surface shrinks

Humans only touch **disagreements**, never the bulk:

- **Now:** a human reviews cases where Layer 2 and reality diverge, and labels novel
  failures the rubric doesn't yet name. Each label becomes a rubric item or a Layer 1
  check — so the *same* disagreement never needs a human twice.
- **Month 1:** the failure taxonomy + rubric mature on a handful of real stores; humans
  spend their time writing checks, not grading audits.
- **Month 2:** Layer 1 catches the bulk automatically; humans review only judge↔reality
  disagreements and calibration drift flags. Auto-patching from clustered failures
  begins (rubric/few-shot edits proposed by the system, human-approved).
- **Month 3:** humans curate the *standard* (the rubric), not the *output*. Onboarding a
  never-seen store is automatic because nothing is store-specific — generality is by
  construction (everything derives from the report + a live re-crawl). The human job has
  moved from "check the work" to "maintain the bar," and the per-audit human cost
  trends to zero.

The meta-eval (judging the judge against the anchor) is what makes shrinking the human
surface *safe*: when the judge drifts, the system flags it and pulls a human back in for
exactly that case — so autonomy increases without quietly degrading.

## The honest gap (the dimension this loop can't close alone)

The eval measures audit **quality**, not market **correctness**. It can prove an
experiment is well-formed, evidence-grounded, falsifiable, and on-thesis — it cannot
prove the proposed change actually lifts revenue. Closing that loop requires the real
outcome signal: experiments shipped on merchant stores, with measured lift flowing back
as the ultimate label. That feedback is what would eventually let Layer 2 learn *which
hypotheses pay off*, not just which are well-argued — turning the eval from a quality
gate into an outcome predictor. Until then, this loop maximizes the best proxy we have,
and is honest about the fact that it's a proxy.
