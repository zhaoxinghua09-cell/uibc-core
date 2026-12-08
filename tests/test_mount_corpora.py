"""The mount tool has to keep the same seven, and has to keep saying what it cannot reach.

`tools/mount_corpora.py` is the command form of what round 43 did by hand. It is only
useful if its mapping stays equal to the ledger's list of environment variables - a new
corpus in either place and the two disagree silently - and if it never turns "not
mounted" into "passed".
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import mount_corpora  # noqa: E402
import skip_ledger  # noqa: E402


def _plan():
    return subprocess.run([sys.executable, "tools/mount_corpora.py", "--plan", "--json"],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


def test_the_mapping_is_the_ledgers_list():
    """Six mountable variables, one named gap - together they are the ledger's seven."""
    ledger = []
    for row in skip_ledger.reading()["rows"]:
        if row["scope"] != "module":
            continue
        path = os.path.join(ROOT, row["file"])
        if not os.path.exists(path):
            continue
        if skip_ledger.mechanism(row.get("cond", ""), skip_ledger.env_bound_names(path)) != "environment":
            continue
        ledger.extend(skip_ledger.corpus_variables(path))
    mapped = [c[0] for c in mount_corpora.CORPORA] + [mount_corpora.NOT_MOUNTABLE[0]]
    assert sorted(ledger) == sorted(mapped), (sorted(ledger), sorted(mapped))


def test_the_gap_is_named_with_its_reason_and_its_count():
    var, where, test, count, why = mount_corpora.NOT_MOUNTABLE
    assert count == 5
    assert "anonymous" in why, why
    assert os.path.exists(os.path.join(ROOT, test)), test


def test_plan_touches_nothing_and_says_not_mounted(tmp_path):
    out = _plan()
    assert out.returncode == 0, out.stderr
    doc = json.loads(out.stdout)
    assert len(doc["rows"]) == 6
    assert all(not r["mounted"] for r in doc["rows"])
    rows = mount_corpora.plan(str(tmp_path))
    assert all(not r["mounted"] for r in rows)
    os.makedirs(tmp_path / "corpora" / "vectors-agent-card-receipt")
    rows = mount_corpora.plan(str(tmp_path))
    assert rows[0]["mounted"] and not rows[1]["mounted"]
