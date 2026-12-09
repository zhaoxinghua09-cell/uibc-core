"""The cross-generation records must fail when they are wrong.

Most of these cases assert a refusal: a layer that points at nothing, an
adapter that calls research "support", a release that breaks compatibility with
no way back, an algorithm that stops explaining old signatures, a metric that
was typed instead of computed. A check that only passes is a check that cannot
tell you anything.
"""
import copy
import json
import os

import pytest

from uibc_core import evolution as ev

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOV = os.path.join(HERE, "governance")


def load(name):
    with open(os.path.join(GOV, name), encoding="utf-8") as handle:
        return json.load(handle)


def layers():
    return load("layers.json")


def adapters():
    return load("adapters.json")


def versions():
    return load("protocol-versions.json")


def crypto():
    return load("crypto-agility.json")


def crossgen():
    return load("crossgen.json")


# ---------------------------------------------------------------- versions


@pytest.mark.parametrize("bad", ["0.5", "v0.5.8", "0.5.8.1", "", None, 5])
def test_a_version_that_is_not_three_numbers_is_refused(bad):
    with pytest.raises(ev.EvolutionError):
        ev.version_tuple(bad)


def test_old_agent_on_new_verifier_is_accepted_within_the_window():
    assert ev.version_compat("0.5.8", "0.6.0") == "ACCEPT"


def test_new_agent_on_old_tool_is_refused_not_silently_accepted():
    assert ev.version_compat("0.6.0", "0.5.8") == "REFUSE_NEWER"


def test_a_major_gap_is_refused_in_both_directions():
    assert ev.version_compat("1.0.0", "0.5.8") == "REFUSE_MAJOR"
    assert ev.version_compat("0.5.8", "1.0.0") == "REFUSE_MAJOR"


def test_an_explicit_window_overrides_the_default():
    assert ev.version_compat("0.4.9", "0.5.8") == "ACCEPT"
    assert ev.version_compat("0.3.9", "0.5.8") == "REFUSE_MAJOR"
    assert ev.version_compat("0.3.9", "0.5.8", ["0.3.9"]) == "ACCEPT"


# ------------------------------------------------------------- attribution


def test_the_four_roles_stay_distinguishable():
    chain = [
        {"agent": "a", "signed_by": "org-a"},
        {"agent": "b", "signed_by": "a"},
        {"agent": "c", "signed_by": "b", "accepts_responsibility": True},
    ]
    who = ev.attribute(chain)
    assert who["initiator"] == "a"
    assert who["executor"] == "c"
    assert who["responsible"] == "c"
    assert who["assumed"] is False


def test_without_a_declared_responsible_party_the_executor_carries_it():
    who = ev.attribute([{"agent": "a", "signed_by": "x"},
                        {"agent": "b", "signed_by": "a"}])
    assert who["responsible"] == "b"
    assert who["assumed"] is True


def test_an_unsigned_hop_cannot_be_attributed():
    with pytest.raises(ev.EvolutionError):
        ev.attribute([{"agent": "a", "signed_by": "x"},
                      {"agent": "b", "signed_by": ""}])


def test_two_hops_claiming_responsibility_is_refused():
    chain = [{"agent": "a", "signed_by": "x", "accepts_responsibility": True},
             {"agent": "b", "signed_by": "a", "accepts_responsibility": True}]
    with pytest.raises(ev.EvolutionError):
        ev.attribute(chain)


def test_an_empty_chain_is_refused():
    with pytest.raises(ev.EvolutionError):
        ev.attribute([])


# ------------------------------------------------------------------ layers


def test_the_committed_layers_point_at_real_modules():
    assert ev.layer_gaps(layers(), HERE) == []


def test_a_layer_module_that_is_not_in_the_tree_is_a_gap():
    data = copy.deepcopy(layers())
    data["layers"][0]["modules"].append("uibc_core/does_not_exist.py")
    codes = [gap["code"] for gap in ev.layer_gaps(data, HERE)]
    assert "LAYER_MODULE_MISSING" in codes


def test_an_adapter_that_needs_a_core_edit_is_a_gap():
    data = copy.deepcopy(layers())
    data["layers"][0]["adapters"].append({"name": "new-framework",
                                          "touches_core": True})
    codes = [gap["code"] for gap in ev.layer_gaps(data, HERE)]
    assert "ADAPTER_REQUIRES_CORE_EDIT" in codes


def test_a_missing_layer_is_named_not_ignored():
    data = copy.deepcopy(layers())
    data["layers"] = [layer for layer in data["layers"]
                      if layer["layer"] != "reporting"]
    codes = [gap["code"] for gap in ev.layer_gaps(data, HERE)]
    assert "LAYER_ABSENT" in codes


def test_a_layer_without_modules_is_a_gap():
    data = copy.deepcopy(layers())
    data["layers"][0]["modules"] = []
    codes = [gap["code"] for gap in ev.layer_gaps(data, HERE)]
    assert "LAYER_HAS_NO_MODULE" in codes


# ---------------------------------------------------------------- adapters


def test_the_committed_adapters_do_not_overclaim():
    assert ev.adapter_gaps(adapters(), HERE) == []


def test_research_that_advertises_itself_as_support_is_a_gap():
    data = copy.deepcopy(adapters())
    data["adapters"][1]["advertised"] = True
    codes = [gap["code"] for gap in ev.adapter_gaps(data, HERE)]
    assert "RESEARCH_ADVERTISED_AS_SUPPORT" in codes


def test_support_claimed_without_a_test_is_a_gap():
    data = copy.deepcopy(adapters())
    data["adapters"][0]["test"] = "tests/test_imaginary.py"
    codes = [gap["code"] for gap in ev.adapter_gaps(data, HERE)]
    assert "ADAPTER_CLAIMS_SUPPORT_WITHOUT_TEST" in codes


def test_support_claimed_without_a_receipt_is_a_gap():
    data = copy.deepcopy(adapters())
    data["adapters"][0]["receipt"] = {}
    codes = [gap["code"] for gap in ev.adapter_gaps(data, HERE)]
    assert "ADAPTER_CLAIMS_SUPPORT_WITHOUT_RECEIPT" in codes


def test_a_receipt_that_hides_independence_is_a_gap():
    data = copy.deepcopy(adapters())
    del data["adapters"][0]["receipt"]["independent"]
    codes = [gap["code"] for gap in ev.adapter_gaps(data, HERE)]
    assert "ADAPTER_RECEIPT_HIDES_INDEPENDENCE" in codes


def test_an_adapter_without_a_next_step_is_a_gap():
    data = copy.deepcopy(adapters())
    data["adapters"][2].pop("next_step")
    codes = [gap["code"] for gap in ev.adapter_gaps(data, HERE)]
    assert "ADAPTER_HAS_NO_NEXT_STEP" in codes


def test_a_retired_adapter_still_advertised_is_a_gap():
    data = copy.deepcopy(adapters())
    data["adapters"][1]["status"] = "RETIRED"
    data["adapters"][1]["advertised"] = True
    codes = [gap["code"] for gap in ev.adapter_gaps(data, HERE)]
    assert "RETIRED_ADAPTER_STILL_ADVERTISED" in codes


# ---------------------------------------------------------------- releases


def test_the_committed_releases_state_all_seven_things():
    assert ev.version_gaps(versions()) == []


def test_a_release_with_an_empty_field_is_a_gap():
    data = copy.deepcopy(versions())
    data["releases"][1]["rollback"] = ""
    codes = [gap["code"] for gap in ev.version_gaps(data)]
    assert "RELEASE_FIELD_EMPTY" in codes


def test_a_breaking_release_without_a_way_back_is_a_gap():
    data = copy.deepcopy(versions())
    data["releases"][1]["compatibility"] = "BREAKING"
    data["releases"][1]["migration"] = ""
    codes = [gap["code"] for gap in ev.version_gaps(data)]
    assert "BREAKING_WITHOUT_WAY_BACK" in codes


def test_an_eol_that_is_not_a_date_is_a_gap():
    data = copy.deepcopy(versions())
    data["releases"][0]["eol"] = "someday"
    codes = [gap["code"] for gap in ev.version_gaps(data)]
    assert "RELEASE_EOL_NOT_A_DATE" in codes


def test_releases_out_of_order_are_a_gap():
    data = copy.deepcopy(versions())
    data["releases"].reverse()
    codes = [gap["code"] for gap in ev.version_gaps(data)]
    assert "RELEASES_NOT_ASCENDING" in codes


def test_superseding_an_unknown_release_is_a_gap():
    data = copy.deepcopy(versions())
    data["releases"][1]["supersedes"] = "0.5.0"
    codes = [gap["code"] for gap in ev.version_gaps(data)]
    assert "SUPERSEDES_UNKNOWN_RELEASE" in codes


# ----------------------------------------------------------------- crypto


def test_the_committed_algorithms_keep_history_verifiable():
    assert ev.crypto_gaps(crypto()) == []


def test_an_algorithm_that_stops_explaining_old_signatures_is_a_gap():
    data = copy.deepcopy(crypto())
    data["algorithms"][2]["historical_verification"] = False
    codes = [gap["code"] for gap in ev.crypto_gaps(data)]
    assert "OLD_SIGNATURES_NO_LONGER_EXPLAINED" in codes


def test_a_post_quantum_claim_without_evidence_is_a_gap():
    data = copy.deepcopy(crypto())
    data["algorithms"][0]["pq_resistant"] = True
    codes = [gap["code"] for gap in ev.crypto_gaps(data)]
    assert "PQ_CLAIM_WITHOUT_EVIDENCE" in codes


def test_an_unknown_algorithm_status_is_a_gap():
    data = copy.deepcopy(crypto())
    data["algorithms"][1]["status"] = "PROBABLY_FINE"
    codes = [gap["code"] for gap in ev.crypto_gaps(data)]
    assert "ALGORITHM_STATUS_UNKNOWN" in codes


# --------------------------------------------------------------- scenarios


def test_the_committed_scenarios_cover_every_required_case():
    assert ev.crossgen_gaps(crossgen()) == []


def test_a_pass_without_a_log_is_a_gap():
    data = copy.deepcopy(crossgen())
    for row in data["scenarios"]:
        if row["result"] == "PASS":
            row["log"] = []
            break
    codes = [gap["code"] for gap in ev.crossgen_gaps(data)]
    assert "PASS_WITHOUT_LOG" in codes


def test_a_scenario_that_was_not_run_is_named():
    data = copy.deepcopy(crossgen())
    data["scenarios"] = [row for row in data["scenarios"]
                         if row["scenario"] != "anchor-migration"]
    codes = [gap["code"] for gap in ev.crossgen_gaps(data)]
    assert "SCENARIO_NOT_RUN" in codes


def test_an_unknown_scenario_name_is_a_gap():
    data = copy.deepcopy(crossgen())
    data["scenarios"][0]["scenario"] = "vibes-check"
    codes = [gap["code"] for gap in ev.crossgen_gaps(data)]
    assert "SCENARIO_UNKNOWN" in codes


# ---------------------------------------------------------------- metrics


def test_metrics_are_computed_from_the_rows_not_from_this_file():
    computed = ev.metrics({"crossgen": crossgen(), "adapters": adapters(),
                           "layers": layers(), "versions": versions()})
    assert computed["version_compat_rate"]["total"] == 2
    assert computed["version_compat_rate"]["unknown"] == 1
    assert computed["migration_success_rate"]["rate"] == 1.0
    assert computed["implemented_adapters"] == 1
    assert computed["independent_implementations"] == 0
    assert computed["upgrade_regressions"] == 0
    assert computed["lts_versions"] == ["0.5.8"]


def test_a_declared_number_that_disagrees_with_the_rows_is_a_gap():
    declared = load("evolution-declared.json")
    data = {"crossgen": crossgen(), "adapters": adapters(), "layers": layers(),
            "versions": versions(), "declared_metrics": declared["metrics"]}
    assert ev.declared_metric_mismatch(data) == []
    tampered = copy.deepcopy(declared["metrics"])
    tampered["independent_implementations"] = 3
    data["declared_metrics"] = tampered
    codes = [gap["code"] for gap in ev.declared_metric_mismatch(data)]
    assert "DECLARED_METRIC_DIFFERS" in codes