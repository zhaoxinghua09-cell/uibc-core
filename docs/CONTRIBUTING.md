# Taking over

Section 4 of execution order 22 lists "a third party takes over maintenance" as a
scenario to design for. Designing for it means the takeover is a sequence of
commands, not a conversation.

## 1. Fork and run

```
git clone https://github.com/UIBC/uibc-core yours
cd yours
git remote add upstream https://github.com/UIBC/uibc-core
pip install -e ".[verify,interop,conformance]"
python -m unittest discover -s tests -p "test_*.py"
python tools/check_prepush_obligations.py
```

`check_prepush_obligations.py` is the gate that decides whether a push would go stale
the moment it lands: it re-runs the generated artifacts and fails if any of them
would change. It does not need our CI to run, and it does not phone home.

## 2. What you inherit that you did not write

| Artifact | What it means for you |
|---|---|
| `governance/export-bundle.json` | the data, self-contained; verify with `portability.verify_bundle` |
| `docs/outsider-rerun-receipt.json` | a sealed description of one commit's tree; a new commit needs a new seal, and the old one is not a lie, it is older |
| `governance/transparency-log.json` | eight leaves over the evidence; if you rebuild the log, declare the reset and say why |
| `.github/workflows/` | the checks we gate merges on; you may change them, but the numbers on the pages stop matching if you do |
| `governance/incidents.json` | two real incidents with what we did; keep them, they are the reason the current shapes exist |

## 3. The parts that are ours and should not become yours

- `UIBC` as a name, the logo, and the brand assets in `brand/`. A fork is a fork;
  do not ship it under our marks.
- The published npm/PyPI names. Publish under your own.
- The two external verification nodes in `docs/EXTERNAL-NODES.md`. They agreed to run
  *our* build; a new maintainer must ask again.

## 4. What a takeover actually costs, measured

The suite is 4,000+ tests and runs in minutes on one machine. `docs/EVIDENCE-INDEX.md`
carries the current count (a number written here would be stale within a week).
Two things will cost you more than the tests:

1. **The generated artifacts.** Roughly a dozen pages are rebuilt by tools, and
   pushing a hand-edited version of one is the most common way a green tree turns
   red. Run `check_prepush_obligations.py` before every push.
2. **The receipt discipline.** The outsider receipt is sealed over a commit, then the
   board and the index are rebuilt from it. Doing those in the wrong order costs an
   extra sealing round; the order is written in `tools/outsider_rerun.py`.

## 5. If you disagree with a verdict

Every verdict in this repository is three-valued and every refusal carries a code.
If you think a `FAIL` is wrong, the corpus case is the argument: open the case, run
it, show the output. A disagreement settled by prose is not settled.