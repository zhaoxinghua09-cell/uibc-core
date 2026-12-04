# Chain Validation — agent-receipts v0.1

## Parent References

The `parents` field contains zero or more receipt IDs of causally-prior receipts.

- **Root action:** `parents` is absent or an empty array
- **Chained action:** `parents` contains one or more receipt IDs

## Validation Rules

1. **No cycles** — The directed graph formed by `parents` references MUST be a DAG. Verifiers MUST detect cycles and emit `E_CHAIN_CYCLE`.

2. **Parent existence** — When verifying a set of receipts, every ID referenced in a `parents` field MUST be present in the set or in a known trust store. Missing parents MUST emit `E_CHAIN_BROKEN`.

3. **Temporal ordering** — A receipt's `ts` SHOULD be strictly greater than the `ts` of all its parents. Verifiers MAY warn on violation but MUST NOT reject solely on this basis.

4. **Cross-session chains** — Receipts from different agent sessions MAY reference each other via `parents`. The chain is logical, not session-bound.

## Chain Traversal

To reconstruct the causal history of an action:

1. Start with the receipt of interest
2. Resolve all `parents` recursively
3. Build the DAG
4. Topological sort gives the causal order

## Delegation Chains

When `principal.type` is `agent` and `principal.auth_method` is `delegated_receipt`, the delegation authority flows through the `parents` chain. The root of the chain identifies the original human principal.
