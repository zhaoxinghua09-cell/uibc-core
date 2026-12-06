import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import tamper_matrix as tm  # noqa: E402


def _runs(*, exit_code=1, marker=True):
    return [{"mutation": m, "exit": exit_code, "marker_required": True,
             "marker_seen": marker, "output_tail": []} for m in tm.MUTATIONS]


class Mutations(unittest.TestCase):
    def test_six_mutations_each_change_the_bytes(self):
        body = bytes(range(64))
        self.assertEqual(len(tm.MUTATIONS), 6)
        for kind in tm.MUTATIONS:
            with self.subTest(kind=kind):
                self.assertNotEqual(tm.mutate(kind, body), body)

    def test_mutation_hits_the_named_place(self):
        body = bytes(range(64))
        self.assertNotEqual(tm.mutate("flip_first_byte", body)[0], body[0])
        self.assertNotEqual(tm.mutate("flip_middle_byte", body)[32], body[32])
        self.assertNotEqual(tm.mutate("flip_last_byte", body)[-1], body[-1])
        self.assertEqual(len(tm.mutate("truncate_one_byte", body)), len(body) - 1)
        self.assertEqual(len(tm.mutate("append_one_byte", body)), len(body) + 1)
        self.assertEqual(tm.mutate("swap_first_two_bytes", body)[:2], body[1::-1])

    def test_unknown_mutation_is_an_error_not_a_silent_noop(self):
        with self.assertRaises(ValueError):
            tm.mutate("flip_everything", b"abc")


class Judgement(unittest.TestCase):
    def test_broken_control_is_cannot_judge_and_runs_nothing(self):
        v = tm.judge({"exit": 1, "marker_required": True, "marker_seen": False}, [])
        self.assertEqual(v["verdict"], "CANNOT_JUDGE")
        self.assertEqual(v["exit"], 3)
        self.assertEqual(v["mutants"], [])

    def test_survivors_are_named_and_fail_the_run(self):
        runs = _runs()
        runs[2]["exit"] = 0
        v = tm.judge({"exit": 0}, runs)
        self.assertEqual(v["verdict"], "MUTANTS_SURVIVED")
        self.assertEqual(v["exit"], 1)
        self.assertEqual(v["survived"], 1)
        self.assertEqual(v["killed"], 5)

    def test_nonzero_without_the_marker_is_its_own_bucket(self):
        runs = _runs(marker=False)
        v = tm.judge({"exit": 0}, runs)
        self.assertEqual(v["verdict"], "ALL_REJECTED_SOME_UNCLEAR")
        self.assertEqual(v["unclear"], 6)
        self.assertEqual(v["killed"], 0)

    def test_all_killed_when_every_mutant_exits_nonzero_with_the_marker(self):
        v = tm.judge({"exit": 0}, _runs())
        self.assertEqual(v["verdict"], "ALL_MUTANTS_KILLED")
        self.assertEqual(v["exit"], 0)
        self.assertEqual(v["killed"], 6)


class EndToEnd(unittest.TestCase):
    def test_package_mode_breaks_only_the_copy(self):
        """The original package must come back byte-identical after the matrix."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            artifact = tmp / "thing.bin"
            artifact.write_bytes(b"A" * 128)
            pkg = tmp / "pkg"
            (pkg / "files").mkdir(parents=True)
            (pkg / "files" / "thing.bin").write_bytes(b"A" * 128)
            before = (pkg / "files" / "thing.bin").read_bytes()
            verifier = tmp / "verifier.py"
            verifier.write_text(
                "import pathlib, sys\n"
                "p = pathlib.Path(sys.argv[1]) / 'files' / 'thing.bin'\n"
                "ok = p.read_bytes() == b'A' * 128\n"
                "print('PASS' if ok else 'FAIL')\n"
                "sys.exit(0 if ok else 1)\n")
            v = tm.measure(artifact, "%s %s {pkg}" % (sys.executable, verifier),
                           pkg, "thing.bin", "FAIL", 60)
            self.assertEqual(v["verdict"], "ALL_MUTANTS_KILLED")
            self.assertEqual((pkg / "files" / "thing.bin").read_bytes(), before)

    def test_control_that_passes_but_verifier_accepts_everything_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            artifact = tmp / "thing.bin"
            artifact.write_bytes(b"B" * 64)
            verifier = tmp / "yes.py"
            verifier.write_text("import sys\nprint('PASS')\nsys.exit(0)\n")
            v = tm.measure(artifact, "%s %s {artifact}" % (sys.executable, verifier),
                           None, None, None, 60)
            self.assertEqual(v["verdict"], "MUTANTS_SURVIVED")
            # b"B" * 64: swapping the first two bytes changes nothing, so that
            # mutation is reported as skipped rather than counted as a survivor.
            self.assertEqual(v["skipped"], ["swap_first_two_bytes"])
            self.assertEqual(v["survived"], 5)
            self.assertEqual(v["exit"], 1)


if __name__ == "__main__":
    unittest.main()


class Comparison(unittest.TestCase):
    def _reading(self, subject, verdict, *, survived=0, killed=6, clean=0):
        return {"subject": subject, "artefact": "a.whl", "bytes": 10, "mode": "file",
                "verdict": verdict, "clean": {"exit": clean}, "killed": killed,
                "survived": survived, "unclear": 0, "started_utc": "2026-12-06T00:00:00Z",
                "mutants": [{"mutation": m, "exit": 1, "marker_required": True,
                             "marker_seen": True, "output_tail": []} for m in tm.MUTATIONS]}

    def test_cannot_judge_rows_are_shown_but_not_scored(self):
        c = tm.compare([self._reading("ours", "ALL_MUTANTS_KILLED"),
                        self._reading("theirs", "CANNOT_JUDGE", killed=0, clean=1)])
        self.assertEqual(c["scored"], 1)
        self.assertEqual(c["not_scored"], ["theirs"])
        self.assertIn("not scored", tm.render_compare(c))

    def test_a_survivor_anywhere_makes_the_comparison_fail(self):
        c = tm.compare([self._reading("ours", "ALL_MUTANTS_KILLED"),
                        self._reading("theirs", "MUTANTS_SURVIVED", survived=2, killed=4)])
        self.assertEqual(c["with_survivors"], ["theirs"])
        self.assertIn("theirs", tm.render_compare(c))
