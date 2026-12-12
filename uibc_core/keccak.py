# -*- coding: utf-8 -*-
"""Keccak-256, the sponge SHA-3 lost to the final padding change.

Ethereum uses Keccak-256 as it was submitted to the SHA-3 competition: rate
1088 bits, capacity 512, and ``0x01`` padding. NIST later changed the padding
byte to ``0x06`` and called the result SHA3-256; the two agree on nothing
except the permutation. ``hashlib.sha3_256`` is therefore *not* this function,
and using it silently produces a different address for every key.

Stdlib only, on purpose: the core needs no dependency for a hash, and a
dependency here would make "reproduces" conditional on what got installed.
"""

_MASK = (1 << 64) - 1
_RATE = 136  # 1088 bits


def _rot(v, n):
    n %= 64
    if n == 0:
        return v & _MASK
    return ((v << n) | (v >> (64 - n))) & _MASK


_RHO = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]

_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]


def _permute(a):
    for rnd in range(24):
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rot(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                a[x + 5 * y] ^= d[x]

        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rot(a[x + 5 * y], _RHO[x][y])

        for x in range(5):
            for y in range(5):
                a[x + 5 * y] = b[x + 5 * y] ^ ((~b[(x + 1) % 5 + 5 * y]) & b[(x + 2) % 5 + 5 * y])
        a[0] ^= _RC[rnd]
    return a


def keccak_256(data: bytes) -> bytes:
    """Keccak-256 of ``data``; the empty input is a legal input, not an error."""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("keccak_256 takes bytes")
    msg = bytearray(data)
    msg.append(0x01)
    while len(msg) % _RATE != 0:
        msg.append(0x00)
    msg[-1] |= 0x80

    a = [0] * 25
    for off in range(0, len(msg), _RATE):
        block = msg[off:off + _RATE]
        for i in range(_RATE // 8):
            a[i] ^= int.from_bytes(block[i * 8:(i + 1) * 8], "little")
        a = _permute(a)

    out = bytearray()
    while len(out) < 32:
        for i in range(_RATE // 8):
            out += a[i].to_bytes(8, "little")
            if len(out) >= 32:
                break
        if len(out) < 32:
            a = _permute(a)
    return bytes(out[:32])
