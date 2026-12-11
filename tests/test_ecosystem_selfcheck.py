"""The circular-trust judge must fail on shared code and must never turn a hole into a pass.

Three controls, because the tool's own failure modes are exactly the ones
execution order seven is about:

  * similar-looking but distinct operators must PASS, one operator under two
    names must FAIL (otherwise the check is decorative);
  * two implementations by the same author must FAIL (this is the finding it
    currently reports on this repository, so it must not silently become green);
  * a run containing UNKNOWN must exit 2, never 0. A check that skips a question
    and reports success is the anti-pattern, not the fallback.
"""

from __future__ import annotations

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "ecosystem_selfcheck", ROOT / "tools" / "ecosystem_selfcheck.py")


def load():
    mod = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(mod)
    return mod


def git(cwd: Path, *args: str):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")


class Base(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = Path(tempfile.mkdtemp(prefix="uibc-eco-"))
        git(self.tmp, "init", "-q")
        self._root = self.mod.ROOT
        self.mod.ROOT = self.tmp

    def tearDown(self):
        self.mod.ROOT = self._root

    def commit_file(self, rel: str, text: str, email: str):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        git(self.tmp, "add", rel)
        git(self.tmp, "-c", "user.name=T", "-c", f"user.email={email}",
            "commit", "-q", "-m", f"add {rel}")


class TestNodeCounting(Base):
    def write_nodes(self, rows: str):
        p = self.tmp / "docs" / "EXTERNAL-NODES.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("| 日期 | 谁 |\n|---|---|\n" + rows, encoding="utf-8")

    def test_one_operator_under_two_names_fails(self):
        self.write_nodes("| 2026-11-19 | Wang Guigui（A） | x |\n"
                         "| 2026-11-20 | Wang Guigui（B） | y |\n")
        self.assertEqual(self.mod.q4_nodes()["state"], "FAIL")

    def test_two_operators_pass(self):
        self.write_nodes("| 2026-11-19 | Wang Guigui（A） | x |\n"
                         "| 2026-11-20 | Iman Schrock（B） | y |\n")
        self.assertEqual(self.mod.q4_nodes()["state"], "PASS")


class TestSharedCode(Base):
    def test_same_author_fails(self):
        self.commit_file("uibc_core/verify.py", "x = 1\n", "one@example.org")
        self.commit_file("tools/verify-js/verify.mjs", "// x\n", "one@example.org")
        self.assertEqual(self.mod.q5_shared_code()["state"], "FAIL")

    def test_distinct_authors_pass(self):
        self.commit_file("uibc_core/verify.py", "x = 1\n", "one@example.org")
        self.commit_file("tools/verify-js/verify.mjs", "// x\n", "two@example.org")
        self.assertEqual(self.mod.q5_shared_code()["state"], "PASS")


class TestDanglingEvidence(Base):
    def test_missing_target_fails(self):
        p = self.tmp / "docs" / "PAGE.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("see [receipt](receipt.json)\n", encoding="utf-8")
        self.assertEqual(self.mod.q6_dangling_evidence()["state"], "FAIL")

    def test_existing_target_passes(self):
        p = self.tmp / "docs" / "PAGE.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("see [receipt](receipt.json)\n", encoding="utf-8")
        (self.tmp / "docs" / "receipt.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.mod.q6_dangling_evidence()["state"], "PASS")


class TestVerdictIsNeverAnUncheckedPass(unittest.TestCase):
    def test_unknown_exits_two(self):
        mod = load()
        states = iter(["PASS", "PASS", "UNKNOWN", "PASS", "PASS", "PASS"])
        mod.__dict__["q1_cycle"] = lambda: {"state": next(states), "id": "Q1", "question": "",
                                            "detail": "", "command": ""}
        for name in ("q2_orb", "q3_aitb", "q4_nodes", "q5_shared_code", "q6_dangling_evidence"):
            mod.__dict__[name] = (lambda n: lambda: {"state": next(states), "id": n,
                                                     "question": "", "detail": "", "command": ""})(name)
        self.assertEqual(mod.main(["x"]), 2)

    def test_all_pass_exits_zero(self):
        mod = load()
        for name in ("q1_cycle", "q2_orb", "q3_aitb", "q4_nodes", "q5_shared_code",
                     "q6_dangling_evidence"):
            mod.__dict__[name] = (lambda n: lambda: {"state": "PASS", "id": n, "question": "",
                                                     "detail": "", "command": ""})(name)
        self.assertEqual(mod.main(["x"]), 0)


if __name__ == "__main__":
    unittest.main()