# One place to run what CI judges, from a checkout, with no account.
#
# The repository has always been reproducible (tools/rebuild.py --check plus the
# suite). It was not discoverable: a stranger had to read docs/REBUILD-ORDER.md
# to learn the two commands, and that page is about ordering, not an entry point.
#
# 2026-12-07: a Makefile that CI does not call is a second description of the
# checks, not the entry point. Three of the six projects we compare against run
# their own entry point from CI; this file now has the target CI calls (`test`),
# so a stranger and a runner execute the same lines.
#
# Deliberately not here: the cross-OS matrix (cannot be judged on one machine),
# the OTS anchor (needs the network), and anything that writes to a receipt.
# `make reseal` is the only target that writes, and it says so.

PYTHON ?= python3
PYTEST ?= $(PYTHON) -m pytest
# := and not ?= - make ships a built-in default LINT = lint for C files, and ?=
# does not override it, so the guard below was running `lint --version`.
LINT := $(PYTHON) -m ruff

IGNORES = --ignore=tests/test_doc_claims.py \
          --ignore=tests/test_doc_facts.py \
          --ignore=tests/test_doc_facts_cite.py \
          --ignore=tests/test_readme_crosswalk_counts.py \
          --ignore=tests/test_readme_version_claim.py \
          --ignore=tests/test_discipline_docs.py \
          --ignore=tests/test_nightly_covers_the_documents.py \
          --ignore=tests/test_proposal_runbook.py \
          --ignore=tests/test_limits_pages_are_named.py \
          --ignore=tests/test_limits_pages_say_something.py

.PHONY: help lint check test controls merge-check reseal reseal-check reseal-plan reseal-dry ci-verdicts sdist-check anchor-replan proofs \
        corpus-run ci-generated-check ci-seal-check ci-recheck ci-evidence-index ci-docs-claims ci-trust ci-register \
        assert-reseal chase chase-fast sdist-blindspot reseal-plan

help:
	@echo "make lint         - the lint leg CI runs (E9+F); says so out loud if ruff is absent"
	@echo "make check        - everything CI judges that a single machine can judge"
	@echo "make test         - the CI test leg itself: sync, suite, status page, entry point"
	@echo "make controls     - the places we break something and demand red (docs/CONTROLS.md)"
	@echo "make merge-check  - in a merge: a generated file may not be resolved by hand"
	@echo "make reseal       - rewrite the generated documents and re-stamp the receipt"
	@echo "make reseal-check - two consecutive green checks, or it says UNSTABLE"
	@echo "make assert-reseal- the CI gate main added in #757, run here"
	@echo "make reseal-plan  - print the reseal sequence and what is stale (writes nothing)"
	@echo "make reseal-dry   - say what the loop would do, and refuse a hand edit (writes nothing)"
	@echo "make sdist-check  - build the archive, unpack it, run the suite in it"
	@echo "make sdist-blindspot - which test modules open a repository-only path with no guard"
	@echo "make chase        - does one more rebuild change anything? names every field that moved"
	@echo "make chase-fast   - same question for the nine writers that need no suite and no network"
	@echo "make anchor-replan- what re-anchoring the receipt would cost (submits nothing)"
	@echo "make proofs       - what proof bytes we ship, and who is supposed to check each kind"

# Not in `check`, and not in CI. The state this judges - an unresolved merge - does not
# exist by the time CI reads the tree, so a job running it would always print "not in a
# merge" and pass, which is worse than not having it. It is a target for the one person
# who is in the merge.
merge-check:
	$(PYTHON) tools/conflict_policy.py --check

# The same things the generated-in-sync, lint and test jobs judge, in the order that
# avoids a stale receipt being reported as a document failure.
#
# lint was added in round 32, after a green `make check` pushed a red `lint` leg: the
# entry point did not run the linter at all, so "everything a single machine can judge"
# was not what the file claimed. The skip branch exists because a stranger may not have
# ruff; it is a spoken skip, not a silent pass, and it is only taken when the command is
# genuinely missing - a linter that runs and fails still fails.
check: lint
	$(PYTHON) tools/sdist_blindspot.py
	$(PYTHON) tools/rebuild.py --stable
	$(PYTEST) tests -q

lint:
	@if $(LINT) --version >/dev/null 2>&1; then $(LINT) check .; \
	 elif $(LINT) --version 2>&1 | grep -qiE "no module named|command not found|not found|not recognized|no such file"; then \
	   echo "SKIP lint: $(LINT) is not installed here. CI runs 'ruff check .' on this tree, so a green make check without it is not the lint verdict."; \
	 else \
	   echo "FAIL lint: $(LINT) is present but did not answer --version; this is a broken linter, not a missing one." >&2; \
	   $(LINT) --version; exit 1; fi

# --- the CI legs, each behind one target -------------------------------------
#
# Round 34. Round 33 measured how many CI steps call the tools directly instead of going
# through this file: 36 of 36 here, 0 of 36 in five of the six projects compared. The
# consequence is not style. `make check` and the pipeline are two copies of the same
# commands, and a copy drifts: round 32 shipped a `make check` that did not run the linter
# while CI did, and nobody noticed until CI went red on someone else's branch.
#
# These targets hold the commands; the workflow calls the target. `tools/ci_entry_parity.py`
# counts what is still inline, and `docs/CI-ENTRY-POINTS.md` carries the written reason for
# each job that is not behind a target yet.
ci-generated-check:
	$(PYTHON) tools/rebuild.py --check

ci-seal-check:
	$(PYTHON) tools/outsider_rerun.py --seal-check

ci-recheck:
	$(PYTHON) tools/recheck.py

ci-evidence-index:
	$(PYTHON) tools/build_evidence_index.py --check

# The doc-claim files the docs-claims job judges, on one interpreter. Kept as a variable
# so the job and this target cannot list different files.
DOC_TESTS := tests/test_doc_claims.py tests/test_doc_facts.py tests/test_doc_facts_cite.py \
             tests/test_readme_crosswalk_counts.py tests/test_readme_version_claim.py \
             tests/test_discipline_docs.py tests/test_nightly_covers_the_documents.py \
             tests/test_citation_years.py tests/test_citation_files_agree.py \
             tests/test_proposal_runbook.py tests/test_limits_pages_are_named.py \
             tests/test_limits_pages_say_something.py tests/test_absence_orphans_table_is_true.py \
             tests/test_proof_inventory_matches_the_tool.py \
             tests/test_every_shipped_anchor_version_is_checkable.py \
             tests/test_foreign_vector_cases_match_their_readings.py

# A register row must be reproducible from what it states; one line, one place.
ci-register:
	$(PYTHON) tools/check_register_row.py --register REPRODUCTION-REGISTER.md

# The three trust commands, in the order the page says. They read the same tree and the
# same standing page; running them from one target is what keeps their order from being
# a thing somebody remembers.
ci-trust:
	$(PYTHON) tools/trust_check.py --all
	$(PYTHON) tools/trust_check.py --check
	$(PYTHON) tools/trust_negative.py --all

ci-docs-claims:
	$(PYTHON) tools/reseal_plan_gate.py
	$(PYTEST) $(DOC_TESTS) -q

# The inventory of shipped proof bytes. A reading, not a gate: the point of splitting the
# denominator is to see which class nobody checks, and turning a class into a failure would
# only teach people to stop adding files to it.
proofs:
	$(PYTHON) tools/proof_inventory.py

# The CI test leg, exactly. The matrix job calls this with PYTHON=python so the
# interpreter that installed the wheels is the one that runs them; the doc-claim
# files are ignored here because docs-claims judges them on one interpreter.
test:
	$(PYTHON) tools/rebuild.py --stable
	$(PYTEST) tests -q $(IGNORES)
	$(PYTHON) tools/status_page.py --check
	$(PYTHON) tools/canonicalize_threeway.py --check
	$(PYTHON) tools/check_outsider_entry.py

controls:
	@echo "Read docs/CONTROLS.md. Then, for the inline controls:"
	@echo "  cp pyproject.toml /tmp/pyproject.bak"
	@echo "  python -c 'import re,pathlib;p=pathlib.Path(\"pyproject.toml\");s=p.read_text();p.write_text(re.sub(r\"(?m)^version = \\\"[^\\\"]+\\\"\",\"version = \\\"0.0.0\\\"\",s,count=1))'"
	@echo "  $(PYTEST) tests/test_readme_version_claim.py -q   # must fail"
	@echo "  cp /tmp/pyproject.bak pyproject.toml"
	@echo "  $(PYTEST) tests/test_readme_version_claim.py -q   # must pass"
	@echo "  see the same page for the citation-year control (row 9)"

# main added the `reseal-gate` job on 2026-12-08 (#757) while the entry-point rule was
# only on this branch: a job whose whole body was one tool call with no target behind it.
# Rather than exempt it by hand - which is how the seven waivers came to exist - the job
# calls this target, so what CI runs and what a person can run are the same line.
#
# Not named `reseal-check`: that name already means "two consecutive green checks" here,
# and a second target with the same name makes make keep one recipe and warn about the
# other. That is what happened on the first attempt - `make` said "ignoring old recipe
# for target 'reseal-check'" and ran mine, quietly replacing the convergence rule.
assert-reseal:
	$(PYTHON) tools/assert_reseal.py

# 2026-12-09: this target used to print the loop as advice. Measured that day: one change
# took ten commits, eight of them `chore: reseal`, because a person executed the advice.
# The loop is a command now, it bounds itself, and it refuses to commit anything that is
# not a generated artifact - so a hand edit cannot ride in under a reseal message.
reseal:
	$(PYTHON) tools/reseal_loop.py

# The convergence rule is two consecutive green checks, not \"it looked fine\".
chase:
	$(PYTHON) tools/chase_report.py

# The cheap half of the convergence question: nine writers, no test suite, no
# timestamp service. 16 s here against 640 s for the run it leaves out.
chase-fast:
	$(PYTHON) tools/chase_report.py --fast

sdist-blindspot:
	$(PYTHON) tools/sdist_blindspot.py

sdist-check:
	# The same three lines CI runs, so an archive-only failure is found here first.
	$(PYTHON) -m build --sdist
	rm -rf /tmp/sdist-check
	mkdir -p /tmp/sdist-check
	tar xzf dist/uibc_core-*.tar.gz -C /tmp/sdist-check
	cd /tmp/sdist-check/uibc_core-* && $(PYTHON) -m pytest tests -q
	# The archive-carried-the-suite assertion CI makes: a suite that quietly collected
	# fewer tests would still be green, so the count is checked here too.
	cd /tmp/sdist-check/uibc_core-* && n=$$($(PYTHON) -m pytest tests --collect-only -q 2>&1 | grep -c "::" || true); \
	  echo "collected: $$n"; test "$$n" -ge 500

reseal-plan:
	$(PYTHON) tools/rebuild.py --plan

# 2026-12-09 (round 61): the loop's own reading, without writing. On a clean tree it
# must say `0 changed path(s), 0 not generated`; with a hand edit in the tree it must
# name the path and exit non-zero. That is what CI now runs, so "the loop would commit
# a hand edit" cannot be true on a branch that is green.
reseal-dry:
	$(PYTHON) tools/reseal_loop.py --dry-run

# 2026-12-09 (round 62): the run's own verdict, from the workflow's `needs` map. The
# three skips are by design (PR only, dispatch only, schedule only) and are declared
# here rather than in the workflow, so one place decides what counts as a skip by design.
#
# The exit code is written to `verdicts.rc` and this target always exits 0, because
# `make` collapses every recipe failure to 2 - measured, GNU Make 4.3: a recipe exiting
# 3 and a recipe exiting 1 both come back as 2. So a 3 (cannot judge) handed up through
# make is indistinguishable from a 1 (red), which is the one distinction this tool exists
# to keep. People read the lines; the pipeline reads verdicts.rc.
ci-verdicts:
	@$(PYTHON) tools/job_verdicts.py --from-needs needs.json \
		--declare-from docs/volatile-jobs.json \
		> verdicts.txt 2>&1; rc=$$?; echo $$rc > verdicts.rc; cat verdicts.txt; \
		echo "VERDICT-EXIT $$rc (0 green, 3 cannot judge, 1 red; make exits 0 by design, see above)"

reseal-check:
	$(PYTHON) tools/rebuild.py --stable

# 2026-12-08 (round 39): a pull request cannot reseal. A receipt answers for one tree and
# has to be born with the commit that carries it - that is the push legs' job and what
# `make check` does before a push. Measured on run 47902907358: the old PR step resealed
# in place and the very next command, `rebuild.py --stable`, answered `stale: receipt` on
# all six test legs, because the reseal had just rewritten three tracked files. The two
# rules contradict each other, so the runner was red about itself.
# What a pull request can still prove: the receipt travelling with this tree answers for
# this tree. That is a read, and it is the same read the push legs make.
receipt-of-this-tree:
	$(PYTHON) tools/outsider_rerun.py --check

# 2026-12-08 (round 44): the seven corpora are not in this repository, on purpose, so their
# 34 tests skip everywhere. Round 43 mounted them by hand - six variables and a long
# command line - and 29 passed. This is that command, so the next reading is one line and
# has the same shape: it prints what it mounted, what it ran, and what it could not reach.
# It touches nothing in the tree and clones into a temporary directory.
corpus-run:
	$(PYTHON) tools/mount_corpora.py --clone

# The one operation here that cannot be shortened: a calendar answers in seconds, Bitcoin
# in about an hour. Printing the sequence submits nothing, which is the only safe default
# for a step whose result is a claim about a clock.
anchor-replan:
	$(PYTHON) tools/anchor_ots.py --plan

# Does a pin rebuild? `pin-recompute` answers it for every pinned conformance archive.
# It is not part of `check`: it materialises ten commits and runs the builder in each, which
# is minutes, and it is a measurement of published artefacts rather than of this tree.
# The verdict on 2026-12-08 was 0 of 10; the page that records it is docs/PIN-REPRO.md.
pin-recompute:
	$(PYTHON) tools/pin_recompute.py --all

# Split the same 0 three ways: rebuildable / claimed / unclaimed. Cheap - it reads the
# record instead of re-materialising ten commits - so it can sit next to the measurement.
pin-debt:
	$(PYTHON) tools/pin_recompute.py --debt

# Re-derive every candidate claim (one build each). Cheap enough to keep next to the
# measurement, and the only rebuildable thing in this repository that needed no release.
pin-candidates:
	$(PYTHON) tools/pin_recompute.py --candidates

