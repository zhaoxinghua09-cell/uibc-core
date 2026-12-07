"""A report is only quotable if it names the bytes it measured.

`lgd_eval.py` printed an agreement rate and a list of packages, and nothing that
said which version of uibc-core produced them. A reader who wants to know whether
"8/8" was measured against 0.5.8 or against a tree three releases old had no way
to find out. `meta.provenance` is that pointer: version, commit, whether the
measured source *was* the commit, and one digest per fixture manifest.

The dirty flag is the one that carries weight. A version string alone is
identical for a measured tree and for an edited one, so a report that only names
the version hides exactly the case where the number and the code disagree.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
_TOOLS = os.path.join(_REPO, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import lgd_eval


def _has_git():
    try:
        return subprocess.run(["git", "--version"], capture_output=True,
                              timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class TestProvenanceIsWritten(unittest.TestCase):
    """Run the tool for real, in a copy, and read what it wrote."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="lgdeval-")
        cls.repo = os.path.join(cls.tmp, "repo")
        shutil.copytree(_REPO, cls.repo, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", ".pytest_cache", "*.egg-info", "dist", "build"))
        cp = subprocess.run([sys.executable, os.path.join("tools", "lgd_eval.py")],
                            cwd=cls.repo, capture_output=True, text=True, encoding="utf-8",
                            timeout=900)
        cls.cp = cp
        with open(os.path.join(cls.repo, "tools", "out", "lgd_eval_result.json"),
                  encoding="utf-8") as f:
            cls.doc = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_it_still_runs(self):
        self.assertEqual(self.cp.returncode, 0, self.cp.stderr[-800:])

    def test_the_version_is_the_tree_version_not_a_constant(self):
        prov = self.doc["meta"]["provenance"]
        self.assertEqual(prov["uibc_core_version"], lgd_eval.tree_version())
        with open(os.path.join(self.repo, "pyproject.toml"), encoding="utf-8") as f:
            self.assertIn('version = "%s"' % prov["uibc_core_version"], f.read())

    def test_every_fixture_manifest_has_a_digest(self):
        prov = self.doc["meta"]["provenance"]
        on_disk = sorted(lgd_eval.manifest_digests(os.path.join(self.repo, "fixtures")))
        self.assertEqual(sorted(prov["input_manifests_sha256"]), on_disk)
        self.assertEqual(len(prov["input_manifests_sha256"]), len(set(on_disk)))
        for name, h in prov["input_manifests_sha256"].items():
            self.assertEqual(len(h), 64, name)
            self.assertTrue(all(c in "0123456789abcdef" for c in h), name)

    def test_a_copy_without_git_says_why_instead_of_leaving_null(self):
        # The copy has no .git, so git must fail here -- and a failed read has to
        # leave a reason, because a null commit otherwise reads like a value.
        prov = self.doc["meta"]["provenance"]
        if _has_git():
            self.assertIsNone(prov["git_commit"])
            self.assertIsNone(prov["git_dirty"])
            self.assertIn("git_commit_reason", prov)
            self.assertTrue(prov["git_commit_reason"])
        else:
            self.assertIn("git_commit_reason", prov)

    def test_the_terminal_line_points_at_the_same_bytes(self):
        out = self.cp.stdout
        self.assertIn("measured: uibc-core " + self.doc["meta"]["provenance"]["uibc_core_version"], out)


class TestDirtyFlagInThisTree(unittest.TestCase):
    def test_this_checkout_reports_a_commit_or_a_reason(self):
        prov = lgd_eval.provenance(os.path.join(_REPO, "fixtures"))
        if prov["git_commit"] is None:
            self.assertTrue(prov["git_commit_reason"])
        else:
            self.assertEqual(len(prov["git_commit"]), 40)
            self.assertIsInstance(prov["git_dirty"], bool)

    def test_the_version_helper_matches_pyproject(self):
        import re
        with open(os.path.join(_REPO, "pyproject.toml"), encoding="utf-8") as f:
            m = re.search(r'^version\s*=\s*"([^"]+)"', f.read(), re.M)
        self.assertEqual(lgd_eval.tree_version(), m.group(1))


@unittest.skipUnless(_has_git(), "git is not on PATH here, and the provenance check reads history through git")
class TestTheReportIsNotItsOwnDirtyFlag(unittest.TestCase):
    """A run writes its own report. If that write counts as a modification, then
    `git_dirty` is true on every clean tree and the flag carries no information.
    Worse, it would make a genuinely edited tree look the same as a clean one."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lgddirty-")
        for d in ("tools/out", "fixtures"):
            os.makedirs(os.path.join(self.tmp, d), exist_ok=True)
        with open(os.path.join(self.tmp, "pyproject.toml"), "w", encoding="utf-8") as f:
            f.write('version = "0.0.1"\n')
        with open(os.path.join(self.tmp, "tools", "out", "lgd_eval_result.json"),
                  "w", encoding="utf-8") as f:
            f.write("{}\n")
        with open(os.path.join(self.tmp, "tools", "out", "other.json"), "w",
                  encoding="utf-8") as f:
            f.write("{}\n")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", self.tmp] + cmd, check=True,
                           capture_output=True, env=env, timeout=60)
        self._orig_root = lgd_eval.ROOT
        lgd_eval.ROOT = self.tmp
        self.env = env

    def tearDown(self):
        lgd_eval.ROOT = self._orig_root
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_report(self):
        with open(os.path.join(self.tmp, "tools", "out", "lgd_eval_result.json"),
                  "w", encoding="utf-8") as f:
            f.write('{"meta": {"provenance": {}}}\n')

    def test_writing_the_report_leaves_the_tree_clean(self):
        self._write_report()
        sha, dirty, why = lgd_eval.git_state()
        self.assertIsNotNone(sha)
        self.assertFalse(dirty, "the report's own write was counted as an edit")

    def test_an_edit_elsewhere_is_still_caught(self):
        self._write_report()
        with open(os.path.join(self.tmp, "tools", "out", "other.json"), "w",
                  encoding="utf-8") as f:
            f.write('{"changed": true}\n')
        sha, dirty, why = lgd_eval.git_state()
        self.assertTrue(dirty, "an edited file must still show up")

    def test_an_edit_to_the_source_is_still_caught(self):
        self._write_report()
        with open(os.path.join(self.tmp, "tools", "lgd_eval.py"), "w", encoding="utf-8") as f:
            f.write("# local edit\n")
        sha, dirty, why = lgd_eval.git_state()
        self.assertTrue(dirty, "an edited source file must still show up")