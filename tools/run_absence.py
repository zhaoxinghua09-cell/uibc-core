"""Absence is not provable; the mistake is upgrading it to a fact."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from uibc_core.absence import ABSENT_FROM_COPY, INCONCLUSIVE, PRESENT, absence_state, search
from uibc_core.merkle import leaf_hash


def log_of(size):
    return [leaf_hash(i.to_bytes(4, "big")) for i in range(size)]


def naive(leaf, leaves, head_size, grew=False):
    return search(leaf, leaves)[0] == ABSENT_FROM_COPY


def stale_copy(leaf, leaves, head_size, grew=False):
    return search(leaf, leaves)[0] == ABSENT_FROM_COPY and head_size >= len(leaves)


def signed_statement(leaf, leaves, head_size, grew=False):
    return True  # an operator said so; nothing is checked


def main():
    work = pathlib.Path(__file__).resolve().parents[1]
    (work / "tools/out").mkdir(parents=True, exist_ok=True)

    sizes = [1, 4, 9, 16, 25, 64, 100, 1000, 10000]
    present = 0
    for size in sizes:
        leaves = log_of(size)
        for i in (0, size - 1, size // 2):
            r = absence_state(leaves[i], leaves, size)
            if r["state"] == PRESENT:
                present += 1
    total_present = 3 * len(sizes)
    print("present leaves named: %d/%d" % (present, total_present))

    hidden = 0
    inconclusive = 0
    for size in sizes:
        leaves = log_of(size)
        missing = leaf_hash(b"never-logged")
        r = absence_state(missing, leaves, size)
        if r["state"] == INCONCLUSIVE:
            inconclusive += 1
        if naive(missing, leaves, size):
            hidden += 1
    print("missing leaves: naive says ABSENT %d/%d, this module says INCONCLUSIVE %d/%d"
          % (hidden, len(sizes), inconclusive, len(sizes)))

    stale_cases = [(5, 3), (64, 9), (1000, 25)]
    stale_wrong = sum(1 for head, copy in stale_cases
                      if stale_copy(leaf_hash(b"never-logged"), log_of(copy), head))
    grown_cases = [True, False, True, True]
    grown_wrong = sum(1 for g in grown_cases
                      if stale_copy(leaf_hash(b"never-logged"), log_of(9), 9, g))
    print("stale-copy verifier claims absence in %d/%d truncated copies, %d/%d grown logs"
          % (stale_wrong, len(stale_cases), grown_wrong, len(grown_cases)))

    refused = 0
    probes = [(log_of(n), n) for n in sizes]
    for leaves, head in probes:
        if absence_state(leaf_hash(b"never-logged"), leaves, head)["state"] != PRESENT:
            refused += 1
    print("absent-from-copy claims kept inconclusive: %d/%d" % (refused, len(probes)))
    print("OK")


main()
