-------------------------- MODULE Conductor --------------------------
(* mesh-conductor: a generic, domain-agnostic self-healing control plane.    *)
(* RFC-0001..RFC-0005. N nodes act on K work-unit keys.                       *)
(*                                                                            *)
(*   MBR  graded health via bounded gossip, incarnation epochs.              *)
(*   RTE  deterministic rendezvous/HRW ownership over the healthy set.       *)
(*   LSE  time-bounded FENCED leases: one actor per key, monotone fence.     *)
(*   STE  sealed-log resume + idempotency (abstracted to the fenced act).    *)
(*   QRM  CP lease authority: a minority partition goes unavailable rather   *)
(*        than double-grant.                                                  *)
(*                                                                            *)
(* The model is small and bounded (3 nodes, 2 keys, bounded clock) so TLC    *)
(* finishes under tools/tlc_limits.py. BUG selects ONE planted defect for    *)
(* the must-violate configurations; "none" is the clean model.               *)
EXTENDS Integers, FiniteSets

CONSTANTS Nodes,        \* set of node ids (model values are naturals: HRW needs arithmetic)
          Keys,         \* set of work-unit keys (naturals)
          MaxTick,      \* bounded logical clock ceiling
          LeaseTTL,     \* lease lifetime in ticks
          RehomeBound,  \* ticks allowed after expiry before a dead owner's key is an orphan
          MaxFence,     \* per-key fence ceiling (keeps the state space finite)
          MaxIncarn,    \* incarnation-epoch ceiling
          Quorum,       \* floor(N/2)+1 (QRM); set in the .cfg
          BUG,          \* "none" | planted-defect selector
          None          \* the absent-holder sentinel

MaxExp  == MaxTick + LeaseTTL
NoLease == [holder |-> None, fence |-> 0, expiry |-> 0]

VARIABLES
    clock,            \* 0..MaxTick, the bounded logical clock
    up,               \* SUBSET Nodes: members believed alive (MBR)
    minority,         \* SUBSET up: nodes cut into the minority partition ({} = no split)
    lease,            \* [Keys -> LeaseRec] the authoritative (majority-side) lease
    shadow,           \* [Keys -> LeaseRec] a second concurrent lease (only a partition can make one)
    fence,            \* [Keys -> 0..MaxFence] highest fence granted (monotone by construction)
    applied,          \* [Keys -> 0..MaxFence] highest fence a downstream has accepted
    accIncarn,        \* [Nodes -> 0..MaxIncarn] highest incarnation accepted per node
    downAt,           \* [Nodes -> Int] clock at which a node failed, or -1 while it is up
    \* ghost witnesses / violation flags (write-only, drive invariants & reachability)
    failover,         \* a key was re-homed to a different node
    fenceViol,        \* a stale (<= applied) fence was accepted
    epochViol,        \* a lower incarnation overrode a higher
    actViol,          \* a side-effecting act ran without a valid lease
    ownerViol,        \* a lease was granted to a non-owner
    minorityStalled   \* a minority node refused to grant for lack of quorum (CP)

vars == <<clock, up, minority, lease, shadow, fence, applied, accIncarn, downAt,
          failover, fenceViol, epochViol, actViol, ownerViol, minorityStalled>>

------------------------------------------------------------------------------
\* RTE: rendezvous / highest-random-weight ownership.
\* A fixed deterministic pseudo-hash over (key, node); ties broken by node id,
\* so Owner is a total function of (key, healthy set) -> the same node everywhere.
Score(k, n) == (k * 1327 + n * 2017) % 101
Beats(k, n, m) == \/ Score(k, n) > Score(k, m)
                  \/ (Score(k, n) = Score(k, m) /\ n > m)
Owner(k, H) == CHOOSE n \in H : \A m \in H \ {n} : Beats(k, n, m)

Healthy == up \ minority           \* the quorum-side reachable healthy set
MajSize == Cardinality(Healthy)

\* QRM: a side may grant only if it holds quorum.
HasQuorum(n) == IF n \in minority THEN Cardinality(minority) >= Quorum
                ELSE MajSize >= Quorum

ValidP(k) == lease[k].holder  # None /\ clock < lease[k].expiry
ValidS(k) == shadow[k].holder # None /\ clock < shadow[k].expiry
LiveP(k)  == ValidP(k) /\ lease[k].holder \in up

\* NoOrphan deadline: once a dead owner's lease has provably expired (TTL margin,
\* S4) the key must be re-homed within RehomeBound. The clock is measured from the
\* later of the lease expiry and the owner's failure, so a lease that merely lapsed
\* while its owner was healthy is not an orphan.
OrphanDeadline(k) ==
    LET h == lease[k].holder
    IN (IF lease[k].expiry > downAt[h] THEN lease[k].expiry ELSE downAt[h]) + RehomeBound
Overdue(k, c) == /\ lease[k].holder # None
                 /\ lease[k].holder \notin up
                 /\ c > OrphanDeadline(k)

------------------------------------------------------------------------------
TypeOK ==
    /\ clock \in 0..MaxTick
    /\ up \subseteq Nodes
    /\ minority \subseteq up
    /\ lease  \in [Keys -> [holder: Nodes \cup {None}, fence: 0..MaxFence, expiry: 0..MaxExp]]
    /\ shadow \in [Keys -> [holder: Nodes \cup {None}, fence: 0..MaxFence, expiry: 0..MaxExp]]
    /\ fence   \in [Keys -> 0..MaxFence]
    /\ applied \in [Keys -> 0..MaxFence]
    /\ accIncarn \in [Nodes -> 0..MaxIncarn]
    /\ downAt \in [Nodes -> -1..MaxTick]
    /\ failover \in BOOLEAN /\ fenceViol \in BOOLEAN /\ epochViol \in BOOLEAN
    /\ actViol  \in BOOLEAN /\ ownerViol \in BOOLEAN /\ minorityStalled \in BOOLEAN

Init ==
    /\ clock = 0
    /\ up = Nodes
    /\ minority = {}
    /\ lease  = [k \in Keys |-> NoLease]
    /\ shadow = [k \in Keys |-> NoLease]
    /\ fence   = [k \in Keys |-> 0]
    /\ applied = [k \in Keys |-> 0]
    /\ accIncarn = [n \in Nodes |-> 0]
    /\ downAt = [n \in Nodes |-> -1]
    /\ failover = FALSE /\ fenceViol = FALSE /\ epochViol = FALSE
    /\ actViol  = FALSE /\ ownerViol = FALSE /\ minorityStalled = FALSE

------------------------------------------------------------------------------
\* LSE: the deterministic owner grants itself a fresh fenced lease, but only
\* after any prior lease has provably expired (the S4 TTL margin). This is the
\* only way the authoritative lease changes, so AtMostOneLease holds for it.
Acquire(n, k) ==
    /\ n \in Healthy
    /\ HasQuorum(n)
    /\ fence[k] < MaxFence
    /\ (lease[k].holder = None \/ clock >= lease[k].expiry)
    /\ n = Owner(k, Healthy)
    /\ ownerViol' = (ownerViol \/ n # Owner(k, Healthy))
    /\ failover'  = (failover  \/ (lease[k].holder # None /\ lease[k].holder # n))
    /\ fence' = [fence EXCEPT ![k] = fence[k] + 1]
    /\ lease' = [lease EXCEPT ![k] =
                   [holder |-> n, fence |-> fence[k] + 1, expiry |-> clock + LeaseTTL]]
    /\ UNCHANGED <<clock, up, minority, shadow, applied, accIncarn, downAt,
                   fenceViol, epochViol, actViol, minorityStalled>>

\* QRM teeth: a minority node, cut off from the majority's valid lease, tries to
\* re-grant to its own side's owner. Correct CP refuses it (no quorum); the
\* partition bug lets it through, creating two valid leases on one key.
MinorityGrant(n, k) ==
    /\ minority # {}
    /\ n \in minority
    /\ fence[k] < MaxFence
    /\ ValidP(k) /\ lease[k].holder \notin minority
    /\ n = Owner(k, minority)
    /\ (HasQuorum(n) \/ BUG = "partitiontwoowners")
    /\ shadow' = [shadow EXCEPT ![k] =
                    [holder |-> n, fence |-> fence[k] + 1, expiry |-> clock + LeaseTTL]]
    /\ fence'  = [fence EXCEPT ![k] = fence[k] + 1]
    /\ UNCHANGED <<clock, up, minority, lease, applied, accIncarn, downAt,
                   failover, fenceViol, epochViol, actViol, ownerViol, minorityStalled>>

\* QRM witness: the minority side correctly stalls (goes unavailable) instead of
\* granting, because it cannot reach quorum.
MinorityStall(n, k) ==
    /\ minority # {}
    /\ n \in minority
    /\ ~HasQuorum(n)
    /\ ValidP(k) /\ lease[k].holder \notin minority
    /\ minorityStalled' = TRUE
    /\ UNCHANGED <<clock, up, minority, lease, shadow, fence, applied, accIncarn, downAt,
                   failover, fenceViol, epochViol, actViol, ownerViol>>

\* LSE/STE: a side-effecting action must run under a valid lease held by the actor.
HoldsValid(n, k) == lease[k].holder = n /\ clock < lease[k].expiry
Act(n, k) ==
    /\ (HoldsValid(n, k) \/ BUG = "actwithoutlease")
    /\ actViol' = (actViol \/ ~HoldsValid(n, k))
    /\ UNCHANGED <<clock, up, minority, lease, shadow, fence, applied, accIncarn, downAt,
                   failover, fenceViol, epochViol, ownerViol, minorityStalled>>

\* LSE: a (possibly delayed) fenced action reaches a downstream carrying fence f.
\* The downstream accepts only a fence strictly greater than what it has applied;
\* the stale-fence bug accepts an old one, breaking monotonicity.
Apply(k, f) ==
    /\ f \in 1..fence[k]
    /\ (f > applied[k] \/ BUG = "stalefenceaccepted")
    /\ fenceViol' = (fenceViol \/ f <= applied[k])
    /\ applied' = [applied EXCEPT ![k] = f]
    /\ UNCHANGED <<clock, up, minority, lease, shadow, fence, accIncarn, downAt,
                   failover, epochViol, actViol, ownerViol, minorityStalled>>

\* MBR: a gossip update carries an incarnation i for node n. A higher incarnation
\* is accepted; a lower one is stale and must be ignored (no zombie resurrection).
DeliverGossip(n, i) ==
    /\ i \in 0..MaxIncarn
    /\ (i > accIncarn[n] \/ BUG = "epochresurrect")
    /\ epochViol' = (epochViol \/ i < accIncarn[n])
    /\ accIncarn' = [accIncarn EXCEPT ![n] = i]
    /\ UNCHANGED <<clock, up, minority, lease, shadow, fence, applied, downAt,
                   failover, fenceViol, actViol, ownerViol, minorityStalled>>

\* MBR: a node fails. The spec keeps a majority alive so a healthy owner always
\* exists to re-home an orphaned key (otherwise NoOrphan is unachievable, not a bug).
Fail(n) ==
    /\ n \in Healthy
    /\ Cardinality(up \ {n}) >= Quorum
    /\ up' = up \ {n}
    /\ minority' = minority \ {n}
    /\ downAt' = [downAt EXCEPT ![n] = clock]
    /\ UNCHANGED <<clock, lease, shadow, fence, applied, accIncarn,
                   failover, fenceViol, epochViol, actViol, ownerViol, minorityStalled>>

Partition(m) ==
    /\ minority = {}
    /\ m \in up
    /\ Cardinality(up) > 1
    /\ minority' = {m}
    /\ UNCHANGED <<clock, up, lease, shadow, fence, applied, accIncarn, downAt,
                   failover, fenceViol, epochViol, actViol, ownerViol, minorityStalled>>

Heal ==
    /\ minority # {}
    /\ minority' = {}
    /\ UNCHANGED <<clock, up, lease, shadow, fence, applied, accIncarn, downAt,
                   failover, fenceViol, epochViol, actViol, ownerViol, minorityStalled>>

\* The clock may not advance past any key's re-home deadline while that key is an
\* orphan: the clean conductor is forced to re-home first. The expire-noresume bug
\* lets time march on, so a dead owner's key stays orphaned past its bound.
Tick ==
    /\ clock < MaxTick
    /\ (BUG = "expirenoresume" \/ \A k \in Keys : ~Overdue(k, clock + 1))
    /\ clock' = clock + 1
    /\ UNCHANGED <<up, minority, lease, shadow, fence, applied, accIncarn, downAt,
                   failover, fenceViol, epochViol, actViol, ownerViol, minorityStalled>>

Next ==
    \/ Tick
    \/ \E n \in Nodes, k \in Keys : Acquire(n, k)
    \/ \E n \in Nodes, k \in Keys : MinorityGrant(n, k)
    \/ \E n \in Nodes, k \in Keys : MinorityStall(n, k)
    \/ \E n \in Nodes, k \in Keys : Act(n, k)
    \/ \E k \in Keys, f \in 1..MaxFence : Apply(k, f)
    \/ \E n \in Nodes, i \in 0..MaxIncarn : DeliverGossip(n, i)
    \/ \E n \in Nodes : Fail(n)
    \/ \E m \in Nodes : Partition(m)
    \/ Heal
    \/ UNCHANGED vars            \* stutter: deadlock-free, adds no reachable states

Spec == Init /\ [][Next]_vars

------------------------------------------------------------------------------
\* Headline safety invariants (the two that matter).
\* AtMostOneLease: no two DISTINCT nodes hold a valid unexpired lease on one key.
AtMostOneLease == \A k \in Keys : (ValidP(k) /\ ValidS(k)) => lease[k].holder = shadow[k].holder
\* NoOrphan: a key whose owner died is re-homed within RehomeBound of lease expiry.
NoOrphan == \A k \in Keys : ~Overdue(k, clock)

\* Supporting safety invariants.
FenceMonotone == ~fenceViol       \* a stale fence is never accepted; fences only rise
EpochMonotone == ~epochViol       \* a lower incarnation never overrides a higher
ActNeedsLease == ~actViol         \* a side-effecting action requires a valid lease
OwnerAgrees   == ~ownerViol       \* only the deterministic HRW owner is ever granted a lease

Safety ==
    /\ TypeOK
    /\ AtMostOneLease
    /\ NoOrphan
    /\ FenceMonotone
    /\ EpochMonotone
    /\ ActNeedsLease
    /\ OwnerAgrees

------------------------------------------------------------------------------
\* Witnesses: assert No<Behavior> and expect TLC to VIOLATE it, so the
\* counterexample proves the behavior is reachable (non-vacuity).
NoFailover      == ~failover                     \* a key never re-homes to a new node
NoFenceBump     == \A k \in Keys : fence[k] < 2  \* a key's fence never advances past 1
NoMinorityStall == ~minorityStalled              \* a minority never goes unavailable
==============================================================================
