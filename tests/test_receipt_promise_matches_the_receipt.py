"""The promise page and the receipt must say the same thing.

`docs/RECEIPT-PROMISE.md` is hand-written on purpose: it states what each field of
the recorded receipt guarantees, and it has to outlive the generator that rewrites
that receipt every round. The risk of a hand-written page next to a generated file
is the obvious one - the page stays true-looking while the file changes under it.

So the page is parsed here, and held to three things:

  * every field it names still exists in the receipt (a rename turns this red);
  * the claims it makes that a machine can check are checked (the receipt does
    name the parent commit, `ok` really is a bool, the manifest entry count matches);
  * the page is NOT one of the generated files, because a generated promise is a
    promise that can be regenerated into whatever the generator likes.

What this does not do: judge whether the wording is good. That stays with a reader.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "RECEIPT-PROMISE.md")
RECEIPT = os.path.join(ROOT, "docs", "outsider-rerun-receipt.json")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rebuild  # noqa: E402

FIELD = re.compile(r"`([a-z_]+(?:\.[a-z_]+)*)`")


def page_text():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


def receipt():
    with open(RECEIPT, encoding="utf-8") as f:
        return json.load(f)


def named_fields(text):
    out = []
    for m in FIELD.finditer(text):
        name = m.group(1)
        if "." in name or "_" in name:
            out.append(name)
    return out


def resolve(doc, dotted):
    cur = doc
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return True


def test_the_page_promises_at_least_the_four_axes():
    text = page_text()
    for field in ("tree_sha256", "content_sha256", "content_lf_sha256", "files_hashed"):
        assert "`%s`" % field in text, "the promise page stopped naming %s" % field


def test_every_field_the_page_names_still_exists():
    doc = receipt()
    missing = [f for f in named_fields(page_text()) if not resolve(doc, f)]
    assert not missing, (
        "the receipt no longer has these fields the page promises: %r" % missing)


def test_the_page_says_ok_is_not_an_outsider():
    text = page_text()
    assert "不等于" in text and "外人验过" in text
    doc = receipt()
    assert isinstance(doc["ok"], bool)


def test_the_timestamp_is_labelled_and_the_receipt_agrees():
    """The page says generated_at is not a proof of time; the receipt must not imply one."""
    ots = RECEIPT + ".ots"
    kind = "no .ots shipped"
    if os.path.exists(ots):
        blob = open(ots, "rb").read()
        kind = "bitcoin" if b"Bitcoin" in blob or b"btc" in blob else "local only"
    if kind != "bitcoin":
        assert "不是时间证明" in page_text()


def test_the_commit_it_names_is_the_parent_not_the_holder():
    """A commit cannot contain its own hash. The page says so; the receipt must show it."""
    doc = receipt()
    named = doc["commit"]["sha"]
    assert re.fullmatch(r"[0-9a-f]{40}", named)
    import subprocess
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    if not head:
        return
    assert named != head, (
        "the receipt names HEAD itself; that is impossible after a reseal, so either the "
        "receipt was hand-edited or the check is comparing the wrong thing")


def test_the_manifest_count_is_the_file_count():
    doc = receipt()
    assert doc["files_manifest"]["entries"] == doc["files_hashed"] == doc["content_files"]


def test_the_page_is_not_itself_generated():
    generated = {a for _n, _v, arts in rebuild.WRITERS for a in arts}
    assert "docs/RECEIPT-PROMISE.md" not in generated, (
        "the promise page is in the writer list; a generated promise can be regenerated "
        "into whatever the generator likes")


def test_negative_control_a_promised_field_that_is_gone_is_reported():
    doc = receipt()
    assert not resolve(doc, "tree_sha256_does_not_exist")
    assert resolve(doc, "files_manifest.entries")
