# mesh-conductor: PRD v0.1

Status: M0 draft, 2026-12-03. Working name **mesh-conductor**. Research/spec only: no
implementation lives in this repo; implementation repos pin to it and are diffed against its
reference oracle (`tools/ref/`).

## 1. Problem

Stateful work that must run as "exactly one actor per unit of work" — a market maker on an order
book, a partition leader, a scheduler shard — needs a control plane that survives node death
without ever letting two nodes act on the same unit at once, and without a human in the loop. The
recurring failure modes are split-brain (two owners), zombie resurrection (a revived old node
reclaiming work), stale fences (a delayed action from a dead owner applied after a new one took
over), and orphaned work (a dead owner's unit never picked up).

## 2. Thesis

mesh-conductor is a generic, domain-agnostic self-healing control plane — the "ultimate service".
Given N nodes and a set of work-units (keys), it senses graded health via bounded gossip, maintains
a deterministic owner map (rendezvous / HRW hashing over the healthy set), grants time-bounded
FENCED leases so exactly one node acts on each key, and on failure re-homes only the dead node's
O(K/N) share and resumes it from a sealed log under a fresh fence. Lease authority is CP: a minority
partition goes unavailable rather than double-grant.

The conductor is domain-agnostic. An adapter supplies exactly four things: a unit-of-work key, state
externalize/replay, a side-effecting action with an idempotency key, and a health probe.

## 3. Users and first adapter

- **Platform operator:** runs the conductor cluster, reads the owner map and lease ledger.
- **Adapter author:** wires a domain in through the four-method surface above.

The **trading order-gateway** is the intended FIRST adapter (one gateway node acts per market so two
nodes never place conflicting orders) and motivates the fenced-lease design — but it is NOT built in
this repo. This repo is the spec the gateway will pin to.

## 4. Non-goals

- No implementation, transport, or persistence engine here (spec only).
- Not a consensus library: the conductor uses a quorum for lease authority but does not re-implement
  Paxos/Raft log replication; it pins the safety properties an implementation must meet.
- Not a general scheduler or work queue; it decides ownership and leases, not work content.

## 5. Requirements

Each requirement is traced in `requirements/mcon.yaml`. Changing a requirement's meaning needs a new
PRD version and an ADR under `docs/decisions/adr/`.

### 5.1 Membership and gossip (MBR)

**MCON-MBR-01** — Each node runs SWIM-style gossip with O(1) state per peer, O(N) messages per round, and detects a failure in O(log N) rounds.
**MCON-MBR-02** — Every membership change carries an incarnation number; a node refutes a false suspicion by re-broadcasting a higher incarnation, and a lower incarnation never overrides a higher one.
**MCON-MBR-03** — Health is graded alive, suspect, dead; a node becomes dead only after suspicion persists for the configured number of gossip rounds.
**MCON-MBR-04** — The healthy set and its membership epoch are derived deterministically from the gossip state, so every node computes the same epoch from the same updates.

### 5.2 Routing and ownership (RTE)

**MCON-RTE-01** — The owner of a key is the node with the highest rendezvous (HRW) hash of key and node over the current healthy set, so every node computes the same owner for the same key and healthy set.
**MCON-RTE-02** — When a node fails or recovers, only the O(K/N) keys it owned or will own change owner; every other key keeps its owner.
**MCON-RTE-03** — Ownership is a pure function of key and healthy set; it holds no state and needs no coordination round to evaluate.

### 5.3 Leases and fence tokens (LSE)

**MCON-LSE-01** — A node may act on a key only while it holds a valid, unexpired lease on that key, and at most one node holds a valid lease on a key at any instant.
**MCON-LSE-02** — Every lease carries a fence token from a per-key monotonic counter; the counter strictly increases on every grant and never repeats a value.
**MCON-LSE-03** — Every side-effecting action carries the fence token of the lease it runs under, and a downstream rejects any action whose fence is not strictly greater than the highest fence it has applied.
**MCON-LSE-04** — A lease is time-bounded; once its term elapses the holder stops acting on the key without needing any message from the conductor.
**MCON-LSE-05** — The lease term exceeds the worst-case failure-detection latency plus the inter-node clock skew, so a dead owner's lease is provably expired before the key is re-granted.
**MCON-LSE-06** — A key whose owner has died is re-homed to the new owner within a bounded time after its lease expires.

### 5.4 State handoff and idempotency (STE)

**MCON-STE-01** — A node externalizes the state of each key it owns as a sealed checkpoint plus a replayable log, so a successor can resume the key without the predecessor.
**MCON-STE-02** — Every side-effecting action is idempotent under an operation id, so replaying the sealed log on a successor produces no duplicate external effect.
**MCON-STE-03** — A successor resumes a re-homed key from the last sealed checkpoint under a fresh, higher fence, and no action carrying a prior fence is applied after the resume.

### 5.5 Quorum and CAP choice (QRM)

**MCON-QRM-01** — Lease authority is CP: a grant requires a quorum of floor(N/2)+1 members, and a minority partition goes unavailable rather than grant a conflicting lease.
**MCON-QRM-02** — A node in a minority partition stalls, refusing to grant and ceasing to act, rather than double-grant a key the majority still owns.
**MCON-QRM-03** — When a partition heals, the minority adopts the majority's membership epoch and lease state and never forces its own.
**MCON-QRM-04** — The quorum size is the locked value floor(N/2)+1 for the configured cluster size N.

### 5.6 Adapter surface, operations, observability, evaluation

**MCON-ADP-01** — An adapter supplies exactly four things — a unit-of-work key, state externalize and replay, a side-effecting action with an idempotency key, and a health probe — and the conductor is otherwise domain-agnostic.
**MCON-OPS-01** — Configuration conforms to schemas/config.schema.json; every object is closed and every numeric field is bounded.
**MCON-OBS-01** — Each lease grant conforms to schemas/lease.schema.json and each membership update to schemas/membership.schema.json.
**MCON-EVL-01** — Numbers that decide a gate are computed by agent-calc and locked; the gate tooling fails on drift.
**MCON-EVL-02** — The reference oracle in tools/ref mirrors tla/Conductor.tla and is driven over seeded runs that inject partitions and crash schedules; every safety conjunct holds and the interesting behaviours are reached.

## 6. Milestones

| ID | Scope | Exit |
|----|-------|------|
| M0 | This spec | `python3 tools/check.py` green, owner review |
| M1 | Safety model + reference oracle: TLA+ matrix, seeded DST, locked numbers, schemas | `tools/check.py` S1-S5 green; TLC matrix matches `tla/models.yaml` |
| M2 | Reference implementation (separate repo) pinned to this spec | impl diffed against `tools/ref`; eval gates E1-E3 |
| M3 | First adapter: trading order-gateway (separate repo) | adapter run under the conductor; no double-act in fault injection |

## 7. Headline safety

The two invariants that matter, proven in `tla/Conductor.tla` and mirrored in `tools/ref`:

- **AtMostOneLease** — no two distinct nodes hold a valid, unexpired lease on the same key.
- **NoOrphan** — a key whose owner crashed is re-leased within a bounded time after lease expiry.

Supported by **FenceMonotone**, **EpochMonotone**, **OwnerAgrees**, and **ActNeedsLease**. The margin
`lease_ttl > max_detection_latency + clock_skew` is locked by agent-calc (`tools/calc.py`), so a dead
owner's lease cannot be re-granted before it is provably expired.

## 8. Open questions

See `docs/decisions/OPEN-QUESTIONS.md`.

## 9. Changes

v0.1: initial spec. MBR/RTE/LSE/STE/QRM families; TLA+ model with AtMostOneLease and NoOrphan as
headline invariants; trading order-gateway named as the first future adapter.
