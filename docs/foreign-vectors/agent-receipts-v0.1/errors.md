# Error Taxonomy — agent-receipts v0.1

All errors emitted by reference implementations MUST use this taxonomy.

| Code | Meaning | Severity |
|------|---------|----------|
| `E_SCHEMA` | Receipt does not match JSON Schema | fatal |
| `E_VERSION_UNKNOWN` | `v` field value not supported | fatal |
| `E_CANONICAL` | Canonical serialization failed (typically non-UTF-8 input) | fatal |
| `E_SIG_INVALID` | Signature verification failed | fatal |
| `E_SIG_ALG_UNSUPPORTED` | Unknown signature algorithm | fatal |
| `E_KEY_UNKNOWN` | `sig.key_id` not in trust store | fatal |
| `E_KEY_EXPIRED` | Signing key certificate expired | fatal (configurable warning) |
| `E_KEY_NOT_YET_VALID` | Signing key certificate not yet valid | fatal |
| `E_KEY_CERT_INVALID` | Cert's issuer signature failed | fatal |
| `E_CHAIN_BROKEN` | A parent referenced by ID was not found | fatal |
| `E_CHAIN_CYCLE` | Cycle detected in `parents` graph | fatal |
| `E_TIMESTAMP_SKEW` | `ts` differs from `id` timestamp beyond tolerance | warning |
| `E_DISCLOSURE_INVALID` | Disclosure object malformed | fatal |
| `E_HASH_MISMATCH` | Plaintext content does not match committed hash | fatal |
| `W_POLICY_DENY` | Policy decision was `deny` (not a verification error, but flagged) | info |

## Error Object Format

```json
{
  "code": "E_SIG_INVALID",
  "severity": "fatal",
  "message": "Ed25519 signature verification failed for receipt rcpt_01HQX7K9...",
  "receipt_id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T4W6",
  "context": {}
}
```

## Severity Levels

- **fatal** — Verification fails; the receipt MUST NOT be treated as valid
- **warning** — Verification passes but an anomaly is flagged
- **info** — Informational; no action required
