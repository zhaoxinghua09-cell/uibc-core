#!/usr/bin/env python3
"""Inclusion-proof vectors: every index of every size 1..17, plus forgeries.

``--write`` regenerates ``vectors/tlog-inclusion/cases.json`` from the RFC 6962
tree; ``--check`` verifies every case against the committed file. A case that
holds says a proof must verify; a forgery says it must not.

Forgeries are changes a hostile log could make while keeping the file shape
identical: swap two path nodes, drop the last node, flip one byte of a node,
present a different root, present a different leaf, claim a different index.
If the verifier accepted any of them, an audit path would prove membership of
anything.

Two wrong verifiers are measured rather than described:

* ``no-right-edge-test`` -- drop ``fn == sn``, keeping only ``fn & 1``. It is a
  tempting simplification because it is right for every subtree that is a power
  of two. It is wrong for a leaf at the right edge of an unbalanced one, and it
  shows up as *rejecting valid proofs*, not as accepting a forgery.
* ``swapped-order`` -- hash the sibling on the wrong side.

The count that matters for each is "valid proofs it refuses", which must be
more than zero; a mutant nothing distinguishes is a mutant the corpus cannot
speak about.

Not modelled, stated instead: RFC 6962's audit path binds (index, root). It does
not bind the tree size, because the same path can reduce to the same root under
two sizes when the extra leaf falls outside the path. A verifier cannot rule
that out from the path alone, so "size + 1 with the same proof" is not counted
as a forgery here -- calling it one would have been a test asserting something
the algorithm does not promise.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uibc_core.merkle import node_hash  # noqa: E402
from uibc_core.tlog import (  # noqa: E402
    build_log,
    inclusion_proof,
    mth,
    verify_inclusion_standalone,
)

CASES = Path("vectors/tlog-inclusion/cases.json")
MAX_SIZE = 17


def leaves():
    return build_log(["head-%02d" % i for i in range(MAX_SIZE)])


def make_cases():
    log = leaves()
    cases = []
    for size in range(1, MAX_SIZE + 1):
        root = mth(log[:size])
        for index in range(size):
            proof = inclusion_proof(index, log[:size])
            cases.append({"id": "in-%02d-%02d" % (size, index), "expect": True,
                          "size": size, "index": index,
                          "leaf": log[index].hex(), "root": root.hex(),
                          "proof": [p.hex() for p in proof]})
    forgeries = []
    for size in range(2, MAX_SIZE + 1):
        index = (size - 1) // 2
        proof = inclusion_proof(index, log[:size])
        root = mth(log[:size])
        leaf = log[index].hex()
        base = {"size": size, "index": index, "leaf": leaf, "root": root.hex(),
                "proof": [p.hex() for p in proof]}
        if len(proof) >= 2:
            swapped = list(base["proof"])
            swapped[0], swapped[1] = swapped[1], swapped[0]
            forgeries.append(dict(base, id="f-swap-%02d" % size, expect=False, proof=swapped))
        forgeries.append(dict(base, id="f-drop-%02d" % size, expect=False,
                              proof=base["proof"][:-1]))
        flipped = list(base["proof"])
        flipped[0] = "%064x" % (int(flipped[0], 16) ^ 1)
        forgeries.append(dict(base, id="f-flip-%02d" % size, expect=False, proof=flipped))
        forgeries.append(dict(base, id="f-root-%02d" % size, expect=False,
                              root="%064x" % (int(base["root"], 16) ^ 1)))
        forgeries.append(dict(base, id="f-leaf-%02d" % size, expect=False,
                              leaf="%064x" % (int(leaf, 16) ^ 1)))
        if index + 1 < size:
            forgeries.append(dict(base, id="f-index-%02d" % size, expect=False,
                                  index=index + 1))
    cases.extend(forgeries)
    return {
        "schema": "uibc-tlog-inclusion-cases/1",
        "tree": "rfc6962",
        "leaf_note": "leaves are uibc_core.tlog.build_log over head-00..head-16, so the file can be rebuilt from code",
        "cases": cases,
    }


def verify_mutant(index, size, leaf, root, proof, kind):
    """The verifier with one rule removed, named by ``kind``."""
    nodes = [bytes.fromhex(x) for x in proof]
    leaf = bytes.fromhex(leaf)
    root = bytes.fromhex(root)
    if size < 1 or not 0 <= index < size:
        return False
    fn, sn = index, size - 1
    r = leaf
    p = 0
    while sn > 0:
        if p >= len(nodes):
            return False
        node = nodes[p]
        p += 1
        right_edge = False
        if fn & 1 or right_edge:
            r = node_hash(node, r) if kind != "swapped-order" else node_hash(r, node)
            while not fn & 1 and fn != 0:
                fn >>= 1
                sn >>= 1
        else:
            if kind == "swapped-order":
                r = node_hash(node, r)
            else:
                r = node_hash(r, node)
        fn >>= 1
        sn >>= 1
    return p == len(nodes) and sn == 0 and r == root


MUTANTS = [
    ("no-right-edge-test", "drop fn == sn, keep only the odd-child test"),
    ("swapped-order", "hash the sibling on the wrong side"),
]


def check(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    bad = []
    accepted_forgeries = []
    mutants = []
    for case in data["cases"]:
        got = verify_inclusion_standalone(case["index"], case["size"], case["leaf"],
                                          case["root"], case["proof"])
        if got != case["expect"]:
            bad.append({"id": case["id"], "expect": case["expect"], "got": got})
        if not case["expect"] and got:
            accepted_forgeries.append(case["id"])
    for name, reading in MUTANTS:
        refused_valid = [c["id"] for c in data["cases"] if c["expect"]
                         and not verify_mutant(c["index"], c["size"], c["leaf"],
                                               c["root"], c["proof"], name)]
        mutants.append({"mutant": name, "reading": reading,
                        "valid_proofs_refused": len(refused_valid),
                        "examples": refused_valid[:6],
                        "caught": bool(refused_valid)})
    held = sum(1 for c in data["cases"] if c["expect"])
    forged = len(data["cases"]) - held
    return {
        "schema": "uibc-tlog-inclusion-receipt/1",
        "cases": len(data["cases"]),
        "held": held,
        "forged": forged,
        "agree": len(data["cases"]) - len(bad),
        "disagreements": bad[:10],
        "forgeries_accepted": accepted_forgeries,
        "mutants": mutants,
        "mutants_caught": sum(1 for m in mutants if m["caught"]),
        "ok": not bad and not accepted_forgeries and all(m["caught"] for m in mutants),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.write:
        CASES.parent.mkdir(parents=True, exist_ok=True)
        CASES.write_text(json.dumps(make_cases(), indent=2), encoding="utf-8")
        print("written", CASES, hashlib.sha256(CASES.read_bytes()).hexdigest()[:16])
        return 0
    receipt = check(CASES)
    if args.json:
        print(json.dumps(receipt, indent=2))
    else:
        print("inclusion cases=%d held=%d forged=%d agree=%d mutants_caught=%d/%d"
              % (receipt["cases"], receipt["held"], receipt["forged"], receipt["agree"],
                 receipt["mutants_caught"], len(receipt["mutants"])))
        print("  forgeries_accepted=%s" % (receipt["forgeries_accepted"] or "none"))
        for m in receipt["mutants"]:
            print("  %-22s %s valid_proofs_refused=%d %s"
                  % (m["mutant"], "caught" if m["caught"] else "MISSED",
                     m["valid_proofs_refused"], ",".join(m["examples"])))
        print("OK" if receipt["ok"] else "NOT OK")
        for d in receipt["disagreements"]:
            print("  ", d)
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
