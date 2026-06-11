"""
schema.py — single source of truth for the Qosmic audit report shape.

Both the harness (writer) and the eval (Layer 1) import this module so they can
never drift. If you change the experiment contract, change it here and both sides
move together.

The canonical anchor is target_report.md. The experiment schema below is reverse-
engineered from it: 11 fields per experiment, exp-id is a content hash of the
title (mirrors the `exp-e06feea44fdb` style in the anchor), 10 experiments total,
all 5 pillars represented.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict
from typing import Optional

# ---------------------------------------------------------------------------
# Pillars — the 5 the brief requires the 10 experiments to span.
# ---------------------------------------------------------------------------
PILLARS = ["Conversion", "AOV", "Retention", "Acquisition", "Performance"]

# The 11 fields every experiment must carry (exp-id is derived, not authored).
EXPERIMENT_FIELDS = [
    "title",
    "exp_id",
    "pillar",
    "surface",
    "url",
    "evidence",
    "hypothesis",
    "primary_change",
    "primary_kpi",
    "decision_rule",
    "expected_lift",
    "confidence",
]

REQUIRED_EXPERIMENT_COUNT = 10

# The ~15 standard technical checks the report's tech table must cover. The eval
# re-verifies the cheap ones independently and marks the expensive ones (Lighthouse,
# full link-crawl, deep structured-data validation) as Warn/TODO — coverage is not
# the signal, the "re-verify instead of trust" pattern is.
TECH_CHECKS = [
    "SSL Certificate",
    "HTTPS Redirect",
    "Sitemap",
    "Robots.txt",
    "Critical Pages Loading",
    "Meta Tags & Social Previews",
    "Structured Data",
    "Favicon",
    "Mobile-Friendly",
    "Page Speed Mobile",
    "Page Speed Desktop",
    "Broken Links",
    "Image Optimization",
    "Cookie/Privacy",
    "Checkout Reachable",
]

VALID_STATUSES = {"Pass", "Warn", "Fail"}


# ---------------------------------------------------------------------------
# exp-id derivation — deterministic content hash so the same experiment always
# gets the same id, matching the anchor's `exp-<hex>` convention.
# ---------------------------------------------------------------------------
def make_exp_id(title: str) -> str:
    digest = hashlib.sha1(title.strip().lower().encode("utf-8")).hexdigest()
    return f"exp-{digest[:12]}"


@dataclass
class Experiment:
    title: str
    pillar: str
    surface: str
    url: str
    evidence: str          # screenshot path or URL — MUST resolve (Layer 1 enforces)
    hypothesis: str
    primary_change: str
    primary_kpi: str
    decision_rule: str
    expected_lift: str
    confidence: str        # e.g. "78%"
    exp_id: str = field(default="")

    def __post_init__(self):
        if not self.exp_id:
            self.exp_id = make_exp_id(self.title)

    def missing_fields(self) -> list[str]:
        """Which of the 11 fields are empty/blank. Layer 1 fails the experiment if any."""
        out = []
        for f in EXPERIMENT_FIELDS:
            val = getattr(self, f, None)
            if val is None or (isinstance(val, str) and not val.strip()):
                out.append(f)
        return out

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TechCheck:
    name: str
    status: str            # Pass | Warn | Fail
    detail: str


@dataclass
class CompetitorRow:
    competitor: str
    domain: str
    positioning: str
    makes_easier: str
    store_edge: str
    pattern_to_adapt: str


@dataclass
class AuditReport:
    store_url: str
    thesis: str                          # one-line store-level thesis (drives the exec summary)
    executive_summary: str               # 2-3 prose paragraphs
    experiments: list[Experiment]
    competitors: list[CompetitorRow]
    tech_checks: list[TechCheck]

    # ----- structural validation (the checks Layer 1 mirrors) -----------------
    def pillar_coverage(self) -> set[str]:
        return {e.pillar for e in self.experiments if e.pillar in PILLARS}

    def validate(self) -> list[str]:
        """Return a list of structural problems. Empty list == structurally valid.

        This is intentionally the SAME logic the writer self-checks against and the
        eval's Layer 1 re-runs, so a report that passes the writer passes the eval's
        structural gate by construction.
        """
        problems: list[str] = []

        if len(self.experiments) != REQUIRED_EXPERIMENT_COUNT:
            problems.append(
                f"expected {REQUIRED_EXPERIMENT_COUNT} experiments, found {len(self.experiments)}"
            )

        covered = self.pillar_coverage()
        missing_pillars = [p for p in PILLARS if p not in covered]
        if missing_pillars:
            problems.append(f"pillars not covered: {', '.join(missing_pillars)}")

        for i, e in enumerate(self.experiments):
            if e.pillar not in PILLARS:
                problems.append(f"experiment {i+1} ({e.title!r}): invalid pillar {e.pillar!r}")
            miss = e.missing_fields()
            if miss:
                problems.append(f"experiment {i+1} ({e.title!r}): missing fields {miss}")

        if not self.thesis.strip():
            problems.append("missing store-level thesis")
        if len(self.executive_summary.split()) < 80:
            problems.append("executive summary too thin (< ~80 words / 2-3 paragraphs)")
        if not (3 <= len(self.competitors) <= 4):
            problems.append(f"expected 3-4 competitors, found {len(self.competitors)}")

        for tc in self.tech_checks:
            if tc.status not in VALID_STATUSES:
                problems.append(f"tech check {tc.name!r}: invalid status {tc.status!r}")

        return problems

    def is_valid(self) -> bool:
        return not self.validate()


# ---------------------------------------------------------------------------
# Markdown <-> structured parsing. The writer emits markdown in the anchor's
# shape; the eval needs to parse arbitrary audit markdown back into AuditReport
# so it can score a report it didn't generate. Keep the emit/parse symmetric.
# ---------------------------------------------------------------------------

# Field label -> Experiment attribute, matching the anchor's bold-label lines.
_FIELD_LABELS = {
    "Pillar": "pillar",
    "Affected surface": "surface",
    "URL": "url",
    "Evidence": "evidence",
    "Hypothesis": "hypothesis",
    "Primary change": "primary_change",
    "Primary KPI": "primary_kpi",
    "Decision rule": "decision_rule",
    "Expected lift": "expected_lift",
    "Confidence": "confidence",
}


def parse_experiments_from_markdown(md: str) -> list[Experiment]:
    """Parse experiments out of an audit markdown body in the anchor's format:

        ### exp-<id> — <title>
        **Pillar:** ...
        **Affected surface:** ...
        ...
    """
    experiments: list[Experiment] = []
    # Split on experiment headers: "### exp-xxxx — Title"  (em dash or hyphen)
    blocks = re.split(r"\n###\s+", "\n" + md)
    for block in blocks:
        header_match = re.match(r"(exp-[0-9a-f]+)\s*[—\-]\s*(.+)", block.strip())
        if not header_match:
            continue
        exp_id, title = header_match.group(1), header_match.group(2).splitlines()[0].strip()
        fields = {"title": title, "exp_id": exp_id}
        for label, attr in _FIELD_LABELS.items():
            m = re.search(
                rf"\*\*{re.escape(label)}:\*\*\s*(.+?)(?=\n\*\*|\n###|\Z)",
                block,
                re.DOTALL,
            )
            if m:
                fields[attr] = m.group(1).strip()
        experiments.append(
            Experiment(
                title=fields.get("title", ""),
                pillar=fields.get("pillar", ""),
                surface=fields.get("surface", ""),
                url=fields.get("url", ""),
                evidence=fields.get("evidence", ""),
                hypothesis=fields.get("hypothesis", ""),
                primary_change=fields.get("primary_change", ""),
                primary_kpi=fields.get("primary_kpi", ""),
                decision_rule=fields.get("decision_rule", ""),
                expected_lift=fields.get("expected_lift", ""),
                confidence=fields.get("confidence", ""),
                exp_id=fields.get("exp_id", ""),
            )
        )
    return experiments


def parse_tech_checks_from_markdown(md: str) -> list[TechCheck]:
    """Parse the technical-checks markdown table (| Check | Status | Detail |)."""
    checks: list[TechCheck] = []
    rows = re.findall(r"^\|\s*(.+?)\s*\|\s*(Pass|Warn|Fail)\s*\|\s*(.+?)\s*\|$", md, re.MULTILINE)
    for name, status, detail in rows:
        checks.append(TechCheck(name=name.strip(), status=status.strip(), detail=detail.strip()))
    return checks


if __name__ == "__main__":
    # Smoke test against a tiny hand-built report.
    rep = AuditReport(
        store_url="https://example.com",
        thesis="Demand is strong; the buy path leaks it.",
        executive_summary=" ".join(["word"] * 90),
        experiments=[
            Experiment(
                title=f"Test experiment {i}",
                pillar=PILLARS[i % 5],
                surface="PDP",
                url="https://example.com/x",
                evidence="artifacts/x.png",
                hypothesis="h",
                primary_change="c",
                primary_kpi="k",
                decision_rule="ship if x",
                expected_lift="+5%",
                confidence="70%",
            )
            for i in range(10)
        ],
        competitors=[CompetitorRow("A", "a.com", "p", "e", "edge", "adapt")] * 3,
        tech_checks=[TechCheck(n, "Warn", "n/a") for n in TECH_CHECKS],
    )
    print("exp-id sample:", rep.experiments[0].exp_id)
    print("pillar coverage:", sorted(rep.pillar_coverage()))
    print("validation problems:", rep.validate())
    assert rep.is_valid(), rep.validate()
    print("schema.py self-test OK")
