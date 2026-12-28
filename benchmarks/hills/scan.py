"""Compare fixed builds with and without the per-round opcode scan.

Run after the default and Tiny benchmarks. Only use the prevalidated
non-P-space corpora. The modified bridge stays in the scratch directory.
"""
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess as sp

out = Path(__file__).resolve().parents[1] / "hill-run"
vendor = out.parents[1] / "vendor/exmars"
results = {}
for hill, core, procs in (("nano", 80, 80), ("tiny", 800, 800),
                          ("standard", 8000, 8000), ("limited", 8000, 8)):
    base = out / "tiny" if hill == "tiny" else out
    data = json.loads((base / "runs.json").read_text())
    reference = next(r["scores"] for r in data["runs"]
                     if r["hill"] == hill and r["engine"] == "pmars")
    work = out / "scan" / hill
    work.mkdir(parents=True, exist_ok=True)
    # The last generator pass produced the restricted dispatch tables.
    for name in ("solo.o", "duel.S", "fast.inc", "numbers.inc", "ops.inc", "trace.inc",
                 "melee.o", "pspace.o"):
        shutil.copyfile(base / name, work / name)
    loop = (out.parents[1] / "bridge.inc").read_text()
    marker = "unsigned limit = 0;"
    assert loop.count(marker) == 1
    (work / "bridge.inc").write_text(loop.replace(marker, "unsigned limit = 1;"))
    sp.run(["gcc", "-O3", "-std=gnu17", "-fomit-frame-pointer", "-fno-strict-aliasing",
            "-I", vendor, "-DRUNTIME_ONLY", "-DAMARS_ASSEMBLY", "-I.", "-Dduel=runtime_duel",
            f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={procs}", "-DEARLY=1",
            Path(__file__).resolve().parent / "exhaust_adapter.c", "pspace.o",
            vendor / "sim.c", "duel.S", "melee.o", "solo.o", "-o", "verified.exe"], cwd=work, check=True)
    builds = {"fixed": base / f"{hill}-fixed.exe", "verified": work / "verified.exe"}
    assert hashlib.sha256(builds["fixed"].read_bytes()).hexdigest() == data["hashes"][builds["fixed"].name]
    times = results[hill] = {key: [] for key in builds}
    for order in (list(builds), list(reversed(builds)), list(builds)):
        for key in order:
            row = json.loads(sp.check_output([builds[key], base / f"{hill}.txt", "1"]))
            if row["scores"] != reference:
                raise ValueError(f"{hill} {key} disagrees with pMARS")
            times[key].append(row["seconds"])
    ratio = statistics.median(times["fixed"]) / statistics.median(times["verified"])
    print(hill, times, f"{ratio - 1:+.2%}", flush=True)
    (out / "scan.json").write_text(json.dumps(results, indent=2))
