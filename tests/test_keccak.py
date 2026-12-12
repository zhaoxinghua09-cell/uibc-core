# -*- coding: utf-8 -*-
"""Keccak-256 against published constants, and against SHA3-256 to show they differ."""

import hashlib

import pytest

from uibc_core.keccak import keccak_256

EMPTY = "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
ABC = "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
FOX = "4d741b6f1eb29cb2a9b9911c82f56fa8d73b04959d3d9d222895df6c0b28aa15"


@pytest.mark.parametrize("data,want", [
    (b"", EMPTY),
    (b"abc", ABC),
    (b"The quick brown fox jumps over the lazy dog", FOX),
    # 135/136/137 bytes: one short of, exactly one, one past the 1088-bit rate.
    (b"a" * 135, "34367dc248bbd832f4e3e69dfaac2f92638bd0bbd18f2912ba4ef454919cf446"),
    (b"a" * 136, "a6c4d403279fe3e0af03729caada8374b5ca54d8065329a3ebcaeb4b60aa386e"),
    (b"a" * 137, "d869f639c7046b4929fc92a4d988a8b22c55fbadb802c0c66ebcd484f1915f39"),
])
def test_published_vectors(data, want):
    assert keccak_256(data).hex() == want


def test_empty_input_is_a_value_not_an_error():
    # The empty string is a legitimate hash input and the constant is well known;
    # an implementation that raises here would be unusable for EIP-55 of "0x".
    assert keccak_256(b"") == bytes.fromhex(EMPTY)


def test_it_is_not_sha3_256():
    # NIST changed the padding byte (0x01 -> 0x06) after the competition. The
    # permutation is the same, so a wrong padding still looks like a hash.
    assert keccak_256(b"").hex() != hashlib.sha3_256(b"").hexdigest()
    assert hashlib.sha3_256(b"").hexdigest() == (
        "a7ffc6f8bf1ed76651c14756a061d662f580ff4de43b49fa82d80a4b80f8434a")
    assert keccak_256(b"abc").hex() != hashlib.sha3_256(b"abc").hexdigest()


def test_sha3_256_alone_cannot_produce_our_values():
    # A guard against a later "simplification" that swaps the implementation for
    # hashlib: every one of our constants would fail, but only if something checks.
    for data in (b"", b"abc", b"a" * 136):
        assert keccak_256(data).hex() != hashlib.sha3_256(data).hexdigest()


def test_type_error_on_str():
    with pytest.raises(TypeError):
        keccak_256("abc")  # type: ignore[arg-type]


def test_bytearray_is_accepted_identically():
    assert keccak_256(bytearray(b"abc")) == keccak_256(b"abc")
