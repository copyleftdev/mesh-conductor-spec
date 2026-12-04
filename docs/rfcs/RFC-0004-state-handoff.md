# RFC-0004: State handoff and idempotency

Status: draft v0.1. Serves MCON-STE-01..03, MCON-ADP-01.

For a successor to resume a key the predecessor owned, the key's state must be externalized, not
held only in the dead node's memory, and replaying it must not double-apply external effects.

## Properties and how each is enforced

| Property | Requirement | Enforced by |
|----------|-------------|-------------|
| State externalized as sealed checkpoint + replayable log | MCON-STE-01 | S3 oracle resume, E3 |
| Actions idempotent under an operation id | MCON-STE-02 | lease schema `op_id` (S1), E3 |
| Resume under a fresh higher fence; no prior-fence action applied | MCON-STE-03 | TLC `FenceMonotone`, S3 |

## The adapter surface (MCON-ADP-01)

The conductor is domain-agnostic. An adapter supplies exactly four things:

1. **Unit-of-work key** — the string the conductor hashes and leases (RFC-0002).
2. **State externalize / replay** — seal a checkpoint and a replayable log; rebuild state on a
   successor from them.
3. **Side-effecting action + idempotency key** — the thing done under the lease, tagged with an
   `op_id` so replay is a no-op if it already happened.
4. **Health probe** — the signal the gossip layer reads (RFC-0001).

The **Kalshi order-gateway** is the first intended adapter: the key is a market, the action is an
order placement carrying the fence as the idempotency key, so a stale gateway's late order is
rejected downstream. It is specified here only as the motivating adapter; it is built in its own
repo, pinned to this spec.

## Why idempotency by op-id and not dedup windows

A sealed log is replayed in full on resume. If an action already took effect (the predecessor
flushed it before dying), replay under the same `op_id` must be a no-op. A time-window dedup would
either drop real retries or re-apply after the window; an explicit `op_id` is exact and survives
arbitrary hand-off delay. The fence token (RFC-0003) and the `op_id` compose: the fence rejects a
stale actor, the `op_id` rejects a duplicate effect from the legitimate one.
