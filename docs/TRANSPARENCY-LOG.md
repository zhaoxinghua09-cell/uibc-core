# Transparency log

An append-only Merkle log (RFC 6962, SHA-256) over the evidence a stranger
would ask for: the receipts and the reports they are about. Every entry can
be proven in place with nothing but its digest, the root and its audit path,
which is what ``uibc_core.transparency`` and ``--check`` do.

| | |
|---|---|
| tree size | 5 |
| root | `b8c48aa76376f89f6243d691bc522b6200e2244106b8b736e0ae8fb590511e5f` |
| head id | `841b44b9ac73cbb7cd8dfbef5b31147999c4166095b36fc6be393de61fcfb5c3` |
| algorithm | `rfc6962-sha256` |
| witnesses | 0 |
| witness established | **FALSE** |

## Entries

| id | path | sha256 |
|---|---|---|
| verifier-probe | `governance/verifier-probe.json` | `381b77f371ca4b7d` |
| verifier-network | `governance/verifier-network-report.json` | `b2e0388f4db24f08` |
| competitor-parity | `docs/competitor-parity.json` | `66a729575de51c47` |
| refs-report | `docs/refs-report.json` | `a6d1a3e0f8c669b8` |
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

- `WITNESS_NONE: no second party has recorded a tree head`
