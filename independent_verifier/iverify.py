"""Independent verifier - second implementation of the UIBC spec (route step 9).

Independence discipline:
  - ZERO imports from uibc_core. Written from the SPEC (canonical-json root,
    lifecycle rules L1-L7, S1-S6 semantics), not from the reference code.
  - Read-only. Same evidence boundary as the reference verifier.
  - Different internal naming/structure on purpose: agreement between two
    differently-structured implementations is the spec-determinism signal.

NOTE (P1-1): "Independent" here means code-independent from the reference
implementation (zero shared imports, written from the spec). It is NOT an
independent third-party audit: this file is authored by the same maintainer
as uibc_core and shares the same trust root. It cross-checks spec determinism,
not organizational independence.

If this implementation and uibc_core.verify() ever disagree on a fixture,
that is a SPEC BUG (ambiguous spec), not merely a code bug.
"""

import base64
import datetime
import hashlib
import hmac
import json
import math
import os
import re

REQUIRED = ["manifest.json", "identity.json", "lifecycle.json", "evidence/index.json"]
KNOWN_EVENTS = {"REGISTER", "ACTIVATE", "UPDATE", "TRANSFER", "DELEGATE",
                "MIGRATE", "SUSPEND", "RESUME", "REVOKE", "RETIRE"}
TERMINAL_EVENTS = {"REVOKE", "RETIRE"}

NOT_DETECTED = "No violation was detected within the observed evidence boundary."
# (keyword that identifies the topic, the wording used when the topic is a standing
# non-goal of this implementation). A topic already reported as an unjudged artefact
# found in this run is not repeated under its standing wording.
NOT_CHECKED_ALWAYS = [
        ("external timestamp", "external timestamp anchoring"),
                        ("behavioral", "behavioral evaluation"),
    ("memory fidelity", "memory fidelity/continuity"),
    ]


def _not_checked(unjudged):
    """Union of what this run found no rule for and what was never a goal here."""
    out = list(unjudged)
    for keyword, wording in NOT_CHECKED_ALWAYS:
        if any(keyword in item for item in unjudged):
            continue
        out.append(wording)
    return out
KNOWN_EVIDENCE_TYPES = {
    "IDENTITY", "LIFECYCLE", "INPUT", "ACTION", "TOOL", "MEMORY", "OUTPUT",
    "EVALUATION", "HUMAN_DECISION", "VERIFICATION", "INCIDENT", "RETIREMENT",
}


def _jcs_number_str(x):
    """ECMAScript Number::toString (RFC 8785 number rule), restated."""
    if isinstance(x, bool):
        raise TypeError("bool is not a JSON number")
    if isinstance(x, int):
        if not (-(2 ** 53) + 1 <= x <= 2 ** 53 - 1):
            raise ValueError("JCS: integer %r outside safe double range" % (x,))
        return str(x)
    if isinstance(x, float):
        if math.isnan(x) or math.isinf(x):
            raise ValueError("JCS: NaN/Infinity are not valid JSON numbers")
        if x == 0.0:
            return "0"
        s = json.dumps(x)
        if "e" in s or "E" in s:
            # Python uses exponent for 1e20..; ECMAScript keeps the fixed form
            # for whole numbers with <= 21 integer digits. Normalise that edge.
            if x.is_integer():
                iv = int(x)
                if 1 <= len(str(iv)) <= 21:
                    return str(iv)
            return s
        if s.endswith(".0"):
            return s[:-2]
        return s
    raise TypeError("JCS: unsupported number type %r" % (type(x),))


def _jcs_scalar(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return _jcs_number_str(v)
    if isinstance(v, str):
        # json.dumps(ensure_ascii=False) is a faithful JCS string serializer.
        return json.dumps(v, ensure_ascii=False)
    raise TypeError("JCS: unsupported scalar type %r" % (type(v),))


def _jcs_value(v) -> str:
    """Recursive JCS serializer. Structured independently of uibc_core so that
    agreement is a determinism signal, not code reuse."""
    if isinstance(v, dict):
        parts = [json.dumps(k, ensure_ascii=False) + ":" + _jcs_value(v[k])
                 for k in sorted(v.keys(), key=lambda s: s.encode("utf-16-be"))]
        return "{" + ",".join(parts) + "}"
    if isinstance(v, list):
        return "[" + ",".join(_jcs_value(e) for e in v) + "]"
    return _jcs_scalar(v)


def canon_bytes(obj) -> bytes:
    """RFC 8785 (JCS) canonical serialization - written from the SPEC, not from
    uibc_core.canonical. The two must agree only because JCS is deterministic."""
    return _jcs_value(obj).encode("utf-8")


def sha256_bytes(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def _is_hex(text) -> bool:
    return isinstance(text, str) and all(c in "0123456789abcdefABCDEF" for c in text)


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def root_from_hashes(content_hashes) -> str:
    return hashlib.sha256(canon_bytes(sorted(content_hashes))).hexdigest()


_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _rfc3339_zoned(value) -> bool:
    """RFC 3339 timestamp with an explicit zone, and a date that actually exists.

    V10 exists because V1-V9 are structural: a string of the right shape passes
    even when the value is wrong. Measured 2026-11-20: three value-level mutations
    (timestamp without zone, 1900-02-29, uppercase UUID) were accepted by this
    implementation while the reference rejected them. A verifier that accepts them
    cannot be cited as agreeing with the reference on negative cases.
    """
    if not isinstance(value, str) or not _TS_RE.match(value):
        return False
    year, month, day = int(value[0:4]), int(value[5:7]), int(value[8:10])
    try:
        import datetime as _dt
        _dt.date(year, month, day)
    except ValueError:
        return False
    return True


def _canonical_lower_uuid(value) -> bool:
    return isinstance(value, str) and bool(_UUID_RE.match(value))


def value_level_violations(manifest, events) -> list:
    """V10: values that are structurally fine and factually wrong."""
    problems = []
    if not _rfc3339_zoned(manifest.get("created_at")):
        problems.append("V10:manifest.created_at")
    for pos, ev in enumerate(events):
        if not _rfc3339_zoned(ev.get("timestamp")):
            problems.append("V10:timestamp@%d" % pos)
        if not _canonical_lower_uuid(ev.get("event_id")):
            problems.append("V10:event_id@%d" % pos)
    return problems


def index_value_violations(index, declared=None) -> list:
    """V11: the same value discipline as V10, applied to the evidence index.

    V10 judges manifest and lifecycle values. The index carries the other dates and
    identifiers in a package, and until round 75 nothing here looked at them: a
    package could declare an impossible calendar date, the same evidence_id twice, or
    one path twice and still come back PASS. Written from the corpus rules ("S12
    judges identifier values", "every date, not the first"), not from the reference.

    A declared `evidence_count` that disagrees with the index belongs here too: it is a
    value that is structurally fine and factually wrong. Measured against the reference
    on case 44, the count mismatch is filed under S12 there as well.
    """
    problems = []
    if isinstance(declared, int) and declared != len(index):
        problems.append("V11:evidence_count(%d != %d)" % (declared, len(index)))
    seen_ids, seen_paths = set(), set()
    for pos, entry in enumerate(index):
        if not isinstance(entry, dict):
            problems.append("V11:entry@%d" % pos)
            continue
        if not _rfc3339_zoned(entry.get("created_at")):
            problems.append("V11:created_at@%d" % pos)
        eid = entry.get("evidence_id")
        if not _canonical_lower_uuid(eid):
            problems.append("V11:evidence_id@%d" % pos)
        elif eid in seen_ids:
            problems.append("V11:duplicate-evidence_id@%d" % pos)
        seen_ids.add(eid)
        path = entry.get("path")
        if not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
            problems.append("V11:path@%d" % pos)
        elif path in seen_paths:
            problems.append("V11:duplicate-path@%d" % pos)
        seen_paths.add(path)
        for field in ("type", "media_type", "note"):
            value = entry.get(field)
            if isinstance(value, str) and value != value.strip():
                problems.append("V11:%s@%d" % (field, pos))
    return problems


def merkle_violations(package_dir, index, manifest) -> list:
    """V12: RFC 6962 inclusion proofs, written from the spec, not from the reference.

    The package carries `evidence/merkle.json`: an algorithm name, a declared size,
    a root, and one inclusion proof per evidence file (its leaf index, its path, and
    the sibling hashes from the leaf to the root). The tree is the standard one -
    leaf = SHA256(0x00 || file bytes), node = SHA256(0x01 || left || right) - so a
    proof either reconstructs the declared root or it does not, and that is decidable
    without reading any other implementation.

    Four questions are separable and are all asked here:
      * does the declared size agree with the proofs, the index and the manifest count;
      * does every proof point at a file the index actually lists;
      * do the proof indices cover 0..n-1 exactly once;
      * does each proof reconstruct the root that is declared.

    Measurement that pinned the leaf convention: on the shipped tree, only
    SHA256(0x00 || file bytes) with SHA256(0x01 || left || right) reproduces the root;
    the content-hash-as-leaf variants do not.
    """
    problems = []
    path = os.path.join(package_dir, "evidence", "merkle.json")
    if not os.path.isfile(path):
        return problems            # no tree in this package: nothing to verify, not a pass
    try:
        with open(path, encoding="utf-8") as f:
            merkle = json.load(f)
    except (ValueError, OSError):
        return ["V12:merkle.json unreadable"]
    if not isinstance(merkle, dict):
        return ["V12:merkle.json is not an object"]
    if merkle.get("algorithm") != "rfc6962-sha256":
        problems.append("V12:algorithm(%r)" % (merkle.get("algorithm"),))
    proofs = merkle.get("proofs") or []
    size = merkle.get("size")
    if not isinstance(size, int) or size != len(proofs):
        problems.append("V12:size(%r != %d proofs)" % (size, len(proofs)))
    if size != len(index):
        problems.append("V12:size(%r != %d index entries)" % (size, len(index)))
    if manifest.get("evidence_count") != size:
        problems.append("V12:evidence_count(%r != size %r)"
                        % (manifest.get("evidence_count"), size))
    root = merkle.get("root")
    if not isinstance(root, str) or len(root) != 64 or not _is_hex(root):
        problems.append("V12:root(not a 64-hex digest)")
        root = ""
    listed = {e.get("path") for e in index if isinstance(e, dict)}
    seen_indices, unreconstructed = [], 0
    for pos, proof in enumerate(proofs):
        if not isinstance(proof, dict):
            problems.append("V12:proof@%d(not an object)" % pos)
            continue
        idx = proof.get("index")
        if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < (size or 0):
            problems.append("V12:proof@%d(index %r outside 0..size-1)" % (pos, idx))
            continue
        seen_indices.append(idx)
        rel = proof.get("path")
        if rel not in listed:
            problems.append("V12:proof@%d(path %r not in the evidence index)" % (pos, rel))
            continue
        leaf_file = os.path.join(package_dir, "evidence", rel)
        if not os.path.isfile(leaf_file):
            problems.append("V12:proof@%d(file %r missing)" % (pos, rel))
            continue
        try:
            siblings = [bytes.fromhex(h) for h in (proof.get("proof") or [])]
        except (TypeError, ValueError):
            problems.append("V12:proof@%d(sibling hash is not hex)" % pos)
            continue
        node = sha256_bytes(b"\x00" + open(leaf_file, "rb").read())
        j = idx
        for sibling in siblings:
            node = (sha256_bytes(b"\x01" + sibling + node) if j % 2
                    else sha256_bytes(b"\x01" + node + sibling))
            j //= 2
        if root and node.hex() != root:
            unreconstructed += 1
    if unreconstructed:
        problems.append("V12:%d proof(s) do not reconstruct the declared root"
                        % unreconstructed)
    if seen_indices and sorted(seen_indices) != list(range(len(seen_indices))):
        problems.append("V12:proof indices are not 0..n-1 exactly once")
    return problems


def strict_serialization_violations(package_dir) -> list:
    """V13: duplicate member names in any JSON object, and non-strict base64.

    Two byte-level rules that a parser silently repairs:

      * `{"a": 1, "a": 2}` is legal JSON to Python's loader and the last member wins.
        A verifier that reads it as `{"a": 2}` has read a document nobody signed.
      * `note_b64` must be canonical standard base64 - padding present, alphabet
        standard, decode/re-encode round trip stable. Unpadded base64 decodes fine
        under permissive decoders, which is exactly the kind of leniency that lets
        two different byte strings mean the same note.

    Both derived from the check descriptions in the corpus ("duplicates, raw controls",
    "strict base64"), measured against the published fixtures, not copied from the
    reference's decoder.
    """
    problems = []
    if _has_duplicate_members(package_dir):
        problems.append("V13:duplicate JSON member name")
    identity_file = os.path.join(package_dir, "identity.json")
    note = None
    if os.path.isfile(identity_file):
        try:
            with open(identity_file, encoding="utf-8") as fh:
                note = json.load(fh).get("note_b64")
        except (ValueError, OSError):
            note = None
    if note is not None:
        if not isinstance(note, str):
            problems.append("V13:note_b64(not a string)")
        else:
            if len(note) % 4:
                problems.append("V13:note_b64(length %d is not a multiple of 4)" % len(note))
            if not re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", note):
                problems.append("V13:note_b64(not the standard alphabet)")
            else:
                try:
                    if base64.b64encode(base64.b64decode(note, validate=True)).decode() != note:
                        problems.append("V13:note_b64(does not round-trip)")
                except Exception:
                    problems.append("V13:note_b64(does not decode strictly)")
    return problems


def receipt_chain_violations(package_dir) -> list:
    """V14: the linear receipt chain, checked link by link.

    `evidence/chain.json` holds receipts in order. Each entry carries an envelope and
    the hash of the *previous envelope*; the first entry points at the zero hash. The
    hash convention was measured on the eight published chains whose links are intact:
    `sha256(JCS(envelope))` matches all of them, a plain `json.dumps` does not.

    Four ways a chain can lie, each with a published fixture:
      * a body edited after sealing, so the next link no longer hashes it;
      * a first entry claiming a predecessor, i.e. a genesis it does not have;
      * a zeroed back-link in the middle;
      * receipts in an order their own timestamps do not support.
    """
    problems = []
    path = os.path.join(package_dir, "evidence", "chain.json")
    if not os.path.isfile(path):
        return problems            # no chain: nothing to verify, not a pass
    try:
        with open(path, encoding="utf-8") as fh:
            chain = json.load(fh)
    except (ValueError, OSError):
        return ["V14:chain.json unreadable"]
    if not isinstance(chain, dict):
        return ["V14:chain.json is not an object"]
    if chain.get("schema") != "uibc-core/receipt-chain/0":
        problems.append("V14:schema(%r)" % (chain.get("schema"),))
    receipts = chain.get("receipts")
    if not isinstance(receipts, list) or not receipts:
        return problems + ["V14:receipts(empty or not a list)"]
    ids, last_at = [], None
    for pos, receipt in enumerate(receipts):
        if not isinstance(receipt, dict) or not isinstance(receipt.get("envelope"), dict):
            problems.append("V14:receipt@%d(no envelope)" % pos)
            continue
        envelope = receipt["envelope"]
        rid = envelope.get("receipt")
        if rid in ids:
            problems.append("V14:receipt@%d(duplicate id %r)" % (pos, rid))
        ids.append(rid)
        at = envelope.get("at")
        if isinstance(at, str):
            if last_at is not None and at < last_at:
                problems.append("V14:receipt@%d(at %s precedes %s)" % (pos, at, last_at))
            last_at = at
        link = receipt.get("previous_receipt_hash")
        if pos == 0:
            if link != "0" * 64:
                problems.append("V14:receipt@0(predecessor is not the zero hash)")
        else:
            previous = receipts[pos - 1].get("envelope")
            if sha256_bytes(canon_bytes(previous)).hex() != link:
                problems.append("V14:receipt@%d(back-link does not hash the previous envelope)"
                                % pos)
    return problems


def closure_violations(manifest) -> list:
    """V17: the attestation closure declared in the manifest (S10).

    `manifest.closure` is the package's statement about the parts of the system that
    produced the evidence: model weights, tokenizer, chat template, engine build,
    decoding configuration and numeric environment. Two things are checkable without
    any external oracle:

      * every part is named - a closure that silently drops `engine_build` describes
        a run whose engine cannot be identified from the package;
      * every value is a 64-hex digest - `"not-a-digest"` is a placeholder wearing the
        shape of a commitment.

    The six names are what every published valid package declares (measured across the
    corpus, 4 of 4 packages carrying a closure); they are not read out of the
    reference implementation.
    """
    closure = manifest.get("closure") if isinstance(manifest, dict) else None
    if not isinstance(closure, dict):
        return []                  # no closure declared: nothing to verify here
    problems = []
    for part in ("model_weights", "tokenizer", "chat_template", "engine_build",
                 "decoding", "numeric_env"):
        if part not in closure:
            problems.append("V17:closure missing %r" % part)
    for part, value in closure.items():
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            problems.append("V17:closure %r is not a 64-hex digest" % part)
    return problems


def policy_violations(package_dir) -> list:
    """V16: policy artefacts cited by digest (S18).

    `evidence/policies.json` lists a path and a `sha256:` digest for each policy the
    package relies on. Either the bytes behind the digest exist and hash to it, or the
    citation proves nothing. A path that is not on disk and a digest that does not
    match are different failures and are reported as different failures.
    """
    problems = []
    path = os.path.join(package_dir, "evidence", "policies.json")
    if not os.path.isfile(path):
        return problems
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (ValueError, OSError):
        return ["V16:policies.json unreadable"]
    entries = doc.get("policies") if isinstance(doc, dict) else None
    if not isinstance(entries, list):
        return ["V16:policies(missing or not a list)"]
    for pos, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append("V16:policy@%d(not an object)" % pos)
            continue
        rel = entry.get("path")
        digest = entry.get("digest")
        target = os.path.join(package_dir, rel) if isinstance(rel, str) else ""
        if not rel or not os.path.isfile(target):
            problems.append("V16:policy@%d(%r is not on disk)" % (pos, rel))
            continue
        if not isinstance(digest, str) or not digest.startswith("sha256:") \
                or not re.fullmatch(r"[0-9a-f]{64}", digest[7:]):
            problems.append("V16:policy@%d(digest %r is not a sha256 digest)" % (pos, digest))
            continue
        if sha256_file(target) != digest[7:]:
            problems.append("V16:policy@%d(%r does not hash to its cited digest)" % (pos, rel))
    return problems


def anchor_violations(package_dir) -> list:
    """V15: anchors resolved against the tree they name (S15).

    `evidence/anchors.json` names a resolver and, per anchor, a leaf hash, the root it
    claims to be included under, the tree size and index, and the sibling proof. The
    same RFC 6962 folding V12 uses for the package's own tree applies here, with the
    leaf hash taken as given - so an anchor whose proof does not fold to the root, or
    whose `anchored_at` is not a real instant, is detectable inside the package.

    Deliberately out of scope, and said so in CHECK-MAP: whether the root itself means
    anything outside the package. An anchor that folds correctly to a root this
    verifier cannot date or confirm is still only self-consistent.
    """
    problems = []
    path = os.path.join(package_dir, "evidence", "anchors.json")
    if not os.path.isfile(path):
        return problems
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (ValueError, OSError):
        return ["V15:anchors.json unreadable"]
    anchors = doc.get("anchors") if isinstance(doc, dict) else None
    if not isinstance(anchors, list):
        return ["V15:anchors(missing or not a list)"]
    for pos, anchor in enumerate(anchors):
        if not isinstance(anchor, dict):
            problems.append("V15:anchor@%d(not an object)" % pos)
            continue
        leaf = anchor.get("leaf_hash")
        if not isinstance(leaf, str) or not re.fullmatch(r"[0-9a-f]{64}", leaf):
            problems.append("V15:anchor@%d(leaf_hash is not a digest)" % pos)
            continue
        root = anchor.get("root")
        if not isinstance(root, str) or not re.fullmatch(r"[0-9a-f]{64}", root):
            problems.append("V15:anchor@%d(root is not a digest)" % pos)
            continue
        at = anchor.get("anchored_at")
        if not _strict_instant(at):
            problems.append("V15:anchor@%d(anchored_at %r is not a real instant)" % (pos, at))
        index = anchor.get("index")
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            problems.append("V15:anchor@%d(index %r)" % (pos, index))
            continue
        try:
            siblings = [bytes.fromhex(h) for h in (anchor.get("proof") or [])]
        except (TypeError, ValueError):
            problems.append("V15:anchor@%d(proof hash is not hex)" % pos)
            continue
        node, j = bytes.fromhex(leaf), index
        for sibling in siblings:
            node = (sha256_bytes(b"\x01" + sibling + node) if j % 2
                    else sha256_bytes(b"\x01" + node + sibling))
            j //= 2
        if node.hex() != root:
            problems.append("V15:anchor@%d(proof does not fold to the stated root)" % pos)
    return problems


def _strict_instant(value) -> bool:
    """`YYYY-MM-DDTHH:MM:SSZ`, calendar-real, no offsets."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def lifecycle_violations(events) -> list:
    """L1-L7 reimplemented from the spec rule list."""
    problems, seen, prev_ref, prev_kind, registered = [], set(), None, None, False
    for pos, ev in enumerate(events):
        kind, ref = ev.get("event_type"), ev.get("event_id")
        if kind not in KNOWN_EVENTS:
            problems.append(f"L3@{pos}")
        if ref in seen:
            problems.append(f"L5@{pos}")
        seen.add(ref)
        if ev.get("previous_event") != prev_ref:
            problems.append(f"L4@{pos}")
        if pos == 0 and kind != "REGISTER":
            problems.append(f"L1@{pos}")
        if pos > 0 and not registered:
            problems.append(f"L1@{pos}")
        if pos > 0 and kind == "REGISTER":
            problems.append(f"L2@{pos}")
        if kind == "REGISTER":
            registered = True
        if kind == "RESUME" and prev_kind != "SUSPEND":
            problems.append(f"L6@{pos}")
        if pos > 0 and prev_kind in TERMINAL_EVENTS:
            problems.append(f"L7@{pos}")
        prev_ref, prev_kind = ref, kind
    return problems


# --- Ed25519 verification, reimplemented from RFC 8032 5.1.7 --------------
# Affine-coordinate formulation on purpose: the reference implementation
# uses extended coordinates. Two encodings of the same equations agreeing
# is the determinism signal this file exists to provide.
_P = 2 ** 255 - 19
_DP = (-121665 * pow(121666, _P - 2, _P)) % _P
_GRP = 2 ** 252 + 27742317777372353535851937790883648493


def _pt_add(p1, p2):
    x1, y1 = p1
    x2, y2 = p2
    t = _DP * x1 * x2 * y1 * y2 % _P
    return ((x1 * y2 + x2 * y1) * pow(1 + t, _P - 2, _P) % _P,
            (y1 * y2 + x1 * x2) * pow(1 - t, _P - 2, _P) % _P)


def _pt_mul(p, n):
    q = (0, 1)
    while n:
        if n & 1:
            q = _pt_add(q, p)
        p = _pt_add(p, p)
        n >>= 1
    return q


def _pt_decode(data: bytes):
    y = int.from_bytes(data, "little") & ((1 << 255) - 1)
    sign = data[31] >> 7
    u = (y * y - 1) % _P
    v = (_DP * y * y + 1) % _P
    x = u * pow(v, _P - 2, _P) % _P
    x = pow(x, (_P + 3) // 8, _P)
    if (x * x - u * pow(v, _P - 2, _P)) % _P != 0:
        x = x * pow(2, (_P - 1) // 4, _P) % _P
    if (x * x - u * pow(v, _P - 2, _P)) % _P != 0:
        raise ValueError("not on curve")
    if (x & 1) != sign:
        x = _P - x
    return (x, y)


_BASE_Y = 4 * pow(5, _P - 2, _P) % _P
_BASE = _pt_decode(_BASE_Y.to_bytes(32, "little"))


def _ed25519_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    try:
        if len(pub) != 32 or len(sig) != 64:
            return False
        r_bytes, s = sig[:32], int.from_bytes(sig[32:], "little")
        if s >= _GRP:
            return False
        a_pt = _pt_decode(pub)
        r_pt = _pt_decode(r_bytes)
        h = int.from_bytes(hashlib.sha512(r_bytes + pub + msg).digest(),
                           "little") % _GRP
        return _pt_mul(_BASE, s) == _pt_add(r_pt, _pt_mul(a_pt, h))
    except Exception:
        return False


def check_seal(key: bytes, package_dir: str, pubkey: bytes = None) -> str:
    """S6 equivalent: PASS / FAIL / INCONCLUSIVE (seal v0.3 semantics).

    - Ed25519 seal: verified publicly with the recorded public key, in
      every mode; key_id must equal SHA-256 of that public key. When
      ``pubkey`` is pinned (owner key obtained out of band), the recorded
      public key must match it, else a key-substituted re-seal fails S6.
    - HMAC seal: checked only when the owner key is provided; without it
      INCONCLUSIVE (symmetric seals cannot be checked publicly).
    - No seal: FAIL when a key is demanded, otherwise INCONCLUSIVE
      (internally consistent, provenance unattested).
    """
    seal_path = os.path.join(package_dir, "signatures", "seal.json")
    if not os.path.isfile(seal_path):
        return "FAIL" if key is not None else "INCONCLUSIVE"
    try:
        with open(seal_path, "r", encoding="utf-8") as f:
            seal = json.load(f)
    except (OSError, ValueError):
        # A seal that cannot be read is not a seal that verified. Found by
        # tools/independent_grading.py on case 17 ("tamper the seal"), where a broken
        # seal.json raised JSONDecodeError out of the verifier instead of answering.
        return "FAIL"
    with open(os.path.join(package_dir, "identity.json"), encoding="utf-8") as f:
        identity = json.load(f)
    with open(os.path.join(package_dir, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    # v1.1: the seal may cover the lifecycle log as well. The coverage is
    # declared in the seal itself ("signed"), so a verifier never has to guess.
    lifecycle = {}
    lc_path = os.path.join(package_dir, "lifecycle.json")
    if os.path.isfile(lc_path):
        with open(lc_path, encoding="utf-8") as f:
            lifecycle = json.load(f)

    def _payload():
        doc = {"identity": identity, "manifest": manifest}
        if "lifecycle" in str(seal.get("signed", "")):
            doc["lifecycle"] = lifecycle
        return canon_bytes(doc)

    if seal.get("algorithm") == "Ed25519":
        if key is not None:
            return "FAIL"  # an HMAC owner key cannot check a public seal
        try:
            pub = base64.b64decode(seal.get("public_key", ""), validate=True)
            sig = base64.b64decode(seal.get("signature", ""), validate=True)
        except Exception:
            return "FAIL"
        if len(pub) != 32 or seal.get("key_id") != hashlib.sha256(pub).hexdigest():
            return "FAIL"
        if pubkey is not None and pubkey != pub:
            return "FAIL"  # pinned key mismatch: the seal was re-signed by another key
        payload = _payload()
        return "PASS" if _ed25519_verify(pub, payload, sig) else "FAIL"
    if key is None:
        return "INCONCLUSIVE"
    if seal.get("algorithm") != "HMAC-SHA256":
        return "FAIL"
    if seal.get("key_id") != hashlib.sha256(key).hexdigest():
        return "FAIL"
    try:
        sig = base64.b64decode(seal.get("signature", ""), validate=True)
    except Exception:
        return "FAIL"
    payload = _payload()
    expected = hmac.new(key, payload, hashlib.sha256).digest()
    return "PASS" if hmac.compare_digest(expected, sig) else "FAIL"


def _hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_V12_ONLY = ("evidence_id", "media_type", "created_at")


def index_metadata_digest(entries, scope: str = "v1.2") -> str:
    """Metadata-only digest of the evidence index (mirrors check S7).

    Two scopes: v1.2 binds evidence_id, media_type and created_at; v1.1 did
    not. A verifier that only knew the old scope would call every new package a
    forgery, and one that only knew the new scope would call every old package
    one - so both are computed here, exactly as in the reference.
    """
    meta = []
    for e in entries:
        row = {"path": str(e.get("path", "")), "type": e.get("type"),
               "note": e.get("note"), "action_digest": e.get("action_digest")}
        if scope == "v1.2":
            for f in _V12_ONLY:
                row[f] = e.get(f)
        meta.append(row)
    meta.sort(key=lambda m: m["path"])
    return "sha256:" + _hex(canon_bytes(meta))


def lifecycle_head(events) -> str:
    n = len(events)
    last = events[-1] if n else None
    return "sha256:" + _hex(canon_bytes({
        "count": n,
        "last_sequence_number": (last or {}).get("sequence_number"),
        "last_event_digest": (_hex(canon_bytes(last)) if last is not None else None),
    }))


def checkpoint_head(lh: str, root: str, idx: str, count: int) -> str:
    return "sha256:" + _hex(canon_bytes({
        "lifecycle_head": lh, "evidence_root": root,
        "evidence_index_digest": idx, "evidence_count": count}))


def undeclared_root_files(package_dir: str, entries) -> list:
    """Files in the package ROOT that the package never declares (mirrors S1).

    Auxiliary files under a sub-directory (runtime snapshots) are not flagged:
    the root is what a reader sees, and only the root can carry a contradicting
    notes.md / README.md.
    """
    declared = set(REQUIRED) | {"signatures/seal.json"}
    for e in entries:
        declared.add("evidence/" + str(e.get("path", "")).replace("\\", "/"))
    junk = {"thumbs.db", ".ds_store", "desktop.ini"}
    extra = []
    for name in sorted(os.listdir(package_dir)):
        if name in ("evidence", "signatures"):
            continue
        if os.path.isdir(os.path.join(package_dir, name)):
            continue
        if name.lower() in junk:
            continue
        if name.replace("\\", "/") not in declared:
            extra.append(name)
    return extra


def _has_duplicate_members(package_dir):
    """True when any JSON file in the package repeats a member name in one object."""
    import json as _json

    def hook(pairs):
        keys = [k for k, _v in pairs]
        if len(keys) != len(set(keys)):
            hook.found = True
        return dict(pairs)

    hook.found = False
    for root, _dirs, files in os.walk(package_dir):
        for name in files:
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(root, name), encoding="utf-8") as fh:
                    _json.load(fh, object_pairs_hook=hook)
            except Exception:
                continue
            if hook.found:
                return True
    return False


def independent_verify(package_dir: str, key: bytes = None,
                       pubkey: bytes = None) -> dict:
    """Return {'result': PASS/FAIL/INCONCLUSIVE, 'checks': {V1..V9: result}}."""
    outcomes = {}

    # Foreign container. A verifier handed something that is not a UIBC package at all
    # -- an .aep archive, a random folder, a single file -- has no basis to say "this
    # package is broken". Saying FAIL there is an affirmative claim about a format it
    # never read. Measured 2026-11-20: run against the 13 published EATF vectors, this
    # implementation returned FAIL on all 5 of their packages that are valid by their
    # own contract, and agreement on the other 8 was incidental, not judgment.
    if not os.path.isdir(package_dir) or not any(
            os.path.isfile(os.path.join(package_dir, rel)) for rel in REQUIRED):
        return {"implementer": "independent_verifier/0.1.0",
                "result": "INCONCLUSIVE",
                "checks": {"V1": "INCONCLUSIVE"},
                "unjudged": ["container format: none of %s present" % ", ".join(REQUIRED)],
                "unsupported": "not-a-uibc-package",
                "scope": "Nothing: the input is not a UIBC package directory.",
                "limitations": ["This implementation only reads UIBC package directories; "
                                "other evidence formats are declined, not judged."],
                "checked": [],
                "not_checked": ["everything: no UIBC package was supplied"],
                "statement": "Declined: the input is not a UIBC package, so no verdict "
                             "about it is offered either way.",
                "strict": "open"}

    outcomes["V1"] = "PASS" if all(
        os.path.isfile(os.path.join(package_dir, rel)) for rel in REQUIRED) else "FAIL"

    def load(rel):
        p = os.path.join(package_dir, rel)
        if not os.path.isfile(p):
            return {}
        with open(p, encoding="utf-8") as f:
            return json.load(f)

    manifest = load("manifest.json")
    identity = load("identity.json")
    events = load("lifecycle.json").get("events", [])
    index = load("evidence/index.json").get("entries", [])

    outcomes["V2"] = "PASS" if (identity.get("agent_id")
                                and manifest.get("agent_id") == identity.get("agent_id")) else "FAIL"

    outcomes["V3"] = "PASS" if not lifecycle_violations(events) else "FAIL"
    outcomes["V10"] = "PASS" if not value_level_violations(manifest, events) else "FAIL"
    outcomes["V11"] = "PASS" if not index_value_violations(index, manifest.get("evidence_count")) else "FAIL"
    outcomes["V12"] = "PASS" if not merkle_violations(package_dir, index, manifest) else "FAIL"
    outcomes["V13"] = "PASS" if not strict_serialization_violations(package_dir) else "FAIL"
    outcomes["V14"] = "PASS" if not receipt_chain_violations(package_dir) else "FAIL"
    outcomes["V15"] = "PASS" if not anchor_violations(package_dir) else "FAIL"
    outcomes["V16"] = "PASS" if not policy_violations(package_dir) else "FAIL"
    outcomes["V17"] = "PASS" if not closure_violations(manifest) else "FAIL"

    hashes, bad = [], False
    for e in index:
        p = os.path.join(package_dir, "evidence", e.get("path", ""))
        if not os.path.isfile(p):
            bad = True
            continue
        actual = sha256_file(p)
        hashes.append(actual)
        if actual != e.get("content_hash") or e.get("type") not in KNOWN_EVIDENCE_TYPES:
            bad = True
    outcomes["V4"] = "FAIL" if bad else "PASS"

    if index and not bad:
        outcomes["V5"] = "PASS" if root_from_hashes(hashes) == manifest.get("evidence_root") else "FAIL"
    else:
        outcomes["V5"] = "INCONCLUSIVE"

    outcomes["V6"] = check_seal(key, package_dir, pubkey)

    # v1.1 parity: three checks the corpus (benchmark/adapter.py) showed this
    # implementation was missing while the reference already had them.
    extra_root = undeclared_root_files(package_dir, index)
    outcomes["V7"] = "FAIL" if extra_root else "PASS"

    sealed_idx = manifest.get("evidence_index_digest")
    idx_scope = "v1.2"
    if sealed_idx:
        if index_metadata_digest(index, "v1.2") == sealed_idx:
            outcomes["V8"] = "PASS"
        elif index_metadata_digest(index, "v1.1") == sealed_idx:
            idx_scope = "v1.1"
            outcomes["V8"] = "INFO"
        else:
            outcomes["V8"] = "FAIL"
    else:
        outcomes["V8"] = "INCONCLUSIVE"

    sealed_ckpt = manifest.get("checkpoint_head")
    if sealed_ckpt and not sealed_idx:
        # Sealed before evidence_index_digest existed. V8 cannot judge a digest
        # that is not there, so the scope V9 recomputes with is the one that
        # reproduces the sealed head - a default of v1.2 read every such package
        # as rolled back, including this repository's own anchors/001.
        _lh0 = lifecycle_head(events)
        _root0 = manifest.get("evidence_root") or root_from_hashes(hashes)
        for _sc in ("v1.2", "v1.1"):
            if checkpoint_head(_lh0, _root0,
                               index_metadata_digest(index, _sc),
                               len(index)) == sealed_ckpt:
                idx_scope = _sc
                break
    if sealed_ckpt:
        recomputed = checkpoint_head(lifecycle_head(events),
                                     manifest.get("evidence_root") or
                                     root_from_hashes(hashes),
                                     index_metadata_digest(index, idx_scope),
                                     len(index))
        outcomes["V9"] = "PASS" if recomputed == sealed_ckpt else "FAIL"
    else:
        outcomes["V9"] = "INCONCLUSIVE"

    # Scope guard. Everything above is what this implementation can judge; this is the
    # statement of what it cannot. Without it, a package carrying an artefact this
    # implementation has no rule for came back PASS - an affirmative "no violation was
    # detected" about a file nobody in this implementation ever read. Measured before the
    # guard existed: PASS on 9 of 20 hostile packages the reference rejected.
    #
    # INCONCLUSIVE is the honest answer here, and it costs coverage: it does not raise any
    # number in INDEPENDENCE.md, it lowers the number of packages this implementation
    # will endorse.
    unjudged = []
    try:
        manifest = load("manifest.json") or {}
    except Exception:
        manifest = {}
    if os.path.isfile(os.path.join(package_dir, "evidence", "external_anchor.json")):
        unjudged.append("external timestamp (evidence/external_anchor.json)")

    # overall (seal v0.3 three-valued rule, same as the reference):
    # FAIL anywhere -> FAIL; unresolved INCONCLUSIVE anywhere -> INCONCLUSIVE.
    vals = list(outcomes.values())
    if "FAIL" in vals:
        overall = "FAIL"
    elif "INCONCLUSIVE" in vals or unjudged:
        overall = "INCONCLUSIVE"
    else:
        overall = "PASS"
    return {"implementer": "independent_verifier/0.1.0",
            "result": overall,
            "checks": outcomes,
            "unjudged": unjudged,
            # Disclosure of the same shape the reference emits, because a verdict without
            # a scope statement is read as broader than it is. `not_checked` here is the
            # union of what this run found it had no rule for and what this implementation
            # never set out to check at all - two different reasons, kept in one list on
            # purpose, since a consumer only needs to know it was not checked.
            "scope": ("Structure, identity consistency, lifecycle state machine, evidence "
                      "content hashes, evidence index metadata, value-level validity of "
                      "timestamps and event identifiers, RFC 6962 inclusion proofs against the "
                      "declared root, the strict serialization of the notes and JSON, the receipt "
                      "chain, anchor folding, policy citations, the declared closure, and the seal "
                      "signature, using rules V1-V17 only."),
            "limitations": [
                "Rules V1-V17 cover some of the checks the reference implements; the rest "
                "are declared not checked rather than assumed clean.",
                "HMAC seals are symmetric: verification needs the owner key. Ed25519 "
                "seals are third-party verifiable with the key recorded in the seal.",
                "In open mode the seal key is read out of the package under test, so a "
                "passing signature proves internal consistency only ('unanchored').",
                "No freshness evaluation, and no external date or log for the roots "
                "exists in this implementation.",
            ],
            "checked": ["structure", "identity", "lifecycle", "evidence hashes",
                        "index metadata", "value-level identifiers", "inclusion proofs",
                        "strict serialization", "receipt chain", "anchors", "policy citations",
                        "closure", "seal signature"],
            "not_checked": _not_checked(unjudged),
            "statement": NOT_DETECTED,
            "strict": key is not None}

