"""One resource budget for every TLC run (S5 and mutations), so gates never take the machine.

Defaults: WORKERS cores and HEAP per TLC process, lowest CPU priority, JVM thread pools capped
to the same core count. Raise for a dedicated run: MCON_TLC_WORKERS=8 MCON_TLC_HEAP=8g make check
"""

from __future__ import annotations

import os
from pathlib import Path

WORKERS = int(os.environ.get("MCON_TLC_WORKERS", "2"))
HEAP = os.environ.get("MCON_TLC_HEAP", "2g")


def jar() -> Path:
    return Path(os.environ.get("TLA_JAR", Path.home() / ".local/lib/tla2tools.jar"))


def java(*args: str) -> list[str]:
    return ["nice", "-n", "19", "java",
            f"-XX:ActiveProcessorCount={WORKERS}", f"-XX:ParallelGCThreads={WORKERS}",
            "-XX:CICompilerCount=2", "-XX:+UseParallelGC", f"-Xmx{HEAP}", *args]


def tlc_args() -> list[str]:
    return ["-workers", str(WORKERS)]
