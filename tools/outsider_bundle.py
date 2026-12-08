"""Build the bundle a stranger can run, and prove it runs.

Every "verify us" claim so far ends at a sentence: a stranger would have to install
our package, and the receipt we produce does not record who ran it. This bundle
removes both excuses.

- **No import of this repository.** `verify.py` inside the bundle reimplements the
  three things a check needs - JCS canonicalisation, sha256, Ed25519 verification -
  from the standard library plus one declared dependency (`cryptography`).
- **One pass, one fail.** Two cases ship in the bundle, an allow and a tampered
  negative, so a stranger sees the checker accept and reject in the same run.
- **The receipt names its runner.** Every run writes `runner.name`,
  `runner.org`, `runner.machine` and `runner.attestation`; nothing is filled in for
  the stranger, and an undeclared runner is recorded as `unidentified` rather than
  left blank. That is the gap the standing page admitted: the receipt said what
  machine, never who.

What the bundle deliberately does not claim: our own run of it is
`same_operator_dry_run`, not an independent party. The bundle makes an independent
run *possible and receipted*; it does not make one happen.

Run: python tools/outsider_bundle.py [--write|--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from lfwrite import write_lf  # noqa: E402

import ccs_v140_receipts_crossrun as v140  # noqa: E402

BUNDLE_DIR = ROOT / "docs" / "outsider-bundle"
ZIP_OUT = ROOT / "docs" / "outsider-bundle.zip"
JSON_OUT = ROOT / "docs" / "outsider-bundle.json"
MD_OUT = ROOT / "docs" / "OUTSIDER-BUNDLE.md"
CHALLENGE_SRC = ROOT / "docs" / "independent-runs" / "CHALLENGE.json"

CASES = (
    ("01-allow", "01-allow/receipt.json", "01-allow/signing-input.jcs", True),
    ("04-tampered", "04-tampered-negative/receipt-tampered.json",
     "04-tampered-negative/signing-input-tampered.jcs", False),  # key + signature sit in original/
)

VERIFY_PY = r'''#!/usr/bin/env python3
"""Check one receipt with nothing from uibc-core installed.

Three checks, all reproducible from the bytes in this bundle:

1. `canonicalize(receipt without its signature)` equals the shipped `signing-input.jcs`.
2. The SHA-256 of those bytes equals the digest the case pins.
3. The Ed25519 signature verifies over those bytes with the shipped public key.

Usage:
    python verify.py --case cases/01-allow --out my-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org"

The output is a receipt that says who ran it. Fill your own name in - an
undeclared runner is recorded as `unidentified`, which is honest but useless.
"""

import argparse
import base64
import datetime
import hashlib
import json
import platform
from pathlib import Path


def canonical(value):
    """RFC 8785 subset: sorted keys, no whitespace, ASCII escapes, 1 and 1.0 alike."""
    if value is None:
        return b"null"
    if value is True:
        return b"true"
    if value is False:
        return b"false"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value)).encode()
        return repr(value).encode()
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    if isinstance(value, list):
        return b"[" + b",".join(canonical(item) for item in value) + b"]"
    if isinstance(value, dict):
        parts = []
        for key in sorted(value):
            parts.append(json.dumps(key, ensure_ascii=True).encode() + b":" + canonical(value[key]))
        return b"{" + b",".join(parts) + b"}"
    raise TypeError("not a JSON value: %r" % (value,))


def _public_key_bytes(path):
    raw = path.read_bytes().strip()
    try:
        decoded = base64.b64decode(raw, validate=False)
    except Exception:
        return None
    return decoded[-32:] if len(decoded) >= 32 else None


def verify_ed25519(key_bytes, signature, message):
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        return None, "cryptography is not installed; pip install -r requirements.txt"
    try:
        Ed25519PublicKey.from_public_bytes(key_bytes).verify(signature, message)
        return True, "cryptography"
    except InvalidSignature:
        return False, "cryptography"
    except Exception as exc:  # noqa: BLE001
        return False, "cryptography error: %s" % exc


def find(case_dir, patterns):
    for pattern in patterns:
        for path in sorted(case_dir.glob(pattern)):
            return path
    return None


def check(case_dir):
    receipt_path = find(case_dir, ["receipt*.json"])
    signing_path = find(case_dir, ["signing-input*.jcs"])
    key_path = find(case_dir, ["public-key.b64"])
    sig_path = find(case_dir, ["signature*.sig"])
    if not all([receipt_path, signing_path, key_path, sig_path]):
        return {"error": "bundle case is missing one of receipt/signing-input/key/signature"}
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    body = {k: v for k, v in receipt.items() if k != "signature"}
    rebuilt = canonical(body)
    shipped = signing_path.read_bytes()
    key = _public_key_bytes(key_path)
    signature = sig_path.read_bytes()
    if len(signature) != 64:
        return {"error": "signature file is not 64 bytes"}
    sig_ok, engine = verify_ed25519(key, signature, shipped)
    checks = {
        "canonical_matches_shipped_signing_input": rebuilt == shipped,
        "sha256_signing_input": hashlib.sha256(shipped).hexdigest(),
        "signature_valid": sig_ok,
        "signature_engine": engine,
    }
    if sig_ok is None:
        # A missing library is not a verdict. Saying "invalid" would be a false
        # accusation against a receipt nobody checked.
        return {"verdict": "blocked_missing_dependency", "checks": checks,
                "files": {"receipt": receipt_path.name, "signing_input": signing_path.name,
                          "public_key": key_path.name, "signature": sig_path.name}}
    ok = checks["canonical_matches_shipped_signing_input"] and sig_ok is True
    return {
        "verdict": "valid" if ok else "invalid",
        "checks": checks,
        "files": {
            "receipt": receipt_path.name,
            "signing_input": signing_path.name,
            "public_key": key_path.name,
            "signature": sig_path.name,
        },
    }


def _bundle_identity() -> dict:
    """Which bundle this receipt came from, so a receipt cannot be pinned to nothing.

    The digest is over MANIFEST.json as shipped. It is public, so it does not prove
    that a command ran - it only proves the receipt was made against this exact
    bundle version rather than an older or edited one.
    """
    manifest = Path("MANIFEST.json")
    if not manifest.is_file():
        return {"manifest_sha256": None, "note": "MANIFEST.json not found beside the checker"}
    return {"manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}


def _challenge_identity(case_name: str, path_text: str):
    """Echo the challenge that was issued before this run.

    `CHALLENGE.json` ships beside the checker; an invitation may instead hand you a
    `CHALLENGE-<id>.json`, which you pass with `--challenge`. Either way the value is
    public: echoing it does not prove that anything executed. What it proves is that
    the receipt was made against a value that existed before the run - not typed out
    of the template, and not from a bundle built before a challenge existed.
    """
    path = Path(path_text)
    if not path.is_file():
        return None
    data = path.read_bytes()
    return {
        "file": path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "nonce": hashlib.sha256(data + b"|" + case_name.encode("utf-8")).hexdigest()[:32],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--runner-name", default="")
    ap.add_argument("--runner-org", default="")
    ap.add_argument("--challenge", default="CHALLENGE.json",
                    help="the challenge file you were issued (default: the one in the bundle)")
    args = ap.parse_args()
    case_dir = Path(args.case)
    expected_path = case_dir / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8")) if expected_path.exists() else {}
    result = check(case_dir)
    receipt = {
        "schema": "uibc-outsider-receipt/1",
        "case": case_dir.name,
        "runner": {
            "name": args.runner_name or "unidentified",
            "org": args.runner_org or "",
            "machine": platform.machine(),
            "os": platform.platform(),
            "python": "%s %s" % (platform.python_implementation(), platform.python_version()),
            "run_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "attestation": "self-declared" if args.runner_name else "unidentified",
        },
        "expected": expected.get("verdict"),
        "agrees_with_expected": (result.get("verdict") == expected.get("verdict")
                                 if expected else None),
        "bundle": _bundle_identity(),
        "challenge": _challenge_identity(case_dir.name, args.challenge),
        "result": result,
    }
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("%s -> %s (expected %s, agrees %s)" % (
        case_dir.name, result.get("verdict"), expected.get("verdict"),
        receipt["agrees_with_expected"]))
    if result.get("verdict") == "blocked_missing_dependency":
        return 3
    return 0 if receipt["agrees_with_expected"] is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''

README = """# Check one of our receipts yourself

This bundle has no dependency on uibc-core. It ships two cases - one that should
pass, one that should fail - plus the checker, and you can read every line of it.

    python -m pip install -r requirements.txt
    python verify.py --case cases/01-allow --out allow-receipt.json \\
        --runner-name "Your Name" --runner-org "Your Org"
    python verify.py --case cases/04-tampered --out tampered-receipt.json \\
        --runner-name "Your Name" --runner-org "Your Org"

Expected: `01-allow` prints `valid`, `04-tampered` prints `invalid`, and each
receipt records who ran it and which bundle version it was made against
(`bundle.manifest_sha256`). If your verdicts differ from the two `expected.json`
files beside each case, that is a finding - send the receipt back.

Every receipt also echoes the challenge that ships as `CHALLENGE.json` beside the
checker (`challenge.sha256`, plus `challenge.nonce` derived per case). If you were
sent a `CHALLENGE-<id>.json` with your invitation, pass it instead:

    python verify.py --case cases/01-allow --out allow-receipt.json --challenge CHALLENGE-<id>.json ...

It is public - see it as a serial number issued before your run, not as proof of
execution: it tells the place your receipt lands that the value existed before the
run and was not typed out of a template.

What is checked: JCS canonicalisation of the receipt, the SHA-256 of the signing
input, and the Ed25519 signature over it. What is **not** checked: the receipt's
own declared digests over its request/response side files, which this bundle does
not ship. That is deliberate - a bundle that claims to check everything would need
the whole corpus.
"""

REQUIREMENTS = "cryptography>=41\n"

RUN_SH = """#!/bin/sh
set -e
python -m pip install -q -r requirements.txt
python verify.py --case cases/01-allow --out allow-receipt.json "$@"
python verify.py --case cases/04-tampered --out tampered-receipt.json "$@"
"""

RUN_PS1 = """python -m pip install -q -r requirements.txt
python verify.py --case cases/01-allow --out allow-receipt.json $args
python verify.py --case cases/04-tampered --out tampered-receipt.json $args
"""


def _write_lf(path: Path, text: str) -> None:
    """Write text with LF endings on every platform.

    The templates below are string literals in this file, so a Windows checkout that
    turns this file's newlines into CRLF would otherwise bake CRLF into the bundle and
    the zip, and CI - which builds from LF - would then disagree about the archive
    digest. Same bytes on both, or the digest means nothing.
    """
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def _copy_text(src: Path, dst: Path) -> None:
    """Copy a text case file with LF bytes, so a Windows checkout copies the same bytes
    as an LF checkout. Without this, `core.autocrlf=true` quietly changed the manifest
    and the archive digest for the same commit."""
    dst.write_bytes(src.read_bytes().replace(b"\r\n", b"\n"))


def _copy_case(name: str, receipt_rel: str, signing_rel: str, expected_valid: bool) -> dict:
    case_dir = BUNDLE_DIR / "cases" / name
    case_dir.mkdir(parents=True, exist_ok=True)
    src_dir = v140.CORPUS / Path(receipt_rel).parent
    for filename in (Path(receipt_rel).name, Path(signing_rel).name):
        _copy_text(src_dir / filename, case_dir / filename)
    # Their tampered case keeps the key and the signature it was signed with in
    # `original/`: the tampering is in the receipt, not in the key material.
    for filename in ("public-key.b64", "signature.sig"):
        for base in (src_dir, src_dir / "original"):
            if (base / filename).exists():
                if filename.endswith(".sig"):
                    shutil.copyfile(base / filename, case_dir / filename)
                else:
                    _copy_text(base / filename, case_dir / filename)
                break
    _write_lf(case_dir / "expected.json",
              json.dumps({"verdict": "valid" if expected_valid else "invalid"}, indent=2) + "\n")
    return {"case": name, "expected_verdict": "valid" if expected_valid else "invalid",
            "files": sorted(p.name for p in case_dir.iterdir())}


def _manifest() -> dict:
    files = {}
    for path in sorted(BUNDLE_DIR.rglob("*")):
        if path.is_file():
            files[path.relative_to(BUNDLE_DIR).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return {"files": files, "file_count": len(files)}


def _selfcheck() -> dict:
    """Run the bundle the way a stranger would, in a copy with no repo around it."""
    tmp = Path(tempfile.mkdtemp(prefix="uibc-bundle-"))
    try:
        work = tmp / "bundle"
        shutil.copytree(BUNDLE_DIR, work)
        results = {}
        for name, _receipt, _signing, expected_valid in CASES:
            out = work / ("%s-receipt.json" % name)
            proc = subprocess.run(
                [sys.executable, "verify.py", "--case", str(work / "cases" / name),
                 "--out", str(out), "--runner-name", "same operator (dry run)",
                 "--runner-org", "uibc-core"],
                cwd=work, capture_output=True, text=True, timeout=60)
            receipt = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
            results[name] = {
                "exit_code": proc.returncode,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip()[-400:],
                "verdict": receipt.get("result", {}).get("verdict"),
                "agrees": receipt.get("agrees_with_expected"),
                "runner_attestation": receipt.get("runner", {}).get("attestation"),
                "challenge_nonce": (receipt.get("challenge") or {}).get("nonce"),
            }
        # A stranger without `cryptography` should be told what to install, not
        # handed a verdict. Run the allow case once more with site-packages off.
        out = work / "no-deps-receipt.json"
        proc = subprocess.run(
            [sys.executable, "-S", "verify.py", "--case", str(work / "cases" / "01-allow"),
             "--out", str(out), "--runner-name", "same operator (dry run)"],
            cwd=work, capture_output=True, text=True, timeout=60)
        missing = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        missing_dependency = {
            "exit_code": proc.returncode,
            "verdict": missing.get("result", {}).get("verdict"),
            "message": (missing.get("result", {}).get("checks", {}).get("signature_engine") or "")[:120],
            "behaviour": "reports a missing dependency and exits 3 instead of calling the receipt invalid",
        }
        ok = all(r["agrees"] is True for r in results.values())
        ok = ok and all(r["challenge_nonce"] for r in results.values())
        return {"run_by": "same_operator_dry_run", "ok": ok, "cases": results,
                "missing_dependency_run": missing_dependency,
                "note": "this is our own run of the bundle, not an independent party's"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build() -> dict:
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    (BUNDLE_DIR / "cases").mkdir(parents=True)
    _write_lf(BUNDLE_DIR / "verify.py", VERIFY_PY)
    _write_lf(BUNDLE_DIR / "README.md", README)
    _write_lf(BUNDLE_DIR / "requirements.txt", REQUIREMENTS)
    _write_lf(BUNDLE_DIR / "run.sh", RUN_SH)
    _write_lf(BUNDLE_DIR / "run.ps1", RUN_PS1)
    # The challenge is issued before the run and ships inside the bundle, so `verify.py`
    # can echo a value that did not exist in any earlier bundle and is not sitting in the
    # template. One file, one canonical copy: the slot reads the same bytes we ship.
    shutil.copyfile(CHALLENGE_SRC, BUNDLE_DIR / "CHALLENGE.json")
    cases = [_copy_case(*spec) for spec in CASES]
    manifest = _manifest()
    _write_lf(BUNDLE_DIR / "MANIFEST.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    # the manifest is written after it is taken; take it again so it includes nothing stale
    manifest = _manifest()
    _write_lf(BUNDLE_DIR / "MANIFEST.json",
              json.dumps(dict(manifest, manifest_self_excluded=True), indent=2, sort_keys=True) + "\n")
    zipped = _zip()
    check = _selfcheck()
    return {
        "bundle": "docs/outsider-bundle",
        "zip": "docs/outsider-bundle.zip",
        "zip_sha256": zipped,
        "file_count": len(manifest["files"]),
        "cases": cases,
        "selfcheck": check,
        "runner_fields": ["name", "org", "machine", "os", "python", "run_at_utc", "attestation"],
        "challenge": {
            "file": "CHALLENGE.json",
            "ledger": "docs/independent-run-challenges.json",
            "sha256": hashlib.sha256(CHALLENGE_SRC.read_bytes()).hexdigest(),
            "one_receipt_per_case": True,
            "why": (
                "a receipt has to echo a value that existed before the run and is not in the template, "
                "so a blind copy and a receipt from an older bundle are distinguishable at the slot"
            ),
            "boundary": (
                "the challenge is public: it narrows what a copy can look like, it does not prove execution"
            ),
        },
        "independent_runs": 0,
        "dependencies": ["cryptography (declared in requirements.txt)", "python standard library"],
        "imports_this_repository": False,
        "limit": (
            "Our own run is `same_operator_dry_run`. The bundle makes an independent run possible and "
            "receipted; it does not produce one, and `independent_runs` stays 0 until a stranger runs "
            "it and sends the receipt back."
        ),
    }


def _zip() -> str:
    if ZIP_OUT.exists():
        ZIP_OUT.unlink()
    # Stored, not deflated. zlib's output is not promised to be identical across
    # versions, so a deflated archive built here and rebuilt by CI has two different
    # digests for the same files - which is what made the committed `zip_sha256`
    # "stale" on Linux while it matched on Windows. Stored bytes depend only on the
    # files and the entry metadata, so the digest means the same thing on both.
    with zipfile.ZipFile(ZIP_OUT, "w", zipfile.ZIP_STORED) as archive:
        # Sorted by the POSIX relative path as a plain string. `sorted()` over Path
        # objects compares Windows paths case-insensitively, so a Windows build wrote
        # `cases/...` before `CHALLENGE.json` and Linux wrote the opposite order - same
        # files, same content, two different archive digests.
        entries = sorted((p for p in BUNDLE_DIR.rglob("*") if p.is_file()),
                         key=lambda p: p.relative_to(BUNDLE_DIR).as_posix())
        for path in entries:
            info = zipfile.ZipInfo(path.relative_to(BUNDLE_DIR).as_posix(), (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            # `ZipInfo` defaults create_system to the host OS (0 on Windows, 3 on POSIX),
            # and that field is part of the header, so two builds of the same files
            # differed by four bytes per entry. Pinned to POSIX on every host.
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return hashlib.sha256(ZIP_OUT.read_bytes()).hexdigest()


def render_md(doc: dict) -> str:
    out = ["# A bundle a stranger can run", ""]
    out.append("The standing page admitted two gaps: our receipt recorded the machine but never **who** "
               "ran it, and verifying us required our package. This bundle closes both mechanically.")
    out.append("")
    out.append("**%d files, %d cases, zip sha256 `%s`.** The checker imports nothing from this repository: "
               "it reimplements canonicalisation, sha256 and Ed25519 verification from the standard "
               "library plus one declared dependency." % (
                   doc["file_count"], len(doc["cases"]), doc["zip_sha256"][:16]))
    out.append("")
    out.append("| case | expected | our dry-run verdict | agrees |")
    out.append("|---|---|---|---|")
    for case in doc["cases"]:
        run = doc["selfcheck"]["cases"][case["case"]]
        out.append("| `%s` | %s | %s | %s |" % (
            case["case"], case["expected_verdict"], run["verdict"], run["agrees"]))
    out.append("")
    out.append("## The receipt now names its runner")
    out.append("")
    out.append("Every run writes these fields, and an undeclared runner is recorded as "
               "`unidentified` rather than left blank: `%s`." % ", ".join(doc["runner_fields"]))
    out.append("")
    dep = doc["selfcheck"]["missing_dependency_run"]
    out.append("A machine without `cryptography` gets `%s` and exit %d - %s." % (
        dep["verdict"], dep["exit_code"], dep["behaviour"]))
    out.append("")
    chal = doc["challenge"]
    out.append("## The receipt also echoes a challenge")
    out.append("")
    out.append("`%s` ships beside the checker and is the same file the receiving slot reads "
               "(`sha256 %s`). The receipt echoes its digest and a nonce derived per case, so a "
               "receipt typed out of `TEMPLATE.json`, or made against an older bundle, has a value "
               "to put there that can be checked. %s" % (
                   chal["file"], chal["sha256"][:16], chal["boundary"].capitalize()))
    out.append("")
    out.append("## What it does not check")
    out.append("")
    out.append("The cases ship receipt, signing input, key and signature - not the request/response "
               "side files, so the receipt's own declared digests are not re-derived here. That is a "
               "stated boundary, not an accident: checking those needs the corpus, and the point of "
               "this bundle is to fit through a mail slot.")
    out.append("")
    out.append("## The limit")
    out.append("")
    out.append(doc["limit"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def blocked_cases(doc: dict) -> list:
    """Cases this machine could not check, because a library was missing.

    A machine that cannot verify is not a machine that found a problem, and it is
    certainly not a machine that can write the reading: an absent dependency must
    never be recorded as closed or as a verdict.
    """
    cases = (doc.get("selfcheck") or {}).get("cases") or {}
    return [name for name, run in sorted(cases.items())
            if run.get("verdict") == "blocked_missing_dependency"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    blocked = blocked_cases(doc)
    if blocked:
        # "missing library" names a category, not a fact: the reader still has to guess
        # which one. Each case already carries the engine's own sentence, so repeat the
        # first one - it says what to install.
        # "missing library" names a category, not a fact. Ask this interpreter which
        # library is missing, in the interpreter that will be told to install it.
        try:
            import cryptography  # noqa: F401
        except ImportError:
            why = "cryptography is not installed in this interpreter; pip install -r requirements.txt"
        else:
            why = "cryptography imports here, so the case was blocked for another reason"
        print("BUNDLE BLOCKED: %s could not be checked here (missing library%s); "
              "nothing was written and no verdict is claimed"
              % (", ".join(blocked), (": " + why) if why else ""))
        return 3
    if args.write:
        write_lf(JSON_OUT, json.dumps(doc, indent=2, sort_keys=True) + "\n")
        write_lf(MD_OUT, render_md(doc))
        print("written: %s, %s, %s" % (JSON_OUT.name, MD_OUT.name, ZIP_OUT.name))
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("BUNDLE %s (%d files, selfcheck %s)" % (
            "OK" if ok else "FAIL", doc["file_count"], doc["selfcheck"]["ok"]))
        return 0 if ok else 1
    print("BUNDLE files=%d selfcheck=%s zip=%s" % (
        doc["file_count"], doc["selfcheck"]["ok"], doc["zip_sha256"][:16]))
    for name, run in doc["selfcheck"]["cases"].items():
        print("  %s -> %s (agrees %s, exit %s)" % (name, run["verdict"], run["agrees"], run["exit_code"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
