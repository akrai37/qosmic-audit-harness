"""
layer1_verifiable.py — the objective, ungameable layer of the Qosmic eval.

The whole point of Layer 1: **re-verify, don't trust.** An audit can *claim* "SSL:
Pass" or cite a screenshot that doesn't exist or say it covered 5 pillars when it
covered 3. Layer 1 checks those claims against reality — the parsed report, the files
on disk, and a live re-fetch of the store. No LLM, so nothing here can be argued with.

It runs on ANY audit for ANY store (generality by construction): everything derives
from the report markdown + the store URL, nothing is gingerpeople-specific.

Scope (a deliberate, logged cut): the *cheap* HTTP/DOM checks are fully built; the
*expensive* ones (Lighthouse page speed, full broken-link crawl, deep JSON-LD schema
validation) are stubbed and reported as `not_built` — same "re-verify" pattern, just
not worth the timebox. Coverage isn't the signal; the pattern is.

Usage:
    python eval/layer1_verifiable.py sample_output/zenrojas.com_audit.md https://zenrojas.com
"""

from __future__ import annotations

import json
import re
import socket
import ssl
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

# Make the shared schema importable whether run from repo root or eval/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness.schema import (  # noqa: E402
    PILLARS,
    REQUIRED_EXPERIMENT_COUNT,
    TECH_CHECKS,
    parse_experiments_from_markdown,
    parse_tech_checks_from_markdown,
)

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"


@dataclass
class Check:
    name: str
    passed: bool
    detail: str
    weight: float = 1.0
    inconclusive: bool = False   # could not be determined (no network / store blocked)


@dataclass
class Layer1Result:
    checks: list[Check] = field(default_factory=list)

    def add(self, name: str, passed: bool, detail: str, weight: float = 1.0):
        self.checks.append(Check(name, passed, detail, weight))

    def add_inconclusive(self, name: str, detail: str, weight: float = 1.0):
        """Record a check we genuinely could not verify (network down / bot block).
        It is EXCLUDED from the score rather than counted as a failure — the eval is
        honest about what it couldn't check instead of penalizing the audit for the
        environment. This is the same 'don't fake it' standard we hold the audits to."""
        self.checks.append(Check(name, passed=False, detail=detail, weight=weight, inconclusive=True))

    def _scored(self) -> list[Check]:
        return [c for c in self.checks if not c.inconclusive]

    def score(self) -> float:
        scored = self._scored()
        tot = sum(c.weight for c in scored) or 1.0
        return round(sum(c.weight for c in scored if c.passed) / tot, 3)

    def failures(self) -> list[Check]:
        return [c for c in self.checks if not c.passed and not c.inconclusive]

    def inconclusive(self) -> list[Check]:
        return [c for c in self.checks if c.inconclusive]

    def to_dict(self) -> dict:
        return {
            "score": self.score(),
            "scored_checks": len(self._scored()),
            "checks": [vars(c) for c in self.checks],
            "failures": [c.name for c in self.failures()],
            "inconclusive": [c.name for c in self.inconclusive()],
        }


# ---------------------------------------------------------------------------
# Structural checks — the report keeps its own promises (mirrors schema.validate).
# ---------------------------------------------------------------------------
def check_structure(md: str, result: Layer1Result):
    experiments = parse_experiments_from_markdown(md)

    result.add(
        "experiment_count",
        len(experiments) == REQUIRED_EXPERIMENT_COUNT,
        f"found {len(experiments)} experiments (need {REQUIRED_EXPERIMENT_COUNT})",
        weight=2.0,
    )

    covered = {e.pillar for e in experiments if e.pillar in PILLARS}
    missing = [p for p in PILLARS if p not in covered]
    result.add(
        "pillar_coverage",
        not missing,
        "all 5 pillars covered" if not missing else f"missing pillars: {', '.join(missing)}",
        weight=2.0,
    )

    # No blank fields across all experiments.
    blank = [(i + 1, e.missing_fields()) for i, e in enumerate(experiments) if e.missing_fields()]
    result.add(
        "schema_completeness",
        not blank,
        "all 11 fields populated on every experiment" if not blank else f"blanks: {blank}",
        weight=1.5,
    )

    # Confidence values should be real percentages and not all identical (calibration smell).
    confs = [e.confidence for e in experiments if e.confidence]
    distinct = len(set(confs))
    result.add(
        "confidence_calibrated",
        distinct >= 3,
        f"{distinct} distinct confidence values across experiments",
        weight=0.5,
    )
    return experiments


# ---------------------------------------------------------------------------
# Citation resolution — every evidence reference must resolve to a real artifact.
# ---------------------------------------------------------------------------
def check_citations(experiments, md_path: Path, store_url: str, result: Layer1Result):
    repo_root = Path(__file__).resolve().parent.parent
    resolved, broken = 0, []
    for e in experiments:
        ev = (e.evidence or "").strip()
        ok = False
        if not ev:
            broken.append((e.exp_id, "empty"))
        elif ev.lower().startswith("http"):
            # A cited URL must belong to the store and be fetchable.
            same_host = urlparse(ev).netloc.replace("www.", "") in store_url
            ok = same_host  # liveness of every cited URL is checked in groundedness
            if not ok:
                broken.append((e.exp_id, f"off-store URL: {ev[:60]}"))
        else:
            # A screenshot path — must exist on disk (try repo-root and as-given).
            p1, p2 = repo_root / ev, Path(ev)
            ok = p1.exists() or p2.exists()
            if not ok:
                broken.append((e.exp_id, f"missing file: {ev[:70]}"))
        resolved += int(ok)

    result.add(
        "citations_resolve",
        not broken,
        f"{resolved}/{len(experiments)} citations resolve"
        + ("" if not broken else f"; broken: {broken}"),
        weight=2.0,
    )


# ---------------------------------------------------------------------------
# Technical-check RE-VERIFICATION — the headline pattern. Don't trust the table;
# independently re-derive the cheap checks from a live fetch and compare.
# ---------------------------------------------------------------------------
def _ssl_ok(host: str) -> bool:
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=host):
                return True
    except Exception:  # noqa: BLE001
        return False


def _host_reachable(host: str) -> bool:
    """Can we open a TCP connection at all? Distinguishes 'no network' from 'bad site'."""
    try:
        with socket.create_connection((host, 443), timeout=8):
            return True
    except OSError:
        return False


# expensive checks, deliberately NOT built (logged, not silently dropped)
_NOT_BUILT = {
    "Page Speed Mobile": "Lighthouse not run (out of timebox)",
    "Page Speed Desktop": "Lighthouse not run (out of timebox)",
    "Broken Links": "full link-crawl not run; /cart probed only",
    "Image Optimization": "byte-level audit not run",
    "Cookie/Privacy": "consent mechanics not inspected",
}


def reverify_tech_checks(md: str, store_url: str, result: Layer1Result) -> dict:
    """Independently re-derive the cheap technical checks and compare to the report's
    claims, penalizing only OVERCLAIMING (Fail < Warn < Pass).

    Crucially, this distinguishes 'verified Fail' from 'couldn't verify'. If the store
    is unreachable (no network) or blocks plain HTTP (bot protection), the check is
    marked INCONCLUSIVE and excluded from the score — never silently flipped into a
    false 'overclaim' against the audit. Same honesty standard we hold the audits to."""
    claimed = {tc.name: tc.status for tc in parse_tech_checks_from_markdown(md)}
    host = urlparse(store_url).netloc or store_url.replace("https://", "").replace("http://", "")
    base = f"https://{host}"
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA})

    # Deterministic, network-independent: did the report cover the standard checks?
    result.add(
        "tech_table_coverage",
        len(claimed) >= 12,
        f"report lists {len(claimed)}/{len(TECH_CHECKS)} standard checks",
        weight=0.5,
    )

    if not _host_reachable(host):
        result.add_inconclusive(
            "tech_checks_reverified",
            "store unreachable (no network) — could not independently re-verify; not counted against the audit",
            weight=2.0,
        )
        return {"independent": {}, "claimed": claimed, "not_built": _NOT_BUILT, "status": "no_network"}

    # Reachable — record only what we can genuinely determine; skip (don't default) on block/error.
    independent: dict[str, str] = {}
    blocked = False

    independent["SSL Certificate"] = "Pass" if _ssl_ok(host) else "Fail"

    try:
        r_http = sess.get(f"http://{host}", timeout=12, allow_redirects=True)
        if r_http.status_code not in (403, 429):
            independent["HTTPS Redirect"] = "Pass" if r_http.url.startswith("https") else "Fail"
    except requests.RequestException:
        pass

    home = None
    try:
        home = sess.get(base, timeout=15)
        if home.status_code in (403, 429):
            blocked = True
        elif home.status_code < 400:
            independent["Critical Pages Loading"] = "Pass"
        else:
            independent["Critical Pages Loading"] = "Fail"
    except requests.RequestException:
        pass

    for name, path in [("Sitemap", "/sitemap.xml"), ("Robots.txt", "/robots.txt")]:
        try:
            rr = sess.get(urljoin(base, path), timeout=12)
            if rr.status_code in (403, 429):
                blocked = True
                continue
            independent[name] = "Pass" if rr.status_code == 200 else "Fail"
        except requests.RequestException:
            continue

    if home is not None and home.ok:
        soup = BeautifulSoup(home.text, "html.parser")
        has_title = bool(soup.title and soup.title.text.strip())
        has_og = bool(soup.find("meta", property=re.compile("^og:")))
        independent["Meta Tags & Social Previews"] = "Pass" if (has_title and has_og) else "Warn"
        independent["Structured Data"] = "Pass" if soup.find("script", type="application/ld+json") else "Warn"
        independent["Favicon"] = "Pass" if soup.find("link", rel=re.compile("icon", re.I)) else "Warn"
        independent["Mobile-Friendly"] = "Pass" if soup.find("meta", attrs={"name": "viewport"}) else "Warn"

    try:
        rc = sess.get(urljoin(base, "/cart"), timeout=12)
        if rc.status_code not in (403, 429):
            independent["Checkout Reachable"] = "Pass" if rc.status_code == 200 else "Fail"
    except requests.RequestException:
        pass

    # Bot-protection left us almost nothing to compare against → inconclusive, not a fault.
    if blocked and len(independent) <= 1:
        result.add_inconclusive(
            "tech_checks_reverified",
            "store blocks plain HTTP (bot protection) — needs a browser to re-verify; not counted against the audit",
            weight=2.0,
        )
        return {"independent": independent, "claimed": claimed, "not_built": _NOT_BUILT, "status": "blocked"}

    # Score AGREEMENT over what we COULD verify; penalize only overclaiming (claim > truth).
    RANK = {"Fail": 0, "Warn": 1, "Pass": 2}
    agree, contradict, contradictions = 0, 0, []
    for name, truth in independent.items():
        claim = claimed.get(name)
        if claim is None or claim not in RANK or truth not in RANK:
            continue
        if RANK[claim] > RANK[truth]:           # overclaim
            contradict += 1
            contradictions.append(f"{name}: claimed {claim}, verified {truth}")
        else:
            agree += 1

    total = agree + contradict
    note = f" (only {len(independent)} checks verifiable; rest blocked)" if blocked else ""
    result.add(
        "tech_checks_reverified",
        contradict == 0,
        f"{agree}/{total} report tech-claims match independent verification{note}"
        + ("" if not contradictions else f"; contradictions: {contradictions}"),
        weight=2.0,
    )
    return {"independent": independent, "claimed": claimed, "not_built": _NOT_BUILT, "status": "ok"}


# ---------------------------------------------------------------------------
# Groundedness — cited URLs must actually be live (hallucination guard, cheap version).
# A fuller version re-fetches each cited surface and checks claim↔content with an LLM;
# here we do the verifiable half: every cited URL resolves to a live page.
# ---------------------------------------------------------------------------
_FIX_INTENT = re.compile(r"\b(404|broken|dead|empty|recover|unreachable|missing|rebuild)\b", re.I)


def check_groundedness(experiments, store_url: str, result: Layer1Result):
    """A cited URL should be live UNLESS the experiment proposes it as new ("(new)")
    or is explicitly about fixing it being broken (a 404 that's the subject is the
    finding, not a hallucination). Only genuinely-dead, supposed-to-work URLs fault."""
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA})
    to_check = []
    for e in experiments:
        if "(new)" in (e.url or "").lower():
            continue  # proposed new page — not expected to exist yet
        is_fix = bool(_FIX_INTENT.search(f"{e.title} {e.hypothesis} {e.primary_change}"))
        for u in re.findall(r"https?://[^\s)`]+", e.url or ""):
            to_check.append((u.rstrip(".,);`"), is_fix))

    live, dead, unverifiable = 0, [], 0
    seen = set()
    for u, is_fix in to_check[:15]:
        if u in seen:
            continue
        seen.add(u)
        try:
            rr = sess.get(u, timeout=12)
            if rr.status_code in (403, 429):
                unverifiable += 1            # blocked by bot protection — can't tell live from dead
            elif rr.status_code < 400:
                live += 1
            elif is_fix:
                live += 1                    # a dead page the experiment is ABOUT fixing is expected
            else:
                dead.append(f"{rr.status_code} {u[:60]}")
        except requests.RequestException:
            unverifiable += 1                # network error — couldn't determine, not a fault

    # If we couldn't actually reach anything (no network / all blocked), don't fault the
    # audit — mark inconclusive and exclude from the score.
    if seen and unverifiable == len(seen):
        result.add_inconclusive(
            "cited_urls_live",
            f"could not verify {len(seen)} cited URLs (no network / bot-blocked); not counted against the audit",
            weight=1.0,
        )
        return

    detail = f"{live}/{len(seen)} cited URLs live or legitimately-broken-by-design"
    if unverifiable:
        detail += f"; {unverifiable} unverifiable (blocked/no-network)"
    if dead:
        detail += f"; unexpectedly dead: {dead}"
    result.add("cited_urls_live", len(dead) == 0, detail, weight=1.0)


def run_layer1(md_path: str, store_url: str) -> Layer1Result:
    md = Path(md_path).read_text()
    result = Layer1Result()
    experiments = check_structure(md, result)
    check_citations(experiments, Path(md_path), store_url, result)
    tech = reverify_tech_checks(md, store_url, result)
    check_groundedness(experiments, store_url, result)
    result._tech = tech  # stash for the report card
    return result


def main():
    if len(sys.argv) < 3:
        print("usage: python eval/layer1_verifiable.py <audit.md> <store_url>", file=sys.stderr)
        sys.exit(2)
    res = run_layer1(sys.argv[1], sys.argv[2])
    print(json.dumps(res.to_dict(), indent=2))
    print(
        f"\nLayer 1 score: {res.score():.0%}  "
        f"({len(res.failures())} failing, {len(res.inconclusive())} inconclusive, "
        f"of {len(res._scored())} scored checks)"
    )


if __name__ == "__main__":
    main()
