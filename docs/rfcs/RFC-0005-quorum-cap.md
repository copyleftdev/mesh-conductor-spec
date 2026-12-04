# RFC-0005: Quorum and the CAP choice

Status: draft v0.1. Serves MCON-QRM-01..04, MCON-EVL-01.

Lease authority is CP (consistent under partition, not available). A lease is granted only by a
side that holds a quorum; a minority partition goes unavailable for its keys rather than risk a
second owner.

## Properties and how each is enforced

| Property | Requirement | Enforced by |
|----------|-------------|-------------|
| Grant needs quorum floor(N/2)+1; minority never double-grants | MCON-QRM-01 | TLC `AtMostOneLease` + `partitiontwoowners` bug |
| Minority stalls rather than double-grant | MCON-QRM-02 | TLC `NoMinorityStall` witness |
| On heal, minority adopts majority epoch/lease | MCON-QRM-03 | S3 oracle heal |
| Quorum = floor(N/2)+1 for cluster size N | MCON-QRM-04 | S4 locked |

## Why CP

Two owners acting on one key is the failure the whole system exists to prevent, so when the network
splits we choose consistency over availability: the minority stops. `tla/Conductor.tla` models a
partition as a `minority` set with no quorum; its `MinorityGrant` is disabled in the clean model
(the `MinorityStall` witness shows it correctly going unavailable), and the `partitiontwoowners`
bug drops the quorum check so the minority grants a second lease — TLC then refutes `AtMostOneLease`.

## The quorum (locked, agent-calc)

<!-- BEGIN GENERATED CALC quorum -->
| quantity | value |
|----------|-------|
| quorum_n3 | 2 |
| quorum_n5 | 3 |
| quorum_n7 | 4 |
<!-- END GENERATED CALC quorum -->

The TLC model runs N = 3 (quorum 2): a single-node minority has no quorum and must stall.
