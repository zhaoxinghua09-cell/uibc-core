# The controls: every place we break something on purpose and demand it turn red

A check that has never failed is a decoration. This page lists the places in this
repository where something is deliberately made wrong, and what must happen next.
Each row names the file and the exact string that carries the control, so the list
itself can be checked — `tests/test_controls_are_real.py` reads this page and fails
if a row points at a string that is no longer in the file it names.

The point is not that we have more controls than someone else. It is that a reader
can, from this page alone, pick any claim in the repository and find the experiment
that would show the claim's check is capable of failing.

## The rows

<!-- controls: begin -->
| # | fact the control attacks | where | exact string that must exist | what must happen |
|---|---|---|---|---|
| 1 | the project version | `.github/workflows/ci.yml` | `Negative control (a wrong version must fail)` | `pyproject.toml` is set to `0.0.0`; `tests/test_readme_version_claim.py` must FAIL; restored, it must PASS |
| 2 | a published number (module count in the paper) | `.github/workflows/ci.yml` | `Negative control (a wrong published number must fail)` | one measured number is bumped by one in `paper/paper.md`; `tests/test_doc_facts.py` must FAIL; restored, it must PASS |
| 3 | a package byte | `.github/workflows/manifest-verify-demo.yml` | `Flip one byte, the Action must FAIL` | the Action passes on an intact tree, then one byte is flipped and it must FAIL |
| 4 | which defect explains a failure | `.github/workflows/ci.yml` | `Two defects at once must not explain each other away` | two injected defects are planted together; the tool must not attribute the result to one of them |
| 5 | a competitor's verdict | `.github/workflows/ci.yml` | `A competitor's "reject" must come from the numbers` | a rejection is only credited when the numbers behind it are the ones we published |
| 6 | a mutated corpus | `tools/tamper_matrix.py` | `rejected without the expected words` | every mutant must be rejected, and rejected for the stated reason; a rejection for the wrong reason is counted as unclear, not as a pass |
| 7 | the receipt-versus-commit binding | `tools/outsider_rerun.py` | `sealed before its carrier existed` | a receipt that names a commit after the tip must be refused |
| 8 | a generated document | `tools/rebuild.py` | `stale:` | a document that no longer matches what its generator would write must be reported stale, not silently accepted |
| 9 | a citation year | `.github/workflows/ci.yml` | `Negative control (a wrong citation year must fail)` | one `year = {…}` in `CITATION.bib` is set to 2019; `tests/test_citation_years.py` must FAIL; restored, it must PASS |
| 10 | this page | `.github/workflows/ci.yml` | `Negative control (a control page that lies must fail)` | row 8 is edited so it names a string that is not in `rebuild.py`; `tests/test_controls_are_real.py` must FAIL; restored, it must PASS |
<!-- controls: end -->

## What is covered, and what is not

Covered by rows 1–2 and 9: the three kinds of fact a stranger checks first — what
version this is, how many things the paper says the project has, and what year the
citation kit claims. Row 9 is the only one whose fact lives outside the build: the
BibTeX entry is copied into other people's papers, so nothing in this repository
would ever read it back without that test. Rows 3–5 are the
demonstration workflows, where the point of the job is to show the gate refusing
something. Rows 6–8 are the tools, where the refusal is the product.

## What this mechanism does not cover

Named here so it is not mistaken for covered, and checked by
`tests/test_controls_are_real.py` - a limit nobody re-reads is a limit that quietly
disappears from the page:

- **No third-party mutation runner.** There is a hand-built mutation corpus
  (`benchmarks/corpus/mutation-corpus-*.json`, `docs/MUTATION-PROBES.md`), but no
  `mutmut` / `cosmic-ray` / `stryker` integration. The corpus is ours, which keeps it
  aligned with our claims and makes it harder to trust as an independent judge.
- **Row coverage is not assertion coverage.** Ten controls over a suite of roughly
  four thousand test functions is a statement about ten facts, not about the suite.
- **The refusal strings can be satisfied by accident.** Rows 6-8 assert that a
  particular phrase exists in a tool; they do not prove the phrase is reached on every
  path. That gap is why row 4 exists: to attack the attribution itself.
- **The base-side oracle fix is a proposal, not a control.** Its shape lives in
  `docs/proposals/trusted-oracle-min-verifier.patch` and it is deliberately not applied
  here, so `trusted-verify` stays red and `CANNOT JUDGE` is not live today.
- **The absence report is a reading, not a gate.** `tools/absence_report.py` lists the
  sentences where a page admits a limit and shows which of those pages the limits section
  here cites. It does not fail on a gap, because a gate over prose would be a claim that
  the prose is complete - which is the mistake this section exists to prevent.
- **Seven pages carry three or more admissions and no test names them.** The reading is
  `content_orphans` in `tools/absence_report.py`; the decision for each page is written in
  `docs/ABSENCE-ORPHANS.md`. One of the seven is an outside reviewer's own receipt, and the
  table says so rather than exempting it quietly. This stays a reading: a new page with
  three admissions does not turn a pull request red, it turns up in a number for someone to
  decide about.
- **Nothing here is third-party evidence.** Every drill in this page was run by the
  same operator who wrote the control; `independent_party_runs` is 0.

## How to run one row by hand

```
# row 1
cp pyproject.toml /tmp/pyproject.bak
python -c 'import re,pathlib;p=pathlib.Path("pyproject.toml");s=p.read_text();p.write_text(re.sub(r"(?m)^version = \"[^\"]+\"","version = \"0.0.0\"",s,count=1))'
python -m pytest tests/test_readme_version_claim.py -q   # must fail
cp /tmp/pyproject.bak pyproject.toml
python -m pytest tests/test_readme_version_claim.py -q   # must pass

# row 6
python tools/tamper_matrix.py --check                    # exit 0, and "unclear" must be 0

# row 7
python tools/outsider_rerun.py --seal-check --as HEAD    # refuses a receipt that names a later commit

# row 8
python tools/rebuild.py --check                          # names the document, never silently rewrites it

# row 9
cp CITATION.bib /tmp/CITATION.bib.bak
python -c 'import pathlib,re;p=pathlib.Path("CITATION.bib");s=p.read_text();p.write_text(re.sub(r"(?m)^(\s*year\s*=\s*\{)\d{4}(\})",r"\g<1>2019\g<2>",s,count=1))'
python -m pytest tests/test_citation_years.py -q           # must fail
cp /tmp/CITATION.bib.bak CITATION.bib
python -m pytest tests/test_citation_years.py -q           # must pass
```

Rows 1–2, 9 and 10 were last proved by hand on 2026-12-07 (results recorded in
`docs/OUTSIDER-RERUN.md`'s sibling round notes and in the `docs-claims` job's own
steps). Rows 6–8 are exercised by the suite every run; the phrase check in
`tests/test_controls_are_real.py` only guarantees the control is still where this page
says it is.
