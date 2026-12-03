"""One archive, two claims: did it change, and was it in the log we published."""

from __future__ import annotations

import io
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from uibc_core.bound_packet import build_packet
from uibc_core.packet_chain import packet_leaf, verify_packet_in_head
from uibc_core.tlog import inclusion_proof, mth


def rezip(items):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in items:
            zf.writestr(name, data)
    return buf.getvalue()


def members(n):
    return [("f%02d.bin" % i, bytes([i]) * (8 + i)) for i in range(n)]


def make(size_total):
    """A log of `size_total` archives, one of which is the subject."""
    packets = [build_packet(members(1 + i)) for i in range(size_total)]
    leaves = [packet_leaf(p) for p in packets]
    return packets, leaves


def binding_only(packet, index, size, proof, root):
    """Checks the receipt and nothing else."""
    from uibc_core.bound_packet import verify_packet
    return verify_packet(packet)["ok"]


def log_only(packet, index, size, proof, root):
    """Checks the proof and nothing else."""
    from uibc_core.tlog import verify_inclusion_standalone
    return verify_inclusion_standalone(index, size, packet_leaf(packet), root, proof)


def main():
    work = pathlib.Path(__file__).resolve().parents[1]
    (work / "tools/out").mkdir(parents=True, exist_ok=True)

    sizes = [1, 2, 3, 5, 9, 17]
    valid = 0
    for size in sizes:
        packets, leaves = make(size)
        root = mth(leaves)
        for index in range(size):
            proof = inclusion_proof(index, leaves) if size > 1 else []
            r = verify_packet_in_head(packets[index], index, size, proof, root)
            if r["ok"]:
                valid += 1
    total = sum(sizes)
    print("packets in head: %d/%d archives with their own proof verify" % (valid, total))

    packets, leaves = make(9)
    root = mth(leaves)
    good_index = 3
    good_proof = inclusion_proof(good_index, leaves)
    good = packets[good_index]

    tampered = None
    zf = zipfile.ZipFile(io.BytesIO(good))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    items[1] = (items[1][0], b"\xff" + items[1][1][1:])
    tampered = rezip(items)

    forged = {
        "tampered member, original proof": (tampered, good_index, 9, good_proof, root),
        "neighbouring index, its own proof": (packets[good_index + 1], good_index, 9, good_proof, root),
        "same packet, proof from another head": (good, 4, 9, inclusion_proof(4, leaves), mth(leaves[:8])),
        "no proof at all": (good, good_index, 9, [], root),
    }
    refused = 0
    for name, args in forged.items():
        r = verify_packet_in_head(*args)
        if not r["ok"]:
            refused += 1
    print("forgeries refused: %d/%d" % (refused, len(forged)))

    binding_only_accepted = sum(1 for args in forged.values() if binding_only(*args))
    log_only_accepted = sum(1 for args in forged.values() if log_only(*args))
    print("binding-only accepts %d/%d forgeries; log-only accepts %d/%d"
          % (binding_only_accepted, len(forged), log_only_accepted, len(forged)))

    proof_for_leaf = {"leaf": packet_leaf(good).hex(), "index": good_index, "size": 9}
    print("leaf %s at %d of %d" % (proof_for_leaf["leaf"][:16], good_index, 9))
    print("OK")


main()
