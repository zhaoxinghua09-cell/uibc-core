#!/usr/bin/env python3
"""Build ``conformance/key-lifecycle/`` -- the S20 (F6) conformance vectors.

S20 asks whether the key that sealed a package is still a key at all. It
cannot live in the main 58-case suite, and the reason is structural, not an
oversight: a revocation chain is *verifier-side* evidence, like S9's
out-of-band head pin and S19's state file. A package cannot be asked to carry
the list that revokes it, so a vector here is a package **plus** the chain
(and pins) a verifier is handed, not a package alone. The 58 cases are
untouched by this builder.

Every package is the accepted Ed25519 case
(``conformance/cases/06-a-package-sealed-with-ed25519``) copied, optionally
re-dated in ``manifest.created_at`` (which is not an input to
``checkpoint_head``, so S8 still judges the same checkpoint), and re-sealed.
One thing moves per vector -- who sealed it, what date the signed manifest
claims, or what chain the verifier holds -- so a verdict can be blamed on S20
and on nothing else. No other check fails or holds on any vector (S7 keeps
the INFO it reports on the source package), which is what makes the recorded
top-level result S20's result rather than an accident.

TEST KEYS, published on purpose. The seeds below are SHA-256 of labelled
test-only strings, printed in this file and in the suite README. They are not
owner keys, they protect nothing, and anyone can re-derive them -- that is
what makes the suite deterministic and re-buildable byte for byte. Never seal
a real package with them: a seal anyone can reproduce attests nothing.

Chains are the delta revocation documents the package already reads
(:mod:`uibc_core.revocation_delta`), signed exactly as
``tests/test_revocation_delta.py`` signs them: JCS body, the module's domain
separator and list type, entries strictly ascending, ``previous`` the
``sha256:`` digest of the prior JCS body, ``revokedAt <= issuedAt``, instants
in exact ``YYYY-MM-DDTHH:MM:SSZ`` form. No third format is invented here
either.

    python tools/build_key_lifecycle_vectors.py
    python tools/run_key_lifecycle_conformance.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import aee, ed25519  # noqa: E402
from uibc_core import revocation_delta as rd  # noqa: E402
from uibc_core.signing import ed_key_id, ed_seal_sign  # noqa: E402

SOURCE = os.path.join(_REPO, "conformance", "cases",
                      "06-a-package-sealed-with-ed25519")
SUITE = os.path.join(_REPO, "conformance", "key-lifecycle")
LIST_ID = "uibc-key-lifecycle-test-revocations"

#: TEST-ONLY seeds. The label is part of the derivation so a seed found in a
#: log or a fixture says what it is, and so these can never collide with a
#: seed somebody derived for another purpose.
SEED_LABEL = "uibc TEST-ONLY key-lifecycle conformance seed v1: "
SEEDS = {
    name: hashlib.sha256((SEED_LABEL + name).encode("ascii")).digest()
    for name in ("root", "seal", "successor", "attacker", "unrelated")
}

# One timeline for the whole suite, so vectors can be compared with each
# other. The source package's manifest is dated 2026-11-18 and nothing here
# is dated before it: a vector that backdated a package under its own events
# would be testing the semantic checks by accident.
CLAIMED_BEFORE = "2026-11-18T13:21:27Z"   # the source manifest's own date
REVOKED_AT = "2026-11-20T00:00:00Z"
LIST_1 = "2026-11-20T00:00:00Z"
LIST_2 = "2026-11-21T00:00:00Z"
CLAIMED_AFTER = "2026-11-25T00:00:00Z"
LIST_CURRENT = "2026-11-25T12:00:00Z"
NOW = "2026-11-26T00:00:00Z"


def public_key(name: str) -> bytes:
    return ed25519.publickey(SEEDS[name])


def key_id(name: str) -> str:
    """The S20 identity of a test key: SHA-256 hex of the raw public key,
    which is both ``signing.ed_key_id`` and a delta ``key`` entry's id."""
    return ed_key_id(public_key(name))


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def key_entry(ident: str, revoked_at: str = REVOKED_AT, successor: str = None) -> dict:
    """A delta ``key`` entry. ``successor`` names a test key, and travels as
    the raw public key the delta format requires, not as an id."""
    row = {"id": ident, "kind": "key", "revokedAt": revoked_at}
    if successor is not None:
        row["successor"] = _b64(public_key(successor))
    return row


def body_digest(signed_or_body: dict) -> str:
    body = signed_or_body.get("body", signed_or_body)
    return "sha256:" + hashlib.sha256(aee._jcs_dumps(body)).hexdigest()


def signed_list(issuer: str, seq: int, issued_at: str, entries=(),
                previous: str = None, signer: str = None) -> dict:
    """One signed delta list. ``signer`` differing from ``issuer`` is the
    forgery the bad-signature vector needs: a body naming the root's key,
    signed by somebody who does not hold it."""
    body = {
        # The reader refuses entries that are not strictly ascending by
        # (kind, id); sorting here keeps a vector from failing on spelling
        # when it means to fail on revocation.
        "entries": sorted(entries, key=lambda e: (e["kind"], e["id"])),
        "issuedAt": issued_at,
        "issuerKey": _b64(public_key(issuer)),
        "listId": LIST_ID,
        "previous": previous,
        "seq": seq,
        "type": rd.LIST_TYPE,
    }
    raw = ed25519.sign(SEEDS[signer or issuer], rd.DOMAIN + aee._jcs_dumps(body))
    return {"body": body, "sig": _b64(raw)}


def chain(lists, roots=("root",)) -> dict:
    return {"roots": [key_id(r) for r in roots], "lists": list(lists)}


def _revokes_seal():
    return signed_list("root", 1, LIST_1, [key_entry(key_id("seal"))])


def _vector_specs():
    """The vectors, before anything is written to disk.

    Each spec carries what ``vectors.json`` records plus the two build-time
    facts it does not: which test key seals the package, and what date the
    signed manifest claims.
    """
    specs = []

    def add(vid, sealer, claimed, chain_doc, options, s20, top, detail, why):
        specs.append({
            "id": vid, "sealer": sealer, "claimed": claimed,
            "chain_doc": chain_doc, "verify_options": options,
            "expected_s20": s20, "expected_result": top,
            "expected_s20_detail_contains": detail, "why": why,
        })

    # a. The plain case F6 exists for.
    add("01-revoked-at-sealing", "seal", CLAIMED_AFTER, chain([_revokes_seal()]),
        {"now": NOW}, "FAIL", "FAIL",
        ["was revoked at " + REVOKED_AT, "revoked at sealing"],
        "The seal key was revoked on 2026-11-20 and the signed manifest "
        "dates the package 2026-11-25. Revoked at sealing, by the package's "
        "own signed claim; no clock of the verifier's is involved.")

    # b. The case people guess at, in both directions.
    add("02-revoked-claimed-before-no-timestamp", "seal", CLAIMED_BEFORE,
        chain([_revokes_seal()]), {"now": NOW}, "INCONCLUSIVE", "INCONCLUSIVE",
        ["NOT EVALUABLE (HOLD)", "signed by the revoked key"],
        "The manifest claims 2026-11-18, before the 2026-11-20 revocation, "
        "and nothing independent dates the sealing. That claim is signed by "
        "the revoked key, so it is not a pass; honestly pre-revocation "
        "packages exist, so it is not a failure either. HOLD.")

    # c. Rotation that works, end to end.
    rotate = signed_list("root", 1, LIST_1,
                         [key_entry(key_id("root"), successor="successor")])
    by_successor = signed_list("successor", 2, LIST_2, [],
                               previous=body_digest(rotate))
    add("03-valid-rotation", "successor", CLAIMED_AFTER,
        chain([rotate, by_successor]), {"now": NOW}, "PASS", "PASS",
        ["is not revoked in the authenticated chain", "seq 2"],
        "The root revokes itself naming a successor, the successor signs "
        "the next list -- which only a root in force may do -- and the "
        "successor seals the package. Rotation is a chain of signatures, "
        "not an announcement.")

    # d. Rotation claimed by somebody with no standing to claim it.
    add("04-forged-successor-non-root", "attacker", CLAIMED_AFTER,
        chain([signed_list("attacker", 1, LIST_1,
                           [key_entry(key_id("root"), successor="attacker")])]),
        {"now": NOW}, "FAIL", "FAIL",
        ["key chain refused", "revocation_list_signer_not_a_root"],
        "A non-root signs a list revoking the root and naming itself "
        "successor, then seals the package. The chain is refused by name; "
        "an unauthenticated chain is never read as 'not revoked'.")

    add("05-forged-successor-bad-signature", "attacker", CLAIMED_AFTER,
        chain([signed_list("root", 1, LIST_1,
                           [key_entry(key_id("root"), successor="attacker")],
                           signer="attacker")]),
        {"now": NOW}, "FAIL", "FAIL",
        ["key chain refused", "revocation_list_signature_unverified"],
        "The same rotation with the root's public key in the body and the "
        "attacker's signature under it. Naming the root is not being the "
        "root.")

    # e. Revocation is not reversible by promotion.
    first = _revokes_seal()
    promote = signed_list("root", 2, LIST_2,
                          [key_entry(key_id("root"), revoked_at=LIST_2,
                                     successor="seal")],
                          previous=body_digest(first))
    add("06-rotation-cannot-unrevoke", "seal", CLAIMED_AFTER,
        chain([first, promote]), {"now": NOW}, "FAIL", "FAIL",
        ["was revoked at " + REVOKED_AT, "revoked at sealing"],
        "The seal key is revoked in list 1 and named the root's successor "
        "in list 2. A revoked key never rejoins the roots, and the earlier "
        "entry still stands: a package it seals on 2026-11-25 fails on the "
        "2026-11-20 revocation, not on the promotion.")

    # f. Freshness is the caller's limit, and the clock is injected.
    add("07-stale-list", "seal", CLAIMED_BEFORE,
        chain([signed_list("root", 1, LIST_1,
                           [key_entry(key_id("unrelated"))])]),
        {"now": NOW, "key_chain_max_age_seconds": 86400},
        "INCONCLUSIVE", "INCONCLUSIVE",
        ["NOT EVALUABLE (HOLD)", "past the 86400s limit"],
        "The seal key is not revoked in a list issued 2026-11-20, judged on "
        "2026-11-26 under a one-day age limit. Not revoked as of then says "
        "nothing about since, so HOLD -- and 'now' is recorded in the "
        "vector, so the verdict does not depend on the day it is re-run.")

    # g. A truncated chain is a valid chain; only the pin knows.
    clean_1 = signed_list("root", 1, LIST_1, [])
    revoking_2 = signed_list("root", 2, LIST_2,
                             [key_entry(key_id("seal"), revoked_at=LIST_2)],
                             previous=body_digest(clean_1))
    add("08-rollback-truncated-vs-pin", "seal", CLAIMED_AFTER, chain([clean_1]),
        {"now": NOW, "expect_key_chain_head": body_digest(revoking_2)},
        "FAIL", "FAIL",
        ["is not the head pinned out of band"],
        "The verifier is handed list 1 alone -- perfectly signed, seal key "
        "nowhere in it -- while the head it pinned out of band is list 2, "
        "the one that revokes the seal key. Truncation is the only way a "
        "revocation disappears from a valid-looking chain, and the pin is "
        "the only thing that sees it.")

    add("09-rollback-internal-seq", "seal", CLAIMED_AFTER,
        chain([clean_1,
               signed_list("root", 2, LIST_2, [], previous=body_digest(clean_1)),
               clean_1]),
        {"now": NOW}, "FAIL", "FAIL",
        ["key chain refused at list 2", "revocation_list_rollback:1<=2"],
        "The chain itself walks backwards: seq 1, seq 2, then seq 1 again. "
        "Refused inside the fold, with no pin needed.")

    # h. Required and absent is a verdict, not a silence.
    add("10-chain-required-absent", "seal", CLAIMED_BEFORE, None,
        {"now": NOW, "require_key_chain": True},
        "INCONCLUSIVE", "INCONCLUSIVE",
        ["NOT EVALUABLE (HOLD)", "none was supplied"],
        "No chain, and the caller said one was required. Whether the seal "
        "key is revoked cannot be judged, and missing evidence is not a "
        "pass. Without the requirement S20 does not run at all and the "
        "report lists sealing-key revocation under not_checked -- that "
        "absence is unit-tested, because a vector with no S20 result would "
        "record nothing.")

    # i. The control: everything in order must still pass, or the suite
    #    would be satisfied by a verifier that refuses every chain.
    add("11-clean-current-chain", "seal", CLAIMED_AFTER,
        chain([signed_list("root", 1, LIST_CURRENT,
                           [key_entry(key_id("unrelated"))])]),
        {"now": NOW, "key_chain_max_age_seconds": 604800},
        "PASS", "PASS",
        ["is not revoked in the authenticated chain", "roots in force"],
        "An unrelated key is revoked, the list is current under the "
        "caller's age limit, and the seal key is not in it. PASS, with the "
        "detail naming which lists that 'not revoked' was read from.")

    return specs


def _write_json(path: str, doc) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def _build_package(dest: str, sealer: str, claimed: str) -> None:
    shutil.copytree(SOURCE, dest)
    docs = {}
    for name in ("identity", "manifest", "lifecycle"):
        with open(os.path.join(dest, name + ".json"), encoding="utf-8") as fh:
            docs[name] = json.load(fh)
    # created_at is signed but is not an input to checkpoint_head, so moving
    # it changes what the sealer claims and nothing the checkpoint binds.
    docs["manifest"]["created_at"] = claimed
    _write_json(os.path.join(dest, "manifest.json"), docs["manifest"])

    seal_path = os.path.join(dest, "signatures", "seal.json")
    with open(seal_path, encoding="utf-8") as fh:
        seal = json.load(fh)
    signature, public = ed_seal_sign(SEEDS[sealer], docs["identity"],
                                     docs["manifest"], docs["lifecycle"])
    seal.update({
        "algorithm": "Ed25519",
        "key_id": key_id(sealer),
        "public_key": public,
        "signed": "identity+manifest+lifecycle",
        "signature": signature,
        "created_at": claimed,
    })
    _write_json(seal_path, seal)


README = """# Key-lifecycle conformance vectors (S20, F6)

Does a verifier notice that the key which sealed a package has been revoked,
rotated, forged, or quietly dropped from the chain it was handed?

    python tools/run_key_lifecycle_conformance.py
    python tools/build_key_lifecycle_vectors.py   # rebuild, byte for byte

The runner prints one line per vector and `N/N`, and exits non-zero on any
mismatch of the S20 result, the top-level result, or the recorded detail
substrings. `tests/test_key_lifecycle_s20.py` runs the same vectors under
pytest and adds the red-team cases that do not fit in a directory.

## Why this is not part of the 58-case suite

The main suite in `conformance/cases/` is unchanged, and stays 58 packages.
S20 needs verifier-side chain input -- a delta revocation chain, and
optionally a head pin, an age limit, a requirement that a chain be present,
and the verifier's clock. That is the same shape as S9's out-of-band head pin
and S19's state file, and for the same reason: a package cannot be asked to
carry the list that revokes it. A vector here is therefore a package **plus**
what the verifier holds, recorded in `vectors.json` as `package`, `chain`
(or `null`), and `verify_options`. Folding these into the 58 would either
hide the chain inside the package, where an attacker controls it, or change
what a case in that suite means.

Each package is `06-a-package-sealed-with-ed25519` copied, re-dated in
`manifest.created_at` where the vector needs a date, and re-sealed. No
other check fails or holds on any vector (S7 keeps the INFO it reports on
the source package), so the top-level result is S20's doing.

## The verdict rule, in short

Authoritative text: the module docstring of `uibc_core/key_lifecycle.py`.

| What the verifier holds | S20 |
|---|---|
| Chain refused (bad signature, signer not a root, rollback, gap, repeated entry) | FAIL, naming the refusal |
| Chain head is not the head pinned out of band | FAIL |
| Seal key revoked, signed `manifest.created_at` at or after `revokedAt` | FAIL |
| Seal key revoked, claimed before, and a verified RFC 3161 token over `signatures/seal.json` dates the seal before `revokedAt` | PASS |
| Seal key revoked, anything else | INCONCLUSIVE -- NOT EVALUABLE (HOLD) |
| Chain required but absent, empty, stale past the caller's limit, or future-dated | INCONCLUSIVE, never PASS |
| Seal key not revoked in an authenticated, current chain | PASS |

The middle row is the one worth arguing about. `manifest.created_at` is
signed, but by the revoked key: whoever holds that key can write any date
into a manifest and seal it. So a claimed pre-revocation sealing is a claim
by exactly the party the revocation is about, and it does not pass. It does
not fail either, because packages honestly sealed before a revocation exist
and refusing them all would make revocation destroy the archive it protects.

## Honest limits

- **No RFC 3161 vector in this suite.** A real timestamp token is signed by a
  third party over a digest at a time that party chooses; it cannot be minted
  deterministically, and a token this repository minted for itself would
  prove nothing about the path it claimed to test. That branch is unit-tested
  at `key_lifecycle.judge()` level, where the verified token's `gen_time` is
  an input -- before the revocation passes, at or after it holds. What that
  does *not* cover is a live TSA token travelling through S16 into S20; no
  vector here should be read as covering it.
- **The test keys are published test seeds.** Each is SHA-256 of
  `uibc TEST-ONLY key-lifecycle conformance seed v1: <name>` for `root`,
  `seal`, `successor`, `attacker`, and `unrelated`, derived in
  `tools/build_key_lifecycle_vectors.py`. They are not owner keys and protect
  nothing. Never seal a real package with them.
- **A chain cannot prove its own completeness.** Vector 08 is the truncated
  chain caught by a pin; without `expect_key_chain_head` that same chain is
  simply a valid chain in which the key is not revoked, and without an age
  limit a list nobody refreshed reads the same way. "Not revoked" means not
  revoked in the lists supplied, and the S20 detail names them.
- **The roots travel in the chain document.** A chain authenticates against
  whatever roots it carries, so a chain fetched from an untrusted mirror
  asserts its own roots until the caller pins them (`key_chain_roots=` /
  `--key-chain-root`). No vector here pins roots -- the chains are
  verifier-held -- so that refusal is unit-tested, not vectorised.
- S20 answers "is this seal key revoked in this chain", not "was this key
  ever authorised to seal for this agent". Authorisation is the out-of-band
  `--pubkey` / `--key` pin in S6, and no vector here substitutes for it.

## Vectors

| Vector | S20 | Top level | Why |
|---|---|---|---|
{rows}
"""


def build(suite: str = SUITE) -> dict:
    # Rebuilt whole, so a vector removed from the specs does not linger on
    # disk being quietly untested. The path is checked first: this is the
    # one directory the builder owns.
    if os.path.basename(os.path.abspath(suite)) != "key-lifecycle":
        raise ValueError("refusing to rebuild a directory that is not "
                         "key-lifecycle/: %s" % suite)
    if os.path.isdir(suite):
        shutil.rmtree(suite)
    os.makedirs(os.path.join(suite, "cases"))

    vectors = []
    for spec in _vector_specs():
        rel = "cases/" + spec["id"]
        case = os.path.join(suite, "cases", spec["id"])
        os.makedirs(case)
        _build_package(os.path.join(case, "package"), spec["sealer"],
                       spec["claimed"])
        chain_rel = None
        if spec["chain_doc"] is not None:
            _write_json(os.path.join(case, "chain.json"), spec["chain_doc"])
            chain_rel = rel + "/chain.json"
        vectors.append({
            "id": spec["id"],
            "package": rel + "/package",
            "chain": chain_rel,
            "verify_options": spec["verify_options"],
            "expected_s20": spec["expected_s20"],
            "expected_result": spec["expected_result"],
            "expected_s20_detail_contains":
                spec["expected_s20_detail_contains"],
            "why": spec["why"],
        })

    doc = {
        "suite": "uibc-key-lifecycle-conformance/1",
        "check": "S20",
        "source_package": "conformance/cases/06-a-package-sealed-with-ed25519",
        "test_keys": {
            "warning": "TEST-ONLY published seeds; not owner keys, protect "
                       "nothing, never seal a real package with them",
            "derivation": "sha256(%r + name)" % SEED_LABEL,
            "key_ids": {name: key_id(name) for name in sorted(SEEDS)},
        },
        "vectors": vectors,
    }
    _write_json(os.path.join(suite, "vectors.json"), doc)

    rows = "\n".join(
        "| `%s` | %s | %s | %s |" % (v["id"], v["expected_s20"],
                                     v["expected_result"], v["why"])
        for v in vectors)
    with open(os.path.join(suite, "README.md"), "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write(README.format(rows=rows))
    return doc


def main() -> int:
    doc = build()
    print("built %d key-lifecycle vectors in %s"
          % (len(doc["vectors"]), os.path.relpath(SUITE, _REPO)))
    for v in doc["vectors"]:
        print("  %-38s S20=%-12s result=%s"
              % (v["id"], v["expected_s20"], v["expected_result"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
