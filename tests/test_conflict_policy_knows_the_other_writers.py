"""Every generated file must trace to a command, including the ones rebuild.py misses.

Before 2026-12-08 `tools/conflict_policy.py` read its generated set from `rebuild.py`'s
WRITERS alone. The merge against main conflicted 75 paths and the tool said 68 of them
were "a human must resolve" - 59 were conformance oracle cases that
`tools/oracle_check.py --emit` writes, three were tables written by
`build_parity_table.py` and `conformance_regen_report.py`. A person told to resolve those
by hand is a person editing a fixture by hand, which is the thing the policy exists to
prevent.

So the policy now carries its own claims, and this file holds two things about them:
each claim names a tool that exists and whose source mentions the path (a claim nobody
writes is a lie told to a merge), and the classification actually reaches the paths.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import conflict_policy as cp  # noqa: E402


def test_every_claim_traces_to_a_tool_that_names_it():
    claims = cp.extra_writers(ROOT)
    assert claims, "the extra writers table is empty"
    for row in claims:
        assert row["tool_exists"], row["tool"]
        assert row["tool_names_it"], (
            "%s does not mention %s - either the tool moved or the claim is fiction"
            % (row["tool"], row["claim"]))


def test_the_oracle_corpus_is_recognised_by_prefix():
    assert cp.is_generated("conformance/oracle/cases/accept-binary/manifest.json")
    assert cp.is_generated("conformance/oracle/cases/accept-binary/signatures/seal.json")
    assert cp.is_generated("conformance/oracle/expected.json")
    # A prefix stops at its own edge: this is a directory next door, not the corpus.
    assert not cp.is_generated("conformance/cases/01-the-shipped-package-untouched/manifest.json")


def test_the_eventual_merge_of_20261208_classifies_as_generated():
    """The list the merge actually produced, replayed.

    These 12 paths are the shapes that cost the round: case artefacts, the manifest, the
    parity table, the regen report - plus one code file that must still reach a human,
    because the policy is only useful if it keeps saying no to something.
    """
    conflicted = [
        "conformance/oracle/cases/accept-anchored-policy/manifest.json",
        "conformance/oracle/cases/accept-anchored-policy/signatures/seal.json",
        "conformance/oracle/cases/oracle-clean/manifest.json",
        "conformance/MANIFEST.sha256",
        "docs/PARITY-TABLE.json",
        "docs/conformance-regen-report.json",
        "uibc_core/verify.py",
        "tools/verify-js/verify.mjs",
    ]
    r = cp.reading(cp.generated_paths(ROOT), conflicted)
    assert r["conflicts_a_human_must_resolve"] == ["uibc_core/verify.py",
                                                   "tools/verify-js/verify.mjs"]
    assert len(r["conflicts_that_are_generated"]) == 6


def test_a_source_file_is_never_generated():
    for path in ("uibc_core/canonical.py", "tests/test_conflict_policy.py",
                 "tools/conflict_policy.py", "Makefile"):
        assert not cp.is_generated(path), path
