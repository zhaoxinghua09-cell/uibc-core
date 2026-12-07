# One place to run what CI judges, from a checkout, with no account.
#
# The repository has always been reproducible (tools/rebuild.py --check plus the
# suite). It was not discoverable: a stranger had to read docs/REBUILD-ORDER.md
# to learn the two commands, and docs/REBUILD-ORDER.md is a page about ordering,
# not an entry point. Three of the six projects we compare against ship a Makefile
# or a tox.ini whose `test` target is the same set of checks their CI runs; this
# is that target.
#
# Deliberately not here: the cross-OS matrix (cannot be judged on one machine),
# the OTS anchor (needs the network), and anything that writes to a receipt.
# `make reseal` is the only target that writes, and it says so.

PYTHON ?= python3
PYTEST ?= $(PYTHON) -m pytest

.PHONY: help check controls reseal

help:
	@echo "make check     - everything CI judges that a single machine can judge"
	@echo "make controls  - the eight places we break something and demand red (docs/CONTROLS.md)"
	@echo "make reseal    - rewrite the generated documents and re-stamp the receipt"

# The same two things the generated-in-sync and test jobs judge, in the order that
# avoids a stale receipt being reported as a document failure.
check:
	$(PYTHON) tools/rebuild.py --check
	$(PYTEST) tests -q

controls:
	@echo "Read docs/CONTROLS.md. Then, for the two inline controls:"
	@echo "  cp pyproject.toml /tmp/pyproject.bak"
	@echo "  $(PYTHON) -c 'import re,pathlib;p=pathlib.Path(\"pyproject.toml\");s=p.read_text();p.write_text(re.sub(r\"(?m)^version = \\\"[^\\\"]+\\\"\",\"version = \\\"0.0.0\\\"\",s,count=1))'"
	@echo "  $(PYTEST) tests/test_readme_version_claim.py -q   # must fail"
	@echo "  cp /tmp/pyproject.bak pyproject.toml"
	@echo "  $(PYTEST) tests/test_readme_version_claim.py -q   # must pass"

# Writes. Three steps, in this order, because the receipt hashes HEAD blobs:
# write, commit the documents, stamp, commit the receipt.
reseal:
	$(PYTHON) tools/rebuild.py --all
	@echo "Now: git add -A && git commit  (the documents)"
	@echo "     $(PYTHON) tools/rebuild.py --all"
	@echo "     git add -A && git commit  (the receipt and the board)"
	@echo "     $(PYTHON) tools/rebuild.py --check"
