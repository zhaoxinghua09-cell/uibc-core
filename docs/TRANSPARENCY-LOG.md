# Transparency log

An append-only Merkle log (RFC 6962, SHA-256) over the evidence a stranger
would ask for: the receipts and the reports they are about. Every entry can
be proven in place with nothing but its digest, the root and its audit path,
which is what ``uibc_core.transparency`` and ``--check`` do.

| | |
|---|---|
| tree size | 5 |
| root | `decdb295e4969100b569a99aff7b0b56bcdbe4ce8ec1d64eeafc8b62d505cf9d` |
| head id | `37fa871080b38a4f713a14f55316d5b11f7800e30487a5937ae2c8643d0ac29c` |
| algorithm | `rfc6962-sha256` |
| witnesses | 0 |
| witness established | **FALSE** |

## Entries

| id | path | sha256 |
|---|---|---|
| verifier-probe | `governance/verifier-probe.json` | `381b77f371ca4b7d` |
| verifier-network | `governance/verifier-network-report.json` | `b2e0388f4db24f08` |
| competitor-parity | `docs/competitor-parity.json` | `44a2ef260474285a` |
| refs-report | `docs/refs-report.json` | `04c3020aa409286a` |
| sbom | `sbom.spdx.json` | `ce2a990ee2e2019d` |

## What this proves, and what it does not

- **Proves:** each file above is the file whose digest is in leaf N of the tree,
  and the recorded heads form a prefix chain -- *provided* the older heads were
  kept by somebody other than us.
- **Direction:** the outsider receipt is not a leaf here, because it digests
  every tracked file and would then digest the log that digests it. The log
  proves the reports; the receipt -- which is OTS-stamped -- proves the log.
  A cycle between two artifacts proves nothing at all.
- **Does not prove:** that we never rewrote an old head. With **0 witnesses**, a
  rewrite would leave the chain looking exactly this clean. That is why
  `witness_established` is **FALSE** and stays FALSE until a second party
  records a head id.
- **Not signed.** A head id is a digest, not a signature; calling it trust
  before an outside party stores it would be the same mistake as announcing a
  network exists because it was drawn.

## Findings

- `REWRITTEN: head size=5 root=d936c20509c0 is no longer a prefix`
- `REWRITTEN: head size=5 root=e309df08ceaf is no longer a prefix`
- `REWRITTEN: head size=5 root=da441c59fb9f is no longer a prefix`
- `REWRITTEN: head size=5 root=b8c48aa76376 is no longer a prefix`
- `WITNESS_NONE: no second party has recorded a tree head`
