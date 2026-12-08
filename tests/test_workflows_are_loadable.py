"""GitHub refused to load this workflow, and every local checker said it was fine.

Measured 2026-12-08: the new `pin-recompute` job used `actions/checkout@v4`. YAML parsed,
`actionlint` printed nothing, the file diff was three blocks long — and three pushes in a
row came back `conclusion: startup_failure`, which is not a red build, it is *no build*: the
run exists and never starts, so every job reads absent rather than failed. Probes isolated
it: the same job with the checkout pinned to a full commit SHA loads and runs.

So the rule this file holds is the one the platform enforces and the linters do not: every
`uses:` in every workflow is a full 40-hex commit SHA. A tag is a moving target that the
organisation policy refuses outright; the comment after it may name the human version.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

import pytest

if not list(WORKFLOWS.glob("*.yml")) and not list(WORKFLOWS.glob("*.yaml")):
    pytest.skip("no workflows in this tree: an sdist does not ship .github/",
                allow_module_level=True)

USES = re.compile(r"^\s*-\s*uses:\s+([^\s#]+)(\s*#\s*(.*))?$", re.M)
SHA = re.compile(r"^[0-9a-f]{40}$")


def uses_entries():
    for path in sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml")):
        for m in USES.finditer(path.read_text(encoding="utf-8")):
            yield path.name, m.group(1), (m.group(3) or "").strip()


def test_every_action_is_pinned_to_a_full_sha():
    bad = []
    for name, ref, _ in uses_entries():
        if ref.startswith("./"):
            continue
        action, _, version = ref.partition("@")
        if not SHA.match(version):
            bad.append("%s: %s" % (name, ref))
    assert not bad, (
        "a tag or branch is not a pin, and GitHub refuses to load the workflow:\n  "
        + "\n  ".join(bad)
    )


def test_the_pin_carries_the_human_version_in_a_comment():
    comments = {ref: note for _, ref, note in uses_entries() if note}
    assert comments, "no pinned action records which version it is"
    for ref, note in comments.items():
        assert re.match(r"^v\d", note), "%s's comment does not name a version: %r" % (ref, note)
