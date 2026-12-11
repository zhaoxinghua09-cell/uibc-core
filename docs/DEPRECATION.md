# Retiring a component

Order 22 section 4 names "a component is permanently retired" as a scenario that must
have a route. This page is the route and the record format. It is deliberately short:
a deprecation policy that takes ten pages to read does not get followed at the moment
it matters.

## 1. The four states

| State | Meaning | What a reader may conclude |
|---|---|---|
| `ACTIVE` | maintained, in the conformance run | use it |
| `FROZEN` | no new features, security fixes only | it works; do not build on it |
| `DEPRECATED` | a replacement is named and tested | move; the clock is published |
| `RETIRED` | no longer run by us | it may still work; we no longer say it does |

Nothing moves from `ACTIVE` to `RETIRED` in one step. `FROZEN` exists so that
"we stopped adding to it" and "we stopped standing behind it" are different sentences.

## 2. What a deprecation notice must contain

Six fields, all required, checked by `tests/test_portability.py`:

```json
{
  "component": "ORB",
  "from_state": "ACTIVE",
  "to_state": "DEPRECATED",
  "announced_on": "2026-12-11",
  "replacement": "a named component, or NONE with a reason",
  "migration_test": "a command that fails if the replacement cannot read the old data",
  "last_bundle": "governance/export-bundle.json at the last commit that supported it"
}
```

`replacement: NONE` is allowed only when the component's data has no successor; then
`migration_test` must say how a reader exports and keeps the data.

## 3. What retirement may not do

- It may not delete the vectors. A retired component's vectors stay in `vectors/` with
  the tag `retired`, because the ability to re-check old work is the whole point of
  keeping evidence.
- It may not rewrite historical reports. A report produced by a retired verifier keeps
  its `verifier_version`; the new verifier's opinion of it goes in `revalidations`, and
  the two are never merged (order 22, section 5).
- It may not leave the export bundle without that component's records. Removing the
  component from the code and the data from the export in the same release is how
  history disappears.

## 4. Current state

No component has ever been retired here, so this page describes a route that has not
been walked. `tools/portability_gate.py` reports `DEPRECATION_PATH: PARTIAL` for
exactly that reason: six scenarios documented, zero rehearsed. Writing the policy is
not the same as surviving a retirement, and the report does not conflate them.

`governance/components.json` holds the current state per component; ORB appears there
as a name with no implementation behind it, which is the first retirement question
this project will have to answer.