"""No new pin may join the ten that cannot be rebuilt.

The ten legacy pins (docs/PIN-DEBT.md) record a digest and a byte count and nothing else, so
no stranger can say what tree they describe. They are grandfathered by name. Anything pinned
from now on must carry `anchors/pins/<version>.BUILT-FROM` naming the commit - the shape that
`build_conformance_bundle.py --from-commit` writes, and the shape the 0.5.10 candidate uses.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join(ROOT, "anchors", "pins")
CAND = os.path.join(ROOT, "anchors", "candidates")
# `uibc-core-*` pins are a different family: they name the PyPI URL that serves the bytes,
# so a stranger can at least compare them by downloading. The conformance pins name nothing.
LEGACY = {"0.4.1", "0.5.0", "0.5.3", "0.5.4", "0.5.5", "0.5.6", "0.5.7", "0.5.8", "0.5.9", "0.7.0"}


CONF = "uibc-conformance-"


def pinned():
    if not os.path.isdir(PINS):
        return []
    return [n for n in os.listdir(PINS) if n.endswith(".sha256") and n.startswith(CONF)]


def versions():
    return [n[len(CONF):-len(".sha256")] for n in pinned()]


def test_the_grandfathered_set_is_exactly_the_one_the_debt_page_names():
    assert set(versions()) == LEGACY, "a pin appeared or vanished without the debt page moving"


def test_a_new_pin_must_name_the_commit_it_was_built_from():
    for v in versions():
        if v in LEGACY:
            continue
        side = os.path.join(PINS, "uibc-conformance-%s.BUILT-FROM" % v)
        assert os.path.isfile(side), "%s is pinned with no BUILT-FROM: a digest of nothing" % v
        assert re.search(r"[0-9a-f]{40}", open(side, encoding="utf-8").read()), side


def test_a_candidate_is_the_way_to_record_a_build_without_pinning_it():
    """If a build record exists but is not a release, it must live in anchors/candidates."""
    if not os.path.isdir(CAND):
        return
    for name in os.listdir(CAND):
        if name.endswith(".candidate.json"):
            doc = json.load(open(os.path.join(CAND, name), encoding="utf-8"))
            assert doc["version"] not in versions(), "%s is both a candidate and a pin" % name
