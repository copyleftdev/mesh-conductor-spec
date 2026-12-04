# ADR 0001: CP lease authority and the fenced-lease safety model (PRD v0.1)

Status: accepted, 2026-12-03.

## Context

mesh-conductor must guarantee exactly one actor per work-unit key across node failures and network
partitions, with no human in the loop. The motivating first adapter is a trading order-gateway where
two nodes acting on one market would place conflicting orders.

## Decision

- **CP, not AP.** Lease authority requires a quorum of floor(N/2)+1. A minority partition goes
  unavailable for its keys rather than grant a second lease. Double-acting is the one failure the
  system exists to prevent, so consistency wins over availability.
- **Fenced, time-bounded leases.** One lease per key, carrying a strictly monotonic per-key fence.
  A side-effecting action carries its fence; a downstream rejects any fence not strictly greater
  than the highest applied. Leases self-expire, so a dead owner stops acting with no message.
- **The TTL margin is a safety boundary, not tunable config.** `lease_ttl` must exceed
  `max_detection_latency + clock_skew`, locked by agent-calc, so a dead owner's lease is provably
  expired before the key is re-granted.
- **Deterministic HRW ownership.** The owner map is a pure function of (key, healthy set); only the
  dead node's O(K/N) share moves on a failure.

## Consequences

- `tla/Conductor.tla` carries the two headline invariants `AtMostOneLease` and `NoOrphan` plus
  `FenceMonotone`, `EpochMonotone`, `OwnerAgrees`, `ActNeedsLease`, each with a must-violate bug
  config, and witnesses that failover, a partition stall and a fence bump are reachable.
- Modelling found F-001 (see FINDINGS): a lease that lapses while its owner is still healthy must
  not be counted as an orphan the instant that node later fails — the re-home deadline is measured
  from the later of lease expiry and the owner's failure time.
