# Changelog

All notable changes to this specification are documented here. Requirement changes are made
by issuing a new PRD version under `docs/prd/` with a matching ADR under
`docs/decisions/adr/`, never by editing a shipped requirement line.

## [0.1.0] — 2026-12-03 — M1

First public specification milestone.

### Added
- **PRD v0.1** (`docs/prd/MCON-PRD-v0.1.md`): 25 `MCON-*` requirements across membership
  (MBR), routing/ownership (RTE), lease/fence (LSE), state-handoff/idempotency (STE),
  quorum/CAP (QRM), plus adapter, ops, observability, and eval families.
- **RFCs 0001–0006**: membership & gossip, rendezvous (HRW) ownership, lease & fence,
  state handoff & idempotency, quorum & CAP, reference oracle.
- **TLA+ model** (`tla/Conductor.tla`, `tla/MCConductor.tla`) with headline safety
  invariants `AtMostOneLease` and `NoOrphan`, plus `FenceMonotone`, `EpochMonotone`,
  `OwnerAgrees`, `ActNeedsLease`.
- **TLC gate matrix** (`tla/models.yaml`, 9 configs): clean model (pass), 5 bug configs
  (each violates one named invariant — proving it has teeth), 3 witness configs (refute
  a `No<Behavior>` invariant — proving the behavior is reachable).
- **Gates S1–S6** (`tools/check.py`, `tools/mutations.py`): closed+bounded schemas,
  full PRD↔requirements↔RFC↔gate traceability, seeded partition-injecting reference-oracle
  DST, agent-calc-locked numbers, TLC, and a mutation meta-gate. All green; 18/18 mutations
  killed.
- **Locked numbers** (`requirements/calc.lock.json`): `lease_ttl` floor derived exactly from
  `max_detection_latency + clock_skew` (1151 ms for the reference parameters); quorum
  `⌊N/2⌋+1`.

### Known modeling notes
- **F-001**: the orphan deadline must be measured from `max(lease-expiry, owner-failure-time)`
  via a `downAt` tracker; measuring from lease expiry alone falsely trips `NoOrphan` for a
  lease that lapsed while its owner was still healthy. See `docs/decisions/FINDINGS.md`.
