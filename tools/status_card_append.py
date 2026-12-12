"""Append the same bytes to two status cards, then prove the two are one file.

The discipline that matters is not "write a status card". It is "the two copies
are byte-identical, today, after you wrote". Until round 100 that was checked by
hand: read one hash, read the other, compare. Round 99's own delivery did exactly
that - and a hand comparison is the one check that silently passes when the
person doing it is tired.

Usage:

    python tools/status_card_append.py --left D:\\Workbuddy\\lgd-os\\archive\\STATUS-CARD.md \
        --right C:\\Users\\SZYL\\.workbuddy\\STATUS-CARD.md --text /tmp/entry.md

    python tools/status_card_append.py --left L --right R --check

The tool appends to *both* or to *neither*: it reads both, confirms they are
identical before touching them (a pair that has already drifted must be fixed
by a person, not papered over by an append), then writes the same bytes to each
and prints the sha256 of the result. `--check` only compares.

It refuses to append an empty or whitespace-only entry: a card that gains a
blank line looks written and is not.
"""

import argparse
import hashlib
import os
import sys


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def pair_state(left, right):
    """Return (left_exists, right_exists, identical)."""
    lx = os.path.exists(left)
    rx = os.path.exists(right)
    if not (lx and rx):
        return lx, rx, False
    return True, True, sha256_of(left) == sha256_of(right)


def append_both(left, right, text):
    """Append `text` to both files by writing the same full bytes to each.

    Not "append to A then append to B": the second write is the one that can
    disagree with the first, and comparing afterwards would only tell you it
    already happened. One string, two writes, same sha256.
    """
    if not text.strip():
        raise ValueError("refusing to append an empty entry")
    with open(left, "rb") as fh:
        base = fh.read()
    sep = b"" if base.endswith(b"\n") or not base else b"\n"
    payload = base + sep + b"\n" + text.encode("utf-8")
    if not payload.endswith(b"\n"):
        payload += b"\n"
    for path in (left, right):
        with open(path, "wb") as fh:
            fh.write(payload)
    return sha256_of(left)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--left", required=True)
    ap.add_argument("--right", required=True)
    ap.add_argument("--text", help="file holding the entry, as bytes")
    ap.add_argument("--check", action="store_true",
                    help="only compare the two copies")
    args = ap.parse_args(argv)

    lx, rx, same = pair_state(args.left, args.right)
    if not (lx and rx):
        missing = args.left if not lx else args.right
        print("CARD PAIR: %s does not exist" % missing)
        return 1
    if args.check:
        if not same:
            print("CARD PAIR: the two copies differ - %s vs %s"
                  % (sha256_of(args.left), sha256_of(args.right)))
            return 1
        print("CARD PAIR OK: %s" % sha256_of(args.left))
        return 0
    if not args.text:
        print("nothing to append: pass --text FILE, or --check to compare")
        return 2
    if not same:
        print("CARD PAIR: the two copies differ before the append (%s vs %s); "
              "an append would hide the drift - fix the pair by hand first"
              % (sha256_of(args.left), sha256_of(args.right)))
        return 1
    with open(args.text, "rb") as fh:
        entry = fh.read().decode("utf-8")
    try:
        digest = append_both(args.left, args.right, entry)
    except ValueError as exc:
        print("CARD PAIR: %s" % exc)
        return 2
    if sha256_of(args.left) != sha256_of(args.right):
        print("CARD PAIR: appended, but the two copies are no longer identical")
        return 1
    print("CARD PAIR OK: appended %d bytes to both, sha256 %s"
          % (len(entry.encode("utf-8")), digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
