# mesh-conductor-spec

M0/M1 specification for **mesh-conductor**: a generic, domain-agnostic self-healing control plane.
Given N nodes and a set of work-unit keys it senses graded health via bounded gossip, maintains a
deterministic rendezvous (HRW) owner map, grants time-bounded FENCED leases so exactly one node
acts on each key, and on failure re-homes only the dead node's O(K/N) share and resumes it from a
sealed log under a fresh fence. Lease authority is CP. Specification only, no implementation.

- PRD: `docs/prd/MCON-PRD-v0.1.md` (25 `MCON-*` requirements across MBR/RTE/LSE/STE/QRM + adapter/ops/obs/eval)
- RFCs: membership & gossip (0001), rendezvous ownership (0002), leases & fence (0003), state
  handoff & idempotency (0004), quorum & CAP (0005), reference oracle (0006)
- Headline safety invariants: **AtMostOneLease** and **NoOrphan** (+ FenceMonotone, EpochMonotone,
  OwnerAgrees, ActNeedsLease)
- TLA+: `tla/Conductor.tla` with the clean/bug/witness matrix in `tla/models.yaml`
- Reference oracle (the diff target for an implementation): `tools/ref/`
- Evaluation, pre-registered: `plans/EVAL.md`; milestones `plans/M1.md`, `plans/M2.md`
- First intended adapter: the Kalshi order-gateway (built in its own repo, pinned to this spec)

`python3 tools/check.py` runs gates S1-S5. `python3 tools/mutations.py` runs S6. `make check` runs
all of them. Needs python3 with pyyaml + jsonschema, java + tla2tools.jar (`TLA_JAR`), agent-calc.
