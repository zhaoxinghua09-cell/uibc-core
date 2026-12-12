# The resident identity number: what a check can prove, and what it cannot

GB 11643-1999 *公民身份号码* is the 18-character number printed on a Chinese resident identity card. It is a **national standard for a number's structure**, not a DID method and not an agent identity code, and until this round this repository had no code that could reject a wrong one: everything said about it elsewhere was prose.

The exception, found while fixing this round's first red, is worth stating plainly: `uibc_core/privacy.py` already carried the MOD 11-2 table inline, as the "is this a real person's number" test behind probe P4. It was ten lines with no date check, no province table and no reader — enough to classify, not enough to say anything about a number. That table is now gone from `privacy.py`, which calls `id_code_cn.check_char` instead, so the scanner and the reader cannot drift apart about which strings are checksum-valid.

That gap mattered for a specific reason. The number is the most commonly cited "national identity code" in the country, and any claim of the form "we read national identity codes" that cannot reject a wrong one is a claim with nothing behind it.

## One number, two owners, and the red it caused

Written literally into a fixture, a checksum-valid identity number is precisely what probe P4 is built to find in the assets that ship with this repository. The first version of `tests/test_id_code_cn.py` did exactly that, and P4 went from `PASS` to `FAIL` (`D4=0 unresolved=11`) — the gate worked, on this round's own work, before CI ever saw it.

The fix was not to weaken P4. The repository's rule is that a real-looking value is built at runtime rather than written out (`tests/test_privacy.py` has said so in a comment above its constants for as long as those constants existed). So the standard's specimen is now assembled — `STANDARD_EXAMPLE = "110105" + "19491231" + "002" + "X"` — with a comment naming where it was published, and no checksum-valid number appears literally in any shipped asset. A new test asserts that the scanner and the reader agree about two numbers and one malformed string, so the shared table stays shared.

## What is implemented

`uibc_core/id_code_cn.py`, checked by `tests/test_id_code_cn.py` (28 cases).

| clause | rule | what the module does |
|---|---|---|
| 3 | four parts, length 18: address (6), birth date (8, `YYYYMMDD`), sequence (3), check (1) | splits and names each part; a wrong length is refused with the length read |
| 4 | check is ISO 7064:1983 **MOD 11-2**, weights `2^(t-1) mod 11` with `t` from the right, remainder table `1 0 X 9 8 7 6 5 4 3 2` | recomputes the check character; a mismatch is reported with the character found and the character the arithmetic gives |
| 5.1 | address code is the district of habitual residence per GB/T 2260 | **province level only** — 35 prefixes (34 province-level plus `91` for numbers issued abroad); the district table is not in hand and is not invented |
| 5.2 | birth date code | a real calendar date, not before 1900, not after today |
| 5.3 | sequence code | `000` refused as unassigned; parity reported as `sex()` (odd male, even female) |

The 15-character form of GB 11643-1989 is read as well: conversion prefixes the year with `19` (there is no century to choose — a 15-character year is always 19xx) and recomputes the check character. A conversion whose date does not exist (`month 13`, `31 February`) is refused rather than guessed. The standard's own printed example converts to the standard's own 18-character example — `110105 491231002` → `11010519491231002X` — and that equality is one of the tests, so the reader and the converter are pinned to each other.

## What it deliberately cannot say

**A consistent number comes back `INCONCLUSIVE`, never `VERIFIED`.** There is no code path from a parse to `VERIFIED` — same construction as `agent_identity_code.py`, and the `SPEC` dict advertises `max_state: INCONCLUSIVE` so a reader can check the ceiling without reading the code.

The check character is *internal redundancy*: it can prove a string **wrong**, and it can never prove a string **was issued**. GB 11643 puts allocation with the public security authorities, defines no registry a verifier may query, and the number carries no signature and no issuer field. So:

- `INVALID` — something contradicted: wrong check character, impossible date, future birth, unknown province prefix, sequence `000`, wrong length. This is a claim about *the string*, and it is supportable.
- `INCONCLUSIVE` — the string is internally consistent and nothing more. Whether it names a person is a question for the issuer, and none was asked.

Also not checked: whether a district code was ever assigned, whether the birth date matches a civil record, and whether the holder exists. An earlier draft of this module had a branch claiming a 15-character year outside 1900-1999 was refused — that branch was unreachable, since the conversion can only produce 19xx. It was removed rather than left as decoration, because a check that cannot fire reads like a check that passes.

## Privacy

Every argument to this module is personal data. It keeps no cache, writes nothing, logs nothing, and `detail` never repeats the full number (there is a test for that). The sample numbers in the tests are the ones GB 11643 prints or that its own arithmetic constructs; none is presented as belonging to anyone.

## Sources

- GB 11643-1999, *公民身份号码*, mandatory national standard, published 1999-01-19, in force 1999-07-01, last reviewed 2016-12-31: `https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=080D6FBF2BB468F9007657F26D60013E`
- Standard text (PDF, clause 4 formula and weight table), a copy served by the Beijing municipal housing authority: `https://zjw.beijing.gov.cn/Portals/0/zhuanti/fazhan/` — file *公民身份号码 GB 11643—1999*. The clause-4 formula and the weight table quoted above are taken from that copy.
- Referenced by the standard: GB/T 2260 (administrative division codes), GB/T 7408 (dates), ISO 7064:1983

## Still open

- The GB/T 2260 district table: with it, an address code could be checked at district level and a stale-but-once-real district would be distinguishable from one that never existed. Without it, province level is the honest ceiling and the `detail` says so.
- Anything about issuance, revocation, or a person. Those need a registry this repository does not have and will not claim.
