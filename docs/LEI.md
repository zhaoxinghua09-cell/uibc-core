# The LEI: what its two check digits can prove

ISO 17442 defines the Legal Entity Identifier — the 20-character code GLEIF-accredited
Local Operating Units assign to legally distinct entities that take part in financial
transactions. It is the international counterpart of GB 32100's organisation number: a
neutral identifier with **no embedded intelligence** (the standard says so explicitly,
which is why no country code or register number can be read out of it).

Until this round the repository had nothing for it, and no reader in it could reject an
LEI with a wrong check digit.

## What is implemented

`uibc_core/lei.py`, checked by `tests/test_lei.py` (16 cases).

| element | rule | what the module does |
|---|---|---|
| length | `18!an2!n` — 18 alphanumerics plus 2 numeric check digits, 20 characters | length checked before anything else |
| alphabet | uppercase A-Z and 0-9, no separators, no special characters | refuses spaces, hyphens and a non-numeric tail, naming the offending character |
| 1-4 | LOU prefix, unique per issuer | reported by `lou()`; **not** checked against a list of allocated prefixes |
| 5-6 | the ROC reserves these to `00` for codes issued after 2012-11-30 | **not asserted** — see below |
| 7-18 | entity-specific part, assigned by the LOU | checked for alphabet only; the standard says it carries no embedded intelligence, so nothing is inferred from it |
| 19-20 | ISO/IEC 7064 MOD 97-10 check digits | verified (remainder 1) and computable (`check_digits()` = `98 - remainder`) |

The arithmetic: letters become two-digit values per ISO 8908 (`A` = 10 … `Z` = 35), the
whole string becomes one integer, and a correct identifier leaves `1 mod 97`. Computing
the digits instead appends `00` to the first 18 characters, takes the remainder, and
subtracts it from 98.

## Three published identifiers, used as arithmetic pins

`5493001KJTIIGC8Y1R12`, `529900T8BM49AURSDO55`, and `7LTWFZYICNSX8D621K86` all leave
remainder 1, and changing one check digit to `13` leaves remainder 2 — so the test can
distinguish "correct" from "one typing error" rather than only asserting a constant.
They are used **as arithmetic fixtures**: nothing in the module or the tests asserts
which entity holds them, and no lookup was made.

## The two absences, stated rather than implied

* **Positions 5-6 are not asserted to be `00`.** The ROC's structure page says they are
  reserved to zero, but identifiers issued before 2012-11-30 carry other characters
  there — `7LTW…` above is one of them, and it is a code GLEIF itself publishes. Asserting
  the rule would reject valid, current identifiers. `detail` says the assertion is absent.
* **No GLEIF lookup.** Whether the LEI is current, lapsed, or merged into another LEI is
  registry state. GLEIF publishes it; this module does not query it, and `detail` names
  the question as one for the data pool.

## The ceiling

A consistent LEI comes back **`INCONCLUSIVE`**, never `VERIFIED`, and a test reads the
source to fail if the word ever appears.

The check digits are internal redundancy: they prove a string wrong, never that it was
issued. Assignment is the LOU's act, the code carries no signature and no issuer field,
and maintenance status lives in a registry this build does not query.

## Sources

* ISO 17442:2012, §5.1-5.2 and annex A — the `18!an2!n` format, the ISO/IEC 7064
  MOD 97-10 scheme and the letter conversion (ISO 8908):
  `https://cdn.standards.iteh.ai/samples/59771/b4526b6c9dc04897b014c659ed70ad27/ISO-17442-2012.pdf`
* GLEIF, *ISO 17442: The Global Standard* — characters 1-4, 5-18, 19-20 and the worked
  layout example:
  `https://www.gleif.org/en/about-lei/iso-17442-the-lei-code-structure`
* Regulatory Oversight Committee, *Global LEI System* — the four-part structure, the
  reserved `00` at positions 5-6, and MOD 97-10 named as the check scheme:
  `https://www.leiroc.org/lei.htm`
