"""Resident identity number: GB 11643-1999, read strictly.

What this module is
-------------------
A checker for the 18-character citizen identification number defined by
GB 11643-1999, plus a reader for the 15-character form it replaced in 1999.
It answers one question — *does this string satisfy the number's own arithmetic
and its stated structure?* — and it refuses to answer the other question, *is
this number real?*.

Passing here is not evidence that a number was allocated to anyone. GB 11643
puts allocation with the public security authorities; the document defines no
registry a verifier can query and no signature an issuer signs. The number
carries no signature and no issuer field. Therefore the highest state this
module returns is `INCONCLUSIVE`, and — as in `agent_identity_code.py` — there
is no code path that produces `VERIFIED`: the check character is internal
redundancy, so it can prove a string *wrong* and can never prove it *issued*.

The standard, clause by clause, as implemented
----------------------------------------------
3   Structure: four parts, fixed length 18 — address code (6), birth date code
    (8, `YYYYMMDD`), sequence code (3), check character (1).
4   The check is ISO 7064:1983 MOD 11-2 over the first 17 digits: weights
    `W = 2^(i-1) mod 11` with `i` counted from the right, so the first 17 digits
    carry 7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2 and the sum must be `1 (mod 11)`.
    Equivalent, and what is computed here: `sum(a_i * W_i) mod 11` indexes the
    check-character table `1 0 X 9 8 7 6 5 4 3 2`. `X` stands for 10, and
    lowercase `x` is normalised to it.
5.1 Address code: the district (county, banner, district) of habitual residence
    per GB/T 2260. **This build carries the 34 province-level codes and the
    `91` (foreign) prefix, not the full district table** — no authoritative copy
    of GB/T 2260 is in hand, and inventing district codes from memory would
    accept numbers that cannot exist. So the address code is checked at
    province level only, and `detail` says so when a lookup was not attempted.
5.2 Birth date code: a real calendar date, not before 1900, not in the future.
5.3 Sequence code: `000` is not assigned to anyone; the last digit is odd for
    male and even for female holders, which `sex()` reports as the standard
    states it, not as an inference about a person.

What this module deliberately does not do
-----------------------------------------
* It does not decide that a number was issued, or that it belongs to a person
  who exists. Shape plus arithmetic is not allocation.
* It does not look up whether the district code was ever assigned, or whether
  the birth date matches a civil registration record.
* It does not treat the 15-character form as proof of anything. The 1989 form is
  readable because cards are still in circulation; conversion inserts `19` into
  the year and recomputes the check character, which is arithmetic, not
  evidence.

Privacy note
------------
Every string passed here is personal data. This module keeps no cache, writes
nothing to disk, and does not log its argument; `detail` never repeats the full
number.
"""

from __future__ import annotations

import datetime

from .interop_result import result

_METHOD = "GB 11643-1999 citizen identification number"

#: GB 11643-1999 clause 4, `W_t = 2^(t-1) mod 11`, t counted from the right.
WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)

#: GB 11643-1999 clause 4.2, remainder 0..10 -> check character; 10 is written X.
CHECK_CHARS = "10X98765432"

#: Province-level prefixes of GB/T 2260 (the address code's first two digits).
#: 71/81/82 are reserved for Taiwan, Hong Kong and Macao; 91 is "issued abroad".
PROVINCES = {
    "11": "Beijing", "12": "Tianjin", "13": "Hebei", "14": "Shanxi",
    "15": "Inner Mongolia", "21": "Liaoning", "22": "Jilin",
    "23": "Heilongjiang", "31": "Shanghai", "32": "Jiangsu", "33": "Zhejiang",
    "34": "Anhui", "35": "Fujian", "36": "Jiangxi", "37": "Shandong",
    "41": "Henan", "42": "Hubei", "43": "Hunan", "44": "Guangdong",
    "45": "Guangxi", "46": "Hainan", "50": "Chongqing", "51": "Sichuan",
    "52": "Guizhou", "53": "Yunnan", "54": "Tibet", "61": "Shaanxi",
    "62": "Gansu", "63": "Qinghai", "64": "Ningxia", "65": "Xinjiang",
    "71": "Taiwan (reserved)", "81": "Hong Kong (reserved)",
    "82": "Macao (reserved)", "91": "Issued abroad",
}

SPEC = {
    "standard": "GB 11643-1999",
    "title": "Citizen identification number",
    "length": 18,
    "parts": {"address": 6, "birth": 8, "sequence": 3, "check": 1},
    "check": "ISO 7064:1983 MOD 11-2",
    "previous_form": "15 characters, GB 11643-1989",
    "address_granularity": "province level (34 codes + 91); district table absent",
    "issuer": "public security authorities; no queryable registry is defined",
    "max_state": "INCONCLUSIVE",
}


def check_char(first17):
    """The check character GB 11643-1999 clause 4.2 assigns to 17 digits."""
    if len(first17) != 17 or not first17.isdigit():
        raise ValueError("check_char wants the first 17 digits, got %r" % (first17,))
    remainder = sum(int(c) * w for c, w in zip(first17, WEIGHTS)) % 11
    return CHECK_CHARS[remainder]


def as_eighteen(fifteen):
    """Convert the 1989 form to the 1999 form, or None if it cannot be read.

    The 15-character form carries a two-digit year; GB 11643-1989 was in force
    from 1989 to 1999, and the conversion rule used everywhere is to prefix the
    year with `19` and recompute the check character. There is no choice of
    century to make: a 15-character year is always 19xx. So the only thing that
    can make a conversion fail is the date itself — a month of 13, a 31st of
    February — and that is refused rather than guessed.
    """
    if not isinstance(fifteen, str) or len(fifteen) != 15 or not fifteen.isdigit():
        return None
    eighteen17 = fifteen[:6] + "19" + fifteen[6:]
    if _birth(int(eighteen17[6:10]), int(eighteen17[10:12]), int(eighteen17[12:14])) is None:
        return None
    return eighteen17 + check_char(eighteen17)


def _bad(detail, subject):
    return result("INVALID", subject or "<empty>", method=_METHOD, detail=detail,
                  scope="structure and check character only (GB 11643-1999 3-5.3)")


def _birth(year, month, day):
    try:
        return datetime.date(year, month, day)
    except ValueError:
        return None


def describe(number, today=None):
    """Return a seven-state document for one identification number.

    `INVALID` means something contradicted: a wrong check character, a date that
    is not on the calendar, a birth date after today, an unknown province
    prefix, an unassigned sequence. `INCONCLUSIVE` means the string is internally
    consistent and nothing more — the number's allocation is a matter for the
    issuer, and this build has no registry to ask.
    """
    if not isinstance(number, str):
        return _bad("not a string: %r" % (type(number).__name__,),
                    "<%s>" % type(number).__name__)
    raw = number.strip()
    if not raw:
        return _bad("empty string: no identification number supplied", "<empty>")

    if len(raw) == 15:
        converted = as_eighteen(raw)
        if converted is None:
            return _bad("15-character form does not convert: the year it implies "
                        "is outside 1900-1999, which is the only window the 1989 "
                        "form covered", raw)
        detail_prefix = ("read as the GB 11643-1989 15-character form and "
                         "converted to %s...; " % converted[:4])
        raw = converted
        scope_extra = ", converted from the 15-character form"
    else:
        detail_prefix = ""
        scope_extra = ""

    if len(raw) != 18:
        return _bad("length is %d, and GB 11643-1999 fixes it at 18%s"
                    % (len(raw), " (15 before conversion)" if scope_extra else ""), raw)

    body, given = raw[:17], raw[17].upper()
    if not body.isdigit():
        return _bad("the first 17 characters must be digits; %r is not"
                    % (next((c for c in body if not c.isdigit()), body),), raw)
    if given not in "0123456789X":
        return _bad("check character %r is not a digit or X" % (given,), raw)

    province = body[:2]
    if province not in PROVINCES:
        return _bad("address code starts %r, which is not one of the 34 "
                    "province-level prefixes of GB/T 2260 carried here (and the "
                    "district table is absent, so no finer lookup was attempted)"
                    % (province,), raw)

    year, month, day = int(body[6:10]), int(body[10:12]), int(body[12:14])
    born = _birth(year, month, day)
    if born is None:
        return _bad("birth date code %s is not a date on the calendar"
                    % (body[6:14],), raw)
    if year < 1900:
        return _bad("birth year %d precedes 1900, before the number form existed"
                    % (year,), raw)
    reference = today or datetime.date.today()
    if born > reference:
        return _bad("birth date code %s is in the future (today is %s)"
                    % (body[6:14], reference.isoformat()), raw)

    sequence = body[14:17]
    if sequence == "000":
        return _bad("sequence code 000 is not assigned to a holder", raw)

    derived = check_char(body)
    if derived != given:
        return _bad("check character is %r but MOD 11-2 over the first 17 digits "
                    "gives %r: the string is wrong, not merely unfamiliar"
                    % (given, derived), raw)

    return result(
        "INCONCLUSIVE",
        raw,
        method=_METHOD,
        detail=detail_prefix + (
            "internally consistent: province prefix %s (%s), a real birth date, "
            "a non-zero sequence, and check character %r as MOD 11-2 requires. "
            "Whether this number was issued to anyone is a question for the "
            "issuing authority; no registry is defined by GB 11643-1999 and none "
            "is queried here." % (province, PROVINCES[province], given)),
        scope="structure and check character only (GB 11643-1999 3-5.3)" + scope_extra,
    )


def sex(number):
    """'male' / 'female' from the sequence code's last digit, or None.

    GB 11643-1999 5.3 assigns odd sequence numbers to men and even to women. It
    is a statement about how the number was written, not a fact about a person,
    so nothing here should be read as knowing who someone is.
    """
    doc = describe(number)
    if doc["state"] != "INCONCLUSIVE":
        return None
    return "male" if int(doc["subject"][16]) % 2 else "female"
