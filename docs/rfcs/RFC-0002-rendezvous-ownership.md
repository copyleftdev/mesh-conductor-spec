# RFC-0002: Deterministic ownership (rendezvous / HRW hashing)

Status: draft v0.1. Serves MCON-RTE-01..03.

The owner of a key is chosen by rendezvous (highest-random-weight) hashing: over the current
healthy set H, `owner(key) = argmax_{n in H} hash(key, n)`, ties broken by node id. Every node that
agrees on H computes the same owner for every key, with no coordination round.

## Properties and how each is enforced

| Property | Requirement | Enforced by |
|----------|-------------|-------------|
| Same (key, healthy set) -> same owner on every node | MCON-RTE-01 | TLC `OwnerAgrees`, S3 determinism |
| Only O(K/N) keys move when a node fails or recovers | MCON-RTE-02 | S3 churn count, E1 |
| Ownership is a pure function, no state, no round | MCON-RTE-03 | S3 `owner()` purity |

## Why rendezvous and not a hash ring

A failure removes one node from H. Under HRW only the keys whose top-ranked node was the failed
node move, and each moves to its next-ranked node: exactly the dead node's O(K/N) share, with no
cascade. A classic modulo ring reshuffles nearly everything on a membership change; consistent
hashing with virtual nodes bounds the churn but needs ring state. HRW needs only the current
healthy set, which the gossip layer already provides deterministically (RFC-0001).

`tla/Conductor.tla` defines `Score`, `Beats` and `Owner`; `tools/ref/conductor.py` reproduces the
same `score`/`beats`/`owner` so an implementation can be diffed against it.
