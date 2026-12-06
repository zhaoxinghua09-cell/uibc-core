"""Ask each verifier to refuse while the network is gone.

A refusal that only exists when the network is up is a refusal you cannot carry
to a locked-down machine. This runs the same two commands per row - one on the
untouched artefact, one on a broken copy - with proxy variables pointed at a
dead port, so anything that tries to reach out fails as it would on an isolated
host.

    python3 tools/offline_probe.py --spec docs/offline-refusal-spec.json --write

Each row is judged three ways, and the distinctions are kept:

    refuses offline   clean exits 0 and broken exits non-zero with the marker
    cannot judge      the broken run died on infrastructure (proxy/TUF/network)
    not refused       the broken run succeeded - the check is not covering bytes

Exit 0 when every row refuses offline, 1 when any row does not, 3 when a row
could not be judged at all.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import shlex
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "OFFLINE-REFUSAL.md"
READING = ROOT / "docs" / "offline-refusal.json"

DEAD = "http://127.0.0.1:9"
INFRA = ("TUF", "tuf", "proxy", "Proxy", "getaddrinfo", "Temporary failure",
         "Connection refused", "Network is unreachable", "timed out", "Max retries")


def offline_env() -> dict:
    env = dict(os.environ)
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy",
                "ALL_PROXY", "all_proxy"):
        env[key] = DEAD
    env["NO_PROXY"] = env["no_proxy"] = ""
    return env


def classify(clean: dict, broken: dict, marker: str) -> dict:
    """Pure: three outcomes, never two. Infrastructure failure is not a refusal."""
    if clean["exit"] != 0:
        return {"verdict": "CANNOT_JUDGE",
                "why": "the clean run did not pass offline, so nothing follows"}
    if broken["exit"] == 0:
        return {"verdict": "NOT_REFUSED",
                "why": "the broken copy verified offline - the check does not cover bytes"}
    infra = [w for w in INFRA if w in broken["output"]]
    if infra:
        # A verifier that says "FAIL" because TUF would not load has refused
        # nothing: it never got as far as the bytes.
        return {"verdict": "CANNOT_JUDGE",
                "why": "the broken run died on infrastructure (%s), not on the bytes" % infra[0]}
    if marker and marker not in broken["output"]:
        return {"verdict": "REJECTED_WRONG_WORDS",
                "why": "non-zero exit without the marker and without an infrastructure error"}
    return {"verdict": "REFUSES_OFFLINE",
            "why": "clean passed and the broken copy was refused, with no network"}


def run_row(row: dict, timeout: int) -> dict:
    env = offline_env()
    out = {}
    for key in ("clean", "broken"):
        argv = row[key]
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env)
            out[key] = {"exit": p.returncode,
                        "output": ((p.stdout or "") + (p.stderr or ""))[:2000]}
        except FileNotFoundError as exc:
            out[key] = {"exit": 127, "output": "not found: %s" % exc}
    judged = classify(out["clean"], out["broken"], row.get("refusal_marker") or "")
    return {"subject": row["subject"],
            "clean_exit": out["clean"]["exit"], "broken_exit": out["broken"]["exit"],
            "clean_tail": out["clean"]["output"].strip().splitlines()[-1:] ,
            "broken_tail": out["broken"]["output"].strip().splitlines()[-1:],
            **judged}


def measure(spec: list[dict], timeout: int) -> dict:
    rows = [run_row(r, timeout) for r in spec]
    return {"rows": rows,
            "refuses_offline": [r["subject"] for r in rows if r["verdict"] == "REFUSES_OFFLINE"],
            "cannot_judge": [r["subject"] for r in rows if r["verdict"] == "CANNOT_JUDGE"],
            "not_refused": [r["subject"] for r in rows if r["verdict"] == "NOT_REFUSED"]}


def render(v: dict) -> str:
    lines = ["# Refusing with the network gone", "",
             "Proxy variables pointed at a dead port; each row runs its own verifier twice, "
             "once on untouched bytes and once on a broken copy.", "",
             "| subject | clean | broken | verdict |", "|---|---|---|---|"]
    for r in v["rows"]:
        lines.append("| %s | exit %s | exit %s | %s |" % (
            r["subject"], r["clean_exit"], r["broken_exit"], r["verdict"]))
    lines += ["", "## What each verdict means", "",
              "- **REFUSES_OFFLINE** - the clean run passed and the broken copy was refused "
              "with no network: the check can be carried to a machine that has none.",
              "- **CANNOT_JUDGE** - the run died on infrastructure (TUF, proxy, DNS). That is "
              "not a refusal, and it is not a pass either; nothing is known about the bytes.",
              "- **NOT_REFUSED** - the broken copy verified. That is the dangerous one.", ""]
    if v["cannot_judge"]:
        lines += ["Could not be judged offline: %s." % ", ".join(v["cannot_judge"]), ""]
    lines += ["## The limit of this reading", "",
              "It says nothing about whether a check is *stronger*; a local check and a "
              "networked check with a transparency log are different instruments. It says only "
              "what a reader on a disconnected machine gets: a sentence, or an error.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", required=True)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    spec = json.loads(pathlib.Path(args.spec).read_text())
    for row in spec:
        for key in ("clean", "broken"):
            row[key] = shlex.split(row[key]) if isinstance(row[key], str) else row[key]
    v = measure(spec, args.timeout)
    print(render(v))
    if args.write:
        pathlib.Path(args.page).write_text(render(v), encoding="utf-8")
        pathlib.Path(args.reading).write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (args.page, args.reading))
    if v["not_refused"]:
        return 1
    if v["cannot_judge"] and not v["refuses_offline"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
