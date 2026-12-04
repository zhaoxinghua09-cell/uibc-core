"""What a Merkle tree cannot say: "this leaf is not in the log".

RFC 6962 proves membership. It cannot prove absence - any leaf could be
somewhere in a tree the reader was not given - and every log built on it
inherits that. Sigstore's Rekor and in-toto's transparency logs offer
inclusion proofs and consistency proofs; none of them can answer "was this
ever logged" with a proof, for the same reason.

So the honest three-valued answer for absence is INCONCLUSIVE, and the
failure worth naming is the one that upgrades it: "I searched the leaves I
hold and did not find it" is a fact about a copy, not about a log. This
module keeps the two apart and measures the gap.

``search`` returns exactly one of:

- ``(PRESENT, index)`` - the leaf is in the copy, at that index;
- ``(ABSENT_FROM_COPY, None)`` - not in this copy; says nothing about the log.

There is no ``ABSENT`` value. A caller that wants one has to write it itself,
and the module's own tests measure how often that guess is wrong.
"""

from __future__ import annotations

__all__ = ["PRESENT", "ABSENT_FROM_COPY", "INCONCLUSIVE", "search", "absence_state", "SCHEMA"]

PRESENT = "PRESENT"
ABSENT_FROM_COPY = "ABSENT_FROM_COPY"
INCONCLUSIVE = "INCONCLUSIVE"

SCHEMA = "uibc-absence/1"


def search(leaf: bytes, leaves) -> tuple:
    """Where the leaf is in the copy, or that it is not in the copy."""
    want = bytes(leaf)
    for i, entry in enumerate(leaves):
        if bytes(entry) == want:
            return PRESENT, i
    return ABSENT_FROM_COPY, None


def absence_state(leaf: bytes, leaves, head_size: int, grew_beyond_copy: bool = False) -> dict:
    """The three-valued answer, with the reason spelled out.

    ``head_size`` is the size of the tree head the reader trusts. If it is larger
    than the copy, the copy cannot speak for the log at all; if it is smaller,
    the leaf may have been appended later. ``grew_beyond_copy`` says the log grew
    after the reader fetched, which is the case a naive check misreads.
    """
    where, index = search(leaf, leaves)
    out = {"schema": SCHEMA, "head_size": head_size, "copy_size": len(leaves),
           "found": where, "index": index}

    if where == PRESENT:
        out["state"] = PRESENT
        out["detail"] = ("the leaf is in this copy at %d; membership is still worth "
                         "proving against a head" % index)
        return out

    if head_size > len(leaves):
        out["state"] = INCONCLUSIVE
        out["detail"] = ("the trusted head covers %d leaves and this copy holds %d; "
                         "the copy is not the log" % (head_size, len(leaves)))
        return out
    if grew_beyond_copy:
        out["state"] = INCONCLUSIVE
        out["detail"] = ("the log grew after this copy was fetched; a leaf absent here "
                         "may have been appended since")
        return out

    out["state"] = INCONCLUSIVE
    out["detail"] = ("not in a copy of %d leaves is not evidence about a log; no "
                     "Merkle proof can establish absence" % len(leaves))
    return out
