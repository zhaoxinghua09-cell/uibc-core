"""`--stamp` must not quietly trade a Bitcoin block for a pending proof.

Measured 2026-12-07 on a throwaway copy of `f12d43c3`: the published proof carried
`BitcoinBlockHeaderAttestation(979115)` (1705 B); one `--stamp` replaced it with a
740 B pending proof, exit 0, no warning, and the only visible trace was the status
word going backwards. These tests keep the guard in place.
"""

import hashlib
import importlib.util
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_tool():
    spec = importlib.util.spec_from_file_location(
        "outsider_rerun", os.path.join(HERE, "tools", "outsider_rerun.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _proof(tool, tmp_path, monkeypatch, carries_block, names_receipt):
    """Build a receipt + proof pair on disk and point the tool at them."""
    receipt = tmp_path / "receipt.json"
    receipt.write_bytes(b'{"tree_sha256": "deadbeef"}')
    digest = hashlib.sha256(receipt.read_bytes()).digest()
    raw = bytearray(b"OTS\x00header")
    if carries_block:
        raw += tool.BLOCK_TAG
    if names_receipt:
        raw += digest
    proof = tmp_path / "receipt.json.ots"
    proof.write_bytes(bytes(raw))
    monkeypatch.setattr(tool, "RECEIPT", str(receipt))
    monkeypatch.setattr(tool, "OTS", str(proof))
    return receipt, proof


def test_the_block_tag_is_the_serialized_attestation(tmp_path, monkeypatch):
    tool = load_tool()
    assert tool.BLOCK_TAG.hex() == "0588960d73d71901"
    receipt, proof = _proof(tool, tmp_path, monkeypatch, carries_block=True, names_receipt=True)
    assert tool.proof_carries_block() == (True, True)
    proof.write_bytes(b"OTS\x00no-block-here")
    assert tool.proof_carries_block() == (False, False)


def test_a_missing_proof_is_not_a_block(tmp_path, monkeypatch):
    tool = load_tool()
    monkeypatch.setattr(tool, "RECEIPT", str(tmp_path / "receipt.json"))
    monkeypatch.setattr(tool, "OTS", str(tmp_path / "nothing.ots"))
    assert tool.proof_carries_block() == (False, False)


def test_stamping_over_a_live_block_is_refused(tmp_path, monkeypatch, capsys):
    tool = load_tool()
    receipt, proof = _proof(tool, tmp_path, monkeypatch, carries_block=True, names_receipt=True)
    before = proof.read_bytes()
    monkeypatch.setattr(tool, "check", lambda **kw: 0)

    def explode(*a, **kw):
        raise AssertionError("stamp ran, so the block was already gone")

    monkeypatch.setattr(tool.subprocess, "run", explode)
    assert tool.stamp_receipt() == 1
    assert proof.read_bytes() == before
    out = capsys.readouterr().out
    assert "already carries a Bitcoin block" in out
    assert "--restamp" in out


def test_restamp_says_the_block_is_unwanted(tmp_path, monkeypatch):
    tool = load_tool()
    receipt, proof = _proof(tool, tmp_path, monkeypatch, carries_block=True, names_receipt=True)
    monkeypatch.setattr(tool, "check", lambda **kw: 0)

    def fake_run(cmd, **kw):
        # A real stamping run writes a proof of the receipt on disk, so the fake
        # has to as well: a proof that names other bytes is the defect the new
        # guard in stamp_receipt refuses (measured 2026-12-09).
        digest = hashlib.sha256(receipt.read_bytes()).digest()
        proof.write_bytes(b"OTS\x00pending" + digest)

        class R:
            returncode = 0
            stdout = "status=pending_calendar"
            stderr = ""
        return R()

    monkeypatch.setattr(tool.subprocess, "run", fake_run)
    assert tool.stamp_receipt(restamp=True) == 0
    assert proof.read_bytes().startswith(b"OTS\x00pending")


def test_a_block_about_a_stale_receipt_is_replaced_without_ceremony(tmp_path, monkeypatch):
    """A re-sealed receipt needs a fresh proof; the old block names other bytes."""
    tool = load_tool()
    receipt, proof = _proof(tool, tmp_path, monkeypatch, carries_block=True, names_receipt=False)
    monkeypatch.setattr(tool, "check", lambda **kw: 0)

    def fake_run(cmd, **kw):
        # A real stamping run writes a proof of the receipt on disk, so the fake
        # has to as well: a proof that names other bytes is the defect the new
        # guard in stamp_receipt refuses (measured 2026-12-09).
        digest = hashlib.sha256(receipt.read_bytes()).digest()
        proof.write_bytes(b"OTS\x00pending" + digest)

        class R:
            returncode = 0
            stdout = "status=pending_calendar"
            stderr = ""
        return R()

    monkeypatch.setattr(tool.subprocess, "run", fake_run)
    assert tool.stamp_receipt() == 0