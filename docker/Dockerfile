# syntax=docker/dockerfile:1
#
# The environment the four outsider steps are re-run in, fixed by digest.
#
# What this fixes: the interpreter and the OS packages under it (from the pinned
# base image) and every third-party module the run imports (four wheels, pinned by
# sha256 in docker/verify-env.pins). Nothing else is installed.
#
# What this does not fix: the machine, the kernel, the clock, and the CPU. Two
# runs of this image produce the same pytest report; they are not bit-identical
# container filesystems, because layer timestamps are the build clock. It is a
# pinned *environment*, not a reproducible one - the page next to the claim says
# so in those words.
#
# The base is a name the pin owns: tools/check_base_image_pin.py refuses a build
# whose ARG disagrees with docker/base-image.pin, so editing one without the other
# cannot pass CI.

ARG PYTHON_IMAGE=python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
FROM ${PYTHON_IMAGE}

# Determinism-shaped settings: no .pyc written (they would embed mtimes), a fixed
# hash seed (dict order in the JSON the tools emit), UTC, and a locale that sorts
# the same way as the CI runner's.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONHASHSEED=0 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    TZ=UTC

WORKDIR /repo

COPY docker/verify-env.pins /tmp/verify-env.pins
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/verify-env.pins \
    && python -c "import pytest, sys; print('pytest', pytest.__version__, 'on', sys.version.split()[0])"

# The second implementation's interpreter, pinned by tarball digest.
#
# One of the 41 tests shell-outs to `node` and skips itself when node is absent,
# so without this line the image reported "40 passed, 1 skipped" and passed the
# fourth step on a slightly narrower set than the host does. Node is installed from
# the pinned tarball by docker/install-pinned.py - standard library only, no apt, no
# unpinned Debian package - and the digest is re-checked before anything is
# extracted. Only after that can the container also run the cross-implementation
# digest check (`tools/tree_digest_second_impl.py --check`), which the workflow
# does as a fifth step.
ARG NODE_TARBALL=https://nodejs.org/dist/v26.13.1/node-v26.13.1-linux-x64.tar.xz
ARG NODE_SHA256=5c063e46bab0fbc1c17cc445d7ff129cbdcd0471be6ed83b6ab864f8143bc864

COPY docker/install-pinned.py docker/support.pin /tmp/
RUN NODE_TARBALL="${NODE_TARBALL}" NODE_SHA256="${NODE_SHA256}" \
    python /tmp/install-pinned.py --node /usr/local/lib/nodejs --support /tmp/support.pin \
    && node --version \
    && node -e "console.log('node reports', process.version, process.arch, process.platform)"

# The published membership, not a subset: --check compares the tree it finds here
# against docs/TRACKED-FILES.txt, so a .dockerignore that dropped a tracked file
# would fail the run rather than quietly shrink it.
#
# Order 24 recorded a defect here and left it visible rather than papered over: the
# image ran as root, and the outsider re-run writes receipts into the tree it copies,
# so the process that produced the evidence held more authority than the task needed.
# The fix is the ordinary one - a named user, files owned by it, and USER before the
# final CMD - and it is only believed because the built image is inspected, not
# because this comment says so. `python tools/access_gate.py` re-reads this file for
# a non-root USER on every run; if the line disappears the page reports D2 again.
RUN groupadd --gid 10001 uibc \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin uibc
# Measured, not assumed: with only USER set, the built image reported HOME=/ and the
# unprivileged user could not write there. The first CI run proved it - `id -u` said
# 10001 and the writability check failed silently until it was given a message. HOME
# is named here rather than inherited from whatever docker decides.
ENV HOME=/home/uibc
# WORKDIR created /repo as root, and `COPY --chown` only chowns what it copies, not
# the directory it copies into - so the run could read the tree and still fail to
# write a receipt into it. The second CI run said exactly that: "not writable: /repo".
RUN chown uibc:uibc /repo
COPY --chown=uibc:uibc . /repo
USER uibc

# Default entry: re-run the four steps here rather than only verify a receipt that
# was sealed elsewhere. `--check` is the other half, and the workflow runs both:
# the same image must be able to reproduce the steps and to agree with the receipt
# that ships in it.
CMD ["python", "tools/outsider_rerun.py", "--run"]
