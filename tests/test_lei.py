"""ISO 17442: the LEI, its MOD 97-10 check digits, and its ceiling.

Three kinds of test are kept apart on purpose:

* the standard's own arithmetic — ISO 8908 letter values (`A` = 10 … `Z` = 35),
  the conversion to one integer, and the two ways the check digits are used
  (verify: remainder 1; compute: `98 - remainder` over the first 18 characters
  plus `00`);
* the refusals — a length that is not 20, a character outside A-Z and 0-9, a
  non-numeric tail, check digits the arithmetic does not give, and the case of
  positions 5-6 that must *not* be refused;
* the ceiling — a consistent LEI comes back `INCONCLUSIVE`, never `VERIFIED`,
  because assignment is the LOU's act and maintenance status lives in GLEIF's
  data pool, which this module does not query.

The valid codes below are published identifiers in public circulation, used as
arithmetic fixtures; nothing here asserts which entity holds them, and no lookup
was made.
"""

from __future__ import annotations

import os
import sys
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import lei as lei_mod  # noqa: E402

#: Published LEIs, used only as arithmetic fixtures: two issued under the
#: post-2012 structure (positions 5-6 are `00`) and one before it.
PUBLISHED = ("5493001KJTIIGC8Y1R12", "529900T8BM49AURSDO55",
             "7LTWFZYICNSX8D621K86")

#: ISO 8908 letter values, transcribed here so the module is checked against the
#: standard rather than against itself.
LETTER_VALUES = {chr(c): c - 55 for c in range(ord("A"), ord("Z") + 1)}


def independent_remainder(code):
    """MOD 97-10 recomputed from the transcribed table, not from the module."""
    digits = "".join(str(LETTER_VALUES[c]) if c.isalpha() else c for c in code)
    return int(digits) % 97


class TestTheArithmetic(unittest.TestCase):
    def test_the_letter_values_start_at_ten_and_end_at_thirty_five(self):
        self.assertEqual(LETTER_VALUES["A"], 10)
        self.assertEqual(LETTER_VALUES["Z"], 35)
        self.assertEqual(len(LETTER_VALUES), 26)
        self.assertEqual(lei_mod.LETTER_VALUES, LETTER_VALUES)

    def test_a_valid_identifier_leaves_remainder_one(self):
        for code in PUBLISHED:
            self.assertEqual(independent_remainder(code), 1, code)
            self.assertEqual(lei_mod.describe(code)["state"], "INCONCLUSIVE")

    def test_one_wrong_digit_in_the_check_digits_leaves_two(self):
        self.assertEqual(independent_remainder(PUBLISHED[0][:-2] + "13"), 2)
        self.assertEqual(lei_mod.describe(PUBLISHED[0][:-2] + "13")["state"],
                         "INVALID")

    def test_the_check_digits_can_be_computed_from_the_first_eighteen(self):
        for code in PUBLISHED:
            self.assertEqual(lei_mod.check_digits(code[:18]), code[18:], code)
            # and the standard's two-step reading agrees: 98 - remainder of
            # the first 18 characters with 00 appended
            remainder = independent_remainder(code[:18] + "00")
            self.assertEqual(f"{98 - remainder:02d}", code[18:])

    def test_check_digits_refuses_a_wrong_length_or_a_bad_character(self):
        for bad in ("5493001KJTIIGC8Y1", "5493001KJTIIGC8Y1R1", ""):
            with self.assertRaises(ValueError):
                lei_mod.check_digits(bad)
        with self.assertRaises(ValueError):
            lei_mod.check_digits("5493001KJTIIGC8Y1-")

    def test_to_number_refuses_a_character_outside_the_alphabet(self):
        with self.assertRaises(ValueError):
            lei_mod.to_number("5493 001KJTIIGC8Y1R")


class TestTheRefusals(unittest.TestCase):
    def assertInvalid(self, code, needle):
        doc = lei_mod.describe(code)
        self.assertEqual(doc["state"], "INVALID", doc["detail"])
        self.assertIn(needle, doc["detail"])

    def test_a_wrong_length(self):
        self.assertInvalid("5493001KJTIIGC8Y1R1", "fixes it at 20")

    def test_a_separator_or_a_space_inside_the_code(self):
        self.assertInvalid("5493 001KJTIIGC8Y1R12", "fixes it at 20")
        self.assertInvalid("5493-001KJTIIGC8Y1R1", "neither a digit nor a letter")

    def test_a_non_numeric_tail_where_the_check_digits_belong(self):
        self.assertInvalid("5493001KJTIIGC8Y1R1X", "must be the two numeric")

    def test_an_empty_string_and_a_non_string(self):
        self.assertInvalid("", "no identifier supplied")
        doc = lei_mod.describe(None)
        self.assertEqual(doc["state"], "INVALID")
        self.assertIn("not a string", doc["detail"])


class TestWhatIsNotAsserted(unittest.TestCase):
    def test_a_pre_2013_code_is_not_refused_for_its_reserved_positions(self):
        """The ROC reserves positions 5-6 to 00; codes issued before 2012-11-30
        carry other letters there, and GLEIF publishes them. Refusing them would
        be a rule the standard's own data contradicts."""
        doc = lei_mod.describe("7LTWFZYICNSX8D621K86")
        self.assertEqual(doc["state"], "INCONCLUSIVE")
        self.assertEqual(doc["subject"][4:6], "FZ")
        self.assertIn("not asserted to be '00'", doc["detail"])

    def test_the_detail_names_the_lookup_that_was_not_made(self):
        doc = lei_mod.describe(PUBLISHED[0])
        self.assertIn("GLEIF data pool", doc["detail"])
        self.assertIn("GLEIF", " ".join(lei_mod.SPEC["not_checked"]))

    def test_lowercase_is_read_but_said_out_loud(self):
        doc = lei_mod.describe(PUBLISHED[0].lower())
        self.assertEqual(doc["state"], "INCONCLUSIVE")
        self.assertEqual(doc["subject"], PUBLISHED[0])
        self.assertIn("case-insensitively", doc["detail"])

    def test_the_lou_accessor_reports_the_prefix_and_nothing_else(self):
        self.assertEqual(lei_mod.lou(PUBLISHED[0]), "5493")
        self.assertEqual(lei_mod.lou("7LTWFZYICNSX8D621K86"), "7LTW")
        self.assertIsNone(lei_mod.lou(PUBLISHED[0][:-2] + "13"))


class TestTheCeiling(unittest.TestCase):
    def test_a_consistent_identifier_stops_at_inconclusive(self):
        doc = lei_mod.describe(PUBLISHED[0])
        self.assertEqual(doc["state"], "INCONCLUSIVE")
        self.assertEqual(lei_mod.SPEC["max_state"], "INCONCLUSIVE")

    def test_no_path_returns_verified(self):
        """The ceiling is code, not prose: VERIFIED must be unreachable."""
        source = open(os.path.join(_REPO, "uibc_core", "lei.py"),
                      encoding="utf-8").read()
        self.assertNotIn('"VERIFIED"', source)
        self.assertNotIn("'VERIFIED'", source)


if __name__ == "__main__":
    unittest.main()
