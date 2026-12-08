#!/usr/bin/env python3
"""Check an OpenTimestamps proof against the Bitcoin block header it claims.

`tools/anchor_ots.py` counts the attestations a proof carries: it can tell you
`bitcoin_block` nodes exist, or that the proof is still `pending_calendar`. It does
not look at any block header, so "bitcoin_attested" so far only ever meant "there is
a BitcoinBlockHeaderAttestation node in here". Whether the merkle root that node
commits to equals the merkle root of the block at that height has been checked by
hand and written into a ledger - a claim, not a check.

This tool closes that gap:

    python tools/verify_anchor.py --proof docs/outsider-rerun-receipt.json.ots

For every BitcoinBlockHeaderAttestation it

  1. takes the 32 bytes the proof commits to at that node,
  2. asks blockstream for the block hash at that height (a bare text answer),
  3. asks blockstream for that block (JSON, carries merkle_root),
  4. reverses the proof's bytes - the commitment is little-endian - and compares,
  5. prints MATCH / MISMATCH per attestation.

Offline: pass --block-json BLOCK.json (one object, or a list keyed by height) and
nothing is fetched.

status= on stdout follows the same convention as anchor_ots.py, so a caller can grep
it: block_header_verified | block_header_mismatch | not_anchored.

Exit codes: 0 every attestation matched, 1 a mismatch or a fetch failure, 2 no
Bitcoin attestation at all (a pending proof is not a failure - it is not anchored yet).
"""

from __future__ import annotations

import argparse
import json
import time
import sys
import urllib.request

DEFAULT_API = "https://blockstream.info/api"


def walk(timestamp, depth=0):
    """Yield (message, attestation) for every attestation in the tree."""
    for att in getattr(timestamp, "attestations", ()) or ():
        yield timestamp.msg, att
    # .ops maps an operation to its child timestamp; iterating the dict would walk
    # the operations instead, and every proof would look empty.
    for child in (getattr(timestamp, "ops", {}) or {}).values():
        yield from walk(child, depth + 1)


def fetch_text(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:      # noqa: S310
        return r.read().decode().strip()


def fetch_json(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:      # noqa: S310
        return json.load(r)


def fetch_block(api, height, tries=4):
    """Blockstream 会偶发 503/限流；取不到头不等于证明错了，所以要重试并允许最终未知。"""
    last = None
    for attempt in range(tries):
        try:
            block_hash = fetch_text(f"{api}/block-height/{height}")
            return fetch_json(f"{api}/block/{block_hash}")
        except Exception as exc:                                  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise last


def load_proof(path):
    from opentimestamps.core.timestamp import DetachedTimestampFile
    from opentimestamps.core.serialize import BytesDeserializationContext

    with open(path, "rb") as handle:
        raw = handle.read()
    detached = DetachedTimestampFile.deserialize(BytesDeserializationContext(raw))
    return detached.timestamp, getattr(detached.file_digest, "hex", lambda: "")()


def block_attestations(timestamp):
    """[(height, 32-byte commitment)] for every Bitcoin attestation."""
    found = []
    for message, att in walk(timestamp):
        height = getattr(att, "height", None)
        if isinstance(height, int):
            found.append((height, message))
    return sorted(found)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--proof", "--ots", dest="proof", required=True,
                    help="the .ots file to check")
    ap.add_argument("--api", default=DEFAULT_API, help="block explorer base (blockstream syntax)")
    ap.add_argument("--block-json", help="offline: a block object, or a list of them")
    ap.add_argument("--json", action="store_true", help="machine-readable summary on the last line")
    args = ap.parse_args()

    try:
        timestamp, digest = load_proof(args.proof)
    except Exception as exc:                                     # noqa: BLE001
        print(f"FAIL cannot read the proof: {exc}")
        return 1

    found = block_attestations(timestamp)
    print(f"proof {args.proof}")
    print(f"file digest {digest}")

    offline = {}
    if args.block_json:
        raw = json.load(open(args.block_json, encoding="utf-8"))
        for block in (raw if isinstance(raw, list) else [raw]):
            if block.get("height") is not None:
                offline[int(block["height"])] = block

    if not found:
        print("NOT-ANCHORED no BitcoinBlockHeaderAttestation in this proof")
        print("status=not_anchored")
        if args.json:
            print(json.dumps({"status": "not_anchored", "ok": False, "exit": 2,
                              "file_digest": digest, "attestations": []}))
        return 2

    bad = []
    unknown = []
    rows = []
    for height, message in found:
        block = offline.get(height)
        if block is None:
            try:
                block = fetch_block(args.api, height)
            except Exception as exc:                            # noqa: BLE001
                # 取不到数据 → 未知，不是不符。绝不能把"没查成"写成"查出错"。
                print(f"UNVERIFIED block {height}: header unavailable ({exc})")
                unknown.append(height)
                rows.append({"height": height, "ok": None, "error": str(exc)})
                continue
        stated = str(block.get("merkle_root", "")).lower()
        computed = message[::-1].hex()            # the commitment is little-endian
        ok = computed == stated
        if not ok:
            bad.append(height)
        rows.append({"height": height, "ok": ok, "proof": computed, "block": stated,
                     "block_id": block.get("id"), "time": block.get("timestamp")})
        print(f"{'MATCH' if ok else 'MISMATCH'} block {height} "
              f"id={block.get('id', '?')} time={block.get('timestamp')}")
        print(f"        proof merkle_root {computed}")
        print(f"        block merkle_root {stated}")

    if bad:
        status, code = "block_header_mismatch", 1
        print(f"VERDICT FAIL ({len(bad)} of {len(found)} attestation(s) do not match)")
    elif unknown:
        status, code = "block_header_unverified", 3
        print(f"VERDICT INCOMPLETE ({len(unknown)} of {len(found)} header(s) could not be fetched; "
              f"{len(rows) - len(unknown)} checked, all match)")
    else:
        status, code = "block_header_verified", 0
        print(f"VERDICT MATCH ({len(found)} attestation(s) equal to the real block headers)")
    print(f"status={status}")
    if args.json:
        print(json.dumps({"status": status, "ok": code == 0, "exit": code,
                          "file_digest": digest, "attestations": rows,
                          "mismatch": bad, "unverified": unknown}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())