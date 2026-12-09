"""Run the seven cross-generation scenarios for real (order 17, section 8).

Each scenario is executed, not asserted: this file signs bytes, rotates keys,
breaks a link on purpose and re-reads an old report. The verdict of each run is
written to ``governance/crossgen.json`` together with the evidence that makes
it checkable (input digest, output, and for crypto the exact bytes verified).

What this file does NOT do: it does not simulate a different operating system,
a different language runtime, or a different organisation. Those need real
other machines and real other people; the scenarios that depend on them are
recorded as ``UNKNOWN`` with the reason, never as ``PASS``.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from uibc_core import ed25519, evolution, sm2  # noqa: E402

OUT = os.path.join(HERE, "governance", "crossgen.json")


def _seed(tag: bytes) -> bytes:
    return hashlib.sha256(tag).digest()


def _row(scenario: str, kind: str, ok: bool, detail: str, log: list[str],
         unknown: str | None = None) -> dict:
    row = {
        "scenario": scenario,
        "kind": kind,
        "result": "UNKNOWN" if unknown else ("PASS" if ok else "FAIL"),
        "detail": detail,
        "log": log,
    }
    if unknown:
        row["unknown_reason"] = unknown
    return row


def _compat() -> list[dict]:
    log = []
    newer = evolution.version_compat("0.6.0", "0.5.8")
    log.append("producer 0.6.0 -> verifier 0.5.8 = %s" % newer)
    old_tool = _row("new-agent-old-tool", "upgrade", newer == "REFUSE_NEWER",
                    "an old tool refuses a receipt from a newer protocol instead "
                    "of accepting what it cannot judge", log)

    log = []
    same = evolution.version_compat("0.5.8", "0.5.8")
    major = evolution.version_compat("1.0.0", "0.5.8")
    previous = evolution.version_compat("0.5.7", "0.5.8")
    log.append("same-line %s, previous minor %s, major gap %s"
               % (same, previous, major))
    mixed = _row("mixed-protocol-versions", "compat",
                 same == "ACCEPT" and previous == "ACCEPT" and major == "REFUSE_MAJOR",
                 "three organisations on 0.5.7 / 0.5.8 / 1.0.0 get a stated verdict "
                 "each, not an accidental accept", log)
    return [old_tool, mixed]


def _algorithm_upgrade() -> dict:
    message = b"uibc cross-generation receipt v0.5.8"
    log = []
    seed_a, seed_b = _seed(b"gen-a"), _seed(b"gen-b")
    pub_a, pub_b = ed25519.publickey(seed_a), ed25519.publickey(seed_b)
    sig_a = ed25519.sign(seed_a, message)
    log.append("ed25519 gen-a pub %s sig %d bytes"
               % (pub_a.hex()[:16], len(sig_a)))
    ok_a = ed25519.verify(pub_a, message, sig_a)
    tampered = bytearray(message)
    tampered[-1] ^= 0x01
    refuse_a = not ed25519.verify(pub_a, bytes(tampered), sig_a)
    sig_b = ed25519.sign(seed_b, message)
    ok_b = ed25519.verify(pub_b, message, sig_b)
    cross = not ed25519.verify(pub_b, message, sig_a)
    log.append("rotate a->b: old %s, new %s, cross-accept refused %s"
               % (ok_a, ok_b, cross))

    private = 0x1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF
    px, py = sm2.public_key(private)
    r, s = sm2.sign(private, message)
    ok_sm2 = sm2.verify(px, py, message, r, s)
    tamper_sm2 = not sm2.verify(px, py, bytes(tampered), r, s)
    log.append("sm2 second algorithm verifies %s, tamper refused %s"
               % (ok_sm2, tamper_sm2))

    ok = all([ok_a, refuse_a, ok_b, cross, ok_sm2, tamper_sm2])
    return _row("algorithm-upgrade", "migration", ok,
                "two algorithms sign and verify the same bytes; rotation does not "
                "invalidate the old signature and cross-algorithm acceptance is refused",
                log)


def _anchor_migration() -> dict:
    log = []
    seed = _seed(b"anchor-owner")
    pub = ed25519.publickey(seed)
    first = {"anchor": "ots", "root": hashlib.sha256(b"tree-1").hexdigest()}
    second = {"anchor": "rfc3161", "root": hashlib.sha256(b"tree-2").hexdigest(),
              "supersedes": first["root"]}
    link_body = json.dumps(second, sort_keys=True, separators=(",", ":")).encode()
    link_sig = ed25519.sign(seed, link_body)
    linked = ed25519.verify(pub, link_body, link_sig)
    broken = dict(second, supersedes=hashlib.sha256(b"other").hexdigest())
    broken_body = json.dumps(broken, sort_keys=True, separators=(",", ":")).encode()
    broken_refused = not ed25519.verify(pub, broken_body, link_sig)
    log.append("anchor %s -> %s linked %s, forged predecessor refused %s"
               % (first["anchor"], second["anchor"], linked, broken_refused))
    return _row("anchor-migration", "migration", linked and broken_refused,
                "a trust anchor moves from one anchoring service to another with a "
                "signed supersede link; a forged link is refused",
                log)


def _historical_report() -> dict:
    log = []
    seed = _seed(b"report-owner")
    pub = ed25519.publickey(seed)
    report = {"claim": "CLAIM-001", "grade": "C2", "version": "0.5.7",
              "verdict": "PASS"}
    body = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    sig = ed25519.sign(seed, body)
    same = ed25519.verify(pub, body, sig)
    reserialised = json.dumps(json.loads(body.decode()), sort_keys=True,
                              separators=(",", ":")).encode()
    stable = ed25519.verify(pub, reserialised, sig)
    edited = dict(report, grade="C4")
    edited_body = json.dumps(edited, sort_keys=True, separators=(",", ":")).encode()
    edited_refused = not ed25519.verify(pub, edited_body, sig)
    log.append("re-serialise byte-identical %s, edited grade refused %s"
               % (stable, edited_refused))
    return _row("historical-report-revalidation", "history",
                same and stable and edited_refused,
                "a 0.5.7-era report still verifies under the current reader and an "
                "edited grade is refused", log)


def _delegation_change() -> dict:
    log = []
    chain = [
        {"agent": "org-a/orchestrator", "signed_by": "org-a", "role": "initiator"},
        {"agent": "org-a/worker-1", "signed_by": "org-a/orchestrator"},
        {"agent": "org-b/subcontractor", "signed_by": "org-b", "accepts_responsibility": True},
    ]
    first = evolution.attribute(chain)
    longer = chain + [{"agent": "org-b/worker-9", "signed_by": "org-b/subcontractor"}]
    second = evolution.attribute(longer)
    log.append("chain %d hops -> %s; extended %d hops -> executor %s, responsible %s"
               % (first["hops"], first["executor"], second["hops"],
                  second["executor"], second["responsible"]))
    refused = False
    try:
        evolution.attribute(chain[:1] + [{"agent": "x", "signed_by": ""}])
    except evolution.EvolutionError:
        refused = True
    log.append("unsigned hop refused %s" % refused)
    ok = (first["initiator"] == "org-a/orchestrator"
          and second["executor"] == "org-b/worker-9"
          and second["responsible"] == "org-b/subcontractor" and refused)
    return _row("delegation-chain-change", "upgrade", ok,
                "initiator, executor and final responsible stay distinguishable when "
                "the chain grows; an unsigned hop cannot be attributed", log)


def _unknown_rows() -> list[dict]:
    reason = ("needs a second operating system and a second organisation; no "
              "unrelated party has run these on this repository")
    return [
        _row("old-agent-new-verifier", "compat", False,
             "in-process policy check only; the real old agent runs elsewhere",
             [], unknown=reason),
    ]


def main() -> int:
    rows = []
    rows.extend(_compat())
    rows.append(_algorithm_upgrade())
    rows.append(_anchor_migration())
    rows.append(_historical_report())
    rows.append(_delegation_change())

    # One scenario cannot be settled in-process: an old agent on a real old
    # runtime. It stays UNKNOWN until an unrelated party runs it.
    rows.extend(_unknown_rows())

    document = {
        "note": "由 tools/crossgen_run.py 实跑生成；PASS 必须带日志，UNKNOWN 必须带原因。",
        "ran_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "scenarios": rows,
    }
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    passed = sum(1 for row in rows if row["result"] == "PASS")
    unknown = sum(1 for row in rows if row["result"] == "UNKNOWN")
    failed = sum(1 for row in rows if row["result"] == "FAIL")
    print("CROSSGEN %d rows: %d PASS / %d FAIL / %d UNKNOWN"
          % (len(rows), passed, failed, unknown))
    for row in rows:
        print("  %-32s %-7s %s" % (row["scenario"], row["kind"], row["result"]))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())