# WORKFLOWS — how I actually use coding agents

> A short, honest read on how I work with coding agents day-to-day.

## Tool stack

- **Primary driver: Claude Code** (terminal + IDE extension). It's where I do real work
  because it can run the loop itself — read files, run code, read the output, and correct
  — instead of me copy-pasting between a chat window and a shell.
- **Models by job:** the strongest reasoning model for architecture, ambiguous debugging,
  and anything where being wrong is expensive; a faster model for mechanical edits,
  boilerplate, and search.
- **Plan mode before big changes.** For anything non-trivial I have the agent produce a
  written plan first and I approve it before a line is written — it surfaces bad
  assumptions while they're still cheap to fix.

## Delegation patterns — drive vs. take the wheel

**I let the agent drive:**
- Plumbing and boilerplate — crawlers, file I/O, argument parsing, serialization.
- First drafts of everything — code, docs, tests. Faster to react to a draft than to
  start from a blank file.
- Mechanical refactors and test scaffolding.
- Search and recon across an unfamiliar codebase.

**I always take the wheel on:**
- **Scope and architecture.** Knowing what to cut is the job — keeping the parts that
  don't matter thin so effort goes where the real value is.
- **The core idea.** Key design decisions (e.g. a two-layer eval — objective checks
  anchoring a rubric judge) are mine, not something I let the model default into.
- **Anything irreversible or outward-facing** — commits, pushes, sending anything to a
  third party.
- **Verifying claims the agent makes about its own output.** When it says something works,
  I make it *show* the result, not assert it.

**A production example (Allyvia):** on the settings and billing work for the ERP, the
agent drove the Django REST plumbing and the bulk of the test scaffolding — the settings
module shipped with 91 tests in PR #59 — while I took the wheel on the 2FA flow and the
Stripe billing edge cases, the auth and money paths where a wrong assumption is expensive.

## Custom skills / reusable assets I build

I lean on reusable, progressive-disclosure **skills** and repo-level `CLAUDE.md` files
that encode the quality bars and the "definition of done," so the agent self-checks before
handing back instead of me re-prompting from scratch each time.

Two patterns I carry between projects:
- **Argus** (https://github.com/akrai37/Argus) — an MCP proxy/guard: an interceptor that
  sits between an agent and its MCP servers and blocks prompt injection with a regex pass,
  an LLM-as-judge layer, and JWT scope enforcement.
- **Sentinel** (https://github.com/akrai37/Sentinel) — a two-layer AI-security build whose
  scenario eval harness scores agent behavior across 18 scenarios at F1 0.97.

Both come from the same instinct: build the verification layer into agent systems instead
of trusting their output.

## How I keep agent output reliable

This is the part I care most about — maximum delegation that stays trustworthy:
- **Make correctness checkable by code, not by vibes.** I build "re-verify, don't trust"
  gates into the work — the system re-checks the agent's claims (do cited artifacts exist?
  do the facts hold on a live re-fetch?) instead of taking them on faith.
- **Shared schemas as guardrails.** A single source-of-truth schema imported by both the
  producer and the checker means malformed output fails validation before it can ship —
  the agent can't drift.
- **Small, reviewable diffs and a test/lint gate the agent must pass** before I look.
- **An eval loop where one exists.** For generative output, a scoring loop that turns every
  failure into a durable check is how reliability compounds instead of depending on me
  re-reading everything.    

## A calibration lesson

In this take-home, my eval first scored the provided gold-standard `target_report.md` at
56% — and my instinct was to trust the eval and assume the reference was flawed, which was
backwards. The eval was penalizing honest uncertainty, counting the reference's "Warn" on
an un-inspected check as a failure. Once I fixed it to penalize only over-claiming, the
anchor scored 83%. My rule now: when a judge disagrees with a trusted reference, suspect
the judge first, and calibrate new evals against a known-good example before believing
their scores.
5554444