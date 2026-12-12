# -*- coding: utf-8 -*-
"""The container claim, made checkable from the tree.

Order 24 shipped a Dockerfile and a workflow that really builds it. The gate
never looked, so it kept printing "the image was never built on a machine with
a docker daemon" while CI built and ran it on every pull request. A gate that
cannot see evidence is not conservative; it is blind in a way that makes the
page wrong.

This module fixes the direction of the claim. A machine that has docker records
what it built and what it ran (``tools/container_evidence.py --record``); the
record lands in ``governance/docker/container-run.json``. The gate then checks
the record's *shape* and its *fingerprint* against the tree, so the record goes
stale the moment anything it describes changes.

What the gate still cannot check offline is named rather than glossed: the run
id, the log hash and the image id come from a machine we are not on, and no
offline reader can tell a pasted receipt from a produced one.
"""
import hashlib
import os
import re

RECORD = os.path.join("governance", "docker", "container-run.json")

# Paths the record is about. Changing any byte under them invalidates it: the
# image embeds uibc_core and the outsider steps, and the pins are what makes
# "the same base" a statement rather than a hope.
COVERED = ("docker", "uibc_core", "tools/outsider_rerun.py")

STEPS = ("gate", "parity", "demo", "tests")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(root):
    """One hash over every file the record is about, path-sorted.

    Bytecode is skipped. A ``.pyc`` is written by whichever interpreter last
    imported the module, so counting it made the fingerprint a property of the
    machine that ran the tests rather than of the tree: the first record ever
    produced matched 160 files on the runner and 158 in a clean checkout, and
    no clean checkout could ever reproduce it.
    """
    rows = []
    for entry in COVERED:
        full = os.path.join(root, entry)
        if os.path.isfile(full):
            rows.append((entry.replace(os.sep, "/"), _sha256_file(full)))
            continue
        for dirpath, dirnames, names in os.walk(full):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            for name in sorted(names):
                if name.endswith((".pyc", ".pyo")):
                    continue
                p = os.path.join(dirpath, name)
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                rows.append((rel, _sha256_file(p)))
    rows.sort()
    h = hashlib.sha256()
    for rel, digest in rows:
        h.update(("%s %s\n" % (rel, digest)).encode("utf-8"))
    return h.hexdigest(), len(rows)


def dockerfile_user(root):
    path = os.path.join(root, "docker", "Dockerfile")
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return None, None
    found = re.findall(r"(?im)^\s*USER\s+(\S+)\s*$", text)
    name = found[-1] if found else None
    # A USER line may carry a name; the number then lives in the useradd that
    # created it. Both are claims about the image and both are checked.
    nums = re.findall(r"(?im)^\s*RUN\b.*?(?:--uid|-u)\s+(\d+)", text)
    return name, (nums[0] if nums else None)


def record_problems(root, record):
    """Everything that can be decided without a daemon, decided."""
    problems = []
    if not isinstance(record, dict):
        return ["the record is not an object"]

    for key in ("schema", "commit", "run", "image", "container", "steps",
                "second_impl", "log_sha256", "fingerprint"):
        if key not in record:
            problems.append("missing field: %s" % key)
    if problems:
        return problems

    if record["schema"] != "uibc-container-run/v1":
        problems.append("unknown schema: %r" % (record["schema"],))

    run = record.get("run") or {}
    for key in ("id", "job", "url"):
        if not run.get(key):
            problems.append("run.%s is empty: a record with no place to look is "
                            "an assertion" % key)

    image = record.get("image") or {}
    if not re.match(r"^sha256:[0-9a-f]{64}$", str(image.get("id", ""))):
        problems.append("image.id is not a sha256 digest: %r" % (image.get("id"),))
    for key in ("base_pin_sha256", "node_pin_sha256", "env_pins_sha256"):
        value = image.get(key)
        if not isinstance(value, str) or len(value) != 64:
            problems.append("image.%s is not a sha256" % key)
            continue
        rel = {"base_pin_sha256": "docker/base-image.pin",
               "node_pin_sha256": "docker/node.pin",
               "env_pins_sha256": "docker/verify-env.pins"}[key]
        full = os.path.join(root, rel)
        if not os.path.exists(full):
            problems.append("%s does not exist" % rel)
        elif _sha256_file(full) != value:
            problems.append("%s changed since the image was built" % rel)

    want_user, want_uid = dockerfile_user(root)
    got = record.get("container") or {}
    got_uid = str(got.get("uid", ""))
    if want_user is None:
        problems.append("the Dockerfile names no USER line")
    else:
        if str(got.get("user", "")) != str(want_user):
            problems.append("the record says user %r, the Dockerfile says %r"
                            % (got.get("user"), want_user))
        if not got_uid.isdigit():
            problems.append("the record carries no numeric uid: %r" % (got_uid,))
        elif got_uid == "0":
            problems.append("the record says uid 0: the image runs as root")
        elif want_uid is not None and got_uid != str(want_uid):
            problems.append("the record says uid %r, the Dockerfile creates %r"
                            % (got_uid, want_uid))

    steps = record.get("steps") or {}
    for name in STEPS:
        if steps.get(name) != "PASS":
            problems.append("step %s is %r, not PASS" % (name, steps.get(name)))
    if str(record.get("second_impl", "")).strip() != "VERDICT: TREE OK":
        problems.append("the second implementation did not agree: %r"
                        % (record.get("second_impl"),))

    want, _ = fingerprint(root)
    if record.get("fingerprint") != want:
        problems.append("the record describes another tree (fingerprint %s, this "
                        "tree %s)" % (str(record.get("fingerprint"))[:16], want[:16]))
    return problems


def probe(root, load_json):
    """What the tree can say about the container, and what it cannot."""
    path = os.path.join(root, RECORD)
    if not os.path.exists(path):
        return {"recorded": False,
                "reason": "no container record on file: the image may well have "
                          "been built, but this tree cannot say so",
                "problems": []}
    record = load_json(path) or {}
    problems = record_problems(root, record)
    if problems:
        return {"recorded": True, "valid": False, "problems": problems,
                "reason": "a container record exists but does not survive its own "
                          "checks: " + problems[0]}
    run = record.get("run") or {}
    return {"recorded": True, "valid": True, "problems": [],
            "run_url": run.get("url"), "image": (record.get("image") or {}).get("id"),
            "commit": record.get("commit"),
            "reason": "built and run inside the image in run %s; the run id, the "
                      "image id and the log hash come from a machine this gate is "
                      "not on, so they are quoted, not verified"
                      % run.get("id")}