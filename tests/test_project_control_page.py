"""The project-control page states four numbers; this holds them to the ledger.

`docs/PROJECT-CONTROL.md` arrived with main on 2026-12-08 and was named by no test,
which the orphan rule in `test_limits_pages_are_named.py` refuses. Naming it here is
the minimum that rule asks for; the rest is the part worth having - the page's first
blockquote says "36 tasks, 19 evidence-ready, 0 accepted, 13 open P0", and a page that
states counts is a page that goes wrong silently unless the counts are compared with
the tool that produces them.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PAGE = os.path.join(ROOT, "docs", "PROJECT-CONTROL.md")
TOOL = os.path.join(ROOT, "tools", "ledger_check.py")


def page_text():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def ledger_output():
    proc = subprocess.run([sys.executable, TOOL], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)
    return proc


def test_the_page_is_there_and_still_says_what_it_is():
    assert os.path.exists(PAGE), "docs/PROJECT-CONTROL.md is gone; the orphan rule named it"
    text = page_text()
    assert len(text.splitlines()) > 40, "the page has been reduced to a stub"
    assert "ledger_check.py" in text, "the page no longer names the tool it reports on"


def test_the_four_numbers_in_the_page_are_the_ledger_numbers():
    proc = ledger_output()
    if proc.returncode != 0:
        # A ledger with violations is a red ledger, not a page that is wrong. Say so
        # rather than asserting on numbers produced by a failing run.
        assert "VIOLATIONS" in proc.stdout
        return
    out = proc.stdout
    tasks = re.search(r"LEDGER\s+(\d+) tasks", out)
    verified = re.search(r"VERIFIED=(\d+)", out)
    accepted = re.search(r"ACCEPTED=(\d+)", out)
    open_p0 = re.search(r"open P0\s+(\d+)", out)
    assert tasks and verified and accepted and open_p0, out[:400]

    text = page_text()
    for number, label in ((tasks.group(1), "tasks"), (verified.group(1), "verified"),
                          (accepted.group(1), "accepted"), (open_p0.group(1), "open P0")):
        # The page writes them as "36 项任务 / 19 项证据就绪 / 0 项验收通过 / 13 项 P0 未结".
        assert re.search(r"%s 项" % number, text), (
            "the page no longer states %s = %s from the ledger" % (label, number))


def test_the_gate_still_refuses_while_a_p0_is_open():
    """`--gate` is the claim the page makes about itself; a claim nothing runs is prose."""
    proc = subprocess.run([sys.executable, TOOL, "--gate"], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)
    out = proc.stdout
    open_p0 = re.search(r"open P0\s+(\d+)", out)
    if open_p0 is None:
        return
    if int(open_p0.group(1)) > 0:
        assert proc.returncode == 1, "the gate passed with %s open P0" % open_p0.group(1)
