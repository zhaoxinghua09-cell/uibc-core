"""An append-only evidence log with witnesses, and the refusal to call it trust.

This is the answer to the gap measured against Sigstore/Rekor and Debian's
reproducible builds in order 19: a single receipt can be replaced by whoever
holds the pen, and "we published it" is not something a stranger can check.
So the evidence digests become leaves of an RFC 6962 Merkle tree:

1. **Any entry can be proven in place.** ``audit_path`` / ``verify_inclusion``
   are the RFC 6962 constructions, so a stranger with nothing but the entry, the
   root and the path can decide inclusion offline, without this repository.
2. **The log is append-only against a recorded tree head, and nothing else.**
   ``verify_append_only`` recomputes the root of the first ``old.size`` leaves
   and compares it to the published ``old.root``. That catches a rewritten log
   *only if somebody kept the old head* -- which is precisely what a witness is.
   With no witness, this function proves nothing about the past, and the module
   says so instead of implying a guarantee it cannot make.
3. **A witness is a second party, not a second copy.** Two records from the same
   affiliation are one witness; a maintainer of the log is not a witness of it.
   ``witness_gaps`` refuses: no witnesses, fewer than ``WITNESS_QUORUM``,
   maintainer-as-witness, one affiliation for everybody, a head that is not the
   current one, and a head with no observation time.
4. **The tree head is not signed here.** Signatures would need keys and a
   published key history, and claiming "signed by X" without a verifier for X's
   key is the same mistake as claiming a network exists because it was drawn.
   The head is identified by its digest, and a witness record must name exactly
   that digest; anything else is ``WITNESS_UNKNOWN_STH``.

The honest output today: ``witness_established=False``. The mechanism is what
this module adds; the witness is what the founder still has to appoint.
"""
from __future__ import annotations

import hashlib

__all__ = [
    "ALGORITHM", "WITNESS_QUORUM", "ENTRY_FIELDS", "WITNESS_FIELDS",
    "leaf_hash", "merkle_root", "audit_path", "verify_inclusion",
    "sth", "sth_id", "verify_append_only", "entry_gaps", "witness_gaps",
    "summarise",
]

ALGORITHM = "rfc6962-sha256"

# Two is the floor, not a target: one witness is a second copy, and Debian's
# `repro-threshold` and the CT gossip model both require disagreement to be
# possible before an attestation means anything.
WITNESS_QUORUM = 2

# 每条证据：身份、摘要、路径、加入时间。
ENTRY_FIELDS = ("id", "sha256", "path", "added")

# 每个见证：谁、属于哪、看到了哪个树头、什么时候看到。
WITNESS_FIELDS = ("operator", "affiliation", "sth_digest", "observed_at")


def leaf_hash(data: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + data).digest()


def _split(n: int) -> int:
    """Largest power of two strictly smaller than n (RFC 6962)."""
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def merkle_root(leaves) -> bytes:
    leaves = list(leaves)
    if not leaves:
        return hashlib.sha256(b"").digest()
    if len(leaves) == 1:
        return leaf_hash(leaves[0])
    k = _split(len(leaves))
    return hashlib.sha256(b"\x01" + merkle_root(leaves[:k]) + merkle_root(leaves[k:])).digest()


def audit_path(leaves, index: int):
    """RFC 6962 PATH(m, D[n]) as a bottom-up list of sibling hashes."""
    leaves = list(leaves)
    n = len(leaves)
    if not 0 <= index < n:
        raise IndexError("leaf index out of range")
    if n == 1:
        return []
    k = _split(n)
    if index < k:
        return audit_path(leaves[:k], index) + [merkle_root(leaves[k:])]
    return audit_path(leaves[k:], index - k) + [merkle_root(leaves[:k])]


def verify_inclusion(leaf: bytes, index: int, size: int, path, root: bytes) -> bool:
    """Decide inclusion from the numbers alone; no log state, no repository."""
    if size <= 0 or not 0 <= index < size:
        return False
    node = leaf_hash(leaf)
    fn, sn = index, size - 1
    for sibling in path:
        # The unbalanced case (size not a power of two) is the whole reason this
        # loop is not a simple parity test: at the level where the right block is
        # shorter, fn == sn and the sibling still comes first.
        if fn % 2 == 1 or fn == sn:
            node = hashlib.sha256(b"\x01" + sibling + node).digest()
            while fn % 2 == 0 and fn != 0:
                fn //= 2
                sn //= 2
        else:
            node = hashlib.sha256(b"\x01" + node + sibling).digest()
        fn //= 2
        sn //= 2
    return sn == 0 and node == root


def sth(leaves, created: str, prev: str | None = None) -> dict:
    """A tree head: size, root, and the previous head it follows."""
    root = merkle_root(leaves)
    return {"size": len(list(leaves)), "root": root.hex(), "prev": prev or "",
            "created": created, "algorithm": ALGORITHM}


def sth_id(head: dict) -> str:
    """The head's identity: the digest of its own fields, not a signature."""
    body = "%s|%s|%s|%s|%s" % (head.get("algorithm", ""), head.get("size", 0),
                               head.get("root", ""), head.get("prev", ""),
                               head.get("created", ""))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def verify_append_only(entries, old_head: dict) -> bool:
    """Is the recorded old head still a prefix of these entries?

    True is evidence of append-only *given that the old head is genuine*; the
    old head is genuine only if somebody outside this repository kept it. False
    needs no such assumption, which is why this is the direction that matters.
    """
    entries = list(entries)
    try:
        size = int(old_head["size"])
        root = bytes.fromhex(old_head["root"])
    except (KeyError, TypeError, ValueError):
        return False
    if size < 0 or size > len(entries):
        return False
    if size == 0:
        return merkle_root([]) == root
    return merkle_root(entries[:size]) == root


def entry_gaps(entries) -> list:
    """Every entry must be identifiable, digest-shaped, placed and dated."""
    gaps = []
    seen = set()
    for i, e in enumerate(entries):
        where = "entry[%d]" % i
        if not isinstance(e, dict):
            gaps.append("%s: not an object, so it has no id, digest, path or date" % where)
            continue
        for f in ENTRY_FIELDS:
            if not e.get(f):
                gaps.append("%s: missing %s" % (where, f))
        digest = str(e.get("sha256") or "")
        if digest and (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
            gaps.append("%s: sha256 is not 64 lowercase hex characters" % where)
        if e.get("id"):
            if e["id"] in seen:
                gaps.append("%s: duplicate id %s" % (where, e["id"]))
            seen.add(e["id"])
        if e.get("path") and str(e["path"]).startswith("/"):
            gaps.append("%s: path must be relative to the repository" % where)
    return gaps


def witness_gaps(witnesses, maintainers, current_head: dict) -> list:
    """A witness has to be someone else, and has to have seen this head."""
    gaps = []
    witnesses = list(witnesses or [])
    maintainers = {m.strip().lower() for m in (maintainers or [])}
    head = sth_id(current_head)
    if not witnesses:
        return ["WITNESS_NONE: no second party has recorded a tree head"]
    if len(witnesses) < WITNESS_QUORUM:
        gaps.append("WITNESS_TOO_FEW: %d witness(es), quorum is %d"
                    % (len(witnesses), WITNESS_QUORUM))
    affiliations = set()
    for i, w in enumerate(witnesses):
        where = "witness[%d]" % i
        for f in WITNESS_FIELDS:
            if not w.get(f):
                gaps.append("%s: missing %s" % (where, f))
        operator = str(w.get("operator") or "").strip().lower()
        if operator and operator in maintainers:
            gaps.append("%s: %s maintains the log, so cannot witness it" % (where, operator))
        if w.get("affiliation"):
            affiliations.add(str(w["affiliation"]).strip().lower())
        if w.get("sth_digest") and w["sth_digest"] != head:
            gaps.append("WITNESS_UNKNOWN_STH: %s recorded head %s, which is not the current "
                        "head %s" % (where, str(w["sth_digest"])[:12], head[:12]))
    if len(affiliations) == 1 and len(witnesses) > 1:
        gaps.append("WITNESS_SAME_AFFILIATION: every witness belongs to %s"
                    % sorted(affiliations)[0])
    return gaps


def _leaves(entries):
    """Leaf bytes for the entries that actually carry a digest; the rest are gaps."""
    out = []
    for e in entries:
        if isinstance(e, dict) and isinstance(e.get("sha256"), str):
            try:
                out.append(bytes.fromhex(e["sha256"]))
            except ValueError:
                continue
    return out


def summarise(entries, old_head, witnesses, maintainers, current_head) -> dict:
    entries = list(entries)
    leaves = _leaves(entries)
    head = current_head or sth(leaves, "")
    gaps = entry_gaps(entries) + witness_gaps(witnesses, maintainers, head)
    return {
        "entries": len(entries),
        "root": head.get("root", ""),
        "sth": sth_id(head)[:16],
        "append_only": verify_append_only(leaves, old_head) if old_head else False,
        "witnesses": len(witnesses or []),
        "witness_established": not witness_gaps(witnesses, maintainers, head),
        "gaps": gaps,
    }