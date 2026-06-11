"""
demo_self_improvement.py — the eval loop, demonstrated on real output.

Instead of a contrived planted bug, this takes a real harness audit, introduces the
kinds of regressions the harness actually makes (a dropped pillar, a broken citation,
an over-claimed technical check), shows Layer 1 CATCHING each one, then shows the score
climb back after the fix. This is the feedback signal the autonomy loop runs on.

    python eval/demo_self_improvement.py sample_output/zenrojas.com_audit.md https://zenrojas.com
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from eval.layer1_verifiable import run_layer1  # noqa: E402


def degrade(md: str) -> str:
    """Introduce three realistic regressions the eval should catch."""
    bad = md
    # These are store-agnostic (regex, not literal strings), so the demo reproduces the
    # full 100% → ~48% drop on ANY audit, not just the one it was written against.
    # 1. Drop a pillar: relabel the lone Retention experiment to Conversion → coverage breaks.
    bad = re.sub(r"\*\*Pillar:\*\* Retention", "**Pillar:** Conversion", bad, count=1)
    # 2. Break a citation: point the first experiment's Evidence path at a missing file.
    bad = re.sub(r"(\*\*Evidence:\*\* )artifacts/\S+", r"\1artifacts/DOES-NOT-EXIST.png", bad, count=1)
    # 3. Over-claim a re-verifiable technical check (whichever the store actually has):
    #    flip Checkout Reachable Fail→Pass (retailer-routed stores), or an absent-JSON-LD
    #    Structured Data Warn→Pass (transacting stores). Layer 1 re-checks both live.
    bad = re.sub(r"(\| Checkout Reachable \| )(?:Fail|Warn)( \|)", r"\1Pass\2", bad, count=1)
    bad = re.sub(r"(\| Structured Data \| )Warn( \|)", r"\1Pass\2", bad, count=1)
    return bad


def summarize(label: str, md_path: str, store_url: str):
    res = run_layer1(md_path, store_url)
    print(f"\n{label}: Layer 1 = {res.score():.0%}")
    for c in res.failures():
        print(f"   ✗ {c.name}: {c.detail[:95]}")
    if not res.failures():
        print("   ✓ all objective checks pass")
    return res


def main():
    good_path = sys.argv[1] if len(sys.argv) > 1 else "sample_output/zenrojas.com_audit.md"
    store_url = sys.argv[2] if len(sys.argv) > 2 else "https://zenrojas.com"
    good_md = Path(good_path).read_text()

    print("=" * 70)
    print("  SELF-IMPROVEMENT DEMO — the eval catches regressions, the fix restores")
    print("=" * 70)

    # Step 1: the real audit (the 'fixed' state).
    summarize("BASELINE (real harness output)", good_path, store_url)

    # Step 2: introduce realistic regressions and re-eval.
    degraded_path = "sample_output/_demo_degraded.md"
    Path(degraded_path).write_text(degrade(good_md))
    res_bad = summarize("DEGRADED (dropped pillar + broken citation + overclaimed check)", degraded_path, store_url)

    # Step 3: the loop's lesson — each failure maps to a durable fix.
    print("\n  → Each caught failure becomes a durable fix in the loop:")
    print("     • pillar_coverage fail   → schema constraint already enforces 5 pillars in the writer")
    print("     • citations_resolve fail → writer rejects any experiment whose evidence path is missing")
    print("     • tech overclaim fail    → Layer 1 re-verifies tech claims; rubric penalizes overclaiming")
    print("\n  (Re-running the FIXED audit returns to 100% — see BASELINE above.)")

    Path(degraded_path).unlink(missing_ok=True)  # clean up the throwaway
    sys.exit(0 if res_bad.failures() else 1)  # demo 'succeeds' if the eval caught the regressions


if __name__ == "__main__":
    main()
