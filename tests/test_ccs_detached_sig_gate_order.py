"""Tests for tools/ccs_detached_sig_gate_order.py.

The point of this tool is not to re-earn the 4/4 of round 105; it is to show
*which* gate earns it, and to measure the one false negative our strictest gate
would produce on a foreign receipt. Both of those are pinned here, because both
are easy to lose in a refactor.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_detached_sig_gate_order as gate  # noqa: E402

VENDOR = ROOT / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"


class TestGateOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = gate.run(VENDOR)
        cls.by_name = {t["case"]: t for t in cls.result["traces"]}

    def test_labels_still_agree(self) -> None:
        self.assertEqual(self.result["labels_agree"], 4)
        for trace in self.result["traces"]:
            self.assertEqual(trace["verdict"], trace["their_label"], trace["case"])

    def test_strict_canonical_gate_refuses_every_foreign_receipt(self) -> None:
        self.assertEqual(len(self.result["gate_fires"]["G1"]), 4)
        self.assertEqual(sorted(self.result["gate_fires"]["G1"]), sorted(gate.CASES))

    def test_strict_gate_is_not_deciding(self) -> None:
        # If G1 were allowed to decide, their valid receipt would read FAIL.
        for trace in self.result["traces"]:
            g1 = next(g for g in trace["gates"] if g["gate"] == "G1")
            self.assertFalse(g1["deciding"], trace["case"])
        self.assertEqual(self.result["gate_fires_deciding"]["G1"], [])

    def test_the_cost_of_the_strict_rule_is_exactly_one_false_negative(self) -> None:
        self.assertEqual(self.result["false_negatives_if_envelope_canonical_required"], ["detached-allow.json"])
        self.assertTrue(self.result["findings"]["G1_alone_would_flip_the_valid_receipt_to_FAIL"])

    def test_payload_tamper_is_caught_before_the_signature(self) -> None:
        trace = self.by_name["detached-payload-tamper.json"]
        self.assertEqual(trace["first_failing_gate"], "G3")
        g3 = next(g for g in trace["gates"] if g["gate"] == "G3")
        self.assertIn("not parseable", g3["detail"])
        # ... and the signature would have caught it too: two independent gates.
        g6 = next(g for g in trace["gates"] if g["gate"] == "G6")
        self.assertFalse(g6["ok"])

    def test_sig_tamper_reaches_the_signature(self) -> None:
        trace = self.by_name["detached-sig-tamper.json"]
        self.assertEqual(trace["first_failing_gate"], "G6")
        for g in ("G2", "G3", "G4", "G5"):
            self.assertTrue(next(x for x in trace["gates"] if x["gate"] == g)["ok"], g)

    def test_missing_sidecar_is_error_with_no_judging_gate(self) -> None:
        trace = self.by_name["detached-missing-sig.json"]
        self.assertEqual(trace["verdict"], "ERROR")
        g6 = next(g for g in trace["gates"] if g["gate"] == "G6")
        self.assertIn("MISSING", g6["detail"])

    def test_allow_passes_only_after_the_payload_gates(self) -> None:
        trace = self.by_name["detached-allow.json"]
        self.assertEqual(trace["first_failing_gate"], None)
        self.assertEqual(trace["first_failing_gate_any"], "G1")
        self.assertTrue(self.result["findings"]["envelope_canonical_is_not_a_precondition_for_the_signature"])

    def test_payload_string_is_canonical_on_every_parsable_case(self) -> None:
        parsable = [t for t in self.result["traces"] if t["case"] != "detached-payload-tamper.json"]
        for trace in parsable:
            self.assertTrue(next(g for g in trace["gates"] if g["gate"] == "G3")["ok"], trace["case"])


class TestCli(unittest.TestCase):
    def test_cli_exits_zero_and_writes_lf_only(self) -> None:
        out = ROOT / "docs" / "ccs-detached-sig-gate-order.json"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "ccs_detached_sig_gate_order.py")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["labels_agree"], 4)
        self.assertEqual(data["false_negatives_if_envelope_canonical_required"], ["detached-allow.json"])
        self.assertNotIn(b"\r\n", out.read_bytes())


if __name__ == "__main__":
    unittest.main()
