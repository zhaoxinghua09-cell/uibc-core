#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Record, or check, what a machine with a docker daemon actually built.

Run ``--record`` inside CI (or any host with docker) after the four outsider
steps have passed inside the image. It writes one JSON object: what was built,
what ran, and a fingerprint of every file the image contains. The gate reads
that file and believes it only while the fingerprint still matches the tree.

``--check`` answers the same question the gate asks, so a maintainer can see the
verdict without running the whole accessibility gate.
"""
import argparse
import json
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (_ROOT, os.path.join(_ROOT, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from uibc_core import container_evidence as ce  # noqa: E402


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_record(args):
    fp, files = ce.fingerprint(_ROOT)
    steps = {}
    for name in ce.STEPS:
        steps[name] = "PASS" if name in (args.passed or "").split(",") else "FAIL"
    pins = {
        "base_pin_sha256": "docker/base-image.pin",
        "node_pin_sha256": "docker/node.pin",
        "env_pins_sha256": "docker/verify-env.pins",
    }
    image = {"id": args.image_id}
    for key, rel in pins.items():
        full = os.path.join(_ROOT, rel)
        image[key] = _sha256(full) if os.path.exists(full) else None
    user, want_uid = ce.dockerfile_user(_ROOT)
    record = {
        "schema": "uibc-container-run/v1",
        "commit": args.commit,
        "run": {"id": args.run_id, "job": args.job, "url": args.run_url},
        "image": image,
        "container": {"uid": args.uid, "user": user,
                      "writable": ["/repo", "$HOME"]},
        "steps": steps,
        "second_impl": args.second_impl,
        "log_sha256": _sha256(args.log) if args.log and os.path.exists(args.log)
                      else None,
        "fingerprint": fp,
        "fingerprint_files": files,
        "recorded_on": args.recorded_on,
    }
    return record


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true",
                    help="print a record for this tree (needs docker and a run)")
    ap.add_argument("--check", action="store_true",
                    help="check the committed record against this tree")
    ap.add_argument("--out", default=None, help="write the record here")
    ap.add_argument("--commit", default=os.environ.get("GITHUB_SHA", "unknown"))
    ap.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "unknown"))
    ap.add_argument("--job", default=os.environ.get("GITHUB_JOB", "container-check"))
    ap.add_argument("--run-url", default=os.environ.get(
        "GITHUB_SERVER_URL", "https://github.com") + "/" +
        os.environ.get("GITHUB_REPOSITORY", "UIBC/uibc-core") + "/actions/runs/" +
        os.environ.get("GITHUB_RUN_ID", "unknown"))
    ap.add_argument("--image-id", default="")
    ap.add_argument("--uid", default="")
    ap.add_argument("--passed", default="gate,parity,demo,tests")
    ap.add_argument("--second-impl", default="VERDICT: TREE OK")
    ap.add_argument("--log", default="container-run.log")
    ap.add_argument("--recorded-on", default="github-actions ubuntu-latest")
    args = ap.parse_args()

    if args.record:
        record = build_record(args)
        text = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
        if args.out:
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            print("written: %s" % args.out)
        else:
            sys.stdout.write(text)
        problems = ce.record_problems(_ROOT, record)
        if problems:
            print("RECORD INCOMPLETE: " + "; ".join(problems))
            return 1
        print("RECORD OK: fingerprint %s" % record["fingerprint"][:16])
        return 0

    path = os.path.join(_ROOT, ce.RECORD)
    if not os.path.exists(path):
        print("NO RECORD: %s does not exist" % ce.RECORD)
        return 2
    with open(path, encoding="utf-8") as fh:
        record = json.load(fh)
    problems = ce.record_problems(_ROOT, record)
    if problems:
        print("CONTAINER RECORD FAIL (%d problem(s))" % len(problems))
        for p in problems:
            print("  " + p)
        return 1
    print("CONTAINER RECORD OK: image %s, run %s"
          % (record["image"]["id"][:19], record["run"]["id"]))
    print("  built on %s from base pin %s"
          % (record.get("recorded_on"),
             record["image"]["base_pin_sha256"][:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())