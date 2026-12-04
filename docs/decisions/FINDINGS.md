# Findings

Modelling notes surfaced while writing `tla/Conductor.tla` and the reference oracle.

- **F-001 orphan clock.** A first cut defined a key as orphaned when its owner is down and the clock
  is past `lease.expiry + rehome_bound`. TLC refuted the clean model: a lease that merely lapsed
  while its owner stayed healthy became a spurious orphan the moment that node later failed. Fix:
  measure the re-home deadline from the LATER of the lease expiry and the owner's failure time
  (`downAt`), so an idle expired lease is not an orphan. Both `Conductor.tla` and
  `tools/ref/conductor.py` carry the corrected `OrphanDeadline`.

- **F-002 no-deadlock stutter.** The bounded clock plus the NoOrphan Tick-gate can reach a state
  where `Tick` is blocked; a universal `UNCHANGED vars` stutter disjunct keeps TLC from reporting a
  spurious deadlock without adding reachable states.

- **F-003 orphan bug must violate, not deadlock.** Putting the bug escape in the re-home action
  would make the `expirenoresume` config deadlock instead of violating `NoOrphan`. The escape lives
  in the `Tick` gate: the clean conductor refuses to advance past a re-home deadline, the buggy one
  marches on, so TLC finds a genuine `NoOrphan` counterexample.
