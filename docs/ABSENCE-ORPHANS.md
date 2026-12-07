# The pages that admit the most, and what nothing names

`tools/absence_report.py` counts the sentences where a page says something is *not*
covered, *not* established, *not* a proof. Every page carrying three or more of them is
listed here with the decision that keeps it where it is.

It is a decision table, not a gate. A new page with three admissions will appear in the
tool's reading and will not turn anything red: making this a gate would mean asserting
that every page has to interest a test, which is a rule about taste wearing a rule about
evidence. What is checked is narrower and real - the page exists, it states the same
threshold the tool uses (3), it says in as many words that it is not a gate, and every
page it names is a page that is actually there. A table that invents a row is worse than
no table.

The reading on 2026-12-07: 439 pages scanned, 110 admissions, 62 pages carrying them,
192 pages any test names at all, **7 content orphans** - pages with three or more
admissions that no file in `tests/` mentions.

| Page | Admissions | Why it is not named by a test | What would name it |
| --- | --- | --- | --- |
| `docs/ECOSYSTEM-MAP.md` | 5 | It maps who else exists. The admissions are about *their* coverage and *our* reading of it, not about our behaviour. | A test that every peer in the map has a snapshot under `docs/peer-snapshots/` - the map would then be checkable against files instead of prose. |
| `docs/COMPOSITION-VERIFIER.md` | 4 | It explains a composition argument and, in passing, what composition does not prove. The admissions are the honest half of an argument that is checked elsewhere. | A test that the composition example in this page still verifies with the shipped verifier. |
| `docs/CROSSWALK-EU-MDR-ANNEX-I.md` | 4 | A crosswalk: article text, our row, and the sentence saying the mapping is ours and not a regulator's. The last part is an admission by nature. | A test that each crosswalked clause cites an article number that appears in the source text vendored under `docs/upstream-*`. |
| `docs/CROSSWALK-21CFR-PART-11.md` | 3 | Same shape as the MDR crosswalk. | Same. |
| `docs/CROSSWALK-NIST-SP800-53-AU.md` | 3 | Same shape. | Same. |
| `docs/REKOR-INCLUSION-2026-11-21.md` | 3 | It records one inclusion proof and says what one inclusion proof does not establish (freshness, log honesty, that the entry is ours). Those three are the point of the page. | A test that re-reads the vendored proof and checks the leaf hash it states. |
| `docs/external-review/20261117_29_fourlens-outsider_outsider_receipt.md` | 3 | A receipt written by the outside reviewer in the reviewer's own words. Editing it to suit a test would be editing evidence. | Nothing here. The reviewer's text should stay the reviewer's text; the page is named by the review index instead. |

The last row is the one that matters for the rule: **a document we are not allowed to
edit cannot be made to satisfy a test, and that is a reason to leave it, not a reason to
exempt it silently.** It is written down so the exemption is a decision.

Two consequences that are easy to get wrong:

- Being named is weaker than being asserted on. `pages_named_by_a_test` counts a mention
  in any `tests/test_*.py`, including a comment. 192 pages clear that bar; that number
  says the suite has heard of them, not that it judges them.
- The 62 pages that carry admissions are not 62 problems. Most admissions belong to the
  page that owns the fact, and moving them into a limits list would leave the fact
  unstated where it is needed.
