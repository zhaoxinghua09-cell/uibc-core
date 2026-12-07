"""Every vendored foreign vector case must appear in the reading that claims to have run it.

Round 33 counted 76 proof-format files under `docs/foreign-vectors/` and said the largest
unmeasured surface in the repository was that nothing named them. That was half right: they
*are* run - by `tools/ccs_canonicalization_crossrun.py` for two cases and by
`tools/ccs_v140_receipts_crossrun.py` for sixty-six, whose committed reading says
`66/66`. What nothing checked is the link between the two: a case directory added without
re-running the tool, or a reading edited to drop a case it could not reproduce, would both
look healthy.

So this test compares the directories against the readings, in both directions. It does not
re-run the tools - that is what the readings are for, and re-running them here would make
the suite depend on the tools staying fast. What it refuses is a reading and a tree that
disagree about what exists.
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
VECTORS = ROOT / "docs" / "foreign-vectors"


def _cases_with_expectations(family):
    return sorted(p.parent.relative_to(VECTORS / family).as_posix()
                  for p in (VECTORS / family).rglob("expected.json"))


def _reading(name):
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def test_the_v140_reading_and_the_case_directories_name_the_same_cases():
    reading = _reading("ccs-v140-receipts-crossrun.json")
    in_tree = set(_cases_with_expectations("ccs-v140-conformance"))
    in_reading = {c["case"] for c in reading["cases"]}
    assert in_tree, "no case directories found; the layout moved and this test is now vacuous"
    only_tree = sorted(in_tree - in_reading)
    only_reading = sorted(in_reading - in_tree)
    assert not only_tree, (
        "these vendored cases are in the tree and in no reading: %r - a case nobody ran looks "
        "exactly like a case that passed" % only_tree[:8])
    assert not only_reading, (
        "the reading names cases that are not in the tree: %r - the reading outlived its "
        "inputs" % only_reading[:8])


def test_the_v140_agreement_count_is_the_number_of_cases():
    reading = _reading("ccs-v140-receipts-crossrun.json")
    assert reading["cases_total"] == len(reading["agrees"]) + len(reading.get("disagrees", []))
    assert reading["agreement"].split("/")[1] == str(reading["cases_total"]), (
        "the printed fraction and the case count disagree: %r vs %r"
        % (reading["agreement"], reading["cases_total"]))


def test_the_canonicalization_reading_covers_both_cases():
    reading = _reading("ccs-canonicalization-crossrun.json")
    in_tree = set(_cases_with_expectations("ccs-canonicalization-v1"))
    names = {c["case"] for c in reading["cases"]}
    assert in_tree == names, "canonicalization cases in tree %r, in reading %r" % (sorted(in_tree), sorted(names))


def test_no_vector_family_is_silently_empty():
    families = [p.name for p in VECTORS.iterdir() if p.is_dir()]
    assert families, "docs/foreign-vectors/ has no family directories"
    for fam in families:
        files = [p for p in (VECTORS / fam).rglob("*") if p.is_file()]
        assert files, "family %s is an empty directory" % fam


def test_the_families_without_a_reading_are_named():
    """Three families have no crossrun reading. They are not failures - they are readme
    material and fixture bytes - but the list has to be written down somewhere, or the
    next reader assumes they are covered."""
    readme = (VECTORS / "README.md").read_text(encoding="utf-8")
    for fam in ("ccs-detached-sig-v1", "ccs-mustfail-v1", "agent-receipts-v0.1"):
        assert fam in readme, (
            "%s has no reading and is not named in the foreign-vectors README either; "
            "then nothing anywhere says what it is for" % fam)
