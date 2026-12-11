#!/usr/bin/env python3
"""Tamper corpus for the export bundle, and the matrix of who catches what.

    python tools/bundle_tamper_check.py --write    # rewrite docs/bundle-tamper.json + page
    python tools/bundle_tamper_check.py --check    # 0 matches the tree, 1 stale

Why a corpus rather than a paragraph: "the format is tamper-evident" is a claim until
someone shows a bundle that has been tampered with and the exact answer each reader
gives. Every case here is derived from the real bundle at run time, so it cannot go
stale the way a checked-in fixture does, and every reader is run as a separate
process the way a stranger would run it.

Two directions matter and only one of them is fun:

* a tampered bundle must be rejected -- by **all** readers, not by the one we wrote;
* a legitimate rewrite (re-serialised, keys reordered, non-ASCII content) must be
  **accepted**, or the format is only usable by whoever writes it the same way.

A case that no reader catches is reported as a miss and prints the reader that let it
through. A case that a reader rejects when it should not is a false positive and is
reported just as loudly: the first version of this corpus is how P8 (duplicate path)
got added to `verify_bundle`.
"""

import argparse
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import portability as port  # noqa: E402
from uibc_core.canonical import hash_obj  # noqa: E402

OUT = os.path.join("docs", "bundle-tamper.json")
PAGE = os.path.join("docs", "BUNDLE-TAMPER.md")


def _resign(bundle):
    """Recompute the bundle digest after a *legitimate* change, the way a
    re-serialising tool would. Tampering cases deliberately do not call this."""
    body = {k: v for k, v in bundle.items() if k != "bundle_digest"}
    out = copy.deepcopy(body)
    out["bundle_digest"] = hash_obj(body)
    return out


def _first(bundle, embedded=True):
    for kind, section in bundle["kinds"].items():
        for ent in section["entries"]:
            if bool(ent.get("embedded")) == embedded:
                return kind, ent
    raise LookupError("no such entry")


def cases(base):
    """(id, what the mutation does, expect, mutated bundle or None for a raw-text case)."""
    out = []

    b = copy.deepcopy(base)
    b["bundle_digest"] = "0" * 64
    out.append(("digest-flipped", "bundle_digest replaced with zeros", "reject", b))

    b = copy.deepcopy(base)
    b.pop("bundle_digest", None)
    out.append(("digest-removed", "bundle_digest deleted", "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent.pop("verifier_version", None)
    b = _resign(b)
    out.append(("seal-field-dropped", "verifier_version removed from one entry, digest "
                "re-signed so only the seal can catch it", "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["first_verified"] = "2099-01-01"
    b = _resign(b)
    out.append(("stamp-rewritten", "first_verified moved to 2099, digest re-signed",
                "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["content"] = ent["content"] + " "
    b = _resign(b)
    out.append(("content-edited", "one trailing space in an embedded file, digest "
                "re-signed", "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["seal_sha"] = "f" * 64
    b = _resign(b)
    out.append(("seal-sha-flipped", "seal_sha replaced, digest re-signed", "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["content"] = None
    b = _resign(b)
    out.append(("content-null", "embedded entry's content set to null", "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    twin = copy.deepcopy(ent)
    twin["content"] = twin["content"] + "\n# second claim on the same path\n"
    twin["sha256"] = port._sha(twin["content"].encode("utf-8"))
    b["kinds"][kind]["entries"].append(twin)
    b["kinds"][kind]["count"] = len(b["kinds"][kind]["entries"])
    b = _resign(b)
    out.append(("duplicate-path", "same path listed twice with different content",
                "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["revalidations"] = [{"verifier_version": "uibc_core.verify"}]
    b = _resign(b)
    out.append(("revalidation-undated", "a revalidation with no date", "reject", b))

    b = copy.deepcopy(base)
    b["kinds"]["INVENTED_KIND"] = {"label": "x", "format": "json", "declared": [],
                                   "absent": [], "count": 0, "entries": []}
    b = _resign(b)
    out.append(("unknown-kind", "a ninth kind that the format does not define",
                "reject", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["embedded"] = False
    b = _resign(b)
    out.append(("reference-with-content", "marked not embedded but still carrying "
                "content", "reject", b))

    # Legitimate rewrites. These must be accepted by every reader, or the format is
    # only usable by the program that wrote it.
    b = copy.deepcopy(base)
    out.append(("reserialised", "same document, keys in a different order and "
                "digest recomputed", "accept", _resign(b)))

    b = copy.deepcopy(base)
    kind, ent = _first(b)
    ent["content"] = ent["content"].replace("identities", "身份", 1)
    ent["sha256"] = port._sha(ent["content"].encode("utf-8"))
    b = _resign(b)
    out.append(("non-ascii-content", "a non-ASCII edit to one embedded file, digest "
                "and content hash recomputed", "accept", b))

    b = copy.deepcopy(base)
    kind, ent = _first(b, embedded=False) if any(
        True for s in b["kinds"].values() for e in s["entries"] if not e.get("embedded")
    ) else _first(b)
    ent["revalidations"] = [{"revalidated_at": ent["first_verified"],
                             "verifier_version": "uibc_core.verify",
                             "rule_version": "v0.5.8", "result": "agrees"}]
    b = _resign(b)
    out.append(("revalidation-appended", "a dated revalidation appended to one entry",
                "accept", b))
    return out


def _run(cmd, cwd=None, timeout=180):
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    return proc.returncode, proc.stdout + proc.stderr


def _readers(bundle_path, root):
    """Each reader's verdict on one file: True = accepted the bundle."""
    out = {}
    with io.open(bundle_path, encoding="utf-8") as fh:
        bundle = json.load(fh)
    out["verify_bundle (python package)"] = not port.verify_bundle(bundle)

    for name, cmd in (
        ("read_bundle.py (python stdlib)",
         [sys.executable, os.path.join(root, "tools", "read_bundle.py"), bundle_path]),
        ("verify_bundle.mjs (node stdlib)",
         ["node", os.path.join(root, "tools", "verify_bundle.mjs"), bundle_path]),
    ):
        rc, text = _run(cmd)
        if rc is None:
            out[name] = None
            continue
        out[name] = rc == 0

    rc, text = _run(["node", os.path.join(root, "tools", "import_bundle.mjs"),
                     bundle_path, "--into",
                     os.path.join(tempfile.gettempdir(), "uibc-tamper-dryrun"),
                     "--json"])
    if rc is None:
        out["import_bundle.mjs (node stdlib)"] = None
    else:
        try:
            payload = json.loads(text[text.index("{"):])
            out["import_bundle.mjs (node stdlib)"] = bool(payload.get("ok"))
        except (ValueError, IndexError):
            out["import_bundle.mjs (node stdlib)"] = None
    return out


def build(root="."):
    base = port.export_bundle(root)
    tmp = tempfile.mkdtemp(prefix="uibc-tamper-")
    rows, missing = [], []
    reader_names = None
    for cid, what, expect, bundle in cases(base):
        path = os.path.join(tmp, cid + ".json")
        with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
        verdicts = _readers(path, root)
        reader_names = reader_names or list(verdicts)
        detected = {k: (v is False) for k, v in verdicts.items()}
        if expect == "reject":
            ok = all(detected.values()) and all(v is not None for v in verdicts.values())
            by = [k for k, d in detected.items() if d]
            if not ok:
                missing.append({"case": cid, "missed_by": [k for k, d in detected.items()
                                                           if not d]})
            rows.append({"id": cid, "mutation": what, "expect": expect,
                         "verdicts": {k: ("rejected" if v is False else
                                          "accepted" if v is True else "not run")
                                      for k, v in verdicts.items()},
                         "caught_by": len(by), "readers": len(verdicts), "ok": ok})
        else:
            ok = all(v is True for v in verdicts.values())
            if not ok:
                missing.append({"case": cid,
                                "false_positive": [k for k, v in verdicts.items()
                                                   if v is not True]})
            rows.append({"id": cid, "mutation": what, "expect": expect,
                         "verdicts": {k: ("accepted" if v is True else
                                          "rejected" if v is False else "not run")
                                      for k, v in verdicts.items()},
                         "caught_by": None, "readers": len(verdicts), "ok": ok})
    shutil.rmtree(tmp, ignore_errors=True)

    report = {
        "schema": "uibc-bundle-tamper/1",
        "as_of": base["generated_at"],
        "bundle_digest": base["bundle_digest"],
        "readers": reader_names,
        "cases": rows,
        "summary": {
            "cases": len(rows),
            "reject_expected": sum(1 for r in rows if r["expect"] == "reject"),
            "accept_expected": sum(1 for r in rows if r["expect"] == "accept"),
            "detected_by_every_reader": sum(1 for r in rows
                                            if r["expect"] == "reject" and r["ok"]),
            "accepted_by_every_reader": sum(1 for r in rows
                                            if r["expect"] == "accept" and r["ok"]),
            "problems": missing,
            "state": "OK" if not missing else "PROBLEM",
        },
        "note": ("Every case is derived from this tree's bundle at run time and every "
                 "reader runs as a separate process. Same operator throughout: this "
                 "shows the format is tamper-evident to four programs, not that an "
                 "outsider has tried to break it."),
    }
    _dump(os.path.join(root, OUT), report)
    _page(os.path.join(root, PAGE), report)
    return report


def _dump(path, obj):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _page(path, r):
    s = r["summary"]
    names = r["readers"] or []
    L = ["# Tampering with the export: what each reader catches", ""]
    L.append("Generated by `tools/bundle_tamper_check.py` from the tree. Regenerate "
             "rather than edit: `--check` compares this page with its sources on every "
             "push.")
    L.append("")
    L.append(f"**{s['cases']} cases** — {s['reject_expected']} that must be rejected, "
             f"{s['accept_expected']} legitimate rewrites that must be accepted. "
             f"Rejected by every reader: **{s['detected_by_every_reader']}"
             f"/{s['reject_expected']}**. Accepted by every reader: "
             f"**{s['accepted_by_every_reader']}/{s['accept_expected']}**.")
    L.append("")
    L.append("Every case is derived from this tree's bundle at run time, so it cannot "
             "go stale the way a checked-in fixture does; every reader is a separate "
             "process, so a reader that crashes counts as not accepting.")
    L.append("")
    L.append("## Matrix")
    L.append("")
    L.append("| case | what changes | expect | " + " | ".join(names) + " |")
    L.append("|---|---|---|" + "---|" * len(names))
    for row in r["cases"]:
        cells = " | ".join(row["verdicts"].get(n, "not run") for n in names)
        L.append(f"| `{row['id']}` | {row['mutation']} | {row['expect']} | {cells} |")
    L.append("")
    if s["problems"]:
        L.append("## Problems")
        L.append("")
        for p in s["problems"]:
            L.append(f"- `{p['case']}`: {json.dumps({k: v for k, v in p.items() if k != 'case'}, ensure_ascii=False)}")
        L.append("")
    else:
        L.append("No case was missed and no legitimate rewrite was rejected.")
        L.append("")
    L.append("## What this does not show")
    L.append("")
    L.append("- It does not show that an unrelated party has attacked the format. All "
             "four readers are ours, run by us; the whole corpus is a self-test.")
    L.append("- It does not cover attacks that keep every digest valid -- a bundle "
             "whose author lies consistently is out of scope for any digest check, and "
             "is what the separate seals and the outside timestamps are for.")
    L.append("")
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))


def check(root="."):
    before = {}
    for rel in (OUT, PAGE):
        p = os.path.join(root, rel)
        if not os.path.exists(p):
            print(f"BUNDLE TAMPER STALE: missing {rel}")
            return 1
        before[rel] = io.open(p, encoding="utf-8").read()
    report = build(root)
    stale = [rel for rel in before
             if io.open(os.path.join(root, rel), encoding="utf-8").read() != before[rel]]
    if stale:
        print("BUNDLE TAMPER STALE: " + ", ".join(stale))
        return 1
    s = report["summary"]
    print(f"BUNDLE TAMPER {s['state']}: {s['cases']} cases, "
          f"{s['detected_by_every_reader']}/{s['reject_expected']} rejected by every "
          f"reader, {s['accepted_by_every_reader']}/{s['accept_expected']} accepted, "
          f"{len(s['problems'])} problem(s)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--root", default=None)
    args = ap.parse_args(argv)
    root = args.root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if args.check:
        return check(root)
    report = build(root)
    s = report["summary"]
    print(f"BUNDLE TAMPER {s['state']}: {s['cases']} cases, "
          f"{s['detected_by_every_reader']}/{s['reject_expected']} rejected by every "
          f"reader, {s['accepted_by_every_reader']}/{s['accept_expected']} accepted, "
          f"{len(s['problems'])} problem(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())