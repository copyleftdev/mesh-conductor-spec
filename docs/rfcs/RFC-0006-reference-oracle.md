# RFC-0006: Reference oracle, records, and determinism

Status: draft v0.1. Serves MCON-OPS-01, MCON-OBS-01, MCON-EVL-02.

The spec ships an executable reference oracle (`tools/ref/`) that mirrors `tla/Conductor.tla`. An
implementation that pins to this spec is diffed against it in a seeded simulation; the oracle is
the arbiter of correct behaviour at the step level, where TLC proves the invariants exhaustively on
a small model.

## Properties and how each is enforced

| Property | Requirement | Enforced by |
|----------|-------------|-------------|
| Config is closed and bounded | MCON-OPS-01 | S1 schema + fixtures |
| Lease and membership records conform to their schemas | MCON-OBS-01 | S1 schema + fixtures |
| Oracle mirrors the TLA+ model, driven over seeds with faults | MCON-EVL-02 | S3 |

## Determinism

Every seeded run is reproducible: the oracle's own transitions are pure, and the S3 driver draws
all randomness from a SplitMix64 PRNG (`tools/ref/prng.py`) seeded per run, so two runs of the same
seed produce byte-identical snapshot sequences. This is the property an implementation must match:
same seed, same event schedule, same owner map and lease ledger.

## What S3 checks

- **Determinism:** two runs of each seed agree on every snapshot.
- **Safety under fuzzing:** thousands of random event sequences, each asserting `AtMostOneLease`,
  `NoOrphan`, `FenceMonotone` and `EpochMonotone` after every step, with injected partitions and
  crash schedules.
- **Adversarial replay:** hand-picked event orderings (`fixtures/adversarial-events.json`) run
  without crashing and deterministically.
- **Non-vacuity floors:** failover, a partition, and a fence bump must each actually occur at least
  a floor number of times, or the gate fails (a spec that never exercises its own hazards is
  vacuous).
