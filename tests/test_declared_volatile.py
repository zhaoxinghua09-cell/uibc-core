"""One table, three readers, and a page that cannot disagree with either.

Round 61: the same exception (the receipt names the commit that carries it) was written
out three times. These tests exist so that a fourth copy cannot appear quietly, and so
that the page the table renders is checked rather than merely produced.
"""

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import chase_report  # noqa: E402
import declared_volatile  # noqa: E402
import reseal_loop  # noqa: E402


def test_the_table_and_the_page_agree():
    fresh = declared_volatile.render()
    with open(declared_volatile.DOC, encoding="utf-8") as fh:
        current = fh.read().replace("\r\n", "\n")
    assert current == fresh, "docs/DECLARED-VOLATILE.md is stale; run `python tools/declared_volatile.py --write`"


def test_the_table_and_the_page_agree_when_run_as_a_command():
    proc = subprocess.run([sys.executable, "tools/declared_volatile.py", "--check"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_json_block_in_the_page_is_the_table():
    text = declared_volatile.render()
    block = re.search(r"```json\n(.*?)\n```", text, re.S)
    assert block, "the page carries no json block for a machine to read"
    parsed = json.loads(block.group(1))
    assert parsed == {p: {"fields": declared_volatile.fields(p)}
                      for p in declared_volatile.paths()}


def test_chase_reads_the_table_rather_than_its_own_copy():
    expected = {p: declared_volatile.fields(p) for p in declared_volatile.paths()
                if declared_volatile.fields(p)}
    assert chase_report.VOLATILE == expected


def test_the_reseal_loop_reads_the_table_rather_than_its_own_copy():
    assert reseal_loop.VOLATILE_PATHS == declared_volatile.paths()
    # And the loop's convergence test is this table, not a second idea of it.
    assert reseal_loop.only_declared_volatile(list(declared_volatile.paths()))
    assert not reseal_loop.only_declared_volatile(["docs/DECLARED-VOLATILE.md"])


def test_no_other_tool_keeps_a_second_copy():
    """A literal table anywhere else in tools/ is how the three copies happened."""
    offenders = []
    for name in sorted(os.listdir(os.path.join(ROOT, "tools"))):
        if not name.endswith(".py") or name == "declared_volatile.py":
            continue
        path = os.path.join(ROOT, "tools", name)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if re.search(r'^VOLATILE_PATHS\s*=\s*\(', text, re.M):
            offenders.append("%s assigns VOLATILE_PATHS to a tuple literal" % name)
        if re.search(r'^VOLATILE\s*=\s*\{\s*"', text, re.M):
            offenders.append("%s assigns VOLATILE to a dict literal" % name)
    assert offenders == [], offenders


def test_is_declared_says_no_by_default():
    assert declared_volatile.is_declared("docs/EVIDENCE-INDEX.md") is False
    assert declared_volatile.is_declared("docs/outsider-rerun-receipt.json") is True


def test_every_entry_says_how_it_settles_and_who_reads_it():
    for path in declared_volatile.paths():
        entry = declared_volatile.DECLARED[path]
        for key in ("reason", "consumer", "settles_by"):
            assert entry.get(key), "%s has no %s" % (path, key)
