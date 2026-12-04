# mesh-conductor: working guide for agents

Specification for mesh-conductor, a generic self-healing control plane. No implementation here;
implementation repos pin to it and are diffed against `tools/ref/`.

- The PRD is normative: `docs/prd/MCON-PRD-v0.1.md`. Changing or adding a requirement needs a new
  PRD version and an ADR in `docs/decisions/adr/`. `requirements/mcon.yaml` summaries are the
  verbatim PRD text (S2).
- Every schema object is closed and every leaf bounded (S1).
- `tools/ref/conductor.py` is the reference oracle and mirrors `tla/Conductor.tla` action for
  action; an implementation is diffed against it in a seeded simulation.
- Numbers that decide a gate come from agent-calc via `tools/calc.py`; never hand-edit the
  `BEGIN/END GENERATED CALC` blocks or `requirements/calc.lock.json`.
- Every TLC config is listed in `tla/models.yaml` with its expected result and, for bug and witness
  configs, the invariant it must violate.
- A mutation its gate accepts is a blind gate: fix the gate, keep the mutation (S6).
- The two headline safety invariants are `AtMostOneLease` and `NoOrphan`. The margin
  `lease_ttl > max_detection_latency + clock_skew` is a safety boundary, locked by agent-calc, not
  tunable config.
- Heavy jobs stay bounded: TLC through `tools/tlc_limits.py` (2 workers, 2 GB, nice 19). Run
  everything with `/usr/bin/python3`.
