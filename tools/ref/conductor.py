"""Executable reference of tla/Conductor.tla (BUG = "none"), the S3 oracle.

Same state, same actions, same enabling conditions. An action that is not enabled returns False
and leaves the state unchanged; an implementation that pins to this spec must agree on both.
`check()` returns every Safety conjunct that is violated after a step. The reference is the CLEAN
conductor, so a correct run never reports one; the S3 gate fuzzes it over many seeds, injects
partitions and crash schedules, diffs runs for determinism, replays adversarial orderings, and
requires the interesting behaviours to actually occur (non-vacuity).
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Rendezvous / HRW score, byte-for-byte the same function as Conductor.tla.
def score(k: int, n: int) -> int:
    return (k * 1327 + n * 2017) % 101


def beats(k: int, n: int, m: int) -> bool:
    return score(k, n) > score(k, m) or (score(k, n) == score(k, m) and n > m)


def owner(k: int, healthy: frozenset) -> int:
    assert healthy, "owner of an empty healthy set is undefined"
    best = None
    for n in healthy:
        if best is None or beats(k, n, best):
            best = n
    return best


NO_LEASE = {"holder": None, "fence": 0, "expiry": 0}


@dataclass
class Model:
    nodes: tuple
    keys: tuple
    max_tick: int
    lease_ttl: int
    rehome_bound: int
    max_fence: int
    max_incarn: int
    quorum: int
    clock: int = 0
    up: set = field(default_factory=set)
    minority: set = field(default_factory=set)
    lease: dict = field(default_factory=dict)
    shadow: dict = field(default_factory=dict)
    fence: dict = field(default_factory=dict)
    applied: dict = field(default_factory=dict)
    acc_incarn: dict = field(default_factory=dict)
    down_at: dict = field(default_factory=dict)
    failover: bool = False
    fence_viol: bool = False
    epoch_viol: bool = False
    act_viol: bool = False
    owner_viol: bool = False
    minority_stalled: bool = False

    def __post_init__(self) -> None:
        self.up = set(self.nodes)
        for k in self.keys:
            self.lease[k] = dict(NO_LEASE)
            self.shadow[k] = dict(NO_LEASE)
            self.fence[k] = 0
            self.applied[k] = 0
        for n in self.nodes:
            self.acc_incarn[n] = 0
            self.down_at[n] = -1

    # ---- derived
    def healthy(self) -> frozenset:
        return frozenset(self.up - self.minority)

    def has_quorum(self, n: int) -> bool:
        if n in self.minority:
            return len(self.minority) >= self.quorum
        return len(self.up - self.minority) >= self.quorum

    def valid_p(self, k) -> bool:
        return self.lease[k]["holder"] is not None and self.clock < self.lease[k]["expiry"]

    def valid_s(self, k) -> bool:
        return self.shadow[k]["holder"] is not None and self.clock < self.shadow[k]["expiry"]

    def orphan_deadline(self, k) -> int:
        h = self.lease[k]["holder"]
        return max(self.lease[k]["expiry"], self.down_at[h]) + self.rehome_bound

    def overdue(self, k, c: int) -> bool:
        return (self.lease[k]["holder"] is not None
                and self.lease[k]["holder"] not in self.up
                and c > self.orphan_deadline(k))

    # ---- actions (each returns whether it was enabled; clean semantics, no BUG)
    def acquire(self, n, k) -> bool:
        H = self.healthy()
        if not (n in H and self.has_quorum(n) and self.fence[k] < self.max_fence):
            return False
        if not (self.lease[k]["holder"] is None or self.clock >= self.lease[k]["expiry"]):
            return False
        if n != owner(k, H):
            return False
        if self.lease[k]["holder"] is not None and self.lease[k]["holder"] != n:
            self.failover = True
        self.fence[k] += 1
        self.lease[k] = {"holder": n, "fence": self.fence[k], "expiry": self.clock + self.lease_ttl}
        return True

    def minority_grant(self, n, k) -> bool:
        # clean CP: a minority node without quorum must NOT grant
        if not (self.minority and n in self.minority and self.fence[k] < self.max_fence):
            return False
        if not (self.valid_p(k) and self.lease[k]["holder"] not in self.minority):
            return False
        if n != owner(k, frozenset(self.minority)) or not self.has_quorum(n):
            return False
        self.fence[k] += 1
        self.shadow[k] = {"holder": n, "fence": self.fence[k], "expiry": self.clock + self.lease_ttl}
        return True

    def minority_stall(self, n, k) -> bool:
        if not (self.minority and n in self.minority and not self.has_quorum(n)):
            return False
        if not (self.valid_p(k) and self.lease[k]["holder"] not in self.minority):
            return False
        self.minority_stalled = True
        return True

    def holds_valid(self, n, k) -> bool:
        return self.lease[k]["holder"] == n and self.clock < self.lease[k]["expiry"]

    def act(self, n, k) -> bool:
        if not self.holds_valid(n, k):   # clean: a side-effect needs a valid lease
            return False
        return True

    def apply(self, k, f) -> bool:
        if not (1 <= f <= self.fence[k] and f > self.applied[k]):   # clean: reject stale
            return False
        self.applied[k] = f
        return True

    def deliver_gossip(self, n, i) -> bool:
        if not (0 <= i <= self.max_incarn and i > self.acc_incarn[n]):  # clean: reject lower epoch
            return False
        self.acc_incarn[n] = i
        return True

    def fail(self, n) -> bool:
        if n not in self.healthy() or len(self.up - {n}) < self.quorum:
            return False
        self.up.discard(n)
        self.minority.discard(n)
        self.down_at[n] = self.clock
        return True

    def partition(self, m) -> bool:
        if self.minority or m not in self.up or len(self.up) <= 1:
            return False
        self.minority = {m}
        return True

    def heal(self) -> bool:
        if not self.minority:
            return False
        self.minority = set()
        return True

    def tick(self) -> bool:
        if self.clock >= self.max_tick:
            return False
        if any(self.overdue(k, self.clock + 1) for k in self.keys):  # clean gate: re-home first
            return False
        self.clock += 1
        return True

    # ---- Safety (tla/Conductor.tla)
    def check(self) -> list[str]:
        bad = []
        for k in self.keys:
            if self.valid_p(k) and self.valid_s(k) and self.lease[k]["holder"] != self.shadow[k]["holder"]:
                bad.append("AtMostOneLease")
            if self.overdue(k, self.clock):
                bad.append("NoOrphan")
        if self.fence_viol:
            bad.append("FenceMonotone")
        if self.epoch_viol:
            bad.append("EpochMonotone")
        if self.act_viol:
            bad.append("ActNeedsLease")
        if self.owner_viol:
            bad.append("OwnerAgrees")
        return bad

    def snapshot(self) -> tuple:
        return (self.clock, tuple(sorted(self.up)), tuple(sorted(self.minority)),
                tuple((k, self.lease[k]["holder"], self.lease[k]["fence"], self.lease[k]["expiry"])
                      for k in self.keys),
                tuple((k, self.shadow[k]["holder"], self.shadow[k]["fence"]) for k in self.keys),
                tuple(self.fence[k] for k in self.keys),
                tuple(self.applied[k] for k in self.keys),
                tuple(self.acc_incarn[n] for n in self.nodes),
                self.failover, self.minority_stalled)
