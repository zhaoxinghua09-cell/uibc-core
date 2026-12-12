"""`did:webvh` — did:web plus a hash-chained, versioned log (DIF v1.0).

What this module verifies, and what it deliberately does not:

  verified here
    * every entry's `entryHash`, recomputed over RFC 8785 (JCS) canonicalisation
      of the entry with the `proof` removed and `versionId` replaced by its
      predecessor (the SCID for the first entry, the previous `versionId` after);
    * `versionId` shape and numbering: `N-<multihash>`, exactly one dash, `N`
      starting at 1 and incrementing by one, no gaps;
    * `versionTime`: UTC with explicit `Z`, strictly increasing, not more than
      five minutes in the future;
    * the SCID: recomputed from the first entry with the `{SCID}` placeholders
      restored, and required to appear in every entry's `state.id`;
    * the `parameters` rules that make pre-rotation non-bypassable: once
      `nextKeyHashes` is non-empty, every later entry must carry an explicit
      `updateKeys`, and every key in it must hash into the prior `nextKeyHashes`.

  verified here (since the eddsa-jcs-2022 path landed)
    * the Data Integrity proof on every entry, verified with the key that the
      active `updateKeys` authorize -- current entry's keys while pre-rotation
      is live, the previous entry's keys otherwise;
    * witness proofs from `did-witness.json` against the active threshold, one
      count per distinct witness, with a proof for version N covering all
      earlier versions.

  what remains outside
    * nothing about the DID's *host*: HTTPS + the public-host rule only say the
      bytes came from that domain through a certificate this machine trusts.
      `did:webvh` inherits that trust from `did:web`, and this module does not
      pretend to have more.

The point of splitting the two lists is the same one that runs through this
repository: "the hashes line up" and "the right key signed it" are different
claims, and a reader is entitled to know which one was measured.
"""
import json
import re

from . import did

__all__ = [
    "WebVHError",
    "WitnessRequired",
    "JCSError",
    "jcs",
    "entry_hash",
    "scid_of",
    "verify_log",
    "did_webvh_url",
]

MAX_LOG_BYTES = 4 * 1024 * 1024
"""A did.jsonl is one line per version. 4 MiB is far more versions than any DID
has produced; the cap exists so a hostile host cannot stream forever."""

MAX_FUTURE_SECONDS = 300

_VERSION_ID_RE = re.compile(r"^(\d+)-([1-9A-HJ-NP-Za-km-z]+)$")
_SCID_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{40,120}$")
_TIME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z$")


class WebVHError(did.DIDError):
    """A did:webvh log that does not hold up. Never silently downgraded."""


class WitnessRequired(WebVHError):
    """The log declares a witness threshold and no `did-witness.json` was given."""


class JCSError(WebVHError):
    """Input this build's canonicaliser refuses rather than guesses about."""


# --------------------------------------------------------------------------- #
# RFC 8785 (JCS) — the subset a DID log can contain
# --------------------------------------------------------------------------- #
def _jcs_string(value):
    out = ['"']
    for char in value:
        code = ord(char)
        if char == '"':
            out.append('\\"')
        elif char == "\\":
            out.append("\\\\")
        elif code < 0x20:
            escapes = {"\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r",
                       "\t": "\\t"}
            out.append(escapes.get(char, "\\u%04x" % code))
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _jcs_number(value):
    if isinstance(value, bool):
        raise JCSError("bool is not a number")
    if isinstance(value, int):
        return str(value)
    raise JCSError("this build canonicalises integers only, got %r; RFC 8785 "
                   "requires ECMAScript number formatting for floats and a "
                   "guess here would change the hash" % (value,))


def jcs(value):
    """Canonical JSON per RFC 8785, for the value shapes a DID log contains.

    Refuses floats and non-string object keys instead of picking a formatting
    for them: either choice would silently change an `entryHash`, and a hash
    that is merely plausible is worse than one that refuses.
    """
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _jcs_number(value)
    if isinstance(value, str):
        return _jcs_string(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(jcs(item) for item in value) + "]"
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise JCSError("object keys must be strings, got %r" % (key,))
        # RFC 8785 sorts by UTF-16 code units; for keys above the BMP this
        # differs from code-point order, so sort on the encoded units.
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(_jcs_string(k) + ":" + jcs(value[k]) for k in keys) + "}"
    raise JCSError("cannot canonicalise %s" % type(value).__name__)


# --------------------------------------------------------------------------- #
# multihash / base58btc
# --------------------------------------------------------------------------- #
def _multihash_sha256(data):
    import hashlib
    digest = hashlib.sha256(data).digest()
    return b"\x12\x20" + digest  # sha2-256, 32 bytes


def _b58encode(raw):
    return did._b58encode(raw)


def _digest_of(entry):
    return _b58encode(_multihash_sha256(jcs(entry).encode("utf-8")))


def entry_hash(entry, predecessor_version_id):
    """`base58btc(multihash(sha256(JCS(entry))))` with the chaining substitution."""
    if not isinstance(entry, dict):
        raise WebVHError("a log entry must be a JSON object")
    body = {k: v for k, v in entry.items() if k != "proof"}
    body["versionId"] = predecessor_version_id
    return _digest_of(body)


def _restore_scid_placeholders(value, scid):
    if isinstance(value, str):
        # The placeholder was written *into* strings ("did:webvh:{SCID}:host"),
        # so putting it back is a substitution, not an equality test. Matching
        # only whole strings would recompute a different hash for every DID.
        return value.replace(scid, "{SCID}") if scid else value
    if isinstance(value, list):
        return [_restore_scid_placeholders(v, scid) for v in value]
    if isinstance(value, dict):
        return {k: _restore_scid_placeholders(v, scid) for k, v in value.items()}
    return value


def scid_of(first_entry):
    """Recompute the SCID from the first entry, with `{SCID}` put back."""
    body = {k: v for k, v in first_entry.items() if k != "proof"}
    body = _restore_scid_placeholders(body, body.get("parameters", {}).get("scid", ""))
    body["versionId"] = "{SCID}"
    return _digest_of(body)


# --------------------------------------------------------------------------- #
# The log
# --------------------------------------------------------------------------- #
def did_webvh_url(did_string):
    """`did:webvh:<scid>:<host>[:path]` -> the `did.jsonl` location."""
    method, ident = did.parse(did_string)
    if method != "webvh":
        raise did.UnsupportedMethod("did_webvh_url() only accepts did:webvh, got did:%s"
                                    % method)
    segments = ident.split(":")
    if len(segments) < 2:
        raise WebVHError("did:webvh needs an SCID and a host")
    scid, host = segments[0], segments[1].replace("%3A", ":").replace("%3a", ":")
    if not _SCID_RE.match(scid):
        raise WebVHError("did:webvh SCID is not base58btc: %r" % (scid,))
    if not host:
        raise WebVHError("did:webvh has an empty host")
    tail = "/".join(segments[2:])
    base = "https://%s" % host
    if tail:
        return "%s/%s/did.jsonl" % (base, tail)
    return "%s/.well-known/did.jsonl" % base


def _parse_time(text, label):
    match = _TIME_RE.match(text or "")
    if not match:
        raise WebVHError("%s %r is not a UTC ISO-8601 timestamp with explicit Z"
                         % (label, text))
    import datetime
    try:
        return datetime.datetime(*(int(g) for g in match.groups()),
                                 tzinfo=datetime.timezone.utc)
    except ValueError as exc:
        raise WebVHError("%s %r is not a real date: %s" % (label, text, exc)) from None


def verify_log(text, did_string, witness=None):
    """Verify a `did.jsonl` against the DID it is supposed to describe.

    `witness` is the parsed `did-witness.json` (a list of
    `{"versionId": ..., "proof": {...}}` objects) or None. A log whose active
    parameters require witnessing and that arrives without it raises
    WitnessRequired rather than resolving on the controller's word alone.

    Returns a dict: the latest DID document, its metadata, how many entries were
    checked, and `signatures_verified` — which is now the *measured* answer,
    not a constant. Raises WebVHError on any structural or signature failure.
    """
    if not isinstance(text, str):
        raise WebVHError("the log must be text")
    if len(text.encode("utf-8")) > MAX_LOG_BYTES:
        raise WebVHError("the log exceeds the %d-byte cap" % MAX_LOG_BYTES)
    lines = [line for line in text.split("\n") if line.strip()]
    if not lines:
        raise WebVHError("the log is empty")

    method, ident = did.parse(did_string)
    if method != "webvh":
        raise did.UnsupportedMethod("verify_log() only accepts did:webvh")
    did_scid = ident.split(":")[0]

    witness_config = {}
    entries = []
    for index, line in enumerate(lines, start=1):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise WebVHError("entry %d is not JSON: %s" % (index, exc)) from None
        if not isinstance(entry, dict):
            raise WebVHError("entry %d is not an object" % index)
        entries.append(entry)

    parameters = {}
    previous_version_id = did_scid
    previous_time = None
    versions = []
    now = _now_utc()

    for index, entry in enumerate(entries, start=1):
        version_id = entry.get("versionId")
        match = _VERSION_ID_RE.match(version_id or "")
        if not match:
            raise WebVHError("entry %d versionId %r is not N-<multihash> with exactly "
                             "one dash" % (index, version_id))
        number, claimed_hash = int(match.group(1)), match.group(2)
        if number != index:
            raise WebVHError("entry %d carries version number %d; versions must be "
                             "consecutive from 1, so a gap or a repeat terminates "
                             "resolution" % (index, number))

        # `parameters` in an entry are the ones that take effect from it onward.
        incoming = entry.get("parameters", {})
        if not isinstance(incoming, dict):
            raise WebVHError("entry %d parameters must be an object" % index)
        prior_parameters = parameters
        parameters = dict(parameters)
        parameters.update(incoming)
        if "scid" in incoming and index != 1:
            raise WebVHError("entry %d sets scid; it MUST appear only in the first entry"
                             % index)

        computed = entry_hash(entry, previous_version_id)
        if computed != claimed_hash:
            raise WebVHError("entry %d entryHash mismatch: claimed %s, computed %s "
                             "(the log is chained, so a rewrite here breaks every "
                             "later version too)" % (index, claimed_hash, computed))

        version_time = _parse_time(entry.get("versionTime"), "entry %d versionTime" % index)
        if previous_time is not None and version_time <= previous_time:
            raise WebVHError("entry %d versionTime %s is not strictly after the previous "
                             "entry's %s" % (index, entry.get("versionTime"), previous_time))
        if (version_time - now).total_seconds() > MAX_FUTURE_SECONDS:
            raise WebVHError("entry %d versionTime is more than %d seconds in the future"
                             % (index, MAX_FUTURE_SECONDS))
        previous_time = version_time

        state = entry.get("state")
        if not isinstance(state, dict):
            raise WebVHError("entry %d has no state object" % index)
        state_id = state.get("id")
        if not isinstance(state_id, str):
            raise WebVHError("entry %d state.id is missing" % index)
        try:
            state_method, state_ident = did.parse(state_id)
        except did.DIDError as exc:
            raise WebVHError("entry %d state.id does not parse: %s" % (index, exc)) from None
        if state_method != "webvh":
            raise WebVHError("entry %d state.id is not a did:webvh" % index)
        if state_ident.split(":")[0] != did_scid:
            raise WebVHError("entry %d state.id %r does not carry the SCID %r this DID "
                             "names; every entry is checked, not just the first"
                             % (index, state_id, did_scid))

        _check_pre_rotation(index, prior_parameters, incoming)

        # Authorized keys: while pre-rotation is live the entry's own set is
        # authoritative (its explicitness is already enforced above); otherwise
        # the previous entry's set is, which is what makes an update key unable
        # to authorize itself into existence.
        if prior_parameters.get("nextKeyHashes"):
            authorized = incoming.get("updateKeys", [])
        elif index == 1:
            authorized = incoming.get("updateKeys", [])
        else:
            authorized = prior_parameters.get("updateKeys", [])
        if not authorized:
            raise WebVHError("entry %d has no authorized update key; a log whose "
                             "updateKeys are empty can be deactivated but not "
                             "extended" % index)
        _verify_entry_proof(index, entry, authorized)

        if "witness" in incoming:
            witness_config = incoming.get("witness") or {}

        versions.append({"versionId": version_id, "versionTime": entry.get("versionTime"),
                         "state": state})
        previous_version_id = version_id

    scid = parameters.get("scid")
    if not scid:
        raise WebVHError("the first entry carries no scid parameter")
    if scid != did_scid:
        raise WebVHError("the log's scid %r is not the one the DID names (%r)"
                         % (scid, did_scid))
    recomputed = scid_of(entries[0])
    if recomputed != scid:
        raise WebVHError("SCID mismatch: the first entry hashes to %s, the DID claims "
                         "%s; the inception event was altered" % (recomputed, scid))

    method_parameter = parameters.get("method")
    if method_parameter != "did:webvh:0.5" and method_parameter != "did:webvh:1.0":
        raise WebVHError("method parameter %r is not a version this build knows "
                         "(%s)" % (method_parameter, "did:webvh:0.5, did:webvh:1.0"))

    witness_report = _verify_witnesses(versions, entries, witness_config, witness)

    return {
        "document": versions[-1]["state"],
        "versions": len(versions),
        "latest": versions[-1],
        "scid": scid,
        "parameters": parameters,
        "signatures_verified": True,
        "unverified": [],
        "witness": witness_report,
    }


def _check_pre_rotation(index, prior_parameters, incoming):
    """Pre-rotation is a commitment: it cannot be inherited away.

    `prior_parameters` is the set active *before* this entry, which is where the
    commitment lives; the entry's own parameters do not get to relax it.
    """
    committed = prior_parameters.get("nextKeyHashes", [])
    if not committed:
        return
    if index == 1:
        return
    if "updateKeys" not in incoming:
        raise WebVHError("entry %d omits updateKeys while pre-rotation is active; "
                         "inheritance is never permitted here because it would defeat "
                         "the commitment made by the previous entry" % index)
    if "nextKeyHashes" not in incoming:
        raise WebVHError("entry %d omits nextKeyHashes while pre-rotation is active; "
                         "setting it to [] is the only way to end the commitment, and "
                         "that has to be written down" % index)
    update_keys = incoming.get("updateKeys")
    if not isinstance(update_keys, list):
        raise WebVHError("entry %d updateKeys must be an array" % index)
    for key in update_keys:
        if not isinstance(key, str):
            raise WebVHError("entry %d updateKeys holds a non-string key" % index)
        if _hash_multikey(key) not in committed:
            raise WebVHError("entry %d introduces update key %r whose hash is not in the "
                             "previous entry's nextKeyHashes" % (index, key))


def _verify_entry_proof(index, entry, authorized):
    """Every listed proof must verify, under a key the active set authorizes."""
    from . import di_eddsa

    proofs = entry.get("proof")
    if proofs is None:
        raise WebVHError("entry %d carries no proof; a did:webvh log entry is "
                         "signed by the key authorized to update it" % index)
    if isinstance(proofs, dict):
        proofs = [proofs]
    if not isinstance(proofs, list) or not proofs:
        raise WebVHError("entry %d proof must be an object or a non-empty array"
                         % index)
    for proof in proofs:
        try:
            di_eddsa.verify({k: v for k, v in entry.items() if k != "proof"}, proof)
        except di_eddsa.DIError as exc:
            raise WebVHError("entry %d proof does not hold: %s" % (index, exc)) from None
        method = proof.get("verificationMethod")
        # The log names an update key by its multikey; some writers spell it as
        # a did:key URL. Both are compared as strings on purpose: the key that
        # signs must be byte-identical to the one the parameters publish.
        if method not in authorized and ("did:key:" + str(method)) not in authorized:
            raise WebVHError("entry %d is signed by %r, which is not one of the "
                             "active updateKeys %r" % (index, method, authorized))


def _verify_witnesses(versions, entries, config, witness):
    """Threshold check over `did-witness.json`, per published version."""
    from . import di_eddsa

    declared = (config or {}).get("witnesses") or []
    if not declared and not (config or {}).get("threshold"):
        return {"active": False, "threshold": None, "checked_entries": 0}
    threshold = config.get("threshold")
    if not isinstance(threshold, int) or threshold < 1:
        raise WebVHError("witness.threshold %r is not a positive integer" % (threshold,))
    if not isinstance(declared, list) or not declared:
        raise WebVHError("the log declares a witness threshold but no witnesses")
    if witness is None:
        raise WitnessRequired("the log requires witnessing (threshold %d of %d), "
                              "but no did-witness.json was supplied; resolving on "
                              "the controller's word alone is exactly what witnesses "
                              "exist to prevent" % (threshold, len(declared)))

    records = witness.get("proofs") if isinstance(witness, dict) else witness
    if not isinstance(records, list):
        raise WebVHError("did-witness.json must be a list of versionId/proof entries")

    order = {v["versionId"]: i for i, v in enumerate(versions, start=1)}
    weights = {}
    declared_keys = {}
    for item in declared:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise WebVHError("a witness entry needs an id")
        weights[item["id"]] = item.get("weight", 1)
        try:
            declared_keys[item["id"]] = di_eddsa.public_key_from_verification_method(
                item["id"])
        except di_eddsa.DIError as exc:
            raise WebVHError("declared witness %r is not a usable did:key: %s"
                             % (item["id"], exc)) from None

    # A valid proof for version N approves every earlier published version, and
    # the reference implementation signs {"versionId": <its own versionId>} —
    # that object, not the whole record, is the signed document.
    approved_through = {}
    for record in records:
        if not isinstance(record, dict):
            raise WebVHError("did-witness.json holds a non-object entry")
        version = record.get("versionId")
        if version not in order:
            # Proofs for unpublished entries are ignored, and by the
            # specification they carry no implication for earlier versions.
            continue
        proofs = record.get("proof")
        if isinstance(proofs, dict):
            proofs = [proofs]
        if not isinstance(proofs, list):
            continue
        for proof in proofs:
            if not isinstance(proof, dict):
                continue
            try:
                key = di_eddsa.public_key_from_verification_method(
                    proof.get("verificationMethod"), require_self_contained=True)
                di_eddsa.verify({"versionId": version}, proof, public_key=key)
            except di_eddsa.DIError:
                continue  # a discarded proof never counts toward a threshold
            for witness_id, declared_key in declared_keys.items():
                if declared_key == key:
                    if order[version] > approved_through.get(witness_id, 0):
                        approved_through[witness_id] = order[version]
                    break

    checked = 0
    for index in range(1, len(versions) + 1):
        active_here = _witness_active_at(entries, index)
        if not active_here:
            continue
        checked += 1
        counted = sum(weights[wid] for wid, through in approved_through.items()
                      if through >= index)
        if counted < threshold:
            raise WebVHError("entry %d needs %d witness weight, %d verified: a "
                             "threshold not met is not a weaker threshold"
                             % (index, threshold, counted))
    return {"active": True, "threshold": threshold, "checked_entries": checked}


def _witness_active_at(entries, index):
    """Witness configuration in force for entry `index` (1-based)."""
    config = {}
    for position, entry in enumerate(entries, start=1):
        if position > index:
            break
        incoming = entry.get("parameters") or {}
        if "witness" in incoming:
            config = incoming.get("witness") or {}
    return bool(config.get("threshold"))


def _hash_multikey(multikey):
    return _b58encode(_multihash_sha256(multikey.encode("utf-8")))


def _now_utc():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc)


def did_witness_url(did_string):
    """`did:webvh:...` -> the `did-witness.json` location."""
    return did_webvh_url(did_string)[:-len("did.jsonl")] + "did-witness.json"


def resolve(did_string, timeout=10, fetcher=None):
    """Resolve a `did:webvh` and return the full verification result.

    The log is fetched first, then -- only if the log declares an active
    witness threshold -- `did-witness.json` is fetched from the sibling
    location and the witness check is run. Fetching the witness file
    unconditionally would leak a request for a file the DID never claims to
    have, so the second request is driven by what the log says.
    """
    fetch = fetcher or did._fetch_text
    log_url = did_webvh_url(did_string)
    if not log_url.startswith("https://"):
        raise WebVHError("did:webvh must resolve over https")
    did.assert_public_host(log_url)
    text = fetch(log_url, timeout)
    if isinstance(text, dict):
        raise WebVHError("did:webvh needs the did.jsonl text, not a parsed object")
    try:
        return verify_log(text, did_string)
    except WitnessRequired:
        witness_url = did_witness_url(did_string)
        did.assert_public_host(witness_url)
        raw = fetch(witness_url, timeout)
        if isinstance(raw, dict):
            witness = raw
        else:
            try:
                witness = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise WebVHError("did-witness.json is not JSON: %s" % exc) from None
        return verify_log(text, did_string, witness=witness)
