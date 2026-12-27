"""Compare opcode checks or instruction handlers on identical pairs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess as sp
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
sys.path.insert(0, str(root))
from build import EXE, WINDOWS, prepare, src

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--handlers", action="store_true", help="Compare fixed compact and expanded dispatch")
parser.add_argument("--runtime", action="store_true", help="Compare the runtime-sized handler sets")
args = parser.parse_args()
if args.runtime and not args.handlers:
    parser.error("--runtime requires --handlers")
out = here.parent / "hill-run" / ("handlers" if args.handlers else "paired")
if not WINDOWS:
    out = out / "linux"
if args.runtime:
    out = out / "runtime"
out.mkdir(exist_ok=True, parents=True)
manifest = json.loads((here / "corpora.json").read_text())
reference = json.loads((here.parent / "data/hills.json").read_text())
prepare()
flags = ["gcc", "-O3", "-std=gnu17", "-fomit-frame-pointer", "-fno-strict-aliasing",
         "-I", src, "-DHILL_PAIRED", "-DAMARS_PREPARED", "-DEARLY=1",
         "-I.", "-DAMARS_ASSEMBLY"]
keys = ("compact", "expanded") if args.handlers else ("scan", "prepared")
if args.handlers:
    flags += ["-DCOMPARE_HANDLERS", "expanded.S"]
if args.runtime:
    flags.append("-DRUNTIME_ONLY")
results = {"compiler": sp.check_output(["gcc", "--version"], text=True).splitlines()[0],
           "runs": {}}

if not WINDOWS:
    # Linux children inherit the controller affinity. Windows pins in common.h.
    allowed = os.sched_getaffinity(0)
    cpu = 6 if 6 in allowed else min(allowed)
    os.sched_setaffinity(0, {cpu})
    results["logical_cpu"] = cpu

for hill, suite in [("nano", "nanobm07"), ("limited", "94top50"),
                    ("standard", "94top50"), ("pspace", "psptop50"), ("tiny", "tinybm04")]:
    data = (here.parent / "hill-run" / "inputs" / (suite + ".txt")).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest[suite]["assembled_sha256"]:
        raise ValueError(f"Different input for {hill}")
    if hill == "limited":
        data = data.replace(b"8000 80000 8000 ", b"8000 80000 8 ", 1)
    path = out / (hill + ".txt")
    path.write_bytes(data)
    core, _, procs, _, count = map(int, data.splitlines()[0].split())
    exe = out / (hill + EXE)
    extra = ["-DHILL_PSPACE"] if hill == "pspace" else []
    sp.run([*flags, *extra, f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={procs}",
            here / "exhaust_adapter.c", src / "pspace.c", src / "sim.c", "duel.S",
            "runtime.S", "melee.S", "solo.S", "-o", exe], check=True)
    rows = results["runs"][hill] = []
    for trial in range(4):
        env = os.environ.copy()
        env.pop("REVERSE_ORDER", None)
        if trial % 2:
            env["REVERSE_ORDER"] = "1"
        before, after = [json.loads(line) for line in
                         sp.check_output([exe, path, "1"], env=env).splitlines()]
        for row in (before, after):
            scores = json.dumps(row["scores"], separators=(",", ":")).encode()
            if hashlib.sha256(scores).hexdigest() != reference["pair_scores_sha256"][hill]:
                raise ValueError(f"{hill} scores disagree with pMARS")
        rows.append({keys[0]: before["seconds"], keys[1]: after["seconds"],
                     "rounds": after["rounds"], "pairs": count*(count-1)//2})
        print(hill, trial+1, rows[-1], flush=True)
    ratio = statistics.median(r[keys[0]]/r[keys[1]] for r in rows)
    print(hill, f"{ratio-1:+.2%}", flush=True)
    (out / "paired.json").write_text(json.dumps(results, indent=2)+"\n")
