"""The run receipt must name the verifier that judged, not the one in the box.

Measured 2026-12-04 on Windows 10 / Python 3.12.10: the 0.5.9 archive was unpacked
and `--verify` was pointed at a wheel installed in a clean venv. Every case behaved
as the manifest requires (strict 58/58), but the receipt recorded
`verifier_kind: bundled`, `verifier_source: bundled with the archive` and
`verifier_version: not the reference verifier (version not probed)` — while its own
`command` field held the path of the installed `uibc.exe`. A reader comparing two
receipts would take that one as "no install needed" evidence.

The archive does carry a verifier; that is a fact about the box. Which verifier ran
is a fact about the run, and the receipt has to state the second one.
"""
import importlib.util
import io
import os
import stat
import subprocess  # noqa: F401  (kept for parity with the sibling test's imports)
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(REPO, "tools", "conformance_bundle_run.py")

DEFAULT_BUNDLED = '"py" "uibc_core.pyz" verify {pkg}'
DEFAULT_INSTALLED = 'py -m uibc_core.cli verify {pkg}'
POINTED_ELSEWHERE = '"C:/venv/Scripts/uibc.exe" verify {pkg}'


def _module():
    spec = importlib.util.spec_from_file_location("bundle_run_under_test", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestProvenanceIsWhatRan(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = _module()

    def test_the_archive_carrying_a_verifier_is_not_using_it(self):
        m = self.mod
        self.assertFalse(m.names_the_archive(POINTED_ELSEWHERE, DEFAULT_BUNDLED, True))
        self.assertEqual(
            m.verifier_source(POINTED_ELSEWHERE, DEFAULT_BUNDLED, True),
            "the command this run was pointed at")

    def test_the_archives_own_verifier_is_still_reported_as_bundled(self):
        m = self.mod
        self.assertTrue(m.names_the_archive(DEFAULT_BUNDLED, DEFAULT_BUNDLED, True))
        self.assertEqual(m.verifier_source(DEFAULT_BUNDLED, DEFAULT_BUNDLED, True),
                         "bundled with the archive")
        # A path to the pyz spelled differently is still the same verifier.
        self.assertTrue(m.names_the_archive(
            'py "C:/x/uibc_core.pyz" verify {pkg}', DEFAULT_BUNDLED, True))

    def test_no_archive_verifier_keeps_the_older_wording(self):
        m = self.mod
        self.assertEqual(m.verifier_source(DEFAULT_INSTALLED, DEFAULT_INSTALLED, False),
                         "installed in the Python that ran this")

    def test_a_console_script_is_asked_its_version_directly(self):
        """`uibc.exe` used to read as 'not the reference verifier' - a name, not a run."""
        m = self.mod
        tmp = tempfile.mkdtemp()
        script = os.path.join(tmp, "uibc-core.py")
        with io.open(script, "w", encoding="utf-8", newline="\n") as f:
            f.write("import sys\n"
                    "if '--version' in sys.argv:\n"
                    "    print('UIBC Core CLI v9.9.9 [PROPOSAL]')\n"
                    "    sys.exit(0)\n"
                    "sys.exit(1)\n")
        if os.name == "posix":
            os.chmod(script, os.stat(script).st_mode | stat.S_IEXEC)
        command = '"%s" "%s" verify {pkg}' % (sys.executable, script)
        self.assertEqual(m.verifier_version(command), "UIBC Core CLI v9.9.9 [PROPOSAL]")

    def test_a_stranger_is_still_not_labelled_with_our_version(self):
        m = self.mod
        self.assertEqual(m.verifier_version('"other-verify" check {pkg}'),
                         "not the reference verifier (version not probed)")


if __name__ == "__main__":
    unittest.main()
