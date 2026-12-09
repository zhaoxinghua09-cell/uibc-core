# Cross-border compliance: what is measured, what is not

This page exists because the fourteenth order asks for a cross-border
assessment and, in the same paragraph, says a technical feature cannot replace a
legal review. So the page separates the two cleanly: a **data-flow map** that
this repository *can* state, and a **legal applicability table** that it cannot
decide and does not pretend to.

## 1. The data-flow map (factual)

| flow | what moves | where it lands | who can stop it |
|---|---|---|---|
| verify a package | nothing leaves the machine | - | nobody needs to |
| remote verification (`RemoteVerifyRequest`) | `test_id`, `object_version`, `evidence_digest`, `status`, `rule`, `retention` | the remote verifier's endpoint | the caller, by not sending it |
| export from a tenant (`EvidenceStore.export`) | a manifest: object name, class, digest, byte count, `content: withheld` | the exporter's destination | the grant holder |
| trust-anchor lookup | the anchor key id and the sealed digest | the anchor's own service | the deployment, by pinning the key locally |

Three properties are checked on every commit by `tools/privacy_probe.py`:
P7 (the remote request has a closed field set and refuses extras), S1
(verification completes with sockets disabled), P3 (export of D2/D3 needs a
grant and D4 never leaves).

What is **not** measured: the jurisdiction of the remote verifier, sub-processors
downstream of the anchor, or whether a deployment's operator actually honours the
retention field. None of those can be read off the code.

## 2. Legal applicability (UNKNOWN, needs a lawyer)

| regime | when it may apply | status here |
|---|---|---|
| GDPR | an EU/EEA establishment, or offering goods or services to people in the EU, or monitoring their behaviour | **UNKNOWN** |
| US state privacy laws (e.g. CCPA/CPRA and later states) | a business meeting the statute's thresholds, handling a resident's personal information | **UNKNOWN** |
| China PIPL and data security law | processing personal information in China, or transferring it out of China | **UNKNOWN** |
| contractual data-protection terms | every enterprise deployment, regardless of statute | **UNKNOWN** |
| cross-border transfer mechanism (SCCs, adequacy, standard contract filing) | any transfer of D2/D3 out of its region | **NOT IMPLEMENTED** - no transfer mechanism ships with this repository |
| retention and deletion obligations | everywhere; the periods differ per regime | **PARTIAL** - a default is written per class, nothing enforces deletion |

The honest summary: this repository gives a deployment the *technical* means to
keep personal data local (offline verification, tenant-confined storage, a
report format with no field for the input). It does not, and cannot, tell an
operator which law applies to them, whether a transfer is lawful, or how long
they may keep a record. Those answers need a qualified lawyer looking at the
deployment, the data classes and the purpose - and a lawyer's answer would still
have to be re-checked when the law changes.

## 3. What would move a row out of UNKNOWN

- A named legal reviewer, independent of this project, with a written opinion per
  deployment region.
- A transfer mechanism actually implemented and tested (for example a
  standard-contract clause record attached to an export, with the export refused
  when the record is absent).
- A deletion job that runs, with a re-read of the path as proof, not a schedule
  written in a document.

Until then the rows stay UNKNOWN, and no page in this repository may say
"compliant".