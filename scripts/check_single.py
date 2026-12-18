#!/usr/bin/env python3
# scripts/check_single.py  -  checks that the sequencing-search tools are installed.
# Run:  pixi run -e env-both check-single
# It only looks; nothing is searched or downloaded. It prints one OK line per tool and exits 0 when all are found.
# (This is a small script, not a one-line pixi command, because pixi's built-in shell cannot read two redirects.)
import shutil
import subprocess
import sys

problems = []
try:
    import pysradb  # noqa: F401
    print("pysradb: OK")
except Exception as exc:
    problems.append(f"pysradb could not be imported ({exc})")

for tool, flag in (("esearch", "-help"), ("datasets", "--help")):
    path = shutil.which(tool)
    if not path:
        problems.append(f"{tool} was not found in this environment")
        continue
    result = subprocess.run([path, flag], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode == 0:
        print(f"{tool}: OK")
    else:
        problems.append(f"{tool} {flag} exited with code {result.returncode}")

if problems:
    print("\nPROBLEM:")
    for item in problems:
        print("  -", item)
    print("Try: pixi install -e env-both --frozen   (then run this check again)")
    sys.exit(1)
print("Single-omics discovery tools: OK")
