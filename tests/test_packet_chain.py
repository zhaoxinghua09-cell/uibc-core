"""Both claims, and the two ways to check only one of them."""

from __future__ import annotations

import io
import subprocess
import sys
import zipfile
from pathlib import Path

from uibc_core.bound_packet import build_packet, verify_packet
from uibc_core.packet_chain import SCHEMA, packet_leaf, verify_packet_in_head
from uibc_core.tlog import inclusion_proof, mth, verify_inclusion_standalone

ROOT = Path(__file__).resolve().parents[1]


def members(n, salt=b""):
    return [("m%02d.bin" % i, salt + bytes([i]) * (8 + i)) for i in range(n)]


def log_of(size):
    packets = [build_packet(members(1 + i)) for i in range(size)]
    return packets, [packet_leaf(p) for p in packets]


def test_a_logged_packet_answers_both_claims():
    packets, leaves = log_of(5)
    result = verify_packet_in_head(packets[2], 2, 5, inclusion_proof(2, leaves), mth(leaves))
    assert result["ok"] is True
    assert result["binding"] is True and result["inclusion"] is True
    assert result["schema"] == SCHEMA


def test_every_index_of_every_small_size_verifies():
    for size in (1, 2, 3, 5, 9):
        packets, leaves = log_of(size)
        root = mth(leaves)
        for index in range(size):
            proof = [] if size == 1 else inclusion_proof(index, leaves)
            assert verify_packet_in_head(packets[index], index, size, proof, root)["ok"] is True


def test_a_tampered_member_is_named_by_the_binding_side():
    packets, leaves = log_of(3)
    archive = packets[1]
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    items[1] = (items[1][0], b"\xff" + items[1][1][1:])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n, d in items:
            zf.writestr(n, d)
    result = verify_packet_in_head(buf.getvalue(), 1, 3, inclusion_proof(1, leaves), mth(leaves))
    assert result["ok"] is False
    assert result["binding"] is False
    assert result["problem"].startswith("binding:")
    assert result["member"] == "m01.bin"


def test_a_packet_without_a_proof_is_refused_and_says_which_half():
    packets, leaves = log_of(3)
    result = verify_packet_in_head(packets[1], 1, 3, [], mth(leaves))
    assert result["ok"] is False
    assert result["binding"] is True
    assert result["inclusion"] is False
    assert result["problem"].startswith("inclusion:")


def test_a_proof_from_another_head_is_refused():
    packets, leaves = log_of(9)
    result = verify_packet_in_head(packets[3], 3, 9, inclusion_proof(3, leaves), mth(leaves[:8]))
    assert result["ok"] is False
    assert result["binding"] is True


def test_a_neighbouring_index_is_refused():
    packets, leaves = log_of(9)
    result = verify_packet_in_head(packets[4], 3, 9, inclusion_proof(3, leaves), mth(leaves))
    assert result["ok"] is False


def test_the_leaf_binds_the_bytes_not_the_digest():
    a = build_packet(members(2))
    assert packet_leaf(a) != packet_leaf(a + b"\x00")


def test_the_leaf_is_the_rfc6962_leaf_over_the_archive():
    a = build_packet(members(2))
    from uibc_core.merkle import leaf_hash
    assert packet_leaf(a) == leaf_hash(a)


def test_a_root_as_hex_is_accepted():
    packets, leaves = log_of(2)
    result = verify_packet_in_head(packets[0], 0, 2, inclusion_proof(0, leaves), mth(leaves).hex())
    assert result["ok"] is True


def test_binding_only_accepts_what_the_pair_refuses():
    packets, leaves = log_of(4)
    good = packets[2]
    proof = inclusion_proof(2, leaves)
    root = mth(leaves)
    assert verify_packet(good)["ok"] is True
    assert verify_packet_in_head(good, 3, 4, proof, root)["ok"] is False
    assert verify_inclusion_standalone(2, 4, packet_leaf(good), root, proof) is True


def test_the_runner_reports_the_same_readings():
    out = subprocess.run([sys.executable, "tools/run_packet_chain.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "packets in head: 37/37" in out
    assert "forgeries refused: 4/4" in out
    assert "binding-only accepts 3/4" in out
    assert out.strip().endswith("OK")
