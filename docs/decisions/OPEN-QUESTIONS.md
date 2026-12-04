# Open questions

- **OQ-01** Working name `mesh-conductor`; confirm before the implementation repo is created.
- **OQ-02** Suspicion rounds and gossip period are illustrative bounded inputs in `tools/calc.py`;
  pin the production values from a measured deployment before M2.
- **OQ-03** Rehome bound is set to two gossip rounds; confirm this covers checkpoint load time for
  the first adapter.
- **OQ-04** Clock skew assumption (150 ms) presumes NTP-class sync; revisit for geo-distributed
  clusters.
- **OQ-05** Recovery/rejoin of a failed node is abstracted in the TLA+ model (single failure, no
  restart) to keep TLC bounded; the reference oracle allows richer schedules. Decide whether rejoin
  needs its own invariant before M2.
