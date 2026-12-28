"""Verify the public Linux ABI and unwind coverage in an unstripped build."""
from pathlib import Path
import re
import subprocess
import sys

library = sys.argv[1]


def output(*args):
    return subprocess.check_output([*args, library], text=True)


declared = set(re.findall(r"\b((?:amars|ex)_\w+)\(", Path("amars.h").read_text()))
exported = {line.split()[-1] for line in output("nm", "-D", "--defined-only").splitlines()}
if declared != exported:
    raise RuntimeError(f"Unexpected or missing exports: {exported ^ declared}")

if "TEXTREL" in output("readelf", "-Wd"):
    raise RuntimeError("Unexpected text relocations")
stack = next(line for line in output("readelf", "-Wl").splitlines() if "GNU_STACK" in line)
if "E" in stack.split()[-2]:
    raise RuntimeError("Executable stack")

# On x86-64, each loop has a separate frame description for cold branches.
# Check exact ranges so the final restore sequence and cold paths stay covered.
if "AArch64" in output("readelf", "-h"):
    names = ("arm_duel", "arm_round", "arm_solo")
else:
    engines = ("duel", "runtime_duel", "expanded_duel", "expanded_runtime_duel", "melee", "solo")
    names = [engine + part for engine in engines for part in ("", ".cold")]
frames = {(int(a, 16), int(b, 16)) for a, b in
          re.findall(r"pc=([0-9a-f]+)\.\.([0-9a-f]+)", output("readelf", "-wf"))}
symbols = {}
for line in output("nm", "-S", "--defined-only").splitlines():
    parts = line.split()
    if len(parts) == 4:
        start, size, _, name = parts
        symbols[name] = (int(start, 16), int(start, 16) + int(size, 16))
for name in names:
    if symbols[name] not in frames:
        raise RuntimeError(f"Incomplete unwind coverage for {name}")
print(f"Linux ELF checks passed ({len(exported)} exports)")
