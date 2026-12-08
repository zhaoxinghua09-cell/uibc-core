"""The reseal loop is a command now, so these tests pin the two refusals it owns.

Measured 2026-12-09 (round 59): one change took ten commits, eight of them `chore:
reseal`. The tool was right and the loop was a paragraph of advice in a Makefile
recipe - `rebuild --all ; git add -A && git commit` twice. Advice is not a command,
and a person executing it is not a gate.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import rebuild  # noqa: E402
import reseal_loop as rl  # noqa: E402


class _Proc:
    def __init__(self, rc=0):
        self.returncode = rc


def test_the_generated_set_is_exactly_what_the_writers_own():
    writers = {art for _n, _a, arts in rebuild.WRITERS for art in arts}
    assert set(rl.GENERATED) == writers
    assert "docs/outsider-rerun-receipt.json" in rl.GENERATED


def test_a_hand_edit_cannot_ride_into_a_reseal_commit(monkeypatch):
    monkeypatch.setattr(rl, "changed_paths",
                        lambda: ["docs/EVIDENCE-INDEX.md", "README.md"])
    said = []
    rc = rl.reseal(run=lambda *a, **k: _Proc(0), say=said.append)
    assert rc == 1
    joined = "\n".join(said)
    assert "RESEAL REFUSED" in joined and "README.md" in joined


def test_a_clean_tree_converges_in_one_pass_and_commits_nothing(monkeypatch):
    monkeypatch.setattr(rl, "changed_paths", lambda: [])
    calls = []

    def run(argv, cwd=None):
        calls.append(list(argv))
        return _Proc(0)

    said = []
    rc = rl.reseal(run=run, say=said.append)
    assert rc == 0
    assert "RESEAL CONVERGED after 1 pass(es)" in "\n".join(said)
    assert not any(c[:2] == ["git", "commit"] for c in calls)


def test_the_reading_names_the_number_that_used_to_be_ten(monkeypatch):
    seen = {"n": 0}

    def changed():
        seen["n"] += 1
        return ["docs/EVIDENCE-INDEX.md"] if seen["n"] == 1 else []

    monkeypatch.setattr(rl, "changed_paths", changed)
    said = []
    rc = rl.reseal(run=lambda *a, **k: _Proc(0), say=said.append)
    assert rc == 0
    assert "RESEAL CONVERGED after 2 pass(es)" in "\n".join(said)


def test_it_stops_at_the_bound_instead_of_committing_forever(monkeypatch):
    monkeypatch.setattr(rl, "changed_paths", lambda: ["docs/EVIDENCE-INDEX.md"])
    said = []
    rc = rl.reseal(max_passes=2, run=lambda *a, **k: _Proc(0), say=said.append)
    assert rc == 1
    assert "RESEAL UNSTABLE" in "\n".join(said)


def test_the_declared_pair_is_convergence_not_drift(monkeypatch):
    """Measured 2026-12-09: with commits in the loop, four passes still moved two paths.

    The receipt names the commit that will carry it and the `.ots` stamps those bytes,
    so neither can settle by committing again. They are restored instead.
    """
    monkeypatch.setattr(rl, "changed_paths",
                        lambda: ["docs/outsider-rerun-receipt.json", "docs/outsider-rerun-receipt.json.ots"])
    calls = []
    said = []
    rc = rl.reseal(run=lambda argv, cwd=None: calls.append(list(argv)) or _Proc(0), say=said.append)
    assert rc == 0
    assert any(c[:2] == ["git", "checkout"] for c in calls)
    assert not any(c[:2] == ["git", "commit"] for c in calls)
    assert "declared pair" in "\n".join(said)
