"""DID support for uibc-core: `did:key` (offline) and the two HTTPS methods
`did:web` and `did:wba`, plus the seven China-registry methods in
`uibc_core.did_cn`.

Two groups, two rules
---------------------
`did:key` and `did:web` are resolved here: `did:key` needs no network at all,
`did:web` resolves to a document the controller publishes under their own
domain, so a third party can check our binding without trusting us.

The China-registry methods (`did:cn`, `did:ioa`, `did:cndid`, `did:ctid`,
`did:oan`, `did:cndomain`) live in `did_cn.py`. Their specifications are public
(see `docs/spec-sources/did-cn-specs.md` for URLs and byte counts, fetched
2026-11-24), which is why the earlier "no published specification" note in this
module is gone rather than softened -- a stale negative is still a false claim.
Each of them is supported at the level its own text allows: identifier ABNF
always, registry resolution only when the caller names the endpoint, and no
guessed default URL anywhere.

`did:wba` (ANP, `agentnetworkprotocol.com/zh/specs/did-method.html`) shares
`did:web`'s transport because its published read rule is the same shape:
replace `:` with `/` in the method-specific id, prepend `https://`, add
`/.well-known` when there is no path, append `/did.json`. Two differences are
refused rather than smoothed over:

  * the `e1_` path profile requires the DID document's top-level `proof` to
    verify as `DataIntegrityProof` + `eddsa-jcs-2022`. This build has no JCS
    canonicalisation, so it cannot verify that proof; a document without one
    is a DIDError, and a document with one is returned but the adapter stops
    at INCONCLUSIVE instead of claiming VERIFIED.
  * nothing here re-signs or writes; did:wba is read-only, like did:web.

Scope of this module
--------------------
Enough to (1) bind a UIBC agent identity to a DID and (2) verify an Ed25519
UIBC seal against the key the DID document publishes. It is not a general
DID resolver: no key rotation history, no deactivation, no JSON-LD
canonicalisation of arbitrary documents.
"""

import base64
import json
import ipaddress
import re
import socket
import urllib.parse
import urllib.request

from . import signing

__all__ = [
    "DIDError",
    "UnsupportedMethod",
    "parse",
    "did_web_url",
    "did_wba_url",
    "did_webvh_url",
    "resolve",
    "did_key_document",
    "did_key_from_ed25519",
    "document_ed25519_key",
    "resolve_ed25519_key",
    "verify_seal_with_did",
    "SUPPORTED_METHODS",
]

SUPPORTED_METHODS = ("key", "web", "jwk", "peer", "wba", "webvh", "pkh")

# did:method:specific-id  (specific-id is intentionally loose: each method has
# its own grammar and we validate per method below)
_DID_RE = re.compile(r"^did:([a-z0-9]+):([^:\s]+(?::[^:\s]+)*)$")

# multibase + multicodec prefix for an Ed25519 public key: 0xed 0x01
_ED25519_MULTICODEC = b"\xed\x01"
# multicodec prefix for an X25519 public key: 0xec 0x01 (did:peer E elements)
_X25519_MULTICODEC = b"\xec\x01"
# secp256k1-pub (0xe7) and p256-pub (0x1200, whose varint is 0x80 0x24): the two
# curves did:plc rotation keys use, and the two a did:key string most often
# carries outside the Ed25519 world. The method specification's table fixes the
# byte lengths -- 33 compressed bytes for both -- and a length that does not
# match MUST be refused rather than guessed at.
_SECP256K1_MULTICODEC = b"\xe7\x01"
_P256_MULTICODEC = b"\x80\x24"
# p384-pub (0x1201): 49 bytes, because a compressed P-384 point is a 1-byte prefix
# plus 48 bytes of x. Accepted since round 67 -- but only after the point is put
# back on the curve in uibc_core.p384, which is what a length check alone is not.
_P384_MULTICODEC = b"\x81\x24"

KEY_TYPES = {
    _ED25519_MULTICODEC: ("ed25519", 32, "Ed25519VerificationKey2020",
                          ("authentication", "assertionMethod")),
    _SECP256K1_MULTICODEC: ("secp256k1", 33, "Multikey",
                            ("authentication", "assertionMethod")),
    _P256_MULTICODEC: ("p256", 33, "Multikey", ("authentication", "assertionMethod")),
    _P384_MULTICODEC: ("p384", 49, "Multikey", ("authentication", "assertionMethod")),
    _X25519_MULTICODEC: ("x25519", 32, "Multikey", ("keyAgreement",)),
}
"""The did:key types this build derives documents for, by multicodec prefix.

The three with `authentication`/`assertionMethod` are the ones a signature can be
checked against; `x25519` is a key-agreement key and is given `keyAgreement` only,
because claiming authentication for a key no signature can be made under would be
a relationship the document cannot back. p384 is accepted, and its compressed
point is decoded and re-placed on secp384r1 before any document is built: a
49-byte blob is not a key just because it is 49 bytes long."""
_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class DIDError(ValueError):
    """Malformed DID or malformed DID document."""


class UnsupportedMethod(DIDError):
    """Method is well-formed but this module refuses to guess its rule."""


class NotSelfResolving(DIDError):
    """Well-formed, but the document cannot be derived from the identifier alone.

    The distinction is the whole point: a `did:peer:3` is not a malformed DID, it
    is a DID whose document lives with the counterparty. Reporting it as INVALID
    would be the third instance of the same collapse this project keeps catching.
    """


# --------------------------------------------------------------------------- #
# DID parsing
# --------------------------------------------------------------------------- #
def parse(did):
    """Split a DID into (method, method_specific_id) after validating its shape."""
    if not isinstance(did, str):
        raise DIDError("DID must be a string")
    m = _DID_RE.match(did)
    if not m:
        raise DIDError("not a DID: %r" % (did,))
    return m.group(1), m.group(2)


#: JWK members that only exist in a *private* key. A did:jwk that carries any of
#: them is not a public identifier -- it is a key leak, and refusing it is the
#: whole point of checking. `k` is listed because symmetric keys have no public
#: half at all, so nothing in a DID document could be verified with it.
_JWK_PRIVATE_MEMBERS = ("d", "p", "q", "dp", "dq", "qi", "oth", "k")

#: A did:jwk bigger than this is not a plausible identifier; it is either a
#: mistake or an attempt to make a resolver do work it did not agree to.
_MAX_JWK_BYTES = 4096


def did_jwk_document(did):
    """Build the document for `did:jwk` from the identifier alone -- no network.

    `did:jwk:<base64url(JWK)>` puts the key in the identifier, so "resolution" is
    decoding, not fetching. Two refusals matter:

    1. **Private key material.** Members like `d`/`p`/`q`/`k` never belong in an
       identifier. If present we refuse instead of silently publishing them in a
       document -- a resolver is the last place that should launder a key leak.
    2. **Size.** The JWK is capped so an over-long string cannot turn a local
       decode into an unbounded workspace.

    Nothing here claims the key is *controlled* by anyone: the document is the
    identifier, so the binding is arithmetic, not a registry statement. That is
    why this method can reach VERIFIED while the registry methods cannot.
    """
    method, ident = parse(did)
    if method != "jwk":
        raise UnsupportedMethod("did_jwk_document() only accepts did:jwk, got did:%s" % method)
    if not ident:
        raise DIDError("did:jwk has an empty JWK segment")
    blob = _b64url_decode(ident)
    if len(blob) > _MAX_JWK_BYTES:
        raise DIDError("did:jwk JWK is %d bytes, over the %d-byte cap"
                       % (len(blob), _MAX_JWK_BYTES))
    try:
        jwk = json.loads(blob.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DIDError("did:jwk segment is not a UTF-8 JSON object: %s" % (exc,)) from None
    if not isinstance(jwk, dict):
        raise DIDError("did:jwk segment must decode to a JSON object")
    if not isinstance(jwk.get("kty"), str) or not jwk.get("kty"):
        raise DIDError("did:jwk JWK has no 'kty' member")
    leaked = sorted(k for k in _JWK_PRIVATE_MEMBERS if k in jwk)
    if leaked:
        raise DIDError("did:jwk carries private key members %s; a DID is a public "
                       "identifier and must never be built from a private key"
                       % ", ".join(leaked))
    # Round 68: a `kty` and no private members is not yet a key. The coordinates
    # have to be a point, and the width has to be the width the curve names -- the
    # test that proved this used two identical 32-byte blobs as a P-256 key and
    # got a verification method back.
    from . import jwk_curves  # local import: jwk_curves imports this module's DIDError
    jwk_curves.validate(jwk)
    return {
        "@context": ["https://www.w3.org/ns/did/v1"],
        "id": did,
        "verificationMethod": [{
            "id": did + "#0",
            "type": "JsonWebKey2020",
            "controller": did,
            "publicKeyJwk": jwk,
        }],
    }


def _https_did_url(did, expected):
    method, ident = parse(did)
    if method != expected:
        raise UnsupportedMethod("this URL builder only accepts did:%s, got did:%s"
                                % (expected, method))
    segments = ident.split(":")
    host = segments[0].replace("%3A", ":").replace("%3a", ":")
    if not host:
        raise DIDError("did:%s has an empty host" % method)
    if len(segments) == 1:
        return "https://%s/.well-known/did.json" % host
    return "https://%s/%s/did.json" % (host, "/".join(segments[1:]))


def did_web_url(did):
    """Return the HTTPS URL where a `did:web` document must be published.

    did:web:example.com          -> https://example.com/.well-known/did.json
    did:web:example.com:user:al  -> https://example.com/user/al/did.json
    did:web:example.com%3A8443   -> https://example.com:8443/.well-known/did.json
    """
    return _https_did_url(did, "web")


def did_wba_url(did):
    """Return the HTTPS URL where a `did:wba` document must be published.

    Same rule as did:web, quoted from the ANP specification section 2.5.2:
    `did:wba:example.com` -> https://example.com/.well-known/did.json,
    `did:wba:example.com:user:alice` -> https://example.com/user/alice/did.json,
    and a percent-encoded port is decoded before the URL is built.
    """
    return _https_did_url(did, "wba")


# --------------------------------------------------------------------------- #
# Encoding helpers (stdlib only)
# --------------------------------------------------------------------------- #
def _b58decode(text):
    number = 0
    for char in text:
        index = _B58_ALPHABET.find(char)
        if index < 0:
            raise DIDError("invalid base58 character: %r" % (char,))
        number = number * 58 + index
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    # leading '1's are leading zero bytes
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + raw


def _b58encode(raw):
    number = int.from_bytes(raw, "big")
    out = ""
    while number:
        number, remainder = divmod(number, 58)
        out = _B58_ALPHABET[remainder] + out
    pad = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * pad + (out or "")


def _b64url_decode(text):
    if not isinstance(text, str) or not text:
        raise DIDError("empty base64url value")
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except (ValueError, TypeError) as exc:
        raise DIDError("invalid base64url value: %s" % (exc,)) from None


def _multibase_decode(value):
    """Decode a multibase string, returning (multicodec_prefix, raw_key)."""
    if not isinstance(value, str) or len(value) < 2:
        raise DIDError("invalid multibase value")
    prefix, body = value[0], value[1:]
    if prefix == "z":
        raw = _b58decode(body)
    elif prefix == "u":
        raw = _b64url_decode(body)
    else:
        raise DIDError("unsupported multibase prefix: %r" % (prefix,))
    return raw[:2], raw[2:]


# --------------------------------------------------------------------------- #
# Resolution
# --------------------------------------------------------------------------- #
def did_key_from_raw(prefix, raw, did=None):
    """Return the `did:key` string for a multicodec prefix and its public-key bytes."""
    if prefix not in KEY_TYPES:
        raise DIDError("unknown did:key multicodec prefix %s" % prefix.hex())
    expected = KEY_TYPES[prefix][1]
    if not isinstance(raw, (bytes, bytearray)) or len(raw) != expected:
        raise DIDError("did:key type %s carries %d bytes, got %r"
                       % (KEY_TYPES[prefix][0], expected, len(raw) if raw is not None else None))
    return did or ("did:key:z" + _b58encode(prefix + bytes(raw)))


def did_key_from_ed25519(public_key):
    """Return the `did:key` DID for a 32-byte Ed25519 public key."""
    return did_key_from_raw(_ED25519_MULTICODEC, public_key)


def did_key_document(public_key, did=None):
    """Build the W3C DID document for a did:key (Ed25519). Kept for callers."""
    return did_key_document_for(_ED25519_MULTICODEC, bytes(public_key), did)


def did_key_document_for(prefix, raw, did=None):
    """Derive the DID document for a did:key string, offline, from the bytes alone.

    `Multikey` with `publicKeyMultibase` is the form the ecosystem publishes for
    secp256k1 and P-256 -- a secp256k1 rotation key of the public atproto log used
    as this round's fixture appears in the directory's document exactly that way
    -- while Ed25519 keeps `Ed25519VerificationKey2020`, the form this build has
    emitted since the first did:key test.
    """
    if did is not None:
        # A caller may pass the DID it read from a document; if the bytes disagree
        # with that string the document would name a key it does not carry.
        expected = did_key_from_raw(prefix, raw)
        if did != expected:
            raise DIDError("the bytes give %s, not the supplied %s" % (expected, did))
    did = did_key_from_raw(prefix, raw, did)
    name, _length, method_type, relationships = KEY_TYPES[prefix]
    if prefix == _P384_MULTICODEC:
        # Length was checked by did_key_from_raw; this is the part a length check
        # cannot do. A refused point means no document, not a document with a key
        # nobody can ever use.
        from . import p384  # local import: p384 imports this module's DIDError
        p384.decompress(bytes(raw))
    fingerprint = did.split(":")[-1]
    key_id = did + "#" + fingerprint
    if prefix == _ED25519_MULTICODEC:
        context = ["https://www.w3.org/ns/did/v1",
                   "https://w3id.org/security/suites/ed25519-2020/v1"]
    else:
        context = ["https://www.w3.org/ns/did/v1",
                   "https://w3id.org/security/multikey/v1"]
    document = {
        "@context": context,
        "id": did,
        "verificationMethod": [{
            "id": key_id,
            "type": method_type,
            "controller": did,
            "publicKeyMultibase": "z" + _b58encode(prefix + bytes(raw)),
        }],
    }
    for relationship in relationships:
        document[relationship] = [key_id]
    return document


def did_key_curve(did):
    """Return (curve name, raw public-key bytes) for a did:key this build handles."""
    method, ident = parse(did)
    if method != "key":
        raise DIDError("not a did:key: %r" % (did,))
    prefix, raw = _multibase_decode(ident)
    if prefix not in KEY_TYPES:
        raise DIDError("unknown did:key multicodec prefix %s" % prefix.hex())
    name, expected, _type, _rel = KEY_TYPES[prefix]
    if len(raw) != expected:
        raise DIDError("did:key type %s carries %d bytes, got %d"
                       % (name, expected, len(raw)))
    return name, raw


def ecdsa_public_key(key):
    """(curve name, cryptography public key) for a secp256k1 or P-256 did:key.

    Accepts `did:key:z...` or the bare multibase `z...`. This is the one place the
    multicodec table is decoded, so did:plc rotation keys and did:key documents
    cannot drift apart.
    """
    from cryptography.hazmat.primitives.asymmetric import ec

    text = key[len("did:key:"):] if isinstance(key, str) and key.startswith("did:key:") else key
    if not isinstance(text, str) or not text.startswith("z"):
        raise DIDError("expected a base58btc multibase key, got %r" % (key,))
    prefix, raw = _multibase_decode(text)
    if prefix == _P256_MULTICODEC:
        return "p256", ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    if prefix == _SECP256K1_MULTICODEC:
        return "secp256k1", ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256K1(), raw)
    if prefix == _P384_MULTICODEC:
        return "p384", ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP384R1(), raw)
    raise DIDError("no ECDSA curve for multicodec prefix %s" % prefix.hex())


MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
"""Cap on a fetched DID document. A DID document is a key and some service
entries; 2 MiB is generous for that and small enough that a hostile or
misconfigured host cannot make the resolver hold an arbitrary amount of memory."""

_DENIED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost"}


def assert_public_host(url):
    """Refuse a did:web fetch target that is not a public host.

    Three limits, each stated rather than implied:

    * a literal IP that is loopback, private, link-local, multicast, reserved
      or unspecified is refused -- `did:web:127.0.0.1` must not make the
      resolver talk to a service on the caller's own machine;
    * `localhost` and `*.local` names are refused by name, since they resolve
      to the same place without looking like an address;
    * domain names are *not* DNS-resolved here: this function judges the name as
      written, so it stays offline and a test does not depend on a resolver.
      The name is resolved in `_refuse_if_not_global`, which runs on the path
      that is about to open a socket.
    """
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise DIDError("did:web must resolve over https, got %r" % (parsed.scheme or ""))
    host = parsed.hostname
    if not host:
        raise DIDError("did:web target has no host: %r" % url)
    host = host.lower()
    if host in _DENIED_HOSTNAMES or host.endswith(".local"):
        raise DIDError("did:web target %r is a local host and is refused" % host)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return  # a domain name; see the third limit above
    if (ip.is_loopback or ip.is_private or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified):
        raise DIDError("did:web target %r is not a public address" % host)


def enforce_size(content_length, body):
    """Refuse a DID document above ``MAX_DOCUMENT_BYTES``.

    Both checks are kept: a declared Content-Length is refused before the body
    is read, and the body is refused after reading one byte past the cap, since
    a host is free to declare nothing or declare a small number and send more.
    """
    if content_length is not None:
        try:
            declared = int(content_length)
        except (TypeError, ValueError):
            declared = None
        if declared is not None and declared > MAX_DOCUMENT_BYTES:
            raise DIDError("did:web document declares %d bytes, over the %d-byte cap"
                           % (declared, MAX_DOCUMENT_BYTES))
    if len(body) > MAX_DOCUMENT_BYTES:
        raise DIDError("did:web document exceeds the %d-byte cap" % MAX_DOCUMENT_BYTES)


def _refuse_if_not_global(host):
    """Resolve ``host`` and refuse it unless every address it answers with is public.

    ``assert_public_host`` judges the *name*: it cannot see that
    ``evil.example`` resolves to ``127.0.0.1``. This is the second chance, and it
    is deliberately split out rather than folded into ``assert_public_host``:

    * it is only called on the path that is about to open a socket, so the
      purely syntactic tests stay offline and deterministic;
    * a name that does not resolve is refused rather than allowed through --
      "we could not look" is not "it is fine".

    What this does *not* claim: the connection itself resolves the name again,
    so a record that changes between this call and the connect (DNS rebinding)
    is not caught here. Narrowing the gap to one syscall is the honest limit of
    a check at this layer; closing it needs the connected peer address, which
    belongs to the transport.
    """
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise DIDError("did:web host %r does not resolve: %s" % (host, exc)) from None
    if not infos:
        raise DIDError("did:web host %r resolves to nothing" % host)
    for info in infos:
        text = str(info[4][0]).split("%")[0]
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            raise DIDError("did:web host %r resolved to %r, which is not an address"
                           % (host, text)) from None
        if (address.is_loopback or address.is_private or address.is_link_local
                or address.is_multicast or address.is_reserved
                or address.is_unspecified or not address.is_global):
            raise DIDError("did:web host %r resolves to the non-public address %s"
                           % (host, address))


class _NoDowngradeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow redirects only when they stay on https and stay public.

    urllib follows redirects by default, including a 302 from https down to
    plain http. For a resolver that is a silent downgrade of the whole
    guarantee: the document would arrive unauthenticated on the wire. A
    downgrade is refused rather than followed, and every hop is re-checked
    against the same host rule as the first request.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = (newurl or "").strip()
        # A Location header may be relative; urllib resolves it against the
        # request URL after this returns, so resolve it here with the same rule
        # before judging scheme and host. Judging the raw value would refuse a
        # legitimate relative hop.
        if target and not urllib.parse.urlsplit(target).scheme:
            base = req.get_full_url() if req is not None else ""
            target = urllib.parse.urljoin(base, target)
        if not target.lower().startswith("https://"):
            raise DIDError("did:web redirect to %r refused: not https" % target)
        assert_public_host(target)
        _refuse_if_not_global(urllib.parse.urlsplit(target).hostname or "")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_json(url, timeout):
    assert_public_host(url)
    _refuse_if_not_global(urllib.parse.urlsplit(url).hostname or "")
    request = urllib.request.Request(url, headers={
        "Accept": "application/did+ld+json, application/json",
        "User-Agent": "uibc-core-did/0.1",
    })
    opener = urllib.request.build_opener(_NoDowngradeRedirect())
    with opener.open(request, timeout=timeout) as response:  # nosec B310 - https enforced above
        body = response.read(MAX_DOCUMENT_BYTES + 1)
        enforce_size(response.headers.get("Content-Length"), body)
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DIDError("document at %s is not JSON: %s" % (url, exc)) from None


def _wba_e1_profile(did):
    """True when a did:wba identifier uses the `e1_` path profile.

    The profile is a path segment that begins with `e1_`; the ANP text ties extra
    proof requirements to that shape and to nothing else.
    """
    _, ident = parse(did)
    return any(segment.startswith("e1_") for segment in ident.split(":")[1:])


def did_webvh_url(did_string):
    """`did:webvh:...` -> the `did.jsonl` location (implemented in did_webvh)."""
    from . import did_webvh  # local import: did_webvh imports this module
    return did_webvh.did_webvh_url(did_string)


def _fetch_text(url, timeout):
    """Fetch a `did.jsonl`, with the same host and size rules as the JSON path."""
    assert_public_host(url)
    _refuse_if_not_global(urllib.parse.urlsplit(url).hostname or "")
    request = urllib.request.Request(url, headers={
        "Accept": "text/plain, application/jsonl, application/octet-stream",
        "User-Agent": "uibc-core-did/0.1",
    })
    opener = urllib.request.build_opener(_NoDowngradeRedirect())
    with opener.open(request, timeout=timeout) as response:  # nosec B310 - https enforced above
        body = response.read(MAX_DOCUMENT_BYTES + 1)
        enforce_size(response.headers.get("Content-Length"), body)
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DIDError("the log at %s is not UTF-8 text: %s" % (url, exc)) from None


def resolve(did, timeout=10, fetcher=None, endpoint=None, with_result=False):
    """Resolve a DID to a document.

    `fetcher(url, timeout)` is injectable for tests. `endpoint` is used only by
    the registry-resolved China methods, and is never defaulted.

    `with_result=True` returns the method's full verification result instead of
    the bare document, for callers that must report *what was verified*
    (`did:webvh` returns the signature/witness evidence it actually checked).
    """
    method, ident = parse(did)
    if method == "key":
        prefix, raw = _multibase_decode(ident)
        if prefix not in KEY_TYPES:
            raise DIDError("did:key multicodec prefix %s is not one of %s"
                           % (prefix.hex(), ", ".join(sorted(v[0] for v in KEY_TYPES.values()))))
        expected = KEY_TYPES[prefix][1]
        if len(raw) != expected:
            raise DIDError("did:key type %s carries %d bytes, got %d"
                           % (KEY_TYPES[prefix][0], expected, len(raw)))
        return did_key_document_for(prefix, raw, did)
    if method == "jwk":
        return did_jwk_document(did)
    if method == "peer":
        from . import did_peer  # local import: did_peer imports this module's helpers
        return did_peer.resolve(did)
    if method == "pkh":
        from . import did_pkh  # local import: did_pkh imports this module's helpers
        return did_pkh.resolve(did)
    if method in ("web", "wba"):
        url = _https_did_url(did, method)
        if not url.startswith("https://"):
            raise DIDError("did:%s must resolve over https" % method)
        # The host policy belongs to the resolution contract, not to the transport.
        # It used to live only inside _fetch_json, so any caller that injected its
        # own fetcher (tests, the bench's local-server cases, adapters) resolved
        # did:web:127.0.0.1 happily -- the check applied or not depending on which
        # code path carried the bytes. Same argument for the size cap below.
        assert_public_host(url)
        document = (fetcher or _fetch_json)(url, timeout)
        if not isinstance(document, dict):
            raise DIDError("did:%s document must be a JSON object" % method)
        if len(json.dumps(document).encode("utf-8")) > MAX_DOCUMENT_BYTES:
            raise DIDError("did:%s document exceeds the %d-byte cap (measured after transport)"
                           % (method, MAX_DOCUMENT_BYTES))
        if document.get("id") != did:
            raise DIDError("document id %r does not match %r"
                           % (document.get("id"), did))
        if method == "wba" and _wba_e1_profile(did):
            # ANP 2.5.2 requires a DataIntegrityProof/eddsa-jcs-2022 over the
            # e1_ path profile. Absence is a defect; presence is not evidence
            # here, because this build cannot canonicalise JCS. The adapter
            # therefore stops at INCONCLUSIVE for this shape.
            if not document.get("proof"):
                raise DIDError("did:wba e1_ document carries no proof; the "
                               "specification requires DataIntegrityProof/"
                               "eddsa-jcs-2022")
        return document
    if method == "webvh":
        from . import did_webvh  # local import: it imports this module's helpers
        url = did_webvh.did_webvh_url(did)
        if not url.startswith("https://"):
            raise DIDError("did:webvh must resolve over https")
        assert_public_host(url)
        result = did_webvh.resolve(did, timeout=timeout, fetcher=fetcher)
        return result if with_result else result["document"]
    from . import did_cn  # local import: did_cn imports this module's helpers
    if method in did_cn.METHODS:
        return did_cn.resolve(did, endpoint=endpoint, timeout=timeout, fetcher=fetcher)
    raise UnsupportedMethod(
        "did:%s has no published resolution rule in this build; supported: %s"
        % (method, ", ".join("did:" + m for m in SUPPORTED_METHODS + did_cn.METHODS)))


def document_ed25519_key(document):
    """Return (public_key_bytes, verification_method_id) from a DID document."""
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    methods = document.get("verificationMethod")
    if isinstance(methods, dict):
        methods = [methods]
    if not isinstance(methods, list):
        raise DIDError("DID document has no verificationMethod array")
    for method in methods:
        if not isinstance(method, dict):
            continue
        kid = method.get("id")
        multibase = method.get("publicKeyMultibase")
        if multibase:
            prefix, raw = _multibase_decode(multibase)
            if prefix == _ED25519_MULTICODEC and len(raw) == 32:
                return raw, kid
            continue
        jwk = method.get("publicKeyJwk")
        if isinstance(jwk, dict) and jwk.get("kty") == "OKP" \
                and jwk.get("crv") == "Ed25519":
            raw = _b64url_decode(jwk.get("x"))
            if len(raw) == 32:
                return raw, kid
            continue
        hex_key = method.get("publicKeyHex")
        if isinstance(hex_key, str) and len(hex_key) == 64:
            try:
                return bytes.fromhex(hex_key), kid
            except ValueError:
                continue
    raise DIDError("no usable Ed25519 verification method in DID document")


def resolve_ed25519_key(did, timeout=10, fetcher=None, endpoint=None):
    """Resolve a DID and return its Ed25519 key as (public_key, kid)."""
    return document_ed25519_key(resolve(did, timeout=timeout, fetcher=fetcher,
                                        endpoint=endpoint))


def verify_seal_with_did(did, identity, manifest, sig_b64, lifecycle=None,
                         timeout=10, fetcher=None):
    """Verify a UIBC Ed25519 seal against the key published by `did`.

    Returns (ok, kid). `ok=False` also covers an unresolvable or keyless DID --
    callers that need to tell the cases apart should call
    resolve_ed25519_key() themselves first.
    """
    public_key, kid = resolve_ed25519_key(did, timeout=timeout, fetcher=fetcher)
    return signing.ed_seal_verify(public_key, identity, manifest, sig_b64,
                                  lifecycle=lifecycle), kid

