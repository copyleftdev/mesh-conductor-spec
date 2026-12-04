# mesh-conductor spec: `make check` runs every spec gate (requirements/gates.yaml, spec_gates).
# Needs: python3 with pyyaml + jsonschema, java, tla2tools.jar (TLA_JAR), agent-calc on PATH.
PY ?= /usr/bin/python3

.PHONY: check quick calc s1 s2 s3 s4 s5 s6 clean

check:
	$(PY) tools/check.py s1 s2 s3 s4 s5
	$(PY) tools/mutations.py
	@echo "all spec gates passed"

quick:
	$(PY) tools/check.py s1 s2 s3 s4

calc:
	$(PY) tools/calc.py generate

s1 s2 s3 s4 s5:
	$(PY) tools/check.py $@

s6:
	$(PY) tools/mutations.py

clean:
	rm -rf .build .tlc tla/states
