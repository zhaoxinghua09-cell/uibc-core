"""The order has a command now, so these tests pin the order and the refusal.

Three rounds went red for the same reason and were fixed three times by adding one
more remembered step. The class only ends if something can say "you stopped too
early" without a person remembering to ask. That is what these tests hold.
"""

from __future__ import annotations

import pathlib
import sys

import pytest


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import rebuild  # noqa: E402


def test_the_declared_order_is_the_order():
    # Alphabetical, or "the order I happened to run them in", is how this broke.
    assert [s[0] for s in rebuild.WRITERS] == [
        "index", "reference", "standing", "trust", "matrix", "ledger",
        # Round 61: `volatile` renders the table two other tools read. It reads no
        # generated document, so it sits anywhere before the final judge; declared here
        # so that "where it runs" is a decision, not an accident of insertion.
        "inventory", "rerun", "stamp", "board", "skips", "volatile", "facts",
    ]


def test_the_ledger_runs_after_every_other_writer():
    # It records a digest of what the others wrote; run early it records the past.
    names = [s[0] for s in rebuild.WRITERS]
    writers_before = names[: names.index("ledger")]
    assert writers_before, "the ledger is not first"
    assert set(writers_before) >= {"index", "standing", "trust", "matrix"}


def test_the_inventory_runs_after_the_receipt_it_describes():
    names = [s[0] for s in rebuild.WRITERS]
    assert names.index("inventory") < names.index("rerun") < names.index("stamp")
    # The board renders the receipt, so it cannot come before it.
    assert names.index("board") > names.index("stamp")


def test_every_writer_names_what_it_writes():
    # A step with no declared artifact is a step nobody can check afterwards.
    for name, argv, artifacts in rebuild.WRITERS:
        if name == "facts":
            continue
        assert artifacts, name
        assert isinstance(argv, list) and argv, name


def test_a_stale_file_is_named_by_its_line(tmp_path):
    path = tmp_path / "page.md"
    path.write_text("a\nb\nold\n", encoding="utf-8")
    drift = rebuild.compare_text(str(path), "a\nb\nnew\n")
    assert drift is not None
    assert "line 3" in drift
    assert "old" in drift and "new" in drift


def test_a_missing_file_is_not_silently_current(tmp_path):
    drift = rebuild.compare_text(str(tmp_path / "absent.md"), "anything\n")
    assert drift is not None and "missing" in drift


def test_a_crlf_checkout_is_not_called_drift(tmp_path):
    # A Windows checkout must not turn one changed line into a red gate.
    path = tmp_path / "page.md"
    path.write_bytes(b"a\r\nb\r\n")
    assert rebuild.compare_text(str(path), "a\nb\n") is None


def test_rebuild_stops_at_the_first_failing_step(monkeypatch, capsys):
    calls = []

    class _Proc:
        def __init__(self, rc):
            self.returncode = rc
            self.stdout = ""
            self.stderr = ""

    def fake_run(argv, cwd=None, capture=False):
        calls.append(argv[0] if argv else "")
        return _Proc(0 if len(calls) == 1 else 1)

    monkeypatch.setattr(rebuild, "_run", fake_run)
    assert rebuild.rebuild() == 1
    assert len(calls) == 2, "the second step failed, so the third must never run"
    assert "FAILED" in capsys.readouterr().out


def test_a_blocked_step_is_not_a_failure(monkeypatch):
    class _Proc:
        returncode = 3
        stdout = ""
        stderr = ""

    monkeypatch.setattr(rebuild, "_run", lambda *a, **k: _Proc())
    assert rebuild.rebuild() == 0


def _checkout():
    """Skip on an unpacked sdist: these tests describe a checkout, not the package.

    Measured 2026-12-07: sdist-self-check went red on three tests that read
    `.github/workflows/ci.yml` and on one that asks whether the generated documents
    in *this* tree are current. None of those questions have an answer inside a
    tarball, and a failure there says the tests are wrong, not the tree.
    """
    root = pathlib.Path(__file__).resolve().parents[1]
    if not (root / ".github" / "workflows" / "ci.yml").exists():
        pytest.skip("unpacked sdist, not a checkout: no .github/workflows/ci.yml")
    return root


def test_the_committed_tree_is_current():
    _checkout()
    # The real assertion: in this checkout, nothing on disk is stale. A step that
    # cannot judge here (a missing library, a single-interpreter host) is reported
    # as blocked and is not red - but nothing may be `stale`.
    doc = rebuild.check()
    assert doc["failed"] == [], doc["failed"]
    assert doc["pass"] is True


def test_ci_actually_runs_the_check():
    # A command nobody calls is the same as the paragraph of prose it replaced.
    ci = _checkout() / ".github" / "workflows" / "ci.yml"
    text = ci.read_text(encoding="utf-8")
    assert "generated-in-sync:" in text
    assert "python tools/rebuild.py --check" in text
    # And the step that proves the check can fail has to stay beside it.
    assert "And that check can fail" in text

def test_the_test_matrix_lets_every_leg_report():
    """Measured 2026-12-07: one failing interpreter cancelled the other three legs.

    A cancelled leg is not a passing leg and not a failing one, but in the run
    summary it reads like an infrastructure hiccup. `fail-fast: false` turns
    "cancelled" back into a verdict, and `trust-chain` already did this.
    """
    ci = _checkout() / ".github" / "workflows" / "ci.yml"
    text = ci.read_text(encoding="utf-8")
    assert "fail-fast: false" in text, "the test matrix still cancels its other legs"
    assert text.count("fail-fast: false") >= 2, "only one matrix job opts out of fail-fast"


def test_skip_leaves_the_named_writers_out_and_says_so(monkeypatch, capsys, tmp_path):
    """A silent skip is the failure mode: the caller must be able to read what it lost."""
    calls = []

    class _Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(argv, cwd=None, capture=False):
        calls.append(argv[0])
        return _Proc()

    monkeypatch.setattr(rebuild, "_run", fake_run)
    # 2026-12-09: this test used to let the (fake) reference writer write into ROOT, and
    # its empty stdout became a 0-byte docs/CHECKS-REFERENCE.md in the working tree -
    # twice in one afternoon, with the tree then looking edited and no tool admitting it.
    # A fake writer belongs in a fake tree.
    monkeypatch.setattr(rebuild, "ROOT", str(tmp_path))
    for _name, _argv, arts in rebuild.WRITERS:
        for rel in arts:
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("seed\n", encoding="utf-8")
    assert rebuild.rebuild(("rerun", "stamp")) == 0
    names = [w[0] for w in rebuild.WRITERS]
    out = capsys.readouterr().out
    assert "skipped: rerun" in out and "skipped: stamp" in out
    assert len(calls) == len(names) - 2
    assert "REBUILD OK (%d steps)" % (len(names) - 2) in out


def test_the_skip_names_are_real_writer_names():
    """`--skip rerun` must mean something; a typo would otherwise mean 'all eleven ran'."""
    import subprocess

    proc = subprocess.run([sys.executable, str(pathlib.Path(rebuild.__file__)),
                           "--all", "--skip", "no-such-writer"],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2
    assert "no-such-writer" in proc.stdout


def test_a_writer_that_prints_nothing_is_refused_not_recorded(tmp_path):
    """2026-12-09: a 6407-byte tracked sheet became 0 bytes, twice, exit code 0.

    The stdout redirect in `rebuild` cannot tell "this step judged nothing" from
    "this step judged the tree and printed an empty result" - they are the same
    word on stdout, and writing the second over the first is how a generated
    document disappears without any tool admitting it.
    """
    import rebuild as rb

    def fake_run(argv, cwd=None, capture=False):
        import subprocess
        return subprocess.CompletedProcess(argv, 0, "", "")

    real = rb._run
    rb._run = fake_run
    try:
        rc = rb.rebuild(refuse_empty_stdout=True)
    finally:
        rb._run = real
    assert rc == 1
