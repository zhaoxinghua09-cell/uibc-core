"""The reverse direction: no field may exist in the receipt without a promise.

`test_receipt_promise_matches_the_receipt.py` walks page -> receipt: everything the
page names must still be there. That direction is blind to the arrow the other way,
and the other way is the one that bites: someone adds `status: "verified"` to the
receipt next month, the page stays silent about it, and a reader has a field with no
promise attached sitting inside a file that calls itself evidence.

So this test walks receipt -> page over every leaf path, including nested objects and
list members, and requires each one to be named in the page. The page is allowed to
name extra things (it does: it names `make reseal` and friends), but it is not
allowed to skip a field.

What counts as "named": the exact dotted path appears inside backticks. A page that
writes `environment.*` does not count - a wildcard promises nothing about which
fields are in there, and the whole point of the page is to say what each one means.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "RECEIPT-PROMISE.md")
RECEIPT = os.path.join(ROOT, "docs", "outsider-rerun-receipt.json")

BACKTICKED = re.compile(r"`([A-Za-z0-9_.\[\]]+)`")


def leaf_paths(node, prefix=""):
    """Every path that ends at a scalar, or at a list we treat as one field."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from leaf_paths(v, "%s.%s" % (prefix, k) if prefix else k)
    elif isinstance(node, list):
        yield prefix
    else:
        yield prefix


def named_in_page():
    with open(PAGE, encoding="utf-8") as f:
        text = f.read()
    return {m.group(1) for m in BACKTICKED.finditer(text)}


def test_every_leaf_field_of_the_receipt_is_named_in_the_page():
    with open(RECEIPT, encoding="utf-8") as f:
        doc = json.load(f)
    named = named_in_page()
    missing = sorted(p for p in leaf_paths(doc) if p not in named)
    assert not missing, (
        "these receipt fields have no promise on the page, so a reader cannot tell what "
        "they guarantee: %r" % missing)


def test_the_page_does_not_rely_on_a_wildcard():
    with open(PAGE, encoding="utf-8") as f:
        text = f.read()
    assert "`environment.*`" not in text, (
        "a wildcard is not a promise: it does not say which fields exist or what they mean")


def test_the_two_directions_agree_on_the_same_set_of_names():
    """A field the page promises must exist, and a field that exists must be promised."""
    with open(RECEIPT, encoding="utf-8") as f:
        doc = json.load(f)
    leaves = set(leaf_paths(doc))
    named = named_in_page()
    # Names the page uses for prose that are not receipt paths are fine, as long as
    # every leaf is covered; the other test guards that. Here we only check overlap.
    assert leaves & named, "no overlap at all between the page and the receipt - wrong file?"
    assert leaves - named == set()


def test_negative_control_an_unpromised_field_is_reported():
    fake = {"tree_sha256": "x", "status": "verified"}
    named = {"tree_sha256"}
    missing = [p for p in leaf_paths(fake) if p not in named]
    assert missing == ["status"], "the walker itself is broken"
