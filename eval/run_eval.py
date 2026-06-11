"""
run_eval.py — orchestrate the two-layer Qosmic eval into one score card.

  Layer 1 (objective, always runs, no key): re-verifies citations, pillar coverage,
          schema completeness, tech-check claims, URL groundedness.
  Layer 2 (subjective, runs with ANTHROPIC_API_KEY): a rubric judge scores thesis
          quality, hypothesis sharpness, falsifiability, journey-shape fit — anchored
          on rubric.yaml and calibrated against target_report.md.

Layer 1's verified facts are fed INTO the judge so the subjective score can't drift
from objective reality (you can't praise an audit whose citations are broken).

Generality is by construction: everything derives from (report markdown, store URL) +
a live re-crawl. Nothing is gingerpeople-specific. Point it at any audit for any store.

Usage:
    python eval/run_eval.py sample_output/zenrojas.com_audit.md https://zenrojas.com
    python eval/run_eval.py sample_output/zenrojas.com_audit.md https://zenrojas.com --json out.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from eval.layer1_verifiable import run_layer1  # noqa: E402
from eval.layer2_judge import judge_with_calibration  # noqa: E402


def _layer1_facts_for_judge(l1) -> str:
    lines = [f"- {c.name}: {'PASS' if c.passed else 'FAIL'} — {c.detail}" for c in l1.checks]
    return "\n".join(lines)


def run(md_path: str, store_url: str) -> dict:
    md = Path(md_path).read_text()

    # ---- Layer 1 (objective) ----
    l1 = run_layer1(md_path, store_url)
    l1_dict = l1.to_dict()

    # ---- Layer 2 (subjective, anchored on Layer 1's facts) ----
    l2 = judge_with_calibration(md, layer1_facts=_layer1_facts_for_judge(l1))

    # ---- Combined verdict ----
    # Layer 1 is a hard gate (objective failures are non-negotiable); Layer 2 grades
    # quality on top. We report both; the headline blends them only when L2 ran.
    l1_score = l1_dict["score"]                       # 0..1
    verdict = {
        "store_url": store_url,
        "report": md_path,
        "layer1_objective": l1_dict,
        "layer2_subjective": l2,
    }
    if l2.get("status") == "ok":
        l2_score = l2["overall_score_1_5"] / 5.0      # normalize to 0..1
        verdict["headline_score"] = round(0.5 * l1_score + 0.5 * l2_score, 3)
    else:
        verdict["headline_score"] = round(l1_score, 3)
        verdict["headline_note"] = "Layer 2 did not run (" + l2.get("reason", "") + ") — score is Layer 1 only."
    return verdict


def print_card(v: dict):
    print("=" * 70)
    print(f"  QOSMIC AUDIT EVAL — {v['report']}")
    print(f"  store: {v['store_url']}")
    print("=" * 70)

    l1 = v["layer1_objective"]
    n_inc = len(l1.get("inconclusive", []))
    suffix = f"  ({l1.get('scored_checks','?')} checks scored"
    suffix += f", {n_inc} inconclusive)" if n_inc else ")"
    print(f"\nLAYER 1 — objective (re-verify, don't trust):  {l1['score']:.0%}{suffix}")
    for c in l1["checks"]:
        mark = "~" if c.get("inconclusive") else ("✓" if c["passed"] else "✗")
        print(f"  {mark} {c['name']:<24} {c['detail'][:92]}")
    if n_inc:
        print(f"  (~ = could not verify in this environment; excluded from the score, not counted as failures)")

    l2 = v["layer2_subjective"]
    print(f"\nLAYER 2 — subjective (rubric judge):  ", end="")
    if l2.get("status") == "ok":
        print(f"{l2['overall_score_1_5']}/5")
        for d in l2["dimensions"]:
            print(f"  • {d['key']:<28} {d['score']}/5 — {d['rationale'][:80]}")
        print(f"  overall: {l2.get('overall_note','')}")
        cal = l2.get("judge_calibration")
        if cal:
            flag = "⚠ DRIFT" if cal["drift_flag"] else "ok"
            print(f"  judge-calibration vs anchor: {cal['anchor_score']}/5 (min {cal['expected_min']}) [{flag}]")
    else:
        print(f"NOT RUN — {l2.get('reason','')}")

    print("\n" + "-" * 70)
    print(f"  HEADLINE SCORE: {v['headline_score']:.0%}", end="")
    if v.get("headline_note"):
        print(f"   ({v['headline_note']})")
    else:
        print()
    print("-" * 70)


def render_html(v: dict) -> str:
    """Render the verdict as a self-contained HTML scorecard (no external deps)."""
    l1 = v["layer1_objective"]
    l2 = v["layer2_subjective"]
    head = round(v["headline_score"] * 100)
    head_color = "#16a34a" if head >= 85 else ("#d97706" if head >= 60 else "#dc2626")

    def l1_rows():
        out = []
        for c in l1["checks"]:
            if c.get("inconclusive"):
                mark, color, bg = "~", "#6b7280", "#f3f4f6"
            elif c["passed"]:
                mark, color, bg = "✓", "#16a34a", "#f0fdf4"
            else:
                mark, color, bg = "✗", "#dc2626", "#fef2f2"
            out.append(
                f'<tr style="background:{bg}"><td style="color:{color};font-weight:700;'
                f'text-align:center">{mark}</td><td style="font-weight:600">{c["name"]}</td>'
                f'<td style="color:#374151">{c["detail"]}</td></tr>'
            )
        return "".join(out)

    def l2_block():
        if l2.get("status") != "ok":
            return f'<p style="color:#6b7280"><em>Layer 2 not run — {l2.get("reason","")}</em></p>'
        rows = []
        for d in l2["dimensions"]:
            pct = d["score"] / 5 * 100
            bar_color = "#16a34a" if d["score"] >= 4 else ("#d97706" if d["score"] >= 3 else "#dc2626")
            rows.append(
                f'<div style="margin:10px 0"><div style="display:flex;justify-content:space-between">'
                f'<span style="font-weight:600">{d["key"]}</span><span style="font-weight:700;color:{bar_color}">{d["score"]}/5</span></div>'
                f'<div style="background:#e5e7eb;border-radius:6px;height:8px;margin:4px 0"><div style="width:{pct}%;background:{bar_color};height:8px;border-radius:6px"></div></div>'
                f'<div style="color:#6b7280;font-size:13px">{d["rationale"]}</div></div>'
            )
        cal = l2.get("judge_calibration", {})
        cal_html = ""
        if cal:
            flag = "⚠ DRIFT" if cal.get("drift_flag") else "✓ calibrated"
            cal_html = (f'<p style="margin-top:14px;font-size:13px;color:#374151"><b>Judge self-check vs gold standard:</b> '
                        f'{cal.get("anchor_score")}/5 (min {cal.get("expected_min")}) — {flag}</p>')
        return (f'<p style="font-size:22px;font-weight:700">Overall quality: {l2["overall_score_1_5"]}/5</p>'
                + "".join(rows)
                + f'<p style="margin-top:12px;font-style:italic;color:#374151">{l2.get("overall_note","")}</p>'
                + cal_html)

    n_inc = len(l1.get("inconclusive", []))
    inc_note = (f' &nbsp;<span style="color:#6b7280;font-size:13px">({n_inc} check(s) inconclusive — '
                f'excluded, not failed)</span>' if n_inc else "")

    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>Qosmic Audit Eval — {v['store_url']}</title>
<style>body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:820px;margin:32px auto;padding:0 18px;color:#111827}}
table{{border-collapse:collapse;width:100%;font-size:14px}} td{{padding:8px 10px;border-bottom:1px solid #e5e7eb;vertical-align:top}}
h1{{font-size:20px}} h2{{font-size:16px;margin-top:28px;border-bottom:2px solid #111827;padding-bottom:4px}}
.card{{border:1px solid #e5e7eb;border-radius:12px;padding:18px;margin-top:14px}}</style></head><body>
<h1>Qosmic Audit Eval</h1>
<p style="color:#6b7280">report: <code>{v['report']}</code><br>store: <code>{v['store_url']}</code></p>
<div class="card" style="text-align:center">
  <div style="font-size:14px;color:#6b7280;text-transform:uppercase;letter-spacing:1px">Headline score</div>
  <div style="font-size:56px;font-weight:800;color:{head_color}">{head}%</div>
  {f'<div style="color:#6b7280;font-size:13px">{v.get("headline_note","")}</div>' if v.get("headline_note") else ""}
</div>
<h2>Layer 1 — objective fact-checks (re-verify, don't trust){inc_note}</h2>
<p style="color:#6b7280;font-size:13px">{round(l1['score']*100)}% of {l1.get('scored_checks','?')} scored checks pass &nbsp; (✓ pass · ✗ fail · ~ inconclusive)</p>
<table>{l1_rows()}</table>
<h2>Layer 2 — subjective quality (AI judge)</h2>
<div class="card">{l2_block()}</div>
<p style="color:#9ca3af;font-size:12px;margin-top:28px">Generated by the Qosmic eval harness · Layer 1 = code, Layer 2 = rubric judge.</p>
</body></html>"""


def main():
    ap = argparse.ArgumentParser(description="Run the two-layer Qosmic audit eval")
    ap.add_argument("report", help="path to audit .md")
    ap.add_argument("store_url", help="store URL the audit is for")
    ap.add_argument("--json", help="also write the full verdict JSON here")
    ap.add_argument("--html", help="also write a visual HTML scorecard here (open in a browser)")
    args = ap.parse_args()

    v = run(args.report, args.store_url)
    print_card(v)
    if args.json:
        Path(args.json).write_text(json.dumps(v, indent=2))
        print(f"\nfull verdict → {args.json}")
    if args.html:
        Path(args.html).write_text(render_html(v))
        print(f"\nvisual scorecard → {args.html}  (open it in a browser)")


if __name__ == "__main__":
    main()
