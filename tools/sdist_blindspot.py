"""Which test modules read a repository-only path with no way to say "not in this archive".

The defect this names, three times over: a test module builds a module-level constant
such as `WF = os.path.join(ROOT, ".github", "workflows", ...)`. In the checkout that
file exists and the test passes. Inside the sdist there is no `.github` at all, so the
module either raises at import (a collection error) or fails in the first test that
opens it - and `sdist-self-check` goes red for a reason that has nothing to do with the
code under test.

Each of those reds was found by a CI run, fixed by hand, and then the next module did
the same thing. This tool makes the class visible statically instead of one CI run at
a time: a module that names a repo-only path must also carry a guard that says what
happens when the path is absent - a module-level `pytest.skip(..., allow_module_level=True)`,
a `pytestmark = pytest.mark.skipif(...)`, or a per-test `pytest.skip(` that tests
`os.path.isfile` / `os.path.exists`.

What this does not do: decide whether the guard is the right one. A module that skips
everything is not caught here. That is what docs/SKIP-LEDGER.md and its `--check` are
for.
"""
import ast
import os
import sys

GUARD_SHAPES = (
    "allow_module_level",
    "pytestmark = pytest.mark.skipif",
    "pytest.skip(",
)

# A segment of ".." is a relative import path, not a repository directory.
_BORROWED = {"..", "."}


def _join_segments(node):
    if not (isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "join"):
        return []
    return [a.value for a in node.args
            if isinstance(a, ast.Constant) and isinstance(a.value, str)]


def repo_only_constants(source):
    """Module-level path constants built from ROOT and a dot-prefixed segment."""
    tree = ast.parse(source)
    found = []
    for stmt in tree.body:
        if not isinstance(stmt, ast.Assign):
            continue
        values = stmt.value.elts if isinstance(stmt.value, (ast.Tuple, ast.List)) else [stmt.value]
        for value in values:
            for seg in _join_segments(value):
                if seg.startswith(".") and seg not in _BORROWED:
                    found.append((stmt.lineno, seg))
    return found


def has_guard(source):
    return any(shape in source for shape in GUARD_SHAPES)


def problems(files):
    """files: [(name, source)]. Returns human-readable findings, empty when clean."""
    out = []
    for name, source in files:
        consts = repo_only_constants(source)
        if not consts:
            continue
        if has_guard(source):
            continue
        where = ", ".join("line %d (%r)" % (line, seg) for line, seg in consts)
        out.append("%s reads %s but never says what happens when the archive has no such "
                   "directory" % (name, where))
    return out


def scan(root):
    tests = os.path.join(root, "tests")
    files = []
    for name in sorted(os.listdir(tests)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(tests, name), encoding="utf-8") as fh:
            files.append((os.path.join("tests", name), fh.read()))
    return files


def main(argv):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = problems(scan(root))
    if found:
        print("SDIST-BLINDSPOT FAIL: %d module(s)" % len(found))
        for line in found:
            print("  " + line)
        return 1
    print("SDIST-BLINDSPOT OK: every module that names a repo-only path says what an "
          "archive without it should do")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
