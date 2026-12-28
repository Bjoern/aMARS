# Single-thread hill benchmarks

The [main results](../../README.md#performance) compare native adapters.
Each pass runs every unordered pair of distinct warriors. Both warriors
start once at each placement. The second warrior's position stays the
same when the starter changes.

| Workload | Corpus | Warriors | Pairs | Cells | Processes | Cycles | Max length and separation | Rounds per pair |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Nano | nanobm07 | 50 | 1,225 | 80 | 80 | 800 | 5 | 142 |
| Tiny | tinybm04 | 25 | 300 | 800 | 800 | 8,000 | 20 | 400 |
| Standard | 94top50 | 59 | 1,711 | 8,000 | 8,000 | 80,000 | 100 | 8 |
| Eight processes | 94top50 | 59 | 1,711 | 8,000 | 8 | 80,000 | 100 | 8 |
| P-space | psptop50 | 53 | 1,378 | 8,000 | 8,000 | 80,000 | 100 | 8 |

Nano covers all 71 valid distances. Tiny samples 200 distances using
`20 + ((380 + 97*k) mod 761)` for k from 0 to 199. All 8,000-cell
tests sample distances 4000, 5461, 582 and 2531. The eight-process
test replays the standard assembled instructions, including warriors
whose source asserts a different process limit. It isolates the effect
of changing the process cap and is unsuitable for ranking hill entrants.
The P-space test keeps 500 cells per warrior across a pair's eight rounds,
honors shared PINs and resets state between pairs.

The [Apple Silicon results](../../APPLE.md) use the same workloads, placements
and score hashes. They include the ARM64 tuning experiments and instructions
for building fMARS on macOS.

## Cross-engine method

One thread pinned to logical CPU 6 on a Ryzen 9 5900X running Windows x64.
MinGW-w64 GCC 16.2.0 used `-O3 -fomit-frame-pointer -fno-strict-aliasing`.
Each adapter times a whole batch with QueryPerformanceCounter, including
core clearing, loading, simulation and scoring. pMARS allocates its core
and queues per pair inside this interval. Startup, assembly, instruction
conversion, fMARS binding and output are outside it.

The adapter supplies deterministic positions to a local pMARS 0.9.6-dev
build. Optimized exMARS uses the bundled C source with early exits enabled.
fMARS 0.0.207 uses a [local DIV/MOD correction](fmars-divmod.patch).
Its generator used the union of Standard and Nano encodings for those
tests and a separate Tiny set. This version lacks LDP and STP.

Each pass changes engine order. Results are medians of three elapsed times.
Throughput gain is `100 * (baseline seconds / candidate seconds - 1)`.
The harness checks each pair's win/tie/loss totals against the first pMARS
pass. This cannot detect differences that cancel across rounds. Background
activity, code layout and the short Nano batches can affect small differences.
See [current timings and mismatch counts](../data/current.json).

## Original exMARS

The exMARS columns in the other tables show the bundled C source, which comes
from an [optimized fork](https://github.com/Bjoern/exMARS). This separate run
adds [Martin Ankerl's original](https://github.com/martinus/exMARS/tree/f7dbc5ef962b4b23547b9532f1750dbf1671e8ac)
from 2019 with the same adapter, compiler and flags. The exact fork has its
early exits disabled. aMARS is the hill-specialized build. Times are medians of
three passes in changing engine order ([raw timings](../data/original-exmars.json)).

| Hill | Original (s) | Fork, exact (s) | Fork (s) | aMARS (s) | Fork vs original | aMARS vs original |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 9.202 | 7.529 | 7.096 | 3.724 | 1.30× | 2.47× |
| Nano | 0.751 | 0.544 | 0.433 | 0.247 | 1.73× | 3.04× |
| Tiny | 7.545 | 6.122 | 5.748 | 3.054 | 1.31× | 2.47× |
| Eight processes | 1.742 | 1.439 | 1.453 | 0.692 | 1.20× | 2.52× |
| P-space* | 5.672 | 4.954 | 4.586 | 2.504 | 1.24× | 2.26× |

\* The original differs from pMARS in 27 of 1,378 P-space pairs, so this row
does not compare identical rounds. All other pair scores match. Two bugs, both
fixed in the fork, explain every difference:

- With an immediate B operand, it keeps the old B value after the A operand
  modified the instruction itself. Fixing only this leaves 4 pairs.
- Its early tie on SPL skips later STP writes. Fixing only this leaves 24.

To build the original from the repository root, point `$original` at a checkout
of that commit. Add `-DHILL_PSPACE` for the P-space input. The other inputs
come from run.py, see [Reproduction](#reproduction).

~~~powershell
gcc -O3 -std=gnu17 -fomit-frame-pointer -fno-strict-aliasing -I $original benchmarks/hills/exhaust_adapter.c $original/pspace.c $original/sim.c -o benchmarks/hill-run/original.exe
benchmarks/hill-run/original.exe benchmarks/hill-run/current/nano.txt 1
~~~

## Expanded instruction handlers

The compact duel loop uses 128 generated handlers per warrior. The expanded
loop uses 252, covering all MOV.I mode pairs and sharing equivalent DAT,
SPL and DJN handlers. The dispatch tables have the same number of entries.
The tradeoff is more assembly code in the binary.

Each cell below shows the median throughput change for expanded versus
compact handlers over four passes. Each pass uses the ratio of the two
total elapsed times on the same workload. Positive values favor expanded.

| Hill | Windows fixed | Windows runtime | Linux fixed | Linux runtime | Automatic choice |
|---|---:|---:|---:|---:|---|
| Nano | +20.62% | +21.61% | +19.75% | +18.91% | Expanded |
| Tiny | +8.71% | +9.68% | +7.84% | +10.18% | Expanded |
| Standard | +0.27% | -0.52% | -0.03% | +0.01% | Compact |
| Eight processes | +0.21% | -0.59% | -1.77% | +1.37% | Compact |
| P-space | +2.89% | +3.35% | +5.30% | +3.31% | Expanded |

The same Ryzen 9 5900X ran the Windows and Ubuntu 24.04 WSL tests, pinned to
logical CPU 6 in each environment. Windows used MinGW-w64 GCC 16.2.0 and
QueryPerformanceCounter. Linux used GCC 13.2.0 and CLOCK_MONOTONIC. These
are within-platform comparisons. Absolute times can vary between runs.

The [paired adapter](exhaust_adapter.c) runs each pair twice inside the same
process. It switches the first handler set on alternate pairs and passes.
Each side uses the same prepared code check, placements, starting orders
and early-exit rules. Timings include loading, execution and scoring.
Both loops are forced to use assembly. Each pair must match round by
round. The adapter compares every final P-space slot on the P-space hill
and verifies pair scores against the saved pMARS digests. All 5,317,600
paired round outcomes and all checked P-space contents matched.

The normal build selects expanded handlers for cores up to 800 cells or
warriors with LDP or STP. It uses compact handlers for larger ordinary
duels. The threshold is based on the largest measured small hill. We
did not measure every intermediate size. All 53 P-space warriors use
P-space instructions, so these results do not isolate the effect of those
opcodes from other differences between the two 8,000-cell corpora.

Raw times are available for [Windows fixed](../data/handlers-fixed.json),
[Windows runtime](../data/handlers-runtime.json),
[Linux fixed](../data/handlers-linux-fixed.json) and
[Linux runtime](../data/handlers-linux-runtime.json).

## Per-match opcode checks

[paired.py](paired.py) isolates the effect of replacing the initial core
scan. It builds the regular dual-path interpreter specialized to each
hill with LDP and STP enabled. Within one process, each pair runs twice,
once with the normal match check and once with a zero opcode limit to
force the original full scan. Both sides execute the same machine code
for dispatch and simulation. The adapter reverses their order on alternate
pairs and on alternate passes. The timer surrounds all rounds for one pair
and includes the cost of checking the original warrior instructions.

| Workload | Rounds per pass | Median throughput gain | Range across four passes |
|---|---:|---:|---:|
| Nano | 173,950 | +1.27% | +1.17% to +1.36% |
| Tiny | 120,000 | +0.99% | +0.40% to +1.02% |
| Standard | 13,688 | +0.66% | +0.37% to +0.84% |
| Eight processes | 13,688 | +3.97% | +3.89% to +4.16% |
| P-space | 11,024 | +1.44% | +1.29% to +1.59% |

These figures use the median of four within-pass throughput changes.
Each change uses total elapsed time across the whole hill for each side.
The [four paired passes](../data/paired.json) matched on all 1,329,400
round outcomes. The adapter also compared every final P-space slot of
both warriors after each P-space pairing. Pair scores matched the saved
pMARS digests. The same small improvements may vary on other CPUs.

## Specialization

The following experiments used the full scan, before the match optimization.
See [their timings](../data/hills.json).

All aMARS variants share the same C wrapper and link one assembly duel
loop. The first three columns show throughput changes from generic.
The fourth isolates the incremental gain from fixing the process limit
once the core size is fixed. The last removes the LDP/STP dispatch entries
and handlers from the fixed build while retaining the per-round scan.

| Workload | Core only | Process cap only | Both | Both vs core only | Remove handlers vs both |
|---|---:|---:|---:|---:|---:|
| Nano | +1.3% | +0.5% | +1.6% | +0.3% | +0.1% |
| Tiny | +6.4% | +5.9% | +6.2% | -0.2% | +0.3% |
| Standard | +4.4% | +1.0% | +5.6% | +1.1% | -1.0% |
| Eight processes | +1.6% | +1.8% | +5.0% | +3.4% | +0.8% |
| P-space | +1.4% | -1.4% | +3.6% | +2.2% | n/a |

Fixing core size accounts for most of the observed gain on Standard
and Tiny. The process cap matters most alongside a fixed core in the
eight-process test, where the assembly can also omit a tie check on
queue wrap. Tiny's generic time ranged from 3.984 to 4.618 seconds.
In the last pass it narrowly beat the fixed build. Small differences
between individual options need more repetitions before drawing conclusions.

### Checking for P-space once

Removing the handlers alone changed median throughput by at most about
1% in either direction. A separate three-pass test compared the full
fixed build with a restricted build that also skips the per-round core
scan. The adapter rejects P-space opcodes when it reads the input before
timing. Every pair score matched the original pMARS reference.

| Workload | Fixed (s) | Prevalidated (s) | Throughput change |
|---|---:|---:|---:|
| Nano | 0.380 | 0.357 | +6.6% |
| Tiny | 3.812 | 3.738 | +2.0% |
| Standard | 4.387 | 4.209 | +4.2% |
| Eight processes | 0.969 | 0.943 | +2.8% |

These are separate runs with their own fixed baseline. The result combines
the scan and handler changes. The scan also checks for unsupported opcodes,
so skipping it requires a guarantee about every loaded instruction. The
paired measurement above keeps all handlers, charges for the match check
and controls for variation between separate executable runs.

## Reproduction

Supply the external warrior directories listed in [the manifest](corpora.json),
the pMARS source directory containing sim.c and generated fMARS sources.
Use Python 3.14 and MinGW-w64 GCC on Windows with logical CPU 6 available.
From the repository root, substitute your local directories for the variables.

~~~powershell
py -3 build.py --python-extension
py -3 benchmarks/hills/prepare.py $warriors
$inputs = "benchmarks/hill-run/inputs"
py -3 benchmarks/hills/run.py $inputs $pmars $fmars
py -3 benchmarks/hills/run.py $inputs $pmars $tinyFmars --tiny
py -3 benchmarks/hills/run.py $inputs $pmars --pspace
py -3 benchmarks/hills/paired.py
py -3 benchmarks/hills/paired.py --handlers
py -3 benchmarks/hills/paired.py --handlers --runtime
~~~

For the handler comparison alone, skip all run.py commands. The paired
script needs only the checked inputs and saved pMARS score digests.
On x86-64 Linux, use `python3` in place of `py -3` for the Python extension,
input preparation and paired commands. Each run writes paired.json under
benchmarks/hill-run/handlers, with subfolders for Linux and runtime mode.
The cross-engine scripts remain Windows-specific.

If the corpora reside in different directories, append one or more corpus
names to each prepare command. It checks source and assembled SHA-256 values.
The benchmark writes scratch files, scores and summaries in
`benchmarks/hill-run`. Use `--resume` only with unchanged binaries and inputs.

To reproduce the earlier specialization experiments, add `--historical`
to each of the three run.py commands. Then run
`py -3 benchmarks/hills/scan.py` for the restricted non-P-space experiment.
The paired test only needs the prepared inputs and the saved score digests.

To generate the two fMARS source trees, apply the patch to insn.scm,
remove the obsolete syncase import for Guile 3 and use [standard.set](standard.set)
or [tiny.set](tiny.set) as corpus.set in the respective tree. Run these
commands in a shell with byte-preserving redirection, using the target GCC
for preprocessing.

~~~sh
guile -s header.scm > fm_types.h
guile -s code.scm < corpus.set > fm_sim_tmp.c
guile -l skel.scm -c '(display includes/defines)' > fm_includes.c
gcc -E -P fm_sim_tmp.c > preprocessed.c
cat fm_includes.c preprocessed.c > fm_sim.c
~~~
