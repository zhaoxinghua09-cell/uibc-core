"""A re-measure is only honest if the previous reading survives it.

Rounds 71, 72 and 73 each replaced docs/repro-axis-snapshot.json: fifteen after the merge,
sixteen with the promoted useorgx row, then eighteen after a search turned up two peers that had
never been on the table. Every earlier reading is kept byte for byte and the delta is computed
rather than remembered - so these tests say which change belongs to which step instead of letting
them blend into one "we improved".
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = [
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0253Z.json", "2026-12-02T02:53:28Z", 15),  # before the merge
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0743Z.json", "2026-12-02T07:43:22Z", 15),  # after the merge
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0808Z.json", "2026-12-02T08:08:15Z", 16),  # useorgx promoted
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0825Z.json", "2026-12-02T08:25:25Z", 18),  # rounds 74-78, unchanged
    (ROOT / "docs" / "repro-axis-snapshot-20261202T1028Z.json", "2026-12-02T10:28:23Z", 20),  # round 79, +scvd +ATTEST
    (ROOT / "docs" / "repro-axis-snapshot-20261202T1355Z.json", "2026-12-02T13:55:32Z", 32),  # round 85, +12 from the npm scan
]
NEW = ROOT / "docs" / "repro-axis-snapshot.json"
BASE = ROOT / "docs" / "repro-axis-snapshot-20261202T0825Z.json"
R79 = ROOT / "docs" / "repro-axis-snapshot-20261202T1028Z.json"
DELTA = ROOT / "docs" / "snapshot-delta-20261202-r79.json"
DELTA85 = ROOT / "docs" / "snapshot-delta-20261202-r85.json"
R85 = ROOT / "docs" / "repro-axis-snapshot-20261202T1355Z.json"
DELTA88 = ROOT / "docs" / "snapshot-delta-20261202-r88.json"

sys.path.insert(0, str(ROOT / "tools"))
import snapshot_diff as sd  # noqa: E402


def test_every_earlier_snapshot_is_kept_with_its_own_clock_and_row_count():
    for path, clock, rows in ARCHIVE:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["measured_at_utc"] == clock and len(doc["rows"]) == rows, path.name


def test_the_archive_is_in_order_and_the_current_reading_is_newest():
    clocks = [json.loads(p.read_text(encoding="utf-8"))["measured_at_utc"] for p, _, _ in ARCHIVE]
    assert clocks == sorted(clocks)
    current = json.loads(NEW.read_text(encoding="utf-8"))["measured_at_utc"]
    assert current > clocks[-1]


def test_round_79_added_exactly_two_objects():
    """Round 79 went back to the rows that had never had an address: scvd turned out to have one
    and is now measured; ATTEST came back from the peer search and had never been on the table."""
    r79 = json.loads(R79.read_text(encoding="utf-8"))
    base = json.loads(BASE.read_text(encoding="utf-8"))
    names79 = {r["name"] for r in r79["rows"]}
    names_base = {r["name"] for r in base["rows"]}
    assert names79 - names_base == {"scvd", "ATTEST(attestlayer)"}
    assert names_base - names79 == set()
    assert len(r79["rows"]) == 20


def test_round_85_added_exactly_the_twelve_from_the_npm_scan():
    """Round 85 measured what the round-81 npm scan found. Adding twelve objects is a claim of its
    own: every one of them must be a new name, and none of the twenty may leave."""
    new = json.loads(R85.read_text(encoding="utf-8"))
    r79 = json.loads(R79.read_text(encoding="utf-8"))
    new_names = {r["name"] for r in new["rows"]}
    old_names = {r["name"] for r in r79["rows"]}
    assert sorted(new_names - old_names) == ["GRC_Claw", "aer-1(gitlab)", "agent-receipt-kit",
                                             "agent-receipt-verify", "agentreceipt",
                                             "aptos-inference-sdk", "credo-ts(OpenWallet)",
                                             "credo-ts-internal", "getstub/recipes",
                                             "receiptchain", "sar-envelope", "sar-sdk"]
    assert old_names - new_names == set()
    assert len(new["rows"]) == 32


def test_the_delta_on_disk_matches_a_fresh_computation():
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    fresh = sd.diff(*sd.load(BASE), *sd.load(R79))
    assert d == fresh, "the round-79 delta is not what base and the 20-row snapshot produce"


def test_the_round_85_delta_on_disk_matches_a_fresh_computation():
    d = json.loads(DELTA85.read_text(encoding="utf-8"))
    fresh = sd.diff(*sd.load(R79), *sd.load(R85))
    assert d == fresh, "the round-85 delta is not what the 20-row and 32-row snapshots produce"


def test_this_delta_is_an_addition_not_a_score_movement():
    """Round 79 added objects; it must not be reported as if a competitor changed."""
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    assert sd.verdict(d) == "OBJECT_SET_CHANGED"
    assert sorted(d["only_in_new"]) == ["ATTEST(attestlayer)", "scvd"]
    assert d["only_in_old"] == []
    assert not [r for r in d["rows"] if r["state"] == "score_changed"]
    d85 = json.loads(DELTA85.read_text(encoding="utf-8"))
    assert sd.verdict(d85) == "OBJECT_SET_CHANGED"
    assert len(d85["only_in_new"]) == 12 and d85["only_in_old"] == []
    assert not [r for r in d85["rows"] if r["state"] == "score_changed"], \
        "adding objects may not move a score: any change here is a re-measure, and belongs in its own step"


def test_the_promoted_useorgx_row_keeps_its_round_69_number():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    assert rows["useorgx"]["score"] == 1
    assert rows["useorgx"]["ci"] == 5 and rows["useorgx"]["corpus"] == 0
    assert rows["useorgx"]["entry"] == [] and rows["useorgx"]["sums"] == []


def test_the_two_rows_round_79_added_carry_their_own_numbers():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    scvd = rows["scvd"]
    assert scvd["score"] == 3 and (scvd["files"], scvd["ci"], scvd["corpus"]) == (5043, 15, 1)
    at = rows["ATTEST(attestlayer)"]
    assert at["score"] == 2 and (at["files"], at["ci"], at["corpus"]) == (266, 3, 0)


def test_the_two_new_rows_carry_the_numbers_measured_in_round_73():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    vaara = rows["vaara"]
    assert vaara["score"] == 4
    assert (vaara["files"], vaara["ci"], vaara["corpus"]) == (2435, 16, 33)
    assert vaara["entry"] == ["Makefile"] and vaara["sums"] == [
        "MANIFEST.in", "conformance/sep2828/MANIFEST.json", "tests/adversarial/MANIFEST.sha256"]
    awr = rows["useorgx/agent-work-receipt"]
    assert awr["score"] == 2 and (awr["files"], awr["ci"], awr["corpus"]) == (59, 3, 12)
    assert awr["entry"] == [] and awr["sums"] == []


def test_round_88_added_exactly_the_twelve_from_the_round_82_shelf():
    """Round 88 read the shelf ledger round 82 left behind and put twelve more objects on the
    ruler. Same rule as round 85: every one a new name, none of the thirty-two may leave."""
    new = json.loads(NEW.read_text(encoding="utf-8"))
    r85 = json.loads(R85.read_text(encoding="utf-8"))
    new_names = {r["name"] for r in new["rows"]}
    old_names = {r["name"] for r in r85["rows"]}
    assert sorted(new_names - old_names) == ["SBO3L-ethglobal", "life-after-code", "macp-runtime",
                                             "nearai/inference-sdk", "pask-workspace", "pipelock",
                                             "runx", "swt3-ai", "zambo/claude-marketplace",
                                             "zambo/crewai", "zambo/langchain",
                                             "zambo/proofstack-binance"]
    assert old_names - new_names == set()
    assert len(new["rows"]) == 44


def test_the_round_88_delta_on_disk_matches_a_fresh_computation():
    d = json.loads(DELTA88.read_text(encoding="utf-8"))
    fresh = sd.diff(*sd.load(R85), *sd.load(NEW))
    assert d == fresh, "the round-88 delta is not what the 32-row and 44-row snapshots produce"
    assert sd.verdict(d) == "OBJECT_SET_CHANGED"
    assert len(d["only_in_new"]) == 12 and d["only_in_old"] == []
    assert not [r for r in d["rows"] if r["state"] == "score_changed"], \
        "round 88 added objects; it must not be reported as a competitor changing score"


def test_the_two_rows_that_never_opened_say_why():
    """Round 88's whole finding: 'unreachable' used to be one word for two causes. A row that
    failed to open must now carry which kind of failure it was, and how many tries it took."""
    new = json.loads(NEW.read_text(encoding="utf-8"))
    bad = [r for r in new["rows"] if r["status"] != "OK"]
    assert {r["name"] for r in bad} == {"agentreceipt", "credo-ts-internal"}
    for r in bad:
        assert r["failure_class"] == "no_public_repo", r
        assert r["attempts"] == 1, r
