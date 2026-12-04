# RFC-0003: Leases and fence tokens

Status: draft v0.1. Serves MCON-LSE-01..06, MCON-EVL-01.

The owner of a key acts only while it holds a time-bounded lease carrying a monotonic fence token.
The lease bounds who may act (exactly one node) and the fence bounds which actions a downstream
accepts (only the newest).

## Properties and how each is enforced

| Property | Requirement | Enforced by |
|----------|-------------|-------------|
| Act only under a valid lease; at most one holder per key | MCON-LSE-01 | TLC `AtMostOneLease`, `ActNeedsLease` |
| Per-key fence strictly increases, never repeats | MCON-LSE-02 | TLC `FenceMonotone` |
| Every action carries its fence; downstream rejects a stale one | MCON-LSE-03 | TLC `FenceMonotone` + `stalefenceaccepted` bug |
| Lease is time-bounded; holder self-expires | MCON-LSE-04 | TLC lease expiry |
| lease_ttl > detection latency + clock skew | MCON-LSE-05 | S4 locked margin |
| A dead owner's key is re-homed within a bound | MCON-LSE-06 | TLC `NoOrphan` |

## The safety margin (locked, agent-calc)

A dead owner's lease must be PROVABLY expired before the key is re-granted, otherwise two nodes
could act at once during the hand-off. So the lease term must exceed the worst-case time to detect
the failure plus the clock skew between the dead owner and the new owner:

    max_detection_latency = gossip_period * suspicion_rounds
    lease_ttl_floor       = max_detection_latency + clock_skew + 1   (strictly greater)

With the bounded inputs in `tools/calc.py`:

<!-- BEGIN GENERATED CALC lease -->
| quantity | value |
|----------|-------|
| gossip_period_ms | 200 |
| suspicion_rounds | 5 |
| clock_skew_ms | 150 |
| max_detection_latency_ms | 1000 |
| lease_ttl_floor_ms | 1151 |
| rehome_bound_ms | 400 |
<!-- END GENERATED CALC lease -->

`tla/Conductor.tla` enforces the consequence directly: `Acquire` re-grants a key only once the
prior lease has expired (`clock >= lease[k].expiry`), and `Tick` may not advance past a dead
owner's re-home deadline (`expiry + rehome_bound`) without a re-home, so `NoOrphan` holds in the
clean model while the `expirenoresume` bug lets the clock march past and TLC refutes it.
