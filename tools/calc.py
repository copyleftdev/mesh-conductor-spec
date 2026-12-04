"""Locked numbers (MCON-QRM-04, MCON-LSE-05). agent-calc is the arithmetic authority.

    python3 tools/calc.py generate   # ask agent-calc, write requirements/calc.lock.json, render blocks
    python3 tools/calc.py check      # recompute; fail on drift in the lock or the rendered blocks

Each quantity is also computed by an independent Python expression (Fraction); the two must agree
exactly. When they disagree the code is wrong until shown otherwise.

The safety margin the whole spec rests on: a dead owner's lease must be PROVABLY expired before it
can be re-granted, so lease_ttl must exceed the worst-case failure-detection latency plus the
clock skew between nodes:

    max_detection_latency = gossip_period * suspicion_rounds
    lease_ttl_floor       = max_detection_latency + clock_skew + 1   (strictly greater)

and the CP quorum is quorum(N) = floor(N/2) + 1.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = "requirements/calc.lock.json"
BLOCKS = {"lease": "docs/rfcs/RFC-0003-lease-fence.md", "quorum": "docs/rfcs/RFC-0005-quorum-cap.md"}

# Bounded, illustrative inputs (RFC-0001 gossip; RFC-0003 lease margin). SWIM-style detection:
# one failure is confirmed after `suspicion_rounds` gossip periods (O(log N) rounds for N nodes).
GOSSIP_PERIOD_MS = 200
SUSPICION_ROUNDS = 5
CLOCK_SKEW_MS = 150
REHOME_ROUNDS = 2          # gossip rounds a healthy owner needs to detect + re-grant
CLUSTER_SIZES = [3, 5, 7]  # N values to lock a quorum for; 3 is the TLC model


def i(v: int) -> dict:
    return {"kind": "integer", "value": str(v)}


def op(kind: str, a: dict, b: dict) -> dict:
    return {"kind": kind, "left": a, "right": b}


def calc(expr: dict, places: int) -> tuple[Fraction, str]:
    exe = shutil.which("agent-calc")
    if exe is None:
        sys.exit("calc: agent-calc not on PATH")
    out = subprocess.run([exe, "eval"], input=json.dumps({"expr": expr, "decimal_places": places}),
                         capture_output=True, text=True, check=False, timeout=60)
    r = json.loads(out.stdout) if out.returncode == 0 else {}
    if r.get("status") != "solved":
        sys.exit(f"calc: agent-calc failed: {out.stderr or out.stdout}")
    ex = r["exact"]
    return Fraction(int(ex["numerator"]), int(ex["denominator"])), r["decimal"]


def detection_expr() -> dict:
    return op("mul", i(GOSSIP_PERIOD_MS), i(SUSPICION_ROUNDS))


def lease_floor_expr() -> dict:
    return op("add", op("add", detection_expr(), i(CLOCK_SKEW_MS)), i(1))


def quorum_expr(n: int) -> dict:
    return op("add", {"kind": "floor", "value": op("div", i(n), i(2))}, i(1))


def quantities() -> list[tuple[str, str, dict, Fraction, int]]:
    """(block, name, agent-calc expr, independent value, decimal places)."""
    out: list[tuple[str, str, dict, Fraction, int]] = [
        ("lease", "gossip_period_ms", i(GOSSIP_PERIOD_MS), Fraction(GOSSIP_PERIOD_MS), 0),
        ("lease", "suspicion_rounds", i(SUSPICION_ROUNDS), Fraction(SUSPICION_ROUNDS), 0),
        ("lease", "clock_skew_ms", i(CLOCK_SKEW_MS), Fraction(CLOCK_SKEW_MS), 0),
        ("lease", "max_detection_latency_ms", detection_expr(),
         Fraction(GOSSIP_PERIOD_MS * SUSPICION_ROUNDS), 0),
        ("lease", "lease_ttl_floor_ms", lease_floor_expr(),
         Fraction(GOSSIP_PERIOD_MS * SUSPICION_ROUNDS + CLOCK_SKEW_MS + 1), 0),
        ("lease", "rehome_bound_ms", op("mul", i(GOSSIP_PERIOD_MS), i(REHOME_ROUNDS)),
         Fraction(GOSSIP_PERIOD_MS * REHOME_ROUNDS), 0),
    ]
    for n in CLUSTER_SIZES:
        out.append(("quorum", f"quorum_n{n}", quorum_expr(n), Fraction(n // 2 + 1), 0))
    return out


def display(dec: str) -> str:
    return dec.rstrip("0").rstrip(".") if "." in dec else dec


def compute() -> tuple[dict, list[str]]:
    lock, errs = {}, []
    for block, name, expr, indep, places in quantities():
        exact, dec = calc(expr, places)
        if exact != indep:
            errs.append(f"{name}: agent-calc {exact} != independent value {indep}")
        lock[name] = {"block": block, "exact": f"{exact.numerator}/{exact.denominator}",
                      "display": display(dec)}
    # The margin must be a strict inequality: lease_ttl_floor > detection + skew.
    floor_ms = GOSSIP_PERIOD_MS * SUSPICION_ROUNDS + CLOCK_SKEW_MS + 1
    if not floor_ms > GOSSIP_PERIOD_MS * SUSPICION_ROUNDS + CLOCK_SKEW_MS:
        errs.append("lease_ttl_floor_ms does not strictly exceed detection + skew")
    return lock, errs


def render(lock: dict, block: str) -> str:
    rows = [f"| {k} | {v['display']} |" for k, v in lock.items() if v["block"] == block]
    return "| quantity | value |\n|----------|-------|\n" + "\n".join(rows) + "\n"


def block_re(block: str) -> re.Pattern:
    return re.compile(rf"(<!-- BEGIN GENERATED CALC {block} -->\n)(.*?)(<!-- END GENERATED CALC "
                      rf"{block} -->)", re.S)


def check(root: Path) -> list[str]:
    lock, errs = compute()
    p = root / LOCK
    if not p.exists():
        return errs + [f"{LOCK} missing (run tools/calc.py generate)"]
    if json.loads(p.read_text()) != lock:
        errs.append(f"{LOCK} drifted from agent-calc")
    for block, rel in BLOCKS.items():
        m = block_re(block).search((root / rel).read_text())
        if m is None:
            errs.append(f"{rel}: generated calc block '{block}' missing")
        elif m.group(2) != render(lock, block):
            errs.append(f"{rel}: generated calc block '{block}' does not match the lock")
    return errs


def generate(root: Path) -> int:
    lock, errs = compute()
    if errs:
        print("\n".join(errs))
        return 1
    (root / LOCK).write_text(json.dumps(lock, indent=1) + "\n")
    for block, rel in BLOCKS.items():
        p = root / rel
        p.write_text(block_re(block).sub(lambda m: m.group(1) + render(lock, block) + m.group(3),
                                         p.read_text()))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "generate":
        sys.exit(generate(ROOT))
    e = check(ROOT)
    print("\n".join(e) or "calc: ok")
    sys.exit(1 if e else 0)
