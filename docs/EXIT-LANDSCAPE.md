# Leaving: what the best implementations require, and where this one stands

Order 22 asked for exit, portability and substitutability. This page is the part
that reads the field rather than our own tree: three published requirements sets
that say what a user is owed when they leave, and a fourth that says what an export
file should be on disk. Every claim below is tied to a source; where a source does
not say something, the row says so instead of filling it in.

Written 2026-12-11. Sources are listed at the end.

## What the field actually demands

**The EU wallet rules.** Implementing Regulation (EU) 2024/2979 Article 13 requires
wallet units to support secure export and portability of the user's personal data,
where technically feasible and excepting critical assets, so that the user can
migrate to a wallet unit of a different wallet solution **while keeping a high level
of assurance**. Article 9 requires every transaction with a relying party to be
logged and gives wallet users the right to export that log. Recital 13 encourages
the same machinery for backup and restore.

**The architecture artefacts.** The ARF adds a concrete object: the **migration
object**, which must be kept current with the credentials held and with the
transaction log, must let the user choose whether attribute identifiers and values
of a non-device-bound attestation are included, must be storable at an external or
remote location of the user's choice, and must be protected by the confidentiality,
integrity and authenticity measures of the designated technical specification --
in practice a password-protected encrypted file.

**The national spec that writes the constraints down.** Italy's IT-Wallet
specification is the most explicit public text on what a migration object may not
contain: no private key, no copy of a device-bound attestation, no wallet-instance
attestation, no key attestation, and the backup token must not be passed off as a
migration object. Acceptance of a migration object must not depend on support for
the backup format.

**The storage-layer view (DIF).** Encrypted Data Vaults take the opposite route from
file export: a fixed URL path structure across all vaults, so a DID URL keeps
resolving after the user changes storage provider, with edge encryption so the
provider never sees plaintext. Portability by stable address rather than by bundle.

**The file-format view (BRC-39).** A canonical export artifact: the payload
document serialised as canonical UTF-8 JSON, wrapped in a versioned binary envelope,
encrypted with AES-256-GCM under an Argon2id-derived key, with a registered media
type. The notable choices are canonical JSON inside and a version number outside.

## Where this repository stands against them

| Requirement | Source | Here | Gap |
|---|---|---|---|
| Export the user's data in full | CIR 2024/2979 Art 13 | `governance/export-bundle.json`, 80 files, every kind non-empty, every digest recomputable | the endpoint is a CLI and a file, not a hosted service |
| Export the transaction log | CIR 2024/2979 Art 9 | `AUDIT_EVENT` kind in the bundle | our log is the repository's own event chain, not a wallet's per-relying-party log |
| Migration keeps high assurance | CIR 2024/2979 Art 13 | bundle records `verifier_version` and `rule_version` per entry | no level-of-assurance claim is carried, so a receiver cannot check that the level survived |
| Import from another provider's export | CIR 2024/2979 Art 13 | `import_bundle()` + `--import`, rehearsed into an empty directory: 80/80 files restored; the same restore exists in Node (`tools/import_bundle.mjs`), so a receiver needs no Python | only our own format; no importer for anyone else's |
| No private key or seed in the export | IT-Wallet migration object | `hygiene()` scans every embedded entry for PEM blocks and seed fields: CLEAN, 80 scanned | a scan finds markers, it does not prove absence of key material in an unexpected encoding |
| Encrypted, password-protected export file | ARF DASH_07, BRC-39 | **not implemented** | our bundle is plaintext JSON. It carries no personal data today, which is a reason it is not urgent, not a reason it is right |
| Portable by stable address | DIF EDV | not implemented | we export files; we do not keep stable URLs across providers |
| Format does not need our package | this page's premise | two standalone standard-library readers, Python and Node, both pass and agree; the restore path exists in Node too | same operator; the criterion stays PARTIAL |
| Tampering is caught, and the catches are published | none of the four sources publishes a corpus | `tools/bundle_tamper_check.py`: 14 cases derived from the live bundle, 11/11 rejected by all four checkers, 3/3 legitimate rewrites accepted — see `docs/BUNDLE-TAMPER.md` | our corpus, our readers, our run |

## What was taken from the field, this round

Three things, each now in code rather than in prose:

1. **A receiving side.** An export nobody can import answers "can someone else take
   over?" with no. `uibc_core.portability.import_bundle` verifies a bundle and plans
   the restore, and refuses to write over a file whose digest differs -- restoring an
   older bundle over newer work is how a takeover reverts a tree silently. Entries
   carried only by reference are reported `unavailable` rather than skipped, because
   a restore that reports success while leaving kinds behind is worse than a refusal.
2. **Readers that do not import the writer.** `tools/read_bundle.py` (Python
   standard library) and `tools/verify_bundle.mjs` (Node standard library) each
   recompute the bundle digest, every first-verified seal and every embedded content
   digest. Both pass on the real bundle; a tampered stamp is caught by both. This
   removes the "you need our installer to read our export" objection without
   pretending an outsider has looked.
3. **A hygiene rule with a scanner behind it.** No private keys, no seed phrases, no
   device-bound attestation copies in a bundle -- borrowed directly from the IT-Wallet
   constraints, which are the only public text that enumerates them.

A fourth arrived in the next round, and it is the one that keeps paying: **a tamper
corpus**. Fourteen bundles, each derived from the live export at run time, each with a
named mutation and an expected answer; four checkers run as separate processes; a
matrix published as `docs/BUNDLE-TAMPER.md`. It found two real holes on its first run
-- the standalone readers accepted an invented ninth kind and an entry marked "not
embedded" while still carrying content, both of which the package's own verifier
rejected. Fixed in both readers, and a third hole (two entries claiming one path) was
closed in the format itself as P8. A corpus that finds nothing on its first run was
not looking.

## What was deliberately not taken

- **The encrypted envelope.** Copying BRC-39's AES-256-GCM + Argon2id wrapper is a
  day's work, and it would be the wrong day's work while the bundle holds no personal
  data: it would add a key-management surface with nothing to protect, and a reader
  would have to trust a decryption path that no outsider has exercised. It belongs in
  the same change as the first real tenant data, and the page will say so until then.
- **High-assurance claims.** The regulation asks the migration to *preserve* a level
  of assurance. We have no assurance level to preserve: no notified body, no audited
  deployment. Writing `loa: high` into a bundle would be a claim with nothing behind
  it.
- **Stable addresses (EDV).** That is a hosting decision, not an export-format
  decision, and it conflicts with a plain git repository as the substrate.

## What only the founder can move

- A third party to read the bundle. Both readers are ours; two languages is not two
  organisations, and the criterion says PARTIAL for that reason.
- A second organisation to implement a component. `governance/reproductions.json` is
  still seven entries, all ours.
- A decision on the encrypted envelope: wait for real tenant data (this page's
  recommendation) or build it now as a format option.

## Sources

- CIR 2024/2979, Articles 9 and 13 and Recital 13 --
  <https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=PI_COM%3AC%282024%298495>
- EUDI discussion topic N, export and data portability, with the article excerpts --
  <https://eudi.dev/latest/discussion-topics/n-export-and-data-portability/>
- ARF high-level requirements, including the migration object and the dashboard
  export requirements --
  <https://eudi.dev/2.8.0/annexes/annex-2/annex-2.03-high-level-requirements-by-category/>
- EUDI discussion topic H, transaction logs kept by the wallet --
  <https://eudi.dev/latest/discussion-topics/h-transaction-logs-kept-by-the-wallet/>
- IT-Wallet technical specifications, backup, restore and migration to a different
  wallet solution --
  <https://italia.github.io/eid-wallet-it-docs/releases/1.5.0/en/backup-restore.html>
- DIF Encrypted Data Vaults v0.2 -- <https://identity.foundation/edv-spec/>
- BRC-39, canonical encrypted wallet export -- <https://bsv.brc.dev/outpoints/0039>