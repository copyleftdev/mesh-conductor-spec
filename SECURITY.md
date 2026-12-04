# Security Policy

`mesh-conductor-spec` is a **specification repository**: TLA+ models, JSON schemas, a
reference-oracle simulator, and gate tooling. It contains **no runtime service, no network
listener, no credentials, and no secrets**. There is no deployed attack surface here.

## What a "vulnerability" means in a spec repo

The security-relevant failures for this repo are *specification* failures:

- A safety invariant that does not hold in the TLA+ model but is claimed to
  (`AtMostOneLease`, `NoOrphan`, `FenceMonotone`, `EpochMonotone`, `ActNeedsLease`).
- A gate that passes a mutation it should kill (a "blind gate" — see `tools/mutations.py`).
- A locked number (`requirements/calc.lock.json`) whose margin is unsound
  (e.g. `lease_ttl` not strictly greater than `max_detection_latency + clock_skew`).
- A reference-oracle divergence from the TLA+ model.

Any of these can let an *implementation* that pins to this spec double-execute under a
partition or strand orphaned work — so they are treated as security issues.

## Reporting

Open a GitHub issue with a minimal reproducing config/model, or use GitHub private
vulnerability reporting. Please include the gate (`S1`–`S6`) and the invariant or
requirement ID (`MCON-*`) involved.

## Supported

The latest `main` and the newest PRD version under `docs/prd/` are supported. Older PRD
versions are retained for the audit trail only.
