# RFC-0001: Membership and gossip

Status: draft v0.1. Serves MCON-MBR-01..04.

The conductor senses liveness with SWIM-style gossip (Das, Gupta, Motivala 2002): each node
periodically pings a random peer, asks others to ping on its behalf on a miss, and piggybacks
membership updates on every message.

## Properties and how each is enforced

| Property | Requirement | Enforced by |
|----------|-------------|-------------|
| O(1) state per peer, O(N) msgs/round, O(log N) detection | MCON-MBR-01 | reference oracle + review |
| Incarnation numbers; a lower incarnation never overrides a higher | MCON-MBR-02 | TLC `EpochMonotone`, S3 |
| Graded health alive/suspect/dead after a suspicion window | MCON-MBR-03 | S3 oracle transitions |
| Deterministic healthy set and membership epoch | MCON-MBR-04 | TLC `OwnerAgrees`, S3 |

## Why

- **Incarnation epochs** are the defence against zombie resurrection: a node that is wrongly
  suspected refutes with a strictly higher incarnation, and any update carrying a lower incarnation
  for a node is stale and dropped. `tla/Conductor.tla` models this as `accIncarn` and the
  `EpochMonotone` invariant; the `epochresurrect` bug config accepts a lower incarnation and TLC
  refutes it.
- **Graded health** keeps a brief partition or GC pause from evicting a healthy owner: a node is
  `suspect` first and only `dead` after the suspicion rounds locked in `tools/calc.py`
  (`suspicion_rounds`), which also set the failure-detection latency that the lease margin
  (RFC-0003) is built on.
- **Deterministic epoch** means every node turns the same gossip state into the same healthy set,
  which is the precondition for deterministic ownership (RFC-0002).
