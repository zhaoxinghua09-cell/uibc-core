"""Unified social credit identifier: GB 32100-2015, read strictly.

What this module is
-------------------
A checker for the 18-character 统一社会信用代码 defined by GB 32100-2015 (法人
和其他组织统一社会信用代码编码规则). It answers one question — *does this string
satisfy the code's own arithmetic and its stated structure?* — and it refuses
the other, *is this organisation registered under this code?*.

The ceiling is the same as `id_code_cn`'s and for the same reason: allocation
is an act of the registrar. GB 32100 defines no registry endpoint a verifier
may query, the code carries no signature and no issuer field, and the check
character is internal redundancy — it can prove a string *wrong*, never that it
was *issued*. So the highest state here is `INCONCLUSIVE`, and there is no code
path that produces `VERIFIED`.

The standard, clause by clause, as implemented
----------------------------------------------
4.1 Structure: 18 characters, five parts — registration authority (1), entity
    category (1), administrative division (6), subject identifier (9), check
    character (1). The character set is digits and uppercase letters **without
    I, O, Z, S, V**; 31 characters in all.
4.2.1 Registration authority (position 1), table 2: `1` 机构编制, `5` 民政,
    `9` 工商, `Y` 其他. Anything else contradicts the standard.
4.2.2 Entity category (position 2), table 3: `1`, `2`, `3`, `9` for the three
    named authorities. **The authority-to-category pair is not asserted**: the
    accessible copy of table 3 is garbled where 工商's rows are printed, and the
    four legal values are the same set for every named authority anyway, so
    asserting the pair would add a rule the text does not clearly support.
4.2.3 Administrative division (positions 3-8) per GB/T 2260. **Only the
    province prefix (positions 3-4) is carried here**, sharing
    `id_code_cn.PROVINCES`; the district table is absent and is not invented, so
    `detail` says the finer lookup was not attempted.
4.2.4 Subject identifier (positions 9-17) is an organisation code per GB 11714.
    **GB 11714's own check character is not implemented** — that is a second
    standard this build does not have, and pretending to check it would be the
    kind of claim this repository exists to refuse. Positions 9-17 are only
    checked for membership in the character set.
4.2.5 Check character (position 18): MOD 31-3, weights
    `W_i = 3^(i-1) mod 31` for `i = 1..17`, `C18 = 31 - (sum C_i * W_i mod 31)`,
    with `31` written as `0` and `30` written as `Y`. The character-to-value
    table of annex A is carried as `CHARSET`, whose index *is* the value.

What this module deliberately does not do
-----------------------------------------
* It does not decide that an organisation exists, or that the code was ever
  allocated to it.
* It does not check the 主体标识码 against GB 11714, and it says so rather than
  implying the nine characters were verified.
* It does not resolve positions 3-8 below province level.

Privacy note
------------
A credit identifier is a public registration number, not personal data, but a
sole trader's code is tied to a named person. This module keeps no cache, writes
nothing to disk, and does not log its argument; `detail` echoes at most a prefix.
"""

from __future__ import annotations

from .id_code_cn import PROVINCES
from .interop_result import result

_METHOD = "GB 32100-2015 unified social credit identifier"

#: GB 32100-2015 annex A, table A.1: the 31-character set, in value order.
#: Index *is* the value: `0`-`9` are 0-9, then the letters without I, O, Z, S, V.
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"

#: Clause 4.2.5, table 4: `W_i = 3^(i-1) mod 31`, i counted from the left.
WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)

#: Clause 4.2.1, table 2: position 1.
AUTHORITIES = {
    "1": "establishment quota (机构编制)",
    "5": "civil affairs (民政)",
    "9": "industry and commerce, now market regulation (工商)",
    "Y": "other (其他)",
}

#: Clause 4.2.2, table 3: the legal values of position 2. The pair is not checked.
CATEGORIES = "1239"

#: Letters the standard excludes from the code. They are absent from the
#: check-character values too, which is why the value of `Y` is 30, not 34.
EXCLUDED_LETTERS = {
    "I": "looks like 1",
    "O": "looks like 0",
    "Z": "looks like 2",
    "S": "looks like 5",
    "V": "looks like U",
}

#: Only digits and uppercase letters may appear anywhere in the code.
_ASCII_UPPER = "".join(chr(c) for c in range(ord("A"), ord("Z") + 1))

SPEC = {
    "standard": "GB 32100-2015",
    "title": "Coding rule of the unified social credit identifier",
    "length": 18,
    "parts": {"authority": 1, "category": 1, "division": 6,
              "subject": 9, "check": 1},
    "charset": "0-9 and A-Z without I, O, Z, S, V (31 characters)",
    "check": "MOD 31-3, W_i = 3^(i-1) mod 31",
    "excluded_letters": EXCLUDED_LETTERS,
    "max_state": "INCONCLUSIVE",
    "not_checked": ["GB 11714 check character of the 9-character subject code",
                    "administrative division below province level"],
}


def char_value(ch):
    """Annex A value of one character, or None if it is not in the code set."""
    try:
        return CHARSET.index(ch.upper())
    except ValueError:
        return None


def check_char(prefix17):
    """The check character clause 4.2.5 gives for a 17-character prefix.

    `31` is written `0` and `30` is written `Y`, which is the whole reason the
    check set has 31 members: MOD 31-3 leaves values 0..30 and the code prints
    them with the same 31 characters the body uses.
    """
    if not isinstance(prefix17, str):
        raise TypeError(
            f"check_char() needs a string, not {type(prefix17).__name__}")
    if len(prefix17) != 17:
        raise ValueError(
            f"check_char() needs 17 characters, got {len(prefix17)}")
    unknown = [c for c in prefix17 if char_value(c) is None]
    if unknown:
        raise ValueError(
            f"character {unknown[0]!r} is not in the GB 32100 code set")
    total = sum(char_value(c) * w for c, w in zip(prefix17, WEIGHTS))
    remainder = total % 31
    value = 31 - remainder
    if value == 31:                      # MOD(n, 31) == 0
        return "0"
    return CHARSET[value]


def _bad(detail, subject):
    return result("INVALID", subject or "<empty>", method=_METHOD, detail=detail,
                  scope="structure and check character only (GB 32100-2015 4.1-4.2.5)")


def describe(code):
    """Return a seven-state document for one credit identifier.

    `INVALID` means something contradicted: a character outside the code set, a
    length that is not 18, a registration authority that table 2 does not list,
    a category outside table 3's four values, a division prefix that is not a
    province of GB/T 2260, or a check character the arithmetic does not give.
    `INCONCLUSIVE` means the string is internally consistent and nothing more.
    """
    if not isinstance(code, str):
        return _bad(f"not a string: {type(code).__name__}",
                    f"<{type(code).__name__}>")
    raw = code.strip()
    if not raw:
        return _bad("empty string: no credit identifier supplied", "<empty>")

    upper = raw.upper()
    normalised = "" if upper == raw else ", read case-insensitively"
    if len(upper) != 18:
        return _bad(f"length is {len(upper)}, and GB 32100-2015 fixes it at 18",
                    upper)

    for ch in upper:
        if ch.isdigit():
            continue
        if ch not in _ASCII_UPPER:
            return _bad(
                f"character {ch!r} is neither a digit nor a letter", upper)
        if ch not in CHARSET:
            return _bad(
                f"letter {ch!r} is not in the code set: GB 32100-2015 4.1 "
                f"excludes I, O, Z, S, V ({EXCLUDED_LETTERS[ch]}).", upper)

    authority = upper[0]
    if authority not in AUTHORITIES:
        return _bad(
            f"registration authority character {authority!r} is not one of "
            "table 2's 1, 5, 9, Y", upper)

    category = upper[1]
    if authority in ("1", "5", "9") and category not in CATEGORIES:
        return _bad(
            f"entity category character {category!r} is not one of table 3's "
            "1, 2, 3, 9", upper)

    division = upper[2:8]
    if not division.isdigit():
        return _bad(
            "administrative division positions 3-8 must be digits, and "
            f"{division!r} is not", upper)
    province = division[:2]
    if province not in PROVINCES:
        return _bad(
            f"division prefix {province!r} is not one of the 34 province-level "
            "prefixes of GB/T 2260 carried here (the district table is absent, "
            "so no finer lookup was attempted)", upper)

    subject = upper[8:17]
    if subject == "0" * 9:
        return _bad(
            "subject identifier 000000000 is not an organisation code", upper)

    given = upper[17]
    derived = check_char(upper[:17])
    if derived != given:
        return _bad(
            f"check character is {given!r} but MOD 31-3 over the first 17 "
            f"characters gives {derived!r}: the string is wrong, not merely "
            "unfamiliar", upper)

    return result(
        "INCONCLUSIVE",
        upper,
        method=_METHOD,
        detail=(
            "internally consistent: authority "
            f"{authority} ({AUTHORITIES[authority]}), category {category}, "
            f"division prefix {province} ({PROVINCES[province]}), a non-zero "
            f"subject identifier, and check character {given!r} as MOD 31-3 "
            "requires. The nine-character subject identifier is **not** checked "
            "against GB 11714 — that standard is not implemented here — and "
            "whether this code was issued to an organisation is a question for "
            f"the registrar, which defines no registry a verifier may query."
            f"{normalised}"),
        scope="structure and check character only (GB 32100-2015 4.1-4.2.5); "
              "the GB 11714 check of the subject identifier is absent",
    )


def authority(code):
    """The registration authority, as the standard names it, or None if invalid."""
    doc = describe(code)
    if doc["state"] != "INCONCLUSIVE":
        return None
    return AUTHORITIES[doc["subject"][0]]


def division(code):
    """The six-character division code, or None if the string is invalid."""
    doc = describe(code)
    if doc["state"] != "INCONCLUSIVE":
        return None
    return doc["subject"][2:8]
