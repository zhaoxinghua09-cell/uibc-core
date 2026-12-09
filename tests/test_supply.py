"""The supply-chain records must fail when they are wrong.

Every case below is a refusal. A supply-chain gate that only ever prints OK is
a badge, not a check: these tests exist so that the refusals are wired to real
records rather than to good intentions.
"""
import copy
import json
import os

from uibc_core import supply as sc

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOV = os.path.join(HERE, "governance")


def load(name):
    with open(os.path.join(GOV, name), encoding="utf-8") as handle:
        return json.load(handle)


def deps():
    return load("dependencies.json")


def build():
    return load("build-evidence.json")


def releases():
    return load("releases.json")


def components():
    return load("components.json")


def attacks():
    return load("attack-sim.json")


def acceptance():
    return load("acceptance.json")


# ------------------------------------------------------------------ records


def test_the_committed_records_are_well_formed():
    data = {"root": HERE, "dependencies": deps(), "build": build(),
            "releases": releases(), "components": components(),
            "attacks": attacks(), "acceptance": acceptance()}
    assert sc.summarise(data)["gaps"] == []


# -------------------------------------------------------------- dependencies


def test_an_unpinned_medium_dependency_needs_a_written_disposition():
    data = copy.deepcopy(deps())
    data["dependencies"][0].pop("disposition")
    codes = [g["code"] for g in sc.dependency_gaps(data, HERE)]
    assert "UNPINNED_DEPENDENCY_WITHOUT_DISPOSITION" in codes


def test_a_high_risk_dependency_must_be_disposed():
    data = copy.deepcopy(deps())
    data["dependencies"][0]["risk"] = "HIGH"
    data["dependencies"][0].pop("disposition")
    codes = [g["code"] for g in sc.dependency_gaps(data, HERE)]
    assert "HIGH_RISK_DEPENDENCY_UNDISPOSED" in codes


def test_a_high_risk_acceptance_without_a_reason_is_a_gap():
    data = copy.deepcopy(deps())
    data["dependencies"][0]["risk"] = "HIGH"
    data["dependencies"][0]["disposition"] = {"action": "ACCEPTED"}
    codes = [g["code"] for g in sc.dependency_gaps(data, HERE)]
    assert "HIGH_RISK_ACCEPTED_WITHOUT_REASON" in codes


def test_a_malformed_hash_is_a_gap():
    data = copy.deepcopy(deps())
    data["dependencies"][0]["sha256"] = "not-a-hash"
    codes = [g["code"] for g in sc.dependency_gaps(data, HERE)]
    assert "DEPENDENCY_HASH_MALFORMED" in codes


def test_an_unknown_risk_is_a_gap():
    data = copy.deepcopy(deps())
    data["dependencies"][1]["risk"] = "PROBABLY_FINE"
    codes = [g["code"] for g in sc.dependency_gaps(data, HERE)]
    assert "DEPENDENCY_RISK_UNKNOWN" in codes


# -------------------------------------------------------------------- build


def test_an_unrecorded_backend_version_is_a_gap():
    data = copy.deepcopy(build())
    data["environment"].pop("backend_version")
    codes = [g["code"] for g in sc.build_gaps(data, HERE)]
    assert "BUILD_ENV_INCOMPLETE" in codes


def test_a_differing_build_without_a_report_is_a_gap():
    data = copy.deepcopy(build())
    data["reproducibility"] = {"state": "DIFFERS", "cause": "timestamps"}
    codes = [g["code"] for g in sc.build_gaps(data, HERE)]
    assert "DIFFERENCE_WITHOUT_REPORT" in codes


def test_a_differing_build_without_a_cause_is_a_gap():
    data = copy.deepcopy(build())
    data["reproducibility"] = {"state": "DIFFERS", "report": "docs/BUILD-REPRO-DIFF.md"}
    codes = [g["code"] for g in sc.build_gaps(data, HERE)]
    assert "DIFFERENCE_WITHOUT_CAUSE" in codes


def test_reproduced_with_only_one_digest_is_a_gap():
    data = copy.deepcopy(build())
    data["reproducibility"] = {"state": "REPRODUCED", "digests": ["a" * 64]}
    codes = [g["code"] for g in sc.build_gaps(data, HERE)]
    assert "REPRODUCED_WITH_ONE_DIGEST" in codes


def test_reproduced_with_two_different_digests_is_a_gap():
    data = copy.deepcopy(build())
    data["reproducibility"] = {"state": "REPRODUCED", "digests": ["a" * 64, "b" * 64]}
    codes = [g["code"] for g in sc.build_gaps(data, HERE)]
    assert "REPRODUCED_WITH_MISMATCHING_DIGESTS" in codes


def test_a_missing_sbom_is_a_gap():
    data = copy.deepcopy(build())
    data["sbom"] = "docs/no-such-sbom.json"
    codes = [g["code"] for g in sc.build_gaps(data, HERE)]
    assert "SBOM_MISSING" in codes


# ----------------------------------------------------------------- releases


def test_a_release_missing_one_of_the_eight_links_fails():
    for field in ("commit", "tests", "dependencies", "build", "artifact",
                  "provenance", "changelog", "security_review"):
        data = copy.deepcopy(releases())
        data["releases"][0].pop(field)
        codes = [g["code"] for g in sc.release_gaps(data, HERE)]
        assert "RELEASE_LINK_MISSING" in codes, field


def test_provenance_claimed_signed_without_a_receipt_is_a_gap():
    data = copy.deepcopy(releases())
    data["releases"][0]["provenance"] = {"status": "SIGNED"}
    codes = [g["code"] for g in sc.release_gaps(data, HERE)]
    assert "PROVENANCE_SIGNED_WITHOUT_RECEIPT" in codes


def test_absent_provenance_must_say_so_in_words():
    data = copy.deepcopy(releases())
    data["releases"][0]["provenance"] = {"status": "ABSENT"}
    codes = [g["code"] for g in sc.release_gaps(data, HERE)]
    assert "PROVENANCE_ABSENT_WITHOUT_A_STATEMENT" in codes


def test_a_release_artefact_that_differs_from_the_build_is_a_gap():
    data = {"build": build(), "releases": copy.deepcopy(releases())}
    data["releases"]["releases"][0]["artifact"]["sha256"] = "c" * 64
    codes = [g["code"] for g in sc.cross_check_gaps(data)]
    assert "RELEASE_ARTIFACT_DIFFERS_FROM_BUILD" in codes


# --------------------------------------------------------------- components


def test_every_component_field_is_required():
    for field in sc.COMPONENT_FIELDS:
        data = copy.deepcopy(components())
        data["components"][0].pop(field)
        codes = [g["code"] for g in sc.component_gaps(data, HERE)]
        assert "COMPONENT_FIELD_EMPTY" in codes, field


def test_a_clean_scan_without_a_tool_is_a_gap():
    data = copy.deepcopy(components())
    data["components"][0]["malice_scan"] = {"status": "CLEAN"}
    codes = [g["code"] for g in sc.component_gaps(data, HERE)]
    assert "CLEAN_SCAN_WITHOUT_TOOL" in codes


def test_a_component_that_verifies_itself_is_refused():
    data = copy.deepcopy(components())
    data["components"][0]["verifies"].append("uibc-core")
    codes = [g["code"] for g in sc.separation_gaps(data)]
    assert "COMPONENT_VERIFIES_ITSELF" in codes


def test_a_two_step_cycle_is_refused():
    data = copy.deepcopy(components())
    for comp in data["components"]:
        if comp["name"] == "uibc-bench":
            comp["verifies"] = ["uibc-core"]
    codes = [g["code"] for g in sc.separation_gaps(data)]
    assert "CIRCULAR_PROOF" in codes


# ------------------------------------------------------------------ attacks


def test_every_attack_of_the_order_must_be_present():
    data = copy.deepcopy(attacks())
    data["attacks"] = [row for row in data["attacks"]
                       if row["attack"] != "signature-forgery"]
    codes = [g["code"] for g in sc.attack_gaps(data, HERE)]
    assert "ATTACK_NOT_RUN" in codes


def test_a_pass_without_a_fixture_is_a_gap():
    data = copy.deepcopy(attacks())
    data["attacks"][0]["attack_fixture"] = False
    codes = [g["code"] for g in sc.attack_gaps(data, HERE)]
    assert "ATTACK_PASS_WITHOUT_FIXTURE" in codes


def test_a_pass_without_a_benign_control_is_a_gap():
    data = copy.deepcopy(attacks())
    data["attacks"][0]["benign_control"] = False
    codes = [g["code"] for g in sc.attack_gaps(data, HERE)]
    assert "ATTACK_PASS_WITHOUT_CONTROL" in codes


def test_an_attack_that_was_not_run_is_named():
    data = copy.deepcopy(attacks())
    data["attacks"] = []
    codes = [g["code"] for g in sc.attack_gaps(data, HERE)]
    assert codes.count("ATTACK_NOT_RUN") == len(sc.ATTACKS)


# --------------------------------------------------------------- acceptance


def test_done_without_an_evidence_path_is_a_gap():
    data = copy.deepcopy(acceptance())
    data["criteria"][0]["evidence"] = "governance/nothing-here.json"
    codes = [g["code"] for g in sc.acceptance_gaps(data, HERE)]
    assert "DONE_WITHOUT_EVIDENCE" in codes


def test_an_unmet_criterion_must_carry_a_note():
    data = copy.deepcopy(acceptance())
    for row in data["criteria"]:
        if row["status"] == "NOT_MET":
            row.pop("note")
            break
    codes = [g["code"] for g in sc.acceptance_gaps(data, HERE)]
    assert "UNMET_WITHOUT_A_NOTE" in codes


def test_all_eight_criteria_must_be_present():
    data = copy.deepcopy(acceptance())
    data["criteria"] = data["criteria"][:5]
    codes = [g["code"] for g in sc.acceptance_gaps(data, HERE)]
    assert "CRITERION_ABSENT" in codes


def test_the_summary_counts_honest_non_completion():
    data = {"root": HERE, "dependencies": deps(), "build": build(),
            "releases": releases(), "components": components(),
            "attacks": attacks(), "acceptance": acceptance()}
    summary = sc.summarise(data)
    assert summary["ok"] is True
    assert summary["attacks"]["pass"] == 8
    assert summary["reproducibility"] == "DIFFERS"
    assert summary["acceptance"]["NOT_MET"] == 3