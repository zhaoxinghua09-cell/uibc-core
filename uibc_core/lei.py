"""Legal Entity Identifier: ISO 17442, read strictly.

What this module is
-------------------
A checker for the 20-character LEI defined by ISO 17442 (Financial services —
Legal entity identifier). It answers one question — *does this string satisfy
the identifier's own arithmetic and its stated structure?* — and it refuses the
other, *does this LEI belong to that entity, and is it still maintained?*.

The ceiling is `INCONCLUSIVE` for the same reason the other readers stop there:
assignment is an act of a Local Operating Unit (LOU) accredited by GLEIF, and
the code carries no signature and no issuer field. The check digits are internal
redundancy — they can prove a string *wrong*, never that it was *issued*. There
is no code path here that produces `VERIFIED`.

The standard, as implemented
----------------------------
Structure: 18 alphanumeric characters followed by 2 numeric check digits
(`18!an2!n`), 20 characters in all, uppercase A-Z and 0-9 only.

    1-4    LOU prefix, four characters, unique per LEI issuer
    5-6    the ROC's reserved positions, set to `00` for codes issued after
           2012-11-30 — **not asserted here**, see below
    7-18   entity-specific part, assigned by the LOU; ISO 17442 requires that it
           carry *no embedded intelligence* — no country code, no register
           number, nothing a reader may infer
    19-20  check digits

Check digits: ISO/IEC 7064 MOD 97-10. Letters are converted to two-digit numbers
per ISO 8908 (`A` = 10 … `Z` = 35), the 20-character string becomes one integer,
and the identifier is correct when that integer is `1 (mod 97)`. To *compute*
the digits: convert the first 18 characters, append `00`, take the remainder
mod 97, and the digits are `98 - remainder`.

What this module deliberately does not do
-----------------------------------------
* It does not look the LEI up in the GLEIF data pool, so it cannot say whether
  the code is current, lapsed, or merged into another LEI. GLEIF publishes that
  data; this module does not query it.
* It does not assert the reserved positions 5-6 are `00`. The ROC's structure
  page says they are set to zero, but codes issued before 2012-11-30 predate
  that rule and carry other letters there — `7LTW…` among them. Refusing them
  would reject identifiers that GLEIF itself publishes, so the assertion is
  absent and `detail` says so.
* It does not decide that an entity exists, or that the LOU prefix was ever
  allocated. Neither is a property of the string.

Privacy note
------------
An LEI identifies a legal entity, not a natural person — though the standard
does allow a sole trader's LEI to be tied to a named person. This module keeps
no cache, writes nothing to disk, and does not log its argument.
"""

from __future__ import annotations

from .interop_result import result

_METHOD = "ISO 17442 legal entity identifier"

#: ISO 8908 letter values: `A` = 10 … `Z` = 35, so a letter becomes two digits.
LETTER_VALUES = {chr(c): c - 55 for c in range(ord("A"), ord("Z") + 1)}

#: The two positions the ROC's structure page reserves to `00`, not asserted.
RESERVED_POSITIONS = (4, 6)

SPEC = {
    "standard": "ISO 17442",
    "title": "Financial services — Legal entity identifier (LEI)",
    "length": 20,
    "format": "18!an2!n",
    "parts": {"lou_prefix": 4, "reserved": 2, "entity": 12, "check_digits": 2},
    "check": "ISO/IEC 7064 MOD 97-10",
    "max_state": "INCONCLUSIVE",
    "not_checked": [
        "GLEIF data pool membership and maintenance status",
        "whether positions 5-6 are 00 (pre-2013 codes carry other characters)",
        "whether the LOU prefix was allocated",
    ],
}


def to_number(text):
    """The MOD 97-10 integer of a string: letters become two digits each."""
    digits = []
    for ch in text:
        if ch.isdigit():
            digits.append(ch)
        elif ch in LETTER_VALUES:
            digits.append(str(LETTER_VALUES[ch]))
        else:
            raise ValueError(
                f"character {ch!r} is neither a digit nor an uppercase letter")
    return int("".join(digits))


def check_digits(entity18):
    """The two check digits ISO 17442 5.1 gives for the first 18 characters."""
    if not isinstance(entity18, str):
        raise TypeError(
            f"check_digits() needs a string, not {type(entity18).__name__}")
    if len(entity18) != 18:
        raise ValueError(
            f"check_digits() needs 18 characters, got {len(entity18)}")
    if not entity18.isalnum():
        raise ValueError("the first 18 characters must be A-Z and 0-9 only")
    remainder = to_number(entity18 + "00") % 97
    value = 98 - remainder
    return f"{value:02d}"


def _bad(detail, subject):
    return result("INVALID", subject or "<empty>", method=_METHOD, detail=detail,
                  scope="structure and check digits only (ISO 17442)")


def describe(lei):
    """Return a seven-state document for one LEI.

    `INVALID` means something contradicted: a length that is not 20, a character
    outside A-Z and 0-9, a non-numeric tail where the check digits belong, or
    check digits that fail MOD 97-10. `INCONCLUSIVE` means the string is
    internally consistent and nothing more.
    """
    if not isinstance(lei, str):
        return _bad(f"not a string: {type(lei).__name__}",
                    f"<{type(lei).__name__}>")
    raw = lei.strip()
    if not raw:
        return _bad("empty string: no identifier supplied", "<empty>")

    upper = raw.upper()
    normalised = "" if upper == raw else ", read case-insensitively"
    if len(upper) != 20:
        return _bad(f"length is {len(upper)}, and ISO 17442 fixes it at 20 "
                    "(18!an2!n)", upper)
    if not upper.isalnum():
        offender = next(c for c in upper if not c.isalnum())
        return _bad(f"character {offender!r} is neither a digit nor a letter; "
                    "the code has no separators and no special characters",
                    upper)
    if not upper[:18].isascii() or not upper[18:].isdigit():
        return _bad("positions 19-20 must be the two numeric check digits, and "
                    f"{upper[18:]!r} is not numeric", upper)

    given = upper[18:]
    derived = check_digits(upper[:18])
    if derived != given:
        return _bad(
            f"check digits are {given!r} but MOD 97-10 over the first 18 "
            f"characters gives {derived!r}: the string is wrong, not merely "
            "unfamiliar", upper)

    return result(
        "INCONCLUSIVE",
        upper,
        method=_METHOD,
        detail=(
            f"internally consistent: LOU prefix {upper[:4]!r}, entity part "
            f"positions 7-18, and check digits {given!r} as MOD 97-10 requires. "
            "Whether this LEI is current, or belongs to the entity someone "
            "claims, is a question for the GLEIF data pool, which this module "
            "does not query. Positions 5-6 are not asserted to be '00': the "
            "ROC reserves them for that, but codes issued before 2012-11-30 "
            f"carry other characters there.{normalised}"),
        scope="structure and check digits only (ISO 17442); GLEIF lookup absent",
    )


def lou(lei):
    """The four-character LOU prefix, or None if the string is invalid."""
    doc = describe(lei)
    if doc["state"] != "INCONCLUSIVE":
        return None
    return doc["subject"][:4]
