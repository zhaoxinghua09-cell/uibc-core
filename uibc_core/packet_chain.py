"""A packet and its place in a published log, in one answer.

#648 bound the receipt to the members inside the archive. #647 could prove a
leaf's place in an RFC 6962 tree. Separate, each answers half a question a
reader actually asks:

    "did anything change in this archive?"      - the bound receipt
    "was this archive in the log you published?" - the inclusion proof

`verify_packet_in_head` answers both from one call and refuses to let either
half be skipped. A verifier that only checks the inner receipt passes a packet
that is nowhere in the log; a verifier that only checks the proof cannot say
which member changed when one did. The module measures both mistakes rather
than describing them.

The leaf is the RFC 6962 hash over the **archive bytes**, not over
``packet_digest``: the digest covers the members except the receipt, so a
receipt-only swap would leave the digest untouched while the archive changed.
Hashing the bytes makes the log entry speak about the file a reader holds.
"""

from __future__ import annotations

from .bound_packet import verify_packet
from .merkle import leaf_hash
from .tlog import verify_inclusion_standalone

__all__ = ["SCHEMA", "packet_leaf", "verify_packet_in_head"]

SCHEMA = "uibc-packet-in-head/1"


def packet_leaf(packet: bytes) -> bytes:
    """The leaf a log entry must commit to for this archive."""
    return leaf_hash(bytes(packet))


def verify_packet_in_head(packet: bytes, index: int, size: int, proof,
                          root: bytes) -> dict:
    """Both claims, or the name of the one that failed.

    ``root`` may be bytes or a hex string. The two checks are reported
    separately so a reader can tell "the archive is internally consistent but
    not in the log" from "the archive changed after it was logged" - a bare
    false would merge them.
    """
    if isinstance(root, str):
        root = bytes.fromhex(root)
    result = {"schema": SCHEMA, "ok": False, "binding": None, "inclusion": None,
              "problem": None, "member": None, "index": index, "size": size,
              "leaf": packet_leaf(packet).hex()}

    inner = verify_packet(packet)
    result["binding"] = inner["ok"]
    if not inner["ok"]:
        result["problem"] = "binding: " + str(inner["problem"])
        result["member"] = inner.get("member")
        return result

    included = verify_inclusion_standalone(index, size, packet_leaf(packet), root, proof)
    result["inclusion"] = included
    if not included:
        result["problem"] = "inclusion: not in this head"
        return result

    result["ok"] = True
    return result
