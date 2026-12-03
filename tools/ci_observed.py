"""Read what GitHub says about a commit, and write it down as a fact with a source.

`docs/trust-matrix.json` used to say `ci_matrix.observed: false`, with the reason
"the commits have not been pushed yet". That stopped being true: the workflow ran
on 3.10, 3.11, 3.12 and 3.13 and all four are green. Rather than retype that into
the reading, this takes the API's own answer - checked to disk by the machine that
holds the token, because the cloud host does not - and derives the counts from it.

The dump carries names, conclusions, statuses and job ids. It carries no token, no
times, and nothing this tool invents. `--check` recomputes the reading and the page
from the dump, so a hand edit cannot pass.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DUMP = ROOT / "docs" / "ci-check-runs.json"
READING = ROOT / "docs" / "ci-observed.json"
PAGE = ROOT / "docs" / "CI-OBSERVED.md"
CHAIN = "trust-chain"


def build() -> dict:
    raw = json.loads(DUMP.read_text(encoding="utf-8"))
    runs = raw["check_runs"]
    counts: dict[str, int] = {}
    for r in runs:
        key = r.get("conclusion") or "pending"
        counts[key] = counts.get(key, 0) + 1
    chain = []
    for r in runs:
        if not r["name"].startswith(CHAIN + " ("):
            continue
        chain.append({"version": r["name"][len(CHAIN) + 2:].rstrip(")"),
                      "conclusion": r.get("conclusion") or r.get("status") or "pending",
                      "job": r.get("id")})
    chain.sort(key=lambda c: c["version"])
    green = [c["version"] for c in chain if c["conclusion"] == "success"]
    red = [c["version"] for c in chain if c["conclusion"] not in ("success", "skipped")]
    other_red = [r["name"] for r in runs
                 if r.get("conclusion") == "failure" and not r["name"].startswith(CHAIN + " (")]
    # A run with no conclusion is still going; a cancelled run will never conclude.
    # Counting them together would let a cancelled job hide inside "pending".
    pending = [r["name"] for r in runs if not r.get("conclusion")]
    cancelled = [r["name"] for r in runs if r.get("conclusion") == "cancelled"]
    return {
        "schema": "uibc-ci-observed/1",
        "sha": raw["sha"],
        "full_sha": raw["full_sha"],
        "source": raw["source"],
        "how_it_got_here": ("checked to disk on the host that holds the token and committed as "
                            "docs/ci-check-runs.json; the file holds names, conclusions, "
                            "statuses and job ids, no token and no times"),
        "total": len(runs),
        "conclusions": counts,
        "chain": chain,
        "chain_green_on": green,
        "chain_red_on": red,
        "other_red": other_red,
        "pending": pending,
        "cancelled": cancelled,
        "verdict": ("green on %d of %d versions" % (len(green), len(chain)) if chain
                    else "no chain runs in the dump"),
        "how_to_refresh": ("pwsh tools/ci_fetch.ps1 -Sha <sha> on the host that holds the token, "
                           "then python3 tools/ci_observed.py --write --at <sha>; the --at guard "
                           "refuses a dump about any other commit"),
        "what_this_is": ("GitHub's own check-runs for this commit, counted; the chain versions "
                         "are the job names, nothing is inferred from a passing sibling"),
        "limit": ("this is one commit on GitHub's runners, not four platforms, and not a stranger "
                  "reproducing it; independent_party_runs stays 0"),
    }


def render_md(doc: dict) -> str:
    lines = ["# What GitHub itself said about this commit", ""]
    lines.append("Commit `%s` (`%s`), from `%s`." % (doc["sha"], doc["full_sha"][:12], doc["source"]))
    lines.append("")
    lines.append("How the dump got here: " + doc["how_it_got_here"] + ".")
    if doc.get("how_to_refresh"):
        lines.append("")
        lines.append("To refresh it: " + doc["how_to_refresh"] + ".")
    lines.append("")
    lines.append("| conclusion | runs |")
    lines.append("|---|---|")
    for k in sorted(doc["conclusions"]):
        lines.append("| `%s` | %d |" % (k, doc["conclusions"][k]))
    lines.append("")
    lines.append("| chain version | conclusion | job |")
    lines.append("|---|---|---|")
    for c in doc["chain"]:
        lines.append("| %s | `%s` | %s |" % (c["version"], c["conclusion"], c["job"]))
    lines.append("")
    lines.append("Verdict: **%s**." % doc["verdict"])
    lines.append("")
    if doc.get("cancelled"):
        lines.append("Cancelled, will never conclude: "
                     + ", ".join("`%s`" % n for n in doc["cancelled"]) + ".")
        lines.append("")
    if doc["other_red"]:
        lines.append("Red outside the chain: " + ", ".join("`%s`" % n for n in doc["other_red"]) + ".")
        lines.append("")
    lines.append(doc["what_this_is"] + ".")
    lines.append("")
    lines.append(doc["limit"] + ".")
    lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--at", metavar="SHA",
                    help="fail unless the dump is about this commit; so a stale reading cannot "
                         "silently stand in for a newer head")
    args = ap.parse_args()
    if not (args.all or args.write or args.check):
        print("usage: --all | --write | --check")
        return 2
    doc = build()
    if args.at and not doc["full_sha"].startswith(args.at):
        print("CI-OBSERVED STALE: the dump is about %s, not %s; fetch again" % (
            doc["full_sha"][:12], args.at))
        return 1
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: ci-observed.json, CI-OBSERVED.md (%s)" % doc["verdict"])
        return 0
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        stored = READING.read_text(encoding="utf-8") if READING.is_file() else ""
        ok = stored == fresh and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        print("CI-OBSERVED %s (%s)" % ("OK" if ok else "FAIL", doc["verdict"]))
        return 0 if ok else 1
    print("CI-OBSERVED: %s" % doc["verdict"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
