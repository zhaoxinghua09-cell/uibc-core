"""Recompute the `/2` inclusion proof with nothing but the standard library.

Purpose: an outsider who does not trust `uibc_core` or the Node reader can still
check that a receipt's leaf, index, tree size and path name a real position in
a tree over the package's own evidence digests. This is a third implementation
written from the written rule, not a copy of either reader: decode the COSE
structure by hand, hash leaves as SHA-256(0x00 || content digest), order them by
ascending digest, fold with SHA-256(0x01 || left || right) splitting at the
largest power of two below the size, and walk the path upward.

What it does not do: check the signature, the issuer list, or the registered
value bytes. Those need the public key and an Ed25519 implementation; the
verdict table in `conformance/profile2/cases.json` is where they are covered.

    python tools/check_inclusion_byhand.py [--json]
"""

import argparse
import hashlib
import io
import json
import os
import sys


def _len_(b, i, m):
    v = m & 0x1F
    if v < 24:
        return v, i
    n = {24: 1, 25: 2, 26: 4, 27: 8}[v]
    return int.from_bytes(b[i:i + n], "big"), i + n


def decode(b, i=0):
    """Minimal CBOR: uint, negint, bytes, text, array, map, null, bool."""
    m = b[i]
    i += 1
    major = m >> 5
    if major == 0:
        v, i = _len_(b, i, m)
        return v, i
    if major == 1:
        v, i = _len_(b, i, m)
        return -1 - v, i
    if major == 2:
        n, i = _len_(b, i, m)
        return bytes(b[i:i + n]), i + n
    if major == 3:
        n, i = _len_(b, i, m)
        return b[i:i + n].decode("utf-8", "replace"), i + n
    if major == 4:
        n, i = _len_(b, i, m)
        out = []
        for _ in range(n):
            v, i = decode(b, i)
            out.append(v)
        return out, i
    if major == 5:
        n, i = _len_(b, i, m)
        out = {}
        for _ in range(n):
            k, i = decode(b, i)
            v, i = decode(b, i)
            out[k] = v
        return out, i
    if m == 0xF6:
        return None, i
    if m == 0xF4:
        return False, i
    if m == 0xF5:
        return True, i
    raise ValueError("unsupported CBOR major %d at offset %d" % (major, i - 1))


H = lambda x: hashlib.sha256(x).digest()


def leaf(content_digest_hex):
    return H(b"\x00" + bytes.fromhex(content_digest_hex))


def mth(leaves):
    if not leaves:
        return H(b"")
    if len(leaves) == 1:
        return leaves[0]
    k = 1
    while k * 2 < len(leaves):
        k *= 2
    return H(b"\x01" + mth(leaves[:k]) + mth(leaves[k:]))


def root_from_path(index, size, leaf_hash, path):
    fn, sn, r = index, size - 1, leaf_hash
    for p in path:
        if fn & 1 or fn == sn:
            r = H(b"\x01" + p + r)
        else:
            r = H(b"\x01" + r + p)
        fn >>= 1
        sn >>= 1
    return r


def package_digests(pkg_dir):
    idx = json.load(io.open(os.path.join(pkg_dir, "evidence", "index.json"), encoding="utf-8"))
    return sorted(e["content_hash"] for e in idx["entries"])


def check_one(repo_root, case):
    raw = open(os.path.join(repo_root, "conformance", "profile2", case["receipt"]), "rb").read()
    top, _ = decode(raw)
    if not isinstance(top, list) or len(top) != 4:
        return {"id": case["id"], "outcome": "SKIP", "why": "not a COSE_Sign1 array"}
    protected = top[0]
    if not isinstance(protected, bytes):
        return {"id": case["id"], "outcome": "SKIP", "why": "no protected header bytes"}
    hdr, _ = decode(protected)
    if not isinstance(hdr, dict) or 396 not in hdr:
        return {"id": case["id"], "outcome": "SKIP", "why": "no vdp (COSE label 396)"}
    vdp_raw = hdr[396]
    try:
        vdp, _ = decode(vdp_raw) if isinstance(vdp_raw, bytes) else (None, None)
    except ValueError:
        return {"id": case["id"], "outcome": "SKIP", "why": "vdp is not decodable CBOR"}
    if not isinstance(vdp, list) or len(vdp) != 4:
        return {"id": case["id"], "outcome": "SKIP", "why": "vdp is not a four-element array"}
    leaf_hash, index, size, path = vdp
    if not isinstance(leaf_hash, bytes) or not isinstance(index, int) or not isinstance(size, int):
        return {"id": case["id"], "outcome": "SKIP", "why": "vdp element types"}
    digests = package_digests(os.path.join(repo_root, case["package"]))
    leaves = [leaf(d) for d in digests]
    root = mth(leaves)
    in_range = 0 <= index < len(leaves)
    leaf_ok = in_range and leaves[index] == leaf_hash
    path_ok = in_range and root_from_path(index, size, leaf_hash, path) == root
    size_ok = size == len(leaves)
    return {"id": case["id"], "outcome": "CHECKED", "leaf_ok": leaf_ok,
            "path_ok": path_ok, "size_ok": size_ok, "expected": case["expected"]["verdict"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    doc = json.load(io.open(os.path.join(repo, "conformance", "profile2", "cases.json"), encoding="utf-8"))
    rows = [check_one(repo, c) for c in doc["cases"]]
    bad = []
    for r in rows:
        if r["outcome"] != "CHECKED":
            continue
        good = r["leaf_ok"] and r["path_ok"] and r["size_ok"]
        if r["expected"] == "OK" and not good:
            bad.append("%s: an OK case that this third implementation cannot confirm" % r["id"])
        if r["expected"] == "FAIL_INCLUSION" and good:
            bad.append("%s: a case refused for its inclusion proof that this third implementation"
                       " finds internally consistent" % r["id"])
    ok_cases = [r["id"] for r in rows if r["outcome"] == "CHECKED" and r["expected"] == "OK"]
    if a.json:
        print(json.dumps({"checked": sum(1 for r in rows if r["outcome"] == "CHECKED"),
                          "ok_cases": ok_cases, "problems": bad, "rows": rows},
                         ensure_ascii=False, indent=1))
    else:
        for r in rows:
            if r["outcome"] == "CHECKED":
                print("  %-18s leaf %-5s path %-5s size %-5s expected %s"
                      % (r["id"], r["leaf_ok"], r["path_ok"], r["size_ok"], r["expected"]))
            else:
                print("  %-18s skipped: %s" % (r["id"], r["why"]))
        print("checked %d case(s); OK cases confirmed: %s"
              % (sum(1 for r in rows if r["outcome"] == "CHECKED"), ", ".join(ok_cases) or "none"))
    for b in bad:
        print("PROBLEM:", b)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
