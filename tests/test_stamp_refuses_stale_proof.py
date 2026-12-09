"""A stamping run that changed nothing must not read as a success.

Measured 2026-12-09: `outsider_rerun.py --stamp` on a virtualenv without the
`opentimestamps` library left the previous 1566-byte proof in place, `anchor_ots`
reported that no calendar accepted the digest, and the function printed
`stamped: ... (1566 bytes)` and returned 0. The proof it left behind named the
retired digest while the receipt on disk had been resealed - the same defect
that closed PR #830, produced by our own tooling rather than by a stale branch.

These cases pin the two guards: a non-zero stamping run, and an exit-zero run
whose proof is about some other file.
"""

import hashlib
import os
import sys

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import outsider_rerun  # noqa: E402


def _write(path, data):
    with open(path, "wb") as f:
        f.write(data)
    return path


def _proof(digest, tag=b"Bitcoin"):
    """A file that contains a 32-byte digest the way a detached proof does.

    The guard asks one question - does the proof contain this receipt's sha256
    as 32 raw bytes - so a file carrying those bytes is enough to exercise it.
    """
    return b"\x00OpenTimestamps\x00\x00Proof\x0001" + digest + tag


def _setup(tmp_path, monkeypatch, receipt_bytes=b"receipt", proof_bytes=None):
    receipt = os.path.join(str(tmp_path), "receipt.json")
    proof = os.path.join(str(tmp_path), "receipt.json.ots")
    _write(receipt, receipt_bytes)
    if proof_bytes is not None:
        _write(proof, proof_bytes)
    monkeypatch.setattr(outsider_rerun, "RECEIPT", receipt)
    monkeypatch.setattr(outsider_rerun, "OTS", proof)
    monkeypatch.setattr(outsider_rerun, "check", lambda **kw: 0)
    monkeypatch.delenv("GITHUB_EVENT_NAME", raising=False)
    return receipt, proof


def test_a_failed_stamping_run_is_not_a_stamped_proof(tmp_path, monkeypatch):
    """anchor_ots exits non-zero, the old proof survives: refuse, do not print 'stamped'."""
    digest = hashlib.sha256(b"receipt").digest()
    _setup(tmp_path, monkeypatch, proof_bytes=_proof(digest))
    monkeypatch.setattr(outsider_rerun.subprocess, "run",
                        lambda *a, **k: type("P", (), {"returncode": 1, "stdout": "", "stderr": ""})())
    assert outsider_rerun.stamp_receipt() == 1


def test_an_exit_zero_run_that_leaves_a_foreign_proof_is_refused(tmp_path, monkeypatch):
    """The run claims success, but the proof on disk names another file."""
    wrong = hashlib.sha256(b"some other receipt").digest()
    _setup(tmp_path, monkeypatch, proof_bytes=_proof(wrong))
    monkeypatch.setattr(outsider_rerun.subprocess, "run",
                        lambda *a, **k: type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    assert outsider_rerun.stamp_receipt() == 1


def test_a_proof_about_this_receipt_is_accepted(tmp_path, monkeypatch):
    """The positive control: same run, proof that carries this receipt's digest."""
    digest = hashlib.sha256(b"receipt").digest()
    _setup(tmp_path, monkeypatch, proof_bytes=_proof(digest))
    monkeypatch.setattr(outsider_rerun.subprocess, "run",
                        lambda *a, **k: type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    assert outsider_rerun.stamp_receipt() == 0


def test_check_timestamp_refuses_a_proof_of_other_bytes(tmp_path, monkeypatch):
    """Outside a pull request the shipped proof must name the shipped receipt."""
    wrong = hashlib.sha256(b"some other receipt").digest()
    _setup(tmp_path, monkeypatch, proof_bytes=_proof(wrong))
    assert outsider_rerun.check_timestamp() is False


def test_check_timestamp_is_missing_proof_is_not_true(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, proof_bytes=None)
    assert outsider_rerun.check_timestamp() is False


def test_the_pull_request_carve_out_is_unchanged(tmp_path, monkeypatch):
    """A pull request rewrites the receipt, so a proof of another file is expected there."""
    wrong = hashlib.sha256(b"some other receipt").digest()
    _setup(tmp_path, monkeypatch, proof_bytes=_proof(wrong))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert outsider_rerun.check_timestamp() is True
