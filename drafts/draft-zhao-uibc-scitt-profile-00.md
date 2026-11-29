Agent Evidence Packages as SCITT Statements
=========================

# Abstract

This document profiles [RFC9943] and [RFC9942] for one narrow application:
registering an *agent evidence package* in a transparency service, and reading
the resulting receipt. It does not define a transparency service, a receipt
format, or a tree construction; those are [RFC9943], [RFC9942], and the
verifiable-data-structure profiles built on it. What this profile adds is the
part the published documents leave to the application: **what exactly is
registered**, **what a receipt then proves about the package**, and **what the
receipt does not prove**, stated once so that two readers cannot disagree about
it while both being right about [RFC9942].

This document defines two profile identifiers, and the difference between them
is the difference between a value a tree cannot prove membership in and one it
can:

- **`uibc-scitt/1`** registers a *flat* evidence root (Section 4.2). No
  verifiable-data structure profile fixes an encoding for that composition, so
  `/1` never evaluates an inclusion proof and cannot return `OK`. It stays as
  published in this draft; a receipt issued under it keeps the meaning it has.
- **`uibc-scitt/2`** registers an RFC 6962 Merkle root over the same content
  hashes and fixes the `vdp` encoding to four elements (Section 4.2.1, Appendix
  C). It is the profile under which a check can succeed outright, and the only
  one for which this document states what that success means.

`/2` exists because fixing the proof under `/1` would silently change what every
`/1` receipt covers: the two roots are different values over the same evidence,
so the profile string has to separate them.

Status: individual draft dated 2026-11-27, with the `/2` profile added
2026-11-29, not submitted, not adopted by any working group. It supersedes
nothing. The companion document it profiles is
`draft-zhao-uibc-evidence-chain` (this repository), which defines the package
layout that this profile registers. Dates in this document are stated as of that
date: [RFC9942] and [RFC9943] were published 2026-06-30, and the two receipt
profiles in Section 10 were read at their November 2026 revisions.

## 1. Introduction

[RFC9943] defines a transparency service (TS): issuers submit signed statements,
the TS registers them in a verifiable data structure and returns a receipt, and a
consumer checks the receipt against a signed statement and a policy they trust.
[RFC9942] defines what that receipt is: a COSE Sign1 whose detached payload is a
tree root, whose `vds` header fixes the tree algorithm and hash, and whose `vdp`
header carries the proof.

Both documents are deliberately silent about the payload. A statement is
"a COSE_Sign1 with a payload the application understands", and the receipt proves
"this statement was registered", not "this payload means what its author says".
That silence is correct at their layer and it is where every implementation
diverges: one team registers a hash of the whole package, another registers the
hash of a manifest, a third registers the manifest bytes themselves and keeps the
evidence elsewhere. All three can hold valid receipts and disagree completely
about what a passing check means.

This profile fixes one of those choices, for one payload type, and states the
consequence:

- what the issuer registers (Section 4, including the `/2` tree in 4.2.1);
- how a verifier reconstructs the registered value from bytes it holds (Section 5);
- what a passing receipt check therefore does and does not establish (Section 6);
- what stays outside the profile (Section 7).

The two receipt profiles the working group added in November 2026 are listed in
Section 10, not restated here. This document does not invent a tree
construction: under `/1` it leaves the structure to the service; under `/2` it
adopts [RFC9162]'s tree unchanged, because a profile that fixes a different
construction of its own would be the very divergence this document exists to
remove. What `/2` does fix is the one thing [RFC9942] explicitly delegates to the
verifiable-data-structure profile and that no existing profile had fixed for
application payloads: the encoding of `vdp`.

Everything it fixes is a *choice*, not a deduction from [RFC9943]. The choice is
narrow on purpose: a profile that decided less would not remove the disagreement
it exists to remove.

## 2. Conventions and Terminology

The key words MUST, MUST NOT, REQUIRED, SHOULD, and MAY are to be interpreted as
described in [RFC2119] and [RFC8174] when, and only when, they appear in capital
letters.

Terms from [RFC9943] and [RFC9942] are used with the meanings given there:
*statement*, *transparency service*, *receipt*, *verifiable data structure*,
`vds`, `vdp`. Terms from the companion package document are used as defined
there: *package*, *evidence root*, *seal*, *head*, *anchor claim*.

Two terms are specific to this profile:

- **Registered value**: one exact byte string — the RFC 8785 serialization of the
  four-member object in Section 4.2. Where this document says "the object", it
  means the members; where it says "the value", it means those bytes. The
  distinction matters at Section 5 step 2, which compares bytes to bytes, and it
  is the only sense in which this profile uses the term.
- **Package holder**: whoever holds the package bytes. The holder need not be the
  issuer, and need not be the TS.

## 3. What the profile does not change, and what it must decide

This profile adds no header parameter, registers no value, and amends no
procedure in [RFC9942]. A transparency service that implements [RFC9943] and
[RFC9942] needs no extension to register a statement from an issuer that follows
this document: it receives a COSE_Sign1, registers it, and returns a receipt.

The one behaviour this profile leans on is not a new requirement — it is what a
transparency service does with any statement: register the bytes it received. A
service that re-serialises a payload breaks the commitment, and the issuer
detects it at Section 5 step 2 rather than assuming it did not happen.

The obvious objection is that Section 4.2 does define a payload, and a payload
definition is a format. It is, and that is the point rather than an oversight.
[RFC9942] and [RFC9943] leave the payload to the application; an application
profile of a protocol that leaves a field open must say what goes in that field,
or the two documents say nothing about each other. The alternative was tried
first in this repository — a document defining a package format and asking a
reader to infer how it relates to a transparency service — and the result was
three readers reaching three conclusions. Fixing four members is the smallest
decision that removes that ambiguity; anything less leaves the question of
"registered what?" open, which is the question this document exists to answer.

What stays untouched is the machinery: the receipt, its headers, the tree
constructions, and the security considerations all remain those of [RFC9942]
and [RFC9943], and none of them is restated or redefined here.

## 4. Registration

### 4.1 Statement shape

The statement is a COSE_Sign1 as defined in [RFC9943]. Its protected header
carries the issuer's signing parameters; its payload is the registered value of
Section 4.2. The profile does not constrain the issuer's key type beyond what
[RFC9943] requires, and does not require any `CWT Claims` content: identity
resolution is the TS's policy question, not this profile's.

### 4.2 The registered value

The registered value is the RFC 8785 canonical JSON serialization of exactly four
members:

```
{
  "profile":   "uibc-scitt/1",
  "root":      "<64 lowercase hex>",   // the package's evidence root
  "count":     <integer>,              // number of index entries the root covers
  "agent_id":  "<string>"              // the producer's identifier for the agent
}
```

Rules, each with the reason it exists:

1. **`root` is the evidence root of the package, not a hash of the package
   folder.** A hash of the folder would make every packaging detail
   (file order, timestamps, compression) part of the registered value, and two
   parties holding the same evidence would register different values.
2. **`count` is inside the value.** A root over 12 content hashes says nothing
   about how many entries produced it; a verifier that accepts a package with 11
   or 13 entries and a matching root would be accepting a truncated or padded
   list. `count` is the only member that makes the length checkable after the
   fact.
3. **`agent_id` is inside the value.** The root covers content hashes only; it
   does not say whose evidence this is. Without this member a receipt for one
   producer's package would verify equally for another producer's package with
   the same bytes, which is the exact confusion an audit trail exists to
   prevent.
4. **`profile` is inside the value.** It states which reading of the payload
   applies, so a future profile with a different member set cannot be confused
   with this one by a verifier that supports both.

The value MUST be serialized per [RFC8785] before signing, and the same bytes
MUST be what is registered. A TS that re-serializes the payload has broken the
commitment; the issuer detects this by checking that the receipt's payload equals
its own bytes (Section 5, step 2).

This member set is a *decision of this profile*, not a reading of [RFC9942]:
the RFC fixes neither members nor their names, and a different profile of the
same receipts may fix a different set. What makes this one checkable is that it
is stated in one place, so a disagreement about "what was registered" is a
disagreement with this text rather than an inference from silence.

One member needs a warning because its name is the same under both identifiers
and its value is not: `root` is the flat hash under `uibc-scitt/1` and the
[RFC9162] Merkle root under `uibc-scitt/2` (Section 4.2.1). A verifier learns
which one it holds from `profile` and from nothing else; the two are different
values over identical evidence, and a check that recomputes one and compares it
with a receipt issued under the other will fail — correctly, but with a verdict
that names the wrong cause if the reader has not also read `profile`.

### 4.2.1 `uibc-scitt/2`: a tree root, and an inclusion proof with a fixed shape

`/1` registers a root that is a *flat* hash: [RFC8785] serialization of the
sorted content hashes, hashed once. There is no tree under that value, so no
inclusion proof can exist for it, and a `/1` receipt can never say `OK`. That is
a property of the composition, not a gap in the verifier.

`/2` changes exactly two things and nothing else.

**The root.** The leaves are the package's content hashes — the 32-byte digests
`evidence/index.json` declares, not the files themselves — taken in ascending
order of the digest; each digest is hashed as bytes, `leaf =
SHA-256(0x00 || digest)`. Note what that makes a leaf: a hash of a digest, and
every interior node a hash of hashes. This is deliberate, not a double-hash
slip. The tree has to commit to the same 32 bytes the flat root commits to, so
that a package can be proved into a tree from its index alone, without
re-reading evidence the verifier may not hold. The root is the [RFC9162] Merkle
tree hash (its MTH definition, section 2.1 of that RFC) over those leaves. An
empty tree is not reachable: a package with `count = 0` is refused at step 1
(Section 5, step 1), so the empty-tree convention never decides a verdict. The
registered value is still four members, with the `profile` member
`"uibc-scitt/2"` and `root` the Merkle root in lowercase hex.

**The proof.** `vdp` (COSE label 396) is a CBOR array of exactly four elements:

```
vdp = [ leaf_hash, index, tree_size, path ]

  leaf_hash   bstr, 32 bytes -- the RFC 6962 leaf hash, not the raw digest
  index       uint           -- 0-based leaf position
  tree_size   uint           -- MUST equal the registered `count`
  path        array of bstr  -- sibling hashes, 32 bytes each, bottom-up
```

There are no optional members and no extension points. A reader that receives
any other shape refuses the receipt as malformed rather than interpreting an
extra element: an unused field is a field whose meaning is being guessed, and
the cost of guessing is a verifier that accepts a proof it did not check.

The same bytes must work in both directions: a reader can hand a file and its
`vdp` to someone who holds only the receipt, and that someone recovers the root
without the rest of the package. That is the practical reason `vdp` exists, and
it is why a profile that leaves it undefined has not finished the registration
problem.

**The `vds`.** A `/2` receipt carries `vds = 1`, the label this profile uses for
the [RFC9162] tree over SHA-256 leaves. The registry entry that would pin that
number-and-name pair is still `TBD` (Section 9), so the pairing is stated here
and a verifier that meets a different label refuses the receipt as an unsupported
scheme rather than assuming what the tree is.

### 4.2.2 Why a second identifier and not an amendment

The two roots are different values over identical evidence, so every `/1`
receipt would become unverifiable the moment `/2`'s root definition replaced it
under the same string. The `profile` member exists precisely so this cannot
happen silently (rule 4 above); using it to version a root change is the
straightforward application of that rule.

A verifier that implements only `/1` sees a `/2` value as a payload it cannot
reproduce (`FAIL_VALUE_MISMATCH`); a verifier that implements only `/2` sees a
`/1` receipt as malformed under its own member set. Neither is a bug in the
other. Both are the profile string doing its job.

### 4.3 What travels with the package, and what does not

The evidence bytes do **not** go to the TS. Two reasons, both practical:

- a transparency service is an append-only public log; publishing raw agent
  evidence into it publishes whatever the evidence contains, including personal
  data, and [RFC9943] does not give the TS a confidentiality story;
- evidence can be large and mutable in distribution; the registered value is
  32-to-64 bytes plus a short header, which is the unit a log should carry.

Therefore the package holder keeps the evidence and the index, and the receipt
alone is not enough to check anything: a verifier needs the package.
This is stated because the alternative reading — "the log holds my evidence, so
the receipt proves my evidence" — is the most common misreading of a
transparency service, and it is false.

## 5. Verification

A verifier holds a package and a receipt, and does the following. Steps 1–4 are
required; steps 5–6 are required only when the inputs named are present.

The package layout belongs to the companion document, but step 1 cannot be
followed on a pointer alone, so the three facts it needs are restated here and
this section can be read without that document: the package carries its evidence
under `evidence/`, one file per entry; `evidence/index.json` lists, for each entry,
`path`, `media_type` and `content_hash`; and the evidence root is the hash over
the sorted content hashes, with the entry count taken from the index. Everything
else about the layout — naming, optional members, seals — is not needed to check
a receipt, and a verifier that only reads those three facts is conformant to this
profile even if it knows nothing else about the package.

1. **Reconstruct the root.** From the package's `evidence/index.json` and the
   evidence bytes, recompute the evidence root over the sorted content hashes,
   and refuse if any declared file is missing or any undeclared file sits under
   `evidence/`. Under `/2` the recomputation is the Merkle tree of Section 4.2.1,
   not the flat hash of `/1`; the same three facts are read either way. The
   verifier MUST NOT take the root from the package's own
   `manifest.json` without recomputing it: that field is what is being checked.
   A package whose index declares **zero** entries is refused here, as
   `FAIL_MALFORMED` under both profiles: the root over an empty list is a
   constant, so every empty package would carry the same root and `count` would
   say nothing about what was registered. The rule sits at step 1 rather than
   later so that an empty package is not reported as "evidence that failed to
   match" — a claim about content — when it in fact declares no content.
2. **Reconstruct the registered value.** Build the four-member object of
   Section 4.2 from the recomputed root, the recomputed entry count, the
   `agent_id` and the profile string, serialize with [RFC8785], and require the
   receipt's payload to equal the resulting bytes exactly. Build and compare
   bytes; do not compare parsed objects, because two parsers that agree on meaning
   can disagree on bytes and the commitment is over bytes. A mismatch is a
   failure of the receipt, not a warning: it means this receipt was issued for
   different bytes.
3. **Check the receipt against the registered value.** Verify the COSE signature,
   the inclusion proof, and the `vds` value per [RFC9942]. The service's signing
   key is obtained out of band. A signature checked only against the key the
   receipt itself carries establishes self-consistency, not that the service
   issued it; a verifier in that position MUST report the issuer question as
   unchecked, and a receipt whose key is outside the verifier's trusted set MUST
   be refused as an untrusted issuer rather than reported as a pass with a
   warning. Under `/2` the inclusion proof is read, not merely present: the verifier
   MUST parse `vdp` as the four elements of Section 4.2.1, MUST require
   `tree_size` to equal `count`, and MUST recompute the [RFC9162] path from
   `leaf_hash` and `index` up to the recomputed root. A path that does not
   reconstruct the root, or a shape other than four elements, is a refusal:
   `FAIL_INCLUSION` for the first, `FAIL_MALFORMED` for the second, and the two
   MUST NOT be merged. The verifier MUST
   reject a receipt whose `vds` it does not support; "I do not implement this tree"
   is a rejection and MUST be reported as an unsupported scheme, not as evidence
   that the package is false. The two are different claims and a report that
   merges them is unreadable to whoever has to act on it.
   **Only after** the proof verifies *and* the issuer key is one the verifier was
   given may the check conclude `OK` (Section 6). A verified proof with the issuer
   question unasked is `PARTIAL_ISSUER_UNCHECKED`, a code `/2` adds so that
   "proved to be in the tree" and "proved to be registered by the service I trust"
   never collapse into one word.
4. **Check the anchor claim against the receipt.** The package may carry an
   anchor claim (the companion document's `evidence/anchors.json`). A claim that
   says "anchored" MUST carry a receipt that verifies as above **for this
   registered value**; a receipt that verifies but covers another value is
   evidence to the contrary, not missing evidence. A claim that says "pending"
   carries no receipt and MUST NOT be reported as anchored.
5. **Check the tree size, when the verifier holds one.** If the verifier has a
   previously trusted size for this log, the receipt's proof MUST be consistent
   with it. If the verifier holds no size, it MUST NOT invent one: an inclusion
   proof alone does not say when the registration happened.
6. **Check monotonicity, when the verifier holds a previous head.** If two
   receipts for the same producer are presented, sizes MUST be non-decreasing and
   a grown size MUST come with a changed root. Equal sizes with different roots
   are a fork and MUST be reported as one.

## 6. What a passing check establishes

Stated once, because this is the sentence the profile exists to make
unambiguous:

> A passing check establishes that the holder's package reproduces the
> four-member value that a transparency service registered, and that the receipt
> chains to that registration under a tree construction the verifier supports.
> It does not establish that the evidence is true, complete, or about the agent
> it names; that the issuer was authorised to register it; that the registration
> happened at any particular time; or that any real-world event followed.

Each clause corresponds to a step above: step 1 binds the bytes, step 2 binds
identity and length, step 3 binds the log, step 5 is where "when" would live and
is absent by design.

The value of the check is narrow and sufficient for one question: *did this
package exist in this form, and was it registered?* That is the question an audit
trail answers when it is asked months later and the producer's own records are
gone.

Under `/2` the sentence above is what `OK` means, and `OK` adds two narrow facts
to it: the receipt names a file that is inside the size-`count` tree whose root
was registered, and the signing key is one the verifier was given out of band.
It still does not mean the evidence is true, that the service will keep the tree,
or that the file was registered before or after any other file in it. A `/2`
verifier that returns `OK` without a trusted issuer list is non-conformant:
that situation is `PARTIAL_ISSUER_UNCHECKED`.

## 7. What stays outside the profile

Named so that a reader does not infer them from silence:

- **Evidence confidentiality.** The profile keeps evidence off the log, but says
  nothing about how a holder protects it.
- **Authorisation.** Who may register on an agent's behalf is a policy question;
  [RFC9943] has the vocabulary for it and this profile does not decide it.
- **Time.** A receipt of registration carries no time. Only a timestamp token
  from an authority the verifier trusts, or a consistency proof against a
  previously trusted size, orders anything.
- **Multiple logs.** A package may carry receipts from several services. Which
  combination is sufficient is policy; the profile requires only that each
  receipt verify for the same registered value, and that disagreement between
  them be reported rather than resolved by preference.
- **Payload semantics beyond the four members.** Nothing here says what the
  evidence means, and nothing here may be cited to say it.

## 8. Security Considerations

Inherited from [RFC9942] and [RFC9943] and not restated: signature algorithm
requirements, proof validation, and the TS's own trust model.

Specific to this profile:

- **The registered value is small on purpose, and therefore says little.** Four
  members bind bytes, length, producer and profile. Everything else is
  unauthenticated by the receipt and must be checked from the package. A verifier
  that treats a valid receipt as a statement about the whole package has
  over-read it.
- **`count` is a defence against truncation, not against substitution.** A
  party holding a different evidence set with the same root would need a
  second-preimage of SHA-256; a party dropping entries changes the root and the
  count together, so both must match.
- **Registration is public.** Anyone who can read the log learns that this
  producer registered a value of this size at some position. If that fact is
  sensitive, the producer must know it before registering; the profile provides
  no unlinkability.
- **Evidence bytes are attacker-supplied.** A verifier that parses evidence
  content (images, archives, PDFs) exposes itself to whatever that content does.
  The profile's checks are over hashes; a verifier MUST NOT open evidence bytes
  to decide the verdict.
- **A TS that signs a value it did not receive** breaks the only binding this
  profile has. That is a TS misbehaviour, and it is detectable only by a verifier
  that checks step 2 against its own bytes — which is why step 2 exists.

## 9. IANA Considerations

This document requests no IANA action. It registers no `vds` value and no COSE
label. The numbers it uses — `vds = 1` for the [RFC9162] tree and label 396 for
`vdp` — are this profile's own conventions, stated in Section 4.2.1 so that a
reader can implement them exactly; neither is presented as an assigned registry
value. A profile that minted a `vds` number and asked the registry to back-fill
it would be asking verifiers to support a tree nobody else uses, which is why the
request is absent rather than pending.

## 10. References

Normative: [RFC2119], [RFC8174], [RFC8785], [RFC9942], [RFC9943].

Informative: [RFC3161] (the only mechanism here that produces a time),
[RFC9162] (a tree construction with leaf/interior domain separation, which the
receipt profiles in circulation do not all use — the difference matters when
comparing roots across implementations), and the two receipt profiles read at
their 2026-11 revisions:
`draft-ietf-scitt-receipts-ccf-profile-06`,
`draft-ietf-scitt-receipts-mmr-profile-00`.

The two numbers are not a mistake: `-ccf-profile` is a document that has been
iterated since 2023 and stands at revision 06, while `-mmr-profile` is a new
document whose first revision is 00. Both were read in the same month, which is
why they appear together with different numbers.

Neither is normative here, and that has a consequence the document states
rather than glosses over: [RFC9942] does not fix the shape of an inclusion
proof, and neither profile read above pins, at the revision read, an encoding
this document could adopt verbatim. So the two identifiers differ in how far
they go. `/1` stops at the step-3 boundary: its root is a flat hash, there is no
proof to encode, and it says so (Section 4.2.1). `/2` fixes the shape of its own
proof (Section 4.2.1), and that encoding — a four-element array under label 396
— is a decision of this profile, not a reading of either receipt profile or of
the registry. It is stated in one place, with vectors, so that a verifier either
implements exactly that shape or refuses the receipt: guessing what a `vdp` means
because some profile somewhere defines "a proof" is the failure this document
exists to make unavailable.

## Appendix A. Mapping to the companion package document

| This profile | Companion document |
|---|---|
| Registered value `root` | §4 evidence root (SHA-256 over sorted content hashes) |
| Registered value `count` | number of entries in `evidence/index.json` |
| Registered value `agent_id` | `manifest.json` `agent_id` |
| Receipt | carried by the anchor claim, `evidence/anchors.json` |
| Step 4's "evidence to the contrary" | §8.4 and Appendix G.2, rule 3 |
| Step 6 fork check | head chain (`tools/cosign_head.py`), size monotonicity |

The companion document keeps its own vocabulary (`head`, `seal`,
`verifier_id`). None of those names is used here, because none of them is a
[RFC9942] or [RFC9943] term, and this profile's job is to speak in theirs.

## Appendix B. Re-running the claims in this document

The steps above are not prose: `uibc_core/profile.py` implements Sections 5 and 4.2,
and a reader can run them against the shipped example package without a
transparency service:

```
git clone https://github.com/zhaoxinghua09-cell/uibc-core.git
cd uibc-core && git checkout feat/standards-exceed-20261125
python tools/verify_profile.py examples/demo.uibc --selftest
```

`--selftest` prints the runs the code distinguishes: a receipt for this package, the
same package with a receipt for other bytes, a receipt from a tree this code does
not implement, a receipt with no proof, and a receipt signed by a key outside the
trusted set. The verdicts differ (`PARTIAL_INCLUSION_UNCHECKED`,
`FAIL_VALUE_MISMATCH`, `UNSUPPORTED_SCHEME`, `FAIL_MALFORMED`,
`FAIL_UNTRUSTED_ISSUER`), which is the point: a verifier that prints one word for
all of them cannot be acted on. `conformance/profile/cases.json` holds the same
cases as bytes, and `python tools/run_profile_vectors.py` replays them without
re-deriving anything.

Appendix C is the same kind of thing for `/2`: sixteen cases, four of which come
out `OK`.

```
python tools/run_profile2_vectors.py
node tools/verify-js/profile2.mjs --vectors conformance/profile2/cases.json
```

Four limits of that code, stated rather than implied by it passing:

- **`/1` never returns `OK`, and that is now a property, not a gap.** `/1`
  registers a flat root over sorted content hashes; nothing about that value can
  support an inclusion proof, so `PARTIAL_INCLUSION_UNCHECKED` is its ceiling. A
  reader who wants `OK` uses `/2` (Section 4.2.1), where the tree and the proof
  encoding are both fixed and the vectors in Appendix C exercise a two-sibling
  path rather than only a one-leaf tree.
- **`vds` values are supplied by the caller.** The registry entries that would pin
  them are still `TBD`, so supporting a tree is a decision a verifier makes and
  states, not something this document can hand it. `/2` accepts `vds = 1`, the
  label this profile gives the name `rfc9162-sha256`; that name is this
  document's, not a registered one — the entry it would occupy is still `TBD`
  (Section 9) — and anything other than `1` is `UNSUPPORTED_SCHEME`.
- **Issuer trust is the caller's input.** The code can refuse a key outside a
  trusted set, but it cannot invent that set: without one, the issuer question is
  reported as `NOT_CHECKED`, and `/2` returns `PARTIAL_ISSUER_UNCHECKED` — not
  `OK` — even when the inclusion proof verifies.
- **No live service was involved.** Step 3 is checked against synthetic receipts and
  against AER-1's published receipt corpus as a consumer; no case registers
  anything in a real log. That gap is written here instead of being left for a
  reader to discover from a green test run.

The rest of the repository is unchanged by this profile and still runs:

```
python tools/axis_report.py       # 32 cases, expectation per case in expected.json
python -m pytest -q               # ~2,100 tests
```

## Appendix C. The `/2` vectors, and what each one pins

`conformance/profile2/cases.json` records sixteen cases: two packages (the
shipped one-leaf example, and a three-file package generated from fixed bytes),
four verdicts that must be `OK`, and twelve refusals. The bytes are regenerate-
able (`python tools/build_profile2_vectors.py --check` fails if the directory no
longer matches a fresh build), so a reader is not asked to trust a stored
verdict.

| Case | What it pins |
| --- | --- |
| `ok-one-leaf` | `OK` is reachable at all; the degenerate one-leaf path |
| `ok-three-first` | index 0 of a 3-leaf tree: the path runs along the right edge |
| `ok-three-middle` | a two-sibling path; the case a one-leaf vector cannot reach |
| `ok-three-last` | the last leaf, where the tail makes the path asymmetric |
| `partial-unchecked` | a valid proof with no issuer list is PARTIAL, never OK |
| `wrong-index` | a genuine sibling path labelled with the wrong index |
| `wrong-leaf` | a well-formed leaf that is not in the tree |
| `size-mismatch` | `tree_size` above `count`, i.e. a proof for a bigger tree |
| `vdp-five-elements` | a fifth element is refused, not interpreted |
| `vdp-not-cbor` | bytes where the proof belongs |
| `no-vdp` | no proof label at all |
| `unknown-vds` | a tree this profile does not implement |
| `other-key` | self-consistent but not a trusted issuer |
| `wrong-value` | a receipt for a different root |
| `pkg-changed` | one evidence byte appended under `evidence/` |
| `v1-receipt` | a valid `/1` receipt offered to `/2`: the ids are not interchangeable |

The last row is the one worth keeping: it is the only case that pins the
version boundary rather than an input check. If `/2` ever started accepting `/1`
values, that row would go green-to-red, which is the moment to notice that the
profile string stopped meaning anything.

The same sixteen bytes are replayed by two independent readers —
`uibc_core/profile2.py` and `tools/verify-js/profile2.mjs` — and the Node reader
does not import the Python one's helpers. A disagreement between them fails
`tests/test_profile2.py`.

A third check exists for a reader who trusts neither: `tools/check_inclusion_byhand.py`
uses only the Python standard library, decodes the COSE structure by hand, and folds
the tree from the package's own digests. It confirms the four `OK` cases, reproduces
the refusals that turn on a leaf, an index or a tree size, and skips the four cases
whose answer lives in a signature, an issuer list or a registered value rather than
guessing at them.

That the two readers agree is a claim about a specific machine only if it is tested
on one. The first run of this repository on Linux found that the Node reader had
normalised evidence paths to a Windows separator and therefore called every declared
file undeclared; the two readers agreed on Linux only after that was fixed
(`tools/verify-js/profile.mjs`, `tools/verify-js/profile2.mjs`). Agreement across
platforms is now a tested statement, not an assumption.
