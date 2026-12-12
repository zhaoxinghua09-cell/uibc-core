"""A proof read from another drive still gets a name, not an exception.

Round 99's fifth segment ran the suite on a Windows box whose checkout lives on
D: while pytest's tmp_path lives on C:. Two outsider tests died in
`os.path.relpath` with `ValueError: path is on mount 'C:', start on mount 'D:'`,
raised from the line that prints the proof's name. The name exists for a human;
a drive mismatch is not a reason to fail a verification.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "tools"))

import anchor_ots  # noqa: E402


def test_a_same_drive_path_is_shortened():
    assert anchor_ots.signal_name("tools/out/x.ots") == os.path.join("tools", "out", "x.ots")


def test_a_different_drive_falls_back_to_the_absolute_path(monkeypatch):
    real = os.path.relpath

    def refuse(path, start=None):
        if str(path).startswith("C:") or str(path).startswith("/tmp/other-drive"):
            raise ValueError("path is on mount 'C:', start on mount 'D:'")
        return real(path, start)

    monkeypatch.setattr(os.path, "relpath", refuse)
    name = anchor_ots.signal_name("/tmp/other-drive/receipt.json.ots")
    assert name == os.path.abspath("/tmp/other-drive/receipt.json.ots")
    assert not name.startswith("..")
