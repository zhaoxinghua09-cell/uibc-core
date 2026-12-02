# Reproduction: from a public URL to a green suite, on a machine we did not author on

The claim this document supports is narrow: **a third party can get from one public URL to the same numbers we publish, without credentials, using only what the repository makes public.** It does not claim an outside organisation has done it.

## What was run

Machine: a Linux cloud host that is not the machine the change was authored on (authoring host: Windows). Date: 2026-11-24. **Commit under test: `8a41372`** — every count below is a property of that commit, and a later `main` will not match them. No GitHub token, no AtomGit account, no private network path.

```
curl -sSL -o main.tar.gz https://codeload.github.com/zhaoxinghua09-cell/uibc-core/tar.gz/refs/heads/main
tar xzf main.tar.gz -C tree --strip-components=1     # at 8a41372: 2,568,257 bytes, 1,865 files
python3 -m venv venv                                  # Python 3.12.11
./venv/bin/pip install -e 'tree[verify]'
./venv/bin/pip install pytest
PYTHONPATH=tree ./venv/bin/python tree/tools/check_doc_facts.py
cd tree && PYTHONPATH=. ../venv/bin/python -m pytest tests -q
./venv/bin/python tree/tools/probe_reference_repos.py
```

## Observed

| Step | Result |
|---|---|
| Public tarball | 200, 2,568,257 bytes, 1,865 files (at `8a41372`) |
| `check_doc_facts.py` | `measured {'tests': 1173, 'checks': 20, 'modules': 35, 'attacks': 37, ...}`, `all published numbers match`, **0 mismatch** |
| `pytest tests` | **1471 passed, 33 skipped, 105 subtests passed** in 426.73 s (at `8a41372`) |
| `probe_reference_repos.py` | `ACPs-community` main → 0 files; the other eight → README.md only |

Two numbers that look inconsistent and are not: **1,173** is the count of test functions recorded in `docs/EVIDENCE-INDEX.md`; **1,471** is what pytest executes after parametrisation and subtests. Reporting either one as "the number of tests" without saying which is which is the kind of ambiguity this repository keeps having to correct.

## Limits of this document

- Run by us, on a second machine and a different operating system. That removes "it only works on the author's machine"; it does not remove "the author is judging the author".
- The 33 skips are platform-conditional and were not investigated here; a skip is not a pass.
- Row 6 of the eight "best" criteria stays **partial** until someone outside this project repeats exactly these steps and publishes what they got.

## The competitor table: who produced each number

`docs/repro-axis-snapshot.json` is the 15-object reading behind every 0-4 score quoted in the review notes: one row per public object, the commit it was measured at, and the four file-name tests that make a point each. Three checks run in CI and none of them needs the network:

| File | Command | What it refuses |
|---|---|---|
| `docs/repro-axis-snapshot.json` | `python tools/repro_axis.py --gate docs/repro-axis-snapshot.json` | a score sitting next to a row that was never measured, or next to a row with no public address |
| `docs/repro-axis-snapshot.json` + `docs/axis-registry.json` | `python tools/axis_registry.py --check docs/repro-axis-snapshot.json docs/axis-registry.json` | a row that quietly disappears, or an unresolved row that carries a score |
| `docs/repro-axis-snapshot.json` | `python tools/repro_axis.py --verify-provenance docs/repro-axis-snapshot.json` | a score edited by hand, or a ruler changed after the reading |

Regenerating the table (needs the network, roughly three to eight minutes, 15 anonymous clones):

```sh
python tools/repro_axis.py --out docs/repro-axis-snapshot.json --work /tmp/axis
python tools/repro_axis.py --verify-provenance docs/repro-axis-snapshot.json
```

What the provenance block proves and does not: it is a self-hash, not a signature. Editing a number breaks `rows_sha256`; editing `tools/repro_axis.py` after the reading breaks `tool_sha256`, which is why **any change to the ruler obliges a fresh reading** rather than a patched file. It does not stop someone who recomputes both hashes. A stranger's protection is not this block but the rule, which lets them re-run the same tool on the same public URLs and compare.

The tool hashes its own source with newlines normalised to LF, so the CRLF checkout on Windows and the LF checkout on the runners agree. Transport is recorded per row (`via`): on the machine used for the 2026-12-02 reading, `github.com:443` reset intermittently and 8 of the 15 rows were cloned over `ssh://git@github.com/...` instead. The content and the pinned `head` are the same either way; the address printed in each row stays the public HTTPS one, which is what a stranger clones.

### Do the points rest on files, or on names?

The ruler counts `name` matches, so a `conformance/v1.json` of zero bytes earns the corpus point. `tools/axis_thin_audit.py` answers this for the same clones the reading used, without changing the score (changing the rule would move every historical reading):

```sh
python tools/axis_thin_audit.py --work <the ruler's clone directory>
```

It reads emptiness from the git object id - every empty file shares `e69de29b...` - because the ruler's clones are `--filter=blob:none` and have no size column. Result for the 2026-12-02 reading: **0 of 15 objects** earn a point from zero-byte files only, recorded in `docs/axis-thin-audit.json` together with the head each clone sat on. The audit is weak on purpose and says so in the file: a two-byte file passes it.

### The rule is frozen, not just hashed

`docs/axis-rule-v1.json` writes down the four patterns and the scoring sentence that define 0-4, with the policy that changing any of them starts a new version and makes older readings **not comparable** (their tables must say so). `tools/axis_rule.py --check` compares the frozen text with what `tools/repro_axis.py` actually does, and CI runs it.

Why provenance is not enough: the legitimate path is *change a pattern, re-measure, commit both*. After that the snapshot and the tool agree, CI is green, and yesterday's numbers came from a different rule. Provenance only says "this reading came from this ruler"; it cannot say "this ruler is the one that produced yesterday's numbers". The frozen file can.
