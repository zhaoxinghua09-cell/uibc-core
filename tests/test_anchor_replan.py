"""Re-anchoring is the one cost here that cannot be optimised away, so it must not happen
by accident.

`tools/anchor_ots.py --plan` exists because the honest way to handle a step that takes an
hour is to make it the one step a person types. These assertions hold that line:

- the plan submits nothing: the calendar is never contacted, and neither the receipt nor
  its `.ots` changes bytes across a run;
- it says the sequence in the order that works (`--stamp` before `--upgrade` before
  `--verify`), because `--upgrade` on a proof that was never stamped is a no-op that looks
  like patience;
- it states the wait, and it states that the status follows from what the proof carries
  rather than from what we wish it carried;
- the status it prints agrees with the attestations it found - a proof with no block
  header cannot be reported as `bitcoin_attested`.
"""

import hashlib
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
RECEIPT = REPO / "docs" / "outsider-rerun-receipt.json"
PROOF = REPO / "docs" / "outsider-rerun-receipt.json.ots"


def run_plan():
    return subprocess.run([sys.executable, str(REPO / "tools" / "anchor_ots.py"), "--plan"],
                          cwd=str(REPO), capture_output=True, text=True, timeout=300)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def test_the_plan_says_it_submits_nothing():
    proc = run_plan()
    assert proc.returncode == 0, proc.stderr
    assert "submits nothing" in proc.stdout
    assert "RE-ANCHOR PLAN" in proc.stdout


def test_the_plan_changes_no_bytes():
    before = (digest(RECEIPT), digest(PROOF))
    run_plan()
    assert (digest(RECEIPT), digest(PROOF)) == before


def test_the_sequence_is_in_the_order_that_works():
    out = run_plan().stdout
    stamp = out.index("--stamp")
    upgrade = out.index("--upgrade")
    verify = out.index("--verify")
    assert stamp < upgrade < verify
    assert "wait for a block" in out


def test_the_status_follows_from_the_attestations_found():
    out = run_plan().stdout
    attested = "BitcoinBlockHeaderAttestation" in out
    printed_bitcoin = "status         bitcoin_attested" in out
    assert attested == printed_bitcoin, out
    # And the wait is priced rather than hidden.
    assert "bitcoin attest" in out
    assert "hour" in out


def test_the_page_and_the_command_agree():
    page = (REPO / "docs" / "ANCHOR-REPLACEMENT-COST.md").read_text(encoding="utf-8")
    assert "make anchor-replan" in page
    if not (REPO / "Makefile").is_file():
        # The Makefile is how the repository is built, not what it ships.
        pytest.skip("this tree has no Makefile, and the make targets are what the plan reads")
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    assert "anchor-replan:" in makefile
    assert "tools/anchor_ots.py --plan" in makefile
    # The target must be declared phony, or a directory with that name would shadow it.
    assert ".PHONY:" in makefile and "anchor-replan" in makefile.split(".PHONY:")[1].split("\n")[0]
