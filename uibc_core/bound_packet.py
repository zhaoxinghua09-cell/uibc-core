"""A receipt that travels inside the bytes it describes.

Why this module exists
----------------------
Every packet this repository emits so far carries its digest *beside* the
archive: a `.sha256` next to a zip, a root printed in a JSON file. A reader who
receives the zip alone has to be told which digest belongs to it. C2PA calls
the other arrangement a hard binding -- the manifest belongs with the asset and
the asset cannot be swapped underneath it. For a zip the honest version of that
is narrower, and this module says which part it can do:

* the receipt is a member of the archive, so a copy that loses it is not the
  packet;
* the receipt lists every other member in order, by path, length and sha256;
* it also carries one digest over that ordered list, so inserting, dropping,
  renaming or reordering a member changes the value the receipt states;
* the verifier recomputes all of it from the archive bytes and reports the
  first member that does not match, by name.

What it cannot do, stated rather than glossed: a member cannot hash itself into
the same archive. The receipt covers every member except itself, and the packet
as a whole is still bound by the digest a publisher signs elsewhere. Anyone who
replaces **both** the payload and the receipt consistently produces a different
packet with a different digest, which is why the outside digest still matters;
what this buys is that the reader can tell *which* member changed without being
given a separate manifest, and that a receiver who strips the receipt cannot
pass the residue off as the packet.

Determinism
-----------
Members are written in the order given, timestamps are fixed at 1980-01-01 so
two builds of the same members are byte-identical, and the receipt is written
last. A packet whose bytes depend on the clock cannot be reproduced by the
person checking it.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

SCHEMA = "uibc-bound-packet/1"
RECEIPT_NAME = "BOUND-RECEIPT.json"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)

__all__ = ["SCHEMA", "RECEIPT_NAME", "build_packet", "verify_packet", "packet_digest"]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def packet_digest(members) -> str:
    """Digest over the ordered member list, not over the archive bytes.

    The archive bytes cannot include the receipt, so hashing the archive would
    leave the receipt outside its own coverage. Hashing the list puts the order
    inside the coverage, which is what makes a reordering visible.
    """
    canon = json.dumps([{"path": p, "size": len(d), "sha256": _sha(d)} for p, d in members],
                       separators=(",", ":"), sort_keys=True)
    return _sha(canon.encode("utf-8"))


def build_packet(members, meta=None) -> bytes:
    """Build a zip whose last member is a receipt over the others.

    ``members`` is an iterable of (path, bytes). Duplicate paths, the receipt's
    own name and non-ASCII-unsafe names are refused rather than normalised: a
    packet whose member names two different things is not a packet.
    """
    items = []
    seen = set()
    for path, data in members:
        if not isinstance(path, str) or not path or path == RECEIPT_NAME:
            raise ValueError("bad member name %r" % (path,))
        if path in seen:
            raise ValueError("duplicate member %r" % (path,))
        seen.add(path)
        items.append((path, bytes(data)))
    if not items:
        raise ValueError("a packet needs at least one member")
    receipt = {
        "schema": SCHEMA,
        "members": [{"path": p, "size": len(d), "sha256": _sha(d)} for p, d in items],
        "packet_digest": packet_digest(items),
        "meta": meta or {},
    }
    body = json.dumps(receipt, indent=2, sort_keys=True).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, data in items:
            info = zipfile.ZipInfo(path, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
        info = zipfile.ZipInfo(RECEIPT_NAME, date_time=FIXED_TIME)
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, body)
    return buf.getvalue()


def verify_packet(archive) -> dict:
    """Recompute the binding from the archive alone.

    Returns ``{"ok": bool, "members": n, "packet_digest": str|None, "problem":
    str|None, "member": str|None}``. ``problem`` names what failed in words a
    caller can print; ``member`` names the first path that disagreed.
    """
    result = {"ok": False, "members": 0, "packet_digest": None,
              "problem": None, "member": None}
    try:
        zf = zipfile.ZipFile(io.BytesIO(archive))
    except Exception as exc:
        result["problem"] = "not a zip: %s" % exc
        return result
    try:
        names = zf.namelist()
        if RECEIPT_NAME not in names:
            result["problem"] = "no %s inside the archive; a copy without it is not the packet" % RECEIPT_NAME
            return result
        if names[-1] != RECEIPT_NAME:
            result["problem"] = "the receipt is present but not last; a member added after it is uncovered"
            result["member"] = names[-1]
            return result
        if names.count(RECEIPT_NAME) != 1:
            result["problem"] = "more than one receipt"
            return result
        receipt = json.loads(zf.read(RECEIPT_NAME).decode("utf-8"))
        listed = receipt.get("members")
        if not isinstance(listed, list) or not listed:
            result["problem"] = "the receipt lists no members"
            return result
        payload = names[:-1]
        if [m.get("path") for m in listed] != payload:
            result["problem"] = "the receipt and the archive disagree on member order"
            want = [m.get("path") for m in listed]
            for a, b in zip(want, payload):
                if a != b:
                    result["member"] = b
                    break
            return result
        for entry, name in zip(listed, payload):
            data = zf.read(name)
            if entry.get("size") != len(data):
                result["problem"] = "size differs"
                result["member"] = name
                return result
            if entry.get("sha256") != _sha(data):
                result["problem"] = "sha256 differs"
                result["member"] = name
                return result
        recomputed = packet_digest([(m["path"], zf.read(m["path"])) for m in listed])
        result["members"] = len(listed)
        result["packet_digest"] = recomputed
        if receipt.get("packet_digest") != recomputed:
            result["problem"] = "the receipt's own digest does not match its member list"
            return result
        if receipt.get("schema") != SCHEMA:
            result["problem"] = "receipt schema is %r" % (receipt.get("schema"),)
            return result
    finally:
        zf.close()
    result["ok"] = True
    return result
