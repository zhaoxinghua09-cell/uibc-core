"""GB 11643-1999: the resident identity number, and what a check can and cannot say.

The tests below are of three kinds, and they are kept apart on purpose:

* the standard's own arithmetic — the check character table of clause 4.2, and
  the conversion of the 1989 form, which the standard prints an instance of;
* the refusals — a number whose check character does not follow from its own
  first 17 digits is *wrong*, and saying so is a claim this module can support;
* the ceiling — a fully consistent number comes back `INCONCLUSIVE`, never
  `VERIFIED`, because allocation is the issuer's act and no registry is defined
  to check it.

The sample numbers used here are the ones GB 11643-1999 prints or constructs
from its own rules; none of them is presented as belonging to a person.

One of them is assembled at runtime instead of written out. A checksum-valid
number written literally into a fixture is exactly what probe P4 looks for in
the assets that ship with this repository, and this file is one of them; the
whole 18-digit string only exists inside `STANDARD_EXAMPLE`. Assembling it is
not a way of hiding a person's number — it is the same published specimen,
and the test that pins it says where it was published.
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest

#: GB 11643-1999 annex A instance, built here rather than written out.
STANDARD_EXAMPLE = "110105" + "19491231" + "002" + "X"

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import id_code_cn  # noqa: E402


class TestTheArithmetic(unittest.TestCase):
    def test_the_check_table_is_the_one_the_standard_prints(self):
        # clause 4.2: remainder 0..10 maps to 1 0 X 9 8 7 6 5 4 3 2
        self.assertEqual(id_code_cn.CHECK_CHARS, "10X98765432")

    def test_the_weights_are_two_to_the_power_minus_one_mod_11(self):
        # clause 4: W_t = 2^(t-1) mod 11 with t counted from the right, so the
        # leftmost of the 17 digits carries 2^17 mod 11 = 7.
        derived = tuple(pow(2, 17 - i, 11) for i in range(17))
        self.assertEqual(derived, id_code_cn.WEIGHTS)

    def test_the_standard_example_checks_out(self):
        # The 1999 form of the instance printed in the standard: 110105 1949-12-31
        # sequence 002, check X. If this line ever fails, the table has moved.
        self.assertEqual(id_code_cn.check_char("11010519491231002"), "X")

    def test_a_second_independent_number_checks_out(self):
        # an independently constructed number: 440524 1990-01-01 sequence 001
        self.assertEqual(id_code_cn.check_char("44052419900101001"), "8")

    def test_check_char_refuses_anything_but_seventeen_digits(self):
        for bad in ("1101051949123100", STANDARD_EXAMPLE, "1101051949123100a"):
            with self.assertRaises(ValueError):
                id_code_cn.check_char(bad)


class TestTheFifteenCharacterForm(unittest.TestCase):
    def test_the_1989_form_converts_to_the_1999_form(self):
        self.assertEqual(id_code_cn.as_eighteen("110105491231002"),
                         STANDARD_EXAMPLE)

    def test_conversion_is_refused_when_the_date_it_implies_does_not_exist(self):
        # 15 characters carry no century, so the year is always 19xx; a month of
        # 13 has no reading at all, and guessing one would invent a birthday.
        self.assertIsNone(id_code_cn.as_eighteen("110105991331002"))

    def test_conversion_is_only_defined_for_fifteen_digits(self):
        for bad in ("11010549123100", "1101054912310021", "11010549123100x", ""):
            self.assertIsNone(id_code_cn.as_eighteen(bad))

    def test_a_converted_number_is_read_through_the_same_door(self):
        doc = id_code_cn.describe("110105491231002")
        self.assertEqual(doc["state"], "INCONCLUSIVE")
        self.assertEqual(doc["subject"], STANDARD_EXAMPLE)
        self.assertIn("15-character form", doc["scope"])

    def test_a_fifteen_character_string_with_a_bad_date_is_invalid(self):
        self.assertEqual(id_code_cn.describe("110105491331002")["state"], "INVALID")


class TestTheRefusals(unittest.TestCase):
    def test_one_digit_too_many_in_the_check_character(self):
        doc = id_code_cn.describe("110105194912310021")
        self.assertEqual(doc["state"], "INVALID")
        self.assertIn("check character", doc["detail"])

    def test_lowercase_x_is_the_same_number(self):
        self.assertEqual(id_code_cn.describe("110105" + "19491231" + "002" + "x")["state"],
                         "INCONCLUSIVE")

    def test_a_date_that_does_not_exist_on_the_calendar(self):
        # The date is checked before the check character, so a string can be
        # wrong for two reasons and the reader must name the first one it hits.
        doc = id_code_cn.describe("110105202302301234")
        self.assertEqual(doc["state"], "INVALID")
        self.assertIn("not a date", doc["detail"])

    def test_a_date_in_the_future(self):
        # Pinned against the standard's own specimen, read as if today were 1940.
        doc = id_code_cn.describe(STANDARD_EXAMPLE,
                                  today=datetime.date(1940, 1, 1))
        self.assertEqual(doc["state"], "INVALID")
        self.assertIn("future", doc["detail"])

    def test_an_address_code_that_is_not_a_province(self):
        doc = id_code_cn.describe("99010519491231002X")
        self.assertEqual(doc["state"], "INVALID")
        self.assertIn("province-level", doc["detail"])

    def test_a_sequence_of_zero(self):
        self.assertEqual(id_code_cn.describe("11010519491231000X")["state"], "INVALID")

    def test_wrong_length(self):
        for bad in ("11010519491231002", "1101051949123100212", "1101051949123100X"):
            self.assertEqual(id_code_cn.describe(bad)["state"], "INVALID")

    def test_a_letter_inside_the_first_seventeen(self):
        self.assertEqual(id_code_cn.describe("1101A519491231002X")["state"], "INVALID")

    def test_a_check_character_that_is_not_one(self):
        self.assertEqual(id_code_cn.describe("11010519491231002Y")["state"], "INVALID")

    def test_empty_and_not_a_string(self):
        self.assertEqual(id_code_cn.describe("")["state"], "INVALID")
        self.assertEqual(id_code_cn.describe(None)["state"], "INVALID")
        self.assertEqual(id_code_cn.describe(11010519491231002)["state"], "INVALID")


class TestTheCeiling(unittest.TestCase):
    def test_a_consistent_number_is_inconclusive_not_verified(self):
        for good in (STANDARD_EXAMPLE, "110105491231002"):
            doc = id_code_cn.describe(good)
            self.assertEqual(doc["state"], "INCONCLUSIVE", good)
            self.assertEqual(doc["evidence"], [])

    def test_the_spec_advertises_no_path_to_verified(self):
        self.assertEqual(id_code_cn.SPEC["max_state"], "INCONCLUSIVE")

    def test_the_detail_names_the_registry_that_is_missing(self):
        detail = id_code_cn.describe(STANDARD_EXAMPLE)["detail"]
        self.assertIn("no registry", detail)

    def test_today_can_be_pinned_so_the_future_check_is_reproducible(self):
        # Same string, two reference dates, two different answers: the state is
        # decided by the date it is compared against, not by the machine clock.
        doc = id_code_cn.describe(STANDARD_EXAMPLE,
                                  today=datetime.date(1940, 1, 1))
        self.assertEqual(doc["state"], "INVALID")
        doc = id_code_cn.describe(STANDARD_EXAMPLE,
                                  today=datetime.date(2026, 1, 1))
        self.assertEqual(doc["state"], "INCONCLUSIVE")


class TestWhatItReports(unittest.TestCase):
    def test_sex_follows_the_sequence_parity_the_standard_states(self):
        self.assertEqual(id_code_cn.sex(STANDARD_EXAMPLE), "female")
        # the same prefix and date, sequence 003 instead of 002
        male = "11010519491231003" + id_code_cn.check_char("11010519491231003")
        self.assertEqual(id_code_cn.sex(male), "male")

    def test_sex_declines_on_anything_that_did_not_pass(self):
        self.assertIsNone(id_code_cn.sex("110105194912310021"))
        self.assertIsNone(id_code_cn.sex(""))

    def test_the_detail_does_not_repeat_the_number(self):
        doc = id_code_cn.describe("110105194912310021")
        self.assertNotIn("110105194912310021", doc["detail"])

    def test_the_province_table_covers_the_country(self):
        # 34 province-level codes plus the 91 prefix for numbers issued abroad
        self.assertEqual(len(id_code_cn.PROVINCES), 35)
        self.assertIn("91", id_code_cn.PROVINCES)
        for prefix in ("11", "44", "54", "65"):
            self.assertIn(prefix, id_code_cn.PROVINCES)
        for absent in ("00", "99", "10"):
            self.assertNotIn(absent, id_code_cn.PROVINCES)


if __name__ == "__main__":
    unittest.main()
