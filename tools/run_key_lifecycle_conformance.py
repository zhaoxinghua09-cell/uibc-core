#!/usr/bin/env python3
"""Run ``conformance/key-lifecycle/`` against ``uibc_core.verify.verify``.

    python tools/run_key_lifecycle_conformance.py [--suite DIR]

One line per vector, then ``N/N``. Exit 0 when every vector matches, 1 on any
mismatch, 2 when the suite itself cannot be read.

A vector matches only when all three recorded facts hold: the S20 result, the
top-level result, and the detail substrings. The substrings are not
decoration. Half of this suite is chains that must be *refused*, and a
verifier that failed them for some other reason -- or held a revoked key
because the list was stale rather than because the key was revoked -- would
match on the result alone while having understood nothing. An S20 that is
absent, or present twice, is a mismatch rather than a skip.

``verify_options`` is a closed set, passed through by name:
``require_key_chain``, ``expect_key_chain_head``,
``key_chain_max_age_seconds``, and ``now`` as an ISO string. An option this
runner does not know is reported as a mismatch instead of being dropped,
because a silently dropped pin is exactly how vector 08 would start passing
for the wrong reason.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

SUITE = os.path.join(_REPO, "conformance", "key-lifecycle")
OPTIONS = ("require_key_chain", "expect_key_chain_head",
           "key_chain_max_age_seconds", "now")


def load_suite(suite: str = SUITE) -> dict:
    with open(os.path.join(suite, "vectors.json"), encoding="utf-8") as fh:
        return json.load(fh)


def evaluate_vector(suite: str, vector: dict):
    """``(problems, report, s20)`` -- empty problems means the vector matched.

    ``s20`` is the check dict, or None when the report carries no single S20.
    """
    from uibc_core.verify import verify

    options = dict(vector.get("verify_options") or {})
    unknown = sorted(set(options) - set(OPTIONS))
    if unknown:
        return (["unknown verify_options %s (known: %s)"
                 % (", ".join(unknown), ", ".join(OPTIONS))], None, None)

    chain = (os.path.join(suite, vector["chain"]) if vector.get("chain")
             else None)
    report = verify(os.path.join(suite, vector["package"]),
                    key_chain=chain, **options)

    problems = []
    found = [c for c in report.get("checks", []) if c.get("id") == "S20"]
    s20 = found[0] if len(found) == 1 else None
    if s20 is None:
        problems.append("report carries %d S20 checks, expected exactly 1"
                        % len(found))
    else:
        if s20["result"] != vector["expected_s20"]:
            problems.append("S20 %s, expected %s"
                            % (s20["result"], vector["expected_s20"]))
        for needle in vector.get("expected_s20_detail_contains", []):
            if needle not in s20.get("detail", ""):
                problems.append("S20 detail does not contain %r" % needle)
    if report.get("result") != vector["expected_result"]:
        problems.append("top-level %s, expected %s"
                        % (report.get("result"), vector["expected_result"]))
        # Name what else moved, so a mismatch caused by another check is not
        # debugged as an S20 problem.
        others = ["%s=%s" % (c["id"], c["result"])
                  for c in report.get("checks", [])
                  if c.get("id") != "S20" and c["result"] not in ("PASS", "INFO")]
        if others:
            problems.append("other checks not passing: " + ", ".join(others))
    return problems, report, s20


def run_suite(suite: str = SUITE):
    """``(matched, total, rows)``; a row is ``(vector, problems, report, s20)``."""
    vectors = load_suite(suite)["vectors"]
    rows = [(v,) + evaluate_vector(suite, v) for v in vectors]
    return sum(1 for _v, problems, _r, _s in rows if not problems), len(rows), rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--suite", default=SUITE,
                        help="suite directory holding vectors.json")
    args = parser.parse_args(argv)
    try:
        matched, total, rows = run_suite(args.suite)
    except (OSError, ValueError, KeyError) as exc:
        print("key-lifecycle suite unreadable: %s" % exc, file=sys.stderr)
        return 2

    for vector, problems, report, s20 in rows:
        got = s20["result"] if s20 else "no-S20"
        print("%-8s %-38s S20=%-12s result=%-12s expected S20=%s result=%s"
              % ("ok" if not problems else "MISMATCH", vector["id"], got,
                 (report or {}).get("result", "-"), vector["expected_s20"],
                 vector["expected_result"]))
        for problem in problems:
            print("           %s" % problem)
        if problems and s20:
            print("           detail: %s" % s20.get("detail", ""))
    print("%d/%d key-lifecycle vectors match" % (matched, total))
    return 0 if matched == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
