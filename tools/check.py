"""Spec gates for mesh-conductor (requirements/gates.yaml, spec_gates).

    python3 tools/check.py [--root DIR] s1 s2 s3 s4 s5

Each gate prints its failures; exit status is non-zero if any gate fails. --root lets
tools/mutations.py run the gates on a mutated copy.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import jsonschema
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tlc_limits  # noqa: E402

Errors = list[str]
STR_CEIL, INT_CEIL, LIST_CEIL = 4096, 2**53, 4096
MILESTONES = {"M0", "M1", "M2", "M3", "M4"}
PRD = "docs/prd/MCON-PRD-v0.1.md"
REQ_RE = re.compile(r"^\*\*(MCON-[A-Z]{3}-\d{2})\*\* — (.+)$", re.M)


def load_module(root: Path, rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, root / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- S1 schemas
def walk(node, where: str, errs: Errors) -> None:
    """Iterative walk: every object closed, every leaf bounded (MCON-OPS-01)."""
    stack = [(node, where)]
    while stack:
        n, w = stack.pop()
        if not isinstance(n, dict):
            continue
        t = n.get("type")
        if t == "object":
            if n.get("additionalProperties") is not False:
                errs.append(f"{w}: object not closed (additionalProperties must be false)")
            props = n.get("properties", {})
            if not props:
                errs.append(f"{w}: object without properties")
            stack += [(v, f"{w}.{k}") for k, v in props.items()]
        elif t == "string" and "enum" not in n and "const" not in n:
            ml = n.get("maxLength")
            if not isinstance(ml, int) or ml > STR_CEIL:
                errs.append(f"{w}: unbounded string (maxLength missing or > {STR_CEIL})")
        elif t in ("integer", "number"):
            lo, hi = n.get("minimum"), n.get("maximum")
            if lo is None or hi is None or hi > INT_CEIL:
                errs.append(f"{w}: unbounded {t} (minimum and maximum required)")
        elif t == "array":
            mi = n.get("maxItems")
            if not isinstance(mi, int) or mi > LIST_CEIL:
                errs.append(f"{w}: unbounded array (maxItems missing or > {LIST_CEIL})")
            stack.append((n.get("items", {}), f"{w}[]"))
        elif t is None and not ({"enum", "const"} & n.keys()):
            errs.append(f"{w}: node without type, enum or const")


def s1(root: Path) -> Errors:
    errs: Errors = []
    schemas = {}
    for p in sorted((root / "schemas").glob("*.schema.json")):
        s = json.loads(p.read_text())
        jsonschema.Draft202012Validator.check_schema(s)
        walk(s, p.name, errs)
        schemas[p.name.split(".")[0]] = jsonschema.Draft202012Validator(s)
    for kind in ("good", "bad"):
        for p in sorted((root / "fixtures" / kind).glob("*.json")):
            v = schemas.get(p.name.split(".")[0])
            if v is None:
                errs.append(f"fixtures/{kind}/{p.name}: no schema for prefix")
                continue
            problems = list(v.iter_errors(json.loads(p.read_text())))
            if kind == "good" and problems:
                errs.append(f"fixtures/good/{p.name}: invalid: {problems[0].message[:120]}")
            if kind == "bad" and not problems:
                errs.append(f"fixtures/bad/{p.name}: accepted by schema (must be rejected)")
    # Domain cross-field checks on the default config (MCON-QRM-04, MCON-LSE-05).
    cfg = json.loads((root / "fixtures/good/config.default.json").read_text())
    nodes, quorum = cfg["cluster"]["nodes"], cfg["cluster"]["quorum"]
    if quorum != nodes // 2 + 1:
        errs.append(f"config.default: quorum {quorum} != floor(N/2)+1 for N={nodes}")
    g = cfg["gossip"]
    margin = g["period_ms"] * g["suspicion_rounds"] + cfg["clock_skew_ms"]
    if cfg["lease"]["ttl_ms"] <= margin:
        errs.append(f"config.default: lease ttl_ms {cfg['lease']['ttl_ms']} <= "
                    f"detection+skew {margin} (MCON-LSE-05 margin violated)")
    return errs


# ---------------------------------------------------------------- S2 traceability
def s2(root: Path) -> Errors:
    errs: Errors = []
    found = REQ_RE.findall((root / PRD).read_text())
    prd = dict(found)
    if len(prd) != len(found):
        dups = sorted({i for i, _ in found if [x for x, _ in found].count(i) > 1})
        errs.append(f"duplicate requirement IDs in the PRD: {', '.join(dups)}")
    reqs = yaml.safe_load((root / "requirements/mcon.yaml").read_text())["requirements"]
    gates = yaml.safe_load((root / "requirements/gates.yaml").read_text())
    known = set(gates["spec_gates"]) | set(gates["eval_gates"])
    rfcs = {p.name[:8]: p for p in (root / "docs/rfcs").glob("RFC-*.md")}
    evals = (root / "plans/EVAL.md").read_text()
    seen, used_rfcs = set(), set()
    for r in reqs:
        rid = r.get("id", "?")
        if rid in seen:
            errs.append(f"{rid}: traced twice")
        seen.add(rid)
        if rid not in prd:
            errs.append(f"{rid}: in requirements/mcon.yaml but not in the PRD")
            continue
        if r.get("summary") != prd[rid]:
            errs.append(f"{rid}: summary is not the verbatim PRD text")
        if not r.get("rfc") or not r.get("gates") or not r.get("method"):
            errs.append(f"{rid}: rfc, gates and method are required")
        for x in r.get("rfc", []):
            if x not in rfcs:
                errs.append(f"{rid}: unknown {x}")
            used_rfcs.add(x)
        for gg in r.get("gates", []):
            if gg not in known:
                errs.append(f"{rid}: unknown gate {gg}")
        if r.get("milestone") not in MILESTONES:
            errs.append(f"{rid}: milestone must be one of {sorted(MILESTONES)}")
    for rid in sorted(set(prd) - seen):
        errs.append(f"{rid}: in the PRD but not traced in requirements/mcon.yaml")
    for x in sorted(set(rfcs) - used_rfcs):
        errs.append(f"{x}: serves no requirement")
    for gg in gates["eval_gates"]:
        if not re.search(rf"^\| {gg} \|", evals, re.M):
            errs.append(f"eval gate {gg} has no rule row in plans/EVAL.md")
    return errs


# ---------------------------------------------------------------- S3 reference oracle
N_SEEDS = int(os.environ.get("MCON_S3_SEEDS", "400"))
MAX_STEPS = int(os.environ.get("MCON_S3_STEPS", "40"))
SAFETY = {"AtMostOneLease", "NoOrphan", "FenceMonotone", "EpochMonotone", "ActNeedsLease",
          "OwnerAgrees"}
FAILOVER_FLOOR, PARTITION_FLOOR, FENCEBUMP_FLOOR = 10, 10, 10
# Oracle bounds (looser than the TLC model; the oracle only simulates).
BOUNDS = dict(nodes=(1, 2, 3), keys=(1, 2), max_tick=6, lease_ttl=2, rehome_bound=2,
              max_fence=8, max_incarn=3, quorum=2)
ACTS = ["tick", "acquire", "minority_grant", "minority_stall", "act", "apply",
        "deliver_gossip", "fail", "partition", "heal"]
WEIGHTS = [5, 6, 2, 2, 3, 3, 2, 2, 2, 2]


def pick(rng, xs, weights):
    total = sum(weights)
    r = rng.below(total)
    for x, w in zip(xs, weights):
        if r < w:
            return x
        r -= w
    return xs[-1]


def one_step(C, m, rng) -> str:
    a = pick(rng, ACTS, WEIGHTS)
    n = rng.choice(m.nodes)
    k = rng.choice(m.keys)
    if a == "apply":
        getattr(m, a)(k, rng.randint(1, m.max_fence))
    elif a == "deliver_gossip":
        getattr(m, a)(n, rng.randint(0, m.max_incarn))
    elif a in ("fail", "partition"):
        getattr(m, a)(n)
    elif a in ("tick", "heal"):
        getattr(m, a)()
    else:
        getattr(m, a)(n, k)
    return a


def run_seed(C, seed: int):
    """Deterministic run; returns (snapshots, failover, partitioned_ever, fence_bumped, bad)."""
    rng = C_prng.Rng.from_parts(str(seed).encode(), "mcon-s3")
    m = C.Model(**BOUNDS)
    snaps = [m.snapshot()]
    n_steps = rng.randint(1, MAX_STEPS)
    bad: list[str] = []
    partitioned_ever = False
    for _ in range(n_steps):
        one_step(C, m, rng)
        partitioned_ever = partitioned_ever or bool(m.minority)
        viol = [b for b in m.check() if b in SAFETY]
        if viol:
            bad.append(f"seed {seed}: {sorted(set(viol))} after step")
            break
        snaps.append(m.snapshot())
    fence_bumped = any(m.fence[k] >= 2 for k in m.keys)
    return snaps, m.failover, partitioned_ever, fence_bumped, bad


C_prng = None  # set in s3


def s3(root: Path) -> Errors:
    global C_prng
    errs: Errors = []
    C_prng = load_module(root, "tools/ref/prng.py", "mcon_prng")
    C = load_module(root, "tools/ref/conductor.py", "mcon_conductor")
    failovers = partitions = fencebumps = 0
    for seed in range(N_SEEDS):
        snaps1, fo, pe, fb, bad = run_seed(C, seed)
        snaps2, *_ = run_seed(C, seed)
        if snaps1 != snaps2:
            errs.append(f"seed {seed}: not deterministic across two runs")
        errs += bad
        failovers += fo
        partitions += pe
        fencebumps += fb
        if len(errs) > 40:
            break
    # Adversarial replay: no crash, deterministic, every safety conjunct holds.
    events = json.loads((root / "fixtures/adversarial-events.json").read_text())
    for seq in events:
        name = seq["name"]
        outs = []
        for _ in range(2):
            m = C.Model(**BOUNDS)
            trace = []
            try:
                for ev in seq["events"]:
                    getattr(m, ev[0])(*ev[1:])
                    viol = [b for b in m.check() if b in SAFETY]
                    if viol:
                        errs.append(f"adversarial {name}: {sorted(set(viol))} after {ev}")
                        break
                    trace.append(m.snapshot())
            except Exception as e:  # noqa: BLE001 - any crash is the finding
                errs.append(f"adversarial {name}: {type(e).__name__}: {e}")
                break
            outs.append(trace)
        if len(outs) == 2 and outs[0] != outs[1]:
            errs.append(f"adversarial {name}: not deterministic")
    # Non-vacuity floors: the hazards must actually be exercised.
    if failovers < FAILOVER_FLOOR:
        errs.append(f"non-vacuity: failover reached in only {failovers} runs (< {FAILOVER_FLOOR})")
    if partitions < PARTITION_FLOOR:
        errs.append(f"non-vacuity: a partition occurred in only {partitions} runs "
                    f"(< {PARTITION_FLOOR})")
    if fencebumps < FENCEBUMP_FLOOR:
        errs.append(f"non-vacuity: a fence bump occurred in only {fencebumps} runs "
                    f"(< {FENCEBUMP_FLOOR})")
    return errs[:40] + ([f"... {len(errs) - 40} more"] if len(errs) > 40 else [])


# ---------------------------------------------------------------- S4 locked numbers
def s4(root: Path) -> Errors:
    calc = load_module(root, "tools/calc.py", "mcon_calc")
    return calc.check(root)


# ---------------------------------------------------------------- S5 TLC
def s5(root: Path) -> Errors:
    errs: Errors = []
    jar = tlc_limits.jar()
    if not jar.exists():
        return [f"tla2tools.jar not found at {jar} (set TLA_JAR)"]
    tla = root / "tla"
    models = yaml.safe_load((tla / "models.yaml").read_text())["models"]
    listed = {m["cfg"] for m in models}
    for cfg in sorted(p.name for p in tla.glob("*.cfg")):
        if cfg not in listed:
            errs.append(f"tla/{cfg}: not listed in tla/models.yaml")
    only = os.environ.get("MCON_S5_ONLY", "")
    for m in models:
        if only and m["cfg"] != only:
            continue
        cmd = tlc_limits.java("-cp", str(jar), "tlc2.TLC", *tlc_limits.tlc_args(), "-metadir",
                              str(root / ".tlc" / m["cfg"]), "-config", m["cfg"],
                              f"{m['module']}.tla")
        p = subprocess.run(cmd, cwd=tla, capture_output=True, text=True, timeout=3600)
        out = p.stdout + p.stderr
        if m["expect"] == "pass":
            ok = "No error has been found" in out
        else:
            ok = re.search(rf"Error: Invariant {m['violates']} is violated", out) is not None
        print(f"  {m['cfg']}: {'ok' if ok else 'UNEXPECTED'} ({m['expect']})")
        if not ok:
            tail = [ln for ln in out.splitlines() if ln.startswith("Error")][:3]
            errs.append(f"tla/{m['cfg']}: expected {m['expect']} "
                        f"{m.get('violates', '')}, got: {'; '.join(tail) or out[-300:]}")
    return errs


GATES = {"s1": s1, "s2": s2, "s3": s3, "s4": s4, "s5": s5}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("gates", nargs="*", default=list(GATES))
    a = ap.parse_args()
    failed = 0
    for g in a.gates:
        errs = GATES[g.lower()](a.root.resolve())
        print(f"{g.upper()}: {'PASS' if not errs else f'FAIL ({len(errs)})'}")
        for e in errs:
            print(f"  - {e}")
        failed += bool(errs)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
