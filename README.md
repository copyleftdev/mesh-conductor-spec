# mesh-conductor-spec

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![spec only](https://img.shields.io/badge/spec%20only-no%20code%20to%20run-informational)](docs/prd/MCON-PRD-v0.1.md)
[![checked with TLA+](https://img.shields.io/badge/checked%20with-TLA%2B-success)](tla/models.yaml)

Keeping important work running when a computer dies, without ever letting two computers do the same job at once.

## What this solves

Some jobs can't stop, and can't be done twice: placing a trade, charging a card, updating the one record everyone trusts. If the machine handling that job crashes at 3am, something has to take over fast. The catch is the handoff. For a moment the old machine and its replacement can both think they're in charge, and that is where the quiet disasters come from: a double charge, a duplicate order, a record that two machines overwrite at the same time.

mesh-conductor is a design for doing that handoff safely. One machine owns each job at a time. If it dies, another takes over within a known, bounded time and resumes from where it left off. Two machines are never both in charge of the same job, even when the network splits in half and neither side can see the other.

This repo is the design, not the program. It is written and checked with a formal method (TLA+) and a simulator, so the safety promises are proven before anyone writes the real code. The actual implementation lives in its own repo and has to obey this spec.

## The two promises

Everything here exists to keep two things true, even while machines crash mid-job and the network misbehaves:

- **One owner at a time.** A job is never run by two machines at once. (In the model: `AtMostOneLease`.)
- **Nothing gets stranded.** When a machine dies, another picks up its jobs within a bounded time. (In the model: `NoOrphan`.)

The margin behind the second promise is worked out exactly, not guessed: a dead machine's claim on a job always expires before anyone else is allowed to take it, by a provable gap.

## How it works

You hand the system any kind of work through a small adapter: what a job is, how to save and resume its state, the action it performs plus an id that makes a repeat harmless, and a health check. From there it handles the hard parts the same way for every use case.

| The hard part | How it's handled |
|---|---|
| Notice a machine is sick or gone | lightweight gossip between machines ([RFC 0001](docs/rfcs/RFC-0001-membership-gossip.md)) |
| Decide who owns each job | a shared formula every machine agrees on, so only one owner's share moves when one dies ([RFC 0002](docs/rfcs/RFC-0002-rendezvous-ownership.md)) |
| Make sure only the owner acts | a time-limited claim with a one-way counter, so a stale machine's late action bounces ([RFC 0003](docs/rfcs/RFC-0003-lease-fence.md)) |
| Resume cleanly after a crash | saved checkpoints plus actions that are safe to repeat ([RFC 0004](docs/rfcs/RFC-0004-state-handoff.md)) |
| Decide who's in charge when the network splits | the minority side stops rather than risk two owners ([RFC 0005](docs/rfcs/RFC-0005-quorum-cap.md)) |
| Prove the design is right | an executable model the real code is checked against ([RFC 0006](docs/rfcs/RFC-0006-reference-oracle.md)) |

The spec stays general on purpose. The same core fits a trading order-gateway, a web request router, a crawler, a job queue, or a fleet of sensors. You only write the small adapter.

## How it's checked

Nothing enters the spec until it passes a test written before it. `python3 tools/check.py` runs the gates; `make check` runs everything.

- **S1** — every data shape is closed and bounded, with examples that must pass and examples that must fail.
- **S2** — every requirement traces to the design doc, an RFC, and a gate, word for word.
- **S3** — a simulator runs the model over hundreds of random runs with machines crashing and the network splitting, and checks the promises hold. It also has to actually reach the dangerous situations, so the test can't pass by accident.
- **S4** — the numbers that matter are computed exactly, never typed by hand.
- **S5** — the TLA+ model is machine-checked. The honest model passes; deliberately broken versions each fail on the exact promise they break, so the checks have teeth; and a few runs prove the good behaviors can actually happen.
- **S6** — the gates themselves are tested against sabotaged copies of the spec. A gate that misses its sabotage is a blind gate, and gets fixed.

## Status

M1, all gates green. This is a specification. The implementation and any specific adapter live in their own repos and pin to this one. See `plans/` for where it's going and `docs/decisions/` for why it's built this way.

## Running the checks yourself

- Python 3 with `pyyaml` and `jsonschema` (S1–S3)
- `java` and `tla2tools.jar` for the model check (`export TLA_JAR=/path/to/tla2tools.jar`)
- [`agent-calc`](https://github.com/copyleftdev/agent-calc) for the exact numbers (S4)
