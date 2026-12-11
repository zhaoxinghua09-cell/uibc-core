"""Build and check the append-only evidence log (order 20, v28).

    python tools/transparency_gate.py --build     # digest the evidence, extend the log
    python tools/transparency_gate.py --write     # render docs/TRANSPARENCY-LOG.md
    python tools/transparency_gate.py --check     # verify it, and say what is missing

`--check` is the honest command: it re-hashes the files on disk, verifies every
inclusion proof against the current head, replays the head history as
append-only, and then prints the witness verdict -- which today is
`witness_established=False`, because no second party has recorded a head.
"""
from __future__ import annotations

import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import transparency as T  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(HERE, "governance", "transparency-log.json")
WIT = os.path.join(HERE, "governance", "witnesses.json")
REPORT = os.path.join(HERE, "governance", "transparency-report.json")
PAGE = os.path.join(HERE, "docs", "TRANSPARENCY-LOG.md")

# The evidence a stranger would want to check us on, and nothing else: the
# reports those receipts are about.
#
# The outsider receipt is deliberately *not* a leaf: the receipt digests every
# tracked file, so putting the receipt inside a file the receipt digests is a
# cycle -- each side would invalidate the other forever. The direction is fixed
# instead: the log proves the reports, and the receipt (which is OTS-stamped)
# proves the log. A cycle between two artifacts proves nothing at all.
EVIDENCE = (
    ("verifier-probe", "governance/verifier-probe.json"),
    ("verifier-network", "governance/verifier-network-report.json"),
    ("competitor-parity", "docs/competitor-parity.json"),
    ("refs-report", "docs/refs-report.json"),
    ("sbom", "sbom.spdx.json"),
    # The adoption zeros go on the tree too: "nobody uses it yet" is the claim
    # we would most like to quietly improve later, so it is the one that most
    # needs to be sealed.
    ("pilot-report", "governance/pilot-report.json"),
# The monitor's own output goes on the tree as well. Order 21 section 7 says the
    # monitoring system must not become a new single point of trust; a monitor whose
    # output can be edited after the fact is exactly that, so this leaf seals the
    # event log and the report it produced.
    ("event-log", "governance/event-log.json"),
    ("observability-report", "governance/observability-report.json"),
    # The exit pack, for the same reason: the page that says "you can leave" is
    # worth exactly as much as the evidence that the data actually left intact.
    ("export-bundle", "governance/export-bundle.json"),
    ("portability-report", "governance/portability-report.json"),
)


def sha256_file(path):
    """Hash the file's text with line endings normalised to LF.

    A byte-for-byte hash of the working copy would depend on how git happened
    to check the file out (core.autocrlf writes CRLF on Windows and LF
    elsewhere), so the same commit would produce two different leaves on two
    machines. The log has to be checkable by someone who cloned it anywhere,
    so CRLF is folded to LF before hashing; binary files are hashed as-is.
    """
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        raw = f.read()
    if b"\0" not in raw:
        raw = raw.replace(b"\r\n", b"\n")
    h.update(raw)
    return h.hexdigest()


def today():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build(rewrite_reason=None):
    """Extend the log. A rebuild that would break the chain has to say so.

    Rebuilding after the evidence changed produces a different set of leaves, so
    the previous head is no longer a prefix -- which is exactly what a rewrite
    looks like from the outside. Rather than quietly replacing the history, the
    old head is moved into `rewrites` with the reason, and `check` reports it:
    append-only is a property of the file, and a reset says so in the file.
    """
    old = load(LOG, {})
    history = list(old.get("history") or [])
    prev = T.sth_id(old["sth"]) if old.get("sth") else None
    entries, gaps = [], []
    for ident, rel in EVIDENCE:
        full = os.path.join(HERE, *rel.split("/"))
        if not os.path.exists(full):
            gaps.append("MISSING_EVIDENCE: %s is not in the tree" % rel)
            continue
        entries.append({"id": ident, "path": rel, "sha256": sha256_file(full), "added": today()})
    leaves = [bytes.fromhex(e["sha256"]) for e in entries]
    rewrites = list(old.get("rewrites") or [])
    if history and not T.verify_append_only(leaves, history[-1]) and not rewrite_reason:
        print("REFUSING TO BUILD: the new leaves do not extend the last recorded head "
              "(%s, size %d). That is a rewrite, not an append. Pass "
              "--build --rewrite \"<why>\" to record it."
              % (str(history[-1].get("root"))[:12], history[-1].get("size", 0)))
        return 1
    if rewrite_reason and history:
        rewrites.append({"dropped_head": history[-1], "dropped_heads": len(history),
                         "at": today(), "why": rewrite_reason})
        history = []
        prev = None
        print("REWRITE RECORDED:", rewrite_reason)
    head = T.sth(leaves, datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 prev=prev or "")
    history.append(head)
    proofs = {e["id"]: [p.hex() for p in T.audit_path(leaves, i)] for i, e in enumerate(entries)}
    doc = {"algorithm": T.ALGORITHM, "entries": entries, "sth": head,
           "history": history, "proofs": proofs, "rewrites": rewrites,
           "maintainers": sorted({m for m in (old.get("maintainers") or ["audit-20261208"])})}
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")
    print("written: governance/transparency-log.json  entries=%d root=%s"
          % (len(entries), head["root"][:16]))
    for g in gaps:
        print("NOTE", g)
    return 0


def check(verbose=True):
    doc = load(LOG, None)
    if doc is None:
        print("FAIL no governance/transparency-log.json; run --build")
        return 1
    entries = doc.get("entries") or []
    gaps = list(T.entry_gaps(entries))
    # 1. the files on disk are still the files that were logged
    for e in entries:
        full = os.path.join(HERE, *str(e.get("path", "")).split("/"))
        if not os.path.exists(full):
            gaps.append("DRIFT_MISSING: %s" % e.get("path"))
        elif sha256_file(full) != e.get("sha256"):
            gaps.append("DRIFT_CONTENT: %s changed since it was logged" % e.get("path"))
    # 2. every entry proves its place in the current tree
    leaves = [bytes.fromhex(e["sha256"]) for e in entries]
    head = doc.get("sth") or {}
    try:
        root = bytes.fromhex(head.get("root", ""))
        size = int(head.get("size", 0))
    except ValueError:
        root, size = b"", 0
    if T.merkle_root(leaves) != root or size != len(leaves):
        gaps.append("HEAD_MISMATCH: the recorded head is not this tree")
    for i, e in enumerate(entries):
        path = [bytes.fromhex(p) for p in (doc.get("proofs") or {}).get(e["id"], [])]
        if not T.verify_inclusion(leaves[i], i, len(leaves), path, root):
            gaps.append("PROOF_FAIL: %s does not prove into the head" % e["id"])
    # 3. the head history is append-only, oldest first
    for h in (doc.get("history") or [])[:-1]:
        if not T.verify_append_only(leaves, h):
            gaps.append("REWRITTEN: head size=%s root=%s is no longer a prefix"
                        % (h.get("size"), str(h.get("root"))[:12]))
    # 3b. a recorded reset is not a pass: it says append-only does not span it
    rewrites = doc.get("rewrites") or []
    for w in rewrites:
        gaps.append("RESET_RECORDED: the log was reset on %s (%s); "
                    "append-only cannot be claimed across it" % (w.get("at"), w.get("why")))
    # 4. witnesses
    wit = load(WIT, {"witnesses": [], "maintainers": doc.get("maintainers") or []})
    maintainers = wit.get("maintainers") or doc.get("maintainers") or []
    wgaps = T.witness_gaps(wit.get("witnesses"), maintainers, head)
    summary = {
        "entries": len(entries), "root": head.get("root", ""), "sth": T.sth_id(head),
        # A recorded reset means append-only cannot be claimed across it, so the
        # number goes False even though the file is internally consistent.
        "append_only": (all(T.verify_append_only(leaves, h) for h in (doc.get("history") or [])[:-1])
                        if (doc.get("history") or [])[:-1] else True) and not rewrites,
        "resets": len(rewrites),
        "witnesses": len(wit.get("witnesses") or []),
        "witness_established": not wgaps,
        "gaps": gaps + wgaps,
    }
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True)
        f.write("\n")
    for g in summary["gaps"]:
        if verbose:
            print("FINDING", g)
    # A recorded reset is an answer, not an error: the log says what happened and
    # `append_only` carries the consequence. Everything else is a failure.
    ok = not [g for g in gaps if not g.startswith("RESET_RECORDED")]
    print("TRANSPARENCY %s: %d entries, root=%s, append_only=%s, witnesses %d (%d independent), "
          "witness_established=%s, %d finding(s)"
          % ("OK" if ok else "FAIL", summary["entries"], summary["root"][:16],
             summary["append_only"], summary["witnesses"],
             len(wit.get("witnesses") or []), summary["witness_established"],
             len(summary["gaps"])))
    return 0 if ok else 1


def write_page():
    doc = load(LOG, {})
    rep = load(REPORT, {})
    head = doc.get("sth") or {}
    lines = [
        "# Transparency log",
        "",
        "An append-only Merkle log (RFC 6962, SHA-256) over the evidence a stranger",
        "would ask for: the receipts and the reports they are about. Every entry can",
        "be proven in place with nothing but its digest, the root and its audit path,",
        "which is what `%s` and `%s` do." % ("`uibc_core.transparency`", "`--check`"),
        "",
        "| | |",
        "|---|---|",
        "| tree size | %s |" % head.get("size", 0),
        "| root | `%s` |" % head.get("root", ""),
        "| head id | `%s` |" % T.sth_id(head),
        "| algorithm | `%s` |" % T.ALGORITHM,
        "| witnesses | %s |" % rep.get("witnesses", 0),
        "| witness established | **%s** |" % str(rep.get("witness_established", False)).upper(),
        "",
        "## Entries",
        "",
        "| id | path | sha256 |",
        "|---|---|---|",
    ]
    for e in doc.get("entries") or []:
        lines.append("| %s | `%s` | `%s` |" % (e["id"], e["path"], e["sha256"][:16]))
    lines += [
        "",
        "## What this proves, and what it does not",
        "",
        "- **Proves:** each file above is the file whose digest is in leaf N of the tree,",
        "  and the recorded heads form a prefix chain -- *provided* the older heads were",
        "  kept by somebody other than us.",
        "- **Direction:** the outsider receipt is not a leaf here, because it digests",
        "  every tracked file and would then digest the log that digests it. The log",
        "  proves the reports; the receipt -- which is OTS-stamped -- proves the log.",
        "  A cycle between two artifacts proves nothing at all.",
        "- **Does not prove:** that we never rewrote an old head. With **0 witnesses**, a",
        "  rewrite would leave the chain looking exactly this clean. That is why",
        "  `witness_established` is **FALSE** and stays FALSE until a second party",
        "  records a head id.",
        "- **Not signed.** A head id is a digest, not a signature; calling it trust",
        "  before an outside party stores it would be the same mistake as announcing a",
        "  network exists because it was drawn.",
        "",
        "## Findings",
        "",
    ]
    gaps = rep.get("gaps") or []
    lines += ["- `%s`" % g for g in gaps] if gaps else ["- none"]
    lines.append("")
    with open(PAGE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("written: docs/TRANSPARENCY-LOG.md")


def main(argv):
    if "--build" in argv:
        reason = None
        if "--rewrite" in argv:
            i = argv.index("--rewrite")
            reason = argv[i + 1] if i + 1 < len(argv) else ""
        rc = build(reason)
        if rc:
            return rc
    if "--write" in argv:
        write_page()
    if "--check" in argv or not any(a.startswith("--") for a in argv):
        return check()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))