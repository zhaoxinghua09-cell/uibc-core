# Installing the 0.5.9 build the way a reader would

Rehearsal done on 2026-12-04, before any publish, so that the last step of
`docs/PUBLISH-PLAN.md` is a measured thing instead of an intention.

A release asset is reached by URL, not by path. So the wheel and the sdist were
served over HTTP from a scratch directory and installed from that URL into
fresh virtual environments.

## Wheel

    cd /tmp/dist59 && python3 -m http.server 8731 --bind 127.0.0.1
    python3 -m venv /tmp/url59
    /tmp/url59/bin/pip install "http://127.0.0.1:8731/uibc_core-0.5.9-py3-none-any.whl"
    /tmp/url59/bin/python -c "import importlib.metadata as m; print(m.version('uibc-core'))"

    version 0.5.9

    /tmp/url59/bin/uibc demo

    [8/8] verify the same package PINNED to the owner's public key
         -> result: FAIL (expected FAIL: key substitution caught by pinning)
    rc=0

## Sdist

    python3 -m venv /tmp/urlsdist
    /tmp/urlsdist/bin/pip install "http://127.0.0.1:8731/uibc_core-0.5.9.tar.gz"
    /tmp/urlsdist/bin/python -c "import importlib.metadata as m; print(m.version('uibc-core'))"

    version 0.5.9

The sdist is 6.2 MB because it carries the conformance corpus (4,265 files, of
which 1,207 sit under `conformance/`); it still builds and installs from a URL.

## What this does and does not establish

It establishes that both artefacts travel and install from a URL, on Linux, in
a clean environment, and that the installed CLI runs its eight-step demo.

It does not establish a release: nothing was uploaded, PyPI still serves 0.5.8,
and the GitHub release page for v0.5.8 still carries no wheel and no sdist. It
does not establish macOS or Windows, and it does not establish that anyone else
can do the same - that needs a stranger with no relationship to this work.

`http://127.0.0.1` is a stand-in for a release asset URL. The bytes and the
transport are real; the host is not.
