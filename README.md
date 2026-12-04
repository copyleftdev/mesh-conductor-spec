# mesh-conductor-spec

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![spec](https://img.shields.io/badge/spec--only-no%20implementation-informational)](docs/prd/MCON-PRD-v0.1.md)
[![TLA+](https://img.shields.io/badge/TLA%2B-TLC%20model%20checked-success)](tla/models.yaml)
[![gates](https://img.shields.io/badge/gates-S1%E2%80%93S6%20green-success)](tools/check.py)
[![milestone](https://img.shields.io/badge/milestone-M1-informational)](plans/M1.md)

A formal specification for **mesh-conductor**: a generic, domain-agnostic **self-healing
control plane**. Given *N* nodes and a set of work-unit keys, it senses graded health via
bounded gossip, maintains a deterministic owner map, grants time-bounded **fenced leases** so
that **exactly one** node acts on each key, and — when a node fails — re-homes only the dead
node's `O(K/N)` share and resumes it from a sealed log under a fresh fence.

This repository is the **specification, not the implementation**. An implementation *pins to*
this spec and is diffed against its reference oracle. You plug a domain in through a tiny
adapter (four things: a work-unit key, state externalize/replay, a side-effecting action +
its idempotency key, and a health probe); everything hard — *who is alive, who owns what, who
may act, who resumes the dead* — is solved once, below that line.

## Why it exists

Any system that is "a set of work-units, each needing exactly-one healthy owner, that must
survive owner death without double-firing" has the same core. That core keeps reappearing
(Erlang/OTP supervisors, virtual actors, durable execution, SWIM membership). mesh-conductor
specifies a minimal version of it and **proves the two invariants that actually matter** with
TLA+ before a line of implementation is written.

## The two headline safety invariants

- **`AtMostOneLease`** — no two distinct nodes ever hold a valid, unexpired lease on the same
  key (no split-brain double-execution).
- **`NoOrphan`** — a key whose owner has crashed is re-leased within a bounded time after its
  lease provably expires (no stranded work).

Supporting invariants: `FenceMonotone` (stale fence tokens are never accepted), `EpochMonotone`
(a lower incarnation never overrides a higher — no zombie resurrection), `OwnerAgrees`
(deterministic ownership at a membership epoch), `ActNeedsLease` (a side-effecting action
requires a valid lease).

The correctness margin is locked, not guessed: `lease_ttl > max_detection_latency + clock_skew`,
derived to an exact rational in `requirements/calc.lock.json`, so a dead owner's lease cannot be
re-granted before it is *provably* expired.

## Design — the contracts

| Concern | RFC | Primitive |
|---|---|---|
| Membership / health / incarnation | [0001](docs/rfcs/RFC-0001-membership-gossip.md) | SWIM-style gossip — O(1) per node, O(N) msgs/round, O(log N) detection |
| Ownership / routing | [0002](docs/rfcs/RFC-0002-rendezvous-ownership.md) | Rendezvous (HRW) hashing — deterministic owner, only O(K/N) keys move on failure |
| Exactly-one-actor | [0003](docs/rfcs/RFC-0003-lease-fence.md) | Time-bounded lease + monotonic fence token |
| Seamless failover | [0004](docs/rfcs/RFC-0004-state-handoff.md) | Sealed checkpoint + replayable log; idempotent actions |
| The authority (CAP choice) | [0005](docs/rfcs/RFC-0005-quorum-cap.md) | CP quorum lease — minority partition goes unavailable rather than double-grant |
| Verification | [0006](docs/rfcs/RFC-0006-reference-oracle.md) | Executable reference oracle, diffed against the TLA+ model |

## Gates (spec-first, proven before implementation)

`python3 tools/check.py` runs S1–S5; `python3 tools/mutations.py` runs S6; `make check` runs all.

- **S1 schemas** — every object closed, every leaf bounded; `fixtures/good` validate, `fixtures/bad` rejected.
- **S2 traceability** — PRD ↔ `requirements/mcon.yaml` ↔ `gates.yaml` ↔ RFCs ↔ `EVAL`, verbatim.
- **S3 reference-oracle DST** — a seeded, partition-injecting simulator mirrors the TLA+ model over
  hundreds of seeds and adversarial event orderings, asserting the safety conjuncts and requiring
  the interesting states (failover, partition, fence-bump) to actually be reached (non-vacuity).
- **S4 locked numbers** — margins derived exactly via `agent-calc`; never hand-edited.
- **S5 TLC** — the `tla/models.yaml` matrix: the clean model **passes**; each *bug* config
  **violates** one named invariant (proving it has teeth); each *witness* config refutes a
  `No<Behavior>` invariant (proving reachability via TLC's counterexample).
- **S6 mutations** — the gates are run against mutated specs; a mutation a gate accepts is a
  blind gate. 18/18 mutations killed.

## Prerequisites

- Python 3 with `pyyaml` and `jsonschema` (S1–S3).
- `java` + `tla2tools.jar` for S5 (`export TLA_JAR=/path/to/tla2tools.jar`, default `~/.local/lib/tla2tools.jar`).
- [`agent-calc`](https://github.com/copyleftdev/agent-calc) for S4 (exact-rational number locking).

TLC runs are bounded via `tools/tlc_limits.py` (`MCON_TLC_WORKERS`, `MCON_TLC_HEAP`).

## Status

M1 — all gates green. This is a specification; an implementation (and any domain adapter, e.g.
an order-gateway) lives in its own repo and pins to this one. See `plans/` for milestones and
`docs/decisions/` for the decision trail.
