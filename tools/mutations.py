"""S6 self-test: each mutation breaks the repository in one way; the named gate must then fail
WITH THE EXPECTED MESSAGE. A crash or an unrelated failure is not a kill. A mutation that its
gate accepts means the gate is blind: fix the gate, keep the mutation.
Each mutation runs on a copy under .build/mut/ (gitignored).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".build" / "mut"
COPY = ["docs", "requirements", "schemas", "fixtures", "tla", "tools", "plans"]


def sub(rel: str, old: str, new: str):
    def apply(root: Path) -> None:
        p = root / rel
        text = p.read_text()
        if old not in text:
            raise RuntimeError(f"mutation did not apply to {rel}: {old!r}")
        p.write_text(text.replace(old, new, 1))
    return apply


def jmut(rel: str, fn):
    def apply(root: Path) -> None:
        p = root / rel
        d = json.loads(p.read_text())
        fn(d)
        p.write_text(json.dumps(d, indent=1))
    return apply


def write(rel: str, text: str):
    def apply(root: Path) -> None:
        (root / rel).write_text(text)
    return apply


def _del(d: dict, *keys: str) -> None:
    for k in keys[:-1]:
        d = d[k]
    del d[keys[-1]]


C = "schemas/config.schema.json"
L = "schemas/lease.schema.json"
REF = "tools/ref/conductor.py"
T = "tla/Conductor.tla"
PRD = "docs/prd/MCON-PRD-v0.1.md"
CLEAN_ONLY = {"MCON_S5_ONLY": "Conductor.cfg"}

# (name, gate, mutation, expected message substring, extra env)
MUTATIONS = [
    ("schema-unbounded-int", "s1",
     jmut(C, lambda d: _del(d, "properties", "clock_skew_ms", "maximum")),
     "unbounded integer", {}),
    ("schema-open-object", "s1",
     jmut(C, lambda d: d["properties"]["lease"].update(additionalProperties=True)),
     "object not closed", {}),
    ("bad-fixture-accepted", "s1",
     jmut(L, lambda d: d["properties"]["fence"].update(minimum=0)),
     "fixtures/bad/lease.fence_zero.json: accepted", {}),
    ("config-margin-too-short", "s1",
     jmut("fixtures/good/config.default.json", lambda d: d["lease"].update(ttl_ms=100)),
     "MCON-LSE-05 margin violated", {}),
    ("config-wrong-quorum", "s1",
     jmut("fixtures/good/config.default.json", lambda d: d["cluster"].update(quorum=5)),
     "!= floor(N/2)+1", {}),
    ("prd-untraced", "s2",
     sub(PRD, "### 5.2 Routing and ownership (RTE)",
         "**MCON-MBR-09** — An untraced requirement.\n\n### 5.2 Routing and ownership (RTE)"),
     "MCON-MBR-09: in the PRD but not traced", {}),
    ("trace-summary-drift", "s2",
     sub("requirements/mcon.yaml", "highest rendezvous (HRW) hash of key and node",
         "lowest rendezvous (HRW) hash of key and node"),
     "not the verbatim PRD text", {}),
    ("eval-gate-missing", "s2",
     sub("plans/EVAL.md", "| E1 | Minimal churn", "| E1x | Minimal churn"),
     "eval gate E1 has no rule row", {}),
    ("oracle-minority-doublegrant", "s3",
     sub(REF, "if n != owner(k, frozenset(self.minority)) or not self.has_quorum(n):",
         "if n != owner(k, frozenset(self.minority)):"),
     "AtMostOneLease", {}),
    ("oracle-tick-ignores-orphan", "s3",
     sub(REF, "if any(self.overdue(k, self.clock + 1) for k in self.keys):",
         "if False:"),
     "NoOrphan", {}),
    ("oracle-never-fails-over", "s3",
     sub(REF, "            self.failover = True", "            self.failover = False"),
     "non-vacuity: failover", {}),
    ("lock-tampered", "s4",
     jmut("requirements/calc.lock.json",
          lambda d: d["quorum_n5"].update(display="9")), "drifted", {}),
    ("doc-block-edited", "s4",
     sub("docs/rfcs/RFC-0005-quorum-cap.md", "| quorum_n5 | 3 |", "| quorum_n5 | 9 |"),
     "does not match the lock", {}),
    ("calc-param-drift", "s4",
     sub("tools/calc.py", "CLOCK_SKEW_MS = 150", "CLOCK_SKEW_MS = 151"), "drifted", {}),
    ("tla-tick-ungated", "s5",
     sub(T, '(BUG = "expirenoresume" \\/ \\A k \\in Keys : ~Overdue(k, clock + 1))', "TRUE"),
     "Conductor.cfg: expected pass", CLEAN_ONLY),
    ("tla-minority-no-quorum", "s5",
     sub(T, '(HasQuorum(n) \\/ BUG = "partitiontwoowners")', "TRUE"),
     "Conductor.cfg: expected pass", CLEAN_ONLY),
    ("tla-act-no-lease-guard", "s5",
     sub(T, '(HoldsValid(n, k) \\/ BUG = "actwithoutlease")', "TRUE"),
     "Conductor.cfg: expected pass", CLEAN_ONLY),
    ("tla-unlisted-cfg", "s5", write("tla/Conductor_extra.cfg", "SPECIFICATION Spec\n"),
     "not listed in tla/models.yaml", {"MCON_S5_ONLY": "none"}),
]


def run_one(name: str, gate: str, mutate, expect: str, env: dict) -> str | None:
    dst = WORK / name
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(parents=True)
    for item in COPY:
        shutil.copytree(ROOT / item, dst / item, ignore=shutil.ignore_patterns("__pycache__"))
    try:
        mutate(dst)
    except RuntimeError as e:
        return str(e)
    p = subprocess.run([sys.executable, str(ROOT / "tools/check.py"), "--root", str(dst), gate],
                       capture_output=True, text=True, env={**os.environ, **env}, timeout=3600)
    out = p.stdout + p.stderr
    shutil.rmtree(dst, ignore_errors=True)
    if p.returncode == 0:
        return "gate passed: the gate is blind to this mutation"
    if expect not in out:
        return f"gate failed without the expected message {expect!r}:\n{out[-600:]}"
    return None


def main() -> int:
    only = set(sys.argv[1:])
    survivors = 0
    picked = [m for m in MUTATIONS if not only or m[0] in only]
    for name, gate, mutate, expect, env in picked:
        err = run_one(name, gate, mutate, expect, env)
        print(f"  {name} ({gate.upper()}): {'killed' if err is None else 'SURVIVED'}")
        if err:
            print("    " + err.replace("\n", "\n    "))
            survivors += 1
    print(f"S6: {len(picked) - survivors}/{len(picked)} mutations killed")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
