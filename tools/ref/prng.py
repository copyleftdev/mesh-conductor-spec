"""Portable PRNG for the reference oracle (RFC-0001). Every seeded run is reproducible and every
implementation that pins to this spec must produce identical draws. SplitMix64 (Steele, Lea,
Flood 2014; constants as in Vigna's reference).

    state0       = first 8 bytes, big-endian, of SHA-256(seed || "\\x1f".join(parts) as UTF-8)
    next_u64     = SplitMix64
    below(n)     = Lemire's multiply-shift with rejection (bounded loop, 64 draws)
    randint(a,b) = a + below(b - a + 1)
    choice(xs)   = xs[below(len(xs))]
"""

from __future__ import annotations

import hashlib

MASK = (1 << 64) - 1
GAMMA = 0x9E3779B97F4A7C15
MAX_DRAWS = 64


class Rng:
    __slots__ = ("state",)

    def __init__(self, state: int) -> None:
        self.state = state & MASK

    @classmethod
    def from_parts(cls, seed: bytes, *parts: object) -> "Rng":
        h = hashlib.sha256(seed + "\x1f".join(str(p) for p in parts).encode()).digest()
        return cls(int.from_bytes(h[:8], "big"))

    def next_u64(self) -> int:
        self.state = (self.state + GAMMA) & MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        return z ^ (z >> 31)

    def below(self, n: int) -> int:
        assert 0 < n <= MASK
        threshold = ((1 << 64) - n) % n
        for i in range(MAX_DRAWS):
            m = self.next_u64() * n
            if (m & MASK) >= threshold or i == MAX_DRAWS - 1:
                return m >> 64
        raise AssertionError("unreachable")

    def randint(self, a: int, b: int) -> int:
        assert a <= b
        return a + self.below(b - a + 1)

    def choice(self, xs):
        assert len(xs) > 0
        return xs[self.below(len(xs))]
