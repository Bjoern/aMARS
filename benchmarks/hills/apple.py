"""Compare native Apple Silicon aMARS and the bundled exMARS on identical hills."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1]))
from build import ARM64, build, prepare

# Older engines use 6-byte cells and build from their own source trees.
PREVIOUS = "625e771"
TUNING = "0130792"  # apple_tune.py rewrites the first dual-loop engine
hills = {"standard": "94top50", "nano": "nanobm07", "tiny": "tinybm04",
         "limited": "94top50", "pspace": "psptop50"}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--hill", choices=hills, help="Run just one hill")
parser.add_argument("--trials", type=int, default=4)
parser.add_argument("--exact", action="store_true", help="Disable early tie detection in both engines")
parser.add_argument("--tune", action="store_true", help="Include the M1 optimization experiments")
parser.add_argument("--baseline", action="store_true", help="Include the original and 6-byte-cell ARM64 duel engines")
parser.add_argument("--fmars", type=Path, help="Unmodified fMARS 0.0.207 source directory")
parser.add_argument("--guile", default="guile", help="Guile 3 executable for fMARS")
args = parser.parse_args()
if args.tune:
    args.baseline = True
    if args.exact:
        parser.error("The tuning experiments require default early termination")
if args.exact and args.fmars:
    parser.error("fMARS uses its own early termination rules")
if "/" in args.guile:
    args.guile = str(Path(args.guile).resolve())
if not ARM64 or args.trials < 1:
    parser.error("Use native arm64 Python on macOS and at least one trial")
out = here.parent / "hill-run" / ("apple-exact" if args.exact else "apple")
if args.tune:
    out = out.parent / "apple-tuning"
inputs = out.parent / "inputs"
if args.hill:
    out = out / args.hill
    hills = {args.hill: hills[args.hill]}
out.mkdir(parents=True, exist_ok=True)
manifest = json.loads((here / "corpora.json").read_text())
hashes = json.loads((here.parent / "data/hills.json").read_text())["pair_scores_sha256"]
results = {"compiler": sp.check_output(["gcc", "--version"], text=True).splitlines()[0],
           "early": not args.exact, "runs": {}}
prepare()
native = ["exMARS", "aMARS"]
if args.baseline:
    native[1:1] = ["baseline", "previous"]

    def run_old(revision, code, *values):
        """Run Python code against the build script of an earlier revision."""
        tree = out / "source" / revision
        if not tree.exists():
            tree.mkdir(parents=True)
            archive = sp.check_output(["git", "archive", revision], cwd=here.parents[1])
            sp.run(["tar", "-x", "-C", tree], input=archive, check=True)
        sp.run([sys.executable, "-c", "import sys; sys.path[:0]=['.','benchmarks/hills']; "
                "from build import build, prepare; prepare(); " + code, *map(str, values)],
               cwd=tree, check=True)
if args.fmars:
    from apple_fmars import build_fmars
    suites = {"tiny" if h == "tiny" else "standard" for h in hills if h != "pspace"}
    for suite in sorted(suites):
        build_fmars(args.fmars.resolve(), out, suite, args.guile)
# Build both driver variants before collecting any timings.
for pspace in sorted({h == "pspace" for h in hills}):
    flags = ["-fno-strict-aliasing", f"-DEARLY={int(not args.exact)}"]
    if pspace:
        flags.append("-DHILL_PSPACE")
    for engine in native:
        binary = engine + ("-pspace" if pspace else "")
        if engine in ("baseline", "previous"):
            extra = ["-DAMARS_ARM_BASELINE"] if engine == "baseline" else []
            run_old(PREVIOUS, "build(sys.argv[1], 'benchmarks/hills/exhaust_adapter.c', True, flags=sys.argv[2:])",
                    out / binary, *flags, *extra)
        else:
            build(str(out / binary), here / "exhaust_adapter.c", engine != "exMARS", flags=flags)

for hill, suite in hills.items():
    data = (inputs / (suite + ".txt")).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest[suite]["assembled_sha256"]:
        raise ValueError(f"Different input for {hill}")
    if hill == "limited":
        data = data.replace(b"8000 80000 8000 ", b"8000 80000 8 ", 1)
    path = out / (hill + ".txt")
    path.write_bytes(data)
    suffix = "-pspace" if hill == "pspace" else ""
    paths = {e: out/(e + suffix) for e in native}
    if args.fmars and hill != "pspace":
        paths["fMARS"] = out / ("fmars-tiny" if hill == "tiny" else "fmars-standard") / "fmars"
    if args.tune:
        cells, _, procs, _, _ = map(int, data.splitlines()[0].split())
        run_old(TUNING, "from pathlib import Path; from apple_tune import build_variants; "
                "build_variants(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))",
                out, hill, cells, procs)
        paths.update({name: out / (hill + "-" + name) for name in
                      ("fixed", "half", "madd", "flat", "ahead", "dual", "dualfixed", "dualahead")})
    engines = list(paths)
    rows = results["runs"][hill] = []
    for trial in range(args.trials):
        row = {}
        for engine in engines:
            result = json.loads(sp.check_output([paths[engine], path, "1"]))
            scores = json.dumps(result["scores"], separators=(",", ":")).encode()
            if hashlib.sha256(scores).hexdigest() != hashes[hill]:
                raise ValueError(f"{engine} scores disagree with pMARS on {hill}")
            row[engine] = result["seconds"]
            row["rounds"] = result["rounds"]
        engines.reverse()
        rows.append(row)
        print(hill, trial + 1, row, flush=True)
    for engine in paths:
        if engine not in native and engine != "fMARS":
            ratio = statistics.median(r["baseline"]/r[engine] for r in rows)
            print(hill, f"{engine} vs baseline: {ratio:.3f}x", flush=True)
        elif engine != "aMARS":
            ratio = statistics.median(r[engine]/r["aMARS"] for r in rows)
            print(hill, f"aMARS vs {engine}: {ratio:.3f}x", flush=True)
    (out / "results.json").write_text(json.dumps(results, indent=2)+"\n")
