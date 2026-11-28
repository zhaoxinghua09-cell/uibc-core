"""Provenance declaration checks for evidence entries - design stage.

Status: **not wired into `verify`. No verdict, scope, exit code or check id in
`verify.py` is touched by importing this module.**

Why it exists apart from the verifier: adding a check id is a change to a public
contract, not an increment. `CITATION.cff` states which ids the published
archive covers ("S7-S19"), and `tests/test_archive_scope.py` pins that list as
fourteen entries. A new `S20` widens that gap and has to be argued for in the
archive's own terms. Until that argument is made and a format version exists
that can require these fields, judging them silently inside another check would
report a verdict for a rule the package was never told about.

So this module judges a *declaration*, in isolation, and says so:

  - It answers "is the provenance block well-formed, and does it contradict
    itself or the bytes in the package?" - never "is the provenance true".
  - `producer.id` is a self-assertion. No third party backs it, so a check that
    passed it would be pseudo-precision (the same failure the verdict
    vocabulary exists to avoid).
  - `observed_at` sits on an unanchored clock; `verify` already lists that as a
    limitation.

Field names follow SLSA v1.0 provenance instead of inventing new ones:
`producer` stands in for `builder.id`, and dependencies are an array
(`resolved_dependencies`) rather than a single `source` string - SLSA's own
model states there is no formal notion of "source", only parameters and
dependencies.
"""

_ALGORITHMS = ("sha256", "sha384", "sha512")
_HEX_LEN = {"sha256": 64, "sha384": 96, "sha512": 128}


def _is_hex_digest(algorithm, digest):
    if algorithm not in _ALGORITHMS:
        return False, "unknown algorithm %r (expected one of %s)" % (
            algorithm, ", ".join(_ALGORITHMS))
    if not isinstance(digest, str):
        return False, "digest is %s, not a string" % type(digest).__name__
    if len(digest) != _HEX_LEN[algorithm]:
        return False, "%s digest must be %d hex chars, got %d" % (
            algorithm, _HEX_LEN[algorithm], len(digest))
    if any(c not in "0123456789abcdef" for c in digest):
        return False, "%s digest is not lowercase hex" % algorithm
    return True, ""


def _digest_set_ok(field, value):
    """A digest set is a list of {algorithm, digest}. Shape only."""
    problems = []
    if not isinstance(value, list) or not value:
        return ["%s must be a non-empty array of digest objects" % field]
    for i, item in enumerate(value):
        if not isinstance(item, dict):
            problems.append("%s[%d] is %s, not an object" % (
                field, i, type(item).__name__))
            continue
        extra = set(item) - {"algorithm", "digest"}
        if extra:
            problems.append("%s[%d] carries undeclared keys %s" % (
                field, i, sorted(extra)))
        ok, why = _is_hex_digest(item.get("algorithm"), item.get("digest"))
        if not ok:
            problems.append("%s[%d]: %s" % (field, i, why))
    return problems


def validate_entry(entry, package_dir=None):
    """Judge one evidence entry's provenance block.

    Returns (ok, problems). `ok` is True when there is nothing to fix about the
    declaration as a declaration; it is False when the declaration is
    malformed, contradicts itself, or contradicts bytes that are in the package.

    `package_dir` is needed only for the byte-comparison rule: a declared
    dependency digest that resolves to a file inside the package must match it.
    Without `package_dir` that rule is reported as unjudged, not as a pass.
    """
    if not isinstance(entry, dict):
        return False, ["entry is %s, not an object" % type(entry).__name__]

    problems = []
    unjudged = []

    # --- required: producer -------------------------------------------------
    producer = entry.get("producer")
    if producer is None:
        problems.append("producer is not declared")
    elif not isinstance(producer, dict):
        problems.append("producer is %s, not an object" % type(producer).__name__)
    else:
        extra = set(producer) - {"id", "version"}
        if extra:
            problems.append("producer carries undeclared keys %s" % sorted(extra))
        pid = producer.get("id")
        if not isinstance(pid, str) or not pid.strip():
            problems.append("producer.id must be a non-empty string")
        ver = producer.get("version")
        if ver is not None and not isinstance(ver, str):
            problems.append("producer.version must be a string when present")

    # --- required: subject_digest ------------------------------------------
    subject = entry.get("subject_digest")
    if subject is None:
        problems.append("subject_digest is not declared")
    else:
        problems.extend(_digest_set_ok("subject_digest", subject))

    # --- optional: resolved_dependencies ------------------------------------
    deps = entry.get("resolved_dependencies")
    if deps is not None:
        if not isinstance(deps, list):
            problems.append("resolved_dependencies is %s, not an array" % (
                type(deps).__name__))
        else:
            for i, dep in enumerate(deps):
                if not isinstance(dep, dict):
                    problems.append("resolved_dependencies[%d] is %s, not an object"
                                    % (i, type(dep).__name__))
                    continue
                extra = set(dep) - {"uri", "digest", "path"}
                if extra:
                    problems.append("resolved_dependencies[%d] carries undeclared "
                                    "keys %s" % (i, sorted(extra)))
                uri = dep.get("uri")
                if uri is not None and not isinstance(uri, str):
                    problems.append("resolved_dependencies[%d].uri must be a string"
                                    % i)
                if "digest" in dep:
                    problems.extend(_digest_set_ok(
                        "resolved_dependencies[%d].digest" % i, dep["digest"]))
                # Byte comparison, only when the dependency is a file in the
                # package and the caller gave us a directory to look in.
                path = dep.get("path")
                if path is None:
                    continue
                if package_dir is None:
                    unjudged.append("resolved_dependencies[%d].path not compared "
                                    "to bytes (no package_dir)" % i)
                    continue
                full = _safe_join(package_dir, path)
                if full is None:
                    problems.append("resolved_dependencies[%d].path escapes the "
                                    "package: %r" % (i, path))
                    continue
                if not _isfile(full):
                    problems.append("resolved_dependencies[%d].path %r is declared "
                                    "but the file is not in the package" % (i, path))
                    continue
                actual = _hash(full, "sha256")
                declared = [d for d in (dep.get("digest") or [])
                            if isinstance(d, dict) and d.get("algorithm") == "sha256"]
                if not declared:
                    unjudged.append("resolved_dependencies[%d] declares a path but "
                                    "no sha256 to compare" % i)
                elif declared[0].get("digest") != actual:
                    problems.append("resolved_dependencies[%d] digest does not match "
                                    "the bytes of %r" % (i, path))

    # --- optional: external_parameters ---------------------------------------
    params = entry.get("external_parameters")
    if params is not None and not isinstance(params, dict):
        problems.append("external_parameters is %s, not an object" % (
            type(params).__name__))

    # --- optional: observed_at ---------------------------------------------
    observed = entry.get("observed_at")
    if observed is not None and not isinstance(observed, str):
        problems.append("observed_at must be an ISO 8601 string when present")
    elif isinstance(observed, str) and not observed.endswith("Z"):
        problems.append("observed_at %r is not UTC (no Z suffix)" % observed)

    # --- self-contradiction: two entries claiming different subjects ----------
    # Judged across entries by `validate_index`; a single entry cannot know.

    return (not problems), problems + unjudged


def validate_index(index, package_dir=None):
    """Judge the whole index: per-entry declarations plus one cross-entry rule.

    The cross-entry rule is the one that makes the block worth having: two
    entries that describe the same subject must not disagree about its digest.
    Everything else here is shape plus internal consistency.
    """
    if not isinstance(index, dict):
        return False, ["index is %s, not an object" % type(index).__name__]
    entries = index.get("entries")
    if not isinstance(entries, list):
        return False, ["index.entries is %s, not an array" % type(entries).__name__]

    problems = []
    declared = 0
    for i, entry in enumerate(entries):
        ok, why = validate_entry(entry, package_dir)
        if entry and isinstance(entry, dict) and (
                "producer" in entry or "subject_digest" in entry):
            declared += 1
        if not ok:
            problems.extend("entries[%d]: %s" % (i, w) for w in why)

    # Same evidence_id used by two entries is not a provenance matter; a
    # duplicated subject with different digests is.
    seen = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        subject = entry.get("subject_digest")
        if not isinstance(subject, list) or not subject:
            continue
        first = subject[0]
        if not isinstance(first, dict):
            continue
        key = (first.get("algorithm"), )
        digest = first.get("digest")
        if key in seen and seen[key][0] != digest:
            problems.append("entries[%d] and entries[%d] claim different %s "
                            "subject digests for the same subject" % (
                                seen[key][1], i, key[0]))
        seen.setdefault(key, (digest, i))

    return (not problems), problems


def coverage(entries):
    """How much of the index declares provenance at all.

    Reported as a fraction, never as a score: "3/8 entries declare a producer"
    is a fact; "provenance 37.5%" invites a comparison that has no denominator.
    """
    total = len(entries) if isinstance(entries, list) else 0
    with_producer = sum(
        1 for e in (entries or [])
        if isinstance(e, dict) and isinstance(e.get("producer"), dict)
        and e["producer"].get("id"))
    with_subject = sum(
        1 for e in (entries or [])
        if isinstance(e, dict) and isinstance(e.get("subject_digest"), list)
        and e["subject_digest"])
    return {
        "entries": total,
        "with_producer": with_producer,
        "with_subject_digest": with_subject,
        "declares_nothing": total - max(with_producer, with_subject),
    }


# --- small helpers, kept here so the module has no verifier dependency -------

def _safe_join(root, rel):
    import os
    if not isinstance(rel, str) or not rel:
        return None
    if os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/"):
        return None
    return os.path.join(root, rel.replace("/", os.sep))


def _isfile(path):
    import os
    try:
        return os.path.isfile(path)
    except OSError:
        return False


def _hash(path, algorithm):
    import hashlib
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
