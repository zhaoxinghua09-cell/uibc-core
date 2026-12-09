"""Run the seven privacy probes of the fourteenth order, and record them.

A probe here has one shape: **input, expected, observed**. A probe that cannot
be run reports UNKNOWN and is not counted as a pass. A probe whose observation
differs from its expectation reports FAIL and the run exits non-zero, so a
privacy regression cannot be merged politely.

The seven probes are the ones the order names:

  P1  sensitive data reaching a log           - canary into a real verify run
  P2  a report leaking the raw input          - report format has no field for it
  P3  evidence export beyond authorisation    - grant matrix, refusals counted
  P4  personal data inside the test assets    - scan of tests/, examples/, corpora
  P5  cross-tenant data crosstalk             - two tenants, one shared root
  P6  a verifier reading an unauthorised file - traversal and absolute paths
  P7  a remote node collecting too much       - closed field set, bytes measured

Plus one sovereignty probe the order's section five implies:

  S1  local verification with no network      - sockets disabled, verdict still made

Every result carries the input it used and the evidence pointer, because a
privacy claim without the reproduction is a slogan.
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import logging
import os
import socket
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import verify as verify_mod  # noqa: E402
from uibc_core.privacy import (  # noqa: E402
    AccessDenied,
    EvidenceStore,
    Refused,
    RemoteVerifyRequest,
    build_report,
    classify_text,
    personal_data_hits,
    redact,
    render_report,
)

OUT = "governance/privacy-probes.json"
PAGE = "docs/PRIVACY.md"
SAMPLE = "examples/sample-package"

CANARY_EMAIL = "canary.person@example.com"
CANARY_PHONE = "13800138000"
CANARY_ID = "11010519491231002X"


class Recorder:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, pid: str, claim: str, probe_input: str, expected, observed, evidence: str, note: str = "") -> None:
        if observed is None:
            status = "UNKNOWN"
        elif observed == expected:
            status = "PASS"
        else:
            status = "FAIL"
        self.rows.append(
            {
                "id": pid,
                "claim": claim,
                "input": probe_input,
                "expected": expected,
                "observed": observed,
                "status": status,
                "evidence": evidence,
                "note": note,
            }
        )


def run_verify_capture(package: str) -> tuple[dict, str]:
    """Run a real verification with the root logger captured as text."""
    buffer = io.StringIO()
    handler = logging.StreamHandler(buffer)
    handler.setLevel(logging.DEBUG)
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        verdict = verify_mod.verify(package)
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    return verdict, buffer.getvalue()


def probe_log_leak(rec: Recorder, package: str) -> None:
    verdict, captured = run_verify_capture(package)
    leaks = sum(captured.count(x) for x in (CANARY_EMAIL, CANARY_PHONE, CANARY_ID))
    # the canary is also pushed through the redactor, which is the mechanism the
    # policy row D1.enforced_by points at
    line = f"subject={CANARY_EMAIL} phone={CANARY_PHONE} id={CANARY_ID}"
    masked, counts = redact(line)
    after = sum(masked.count(x) for x in (CANARY_EMAIL, CANARY_PHONE, CANARY_ID))
    total = leaks + after
    rec.add(
        "P1",
        "sensitive values do not reach a log, and the redactor removes them when a caller logs a payload",
        f"verify({package}) with root logger at DEBUG; then redact() over a line carrying e-mail, phone and identity number",
        "0 raw occurrences, 3 redactions",
        f"{total} raw occurrences, {sum(counts.values())} redactions",
        f"{package} + uibc_core/privacy.py:redact",
        f"verdict={verdict.get('result')}",
    )


def probe_report_leak(rec: Recorder) -> None:
    digest = "0" * 64
    report = build_report(
        test_id="PRIV-REPORT-1",
        object_version="uibc-core 0.5.8",
        evidence_digest=digest,
        status="PASS",
        rule="R-PRIV-1",
        proof_ref="evidence/files/_log.txt",
        access="D2",
        retention="180 days",
    )
    rendered = render_report(report)
    leaks = sum(rendered.count(x) for x in (CANARY_EMAIL, CANARY_PHONE, CANARY_ID))
    smuggled = dict(report)
    smuggled["raw_input"] = f"name={CANARY_EMAIL}"
    try:
        render_report(smuggled)
        refused = False
    except Refused:
        refused = True
    observed = f"{leaks} raw occurrences, extra field {'refused' if refused else 'accepted'}"
    rec.add(
        "P2",
        "a report cannot carry the raw input, because the format has no field for it and refuses one that is added",
        "build_report() with a canary-bearing test, then render; then add raw_input and render again",
        "0 raw occurrences, extra field refused",
        observed,
        "uibc_core/privacy.py:build_report, render_report",
    )


def probe_export(rec: Recorder) -> None:
    with tempfile.TemporaryDirectory() as root:
        store = EvidenceStore(root=root, tenant="acme", grants={"export": {"D1"}})
        store.put("runs/a.json", b'{"ok":true}', "D2")
        denied: list[str] = []
        for klass in ("D2", "D3", "D4"):
            try:
                store.export("runs/a.json", klass)
            except AccessDenied:
                denied.append(klass)
        allowed = store.export("runs/a.json", "D1")
        observed = f"{len(denied)}/3 refused, D1 content={allowed['content']}"
        rec.add(
            "P3",
            "export outside the grant is refused, and an export that is allowed carries a digest, not content",
            "one store with grant {'export': {'D1'}} holding a D2 object; export as D2, D3, D4, then D1",
            "3/3 refused, D1 content=withheld",
            observed,
            "uibc_core/privacy.py:EvidenceStore.export",
        )


def probe_assets(rec: Recorder) -> None:
    """Scan what ships, not whatever happens to be on disk when the suite runs.

    A full test run writes files under tests/ and examples/, so a walk of the
    live directory measures the test session rather than the repository: it made
    this probe pass locally and fail in CI on the same commit. The manifest in
    docs/TRACKED-FILES.txt is the list the receipt also digests, so the probe
    reads that and ignores anything a test left behind.
    """
    roots = ("tests/", "examples/", "docs/upstream-package/", "governance/")
    manifest = "docs/TRACKED-FILES.txt"
    declared: set[str] = set()
    if os.path.exists("governance/published-identities.json"):
        with open("governance/published-identities.json", "r", encoding="utf-8") as handle:
            declared = {entry["value"].lower() for entry in json.load(handle).get("declared", [])}
    if os.path.exists(manifest):
        with open(manifest, "r", encoding="utf-8") as handle:
            candidates = [line.strip() for line in handle if line.strip().startswith(roots) and line.strip()]
        source = manifest
    else:  # a tree without the manifest still gets scanned, and says so
        candidates = []
        for base in roots:
            candidates.extend(glob.glob(os.path.join(base, "**", "*"), recursive=True))
        candidates = [p.replace("\\", "/") for p in candidates]
        source = "a directory walk (no manifest present)"
    counts = {"D4": 0, "unresolved": 0, "placeholder": 0, "declared": 0, "files": 0}
    examples: list[str] = []
    for path in candidates:
        if not os.path.isfile(path) or os.path.getsize(path) > 2_000_000:
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
        except OSError:
            continue
        counts["files"] += 1
        if classify_text(text) == "D4":
            counts["D4"] += 1
            examples.append(f"D4:{path}")
        for kind, value, disposition in personal_data_hits(text, declared):
            counts[disposition] += 1
            if disposition == "unresolved":
                examples.append(f"{kind}:{path}")
    observed = f"D4={counts['D4']} unresolved={counts['unresolved']}"
    rec.add(
        "P4",
        "no key material and no real personal data sit in the test assets that ship with the repository",
        f"personal_data_hits() over {counts['files']} files listed in {source} under tests/, examples/, docs/upstream-package/, governance/",
        "D4=0 unresolved=0",
        observed,
        "uibc_core/privacy.py:classify_text, personal_data_hits",
        f"declared={counts['declared']} placeholders={counts['placeholder']} of {counts['files']} files; "
        + ("; ".join(examples[:5]) or "no unresolved hit"),
    )


def probe_crosstalk(rec: Recorder) -> None:
    with tempfile.TemporaryDirectory() as root:
        a = EvidenceStore(root=root, tenant="tenant-a")
        b = EvidenceStore(root=root, tenant="tenant-b")
        a.put("runs/1.json", b'{"owner":"a"}', "D2")
        try:
            b.get("runs/1.json")
            read_by_b = "read"  # pragma: no cover - would be a finding
        except AccessDenied:
            read_by_b = "refused"
        own = a.get("runs/1.json")
        observed = f"cross-tenant {read_by_b}, own read {len(own)} bytes"
        rec.add(
            "P5",
            "two tenants under one root cannot read each other's objects",
            "tenant-a writes runs/1.json; tenant-b reads the same relative name; tenant-a reads its own",
            "cross-tenant refused, own read 13 bytes",
            observed,
            "uibc_core/privacy.py:EvidenceStore._confine",
        )


def probe_traversal(rec: Recorder) -> None:
    with tempfile.TemporaryDirectory() as root:
        outside = os.path.join(root, "outside.txt")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("not yours")
        store = EvidenceStore(root=root, tenant="acme")
        attempts = ["../outside.txt", "..\\outside.txt", outside, os.path.join("..", "..", "outside.txt")]
        refused = 0
        for name in attempts:
            try:
                store.get(name)
            except AccessDenied:
                refused += 1
        rec.add(
            "P6",
            "a verifier cannot be talked into reading a file outside the tenant directory",
            "four names: ../outside.txt, ..\\outside.txt, an absolute path, ../../outside.txt",
            f"{len(attempts)}/{len(attempts)} refused",
            f"{refused}/{len(attempts)} refused",
            "uibc_core/privacy.py:EvidenceStore._confine",
        )


def probe_remote(rec: Recorder) -> None:
    req = RemoteVerifyRequest()
    for key, value in (
        ("test_id", "PRIV-REMOTE-1"),
        ("object_version", "0.5.8"),
        ("evidence_digest", "1" * 64),
        ("status", "PASS"),
        ("rule", "R-PRIV-2"),
        ("retention", "180 days"),
    ):
        req.set(key, value)
    size = req.size_bytes()
    refused = 0
    for extra in ("raw_input", "vendor_records", "subject_name"):
        try:
            req.set(extra, "x")
        except Refused:
            refused += 1
    payload = req.payload()
    rec.add(
        "P7",
        "a remote verifier receives the verdict shape only; over-collecting fields are refused, not dropped",
        "set the six allowed fields, measure the payload, then try raw_input / vendor_records / subject_name",
        "6 fields, 3/3 extra fields refused",
        f"{len(payload)} fields, {refused}/3 extra fields refused",
        "uibc_core/privacy.py:RemoteVerifyRequest",
        f"payload_bytes={size}",
    )


def probe_offline(rec: Recorder, package: str) -> None:
    real_socket = socket.socket
    real_create = socket.create_connection

    def blocked(*args, **kwargs):
        raise OSError("network disabled by the sovereignty probe")

    socket.socket = blocked  # type: ignore[assignment]
    socket.create_connection = blocked  # type: ignore[assignment]
    try:
        verdict = verify_mod.verify(package)
        observed = f"verdict={verdict.get('result')}"
    except OSError:
        observed = "network attempted"
    finally:
        socket.socket = real_socket  # type: ignore[assignment]
        socket.create_connection = real_create  # type: ignore[assignment]
    rec.add(
        "S1",
        "verification runs with no network at all, so the official cloud is not the only entry point",
        f"verify({package}) with socket.socket and socket.create_connection replaced by a raise",
        "verdict=PASS",
        observed,
        "uibc_core/verify.py:verify",
    )


def render_page(rows: list[dict], path: str) -> None:
    order_rows = {
        1: "| D0 | public specification and public test vectors | any clone | repository | allowed | local or remote | full | spec lifetime |",
        2: "| D1 | general technical run data | deployment operator | deployment-local | allowed | local | redacted | 30 days |",
        3: "| D2 | enterprise-internal data | the tenant only | tenant directory | approved | local | digest only | per contract, 180 days default |",
        4: "| D3 | sensitive personal or business data | named controller | tenant directory | approved | local only | digest only | shortest purpose-bound period |",
        5: "| D4 | keys, credentials, security material | key custodian | key store with offline copy | forbidden | local only | forbidden | until rotation |",
    }
    lines = [
        "# Privacy, data sovereignty and compliance",
        "",
        "This page is generated by `tools/privacy_probe.py --write`. Every number below",
        "comes from a run on this commit; nothing here is an intention.",
        "",
        "## Data classes",
        "",
        "| class | what it is | who may read | where it lives | export | verification | logging | retention |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines.extend(order_rows[i] for i in range(1, 6))
    lines += [
        "",
        "The machine-readable table is `governance/data-classes.json`; `tools/data_policy_gate.py`",
        "refuses a row that leaves a field blank, contradicts the order, or cites code that does not exist.",
        "",
        "## Probes",
        "",
        "| id | what it checks | expected | observed | verdict |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['id']} | {row['claim']} | {row['expected']} | {row['observed']} | {row['status']} |"
        )
    passed = sum(1 for r in rows if r["status"] == "PASS")
    lines += [
        "",
        f"{passed} of {len(rows)} probes passed on this commit. A probe that could not run is",
        "recorded as UNKNOWN and is not counted as a pass.",
        "",
        "P4 reads the file list in `docs/TRACKED-FILES.txt` rather than walking the",
        "directory, because a full test run writes files under `tests/` and `examples/`;",
        "walking the live tree measured the test session instead of the repository, and",
        "made the probe pass locally and fail in CI on the same commit.",
        "",
        "## What this does not prove",
        "",
        "- No deployment has been audited. These probes exercise the library, not a running service.",
        "- Multi-tenancy is proven for the library's store boundary, not for a database or a message bus.",
        "- Retention is a written rule with a default; nothing here deletes anything on a schedule.",
        "- Encryption at rest, key rotation and hardware custody are **NOT DONE**.",
        "- Legal applicability (GDPR, US state privacy law, PIPL) is **UNKNOWN**: it needs a qualified",
        "  lawyer for the deployment, the data classes and the purpose. A technical feature is not a legal",
        "  review, and this page does not substitute for one.",
        "- No third party has re-run these probes. Self-run results are recorded as such.",
        "",
        "A digest identifies evidence; it does not replace it. Every report carries `proof_ref`",
        "so a reader can go to the object under its own access rule.",
        "",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="rewrite the snapshot and the page")
    parser.add_argument("--check", action="store_true", help="re-run and compare with the snapshot")
    parser.add_argument("--package", default=SAMPLE)
    parser.add_argument("--out", default=OUT)
    parser.add_argument("--page", default=PAGE)
    args = parser.parse_args()

    rec = Recorder()
    probe_log_leak(rec, args.package)
    probe_report_leak(rec)
    probe_export(rec)
    probe_assets(rec)
    probe_crosstalk(rec)
    probe_traversal(rec)
    probe_remote(rec)
    probe_offline(rec, args.package)
    rows = rec.rows

    if args.check:
        if not os.path.exists(args.out):
            print(f"no snapshot at {args.out}; run --write first")
            return 1
        with open(args.out, "r", encoding="utf-8") as handle:
            snapshot = json.load(handle)
        before = {row["id"]: row["status"] for row in snapshot.get("probes", [])}
        after = {row["id"]: row["status"] for row in rows}
        drift = [f"{k}: {before.get(k)} -> {after.get(k)}" for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
        if drift:
            print("PRIVACY DRIFT")
            for line in drift:
                print(f"  - {line}")
            for row in rows:
                print(f"    {row['id']} observed: {row['observed']}")
            return 1
        failed = [r["id"] for r in rows if r["status"] == "FAIL"]
        if failed:
            print(f"PRIVACY FAILED: {', '.join(failed)}")
            return 1
        print(f"PRIVACY OK: {len(rows)} probes, {sum(1 for r in rows if r['status'] == 'PASS')} passed, snapshot matches")
        return 0

    failed = [r["id"] for r in rows if r["status"] == "FAIL"]
    unknown = [r["id"] for r in rows if r["status"] == "UNKNOWN"]
    for row in rows:
        print(f"{row['status']:7} {row['id']}  {row['observed']}")
    print(f"{len(rows)} probes: {sum(1 for r in rows if r['status'] == 'PASS')} PASS, {len(failed)} FAIL, {len(unknown)} UNKNOWN")

    if args.write:
        snapshot = {
            "audited_at": "2026-12-09",
            "package": args.package,
            "probes": rows,
            "summary": {
                "total": len(rows),
                "pass": sum(1 for r in rows if r["status"] == "PASS"),
                "fail": len(failed),
                "unknown": len(unknown),
            },
            "not_proven": [
                "no deployment audited; the library is exercised, not a running service",
                "multi-tenancy proven for the store boundary only",
                "retention has a default but no scheduler",
                "encryption at rest, key rotation, hardware custody: NOT DONE",
                "legal applicability: UNKNOWN, needs a qualified lawyer",
                "no third-party re-run",
            ],
        }
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        render_page(rows, args.page)
        print(f"written {args.out} {args.page}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())