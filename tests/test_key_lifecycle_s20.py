"""S20 (F6) held to its verdict rule: the vectors, then the edges.

Two layers. ``conformance/key-lifecycle/`` is what a second implementer can
take away -- a package plus the chain and pins a verifier is handed, with the
S20 result, the top-level result, and the detail substrings recorded. Those
run here exactly as ``tools/run_key_lifecycle_conformance.py`` runs them, so
the suite on disk and the suite in CI cannot drift apart, and a rebuild is
compared byte for byte so the vectors cannot drift from their builder either.

The rest is ``key_lifecycle.judge()`` directly, for what a directory cannot
hold. The RFC 3161 branch is the clearest case: a real token is signed by a
third party at a time that party chooses, so no deterministic vector can
carry one, and a token this repository minted itself would prove nothing.
Here the verified token's ``gen_time`` is an input, which tests the rule and
claims nothing about a live TSA. The boundaries live here too -- exactly at
``revokedAt``, exactly at the age limit, exactly at the future skew -- because
an off-by-one in a revocation check is a key that was revoked and passed.

Negative controls assert the exact result *and* the reason. Half of these
cases must be refused, and a verifier refusing them for the wrong reason (a
revoked key held because the list was stale, a forged chain failed as
malformed) has understood nothing and should not score.

All keys are the builder's published TEST-ONLY seeds.
"""

import hashlib
import json
import os

import pytest

from tools import build_key_lifecycle_vectors as b
from tools import run_key_lifecycle_conformance as runner
from uibc_core import key_lifecycle
from uibc_core.key_lifecycle import judge
from uibc_core.signing import key_id as hmac_key_id
from uibc_core.verify import verify

SEAL = b.key_id("seal")
VECTORS = runner.load_suite()["vectors"]


def revoking_seal():
    """One authenticated list, seal key revoked 2026-11-20."""
    return b.chain([b.signed_list("root", 1, b.LIST_1, [b.key_entry(SEAL)])])


def clean(issued=b.LIST_CURRENT, entries=()):
    return b.chain([b.signed_list("root", 1, issued, list(entries))])


# The conformance vectors, as recorded


def test_the_suite_records_the_cases_f6_was_built_for():
    # Named, so deleting the awkward vector is a failing test rather than a
    # smaller suite that still prints N/N.
    assert [v["id"] for v in VECTORS] == [
        "01-revoked-at-sealing",
        "02-revoked-claimed-before-no-timestamp",
        "03-valid-rotation",
        "04-forged-successor-non-root",
        "05-forged-successor-bad-signature",
        "06-rotation-cannot-unrevoke",
        "07-stale-list",
        "08-rollback-truncated-vs-pin",
        "09-rollback-internal-seq",
        "10-chain-required-absent",
        "11-clean-current-chain",
    ]
    # A suite a refuse-everything verifier could pass would be worthless.
    assert {v["expected_s20"] for v in VECTORS} == {
        "PASS", "FAIL", "INCONCLUSIVE"}
    for v in VECTORS:
        assert v["why"] and v["expected_s20_detail_contains"]
        assert os.path.isdir(os.path.join(runner.SUITE, v["package"]))
        assert v["chain"] is None or os.path.isfile(
            os.path.join(runner.SUITE, v["chain"]))


@pytest.mark.parametrize("vector", VECTORS, ids=[v["id"] for v in VECTORS])
def test_a_conformance_vector_matches(vector):
    problems, report, s20 = runner.evaluate_vector(runner.SUITE, vector)
    assert problems == [], "%s: %s (detail: %s)" % (
        vector["id"], "; ".join(problems), (s20 or {}).get("detail"))
    # One thing moves per vector: if another check stopped passing, the
    # top-level result would be that check's doing and the vector would be
    # recording an accident.
    assert [c["id"] for c in report["checks"]
            if c["id"] != "S20" and c["result"] not in ("PASS", "INFO")] == []
    assert "sealing-key revocation" in report["checked"]


def test_the_runner_counts_the_whole_suite():
    matched, total, _rows = runner.run_suite()
    assert (matched, total) == (len(VECTORS), len(VECTORS))
    assert runner.main([]) == 0


def test_the_runner_reports_a_mismatch_instead_of_scoring_it():
    # The negative control for the runner itself: flip an expectation in
    # memory and it must say so, by check and by detail.
    vector = dict(VECTORS[0], expected_s20="PASS", expected_result="PASS",
                  expected_s20_detail_contains=["is not revoked"])
    problems, _report, _s20 = runner.evaluate_vector(runner.SUITE, vector)
    assert any(p.startswith("S20 FAIL, expected PASS") for p in problems)
    assert any("does not contain" in p for p in problems)
    assert any(p.startswith("top-level FAIL") for p in problems)


def test_an_unknown_verify_option_is_refused_not_dropped():
    # A silently dropped pin is how the truncated-chain vector would start
    # passing for the wrong reason.
    vector = dict(VECTORS[7],
                  verify_options={"expect_key_chain_hed": "sha256:" + "0" * 64})
    problems, report, _s20 = runner.evaluate_vector(runner.SUITE, vector)
    assert report is None
    assert "unknown verify_options expect_key_chain_hed" in problems[0]


def _tree(root):
    out = {}
    for here, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(here, name)
            with open(path, "rb") as fh:
                out[os.path.relpath(path, root)] = hashlib.sha256(
                    fh.read()).hexdigest()
    return out


def test_rebuilding_the_suite_reproduces_it_byte_for_byte(tmp_path):
    rebuilt = str(tmp_path / "key-lifecycle")
    b.build(rebuilt)
    assert _tree(rebuilt) == _tree(runner.SUITE)


def test_the_main_58_case_suite_is_not_where_these_live():
    cases = os.path.join(b._REPO, "conformance", "cases")
    assert len([d for d in os.listdir(cases)
                if os.path.isdir(os.path.join(cases, d))]) == 58
    readme = open(os.path.join(runner.SUITE, "README.md"),
                  encoding="utf-8").read()
    assert "verifier-side" in readme and "No RFC 3161 vector" in readme
    assert "TEST-ONLY" in readme


# Absence: silent only when nobody asked


def test_no_chain_and_not_required_does_not_run_s20():
    assert judge(SEAL, b.CLAIMED_BEFORE, None) is None
    package = os.path.join(runner.SUITE, VECTORS[-1]["package"])
    report = verify(package)
    assert [c for c in report["checks"] if c["id"] == "S20"] == []
    # Absent from the checks and named as not checked: a reader must not be
    # able to mistake "nobody asked" for "the key is fine".
    assert "sealing-key revocation (no --key-chain supplied)" \
        in report["not_checked"]
    assert "sealing-key revocation" not in report["checked"]
    assert report["result"] == "PASS"


def test_a_required_chain_that_is_absent_holds():
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, None, required=True)
    assert result == "INCONCLUSIVE"
    assert "NOT EVALUABLE (HOLD)" in detail and "none was supplied" in detail


def test_no_seal_key_id_borrows_no_pass():
    for missing in (None, "", 17):
        result, detail = judge(missing, b.CLAIMED_BEFORE, clean())
        assert result == "INCONCLUSIVE"
        assert "no seal key id" in detail


def test_an_empty_chain_is_not_a_clean_bill():
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, b.chain([]), now=b.NOW)
    assert result == "INCONCLUSIVE"
    assert "no list in force" in detail and "not a clean bill" in detail
    # And against a pin it is worse than empty: it is not the chain pinned.
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, b.chain([]), now=b.NOW,
                           expect_head="sha256:" + "0" * 64)
    assert result == "FAIL" and "not the head pinned out of band" in detail


# The revoked key, and what can and cannot date a sealing


def test_a_verified_seal_timestamp_before_the_revocation_passes():
    # judge() level on purpose: the input is the gen_time of a token S16 has
    # already verified over signatures/seal.json. See the module docstring.
    for stamped in ("2026-11-19T00:00:00Z", "2026-11-19T23:59:59Z",
                    "2026-11-19T12:00:00+00:00"):
        result, detail = judge(SEAL, b.CLAIMED_BEFORE, revoking_seal(),
                               seal_timestamp=stamped, now=b.NOW)
        assert result == "PASS", stamped
        assert "verified RFC 3161 token over signatures/seal.json" in detail
        assert "before the revocation" in detail


@pytest.mark.parametrize("stamped", [b.REVOKED_AT, "2026-11-20T00:00:01Z",
                                     "2026-11-25T00:00:00Z"])
def test_a_seal_timestamp_at_or_after_the_revocation_settles_nothing(stamped):
    # A token dates when a seal certainly existed by, not when it was made:
    # an honest pre-revocation package timestamped late looks exactly like
    # this. HOLD, in neither direction.
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, revoking_seal(),
                           seal_timestamp=stamped, now=b.NOW)
    assert result == "INCONCLUSIVE"
    assert "NOT EVALUABLE (HOLD)" in detail
    assert "nothing independent dates this sealing before it" in detail


def test_claimed_exactly_at_revoked_at_fails():
    result, detail = judge(SEAL, b.REVOKED_AT, revoking_seal(), now=b.NOW)
    assert result == "FAIL" and "revoked at sealing" in detail
    # The same instant spelled with an offset is the same instant: a zone is
    # not a way to step over a revocation.
    result, _ = judge(SEAL, "2026-11-20T01:00:00+01:00", revoking_seal(),
                      now=b.NOW)
    assert result == "FAIL"
    # One second earlier is a different verdict, and still not a pass.
    result, detail = judge(SEAL, "2026-11-19T23:59:59Z", revoking_seal(),
                           now=b.NOW)
    assert result == "INCONCLUSIVE" and "NOT EVALUABLE (HOLD)" in detail


@pytest.mark.parametrize("claimed", [
    "2020-01-01T00:00:00Z",      # backdated as far as anyone likes
    "2026-11-18T00:00:00",       # naive: no zone, so no instant
    "the day before, honest",    # not a date at all
    None,                        # absent
])
def test_a_backdated_or_unreadable_manifest_never_passes(claimed):
    result, detail = judge(SEAL, claimed, revoking_seal(), now=b.NOW)
    assert result == "INCONCLUSIVE"
    assert "signed by the revoked key" in detail


def test_an_hmac_style_key_id_is_revoked_by_the_same_entry():
    # SHA-256 of the owner secret is the same shape as SHA-256 of a public
    # key, so a symmetric seal needs no second format to be revoked in.
    ident = hmac_key_id(b"uibc TEST-ONLY hmac secret for S20")
    doc = b.chain([b.signed_list("root", 1, b.LIST_1, [b.key_entry(ident)])])
    result, detail = judge(ident, b.CLAIMED_AFTER, doc, now=b.NOW)
    assert result == "FAIL" and "revoked at sealing" in detail
    result, _ = judge(ident, b.CLAIMED_BEFORE, doc, now=b.NOW)
    assert result == "INCONCLUSIVE"


def test_an_unrelated_revocation_and_a_wrong_kind_leave_the_key_alone():
    result, detail = judge(
        SEAL, b.CLAIMED_AFTER,
        clean(entries=[b.key_entry(b.key_id("unrelated"))]), now=b.NOW)
    assert result == "PASS" and "is not revoked" in detail
    # The seal key's own id revoked as a grant is a revoked grant. Kinds are
    # not interchangeable just because two of them are hex digests.
    grant = {"id": SEAL, "kind": "grant", "revokedAt": b.REVOKED_AT}
    result, _ = judge(SEAL, b.CLAIMED_AFTER, clean(entries=[grant]), now=b.NOW)
    assert result == "PASS"


# Freshness, and what outranks it


def test_a_future_dated_list_is_not_freshness_evidence():
    result, detail = judge(SEAL, b.CLAIMED_BEFORE,
                           clean(issued="2026-11-27T00:00:00Z"), now=b.NOW)
    assert result == "INCONCLUSIVE"
    assert "ahead of the verifier's clock" in detail
    # The skew boundary, both sides: 300s of clock disagreement is a clock,
    # 301s is a list from the future.
    assert key_lifecycle.FUTURE_SKEW_SECONDS == 300
    assert judge(SEAL, b.CLAIMED_BEFORE,
                 clean(issued="2026-11-26T00:05:00Z"), now=b.NOW)[0] == "PASS"
    assert judge(SEAL, b.CLAIMED_BEFORE,
                 clean(issued="2026-11-26T00:05:01Z"),
                 now=b.NOW)[0] == "INCONCLUSIVE"


def test_the_age_limit_is_the_callers_and_its_boundary_holds():
    doc = clean(issued=b.LIST_1)          # 2026-11-20, judged 2026-11-26
    six_days = 6 * 86400
    assert judge(SEAL, b.CLAIMED_BEFORE, doc, now=b.NOW,
                 max_age_seconds=six_days)[0] == "PASS"
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, doc, now=b.NOW,
                           max_age_seconds=six_days - 1)
    assert result == "INCONCLUSIVE" and "past the %ds limit" % (
        six_days - 1) in detail
    # No limit set: the same old list passes, and the detail says what that
    # pass is worth rather than letting it read as freshness.
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, doc, now=b.NOW)
    assert result == "PASS"
    assert "Not revoked in the lists supplied" in detail
    assert "issued 2026-11-20T00:00:00Z" in detail


def test_a_known_revocation_outranks_a_stale_list():
    # The list being old does not un-revoke a key it already named, and the
    # reason recorded must be the revocation -- "stale" would send a reader
    # off to refresh a list instead of looking at the key.
    stale = {"now": "2027-06-01T00:00:00Z", "max_age_seconds": 3600}
    result, detail = judge(SEAL, b.CLAIMED_AFTER, revoking_seal(), **stale)
    assert result == "FAIL" and "revoked at sealing" in detail
    assert "past the" not in detail
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, revoking_seal(), **stale)
    assert result == "INCONCLUSIVE"
    assert "was revoked at " + b.REVOKED_AT in detail
    assert "past the" not in detail


def test_a_matching_head_pin_passes_and_a_wrong_one_fails():
    lst = b.signed_list("root", 1, b.LIST_CURRENT,
                        [b.key_entry(b.key_id("unrelated"))])
    doc = b.chain([lst])
    assert judge(SEAL, b.CLAIMED_AFTER, doc, now=b.NOW,
                 expect_head=b.body_digest(lst))[0] == "PASS"
    result, detail = judge(SEAL, b.CLAIMED_AFTER, doc, now=b.NOW,
                           expect_head="sha256:" + "0" * 64)
    assert result == "FAIL" and "truncated or substituted" in detail


# Chains that must be refused, by name


def test_a_repeated_entry_refuses_the_chain():
    first = b.signed_list("root", 1, b.LIST_1, [b.key_entry(SEAL)])
    again = b.signed_list("root", 2, b.LIST_2, [b.key_entry(SEAL)],
                          previous=b.body_digest(first))
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, b.chain([first, again]),
                           now=b.NOW)
    # Signed by the root throughout, and still refused: a delta that
    # republishes an entry is not the chain the root published.
    assert result == "FAIL"
    assert "key chain refused at list 1" in detail
    assert "revocation_entry_repeated" in detail


def test_a_gap_and_a_substituted_previous_refuse_the_chain():
    first = b.signed_list("root", 1, b.LIST_1, [])
    skipped = b.signed_list("root", 3, b.LIST_2, [],
                            previous=b.body_digest(first))
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, b.chain([first, skipped]),
                           now=b.NOW)
    assert result == "FAIL" and "revocation_list_gap:3>2" in detail

    unlinked = b.signed_list("root", 2, b.LIST_2, [],
                             previous="sha256:" + "0" * 64)
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, b.chain([first, unlinked]),
                           now=b.NOW)
    assert result == "FAIL"
    assert "revocation_list_previous_mismatch" in detail


def test_a_chain_that_revokes_its_root_without_a_successor_ends_there():
    first = b.signed_list("root", 1, b.LIST_1, [b.key_entry(b.key_id("root"))])
    # The old root signing on after its own revocation is a non-root signing.
    zombie = b.signed_list("root", 2, b.LIST_2, [],
                           previous=b.body_digest(first))
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, b.chain([first, zombie]),
                           now=b.NOW)
    assert result == "FAIL"
    assert "revocation_list_signer_not_a_root" in detail


@pytest.mark.parametrize("raw,needle", [
    ("this is not json", "not readable JSON under the strict profile"),
    # Duplicate members: two readers could fold two different chains out of
    # these bytes, so neither gets to.
    ('{"roots": [], "roots": ["%s"], "lists": []}' % ("0" * 64),
     "not readable JSON under the strict profile"),
    ('{"roots": [], "lists": [], "extra": 1}',
     "exactly {roots, lists}"),
    ('{"roots": "root", "lists": []}', "roots and lists must be lists"),
    ('{"roots": [17], "lists": []}', "roots must be key id strings"),
    ('["roots", "lists"]', "exactly {roots, lists}"),
])
def test_a_malformed_chain_file_fails_rather_than_holding(tmp_path, raw, needle):
    path = tmp_path / "chain.json"
    path.write_text(raw, encoding="utf-8")
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, str(path), now=b.NOW)
    # FAIL, not HOLD: evidence was supplied and it is not evidence. Holding
    # would let a broken chain file read as an absent one.
    assert result == "FAIL"
    assert detail.startswith("key chain refused: ") and needle in detail


def test_an_unreadable_or_wrongly_shaped_chain_fails(tmp_path):
    result, detail = judge(SEAL, b.CLAIMED_BEFORE,
                           str(tmp_path / "no-such-chain.json"), now=b.NOW)
    assert result == "FAIL" and "key chain unreadable" in detail
    for bad in (17, ["roots"], {"roots": []}, {"roots": [], "lists": {}}):
        result, detail = judge(SEAL, b.CLAIMED_BEFORE, bad, now=b.NOW)
        assert result == "FAIL" and detail.startswith("key chain refused: ")
    # A list that is not a signed list at all is refused in the fold, by code.
    result, detail = judge(SEAL, b.CLAIMED_BEFORE,
                           {"roots": [b.key_id("root")], "lists": ["soon"]},
                           now=b.NOW)
    assert result == "FAIL" and "revocation_list_shape" in detail


def test_a_chain_file_and_the_same_document_judge_alike(tmp_path):
    doc = revoking_seal()
    path = tmp_path / "chain.json"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    assert judge(SEAL, b.CLAIMED_AFTER, str(path), now=b.NOW) == \
        judge(SEAL, b.CLAIMED_AFTER, doc, now=b.NOW)


# Found by red-teaming the first cut, fixed before it shipped


def test_an_attacker_rooted_chain_is_refused_against_pinned_roots():
    # A chain authenticates against whatever roots it carries. Fetched from a
    # mirror, an attacker's clean chain passed until roots could be pinned.
    attacker = b.chain([b.signed_list("attacker", 1, b.LIST_CURRENT, [])],
                       roots=("attacker",))
    result, _ = judge(SEAL, b.CLAIMED_BEFORE, attacker, now=b.NOW)
    assert result == "PASS"  # unpinned: the supplier chose the roots
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, attacker, now=b.NOW,
                           roots=[b.key_id("root")])
    assert result == "FAIL" and "not the roots pinned" in detail
    result, _ = judge(SEAL, b.CLAIMED_BEFORE, clean(), now=b.NOW,
                      roots=[b.key_id("root")])
    assert result == "PASS"


def test_the_token_outranks_a_skewed_manifest_date():
    # Claimed after the revocation, but a verified seal token from before it:
    # the independent witness wins over the sealer's own clock.
    result, detail = judge(SEAL, b.CLAIMED_AFTER, revoking_seal(), now=b.NOW,
                           seal_timestamp="2026-11-19T00:00:00Z")
    assert result == "PASS" and "outranks" in detail


def test_an_unreadable_injected_clock_is_never_the_wall_clock():
    for bad in ("2026-11-26 00:00", "2026-11-26T00:00:00", "soon"):
        result, detail = judge(SEAL, b.CLAIMED_BEFORE, clean(), now=bad)
        assert result == "INCONCLUSIVE", bad
        assert "wall clock is not substituted" in detail


def test_a_seal_that_did_not_verify_has_no_key_to_judge():
    result, detail = judge(SEAL, b.CLAIMED_BEFORE, clean(), now=b.NOW,
                           seal_verified=False)
    assert result == "INCONCLUSIVE" and "S6" in detail
