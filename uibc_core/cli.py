"""uibc CLI (archive SS23): init / register / event / evidence / submit / verify / inspect."""

import argparse
import itertools
import json
import os
import shutil
import sys
import uuid
from datetime import datetime, timezone

import hashlib
from . import locking
from . import ed25519 as _ed
from .canonical import evidence_root, hash_file
from .signing import (ALGORITHM, ALGORITHM_ED25519, ed_generate_seed,
                      ed_key_id, ed_public_key, ed_seal_sign, generate_key,
                      key_id, seal_sign)
from .verify import exit_code as _exit_code, verify
from . import verify as verify_mod
from . import lifecycle
from . import did as did_mod
from . import SPEC_VERSION, VERIFIER_ID, __version__

REQUIRED = ["manifest.json", "identity.json", "lifecycle.json", "evidence/index.json"]


def _now() -> str:
    """The time a package records.

    A wall clock makes a package irreproducible: re-running the same commands
    produces different bytes, so nobody else can check the published corpus by
    rebuilding it. `SOURCE_DATE_EPOCH` (the reproducible-builds convention, in
    seconds) pins the clock instead. Unset, this is the ordinary wall clock and
    nothing about the format changes.
    """
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            stamp = datetime.fromtimestamp(int(epoch), timezone.utc)
        except (TypeError, ValueError, OSError) as exc:
            raise SystemExit(f"error: SOURCE_DATE_EPOCH={epoch!r} is not a unix timestamp: {exc}")
        return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_repro_counter = itertools.count()


def _uuid() -> str:
    """An identifier a rebuild reproduces.

    Unset `UIBC_REPRO_SEED`, this is uuid4, as it always was. Set, the nth id a
    process asks for is uuid5 of the seed and n - so a second run asking in the
    same order gets the same ids. They stay unique inside a package because the
    counter never repeats; what they stop being is unpredictable.
    """
    seed = os.environ.get("UIBC_REPRO_SEED")
    if not seed:
        return str(uuid.uuid4())
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "%s/%d" % (seed, next(_repro_counter))))


def _write(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def _read(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def cmd_init(args):
    pkg = os.path.abspath(args.path)
    if os.path.exists(pkg):
        sys.exit(f"error: {pkg} already exists")
    os.makedirs(os.path.join(pkg, "evidence", "files"), exist_ok=True)
    for f in REQUIRED:
        _write(os.path.join(pkg, f), {"_note": "TODO: run 'uibc register' / add evidence", "schema": SPEC_VERSION})
    _write(os.path.join(pkg, "evidence", "index.json"), {"entries": []})
    print(f"initialized package skeleton at {pkg}")
    print(f"next: uibc register {pkg} --agent-id <id> --owner <owner>")


MAX_AGENT_ID_LENGTH = 128

# Characters that make two different identifiers look the same, or take an
# identifier somewhere other than where it is displayed. Measured 2026-11-24
# (harness s07, G3): `register` accepted the empty string, a control character
# and a bidi override as agent ids, each of which then became the actor name in
# a signed lifecycle event.
_BIDI_CONTROLS = frozenset("\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
                           "\u2066\u2067\u2068\u2069\ufeff")


def agent_id_error(agent_id):
    """Return a reason the id is unusable, or None.

    An identifier is written into identity.json, manifest.json and the first
    lifecycle event, and it is what a verifier compares against. A value that is
    invisible, empty or renders as a different string is not a stricter check
    that is missing -- it is a different object being named.
    """
    if not isinstance(agent_id, str):
        return "agent id must be a string, got %r" % (type(agent_id).__name__,)
    if not agent_id:
        return "agent id must not be empty"
    if len(agent_id) > MAX_AGENT_ID_LENGTH:
        return "agent id is %d characters, limit is %d" % (len(agent_id), MAX_AGENT_ID_LENGTH)
    for ch in agent_id:
        if ord(ch) < 0x20 or ord(ch) == 0x7f:
            return "agent id contains a control character U+%04X" % ord(ch)
        if 0x7f < ord(ch) < 0xa0:
            return "agent id contains a control character U+%04X" % ord(ch)
        if ch in _BIDI_CONTROLS:
            return "agent id contains a bidirection control U+%04X" % ord(ch)
        if ch.isspace() and ch != " ":
            return "agent id contains whitespace U+%04X" % ord(ch)
    if agent_id != agent_id.strip() or "  " in agent_id:
        return "agent id has leading, trailing or repeated spaces"
    return None


def cmd_register(args):
    pkg = os.path.abspath(args.path)
    agent_id = args.agent_id
    reason = agent_id_error(agent_id)
    if reason:
        raise SystemExit("error: %s" % reason)
    now = _now()
    reg_event = {
        "event_id": _uuid(),
        "sequence_number": 0,      # v1.1: contiguous from 0; a gap is a
                                   # suppression indicator (GAR -08 6.2)
        "event_type": "REGISTER",
        "agent_id": agent_id,
        "timestamp": now,
        "actor": args.owner,
        "payload_hash": None,
        "previous_event": None,
        "signature": None,   # signing not ratified in v0.1
    }
    # A DID that cannot be independently resolved is worse than no DID at all:
    # it looks like a claim about control that nobody can check. Refuse at
    # write time rather than let a typo become a verification failure later.
    if getattr(args, "did", None):
        method, _ = did_mod.parse(args.did)
        from . import did_cn
        if method not in did_mod.SUPPORTED_METHODS and method not in did_cn.METHODS:
            raise SystemExit(
                "error: did:%s has no public resolution rule in this build "
                "(supported: %s)"
                % (method, ", ".join(
                    "did:" + m for m in did_mod.SUPPORTED_METHODS + did_cn.METHODS)))
        if method in did_cn.METHODS:
            lvl = did_cn.level(args.did)
            if lvl != "registry":
                raise SystemExit(
                    "error: did:%s is validated but publishes no resolution channel "
                    "we can re-run (%s), so binding an identity to it would prove "
                    "nothing a third party can check. Bind did:key / did:web, or one "
                    "of did:cn / did:ioa / did:cndid / did:cndomain with --did-endpoint"
                    % (method, did_cn.SPECS[method][1]))
            if not getattr(args, "did_endpoint", None):
                raise SystemExit(
                    "error: did:%s resolves through a registry; pass --did-endpoint "
                    "<registry base url> (spec: %s)"
                    % (method, did_cn.SPECS[method][1]))
            # Write-time proof: a DID we cannot resolve here is a claim, not a
            # binding. Resolve now, so a typo fails at register, not at verify.
            try:
                did_mod.resolve(args.did, endpoint=args.did_endpoint)
            except (did_mod.DIDError, OSError, ValueError) as exc:
                raise SystemExit("error: cannot resolve %s: %s" % (args.did, exc))
    ident = {
        "schema": SPEC_VERSION,
        "agent_id": agent_id,
        "agent_type": args.agent_type,
        "owner": args.owner,
        "created_at": now,
        "status": "REGISTERED",
        "version": args.version,
    }
    # v1.1 optional fields, only written when supplied, so older packages
    # stay readable and unchanged.
    for field in ("principal_type", "logical_agent_id", "run_id", "key_custody",
                  "did"):
        value = getattr(args, field, None)
        if value:
            ident[field] = value
    # The manifest is what S2 and S5 read. `register` used to write only
    # identity and lifecycle, so a freshly built package verified S2=FAIL and
    # S5=FAIL while printing "registered agent ..." -- measured, and hidden by
    # every test that ran against a finished fixture. Write it here, under the
    # package lock, with the root the empty index actually has.
    with locking.package_lock(pkg):
        index = _read(os.path.join(pkg, "evidence", "index.json"))
        entries = index["entries"] if isinstance(index, dict) else index
        content_hashes = [e["content_hash"] for e in entries]
        manifest = {
            "schema": SPEC_VERSION,
            "agent_id": agent_id,
            "agent_version": args.version,
            "created_at": now,
            "evidence_count": len(entries),
            "evidence_root": evidence_root(content_hashes),
            "status": "REGISTERED",
        }
        _write(os.path.join(pkg, "identity.json"), ident)
        _write(os.path.join(pkg, "lifecycle.json"), {"schema": SPEC_VERSION, "events": [reg_event]})
        locking.atomic_write_json(os.path.join(pkg, "manifest.json"), manifest)
    print(f"registered agent '{agent_id}' (owner: {args.owner}) at {now}")


def cmd_event(args):
    pkg = os.path.abspath(args.path)
    lc = _read(os.path.join(pkg, "lifecycle.json"))
    events = lc["events"]
    # v1.1: default the actor to the identity owner instead of the literal
    # string "owner" - the verifier now checks actors against the recorded
    # principal set (L10), so a meaningless placeholder would be rejected.
    actor = args.actor
    if actor is None:
        identity = _read(os.path.join(pkg, "identity.json"))
        actor = identity.get("owner") or events[0].get("agent_id")
    events.append({
        "event_id": _uuid(),
        "sequence_number": len(events),
        "event_type": args.type,
        "agent_id": events[0]["agent_id"],
        "timestamp": _now(),
        "actor": actor,
        "payload_hash": None,
        "previous_event": events[-1]["event_id"],
        "signature": None,
    })
    _write(os.path.join(pkg, "lifecycle.json"), lc)
    print(f"appended event {args.type} ({events[-1]['event_id']})")


def cmd_evidence(args):
    pkg = os.path.abspath(args.path)
    src = os.path.abspath(args.file)
    if not os.path.isfile(src):
        sys.exit(f"error: file not found: {src}")
    # Read, copy, append and write as one critical section. Without this,
    # two concurrent records both read the same index and the later write
    # silently discards the earlier entry -- measured: 200 calls, 28 entries,
    # 69 decode errors, package no longer verifies. See docs/CONCURRENCY.md.
    with locking.package_lock(pkg):
        idx = _read(os.path.join(pkg, "evidence", "index.json"))
        entries = idx["entries"] if isinstance(idx, dict) else idx
        fname = os.path.basename(src)
        rel = os.path.join("files", fname)
        dst = os.path.join(pkg, "evidence", rel)
        while os.path.exists(dst):
            fname = f"{_uuid()[:8]}_{fname}"
            rel = os.path.join("files", fname)
            dst = os.path.join(pkg, "evidence", rel)
        shutil.copy2(src, dst)
        entries.append({
            "evidence_id": _uuid(),
            "type": args.type,
            "path": rel.replace("\\", "/"),
            "content_hash": hash_file(dst),
            "created_at": _now(),
            "media_type": args.media_type,
            "note": args.note or "",
        })
        if isinstance(idx, dict):
            idx["entries"] = entries
            locking.atomic_write_json(os.path.join(pkg, "evidence", "index.json"), idx)
        else:
            locking.atomic_write_json(os.path.join(pkg, "evidence", "index.json"), entries)
    print(f"evidence added: {args.type} {rel} (hash recorded)")


def _load_key(path):
    """Load a seal key from a hex text file (owner secret, never in package)."""
    if not os.path.isfile(path):
        sys.exit(f"error: key file not found: {path}")
    with open(path, "r", encoding="ascii") as f:
        raw = f.read().strip()
    try:
        return bytes.fromhex(raw)
    except ValueError:
        sys.exit(f"error: key file is not 64-char hex: {path}")


def _load_seal_key(path):
    """Load a seal key file: ("hmac", key) or ("ed25519", seed).

    HMAC files are the v0.2 bare 64-hex format; Ed25519 files start with
    "ed25519:" followed by the 64-hex seed (uibc keygen --ed25519).
    """
    if not os.path.isfile(path):
        sys.exit(f"error: key file not found: {path}")
    with open(path, "r", encoding="ascii") as f:
        raw = f.read().strip()
    if raw.startswith("ed25519:"):
        try:
            seed = bytes.fromhex(raw[len("ed25519:"):].strip())
        except ValueError:
            sys.exit(f"error: Ed25519 key file is not valid hex: {path}")
        if len(seed) != 32:
            sys.exit(f"error: Ed25519 seed must be 32 bytes: {path}")
        return "ed25519", seed
    return "hmac", _load_key(path)


def _pubkey_from_did(value, endpoint=None):
    """Resolve a DID to the Ed25519 key it publishes.

    This is the point of binding to a DID: the verifier checks the seal against
    the key the *DID* names, instead of being handed a key out of band and
    asked to trust whoever handed it over. `endpoint` is the registry base URL
    for the China-registry methods; it has no default on purpose.
    """
    try:
        public_key, _kid = did_mod.resolve_ed25519_key(value, endpoint=endpoint)
    except (did_mod.DIDError, OSError, ValueError) as exc:
        sys.exit("error: cannot resolve %s: %s" % (value, exc))
    return public_key


def _load_pubkey(path):
    """Load a pinned Ed25519 public key file (bare 64-hex of the key)."""
    if not os.path.isfile(path):
        sys.exit(f"error: pubkey file not found: {path}")
    with open(path, "r", encoding="ascii") as f:
        raw = f.read().strip()
    try:
        pub = bytes.fromhex(raw)
    except ValueError:
        sys.exit(f"error: pubkey file is not hex: {path}")
    if len(pub) != 32:
        sys.exit(f"error: Ed25519 public key must be 32 bytes: {path}")
    return pub


def cmd_keygen(args):
    out = os.path.abspath(args.out)
    if os.path.exists(out):
        sys.exit(f"error: {out} already exists (refusing to overwrite a key)")
    if getattr(args, "ed25519", False):
        seed = ed_generate_seed()
        with open(out, "w", encoding="ascii") as f:
            f.write("ed25519:" + seed.hex())
        pub = ed_public_key(seed)
        with open(out + ".pub", "w", encoding="ascii") as f:
            f.write(pub.hex())
        print(f"Ed25519 seal key written to {out}")
        print(f"public key written to {out}.pub")
        print(f"key_id (of the public key, safe to share): {ed_key_id(pub)}")
        print("keep the seed file secret - anyone holding it can sign as you; "
              "the .pub file is for verifiers and is safe to publish")
        return
    key = generate_key()
    with open(out, "w", encoding="ascii") as f:
        f.write(key.hex())
    print(f"seal key written to {out}")
    print(f"key_id (public, safe to share): {key_id(key)}")
    print("keep this file secret - anyone holding it can sign packages as you")


def cmd_submit(args):
    pkg = os.path.abspath(args.path)
    identity = _read(os.path.join(pkg, "identity.json"))
    if "_note" in identity and identity.get("agent_id") is None:
        sys.exit("error: package not registered yet. run: "
                 f"uibc register {args.path} --agent-id <id> --owner <owner>")
    idx = _read(os.path.join(pkg, "evidence", "index.json"))
    hashes = []
    for e in idx["entries"]:
        hashes.append(hash_file(os.path.join(pkg, "evidence", e["path"])))
    from .canonical import (checkpoint_head, evidence_root, index_metadata_digest,
                       lifecycle_head)
    root = evidence_root(hashes)
    manifest = {
        "schema": SPEC_VERSION,
        "agent_id": identity["agent_id"],
        "agent_version": identity.get("version"),
        "created_at": _now(),
        "evidence_count": len(idx["entries"]),
        "evidence_root": root,
        "status": "SUBMITTED",
    }
    # v1.1: optional policy identity. Maps to noa-00's reserved policyHash and
    # to GAR -08's cap_profile_hash, so one field serves both alignments.
    if getattr(args, "policy_hash", None):
        manifest["policy_hash"] = args.policy_hash
    # v1.1: bind the evidence INDEX METADATA, not just the file contents.
    # Without this, an entry's type/note/action_digest could be rewritten while
    # every content hash still matched and every check still passed (the gap
    # this repo's own mutation benchmark missed until M19 was added).
    manifest["evidence_index_digest"] = index_metadata_digest(idx)
    # v1.1: head commitment over the lifecycle log, so a silently shortened log
    # is visible even when the package is unsigned, and so a verifier can pin
    # the head out-of-band to catch whole-package rollback (check S9).
    lc_events = _read(os.path.join(pkg, "lifecycle.json")).get("events", [])
    lc_head = lifecycle_head(lc_events)
    manifest["lifecycle_head"] = lc_head
    manifest["checkpoint_head"] = checkpoint_head(
        lc_head, root, manifest["evidence_index_digest"], len(idx["entries"]))
    # Version floor (VERSIONING.md section 8): record the minimum verifier
    # version able to judge everything this builder wrote. Without it a consumer
    # cannot tell whether the PASS it just received came from a verifier that
    # could see all the fields in the package - 0.3.3 certified a key_custody
    # claim it never read (MIGRATION-RESULTS.md, M2c).
    from . import __version__ as _builder_version
    manifest["min_verifier_version"] = _builder_version
    # Format v2 declares what v1 left implicit: from v2 on, everything under
    # evidence/ is either promised by evidence/index.json or structural by the
    # format, and anything else fails S1 by default. v1 packages (no field) keep
    # the note-plus-warning behaviour, so a package sealed before this change is
    # judged by the rules that were in force when it was sealed. The number is
    # positive evidence from the producer, not a floor the verifier infers: a
    # verifier that guessed "this looks v2" would be tightening somebody else's
    # package on its own initiative (ERM family M06).
    manifest["format_version"] = 2
    # Optional: carry the verifier inside the package, so an archive can be
    # checked with nothing but Python - parity with AIVS, which ships verify.py
    # in the bundle. The builder records path + hash; verify.py binds it in S1,
    # so an embedded verifier cannot be swapped for one that always says PASS.
    embedded_src = getattr(args, "embed_verifier", None)
    if embedded_src:
        src = os.path.abspath(embedded_src)
        if not os.path.isfile(src):
            sys.exit(f"error: embedded verifier not found: {embedded_src}")
        dst_dir = os.path.join(pkg, "verify")
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, "uibc_verify.py")
        shutil.copyfile(src, dst)
        manifest["embedded_verifier"] = {
            "path": "verify/uibc_verify.py",
            "sha256": hash_file(dst),
            "built_by_verifier_version": _builder_version,
            "note": "outside the evidence root; hash-bound by check S1",
        }
    _write(os.path.join(pkg, "manifest.json"), manifest)
    msg = f"submission sealed: agent={identity['agent_id']} evidence={len(idx['entries'])} root={root}"
    if getattr(args, "key", None):
        kind, secret = _load_seal_key(args.key)
        sig_dir = os.path.join(pkg, "signatures")
        os.makedirs(sig_dir, exist_ok=True)
        # v1.1: fold the lifecycle log into the signed payload so event
        # timestamps / actors / appended events cannot be rewritten without
        # breaking the seal (see tools/mutation_benchmark.py).
        lc_path = os.path.join(pkg, "lifecycle.json")
        lifecycle_payload = _read(lc_path) if os.path.isfile(lc_path) else None
        signed_label = ("identity+manifest+lifecycle" if lifecycle_payload is not None
                        else "identity+manifest")
        if kind == "ed25519":
            sig, pub_b64 = ed_seal_sign(secret, identity, manifest, lifecycle_payload)
            pub = ed_public_key(secret)
            _write(os.path.join(sig_dir, "seal.json"), {
                "schema": SPEC_VERSION,
                "algorithm": ALGORITHM_ED25519,
                "key_id": ed_key_id(pub),
                "public_key": pub_b64,
                "signed": signed_label,
                "signature": sig,
                "created_at": _now(),
            })
            msg += " | Ed25519 seal signed (key_id %s...; third-party verifiable)" % ed_key_id(pub)[:16]
        else:
            _write(os.path.join(sig_dir, "seal.json"), {
                "schema": SPEC_VERSION,
                "algorithm": ALGORITHM,
                "key_id": key_id(secret),
                "signed": signed_label,
                "signature": seal_sign(secret, identity, manifest, lifecycle_payload),
                "created_at": _now(),
            })
            msg += " | seal signed (key_id %s...)" % key_id(secret)[:16]
    print(msg)


def cmd_demo(args):
    """One-command end-to-end demo (v0.3): build -> public seal -> a stranger
    verifies -> tamper -> catch -> forge-and-reseal -> pinning catches it."""
    import tempfile
    from .verify import verify as _verify

    base = tempfile.mkdtemp(prefix="uibc-demo-")
    pkg = os.path.join(base, "demo")
    key_file = os.path.join(base, "owner.key")

    def _step(n, text):
        print(f"[{n}/8] {text}")

    _step(1, "init package")
    cmd_init(type("A", (), {"path": pkg})())
    _step(2, "register agent (Registry)")
    cmd_register(type("A", (), {"path": pkg, "agent_id": "demo-agent",
                                "owner": "alice", "agent_type": "software-agent",
                                "version": "0.1.0"})())
    ev = os.path.join(base, "report.txt")
    with open(ev, "w", encoding="utf-8", newline="\n") as f:
        f.write("demo evidence: agent action log\n")
    _step(3, "add evidence (Evidence)")
    cmd_evidence(type("A", (), {"path": pkg, "type": "ACTION", "file": ev,
                                "media_type": "text/plain", "note": ""})())
    _step(4, "generate an Ed25519 seal key + seal the package (Gates)")
    cmd_keygen(type("A", (), {"out": key_file, "ed25519": True})())
    cmd_submit(type("A", (), {"path": pkg, "key": key_file})())
    _step(5, "a STRANGER verifies - no key, no permission, public seal only")
    r = _verify(pkg)
    print(f"     -> result: {r['result']} (expected PASS; assurance: {r['assurance']})")
    _step(6, "tamper with the evidence behind the owner's back")
    # Tamper a COPY. Until 2026-12-08 this mutated the package itself, and the
    # demo then closed by telling the reader to verify that same package "(no key
    # needed - the seal is public)". A reader who did so got exit 1 and
    # "Violations were detected" -- correct output about the wrong artefact, on
    # the five-minute path, with nothing to explain it. The lesson needs a
    # tampered package to demonstrate; the closing hint needs a pristine one.
    tampered = os.path.join(base, "tampered")
    shutil.copytree(pkg, tampered)
    ev_files = os.path.join(tampered, "evidence", "files")
    with open(os.path.join(ev_files, os.listdir(ev_files)[0]), "a",
              encoding="utf-8", newline="\n") as f:
        f.write("forged line added by attacker\n")
    r = _verify(tampered)
    print(f"     -> result: {r['result']} (expected FAIL: tampered content)")
    _step(7, "stronger attack: recompute every hash and re-seal with the "
             "attacker's OWN key, then verify unpinned")
    forge = os.path.join(base, "forged")
    shutil.copytree(tampered, forge)
    idx = _read(os.path.join(forge, "evidence", "index.json"))
    for e in idx["entries"]:
        e["content_hash"] = hash_file(os.path.join(forge, "evidence", e["path"]))
    _write(os.path.join(forge, "evidence", "index.json"), idx)
    from .canonical import (evidence_root)
    man = _read(os.path.join(forge, "manifest.json"))
    man["evidence_root"] = evidence_root([e["content_hash"] for e in idx["entries"]])
    _write(os.path.join(forge, "manifest.json"), man)
    atk_key = os.path.join(base, "attacker.key")
    cmd_keygen(type("A", (), {"out": atk_key, "ed25519": True})())
    cmd_submit(type("A", (), {"path": forge, "key": atk_key})())
    r = _verify(forge)
    print(f"     -> result: {r['result']} (the attacker's seal is valid against the "
          "attacker's key - a substituted key verifies against itself)")
    _step(8, "verify the same package PINNED to the owner's public key")
    r = _verify(forge, pubkey=_load_pubkey(key_file + ".pub"))
    print(f"     -> result: {r['result']} (expected FAIL: key substitution caught "
          "by pinning - publish your .pub where verifiers can pin it)")
    print("Three directories, and what each one should tell you:")
    print("  PASS  python -m uibc_core.cli verify " + pkg
          + "   (pristine, no key needed - the seal is public)")
    print("  FAIL  python -m uibc_core.cli verify " + tampered
          + "   (a line was appended behind the owner's back)")
    print("  FAIL  python -m uibc_core.cli verify " + forge
          + " --pubkey " + key_file + ".pub"
          + "   (key substitution, caught only because the .pub is pinned)")


def cmd_cert_issue(args):
    from .certificate import issue_certificate
    pkg = os.path.abspath(args.path)
    key = _load_key(args.key)
    identity = _read(os.path.join(pkg, "identity.json"))
    manifest = _read(os.path.join(pkg, "manifest.json"))
    expires_at = None
    if args.expires_days:
        import datetime
        expires_at = (datetime.datetime.now(datetime.timezone.utc)
                      + datetime.timedelta(days=args.expires_days))\
            .strftime("%Y-%m-%dT%H:%M:%SZ")
    cert = issue_certificate(key, identity, manifest, expires_at=expires_at)
    out = os.path.abspath(args.out) if args.out else pkg + ".cert.json"
    if os.path.exists(out):
        sys.exit(f"error: {out} already exists (refusing to overwrite a certificate)")
    _write(out, cert)
    print(f"certificate issued: {cert['certificate_id']} "
          f"subject={cert['subject_agent']} root={cert['evidence_root'][:16]}...")
    print(f"written to {out}")


def cmd_cert_verify(args):
    from .certificate import verify_certificate
    key = _load_key(args.key)
    cert = _read(os.path.abspath(args.cert))
    pkg = os.path.abspath(args.package) if args.package else None
    report = verify_certificate(key, cert, package_dir=pkg)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # Same table as `verify`: a certificate verdict is a verdict, and two
    # expressions for one number is how they drifted apart in the first place.
    sys.exit(_exit_code(report))


def cmd_revoke(args):
    """Write a signed revocation.json.

    The point of signing this file is to let somebody who never held the owner's
    secret decide whether the owner really voided the package. With an Ed25519
    seed the revocation is verifiable by any third party who has the public key;
    with an HMAC key only the owner can check it, and the gate will HOLD for
    everybody else - so the file says which one it is, and so does the gate.
    """
    import base64
    import hashlib
    import hmac
    import json
    import time as _time

    from .gate import _canonical_sig_payload

    pkg = os.path.abspath(args.path)
    man_path = os.path.join(pkg, "manifest.json")
    if not os.path.isfile(man_path):
        sys.exit(f"error: manifest.json not found in {pkg}")
    with open(man_path, encoding="utf-8") as f:
        manifest = json.load(f)
    root = manifest.get("evidence_root")
    if not root:
        sys.exit("error: manifest has no evidence_root; nothing to revoke")

    kind, secret = _load_seal_key(args.key)
    body = {
        "revocation_id": args.id or ("r-" + hashlib.sha256(
            (root + _time.strftime("%Y%m%d%H%M%S", _time.gmtime())).encode()
        ).hexdigest()[:16]),
        "target_root": root,
        "reason_code": args.reason_code,
        "revoked_at": _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime()),
    }
    # Everything except `signature` is signed - including algorithm and key_id.
    # Signing a subset and adding fields afterwards is how a valid signature
    # ends up failing verification (measured: first implementation signed only
    # the four base fields and the gate, which strips only `signature`, could
    # not reproduce the bytes).
    if kind == "ed25519":
        body["algorithm"] = "Ed25519"
        body["key_id"] = ed_key_id(_ed.publickey(secret))
        payload = _canonical_sig_payload(body)
        body["signature"] = base64.b64encode(_ed.sign(secret, payload)).decode("ascii")
    else:
        body["algorithm"] = "HMAC-SHA256"
        body["key_id"] = key_id(secret)
        payload = _canonical_sig_payload(body)
        body["signature"] = base64.b64encode(
            hmac.new(secret, payload, hashlib.sha256).digest()).decode("ascii")

    out = os.path.abspath(args.out)
    if os.path.exists(out):
        sys.exit(f"error: {out} already exists (refusing to overwrite a revocation)")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(body, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"written": out, "algorithm": body["algorithm"],
                      "target_root": root, "revocation_id": body["revocation_id"],
                      "key_id": body["key_id"]}, indent=2))


def cmd_gate(args):
    from .gate import gate
    pkg = os.path.abspath(args.path)
    if not os.path.isdir(pkg):
        sys.exit(f"error: package dir not found: {pkg}")
    key = _load_key(args.key) if args.key else None
    pubkey = _load_pubkey(args.pubkey) if getattr(args, "pubkey", None) else None
    if getattr(args, "did", None):
        if pubkey is not None:
            sys.exit("error: --did and --pubkey both pin a key; pass one of them")
        pubkey = _pubkey_from_did(args.did, getattr(args, "did_endpoint", None))
    report = gate(pkg, key=key, pubkey=pubkey,
                  revocation_path=args.revocation, dispute_path=args.dispute,
                  require_revocation_coverage=getattr(
                      args, "require_revocation_coverage", False),
                  coverage_path=getattr(args, "coverage", None),
                  coverage_max_age_s=getattr(args, "coverage_max_age", None),
                  coverage_state_path=getattr(args, "coverage_state", None),
                  coverage_url=getattr(args, "coverage_url", None),
                  coverage_channel_timeout_s=getattr(
                      args, "coverage_channel_timeout", None))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(report["exit_code"])


def cmd_revocation_digest(args):
    """Print the canonical body digest a decision receipt pins.

    A reader handed `revocation.json` can recompute this with the same command
    the receipt was written with - one canonicalization, called by the signer,
    the gate and the reader, instead of three copies that drift apart (#319).
    """
    from .gate import revocation_body_sha256
    path = os.path.abspath(args.file)
    if not os.path.isfile(path):
        sys.exit(f"error: revocation file not found: {path}")
    with open(path, encoding="utf-8") as f:
        body = json.load(f)
    out = {k: body.get(k) for k in
           ("revocation_id", "target_root", "reason_code", "revoked_at",
            "algorithm", "key_id")}
    out["body_sha256"] = revocation_body_sha256(body)
    print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True))


REPORT_FORMAT = "uibc-verify-report/1"


def _now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _failed_checks(report):
    return sorted({str(c.get("id")) for c in (report or {}).get("checks", [])
                   if str(c.get("result", "")).upper() == "FAIL"})


def _report_line(vector, report, exit_code, error=None):
    """One line per package, in a shape another harness can read.

    Section 3.6 of the draft keeps the verdict and the checks apart, so the line
    carries both: a consumer that only wants pass/fail reads `result`, and a
    consumer that wants to know *why* reads `checks_failed`. The verifier identity
    travels with every line, because a report whose producer is not named is a
    claim without a claimant.
    """
    line = {
        "format": REPORT_FORMAT,
        "vector": vector,
        "result": (report or {}).get("result") if error is None else "ERROR",
        "checks_failed": [] if error else _failed_checks(report),
        # Our identity is known even when the package is not: an ERROR line that
        # does not name the verifier reads as an anonymous complaint.
        "verifier_id": (report or {}).get("verifier_id") or VERIFIER_ID,
        "verifier_version": (report or {}).get("verifier_version") or __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


LOW_RESOURCE_DEFAULT_MB = 32


def _ceiling_guard(ceiling_mb):
    """Enforce a memory ceiling, and refuse to answer rather than die mid-way.

    The alternative to a ceiling is not "no limit" - it is the operating system
    killing the process at a point nobody chose, leaving a half-written report
    that reads like a package nobody judged. A verifier that runs out of memory
    on a large evidence file is a verifier whose answers depend on how big the
    evidence is, which is the one property a judge may not have.
    """
    import tracemalloc
    owed = not tracemalloc.is_tracing()   # a host process may already be tracing
    if owed:
        tracemalloc.start()

    def finish(where):
        peak = tracemalloc.get_traced_memory()[1]
        if owed:
            tracemalloc.stop()
        mb = peak / 1e6
        print("low-resource: %s peak %.1f MB of Python allocations, ceiling %d MB"
              % (where, mb, ceiling_mb), file=sys.stderr)
        if mb > ceiling_mb:
            print("error: RESOURCE ceiling %d MB exceeded at %.1f MB: refusing to "
                  "report a verdict this machine could not afford"
                  % (ceiling_mb, mb), file=sys.stderr)
            sys.exit(7)
    return finish


def _append_line(path, line):
    # Append, never rewrite: a harness that runs many packages must be able to
    # collect them in one file, and a line already written must not be lost when
    # a later package fails. Explicit newline so the file does not change shape
    # depending on the operating system that produced it.
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")


def cmd_verify(args):
    pkg = os.path.abspath(args.path)
    rpt = getattr(args, "report", None)
    vid = getattr(args, "vector_id", None) or os.path.basename(pkg) or pkg
    ceiling = getattr(args, "low_resource", None)
    guard = _ceiling_guard(ceiling) if ceiling else None

    def _report_and_exit(code, report=None, error=None):
        # A caller that asked for a report gets a line even when we could not
        # read the input. "No line" is the one answer a harness cannot tell
        # apart from "this vector was silently dropped" - and it is exactly what
        # a foreign rail reported as external-output-absent when it handed us
        # single-statement vectors instead of package directories.
        if rpt:
            _append_line(rpt, _report_line(vid, report, code, error=error))
        sys.exit(code)

    if not os.path.isdir(pkg):
        # 3, not 2. A harness that hands us a list of vectors needs a line per
        # vector, and "I could not read this one" is not "this one contradicts
        # itself"; a missing path is exactly the case where a human should look.
        # docs/EXIT-CODES.md §三 records why this departs from the table's
        # "path does not exist -> INVALID_INPUT" line.
        print(f"error: package dir not found: {pkg}", file=sys.stderr)
        _report_and_exit(3, error="package dir not found: %s" % pkg)
    key = _load_key(args.key) if args.key else None
    pubkey = _load_pubkey(args.pubkey) if getattr(args, "pubkey", None) else None
    # A DID pins the key as a file would -- but the key travels with the DID
    # rather than with the message, so a third party needs nothing from us.
    if getattr(args, "did", None):
        if pubkey is not None:
            sys.exit("error: --did and --pubkey both pin a key; pass one of them")
        pubkey = _pubkey_from_did(args.did, getattr(args, "did_endpoint", None))
    try:
        report = verify(pkg, key=key, pubkey=pubkey,
                        expect_head=getattr(args, "expect_head", None),
                        strict=getattr(args, "strict", False),
                        state_file=getattr(args, "state_file", None))
    except SystemExit:
        raise
    except Exception as exc:                        # a package we cannot even read
        print(f"error: {exc}", file=sys.stderr)
        _report_and_exit(3, error=exc)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # Warnings are not failures, so they must not go into stdout and confuse a
    # parser -- but a PASS that ignored unjudged files must be visible to a
    # human reading the console. A machine caller gates on report["warnings"].
    for w in report.get("warnings", []):
        print(f"warning [{w['code']}]: {w['detail']}", file=sys.stderr)
    # The number comes from one table (verify.EXIT_FOR_RESULT), not from
    # `0 if PASS else 1`: that expression reported a sound-but-unsigned package
    # (INCONCLUSIVE) as a violation, which is the misreading docs/EXIT-CODES.md
    # was written to end (measured 2026-12-09 on fixtures/clean.uibc).
    code = _exit_code(report)
    if rpt:
        _append_line(rpt, _report_line(vid, report, code))
    if guard:
        guard("verify %s" % vid)
    sys.exit(code)


def cmd_verify_dir(args):
    """Verify every immediate subdirectory, one report line per package.

    This is the shape a foreign harness needs: it hands over a directory whose
    children are its own vectors and gets back one line per vector, each naming
    the verifier that judged it. Nothing here assumes our case names.

    An empty directory is not a success: it exits 3 and writes no report, because
    "no packages were judged" must never read the same as "all packages passed".
    """
    root = os.path.abspath(args.dir)
    guard = (_ceiling_guard(args.low_resource)
             if getattr(args, "low_resource", None) else None)
    if not os.path.isdir(root):
        sys.exit(f"error: directory not found: {root}")
    names = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))
    if not names:
        print(f"error: no packages under {root}", file=sys.stderr)
        sys.exit(3)
    key = _load_key(args.key) if getattr(args, "key", None) else None
    pubkey = _load_pubkey(args.pubkey) if getattr(args, "pubkey", None) else None
    failed = []
    unresolved = []
    not_a_package = []
    judged = 0
    for name in names:
        pkg = os.path.join(root, name)
        # A child that is not a UIBC package was never judged, so it must not be
        # scored. Reporting it as FAIL turns "we do not read this format" into
        # "this evidence failed", which is the one miscount a differential rail
        # cannot recover from: a dashboard reading the totals sees a failure rate
        # where the truth is a format gate. ERROR/exit 3 is that gate.
        if not os.path.exists(os.path.join(pkg, "manifest.json")):
            exc = "not-a-package: no manifest.json in %s" % name
            line = _report_line(name, None, 3, error=exc)
            if getattr(args, "report", None):
                _append_line(args.report, line)
            not_a_package.append(name)
            print(f"{name}: ERROR {exc}", file=sys.stderr)
            continue
        judged += 1
        try:
            report = verify(pkg, key=key, pubkey=pubkey,
                            strict=getattr(args, "strict", False))
        except Exception as exc:                      # a package we cannot even read
            line = _report_line(name, None, 3, error=exc)
            if getattr(args, "report", None):
                _append_line(args.report, line)
            failed.append(name)
            print(f"{name}: ERROR {str(exc)[:120]}", file=sys.stderr)
            continue
        code = _exit_code(report)
        if getattr(args, "report", None):
            _append_line(args.report, _report_line(name, report, code))
        if code == 1:
            failed.append(name)
            print(f"{name}: {report.get('result_label', report['result'])} "
                  f"failed {_failed_checks(report)}",
                  file=sys.stderr)
        elif code != 0:
            # Not a pass and not a violation: the package is sound as far as this
            # verifier could see, but something was not judged. Counting it as a
            # failure makes a format gate read as a 100% failure rate.
            unresolved.append("%s (%s)" % (name, report.get("result_label",
                                                           report["result"])))
            print(f"{name}: {report.get('result_label', report['result'])} "
                  f"not resolved", file=sys.stderr)
    print(f"{judged - len(failed) - len(unresolved)}/{judged} packages PASS")
    if unresolved:
        print("not resolved: %d package(s) failed no check and were not judged "
              "complete (%s); exit 3, not 1" % (len(unresolved), ", ".join(unresolved)),
              file=sys.stderr)
    if not_a_package:
        print("not checked: %d child(ren) carry no manifest.json (%s)"
              % (len(not_a_package), ", ".join(not_a_package)), file=sys.stderr)
    if judged == 0:
        sys.exit(3)                      # nothing judged is not a pass
    if failed:
        sys.exit(1)
    if guard:
        guard("verify-dir %d package(s)" % judged)
    sys.exit(3 if unresolved else 0)



COSE_REPORT_FORMAT = "uibc-scitt-cose-report/1"


def _cose_report_line(vector_id, verdict, codes, notes, exit_code, conforms=None):
    """One line per SCITT/COSE vector, in a shape a foreign harness can read.

    Deliberately not the package report shape: `checks_failed` there is a list
    of S-ids, and this profile refuses on named faults (an inclusion proof that
    is absent, an algorithm that is deprecated) that no S-number describes. The
    line says what a verifier decided and why, and leaves any score to the
    harness that asked for it.
    """
    line = {
        "format": COSE_REPORT_FORMAT,
        "vector": vector_id,
        "verdict": verdict,
        "codes": sorted(set(codes)),
        "notes": list(notes),
        "conforms_to_expected": conforms,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    return line


def _expected_conforms(expected, verdict, codes):
    """Does this verdict conform to a corpus member's declared answer?

    An accept member pins `valid`; a reject member pins `invalid` plus the code
    it carries; an indeterminate member pins readings, any one of which
    conforms, and those readings are not the words "valid"/"invalid" but
    statements about what a verifier does (e.g. "receipt-not-of-inclusion").
    Every reading other than `valid` is read as a refusal under another name,
    because that is what the corpus means by them.
    """
    if not isinstance(expected, dict):
        return None
    verdict_expected = expected.get("verdict")
    if verdict_expected == "valid":
        return verdict == "valid"
    if verdict_expected == "invalid":
        if verdict != "invalid":
            return False
        wanted = expected.get("codes") or []
        return bool(set(wanted) & set(codes)) if wanted else True
    readings = expected.get("readings")
    if isinstance(readings, dict) and readings:
        accepts = [r for r in readings.values() if r == "valid"]
        refuses = [r for r in readings.values() if r != "valid"]
        if verdict == "valid":
            return bool(accepts)
        return bool(refuses)
    return None


MCP_AUTHZ_REPORT_FORMAT = "uibc-mcp-authz-report/1"


def _mcp_authz_line(member, verdict, codes, exit_code, error=None):
    """One report line for an MCP authorization observation.

    The verdict travels with the codes that produced it, because a verdict
    without findings is an opinion: a consumer comparing two verifiers has to be
    able to line up finding by finding.
    """
    line = {
        "format": MCP_AUTHZ_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if verdict == "valid" else "FAIL"),
        "verdict": None if error else verdict,
        "codes": [] if error else list(codes),
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_mcp_authz(args):
    """Judge MCP authorization observations under mcp-authz-observation/v1.

      * `--file F` judges one observation and prints, as its last stdout line,
        the object the corpus harness reads: {"verdict", "codes"}.
      * `--dir D` judges a corpus and compares every verdict and finding with
        the answer key in its MANIFEST.json, printing how many conform.

    A member passes the corpus convention when the verdict matches and at least
    one of the member's own codes is named. Extra codes are reported, not
    suppressed: if the condition holds, saying nothing about it would be the
    same miscount the not-checked vocabulary exists to prevent.
    """
    from . import mcp_authz as ma

    report_path = getattr(args, "report", None)

    if getattr(args, "file", None):
        path = os.path.abspath(args.file)
        try:
            verdict, codes = ma.evaluate_file(path)
        except (OSError, ValueError) as exc:
            if report_path:
                _append_line(report_path,
                             _mcp_authz_line(os.path.basename(path), None, [], 3,
                                             error=exc))
            print(f"error: cannot judge {path}: {exc}", file=sys.stderr)
            sys.exit(3)
        if report_path:
            _append_line(report_path,
                         _mcp_authz_line(os.path.basename(path), verdict, codes,
                                         0 if verdict == "valid" else 1))
        for code in codes:
            print(f"finding: {code}")
        print(json.dumps({"verdict": verdict, "codes": list(codes)}))
        sys.exit(0 if verdict == "valid" else 1)

    corpus = os.path.abspath(getattr(args, "dir", None) or ".")
    if not os.path.isdir(corpus):
        sys.exit(f"error: corpus directory not found: {corpus}")
    members = list(ma.iter_members(corpus))
    if not members:
        print("error: the corpus lists no members", file=sys.stderr)
        sys.exit(3)

    answer_key = {}
    manifest_path = os.path.join(corpus, "MANIFEST.json")
    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as fh:
            for member in json.load(fh).get("vectors") or []:
                answer_key[member["id"]] = member

    conforming = 0
    judged = 0
    unjudged = 0
    for member_id, path in members:
        try:
            verdict, codes = ma.evaluate_file(path)
        except (OSError, ValueError) as exc:
            unjudged += 1
            if report_path:
                _append_line(report_path,
                             _mcp_authz_line(member_id, None, [], 3, error=exc))
            print(f"{member_id}: ERROR {str(exc)[:120]}", file=sys.stderr)
            continue
        judged += 1
        expected = (answer_key.get(member_id) or {}).get("expected") or {}
        wants = expected.get("verdict")
        want_codes = set(expected.get("codes") or [])
        ok = (verdict == wants) and (not want_codes or bool(want_codes & set(codes)))
        conforming += 1 if ok else 0
        if report_path:
            # The line's `exit` describes the verdict on this observation, as
            # the schema says (0 valid, 1 refusal, 3 not judged). It does not
            # describe whether the verdict agreed with the answer key: a member
            # judged invalid is a refusal even when the key expected one.
            _append_line(report_path,
                         _mcp_authz_line(member_id, verdict, codes,
                                         0 if verdict == "valid" else 1))
        if ok:
            print(f"{member_id}: {verdict} (matches the answer key)")
        else:
            missed = sorted(want_codes - set(codes))
            print(f"{member_id}: {verdict}, expected {wants}; unmatched codes {missed}",
                  file=sys.stderr)
    print(f"{conforming}/{judged} members conform to the corpus answer key")
    # A member that could not be read is not a member that conformed. Leaving it
    # out of the count let a corpus with one unreadable file exit 0 -- "everything
    # conformed" -- while its own report line for that member said exit 3. The
    # three codes below are the ones docs/EXIT-CODES.md and the report schema
    # name: 1 for a judged member that disagrees with the key, 3 when anything on
    # the list was never judged, 0 only when every member was judged and agreed.
    if unjudged:
        print(f"{unjudged} member(s) could not be judged", file=sys.stderr)
    if judged and conforming != judged:
        sys.exit(1)
    sys.exit(3 if unjudged or not judged else 0)


REVOCATION_LIST_REPORT_FORMAT = "uibc-revocation-list-report/1"


def _revocation_list_line(member, verdict, reason, index, exit_code, error=None):
    """One report line for a revocation list case.

    The refusal travels with its index, because a chain verdict without the
    position it was reached at would not say which list the verifier stopped on.
    """
    line = {
        "format": REVOCATION_LIST_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if verdict == "valid" else "FAIL"),
        "verdict": None if error else verdict,
        "reason": None if error else reason,
        "index": None if error else index,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_revocation_list(args):
    """Judge a signed, cumulative revocation list under revocation-list/v1.

      * `--case D` judges one case directory (pinned `roots.json` plus the
        `list-*.json` files in order) and prints, as its last stdout line,
        `{"verdict", "reason", "index"}`.
      * `--dir D` judges a corpus and compares every decision, refusal, index,
        digest and the list in force with the answer key in its `MANIFEST.json`.

    This reader mints and signs nothing: it only says what a list in hand forces.
    """
    from . import revocation_list as rl

    report_path = getattr(args, "report", None)

    if getattr(args, "case", None):
        path = os.path.abspath(args.case)
        try:
            result = rl.judge_case(path)
        except OSError as exc:
            if report_path:
                _append_line(report_path,
                             _revocation_list_line(os.path.basename(path), None, None, None, 3, error=exc))
            print(f"error: cannot read the case {path}: {exc}", file=sys.stderr)
            sys.exit(3)
        if report_path:
            _append_line(report_path,
                         _revocation_list_line(os.path.basename(path), result["verdict"],
                                               result["reason"], result["index"],
                                               0 if result["verdict"] == "valid" else 1))
        if result["reason"] != "in_force":
            print(f"refusal: {result['reason']} at list {result['index']}")
        print(json.dumps({"verdict": result["verdict"], "reason": result["reason"],
                          "index": result["index"]}))
        sys.exit(0 if result["verdict"] == "valid" else 1)

    corpus = os.path.abspath(getattr(args, "dir", None) or ".")
    if not os.path.isdir(corpus):
        sys.exit(f"error: corpus directory not found: {corpus}")
    if not os.path.isfile(os.path.join(corpus, "MANIFEST.json")):
        sys.exit("error: the corpus carries no MANIFEST.json to answer to")

    summary = rl.judge_corpus(corpus)
    for record in summary["records"]:
        ident = record["id"]
        got, expected = record["got"], record["expected"]
        if report_path:
            if got.get("error"):
                _append_line(report_path, _revocation_list_line(
                    ident, None, None, None, 3, error=got["error"]))
            else:
                _append_line(report_path,
                             _revocation_list_line(ident, got["verdict"],
                                                   got["reason"], got["index"],
                                                   0 if record["conforms"] else 1))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} (matches the answer key)")
        elif got.get("error"):
            print(f"{ident}: ERROR {got['error'][:120]}", file=sys.stderr)
        else:
            print(f"{ident}: {got['decision']}, expected {expected['decision']}; "
                  f"differs on {', '.join(record['mismatched'])}", file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the corpus answer key")
    # The corpus is a denominator, and every denominator has to be able to say
    # who it dropped. A member that could not be read is neither a match nor
    # a disagreement: 1 is "a check ran and said no", 3 is "something was never
    # judged", and only 0 means every member was judged and agreed.
    if summary.get("unjudged"):
        print(f"{summary['unjudged']} member(s) could not be judged", file=sys.stderr)
    judged = summary["members"] - summary.get("unjudged", 0)
    if judged and summary["conforming"] != judged:
        sys.exit(1)
    sys.exit(3 if summary.get("unjudged") or not judged else 0)


REVOCATION_DELTA_REPORT_FORMAT = "uibc-revocation-delta-report/1"


def _revocation_delta_line(member, decision, reason, index, exit_code,
                           error=None, head=None, seq=None):
    """One report line for a delta-form revocation list case.

    An acceptance carries the head a verifier would pin next and the sequence
    number it reached, because "the chain holds" is only checkable if the
    reader says which list it holds. A refusal carries neither: naming a head
    for a list that was not installed is the mistake the refusal exists to
    prevent.
    """
    accepted = decision == "accept"
    line = {
        "format": REVOCATION_DELTA_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if accepted else "FAIL"),
        "decision": None if error else decision,
        "reason": None if error else reason,
        "index": None if error else index,
        "head": None if error or not accepted else head,
        "seq": None if error or not accepted else seq,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_revocation_delta(args):
    """Judge a signed revocation list in delta form (revocation-list/delta).

      * `--chain F` judges one chain document — `{"roots": [...], "lists":
        [{"body", "sig"}, …]}` — and prints, as its last stdout line, the folded
        state or the refusal with the index it stopped on.
      * `--suite F` judges a shared vectors file and compares every case with
        the answer key the file carries.
      * `--suite F --case RL07` judges one case of that file.

    Six things decide a verdict here and none of them is read off the list:
    the type names this format under one of the two recognised hosts; ids are
    shaped by kind (a key, permit or grant by hex digest, an identity provider
    key by RFC 7638 thumbprint, the rest by identifier); the body is exact;
    entries ascend strictly; the signer is a pinned root; and a repeat, a
    rollback, a gap, a jump to another chain, a previous digest that does not
    match, an issue time that moves backwards, an entry from the future, or a
    signature that does not verify all refuse by their own name.
    """
    from . import revocation_delta as rd

    report_path = getattr(args, "report", None)

    if getattr(args, "chain", None):
        path = os.path.abspath(args.chain)
        member = os.path.basename(path)
        try:
            result = rd.judge_chain_file(path)
        except (OSError, ValueError) as exc:
            if report_path:
                _append_line(report_path,
                             _revocation_delta_line(member, None, None, None, 3, error=exc))
            print(f"error: cannot read the chain {path}: {exc}", file=sys.stderr)
            sys.exit(3)
        if report_path:
            _append_line(report_path,
                         _revocation_delta_line(member, result["decision"], result["reason"],
                                                result["index"],
                                                0 if result["decision"] == "accept" else 1,
                                                head=result["state"].get("head"),
                                                seq=result["state"].get("seq")))
        if result["decision"] != "accept":
            print(f"refusal: {result['reason']} at list {result['index']}")
        print(json.dumps({"decision": result["decision"], "reason": result["reason"],
                          "index": result["index"]}))
        sys.exit(0 if result["decision"] == "accept" else 1)

    suite_path = getattr(args, "suite", None)
    if not suite_path:
        sys.exit("error: pass --suite FILE, or --chain FILE, to judge something")
    try:
        cases = rd.load_suite(os.path.abspath(suite_path))
    except (OSError, ValueError) as exc:
        print(f"error: cannot read the suite {suite_path}: {exc}", file=sys.stderr)
        sys.exit(3)

    wanted = getattr(args, "case", None)
    if wanted:
        chosen = [c for c in cases if c.get("id") == wanted]
        if not chosen:
            sys.exit(f"error: the suite carries no case {wanted!r}")
        case = chosen[0]
        result = rd.judge_case(case)
        expected = case.get("expected") or {}
        if report_path:
            _append_line(report_path,
                         _revocation_delta_line(case.get("id"), result["decision"],
                                                result["refusal"]["code"] if result["refusal"] else result["reason"],
                                                result["index"],
                                                0 if result["decision"] == "accept" else 1,
                                                head=result["state"].get("head"),
                                                seq=result["state"].get("seq")))
        if result["decision"] != "accept":
            print(f"refusal: {result['reason']} at list {result['index']}")
        print(json.dumps({"decision": result["decision"],
                          "reason": result["refusal"]["code"] if result["refusal"] else result["reason"],
                          "index": result["index"]}))
        if expected.get("state") is not None:
            conforms = result["state"] == expected["state"]
        else:
            conforms = (result["refusal"] and result["refusal"]["code"] == expected.get("refused")
                        and result["index"] == expected.get("index"))
        sys.exit(0 if result["decision"] == "accept" and conforms else 1)

    summary = rd.judge_suite(os.path.abspath(suite_path))
    for record in summary["records"]:
        ident = record["id"]
        got, want = record["got"], record["expected"]
        if report_path:
            # The line's exit follows the decision, not the agreement: the schema for this
            # format says 0 for accept and 1 for reject and that a refusal never exits 0,
            # so a case whose answer key *expects* the refusal still writes 1.
            _append_line(report_path,
                         _revocation_delta_line(ident, got.get("decision"), got.get("reason"),
                                                got.get("index"),
                                                0 if got.get("decision") == "accept" else 1,
                                                head=(got.get("state") or {}).get("head"),
                                                seq=(got.get("state") or {}).get("seq")))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} (matches the answer key)")
        else:
            print(f"{ident}: {got['decision']}, expected {want.get('decision')}; "
                  f"differs on {', '.join(record['mismatched'])}", file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the shared answer key")
    ok = summary["members"] and summary["conforming"] == summary["members"]
    sys.exit(0 if ok else 1)


DELEGATION_CHAIN_REPORT_FORMAT = "uibc-delegation-chain-report/1"


def _delegation_chain_line(member, decision, reason, finding, refused_at, exit_code,
                           error=None, digests=None, at=None):
    """One report line for a delegation-chain case.

    The line carries the coarse token the corpus' answer key compares against
    *and* the finding that names the grant, tool or argument behind it: a
    ``widens_arguments`` that does not say which argument tells the party
    re-issuing a grant nothing. The recomputed digests of the grants the
    reader accepted travel too, so an outsider can walk the chain itself.
    """
    line = {
        "format": DELEGATION_CHAIN_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if decision == "allow" else "FAIL"),
        "decision": None if error else decision,
        "reason": None if error else reason,
        "finding": None if error else finding,
        "refused_at": None if error else refused_at,
        "digests": None if error else digests,
        "at": None if error else at,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_delegation_chain(args):
    """Judge a chain of signed capability grants under delegation-chain/v1.

      * `--case F` judges one `record.json` — the chain, the pinned root key
        ids, the judging instant, the receiver and the revoked digests.
      * `--dir D` judges a corpus directory (its `MANIFEST.json` carries the
        answer key) and compares every case.

    Fifteen checks run in the order the suite names them and the first failure
    is the verdict: the contract id, the record's shape, every signature under
    the grant's own key, the issuer of each hop, the parent digest, the
    window, the depth, then the narrowing axes (tools, arguments, audience,
    expiry, budget), then revocation, then the receiver. Two of those are easy
    to get wrong in a way the corpus cannot show: an argument the child drops is
    wider, not narrower, and a parent link is a digest recomputed from bytes,
    never a string a record carries about itself.
    """
    from . import delegation_chain as dc

    report_path = getattr(args, "report", None)

    case_path = getattr(args, "case", None)
    if case_path:
        path = os.path.abspath(case_path)
        member = os.path.basename(os.path.dirname(path)) or os.path.basename(path)
        result = dc.judge_case(path)
        if result.get("error"):
            if report_path:
                _append_line(report_path,
                             _delegation_chain_line(member, None, None, None, None, 3,
                                                    error=result["error"]))
            print(f"error: {result['error']}", file=sys.stderr)
            sys.exit(3)
        if report_path:
            _append_line(report_path,
                         _delegation_chain_line(member, result["decision"], result["reason"],
                                                result["finding"], result["refused_at"],
                                                0 if result["decision"] == "allow" else 1,
                                                digests=result["digests"], at=result["at"]))
        if result["decision"] != "allow":
            print(f"refusal: {result['reason']} ({result['finding']})", file=sys.stderr)
        print(json.dumps({"decision": result["decision"], "reason": result["reason"],
                          "finding": result["finding"], "refused_at": result["refused_at"]}))
        sys.exit(0 if result["decision"] == "allow" else 1)

    directory = getattr(args, "dir", None)
    if not directory:
        sys.exit("error: pass --case FILE, or --dir DIRECTORY, to judge something")
    try:
        summary = dc.judge_suite(os.path.abspath(directory))
    except (OSError, ValueError) as exc:
        print(f"error: cannot read the corpus {directory}: {exc}", file=sys.stderr)
        sys.exit(3)
    for record in summary["records"]:
        ident = record["id"]
        got, want = record["got"], record["expected"]
        if report_path:
            # The line's exit follows the verdict it reports: a denial that exited 0
            # would be read as an approval by any harness, and a member that was never
            # judged is 3, not a disagreement.
            if got.get("error"):
                _append_line(report_path,
                             _delegation_chain_line(ident, None, None, None, None, 3,
                                                    error=got["error"]))
            else:
                _append_line(report_path,
                             _delegation_chain_line(ident, got.get("decision"), got.get("reason"),
                                                    got.get("finding"), got.get("refused_at"),
                                                    0 if got.get("decision") == "allow" else 1,
                                                    digests=got.get("digests"), at=got.get("at")))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} (matches the answer key)")
        elif got.get("error"):
            print(f"{ident}: ERROR {str(got['error'])[:120]}", file=sys.stderr)
        else:
            print(f"{ident}: {got.get('decision')}, expected {want.get('decision')}; "
                  f"differs on {', '.join(record['mismatched'])}", file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the corpus answer key")
    if summary.get("unjudged"):
        print(f"{summary['unjudged']} member(s) could not be judged", file=sys.stderr)
    judged = summary["members"] - summary.get("unjudged", 0)
    if judged and summary["conforming"] != judged:
        sys.exit(1)
    sys.exit(3 if summary.get("unjudged") or not judged else 0)


DELEGATOR_RIGHT_REPORT_FORMAT = "uibc-delegator-right-report/1"


def _delegator_right_line(member, decision, reason, finding, exit_code, error=None,
                          record_digest=None, at=None, limit=None):
    """One report line for a delegator-right case.

    The line carries the digest of the bytes it judged, so a third party can
    recompute an answer instead of taking one on its word, and it carries the
    propagation limit the decision was made under, because 300 seconds and 300
    hours turn the same record into two different verdicts. A refusal that exits
    0, or an allow that names no limit, would let a harness read the wrong side
    of that line.
    """
    line = {
        "format": DELEGATOR_RIGHT_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if decision == "allow" else "FAIL"),
        "decision": None if error else decision,
        "reason": None if error else reason,
        "finding": None if error else finding,
        "record_digest": None if error else record_digest,
        "at": None if error else at,
        "propagation_limit_seconds": None if error else limit,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_delegator_right(args):
    """Judge whether a delegated request stays inside its delegators' rights.

      * `--case F` judges one `record.json` — the chain, the entitlements the
        authoritative source holds, the scope removals that reached it, and the
        propagation limit.
      * `--dir D` judges a corpus directory (its `MANIFEST.json` carries the
        answer key) and compares every case.

    Seven checks run in the order the suite names them, and the first failure is
    the verdict: the contract id, the record's shape, the request against the
    leaf scope and each grant against its parent, the entitlement of every
    non-root grantor at issue, whether any of those entitlements ended at least
    the propagation limit before the decision, and whether any grant on the
    chain had the operation removed at the source that early. A reader that
    checked only the chain's signatures, expiry and narrowing would allow every
    denied case in this suite, which is what the suite exists to catch. What the
    record cannot prove is stated in the module: it asserts the source's facts.
    """
    from . import delegator_right as dr

    report_path = getattr(args, "report", None)

    case_path = getattr(args, "case", None)
    if case_path:
        path = os.path.abspath(case_path)
        member = os.path.basename(os.path.dirname(path)) or os.path.basename(path)
        row = dr.judge_case(path)
        if row.get("error"):
            if report_path:
                _append_line(report_path,
                             _delegator_right_line(member, None, None, None, 3,
                                                   error=row["error"]))
            print(f"error: {row['error']}", file=sys.stderr)
            sys.exit(3)
        answer = {"decision": row["decision"], "reason": row["reason"],
                  "finding": row["finding"]}
        if report_path:
            _append_line(report_path,
                         _delegator_right_line(member, row["decision"], row["reason"],
                                               row["finding"],
                                               0 if row["decision"] == "allow" else 1,
                                               record_digest=row["record_digest"],
                                               at=row["at"],
                                               limit=row["propagation_limit_seconds"]))
        if row["decision"] != "allow":
            print(f"refusal: {row['reason']} ({row['finding']})", file=sys.stderr)
        print(json.dumps(answer))
        sys.exit(0 if row["decision"] == "allow" else 1)

    directory = getattr(args, "dir", None)
    if not directory:
        sys.exit("error: pass --case FILE, or --dir DIRECTORY, to judge something")
    try:
        summary = dr.judge_suite(os.path.abspath(directory))
    except (OSError, ValueError) as exc:
        print(f"error: cannot read the corpus {directory}: {exc}", file=sys.stderr)
        sys.exit(3)
    for record in summary["records"]:
        ident = record["id"]
        got, want = record["got"], record.get("expected") or {}
        if report_path:
            # The line's exit follows the decision the reader reached, never whether it agreed
            # with the answer key: a denial that exits 0 would be read as an approval by any
            # harness, and the agreement is reported by this command's own exit code. A member
            # whose bytes could not be read is 3, apart from any verdict.
            if got.get("error") or got.get("record_digest") is None:
                _append_line(report_path,
                             _delegator_right_line(ident, None, None, None, 3,
                                                   error=(got.get("error")
                                                          or "record_unreadable")))
            else:
                _append_line(report_path,
                             _delegator_right_line(ident, got.get("decision"), got.get("reason"),
                                                   got.get("finding"),
                                                   0 if got.get("decision") == "allow" else 1,
                                                   record_digest=got.get("record_digest"),
                                                   at=got.get("at"),
                                                   limit=got.get("propagation_limit_seconds")))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} (matches the answer key)")
        elif got.get("error") or got.get("record_digest") is None:
            print(f"{ident}: ERROR {str(got.get('error'))[:120]}", file=sys.stderr)
        else:
            print(f"{ident}: {got.get('decision')}/{got.get('reason')}, expected "
                  f"{want.get('decision')}/{want.get('reason')}", file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the corpus answer key")
    if summary.get("unjudged"):
        print(f"{summary['unjudged']} member(s) could not be judged", file=sys.stderr)
    judged = summary["members"] - summary.get("unjudged", 0)
    if judged and summary["conforming"] != judged:
        sys.exit(1)
    sys.exit(3 if summary.get("unjudged") or not judged else 0)


REFUSAL_REASON_REPORT_FORMAT = "uibc-refusal-reason-report/1"


def _refusal_reason_line(member, decision, reason, finding, retained, exit_code,
                         error=None, record_digest=None):
    """One report line for a refusal-reason case.

    Unlike every shape before this one, a case here has three outcomes and the exit code
    says which: 0 conformant, 1 nonconformant, 2 ambiguous. A line that flattened "the
    draft leaves this open" into a pass or a refusal would make a decision the draft does
    not make, so `ambiguous` gets its own result and its own code. The `retained` pair —
    the code emitted and the codes licensed — is carried because a reader who sees only
    `later_value_emitted` cannot tell which two values were in play.
    """
    line = {
        "format": REFUSAL_REASON_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else {0: "PASS", 1: "FAIL", 2: "OPEN"}[exit_code],
        "decision": None if error else decision,
        "reason": None if error else reason,
        "finding": None if error else finding,
        "retained": None if error else retained,
        "record_digest": None if error else record_digest,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": 3 if error else exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_refusal_reason(args):
    """Judge a response against the refusal vocabulary of draft-li-rttp-iqa-addressing-02.

      * `--case F` judges one `record.json`: the facts the answer was given over, the code
        it emitted, and — at the lease instant — the boundary the deployment declared.
      * `--dir D` judges a corpus and compares every member with its answer key.

    Ten checks run in the draft's order and the first failure is the verdict; the priority
    is the point of the family, so `later_value_emitted` compares the emitted code with the
    *first* applicable one, not with any applicable one. Three outcomes are kept apart: a
    pass (0), a refusal (1), and `ambiguous` (2) where section 6.1 leaves the boundary to a
    declared convention with no stated consequence — no boundary declared, or a declaration
    the answer contradicts. Unreadable bytes are 3, apart from any verdict, because "we
    could not read this" and "this answer is wrong" are different findings.
    """
    from . import refusal_reason as rr

    report_path = getattr(args, "report", None)

    case_path = getattr(args, "case", None)
    if case_path:
        path = os.path.abspath(case_path)
        member = os.path.basename(os.path.dirname(path)) or os.path.basename(path)
        row = rr.judge_case(path)
        if row.get("error"):
            if report_path:
                _append_line(report_path, _refusal_reason_line(
                    member, None, None, None, None, 3, error=row["error"]))
            print(f"error: {row['error']}", file=sys.stderr)
            sys.exit(3)
        answer = {"decision": row["decision"], "reason": row["reason"]}
        if report_path:
            _append_line(report_path, _refusal_reason_line(
                member, row["decision"], row["reason"], row["finding"], row["retained"],
                rr.EXIT_FOR[row["decision"]], record_digest=row["record_digest"]))
        if row["decision"] != rr.CONFORMANT:
            print(f"{row['decision']}: {row['reason']}", file=sys.stderr)
        print(json.dumps(answer))
        sys.exit(rr.EXIT_FOR[row["decision"]])

    directory = getattr(args, "dir", None)
    if not directory:
        sys.exit("error: pass --case FILE, or --dir DIRECTORY, to judge something")
    try:
        summary = rr.judge_suite(os.path.abspath(directory))
    except (OSError, ValueError) as exc:
        print(f"error: cannot read the corpus {directory}: {exc}", file=sys.stderr)
        sys.exit(3)
    for record in summary["records"]:
        ident = record["id"]
        got = record["got"]
        if report_path:
            # The line's exit follows the decision reached, never whether it agreed with the
            # answer key: agreement is what this command's own exit code reports.
            if record.get("error"):
                _append_line(report_path, _refusal_reason_line(
                    ident, None, None, None, None, 3, error=record["error"]))
            else:
                _append_line(report_path, _refusal_reason_line(
                    ident, got["decision"], got["reason"], record["finding"],
                    record["retained"], rr.EXIT_FOR[got["decision"]],
                    record_digest=record["record_digest"]))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} (matches the answer key)")
        elif record.get("error"):
            print(f"{ident}: ERROR {record['error'][:120]}", file=sys.stderr)
        else:
            print(f"{ident}: {got['decision']}/{got['reason']}, expected "
                  f"{record['expected'].get('decision')}/{record['expected'].get('reason')}",
                  file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the corpus answer key"
          f" (corpus digest {'holds' if summary['corpus_digest_matches'] else 'differs'})")
    if summary.get("unjudged"):
        print(f"{summary['unjudged']} member(s) could not be judged", file=sys.stderr)
    judged = summary["members"] - summary.get("unjudged", 0)
    if judged and summary["conforming"] != judged:
        sys.exit(1)
    sys.exit(3 if summary.get("unjudged") or not judged else 0)


KEY_REVOCATION_LIST_REPORT_FORMAT = "uibc-key-revocation-list-report/1"

def _key_revocation_list_line(member, decision, reason, basis, exit_code, error=None):
    """One report line for a key-revocation-list case.

    The decision travels with the rule that produced it: in this suite
    ``rejected`` can mean four different things, and a report that says only
    ``rejected`` hands the reader nothing to check.
    """
    line = {
        "format": KEY_REVOCATION_LIST_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if decision in ("revoked", "not_revoked",
                                                                "no_statement") else "FAIL"),
        "decision": None if error else decision,
        "reason": None if error else reason,
        "basis": None if error else basis,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_key_revocation_list(args):
    """Judge a signed key-revocation list under key-revocation-list/v1.

      * `--case F` judges one `case.json` beside its `list.json` and prints, as
        its last stdout line, `{"decision", "reason", "exit", "basis", "facts"}`.
        The process exits by the decision (0 revoked, 1 not_revoked,
        2 no_statement, 3 rejected, 4 stale), which is the contract this
        suite's external verifiers are run under.
      * `--dir D` judges a corpus and compares every decision and reason, plus
        the two signature facts the manifest declares, with its `MANIFEST.json`.
    """
    from . import key_revocation_list as krl

    report_path = getattr(args, "report", None)

    if getattr(args, "case", None):
        path = os.path.abspath(args.case)
        try:
            result = krl.judge_case_or_refusal(path)
        except OSError as exc:
            if report_path:
                _append_line(report_path, _key_revocation_list_line(
                    os.path.basename(path), None, None, None, 3, error=exc))
            print(f"error: cannot read the case {path}: {exc}", file=sys.stderr)
            sys.exit(3)
        if report_path:
            _append_line(report_path, _key_revocation_list_line(
                os.path.basename(os.path.dirname(path)), result["decision"],
                result["reason"], result["basis"], result["exit"]))
        print(json.dumps(result))
        sys.exit(result["exit"])

    corpus = os.path.abspath(getattr(args, "dir", None) or ".")
    if not os.path.isdir(corpus):
        sys.exit(f"error: corpus directory not found: {corpus}")
    if not os.path.isfile(os.path.join(corpus, "MANIFEST.json")):
        sys.exit("error: the corpus carries no MANIFEST.json to answer to")

    summary = krl.judge_corpus(corpus)
    for record in summary["records"]:
        ident = record["id"]
        got, expected = record["got"], record["expected"]
        if report_path:
            if got.get("error"):
                _append_line(report_path, _key_revocation_list_line(
                    ident, None, None, None, 3, error=got["error"]))
            else:
                _append_line(report_path, _key_revocation_list_line(
                    ident, got["decision"], got["reason"], record.get("basis"),
                    krl.EXIT_FOR.get(got.get("decision") or "", 3)))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} {got['reason']} (matches the answer key)")
        elif got.get("error"):
            print(f"{ident}: ERROR {got['error'][:120]}", file=sys.stderr)
        else:
            print(f"{ident}: {got['decision']} {got['reason']}, expected "
                  f"{expected['decision']} {expected['reason']}; "
                  f"differs on {', '.join(record['mismatched'])}", file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the corpus answer key")
    if summary.get("unjudged"):
        print(f"{summary['unjudged']} member(s) could not be judged", file=sys.stderr)
    judged = summary["members"] - summary.get("unjudged", 0)
    if judged and summary["conforming"] != judged:
        sys.exit(1)
    sys.exit(3 if summary.get("unjudged") or not judged else 0)


AGENT_CARD_RECEIPT_REPORT_FORMAT = "uibc-agent-card-receipt-report/1"


def _agent_card_receipt_line(member, decision, reason, subject_digest, exit_code, error=None):
    """One report line for an agent-card-receipt case.

    A refusal here is one of fifteen rules, so the reason token travels beside
    the decision; and because the whole judgement turns on a digest of the card
    as served, the digest the reader computed travels too, so a reader of the
    report can recompute it from the card and compare without trusting us.
    """
    line = {
        "format": AGENT_CARD_RECEIPT_REPORT_FORMAT,
        "vector": member,
        "result": "ERROR" if error else ("PASS" if decision == "accept" else "FAIL"),
        "decision": None if error else decision,
        "reason": None if error else reason,
        "subject_digest": None if error else subject_digest,
        "verifier_id": VERIFIER_ID,
        "verifier_version": __version__,
        "when_utc": _now_utc(),
        "exit": exit_code,
    }
    if error is not None:
        line["error"] = str(error)[:300]
    return line


def cmd_verify_agent_card_receipt(args):
    """Judge an agent-card receipt under agent-card-receipt/v1.

      * `--case D` judges one case directory (`card.json`, `statement.json`,
        `context.json`, and `revocations.json` if present) and prints, as its
        last stdout line, `{"decision", "reason", "exit"}`; the process exits
        0 accept, 1 reject.
      * `--dir D` judges a corpus and compares every decision and reason with
        the answer key in its `MANIFEST.json`.

    The list is read with `revocations.json` under its own envelope; a missing
    file is rule 11 (`revocation_list_absent`), not an unreadable case. This
    reader mints and signs nothing.
    """
    from . import agent_card_receipt as acr

    report_path = getattr(args, "report", None)

    if getattr(args, "case", None):
        path = os.path.abspath(args.case)
        try:
            result = acr.judge_case(path)
        except (OSError, ValueError) as exc:
            if report_path:
                _append_line(report_path, _agent_card_receipt_line(
                    os.path.basename(path), None, None, None, 3, error=exc))
            print(f"error: cannot read the case {path}: {exc}", file=sys.stderr)
            sys.exit(3)
        if report_path:
            _append_line(report_path, _agent_card_receipt_line(
                os.path.basename(path), result["decision"], result["reason"],
                result.get("subjectDigest"), result["exit"]))
        if result["reason"] != "receipt_current":
            print(f"refusal: {result['reason']}"
                  + (f" ({result['detail']})" if result.get("detail") else ""))
        print(json.dumps({"decision": result["decision"], "reason": result["reason"],
                          "exit": result["exit"]}))
        sys.exit(result["exit"])

    corpus = os.path.abspath(getattr(args, "dir", None) or ".")
    if not os.path.isdir(corpus):
        sys.exit(f"error: corpus directory not found: {corpus}")
    if not os.path.isfile(os.path.join(corpus, "MANIFEST.json")):
        sys.exit("error: the corpus carries no MANIFEST.json to answer to")

    summary = acr.judge_corpus(corpus)
    for record in summary["records"]:
        ident = record["id"]
        got, expected = record["got"], record["expected"]
        if report_path:
            if got.get("error"):
                _append_line(report_path, _agent_card_receipt_line(
                    ident, None, None, None, 3, error=got["error"]))
            else:
                _append_line(report_path, _agent_card_receipt_line(
                    ident, got["decision"], got["reason"], got.get("subjectDigest"),
                    got["exit"]))
        if record["conforms"]:
            print(f"{ident}: {got['decision']} {got['reason']} (matches the answer key)")
        elif got.get("error"):
            print(f"{ident}: ERROR {got['error'][:120]}", file=sys.stderr)
        else:
            print(f"{ident}: {got['decision']}/{got['reason']}, expected "
                  f"{expected['decision']}/{expected['reason']}; "
                  f"differs on {', '.join(record['mismatched'])}", file=sys.stderr)
    print(f"{summary['conforming']}/{summary['members']} members conform to the corpus answer key")
    if summary.get("unjudged"):
        print(f"{summary['unjudged']} member(s) could not be judged", file=sys.stderr)
    judged = summary["members"] - summary.get("unjudged", 0)
    if judged and summary["conforming"] != judged:
        sys.exit(1)
    sys.exit(3 if summary.get("unjudged") or not judged else 0)


def cmd_verify_cose(args):
    """Read SCITT/COSE Transparent Statements under aee-scitt-cose/v0.1.

    Two modes, because a corpus and a single statement need different inputs:

      * `--manifest M --statements DIR` judges every member of a corpus and
        prints how many answers conform to what the corpus declares;
      * `--vector F` judges one vector file and prints the verdict.

    A vector file carries its own trust inputs and a fixed verification time, so
    no key material is passed on the command line here. `--at` pins the instant
    exp and nbf are judged against; without it the vector's own
    `verificationTime` is used, and the wall clock only where it carries none.
    """
    from . import scitt_cose

    at = getattr(args, "at", None)
    report_path = getattr(args, "report", None)

    if getattr(args, "vector", None):
        path = os.path.abspath(args.vector)
        try:
            with open(path, encoding="utf-8") as fh:
                vector = json.load(fh)
        except (OSError, ValueError) as exc:
            print(f"error: cannot read vector: {exc}", file=sys.stderr)
            sys.exit(3)
        verdict = scitt_cose.verify_transparent_statement(vector, now=at)
        line = _cose_report_line(os.path.basename(path), verdict["verdict"],
                                 verdict["codes"], verdict["notes"],
                                 0 if verdict["verdict"] == "valid" else 1)
        if report_path:
            _append_line(report_path, line)
        print(json.dumps(verdict, ensure_ascii=False, indent=2))
        sys.exit(0 if verdict["verdict"] == "valid" else 1)

    manifest_path = getattr(args, "manifest", None)
    if not manifest_path:
        sys.exit("error: pass --manifest with --statements, or --vector FILE")
    try:
        with open(os.path.abspath(manifest_path), encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"error: cannot read manifest: {exc}", file=sys.stderr)
        sys.exit(3)
    root = os.path.abspath(args.statements) if getattr(args, "statements", None) else None
    if root is None:
        sys.exit("error: --manifest needs --statements DIR")
    if not os.path.isdir(root):
        sys.exit(f"error: statements directory not found: {root}")

    members = manifest.get("vectors") or []
    if not members:
        print("error: the manifest lists no vectors", file=sys.stderr)
        sys.exit(3)
    conforming = 0
    rows = []
    for member in members:
        name = os.path.basename(member.get("file") or "")
        if not name:
            print(f"error: manifest member {member.get('id')} names no file",
                  file=sys.stderr)
            sys.exit(3)
        path = os.path.join(root, name)
        try:
            with open(path, encoding="utf-8") as fh:
                vector = json.load(fh)
        except (OSError, ValueError) as exc:
            # A member we cannot open is not a verdict, and it is not a pass.
            line = _cose_report_line(member.get("id") or name, "invalid",
                                     ["unreadable"], [str(exc)][:1], 1, conforms=False)
            if report_path:
                _append_line(report_path, line)
            rows.append({"id": member.get("id"), "verdict": "invalid",
                         "codes": ["unreadable"], "conforms": False})
            continue
        verdict = scitt_cose.verify_transparent_statement(vector, now=at)
        conforms = _expected_conforms(member.get("expected"), verdict["verdict"],
                                      verdict["codes"])
        if conforms:
            conforming += 1
        line = _cose_report_line(member.get("id") or name, verdict["verdict"],
                                 verdict["codes"], verdict["notes"],
                                 0 if verdict["verdict"] == "valid" else 1, conforms)
        if report_path:
            _append_line(report_path, line)
        rows.append({"id": member.get("id"), "verdict": verdict["verdict"],
                     "codes": verdict["codes"], "conforms": conforms})

    declared = manifest.get("counts") or {}
    summary = {
        "format": COSE_REPORT_FORMAT,
        "profile": manifest.get("profile"),
        "vectors": len(members),
        "conforming": conforming,
        "declared_accept": declared.get("accept"),
        "declared_reject": declared.get("reject"),
        "declared_indeterminate": declared.get("indeterminate"),
        "at": at,
        "rows": rows,
    }
    if getattr(args, "json_out", None):
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(f"{conforming}/{len(members)} answers conform to the corpus' declared answers")
    sys.exit(0 if conforming == len(members) else 1)


def cmd_emit_cose(args):
    """Produce a small `aee-scitt-cose/v0.1` corpus, then read it back.

    The read-back is not a courtesy check: it is the only thing that makes
    "we can produce statements" a fact rather than an intention. Every emitted
    vector is judged by the same reader a foreign corpus is judged by, and the
    counts printed here are the counts that go into the evidence record.
    """
    from . import scitt_cose_emit as emit
    from .scitt_cose import verify_transparent_statement

    out = os.path.abspath(args.out)
    count = int(args.count)
    if count < 1:
        sys.exit("error: --count must be at least 1")
    seed = bytes.fromhex(args.seed_hex)
    ts_seed = bytes.fromhex(args.ts_seed_hex)
    kid = bytes.fromhex(args.kid_hex)
    ts_kid = bytes.fromhex(args.ts_kid_hex)
    issuer_pub = _ed.publickey(seed)
    ts_pub = _ed.publickey(ts_seed)

    payloads, statements, digests = [], [], []
    for i in range(count):
        subject = ("uibc-emit-subject-%d" % i).encode("utf-8")
        digest = hashlib.sha256(subject).hexdigest()
        payload = emit.build_payload(subject_sha256=digest, issued_at=args.issued_at)
        payloads.append(payload)
        digests.append(digest)
    for i, payload in enumerate(payloads):
        statements.append(emit.build_statement(
            seed=seed, kid=kid, iss=args.iss, payload=payload,
            exp=args.exp, nbf=args.nbf,
            detached=(args.detached_index == i)))

    entries = [emit.entry_bytes(s) for s in statements]
    root = emit.merkle_root(entries)
    # Register the receipt-carrying form: a receipt covers the entry, and the
    # entry is what is left after the receipts are removed, so the second pass
    # produces the same entry bytes as the first.
    carrying = []
    for i, payload in enumerate(payloads):
        receipt = emit.build_receipt(ts_seed=ts_seed, ts_kid=ts_kid, entry=entries[i],
                                     tree_size=len(entries), leaf_index=i,
                                     path=emit.inclusion_path(entries, i), root=root)
        carrying.append(emit.build_statement(
            seed=seed, kid=kid, iss=args.iss, payload=payload,
            exp=args.exp, nbf=args.nbf, receipts=[receipt],
            detached=(args.detached_index == i)))

    stmt_dir = os.path.join(out, "statements")
    os.makedirs(stmt_dir, exist_ok=True)
    vectors = []
    for i, (statement, payload) in enumerate(zip(carrying, payloads)):
        vector_id = "s%d" % i
        vector = emit.build_vector(
            vector_id=vector_id, statement=statement, payload=payload,
            verification_time=args.at, issuer_iss=args.iss, issuer_kid=kid,
            issuer_pub=issuer_pub, ts_iss=args.ts_iss, ts_kid=ts_kid, ts_pub=ts_pub,
            detached=(args.detached_index == i))
        path = os.path.join(stmt_dir, "%s.json" % vector_id)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(vector, fh, indent=2, sort_keys=True)
            fh.write("\n")
        vectors.append(vector)

    manifest = {
        "suite": "uibc-emit-scitt-cose",
        "profile": emit.PROFILE_NAME,
        "counts": {"accept": count, "reject": 0, "indeterminate": 0},
        "verificationTime": args.at,
        "treeRoot": root.hex(),
        "subjects": digests,
        "vectors": [{"id": "s%d" % i, "file": "statements/s%d.json" % i,
                     "expected": {"verdict": "valid"}} for i in range(count)],
        "issuer": {"iss": args.iss, "kid": kid.hex(),
                   "key": {"kty": "OKP", "crv": "Ed25519", "x": issuer_pub.hex()}},
        "transparencyService": {"iss": args.ts_iss, "kid": ts_kid.hex(),
                                "key": {"kty": "OKP", "crv": "Ed25519", "x": ts_pub.hex()}},
        "notClaimed": ["that a foreign rail has judged this corpus",
                       "that these keys are anything but throwaway emit keys"],
    }
    core = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest["corpusDigest"] = hashlib.sha256(core).hexdigest()
    mpath = os.path.join(out, "MANIFEST.json")
    with open(mpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")

    lines, valid = [], 0
    for vector in vectors:
        verdict = verify_transparent_statement(vector)
        ok = verdict["verdict"] == "valid" and not verdict["codes"]
        valid += 1 if ok else 0
        line = _cose_report_line(vector["vector"], verdict["verdict"], verdict["codes"],
                                 verdict["notes"], 0 if ok else 1, conforms=ok)
        lines.append(line)
        print("%s %s%s" % (vector["vector"], verdict["verdict"].upper(),
                           "" if ok else " " + ",".join(verdict["codes"])))
    if args.report:
        with open(os.path.abspath(args.report), "w", encoding="utf-8", newline="\n") as fh:
            for line in lines:
                fh.write(json.dumps(line, sort_keys=True, ensure_ascii=False) + "\n")
    print()
    print("emitted %d, read back valid %d/%d, tree root %s"
          % (count, valid, count, root.hex()))
    print("manifest: %s" % mpath)
    sys.exit(0 if valid == count else 1)


def cmd_explain(args):
    """The same verifier, printed for a person.

    `verify` emits JSON because scripts parse it. A JSON verdict is a poor way
    to read a failure: the field that matters (`checks[].basis.citation`) sits
    four levels down. This prints one line per check with its class and - where
    one exists - the document that lets the rule claim anything at all.
    """
    from .basis import CLASS_LABEL
    pkg = os.path.abspath(args.path)
    if not os.path.isdir(pkg):
        sys.exit(f"error: package dir not found: {pkg}")
    key = _load_key(args.key) if getattr(args, "key", None) else None
    pubkey = _load_pubkey(args.pubkey) if getattr(args, "pubkey", None) else None
    report = verify(pkg, key=key, pubkey=pubkey,
                    expect_head=getattr(args, "expect_head", None))
    print(f"result: {report['result']}   verifier: {report['verifier_id']} "
          f"{report['verifier_version']}")
    print()
    for c in report["checks"]:
        b = c.get("basis") or {}
        mark = "PASS" if c["result"] == "PASS" else c["result"]
        cite = b.get("citation") or ""
        src = ("[%s] %s" % (CLASS_LABEL.get(b.get("class", "none"), "无"), cite)
               if cite else
               "[%s] 本项目自定" % CLASS_LABEL.get(b.get("class", "none"), "无"))
        print(f"{c['id']:<4} {mark:<12} {c['name']}")
        print(f"     {src}")
        if mark != "PASS":
            print(f"     -> {c['detail']}")
    print()
    out = report.get("statement") or ""
    if out:
        print(out)
    sys.exit(0 if report["result"] == "PASS" else 1)


def cmd_inspect(args):
    pkg = os.path.abspath(args.path)
    manifest = _read(os.path.join(pkg, "manifest.json"))
    identity = _read(os.path.join(pkg, "identity.json"))
    lc = _read(os.path.join(pkg, "lifecycle.json"))
    idx = _read(os.path.join(pkg, "evidence", "index.json"))
    print(f"agent:      {identity.get('agent_id')} (owner {identity.get('owner')})")
    print(f"status:     {identity.get('status')} / manifest: {manifest.get('status')}")
    print(f"events:     {' -> '.join(e['event_type'] for e in lc.get('events', []))}")
    print(f"evidence:   {len(idx.get('entries', []))} entries")
    print(f"root:       {manifest.get('evidence_root')}")


def cmd_archive(args):
    """One zip a customer can keep without git.

    `--check` reads an archive back and exits 1 if a listed file is missing, a
    digest disagrees, or a file is present that SHA256SUMS does not name.
    """
    from . import archive
    given = os.path.abspath(args.path.rstrip("\\/") or args.path)
    if args.check:
        # The archive itself, not its parent directory: a customer who was handed
        # one file types that file's name, and `<dir>.zip.zip` is not it.
        target = os.path.abspath(args.out) if args.out else (
            given + ".zip" if os.path.isdir(given) else given)
        problems = archive.verify(target)
        for problem in problems:
            print("PROBLEM: " + problem)
        if problems:
            print("ARCHIVE BAD: %d problem(s)" % len(problems))
            sys.exit(1)
        print("ARCHIVE OK: %s" % target)
        return 0
    out = os.path.abspath(args.out) if args.out else given + ".zip"
    info = archive.build(args.path, out, root_name=args.root_name)
    print("written: %s (%d files, %d bytes, sha256=%s)"
          % (out, info["files"], info["bytes"], info["digest"]))
    return 0


def _utf8_stdout():
    """Every command's output is UTF-8 JSON or UTF-8 text.

    A Windows console defaults to cp1252, and `print(json.dumps(..., ensure_ascii=False))`
    then raises UnicodeEncodeError on the first non-ASCII detail - so `verify` dies
    with a traceback on stderr and prints nothing, on a package it could describe.
    Reconfiguring the stream keeps the bytes the same on every platform; a console
    that cannot render them shows boxes rather than a crash.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main():
    _utf8_stdout()
    ap = argparse.ArgumentParser(prog="uibc", description="UIBC Core CLI v%s [PROPOSAL]" % __version__)
    # --version exists so a bundled single-file build can state which version it
    # is without importing the package: the conformance runner reads it to label
    # a receipt correctly (run.py, 2026-11-20).
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="create submission package skeleton")
    p.add_argument("path"); p.set_defaults(func=cmd_init)

    p = sub.add_parser("register", help="register agent (writes identity + REGISTER event)")
    p.add_argument("path"); p.add_argument("--agent-id", required=True)
    p.add_argument("--owner", required=True); p.add_argument("--agent-type", default="software-agent")
    p.add_argument("--version", default="0.1.0")
    # v1.1 identity fields (noa-00 compatible principal vocabulary, and the
    # long-term-identity / single-run separation)
    p.add_argument("--principal-type", dest="principal_type", default=None,
                   choices=["HUMAN", "SERVICE", "POLICY", "SANDBOX_SIM"])
    p.add_argument("--logical-agent-id", dest="logical_agent_id", default=None)
    p.add_argument("--run-id", dest="run_id", default=None)
    # 1F916 Section 3.1: custody disclosure travels with the signature, because
    # a signature proves exactly what its custody permits it to prove.
    p.add_argument("--key-custody", dest="key_custody", default=None,
                   choices=["self_held", "platform_held", "household_held",
                            "threshold", "kms", "hsm", "session_delegated"])
    # Optional DID binding. Only methods whose resolution rule is public
    # (did:key / did:web) are accepted: binding an identity to a DID nobody
    # can independently resolve proves nothing about who controls it.
    p.add_argument("--did", default=None,
                   help="bind this identity to a DID (did:key or did:web; the "
                        "China-registry methods need --did-endpoint and are "
                        "resolved once, now, before the binding is written)")
    p.add_argument("--did-endpoint", dest="did_endpoint", default=None, metavar="URL",
                   help="registry base URL for did:cn / did:ioa / did:cndid / "
                        "did:cndomain. No default: the specs name registries, not "
                        "public resolution URLs")
    p.set_defaults(func=cmd_register)

    p = sub.add_parser("event", help="append lifecycle event")
    p.add_argument("path")
    # choices, not free text: the verifier's L3 rejects any event_type outside this
    # vocabulary with a FAIL. Accepting the word here and rejecting it there made a
    # typo look like a bad package, so the writer refuses it first (see docs/ORACLE.md).
    p.add_argument("--type", required=True, choices=lifecycle.EVENTS)
    p.add_argument("--actor", default=None)
    p.set_defaults(func=cmd_event)

    p = sub.add_parser("evidence", help="add evidence file (hash recorded)")
    p.add_argument("path"); p.add_argument("--file", required=True)
    # Same reason: an unknown evidence type makes S4 return INCONCLUSIVE, which reads
    # to a user as "the verifier could not decide" when the real problem is a word.
    p.add_argument("--type", required=True, choices=sorted(verify_mod.EVIDENCE_TYPES))
    p.add_argument("--media-type", default="text/plain"); p.add_argument("--note", default="")
    p.set_defaults(func=cmd_evidence)

    p = sub.add_parser("submit", help="seal package (compute evidence_root into manifest)")
    p.add_argument("path")
    p.add_argument("--key", default=None, metavar="KEYFILE",
                   help="key file: write a seal signature (HMAC hex key, or an "
                        "ed25519: key file for a third-party-verifiable seal)")
    p.add_argument("--embed-verifier", dest="embed_verifier", default=None,
                   metavar="SCRIPT",
                   help="copy a single-file verifier into the package as "
                        "verify/uibc_verify.py and bind its hash in the manifest, "
                        "so the package can be checked without this repository")
    p.set_defaults(func=cmd_submit)

    p = sub.add_parser("verify", help="verify package (exit 0 = PASS)")
    p.add_argument("path")
    p.add_argument("--key", default=None, metavar="KEYFILE",
                   help="hex owner key: strict mode - unsigned/mismatched seal FAILS (S6)")
    p.add_argument("--pubkey", default=None, metavar="PUBFILE",
                   help="pinned Ed25519 public key (hex file): the seal's recorded "
                        "public key must match it, else S6 FAILS")
    p.add_argument("--did", default=None, metavar="DID",
                   help="pin the key by DID instead of a file (did:key resolves "
                        "offline; did:web over https; did:cn / did:ioa / did:cndid "
                        "/ did:cndomain with --did-endpoint)")
    p.add_argument("--did-endpoint", dest="did_endpoint", default=None, metavar="URL",
                   help="registry base URL for the China-registry DID methods")
    p.add_argument("--expect-head", dest="expect_head", default=None, metavar="HEAD",
                   help="pin the package checkpoint_head observed elsewhere: a "
                        "mismatch FAILS S9, which is the only way to catch a rollback "
                        "to an older but self-consistent package")
    p.add_argument("--strict", action="store_true",
                   help="fail any file under evidence/ that the index never declared "
                        "(the structural members the format places there are exempt)")
    p.add_argument("--state-file", dest="state_file", default=None, metavar="JSON",
                   help="remember the last accepted head here (S19). Compared on the "
                        "next run, so a rollback is refused without the caller "
                        "supplying --expect-head every time. First observation is "
                        "INCONCLUSIVE, not PASS")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one JSON line describing this run, in a shape another "
                        "harness can read: vector, result, checks_failed, verifier "
                        "identity, exit code. Appending rather than rewriting lets a "
                        "caller collect many runs in one file")
    p.add_argument("--vector-id", dest="vector_id", default=None, metavar="ID",
                   help="name this package in the report line; default is its path")
    p.add_argument("--low-resource", dest="low_resource", type=int, nargs="?",
                   const=LOW_RESOURCE_DEFAULT_MB, default=None, metavar="MB",
                   help="enforce a memory ceiling (default %d MB of Python "
                        "allocations). Verification streams evidence, so the peak "
                        "does not grow with file size; if it still crosses the "
                        "ceiling the run refuses to report a verdict (exit 3) "
                        "instead of dying halfway" % LOW_RESOURCE_DEFAULT_MB)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("verify-dir", help="verify every immediate subdirectory, "
                                          "one report line per package")
    p.add_argument("dir")
    p.add_argument("--key", default=None, metavar="KEYFILE")
    p.add_argument("--pubkey", default=None, metavar="PUBFILE")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--report", default=None, metavar="JSONL")
    p.add_argument("--low-resource", dest="low_resource", type=int, nargs="?",
                   const=LOW_RESOURCE_DEFAULT_MB, default=None, metavar="MB",
                   help="enforce one memory ceiling for the whole run (default "
                        "%d MB of Python allocations). Packages are judged one at "
                        "a time and every line is written as it is produced, so "
                        "the peak does not grow with the number of packages"
                        % LOW_RESOURCE_DEFAULT_MB)
    p.set_defaults(func=cmd_verify_dir)

    p = sub.add_parser("verify-mcp-authz",
                       help="judge MCP authorization observations "
                            "(mcp-authz-observation/v1)")
    p.add_argument("--file", default=None, metavar="JSON",
                   help="judge one observation and print verdict/codes")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with its answer key")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-mcp-authz-report/1 line per member")
    p.set_defaults(func=cmd_verify_mcp_authz)

    p = sub.add_parser("verify-revocation-list",
                       help="read the signed, cumulative revocation list "
                            "(revocation-list/v1)")
    p.add_argument("--case", default=None, metavar="DIR",
                   help="judge one case directory and print verdict/reason/index")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with its answer key")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-revocation-list-report/1 line per member")
    p.set_defaults(func=cmd_verify_revocation_list)

    p = sub.add_parser("verify-revocation-delta",
                       help="read the signed revocation list in delta form "
                            "(revocation-list/delta); exits by the decision")
    p.add_argument("--suite", default=None, metavar="FILE",
                   help="judge a shared vectors file and compare with its answer key")
    p.add_argument("--case", default=None, metavar="ID",
                   help="judge one case of that file, by its id")
    p.add_argument("--chain", default=None, metavar="FILE",
                   help="judge one chain document {roots, lists}")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-revocation-delta-report/1 line per member")
    p.set_defaults(func=cmd_verify_revocation_delta)

    p = sub.add_parser("verify-delegation-chain",
                       help="judge a chain of signed capability grants "
                            "(delegation-chain/v1); exits by the decision")
    p.add_argument("--case", default=None, metavar="FILE",
                   help="judge one record.json: chain, root key ids, instant, receiver, revoked")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with the answer key in its MANIFEST.json")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-delegation-chain-report/1 line per member")
    p.set_defaults(func=cmd_verify_delegation_chain)

    p = sub.add_parser("verify-delegator-right",
                       help="judge whether a delegated request stays inside its delegators' "
                            "rights (delegator-right/v1); exits by the decision")
    p.add_argument("--case", default=None, metavar="FILE",
                   help="judge one record.json: chain, entitlements, removals, propagation limit")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with the answer key in its MANIFEST.json")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-delegator-right-report/1 line per member")
    p.set_defaults(func=cmd_verify_delegator_right)

    p = sub.add_parser("verify-refusal-reason",
                       help="judge a response against the refusal vocabulary and priority order "
                            "of draft-li-rttp-iqa-addressing-02 (refusal-reason-priority/v1)")
    p.add_argument("--case", default=None, metavar="FILE",
                   help="judge one record.json: the facts, the code emitted, the declared boundary")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with the answer key in its MANIFEST.json")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-refusal-reason-report/1 line per member")
    p.set_defaults(func=cmd_verify_refusal_reason)

    p = sub.add_parser("verify-key-revocation-list",
                       help="read the signed key-revocation list "
                            "(key-revocation-list/v1); exits by the decision")
    p.add_argument("--case", default=None, metavar="FILE",
                   help="judge one case.json beside its list.json")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with its answer key")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-key-revocation-list-report/1 line per member")
    p.set_defaults(func=cmd_verify_key_revocation_list)

    p = sub.add_parser("verify-agent-card-receipt",
                       help="judge a receipt binding an evaluation result to an "
                            "A2A card (agent-card-receipt/v1); exits by the decision")
    p.add_argument("--case", default=None, metavar="DIR",
                   help="judge one case directory (card/statement/context/revocations)")
    p.add_argument("--dir", default=None, metavar="DIR",
                   help="judge a corpus and compare with its answer key")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-agent-card-receipt-report/1 line per member")
    p.set_defaults(func=cmd_verify_agent_card_receipt)

    p = sub.add_parser("verify-cose", help="read SCITT/COSE Transparent Statements "
                                            "under aee-scitt-cose/v0.1 (corpus or one vector)")
    p.add_argument("--manifest", default=None, metavar="JSON",
                   help="a corpus manifest: every listed member is judged")
    p.add_argument("--statements", default=None, metavar="DIR",
                   help="where the manifest's statement files live")
    p.add_argument("--vector", default=None, metavar="FILE",
                   help="judge one vector file instead of a corpus")
    p.add_argument("--at", type=int, default=None, metavar="EPOCH",
                   help="judge exp and nbf at this instant; default is the vector's "
                        "own verificationTime")
    p.add_argument("--report", default=None, metavar="JSONL",
                   help="append one uibc-scitt-cose-report/1 line per vector")
    p.add_argument("--json-out", dest="json_out", default=None, metavar="JSON",
                   help="write per-vector rows and the conforming count here")
    p.set_defaults(func=cmd_verify_cose)

    p = sub.add_parser("emit-cose", help="produce aee-scitt-cose/v0.1 statements, "
                                         "then read them back with our own reader")
    p.add_argument("--out", required=True, metavar="DIR",
                   help="where statements/ and MANIFEST.json are written")
    p.add_argument("--count", type=int, default=3, metavar="N",
                   help="how many statements to emit (one Merkle tree over all of them)")
    p.add_argument("--at", type=int, required=True, metavar="EPOCH",
                   help="the verification instant every emitted vector declares")
    p.add_argument("--exp", type=int, default=None, metavar="EPOCH")
    p.add_argument("--nbf", type=int, default=None, metavar="EPOCH")
    p.add_argument("--issued-at", dest="issued_at", type=int, default=None, metavar="EPOCH")
    # Seeds are required, never defaulted: a convenience default that signs with a
    # known key is exactly the kind of thing that later gets used in earnest.
    p.add_argument("--seed-hex", dest="seed_hex", required=True, metavar="HEX",
                   help="32-byte issuer seed (test keys only)")
    p.add_argument("--ts-seed-hex", dest="ts_seed_hex", required=True, metavar="HEX",
                   help="32-byte transparency-service seed (test keys only)")
    p.add_argument("--kid-hex", dest="kid_hex", required=True, metavar="HEX")
    p.add_argument("--ts-kid-hex", dest="ts_kid_hex", required=True, metavar="HEX")
    p.add_argument("--iss", default="uibc-core emitter", metavar="NAME")
    p.add_argument("--ts-iss", dest="ts_iss", default="uibc-core emit log", metavar="NAME")
    p.add_argument("--detached-index", dest="detached_index", type=int, default=-1,
                   metavar="I", help="emit statement I with a detached payload")
    p.add_argument("--report", default=None, metavar="JSONL")
    p.set_defaults(func=cmd_emit_cose)

    p = sub.add_parser("explain", help="verify and print why, one check per line")
    p.add_argument("path")
    p.add_argument("--key", default=None, metavar="KEYFILE")
    p.add_argument("--pubkey", default=None, metavar="PUBFILE")
    p.add_argument("--expect-head", dest="expect_head", default=None, metavar="HEAD")
    p.set_defaults(func=cmd_explain)

    p = sub.add_parser("keygen", help="generate a 256-bit seal key (hex file)")
    p.add_argument("--out", required=True, metavar="KEYFILE")
    p.add_argument("--ed25519", action="store_true",
                   help="generate an Ed25519 seal key instead: writes an ed25519: "
                        "seed file plus a publishable .pub file (v0.3)")
    p.set_defaults(func=cmd_keygen)

    p = sub.add_parser("cert-issue", help="issue a certificate for a verified package")
    p.add_argument("path")
    p.add_argument("--key", required=True, metavar="KEYFILE")
    p.add_argument("--out", default=None, metavar="FILE")
    p.add_argument("--expires-days", type=int, default=None, metavar="N")
    p.set_defaults(func=cmd_cert_issue)

    p = sub.add_parser("cert-verify", help="verify a certificate (exit 0 = PASS)")
    p.add_argument("cert", metavar="CERTFILE")
    p.add_argument("--key", required=True, metavar="KEYFILE")
    p.add_argument("--package", default=None, metavar="PKG",
                   help="also check the certificate is bound to this package")
    p.set_defaults(func=cmd_cert_verify)

    p = sub.add_parser("gate", help="governed decision: ALLOW(0)/DENY(2)/HOLD(3)")
    p.add_argument("path")
    p.add_argument("--key", default=None, metavar="KEYFILE",
                   help="hex owner key: strict verify + revocation signature check")
    p.add_argument("--pubkey", default=None, metavar="PUBFILE",
                   help="pinned Ed25519 public key (hex file) for the verify step")
    p.add_argument("--did", default=None, metavar="DID",
                   help="pin the key by DID instead of a file (did:key / did:web; "
                        "China-registry methods need --did-endpoint)")
    p.add_argument("--did-endpoint", dest="did_endpoint", default=None, metavar="URL",
                   help="registry base URL for the China-registry DID methods")
    p.add_argument("--revocation", default=None, metavar="FILE",
                   help="revocation.json overlay (governance.md section 3)")
    p.add_argument("--dispute", default=None, metavar="FILE",
                   help="dispute.json overlay (governance.md section 1)")
    p.add_argument("--require-revocation-coverage", action="store_true",
                   help="fail-closed: with no --revocation overlay return HOLD(3) "
                        "instead of ALLOW(0) - absence is not a clean state")
    p.add_argument("--coverage", default=None, metavar="FILE",
                   help="signed revocation-coverage.json ('as of issued_at, no "
                        "revocation for this evidence_root')")
    p.add_argument("--coverage-max-age", default=None, type=float, metavar="SECONDS",
                   help="refuse a coverage statement older than this (HOLD, exit 3)")
    p.add_argument("--coverage-state", default=None, metavar="FILE",
                   help="remember the last accepted coverage sequence; a lower "
                        "sequence is refused as a rollback (HOLD, exit 3)")
    p.add_argument("--coverage-url", default=None, metavar="URL",
                   help="pull the coverage statement over HTTP instead of reading "
                        "a file; an unreachable feed is HOLD(3), never ALLOW(0)")
    p.add_argument("--coverage-channel-timeout", default=None, type=float,
                   metavar="SECONDS", help="per-GET timeout for --coverage-url")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("revoke", help="issue a revocation.json for a package (governance 3)")
    p.add_argument("path", help="package to revoke (reads its manifest evidence_root)")
    p.add_argument("--key", required=True, metavar="KEYFILE",
                   help="owner key: ed25519: seed file (asymmetric) or 64-hex (HMAC)")
    p.add_argument("--out", required=True, metavar="FILE", help="where to write revocation.json")
    p.add_argument("--reason-code", default="OWNER_REQUEST",
                   choices=["KEY_COMPROMISED", "EVIDENCE_INVALID", "OWNER_REQUEST"])
    p.add_argument("--id", default=None, metavar="REVOCATION_ID")
    p.set_defaults(func=cmd_revoke)

    p = sub.add_parser("revocation-digest",
                       help="canonical body digest of a revocation.json (what a receipt pins)")
    p.add_argument("file", metavar="FILE")
    p.set_defaults(func=cmd_revocation_digest)

    p = sub.add_parser("demo", help="one-command end-to-end demo (build/seal/verify/tamper/catch)")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("inspect", help="human-readable package summary")
    p.add_argument("path"); p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("archive", help="write one zip a customer can keep "
                                       "without git (deterministic, self-describing)")
    p.add_argument("path", help="package directory to archive, or the .zip to "
                                "check with --check")
    p.add_argument("-o", "--out", default=None,
                   help="archive path (default: the package directory beside "
                        "the data, as <dir>.zip)")
    p.add_argument("--root-name", default=None,
                   help="top-level directory inside the archive")
    p.add_argument("--check", action="store_true",
                   help="read an existing archive back instead of writing one "
                        "(path is the .zip, or a directory whose <dir>.zip is "
                        "checked)")
    p.set_defaults(func=cmd_archive)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

