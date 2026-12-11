"""F6: is the key that sealed this package still a key at all? (check S20)

Until this module, ``verify()`` checked that a seal's signature was valid and
that its ``key_id`` matched the recorded public key, and nothing else about the
key. A package sealed with a key its owner had publicly revoked verified
exactly like one sealed the day before the revocation. The pieces existed in
adjacent modules -- an authority-history state machine, peer revocation-list
readers -- but none of them touched a seal.

No third format. The chain a verifier is handed is the delta revocation list
this package already reads (:mod:`uibc_core.revocation_delta`): signed lists,
``{"roots": [...], "lists": [{"body", "sig"}, ...]}``, a ``key`` entry that may
carry a ``successor``, roots pinned by the verifier and never read out of a
list. That reuse is exact rather than approximate: a delta ``key`` id is the
SHA-256 hex of the raw Ed25519 public key, and so is
:func:`uibc_core.signing.ed_key_id`. An HMAC seal's ``key_id`` (SHA-256 of the
owner secret) is the same shape and can be named by the same entry kind.

The verdict rule, stated once, here, because the interesting case is the one
people guess at:

    chain refused (bad signature, signer not a root, rollback, gap,
        repeated entry, ...)          FAIL, naming the refusal code
    chain head != the head pinned
        out of band                    FAIL
    seal key revoked, and the signed
        manifest's own ``created_at``
        is at or after ``revokedAt``   FAIL -- revoked at sealing, by the
                                       package's own signed claim, and no
                                       verified seal token says otherwise
    seal key revoked, and a verified
        RFC 3161 token over
        ``signatures/seal.json`` dates
        the seal before ``revokedAt``  PASS -- sealed before, and a third
                                       party, not the sealer, says so. The
                                       token outranks the manifest's own
                                       date in both directions: a skewed or
                                       future-dated manifest does not undo
                                       an independent witness
    seal key revoked, anything else    INCONCLUSIVE, reported as
                                       NOT EVALUABLE (HOLD)
    chain required but absent, empty,
        stale past the caller's age
        limit, or dated in the future  INCONCLUSIVE, never PASS
    seal key not revoked in an
        authenticated, current chain   PASS

Why the middle case is not a pass: ``manifest.created_at`` is signed, but it is
signed *by the revoked key*. Whoever holds a revoked key can write any date
they like into a manifest and seal it, so a claimed sealing time before the
revocation is a claim by exactly the party the revocation is about. And why it
is not a failure either: packages honestly sealed before a key was revoked
exist, and refusing them all would make revocation destroy the archive it is
meant to protect. Missing evidence is not a pass, and it is not a violation.

Why the timestamp must cover ``signatures/seal.json`` and not the manifest: a
token over the manifest proves the manifest existed then. A revoked key can
seal an old manifest today. Only a token over the seal itself dates the
sealing.

Scope, honestly: S20 answers "is this seal key revoked in this chain", not "was
this key ever authorised to seal for this agent". Authorisation is the
out-of-band pin (``--pubkey`` / ``--key``, S6). A chain also cannot prove its
own completeness: a caller handed an older, truncated chain sees a perfectly
valid chain, which is what ``expect_head`` is for, and a list nobody refreshed
is what ``max_age_seconds`` is for. Without either, "not revoked" means "not
revoked in the lists supplied", and the detail line says which lists those
were (id, seq, issuedAt, head).
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

from .aee import _IJsonError, _parse_json_value
from .revocation_delta import RevocationState, apply
from .revocation_list import Refusal

CHECK_ID = "S20"
CHECK_NAME = "sealing-key revocation and rotation"

#: How far a list's ``issuedAt`` may sit ahead of the verifier's clock before
#: the chain stops being usable as freshness evidence. Same order as the
#: future-skew the semantic checks allow a package.
FUTURE_SKEW_SECONDS = 300


def _parse_instant(value):
    """An aware datetime for an RFC 3339 instant, or None.

    Accepts the delta list's exact ``YYYY-MM-DDTHH:MM:SSZ``, a manifest's
    RFC 3339 with an offset, and an RFC 3161 ``gen_time`` as ``isoformat()``
    renders it. A naive instant is refused rather than assumed UTC: guessing
    a zone here moves a sealing time across a revocation.
    """
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else None
    if not isinstance(value, str) or not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def load_chain(source):
    """A chain document from a path or an already-parsed dict.

    Raises ValueError with a reader-facing reason. A file is parsed under the
    same strict profile the delta reader uses for chain files, so duplicate
    member names cannot make two readers fold two different chains.
    """
    if isinstance(source, dict):
        top = source
    elif isinstance(source, (str, os.PathLike)):
        try:
            with open(source, "rb") as fh:
                raw = fh.read()
        except OSError as exc:
            raise ValueError("key chain unreadable: %s" % exc) from None
        try:
            top = _parse_json_value(raw)
        except _IJsonError:
            raise ValueError(
                "key chain is not readable JSON under the strict profile") from None
    else:
        raise ValueError("key chain must be a path or a {roots, lists} document")
    if not isinstance(top, dict) or set(top) != {"roots", "lists"}:
        raise ValueError("a key chain document is exactly {roots, lists}")
    if not isinstance(top["roots"], list) or not isinstance(top["lists"], list):
        raise ValueError("roots and lists must be lists")
    if not all(isinstance(r, str) for r in top["roots"]):
        raise ValueError("roots must be key id strings")
    return top


def fold_chain(document):
    """``(state, refusal)`` -- the folded delta state, or why it was refused.

    Every list is authenticated by :func:`uibc_core.revocation_delta.apply`:
    signer must be a root in force at that point, signature over the JCS body,
    sequence without rollback or gap, ``previous`` linking, no entry published
    twice, and a revoked key never a root -- which is what stops a rotation
    from quietly un-revoking a key by naming it as a successor.
    """
    state = RevocationState(document["roots"])
    for index, signed in enumerate(document["lists"]):
        try:
            state = apply(state, signed)
        except Refusal as refusal:
            return state, (index, refusal)
    return state, None


def judge(seal_key_id, claimed_sealing_time=None, chain=None, *,
          required=False, expect_head=None, max_age_seconds=None,
          seal_timestamp=None, now=None, roots=None, seal_verified=True):
    """``(result, detail)`` for S20, or ``None`` when S20 does not run.

    ``seal_timestamp`` is the ``gen_time`` of a *verified* RFC 3161 token over
    ``signatures/seal.json`` -- the caller must not pass a token over anything
    else, or an unverified one. ``now`` is injectable so a stale-list verdict
    can be reproduced instead of depending on the day it is re-run.
    """
    if chain is None and not required:
        return None
    if not seal_key_id or not isinstance(seal_key_id, str):
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): no seal key id to judge against a key "
                "chain; an unsealed or malformed seal is S6's verdict, and "
                "S20 does not borrow a pass from it")
    if chain is None:
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): a key chain was required "
                "(--require-key-chain) and none was supplied, so whether "
                "seal key %s... is revoked cannot be judged; missing "
                "evidence is not a pass" % seal_key_id[:16])

    if not seal_verified:
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): the seal itself did not verify (S6), "
                "so there is no sealing key to judge -- S20 does not report "
                "on a signature that is not one")
    try:
        document = load_chain(chain)
    except ValueError as exc:
        return "FAIL", "key chain refused: %s" % exc

    if roots is not None and sorted(set(roots)) != sorted(set(document["roots"])):
        # Roots travel in the chain document, and a chain fetched from a
        # mirror can carry an attacker's roots and authenticate perfectly
        # against them. A caller who knows the roots pins them; a document
        # that names other roots is refused, not re-rooted quietly.
        return ("FAIL",
                "key chain refused: its roots %s are not the roots pinned by "
                "the verifier %s -- a chain authenticates against whatever "
                "roots it carries, so unpinned roots are the supplier's "
                "choice, not the verifier's"
                % ([r[:16] + "..." for r in document["roots"]],
                   [str(r)[:16] + "..." for r in roots]))

    state, refused = fold_chain(document)
    if refused is not None:
        index, refusal = refused
        return ("FAIL",
                "key chain refused at list %d: %s -- an unauthenticated or "
                "rolled-back chain establishes nothing about seal key %s..., "
                "and is not read as 'not revoked'"
                % (index, refusal, seal_key_id[:16]))

    if expect_head is not None and state.head != expect_head:
        return ("FAIL",
                "key chain head %s is not the head pinned out of band (%s) -- "
                "a truncated or substituted chain, which is the only way a "
                "revocation can be made to disappear from a valid-looking "
                "chain" % (state.head or "none", expect_head))

    where = ("chain %s seq %d issued %s head %s"
             % (state.list_id or "none", state.seq, state.issued_at or "never",
                (state.head or "none")[:23]))
    revoked_at = state.entries.get(("key", seal_key_id))

    if revoked_at is not None:
        # A known revocation outranks a stale or future-dated list: the list
        # being old does not un-revoke a key it already named.
        revoked_instant = _parse_instant(revoked_at)
        claimed = _parse_instant(claimed_sealing_time)
        stamped = _parse_instant(seal_timestamp)
        if stamped is not None and revoked_instant is not None \
                and stamped < revoked_instant:
            return ("PASS",
                    "seal key %s... was revoked at %s, and a verified RFC 3161 "
                    "token over signatures/seal.json dates the seal %s, before "
                    "the revocation (%s). The token outranks the manifest's "
                    "own date (%s) in both directions"
                    % (seal_key_id[:16], revoked_at, seal_timestamp, where,
                       claimed_sealing_time or "absent"))
        if claimed is not None and revoked_instant is not None \
                and claimed >= revoked_instant:
            return ("FAIL",
                    "seal key %s... was revoked at %s and the signed manifest "
                    "dates this package %s -- revoked at sealing, by the "
                    "package's own signed claim, and no verified seal token "
                    "says otherwise (%s)"
                    % (seal_key_id[:16], revoked_at, claimed_sealing_time, where))
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): seal key %s... was revoked at %s, and "
                "nothing independent dates this sealing before it -- the "
                "manifest's own date (%s) is signed by the revoked key, so it "
                "is a claim by the party the revocation is about. A verified "
                "RFC 3161 token over signatures/seal.json from before %s "
                "would settle it; a token over the manifest would not, "
                "because a revoked key can seal an old manifest today (%s)"
                % (seal_key_id[:16], revoked_at,
                   claimed_sealing_time or "absent or unreadable",
                   revoked_at, where))

    if state.seq == 0:
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): the key chain carries no list in force, "
                "so it says nothing about seal key %s...; an empty chain is "
                "not a clean bill" % seal_key_id[:16])

    moment = _parse_instant(now)
    if now is not None and moment is None:
        # Never fall back to the wall clock: a caller who injected a time and
        # got it silently replaced has a verdict about a different day, and a
        # stale-list check that passes by accident is worse than none.
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): the injected verifier time %r is not "
                "an aware RFC 3339 instant, so list freshness cannot be "
                "judged; the wall clock is not substituted for it" % (now,))
    if moment is None:
        moment = datetime.now(timezone.utc)
    issued = _parse_instant(state.issued_at)
    if issued is not None and (issued - moment).total_seconds() > FUTURE_SKEW_SECONDS:
        return ("INCONCLUSIVE",
                "NOT EVALUABLE (HOLD): the list in force is dated %s, ahead of "
                "the verifier's clock (%s) by more than %ds, so it cannot be "
                "used as freshness evidence (%s)"
                % (state.issued_at, moment.isoformat(), FUTURE_SKEW_SECONDS, where))
    if max_age_seconds is not None and issued is not None:
        age = (moment - issued).total_seconds()
        if age > max_age_seconds:
            return ("INCONCLUSIVE",
                    "NOT EVALUABLE (HOLD): the list in force is %ds old, past "
                    "the %ds limit the caller set -- seal key %s... was not "
                    "revoked as of %s, and nothing here says what happened "
                    "since (%s)"
                    % (int(age), int(max_age_seconds), seal_key_id[:16],
                       state.issued_at, where))

    return ("PASS",
            "seal key %s... is not revoked in the authenticated chain (%s; "
            "roots in force %s). Not revoked in the lists supplied: pin "
            "--expect-key-chain-head and set an age limit to bound what a "
            "truncated or stale chain could hide"
            % (seal_key_id[:16], where,
               ", ".join(r[:16] + "..." for r in state.roots) or "none"))
