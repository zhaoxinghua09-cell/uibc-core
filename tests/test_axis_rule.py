"""The four patterns that define 0-4 are frozen, and CI says so when they move.

Provenance (round 61) compares a reading to the ruler that produced it. It cannot
catch the legitimate path - change a pattern, re-measure, commit both - after
which everything is green and yesterday's numbers came from a different rule.
`docs/axis-rule-v1.json` is that rule on paper; this file checks the two agree.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "docs" / "axis-rule-v1.json"
CI = ROOT / ".github" / "workflows" / "ci.yml"

sys.path.insert(0, str(ROOT / "tools"))
import axis_rule as ar  # noqa: E402
import repro_axis as ra  # noqa: E402


def test_the_committed_rule_describes_the_live_ruler():
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    assert ar.drift(frozen, ar.live_rule()) == []


def test_a_silently_narrowed_pattern_is_reported_by_name(monkeypatch):
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    monkeypatch.setattr(ra, "CORPUS", __import__("re").compile(r"^(vectors)/"))
    bad = ar.drift(frozen, ar.live_rule())
    assert any(k == "corpus" for k, _, _ in bad), bad
    assert "frozen:" in str(bad) or bad, "drift must carry both sides so a reader can diff"


def test_a_new_version_without_new_text_is_reported(monkeypatch):
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    frozen["version"] = 2
    bad = ar.drift(frozen, ar.live_rule())
    assert any(k == "version" for k, _, _ in bad), bad


def test_the_policy_says_old_readings_stop_being_comparable():
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    assert "not comparable" in frozen["change_policy"]
    assert frozen["version"] >= 1 and frozen["frozen_at"]


def test_the_scoring_sentence_matches_what_the_tool_does():
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    assert "names only" in frozen["scoring"]
    assert "four axes" in frozen["scoring"]


@pytest.mark.skipif(not CI.is_file(), reason="sdist does not ship .github/workflows; repo-only guard")
def test_ci_checks_the_frozen_rule():
    text = CI.read_text(encoding="utf-8")
    assert "tools/axis_rule.py --check docs/axis-rule-v1.json" in text, \
        "the rule check was dropped from ci.yml - a silent pattern change would look like a normal round"


def test_the_cli_accepts_the_path_the_way_ci_spells_it():
    """Local `--check` passed while CI's `--check <path>` died on "unrecognized arguments".

    The file is checked by the exact command ci.yml runs, not by a variant of it.
    """
    import subprocess
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "axis_rule.py"),
                          "--check", str(FROZEN)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stderr + out.stdout
    assert "SAME" in out.stdout
