"""Interleave full-scan and prepared rounds, with a common interpreter."""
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
from build import prepare, src

out = here.parent / "hill-run" / "paired"
out.mkdir(exist_ok=True, parents=True)
manifest = json.loads((here / "corpora.json").read_text())
reference = json.loads((here.parent / "data/hills.json").read_text())
prepare()
flags = ["gcc", "-O3", "-std=gnu17", "-fomit-frame-pointer", "-fno-strict-aliasing",
         "-I", src, "-DHILL_PAIRED", "-DAMARS_PREPARED", "-DEARLY=1",
         "-DREQUIRE_ASM", "-DAMARS_TRACE"]
results = {"compiler": sp.check_output(["gcc", "--version"], text=True).splitlines()[0],
           "runs": {}}

for hill, suite in [("nano", "nanobm07"), ("limited", "94top50"),
                    ("standard", "94top50"), ("pspace", "psptop50"), ("tiny", "tinybm04")]:
    data = (out.parent / "inputs" / (suite + ".txt")).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest[suite]["assembled_sha256"]:
        raise ValueError(f"Different input for {hill}")
    if hill == "limited":
        data = data.replace(b"8000 80000 8000 ", b"8000 80000 8 ", 1)
    path = out / (hill + ".txt")
    path.write_bytes(data)
    core, _, procs, _, count = map(int, data.splitlines()[0].split())
    exe = out / (hill + ".exe")
    extra = ["-DHILL_PSPACE"] if hill == "pspace" else []
    sp.run([*flags, *extra, f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={procs}",
            here / "exhaust_adapter.c", src / "pspace.c", "sim.c", "duel.S",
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
        rows.append(dict(scan=before["seconds"], prepared=after["seconds"],
                         rounds=after["rounds"], pairs=count*(count-1)//2))
        print(hill, trial+1, rows[-1], flush=True)
    ratio = statistics.median(r["scan"]/r["prepared"] for r in rows)
    print(hill, f"{ratio-1:+.2%}", flush=True)
    (out / "paired.json").write_text(json.dumps(results, indent=2)+"\n")
