"""The sample in `examples/` is the one this repository can rebuild.

`examples/build_example.py` used to stamp `created_at` from the wall clock and
the ids from uuid4, so running it rewrote the committed sample and published a
tree that no longer matched the repository. The example then read as "this
project's own sample does not reproduce" - a strange thing for a project about
reproducible evidence to ship.

Each build runs in its own process, because that is what a second reader does:
two runs, not two calls inside one interpreter (the id counter lives in the
interpreter, so a second in-process build is legitimately different).

Three things are checked:

1. two separate runs produce byte-identical trees;
2. the committed `examples/sample-package` is byte-identical to a fresh run;
3. the build verifies PASS for a stranger who has no key.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMITTED = ROOT / "examples" / "sample-package"
BUILDER = ROOT / "examples" / "build_example.py"


def build_into(parent):
    """Run the builder in its own process, into `parent`."""
    env = dict(os.environ)
    env.pop("SOURCE_DATE_EPOCH", None)
    env.pop("UIBC_REPRO_SEED", None)
    out = subprocess.run([sys.executable, str(BUILDER), "--out", str(parent)],
                         cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise AssertionError("the builder failed:\n" + out.stdout + out.stderr)
    return out.stdout


def tree_bytes(root):
    """path -> bytes for every file under `root`, in path order."""
    out = {}
    for path in sorted(Path(root).rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


class TheSampleRebuilds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.parent = Path(cls.tmp.name)
        cls.first_run = build_into(cls.parent / "one")
        cls.second_run = build_into(cls.parent / "two")
        cls.first = cls.parent / "one" / "sample-package"
        cls.second = cls.parent / "two" / "sample-package"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_two_runs_are_byte_identical(self):
        self.assertEqual(tree_bytes(self.first), tree_bytes(self.second))

    def test_the_committed_sample_is_what_a_rebuild_produces(self):
        fresh = tree_bytes(self.first)
        committed = tree_bytes(COMMITTED)
        self.assertEqual(sorted(fresh), sorted(committed),
                         "the committed sample has a different file set")
        moved = [name for name in fresh if fresh[name] != committed[name]]
        self.assertEqual(moved, [], "the committed sample is stale; rebuild it "
                                    "with `python examples/build_example.py`")

    def test_a_stranger_verifies_it_without_a_key(self):
        self.assertIn("PASS (assurance: public-key)", self.first_run)


if __name__ == "__main__":
    unittest.main()