#!/usr/bin/env python3
"""Read an export bundle with nothing but the Python standard library.

    python tools/read_bundle.py governance/export-bundle.json
    python tools/read_bundle.py bundle.json --json     # machine-readable verdict

Why this file exists, and why it imports nothing from `uibc_core`:

Order 22 section 7 asks a third party to parse the export. A parser that needs our
package installed is not a test of the export, it is a test of our installer. This
script uses `json`, `hashlib` and `sys` only, so it runs on a machine that has never
seen this repository: copy the bundle and this file, run it, get a verdict.

It also refuses to be generous. A digest mismatch is a failure, a missing seal is a
failure, and an entry carried by reference is reported as "not readable here" rather
than skipped -- because "I could not check it" and "it checked out" are different
answers and section 5 says they must stay different.

Exit codes: 0 all checks passed, 1 a check failed, 2 the file could not be read.
"""

import hashlib
import json
import sys

SEAL_FIELDS = ("path", "first_verified", "verifier_version", "rule_version")

# The eight kinds the format defines. Hard-coded on purpose: a reader that asks the
# writer which kinds exist cannot notice a ninth one appearing. The tamper corpus
# found this missing in v33 -- a bundle with an invented kind verified cleanly in
# both standalone readers and only the package's own verifier rejected it.
EXPORT_KINDS = ("IDENTITY", "AUTHORIZATION", "TEST_VECTOR", "VERIFICATION_REPORT",
                "EVIDENCE", "VERSION_RULE", "INTEROP", "AUDIT_EVENT")


def _jcs(obj):
    if isinstance(obj, dict):
        items = sorted(obj.items(), key=lambda kv: kv[0].encode("utf-16-be"))
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + _jcs(v)
                              for k, v in items) + "}"
    if isinstance(obj, list):
        return "[" + ",".join(_jcs(v) for v in obj) + "]"
    if isinstance(obj, float) and not obj.is_integer():
        raise ValueError("fractional number: use the full verifier for JCS numbers")
    return json.dumps(obj, ensure_ascii=False)


def canon(obj):
    """RFC 8785 (JCS) in the small, written here on purpose instead of imported.

    Keys sort by UTF-16 code units (not Python's code points), which only differs
    outside the BMP; numbers are integers in every shape this reader hashes. If a
    bundle ever carries a fractional number this reader would be the wrong tool, so
    it says so rather than guessing."""
    return _jcs(obj).encode("utf-8")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(path):
    with open(path, "rb") as fh:
        return json.loads(fh.read().decode("utf-8"))


def check(bundle):
    problems, notes = [], []
    if not isinstance(bundle, dict) or "kinds" not in bundle:
        return ["not a bundle: no `kinds`"], notes
    body = {k: v for k, v in bundle.items() if k != "bundle_digest"}
    if "bundle_digest" not in bundle:
        problems.append("no bundle_digest")
    elif sha(canon(body)) != bundle["bundle_digest"]:
        problems.append("bundle_digest does not match the body")

    readable = unreadable = 0
    seen = {}
    for kind, section in (bundle.get("kinds") or {}).items():
        if kind not in EXPORT_KINDS:
            problems.append(f"{kind}: not one of the eight kinds the format defines")
            continue
        for i, ent in enumerate(section.get("entries") or []):
            where = f"{kind}[{i}] {ent.get('path', '?')}"
            if any(f not in ent for f in SEAL_FIELDS):
                problems.append(f"{where}: missing a seal field")
                continue
            if sha(canon({k: ent[k] for k in SEAL_FIELDS})) != ent.get("seal_sha"):
                problems.append(f"{where}: first-verified stamp was rewritten")
            # Two entries on one path: a restore writes one and loses the other, and
            # which one survives depends on iteration order.
            if ent.get("path") in seen:
                problems.append(f"{where}: path also claimed by {seen[ent['path']]}")
            else:
                seen[ent.get("path")] = where
            if ent.get("embedded"):
                text = ent.get("content")
                if not isinstance(text, str):
                    problems.append(f"{where}: embedded but content is not text")
                elif sha(text.encode("utf-8")) != ent.get("sha256"):
                    problems.append(f"{where}: content does not match sha256")
                else:
                    readable += 1
            else:
                # "Not embedded" and "has content" cannot both be true; one of the two
                # is a lie and a restore would act on the wrong one.
                if ent.get("content") is not None:
                    problems.append(f"{where}: marked not embedded but carries content")
                unreadable += 1
            for j, rev in enumerate(ent.get("revalidations") or []):
                if not rev.get("revalidated_at") or not rev.get("verifier_version"):
                    problems.append(f"{where}: revalidation {j} has no date or verifier")
    notes.append(f"{readable} entries read in full, {unreadable} by reference only")
    notes.append(f"bundle dated {bundle.get('generated_at')}, rule "
                 f"{bundle.get('rule_version')}, verifier {bundle.get('verifier_version')}")
    return problems, notes


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    as_json = "--json" in argv
    if not args:
        print("usage: read_bundle.py BUNDLE [--json]")
        return 2
    try:
        bundle = read(args[0])
    except (OSError, ValueError) as exc:
        print(f"could not read {args[0]}: {exc}")
        return 2
    problems, notes = check(bundle)
    if as_json:
        print(json.dumps({"ok": not problems, "problems": problems, "notes": notes},
                         ensure_ascii=False, indent=2))
    else:
        for n in notes:
            print("NOTE", n)
        for p in problems:
            print("FAIL", p)
        print("VERDICT:", "READABLE AND INTACT" if not problems else "BROKEN")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))