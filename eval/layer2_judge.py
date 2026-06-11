"""
layer2_judge.py — the subjective layer of the Qosmic eval: a rubric-driven LLM judge.

Layer 1 verifies what's checkable (citations resolve, pillars covered, tech claims
re-verified). Layer 2 scores what isn't: thesis quality, hypothesis sharpness,
decision-rule falsifiability, journey-shape fit — taste. It scores against
`rubric.yaml` (explicit 1-5 anchors per dimension) so it's calibrated, not vibes.

Two design choices that matter:

  * ANCHORED, not floating. The judge is shown the rubric anchors AND can be run
    against target_report.md as a known-good reference (calibration). If the anchor
    scores below `calibration.expected_min_score`, the judge itself is drifting — that
    disagreement is logged for a human, and is how the judge stays honest over time.
  * GROUNDED by Layer 1. run_eval feeds Layer 1's verified facts into the judge prompt
    so the judge can't be talked into praising a report whose citations are broken.

Requires the Anthropic SDK + ANTHROPIC_API_KEY. If the key is absent, the judge
returns status="unavailable" (rather than faking scores) so the score card is honest
about what actually ran — exactly the standard we hold the audits to.

Usage:
    python eval/layer2_judge.py sample_output/zenrojas.com_audit.md
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import yaml


def _load_dotenv():
    """Load KEY=VALUE lines from a .env at the repo root into os.environ (without
    overwriting anything already set). No external dependency — keeps the key out of
    the shell and out of version control (.env is gitignored)."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

RUBRIC_PATH = Path(__file__).resolve().parent / "rubric.yaml"
JUDGE_MODEL = "claude-opus-4-8"   # fall back handled below if unavailable

# Structured-output schema the judge must return — one entry per rubric dimension.
JUDGE_TOOL = {
    "name": "submit_scores",
    "description": "Submit calibrated 1-5 scores with one-line rationale per dimension.",
    "input_schema": {
        "type": "object",
        "properties": {
            "dimensions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string"},
                        "score": {"type": "integer", "minimum": 1, "maximum": 5},
                        "rationale": {"type": "string"},
                    },
                    "required": ["key", "score", "rationale"],
                },
            },
            "overall_note": {"type": "string", "description": "1-2 sentence overall read."},
        },
        "required": ["dimensions", "overall_note"],
    },
}


def load_rubric() -> dict:
    return yaml.safe_load(RUBRIC_PATH.read_text())


def build_prompt(audit_md: str, rubric: dict, layer1_facts: str | None) -> str:
    dims = "\n".join(
        f"- {d['key']} (weight {d['weight']}): {d['question'].strip()}\n"
        f"    5 = {d['anchors'][5]}\n    3 = {d['anchors'][3]}\n    1 = {d['anchors'][1]}"
        for d in rubric["dimensions"]
    )
    facts_block = (
        f"\n\nLAYER-1 VERIFIED FACTS (objective, already checked — weight your scoring "
        f"by these; do not praise what Layer 1 flagged as broken):\n{layer1_facts}\n"
        if layer1_facts else ""
    )
    return f"""You are a calibrated reviewer of Shopify CRO audit reports for Qosmic.
Score the audit below against each rubric dimension on its 1-5 anchors. Be strict and
specific; cite the report when you dock points. A generic, ungrounded, or off-thesis
audit should score low even if it is well-formatted.{facts_block}

RUBRIC:
{dims}

AUDIT REPORT UNDER REVIEW:
---
{audit_md[:18000]}
---

Call submit_scores with one entry per dimension key above, plus an overall_note."""


def weighted_score(scores: list[dict], rubric: dict) -> float:
    w = {d["key"]: d["weight"] for d in rubric["dimensions"]}
    num = sum(s["score"] * w.get(s["key"], 1.0) for s in scores)
    den = sum(w.get(s["key"], 1.0) for s in scores) or 1.0
    return round(num / den, 2)   # on the 1-5 scale


def judge(audit_md: str, layer1_facts: str | None = None) -> dict:
    rubric = load_rubric()
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    # Treat empty OR placeholder keys as "not set" — never crash the eval on a stub key.
    if not api_key or "REPLACE" in api_key or not api_key.startswith("sk-ant-"):
        return {
            "status": "unavailable",
            "reason": "ANTHROPIC_API_KEY not set (or placeholder) — judge not run (scores omitted rather than faked).",
            "dimensions": [d["key"] for d in rubric["dimensions"]],
        }
    try:
        import anthropic
    except ImportError:
        return {"status": "unavailable", "reason": "anthropic SDK not installed (pip install anthropic)."}

    # Any API failure (bad key, rate limit, network) degrades gracefully — Layer 1 still scores.
    try:
        client = anthropic.Anthropic(api_key=api_key)
        prompt = build_prompt(audit_md, rubric, layer1_facts)
        msg = client.messages.create(
            model=JUDGE_MODEL,
            max_tokens=2000,
            tools=[JUDGE_TOOL],
            tool_choice={"type": "tool", "name": "submit_scores"},
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:  # noqa: BLE001 — judge must never take down the eval
        return {"status": "error", "reason": f"judge API call failed: {str(exc)[:160]}"}

    payload = next((b.input for b in msg.content if getattr(b, "type", "") == "tool_use"), None)
    if not payload:
        return {"status": "error", "reason": "judge did not return structured scores"}

    scores = payload["dimensions"]
    overall = weighted_score(scores, rubric)
    expected_min = rubric.get("calibration", {}).get("expected_min_score")
    return {
        "status": "ok",
        "model": JUDGE_MODEL,
        "overall_score_1_5": overall,
        "overall_note": payload.get("overall_note", ""),
        "dimensions": scores,
        "calibration_expected_min": expected_min,
    }


def judge_with_calibration(audit_md: str, layer1_facts: str | None = None) -> dict:
    """Judge the audit AND (cheaply) check the judge against the anchor. If the anchor
    scores below its expected minimum, the judge is drifting — flag for a human. This
    is the 'who judges the judge' meta-eval."""
    result = judge(audit_md, layer1_facts)
    if result.get("status") != "ok":
        return result
    rubric = load_rubric()
    ref_path = Path(rubric.get("calibration", {}).get("reference_report", ""))
    expected_min = rubric.get("calibration", {}).get("expected_min_score")
    if ref_path.exists() and expected_min:
        anchor_result = judge(ref_path.read_text())
        if anchor_result.get("status") == "ok":
            anchor_score = anchor_result["overall_score_1_5"]
            result["judge_calibration"] = {
                "anchor_score": anchor_score,
                "expected_min": expected_min,
                "drift_flag": anchor_score < expected_min,
                "note": (
                    "anchor scored below expected — JUDGE MAY BE DRIFTING, route to human"
                    if anchor_score < expected_min
                    else "judge calibrated against anchor"
                ),
            }
    return result


def main():
    if len(sys.argv) < 2:
        print("usage: python eval/layer2_judge.py <audit.md>", file=sys.stderr)
        sys.exit(2)
    md = Path(sys.argv[1]).read_text()
    print(json.dumps(judge(md), indent=2))


if __name__ == "__main__":
    main()
