"""A packet whose receipt travels inside it must survive a hostile pass-through."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from uibc_core.bound_packet import (
    FIXED_TIME,
    RECEIPT_NAME,
    SCHEMA,
    build_packet,
    packet_digest,
    verify_packet,
)

ROOT = Path(__file__).resolve().parents[1]


def members():
    return [("receipt.json", json.dumps({"case": "alpha"}).encode()),
            ("payload.bin", bytes(range(64)))]


def rezip(items):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in items:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return buf.getvalue()


def test_a_fresh_packet_verifies_and_names_its_members():
    result = verify_packet(build_packet(members(), meta={"id": "t"}))
    assert result["ok"] is True
    assert result["members"] == 2
    assert result["problem"] is None


def test_the_same_members_produce_the_same_bytes():
    a = build_packet(members())
    b = build_packet(members())
    assert a == b


def test_a_changed_payload_byte_is_named():
    archive = build_packet(members())
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    items[1] = (items[1][0], b"\xff" + items[1][1][1:])
    result = verify_packet(rezip(items))
    assert result["ok"] is False
    assert result["problem"] == "sha256 differs"
    assert result["member"] == "payload.bin"


def test_a_stripped_receipt_is_not_the_packet():
    archive = build_packet(members())
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist() if n != RECEIPT_NAME]
    zf.close()
    result = verify_packet(rezip(items))
    assert result["ok"] is False
    assert "no %s" % RECEIPT_NAME in result["problem"]


def test_a_member_added_after_the_receipt_is_refused():
    archive = build_packet(members())
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    result = verify_packet(rezip(items + [("late.bin", b"x")]))
    assert result["ok"] is False
    assert result["member"] == "late.bin"


def test_two_receipts_are_refused():
    archive = build_packet(members())
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    result = verify_packet(rezip(items + [(RECEIPT_NAME, items[-1][1])]))
    assert result["ok"] is False
    assert result["problem"] == "more than one receipt"


def test_reordering_two_members_is_refused():
    archive = build_packet([("a.bin", b"a"), ("b.bin", b"b"), ("c.bin", b"c")])
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    zf.close()
    swapped = [items[0], items[2], items[1], items[-1]]
    result = verify_packet(rezip(swapped))
    assert result["ok"] is False
    assert "member order" in result["problem"]


def test_the_receipt_digest_is_recomputed_not_trusted():
    archive = build_packet(members())
    zf = zipfile.ZipFile(io.BytesIO(archive))
    items = [(n, zf.read(n)) for n in zf.namelist()]
    receipt = json.loads(items[-1][1].decode())
    receipt["packet_digest"] = "0" * 64
    items[-1] = (RECEIPT_NAME, json.dumps(receipt, indent=2, sort_keys=True).encode())
    zf.close()
    result = verify_packet(rezip(items))
    assert result["ok"] is False
    assert "does not match its member list" in result["problem"]


def test_packet_digest_depends_on_order():
    a = [("x", b"1"), ("y", b"2")]
    b = [("y", b"2"), ("x", b"1")]
    assert packet_digest(a) != packet_digest(b)


def test_bad_members_are_refused_at_build_time():
    for bad in ([], [("", b"1")], [("a", b"1"), ("a", b"2")], [(RECEIPT_NAME, b"x")]):
        try:
            build_packet(bad)
        except ValueError:
            continue
        raise AssertionError("accepted %r" % (bad,))


def test_schema_is_declared_in_the_receipt():
    archive = build_packet(members())
    zf = zipfile.ZipFile(io.BytesIO(archive))
    receipt = json.loads(zf.read(RECEIPT_NAME).decode())
    zf.close()
    assert receipt["schema"] == SCHEMA


def test_runner_reports_every_edit_refused_and_every_wrong_verifier_caught():
    out = subprocess.run([sys.executable, "tools/run_bound_packet.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "packets=4/4" in out
    assert "edits_refused=8/8" in out
    assert "wrong_verifiers_caught=3/3" in out
    assert out.strip().endswith("OK")
