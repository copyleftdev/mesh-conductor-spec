# Evaluation protocol (pre-registered)

Status: v0.1, 2026-12-03. Serves MCON-EVL-01, MCON-EVL-02, and the measured claims E1-E3 that the
M2 reference implementation must pass. Spec gates S1-S5 are proven here (M1); eval gates E1-E3 are
measured against the implementation (M2+).

## Spec gates (M1, this repo)

`python3 tools/check.py` runs S1-S5 and `tools/mutations.py` runs S6. S5 is the TLA+ matrix in
`tla/models.yaml`: the clean model passes, each bug config violates its named safety invariant, and
each witness config violates a `No<Behavior>` invariant (the counterexample is the reachability
witness). S4 locks `lease_ttl_floor` and the quorum via agent-calc.

## Eval gates (M2+, measured against the reference implementation)

An implementation pinned to this spec is diffed against `tools/ref/` and must additionally pass:

| Gate | Claim | Rule |
|------|-------|------|
| E1 | Minimal churn | On a single node failure or recovery in an N-node, K-key cluster, the measured fraction of keys that change owner is within 10% of K/N over >= 1000 seeded membership changes (MCON-RTE-02) |
| E2 | Bounded re-home | A crashed owner's keys are re-leased within rehome_bound_ms of lease expiry in >= 999 of 1000 injected crashes, and never before expiry (MCON-LSE-06, MCON-LSE-05) |
| E3 | Idempotent resume | Replaying a sealed log on a successor produces zero duplicate external effects over >= 1000 seeded hand-offs, verified by op-id (MCON-STE-01, MCON-STE-02) |

## Locked numbers (agent-calc)

The lease margin and quorum are computed and locked by `tools/calc.py`; the rendered tables live in
`docs/rfcs/RFC-0003-lease-fence.md` and `docs/rfcs/RFC-0005-quorum-cap.md`. The gate tooling fails
on any drift (MCON-EVL-01).

## Not claimed until measured

E1-E3 thresholds are fixed before the implementation exists. Changing one after data is collected
needs an ADR that says so.
