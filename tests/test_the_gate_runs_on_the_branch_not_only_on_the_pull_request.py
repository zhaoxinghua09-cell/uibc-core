"""The gate has to run on the branch, not only on the pull request.

Measured 2026-12-07: two heads in a row (`825c4101`, `d0b41cad`) had **zero** `CI`
runs. `CI` was triggered by `push: [main]` and `pull_request:` only, and a pull
request that conflicts with main gets no `pull_request` run at all - so every push
to the branch produced three unrelated green workflows and no measurement of the
thing the branch is about. The first push after this guard existed created run
47845782963, the branch head was finally measured - and this very file was red in it
(`No module named 'yaml'`), because it imported PyYAML and the minimal CI leg does not
install it. So the trigger block is parsed here by hand, with no dependency: a guard
that needs a package is a guard that quietly stops running where packages are fewest,
which is exactly where it is wanted.
"""
import ast
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")

pytestmark = pytest.mark.skipif(
    not os.path.isfile(CI),
    reason=".github/workflows is not shipped in the sdist; this guard runs in a checkout")

STDLIB = {"os", "sys", "re", "json", "ast", "subprocess", "pathlib", "textwrap"}


def text_():
    with open(CI, encoding="utf-8") as f:
        return f.read()


def on_block(body):
    """The lines under `on:`, comments stripped, up to the next top-level key."""
    lines = body.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.rstrip() == "on:":
            start = i + 1
            break
    assert start is not None, "no top-level `on:` key in ci.yml"
    block = []
    for line in lines[start:]:
        if line and not line.startswith((" ", "\t")):
            break
        block.append(line.split("#")[0].rstrip())
    return [b for b in block if b.strip()]


def push_branches():
    """The inline `branches: [...]` under `push:`. Returns None if push has no filter."""
    block = on_block(text_())
    in_push = False
    for line in block:
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 2 and stripped == "push:":
            in_push = True
            continue
        if in_push and indent <= 2 and stripped:
            in_push = False
        if in_push and stripped.startswith("branches: ["):
            inner = stripped.split("[", 1)[1].rsplit("]", 1)[0]
            return [b.strip().strip("\"'") for b in inner.split(",") if b.strip()]
    return None


def test_the_trigger_block_is_what_this_parser_thinks_it_is():
    """A hand parser needs a witness: the file must use the inline form it understands."""
    block = on_block(text_())
    assert any(b.strip().startswith("push:") for b in block), "no push trigger at all"
    assert any("branches: [" in b for b in block), (
        "the branches filter moved to the multi-line YAML form; this parser would read it "
        "as None and the assertions below would pass for the wrong reason")


def test_main_still_runs():
    branches = push_branches() or []
    assert "main" in branches, "main lost its push trigger"


def test_a_non_main_push_pattern_is_enabled():
    branches = push_branches() or []
    others = [b for b in branches if b != "main"]
    assert others, (
        "no push trigger for any branch but main; a conflicting pull request then gets "
        "no run at all and the branch is never measured")


def test_the_pull_request_trigger_is_not_replaced():
    assert any(b.strip().startswith("pull_request") for b in on_block(text_())), (
        "the pull request trigger was dropped instead of supplemented")


def test_the_reason_is_written_down_next_to_the_trigger():
    """A trigger added without its reason gets deleted by the next person tidying up."""
    head = "".join(text_().splitlines(True)[:20])
    assert "pull_request" in head and ("conflict" in head.lower() or "merg" in head.lower()), (
        "the trigger block no longer says why the extra push pattern exists")


def test_this_guard_needs_no_third_party_package():
    """It was red in run 47845782963 for exactly this: PyYAML is absent on the thin legs."""
    with open(os.path.abspath(__file__), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    third_party = {m for m in imported if m not in STDLIB} - {"pytest"}
    assert not third_party, (
        "this guard imports %r; the thin CI leg has no third-party packages" % sorted(third_party))
