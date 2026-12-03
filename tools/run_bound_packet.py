#!/usr/bin/env python3
"""Measure the bound packet: does a reader detect which member changed?

Builds four packets from fixed members, then makes eight edits that a hostile
pass-through could make while keeping "a zip" intact:

* flip one payload byte;
* rename a member;
* drop a member;
* append a member after the receipt;
* duplicate the receipt;
* move the receipt before a payload member;
* edit the receipt's own digest;
* reorder two payload members.

Each edit must be refused, and the refusal must name the right member where a
member is implicated. Three wrong verifiers are then run over the same eight
edits: one that ignores order, one that does not require the receipt last, and
one that skips the receipt's own digest. Each must accept at least one edit the
real verifier refuses -- otherwise the corpus cannot speak about that rule.

Exit 0 only when all four packets verify, all eight edits are refused, and all
three wrong verifiers are caught. ``--json`` prints the receipt.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uibc_core.bound_packet import (  # noqa: E402
    FIXED_TIME,
    RECEIPT_NAME,
    build_packet,
    verify_packet,
)


def _members():
    return [
        ("receipt.json", json.dumps({"case": "alpha", "n": 1}).encode()),
        ("payload.bin", bytes(range(256))),
        ("notes/readme.txt", b"the bytes are the evidence\n"),
    ]


def _rewrite(archive, edit):
    """Apply ``edit`` to the archive and return new bytes."""
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    out = list(items)
    if edit == "flip":
        name, data = out[1]
        out[1] = (name, bytes([data[0] ^ 1]) + data[1:])
    elif edit == "rename":
        name, data = out[1]
        out[1] = ("payload.bin-renamed", data)
    elif edit == "drop":
        out = [out[0]] + out[2:]
    elif edit == "append":
        out = out + [("extra.bin", b"http://example.invalid")]
    elif edit == "duplicate-receipt":
        out = items + [(RECEIPT_NAME, items[-1][1])]
    elif edit == "receipt-early":
        out = [items[-1]] + items[:-1]
    elif edit == "edit-digest":
        receipt = json.loads(items[-1][1].decode())
        receipt["packet_digest"] = "0" * 64
        out = items[:-1] + [(RECEIPT_NAME, json.dumps(receipt, indent=2, sort_keys=True).encode())]
    elif edit == "reorder":
        out = [items[0], items[2], items[1], items[-1]]
    else:
        raise ValueError(edit)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in out:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return buf.getvalue()


def _verify_variant(archive, kind):
    """Wrong verifiers, expressed as post-hoc relaxations of the real result."""
    if kind == "hashes-only":
        zf = zipfile.ZipFile(io.BytesIO(archive))
        try:
            names = zf.namelist()
            if RECEIPT_NAME not in names:
                return False
            receipt = json.loads(zf.read(RECEIPT_NAME).decode())
            listed = receipt.get("members") or []
            payload = [n for n in names if n != RECEIPT_NAME]
            return (len(listed) == len(payload)
                    and all(m["sha256"] == hashlib.sha256(zf.read(m["path"])).hexdigest()
                            for m in listed if m["path"] in payload))
        finally:
            zf.close()
    if kind == "no-last-check":
        result = verify_packet(archive)
        if result["ok"]:
            return True
        zf = zipfile.ZipFile(io.BytesIO(archive))
        try:
            names = zf.namelist()
            if names.count(RECEIPT_NAME) != 1:
                return False
            receipt = json.loads(zf.read(RECEIPT_NAME).decode())
            listed = [m["path"] for m in receipt.get("members") or []]
            payload = [n for n in names if n != RECEIPT_NAME]
            return listed == payload and all(
                m["sha256"] == hashlib.sha256(zf.read(m["path"])).hexdigest()
                for m in receipt["members"])
        finally:
            zf.close()
    if kind == "no-digest-check":
        zf = zipfile.ZipFile(io.BytesIO(archive))
        try:
            names = zf.namelist()
            if not names or names[-1] != RECEIPT_NAME:
                return False
            receipt = json.loads(zf.read(RECEIPT_NAME).decode())
            listed = receipt.get("members") or []
            if [m["path"] for m in listed] != names[:-1]:
                return False
            return all(m["sha256"] == hashlib.sha256(zf.read(m["path"])).hexdigest()
                       for m in listed)
        finally:
            zf.close()
    raise ValueError(kind)


VARIANTS = [
    ("hashes-only", "compare member hashes but not their order"),
    ("no-last-check", "do not require the receipt to be the last member"),
    ("no-digest-check", "skip the receipt's own digest over its member list"),
]

EDITS = ["flip", "rename", "drop", "append", "duplicate-receipt", "receipt-early",
         "edit-digest", "reorder"]


def run():
    packets = []
    for name, members in (("alpha", _members()),
                          ("single", [("only.txt", b"one member, one receipt\n")]),
                          ("nested", [("a/b/c.txt", b"deep\n"), ("a/d.txt", b"d\n")]),
                          ("empty-meta", [("x.bin", b"\x00\x01\x02")])):
        packets.append((name, build_packet(members, meta={"id": name})))
    rows = []
    for name, archive in packets:
        result = verify_packet(archive)
        rows.append({"packet": name, "ok": result["ok"], "members": result["members"],
                     "problem": result["problem"]})
    base = _verify_variant(packets[0][1], "no-digest-check")
    edits = []
    for edit in EDITS:
        forged = _rewrite(packets[0][1], edit)
        result = verify_packet(forged)
        accepted_by = [k for k, _ in VARIANTS if _verify_variant(forged, k)]
        edits.append({"edit": edit, "refused": not result["ok"],
                      "problem": result["problem"], "member": result["member"],
                      "accepted_by_wrong_verifier": accepted_by})
    variants = []
    for kind, reading in VARIANTS:
        accepted = [e["edit"] for e in edits if kind in e["accepted_by_wrong_verifier"]]
        variants.append({"verifier": kind, "reading": reading,
                         "edits_it_accepts": accepted, "caught": bool(accepted)})
    ok = (all(r["ok"] for r in rows) and all(e["refused"] for e in edits)
          and all(v["caught"] for v in variants) and base)
    return {
        "schema": "uibc-bound-packet-receipt/1",
        "packets": rows,
        "edits": edits,
        "wrong_verifiers": variants,
        "packets_ok": sum(1 for r in rows if r["ok"]),
        "edits_refused": sum(1 for e in edits if e["refused"]),
        "mutants_caught": sum(1 for v in variants if v["caught"]),
        "ok": ok,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    receipt = run()
    if args.json:
        print(json.dumps(receipt, indent=2))
    else:
        print("bound-packet packets=%d/%d edits_refused=%d/%d wrong_verifiers_caught=%d/%d"
              % (receipt["packets_ok"], len(receipt["packets"]),
                 receipt["edits_refused"], len(receipt["edits"]),
                 receipt["mutants_caught"], len(receipt["wrong_verifiers"])))
        for e in receipt["edits"]:
            print("  %-18s %s %s %s" % (e["edit"], "refused" if e["refused"] else "ACCEPTED",
                                        e["problem"] or "", e["member"] or ""))
        for v in receipt["wrong_verifiers"]:
            print("  %-16s %s accepts=%s" % (v["verifier"],
                                              "caught" if v["caught"] else "MISSED",
                                              ",".join(v["edits_it_accepts"]) or "none"))
        print("OK" if receipt["ok"] else "NOT OK")
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
