"""An audit path must prove membership of one leaf, and of nothing else."""

from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

from uibc_core.tlog import (
    build_log,
    inclusion_proof,
    inclusion_root_from_proof,
    mth,
    verify_inclusion_standalone,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "vectors" / "tlog-inclusion" / "cases.json"
LEAVES = build_log(["head-%02d" % i for i in range(40)])


def test_round_trip_for_every_index_of_every_size():
    for size in range(1, 21):
        root = mth(LEAVES[:size])
        for index in range(size):
            proof = inclusion_proof(index, LEAVES[:size])
            assert verify_inclusion_standalone(index, size, LEAVES[index], root, proof), (size, index)


def test_the_size_must_contain_the_index():
    proof = inclusion_proof(0, LEAVES[:4])
    assert not verify_inclusion_standalone(4, 4, LEAVES[4], mth(LEAVES[:4]), proof)
    assert not verify_inclusion_standalone(0, 4, LEAVES[0], mth(LEAVES[:4]), [b"\x00" * 32])


def test_a_different_leaf_at_the_same_index_is_refused():
    size, index = 9, 4
    proof = inclusion_proof(index, LEAVES[:size])
    assert not verify_inclusion_standalone(index, size, LEAVES[0], mth(LEAVES[:size]), proof)


def test_a_path_with_a_wrong_root_is_refused():
    size, index = 8, 3
    proof = inclusion_proof(index, LEAVES[:size])
    wrong = bytes([mth(LEAVES[:size])[0] ^ 1]) + mth(LEAVES[:size])[1:]
    assert not verify_inclusion_standalone(index, size, LEAVES[index], wrong, proof)


def test_a_shortened_or_extended_path_is_refused():
    size, index = 11, 5
    proof = inclusion_proof(index, LEAVES[:size])
    assert not verify_inclusion_standalone(index, size, LEAVES[index], mth(LEAVES[:size]), proof[:-1])
    assert not verify_inclusion_standalone(index, size, LEAVES[index], mth(LEAVES[:size]),
                                           list(proof) + [b"\x11" * 32])


def test_swapping_two_path_nodes_is_refused_when_they_differ():
    size, index = 12, 5
    proof = inclusion_proof(index, LEAVES[:size])
    if len(proof) >= 2 and proof[0] != proof[1]:
        swapped = [proof[1], proof[0]] + list(proof[2:])
        assert not verify_inclusion_standalone(index, size, LEAVES[index], mth(LEAVES[:size]), swapped)


def test_the_root_comes_back_so_a_record_can_name_the_mismatch():
    size, index = 13, 9
    proof = inclusion_proof(index, LEAVES[:size])
    assert inclusion_root_from_proof(index, size, LEAVES[index], proof) == mth(LEAVES[:size])
    assert inclusion_root_from_proof(index, size, LEAVES[0], proof) != mth(LEAVES[:size])


def test_hex_forms_are_accepted_as_well_as_bytes():
    size, index = 5, 4
    proof = inclusion_proof(index, LEAVES[:size])
    assert verify_inclusion_standalone(index, size, LEAVES[index].hex(),
                                       mth(LEAVES[:size]).hex(), [p.hex() for p in proof])


def test_the_verifier_does_not_read_beyond_a_conforming_path():
    rng = random.Random(7)
    for _ in range(30):
        size = rng.randint(2, 40)
        index = rng.randrange(size)
        proof = inclusion_proof(index, LEAVES[:size])
        forged = [bytes(rng.randrange(256) for _ in range(32)) for _ in proof]
        assert not verify_inclusion_standalone(index, size, LEAVES[index], mth(LEAVES[:size]), forged)


def test_every_committed_case_agrees():
    data = json.loads(CASES.read_text(encoding="utf-8"))
    for case in data["cases"]:
        got = verify_inclusion_standalone(case["index"], case["size"], case["leaf"],
                                          case["root"], case["proof"])
        assert got == case["expect"], case["id"]


def test_runner_reports_full_agreement_and_caught_mutants():
    out = subprocess.run([sys.executable, "tools/run_tlog_inclusion.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "agree=248" in out
    assert "mutants_caught=2/2" in out
    assert "forgeries_accepted=none" in out
    assert out.strip().endswith("OK")
