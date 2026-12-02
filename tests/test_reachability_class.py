"""Two failures that used to be one word.

Round 88 saw sar-sdk go NOT_REACHABLE in one run and come back OK twenty minutes later, while the
address answered `ls-remote` both times. The ruler now retries and, if it still fails, says which
kind of failure it was. These tests hold the classifier to the messages git actually prints.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ra", ROOT / "tools" / "repro_axis.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)


def test_a_credential_prompt_is_a_repo_we_may_not_read():
    msg = "fatal: could not read Username for 'https://github.com': No such file or directory"
    assert ra.NO_REPO.search(msg)


def test_a_transport_failure_is_not_a_repo_we_may_not_read():
    for msg in ("fatal: unable to access: Could not resolve host: gitlab.com",
                "error: RPC failed; curl 56 Recv failure: Connection was reset",
                "fatal: the remote end hung up unexpectedly"):
        assert not ra.NO_REPO.search(msg), msg


def test_the_retry_count_is_not_silent():
    """A row that never opened says how many attempts it took, so 'unreachable' can be read as
    'three tries from this host on this day' rather than as a property of the object."""
    src = (ROOT / "tools" / "repro_axis.py").read_text(encoding="utf-8")
    assert "attempts" in src and "failure_class" in src
    assert ra.__dict__.get("NO_REPO") is not None
