"""GB 32100-2015: the unified social credit identifier, and its ceiling.

Three kinds of test are kept apart on purpose:

* the standard's own arithmetic — the annex A value table, the table 4 weights
  (`3^(i-1) mod 31`), the two special cases (`31 -> 0`, `30 -> Y`), and the
  worked example printed in annex B;
* the refusals — a character outside the code set, a registration authority that
  table 2 does not list, a category outside table 3, a division prefix that is
  not a province of GB/T 2260, a check character the arithmetic does not give;
* the ceiling — a fully consistent code comes back `INCONCLUSIVE`, never
  `VERIFIED`, because allocation is the registrar's act.

The two codes ending in `Y` and `0` are **constructed** by the arithmetic, not
collected from a registry: they exist to exercise the two special cases and are
labelled as constructed in the test that uses them. The one code that the
standard itself prints is the annnex B example.
"""

from __future__ import annotations

import os
import sys
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import credit_code_cn  # noqa: E402

#: Annex B instance: 91350100M000100Y4 -> check character 3.
ANNEX_B_EXAMPLE = "91350100" + "M000100Y4" + "3"

#: Annex A / table 4, transcribed here so the module is checked against the
#: standard rather than against itself.
ANNEX_A_VALUES = {
    "0": 0, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
    "9": 9, "A": 10, "B": 11, "C": 12, "D": 13, "E": 14, "F": 15, "G": 16,
    "H": 17, "J": 18, "K": 19, "L": 20, "M": 21, "N": 22, "P": 23, "Q": 24,
    "R": 25, "T": 26, "U": 27, "W": 28, "X": 29, "Y": 30,
}
TABLE_4_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10,
                   30, 28)


def independent_check(prefix17):
    """MOD 31-3 recomputed from the transcribed tables, not from the module."""
    total = sum(ANNEX_A_VALUES[c.upper()] * w
                for c, w in zip(prefix17, TABLE_4_WEIGHTS))
    value = 31 - total % 31
    if value == 31:
        return "0"
    return credit_code_cn.CHARSET[value]


class TestTheArithmetic(unittest.TestCase):
    def test_the_charset_is_the_31_characters_annex_a_lists(self):
        self.assertEqual(len(credit_code_cn.CHARSET), 31)
        self.assertEqual(set(credit_code_cn.CHARSET), set(ANNEX_A_VALUES))
        for letter in "IOZSV":
            self.assertNotIn(letter, credit_code_cn.CHARSET)

    def test_the_weights_are_powers_of_three_mod_31(self):
        derived = tuple(pow(3, i, 31) for i in range(0, 17))
        self.assertEqual(credit_code_cn.WEIGHTS, derived)
        # 3 is a primitive root mod 31, so the first 17 powers are all distinct
        # and none of them is zero: the table cannot accidentally repeat a
        # weight, which would make one position count twice.
        self.assertEqual(len(set(credit_code_cn.WEIGHTS)), 17)
        self.assertNotIn(0, credit_code_cn.WEIGHTS)
        self.assertEqual(credit_code_cn.WEIGHTS, TABLE_4_WEIGHTS)

    def test_the_annex_b_instance_checks_out(self):
        # The standard prints the per-position products: 9,3,27,135,0,26,0,0,
        # 420,0,0,0,8,0,0,900,112, whose sum is 1640; 1640 mod 31 = 28, so the
        # check character is 3.
        self.assertEqual(sum(ANNEX_A_VALUES[c] * w
                             for c, w in zip("91350100M000100Y4",
                                             TABLE_4_WEIGHTS)), 1640)
        self.assertEqual(independent_check("91350100M000100Y4"), "3")
        self.assertEqual(credit_code_cn.check_char("91350100M000100Y4"), "3")

    def test_mod_31_zero_is_written_as_0(self):
        # constructed by the arithmetic, not taken from a registry
        self.assertEqual(independent_check("91350100M00010022"), "0")
        self.assertEqual(credit_code_cn.check_char("91350100M00010022"), "0")

    def test_mod_31_one_is_written_as_Y(self):
        # constructed by the arithmetic, not taken from a registry
        self.assertEqual(independent_check("91350100M00010012"), "Y")
        self.assertEqual(credit_code_cn.check_char("91350100M00010012"), "Y")

    def test_check_char_refuses_a_wrong_length_or_an_outside_character(self):
        for bad in ("91350100M000100Y", "91350100M000100Y45", ""):
            with self.assertRaises(ValueError):
                credit_code_cn.check_char(bad)
        for bad in ("91350100M000100I4", "91350100M000100Z4"):
            with self.assertRaises(ValueError):
                credit_code_cn.check_char(bad)

    def test_a_character_value_of_an_excluded_letter_is_not_a_number(self):
        self.assertIsNone(credit_code_cn.char_value("I"))
        self.assertEqual(credit_code_cn.char_value("y"), 30)


class TestTheRefusals(unittest.TestCase):
    def assertInvalid(self, code, needle):
        doc = credit_code_cn.describe(code)
        self.assertEqual(doc["state"], "INVALID", doc["detail"])
        self.assertIn(needle, doc["detail"])

    def test_a_wrong_check_character_is_named_not_merely_rejected(self):
        self.assertInvalid("91350100M000100Y44", "gives '3'")

    def test_excluded_letters_are_refused_with_the_reason(self):
        self.assertInvalid("91350100M000100I43", "excludes I, O, Z, S, V")
        self.assertInvalid("91350100M000100Z43", "looks like 2")

    def test_a_registration_authority_outside_table_2(self):
        self.assertInvalid("X1350100M000100Y43", "table 2's 1, 5, 9, Y")

    def test_an_entity_category_outside_table_3(self):
        self.assertInvalid("90350100M000100Y43", "table 3's 1, 2, 3, 9")

    def test_a_division_prefix_that_is_not_a_province(self):
        self.assertInvalid("91999999M000100Y43", "province-level")

    def test_a_subject_identifier_of_all_zeros(self):
        self.assertInvalid("913501000000000003", "000000000")

    def test_a_length_that_is_not_eighteen(self):
        self.assertInvalid("91350100M000100Y4", "fixes it at 18")

    def test_non_ascii_or_punctuation_in_the_code(self):
        self.assertInvalid("91350100M0001O0Y43", "excludes I, O, Z, S, V")
        self.assertInvalid("9135010%M000100Y43", "neither a digit nor a letter")

    def test_an_empty_string_and_a_non_string(self):
        self.assertInvalid("", "no credit identifier supplied")
        doc = credit_code_cn.describe(None)
        self.assertEqual(doc["state"], "INVALID")
        self.assertIn("not a string", doc["detail"])


class TestTheCeiling(unittest.TestCase):
    def test_a_consistent_code_stops_at_inconclusive(self):
        doc = credit_code_cn.describe(ANNEX_B_EXAMPLE)
        self.assertEqual(doc["state"], "INCONCLUSIVE")
        self.assertEqual(credit_code_cn.SPEC["max_state"], "INCONCLUSIVE")
        self.assertIn("INCONCLUSIVE", credit_code_cn.SPEC["max_state"])

    def test_the_detail_says_what_was_not_checked(self):
        doc = credit_code_cn.describe(ANNEX_B_EXAMPLE)
        self.assertIn("not** checked against GB 11714", doc["detail"])
        self.assertIn("GB 11714", " ".join(credit_code_cn.SPEC["not_checked"]))

    def test_lowercase_is_read_but_said_out_loud(self):
        doc = credit_code_cn.describe(ANNEX_B_EXAMPLE.lower())
        self.assertEqual(doc["state"], "INCONCLUSIVE")
        self.assertEqual(doc["subject"], ANNEX_B_EXAMPLE)
        self.assertIn("case-insensitively", doc["detail"])

    def test_the_accessors_report_the_standard_s_words(self):
        self.assertEqual(credit_code_cn.division(ANNEX_B_EXAMPLE), "350100")
        self.assertIn("industry and commerce",
                      credit_code_cn.authority(ANNEX_B_EXAMPLE))
        bad = credit_code_cn.describe("91350100M000100Y44")
        self.assertIsNone(credit_code_cn.authority("91350100M000100Y44"))
        self.assertEqual(bad["state"], "INVALID")

    def test_no_path_returns_verified(self):
        """The ceiling is code, not prose: VERIFIED must be unreachable."""
        source = open(os.path.join(_REPO, "uibc_core", "credit_code_cn.py"),
                      encoding="utf-8").read()
        self.assertNotIn('"VERIFIED"', source)
        self.assertNotIn("'VERIFIED'", source)
        self.assertEqual(credit_code_cn.describe(ANNEX_B_EXAMPLE)["state"],
                         "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
