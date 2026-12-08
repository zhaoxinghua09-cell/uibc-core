"""The Makefile has to parse, and each corpus target has to be wired to the tool.

Round 44 wrote a recipe with spaces where a tab belongs and committed it, because the
tools that made the edit never asked make to read the file - the first thing that noticed
was `make check` at line 34. A parse costs milliseconds, so it belongs in the suite: one
`make -n` on the help target reads the whole file, and a target that is listed in .PHONY
but wired to nothing shows up as an empty recipe rather than as a silent no-op.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _make(*args):
    return subprocess.run(["make", "-n", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8")


def test_the_makefile_parses():
    out = _make("help")
    assert out.returncode == 0, out.stderr[-400:]
    assert "missing separator" not in out.stderr


def test_the_corpus_target_traces_to_the_mount_tool():
    out = _make("corpus-run")
    assert out.returncode == 0, out.stderr[-400:]
    assert "tools/mount_corpora.py" in out.stdout, out.stdout
    assert "--clone" in out.stdout, out.stdout


def test_every_phony_name_is_a_real_target():
    with open(os.path.join(ROOT, "Makefile"), encoding="utf-8") as fh:
        text = fh.read().replace("\\\n", " ")
    line = [l for l in text.splitlines() if l.startswith(".PHONY:")][0]
    names = line.split(":", 1)[1].split()
    defined = {l.split(":", 1)[0] for l in text.splitlines() if l and not l[0].isspace()
               and ":" in l and not l.startswith("#")}
    missing = sorted(set(names) - defined)
    assert not missing, missing
