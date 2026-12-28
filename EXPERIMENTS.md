# aMARS optimization log

This log records changes to the assembly interpreter. Each experiment
has its own control and workload. See the [benchmark methods](benchmarks/README.md)
for hardware, timings and comparisons with other simulators.

## Apple Silicon

The [M1 experiment log](APPLE.md#optimization-experiments)
compares three rounds of ARM64 optimizations against the original port on
five hills. Giving each warrior its own loop, reading the opponent’s queued
address early and using `madd` for six-byte cell addresses gave an initial
17–25% gain. Pinning both dispatch tables and process counts in registers,
counting full cycles on Player B only, selectively direct-threading the top
10 frequency-clustered encodings, and hoisting the opponent's instruction
fetch and dispatch lookup over queue bookkeeping added another 8% geomean,
for 23–40% over the original ARM64 port. Eight-byte core cells that
store their handler offset and a sentinel cell after core then raised this to
30–54%. Compile-time
hill sizes gave no consistent advantage, so the production loop keeps
runtime sizing. The log includes the [native fMARS build fixes](APPLE.md#native-fmars)
and [reproduction commands](APPLE.md#reproduce).

## x86-64 instruction dispatch and branch prediction

We tested two dispatch tables covering the 13-bit encoding space, with
specialized handlers for the [128 most frequent encodings](tuning/profile.json).
Separate dispatch sites let the branch predictor follow each warrior's
instruction stream. We tried conditional moves for queue wrapping, moving
wrap code out of line, changing fall-through order, and inlining MOV.I
stores with separate dispatch sites.

The selected design keeps rare queue wraps and postincrement resets out
of line and specializes common SPL, DJN and DAT paths. All prototypes
passed the initial 14,340-round differential test. The screening runs
used different pair samples, so their times cannot be combined.

## Queue lookahead

During common MOV.I and SPL handlers, aMARS reads the other warrior's
next queued address into r11. It waits until the current turn finishes
before reading the instruction at that address, since MOV.I can overwrite
it. This overlaps a memory load with useful work and preserves turn order.

We also tried explicit prefetch, reusing immediate opcodes, loading both
operand fields together, extending lookahead to DAT and DJN, and reusing
a register for predecrement. The last two together came within 0.2% of
the simpler lookahead in screening, so we kept the simpler version.

| Three-pass median | Without lookahead | With lookahead |
|---|---:|---:|
| Simulation only, 118 pairs x 200 rounds | 7.784 s | 7.430 s |
| Command line including startup, 59 pairs x 300 rounds | 7.212 s | 6.989 s |

Pair scores matched in both tests. We discarded an earlier test because
its include path selected the C interpreter. The corrected test verified
the call to the assembly routine in each binary.

## Builds used for external comparisons

The [optimized exMARS comparison](benchmarks/README.md#assembly-vs-optimized-exmars)
used aMARS with queue lookahead, before queue-wrap tie detection. The
[fMARS comparison](benchmarks/README.md#fmars) used queue-wrap detection
before the last-cell cache. These measurements describe the builds tested.

## Quicksilver vs Red Dragon

Quicksilver vs Red Dragon was the only pair where optimized exMARS won
the original timing comparison. The matchup produced 19 Quicksilver wins, 22 Red Dragon wins and 59 ties.
In 55 ties, every DAT disappeared while no DIV or MOD remained. exMARS
could then prove a tie. The original aMARS continued running. In a separate
trace, disabling this exit in exMARS added 3,688,714 MOV.I instructions.

The first queue-wrap implementation checks for the same condition when a queue
head wraps. It detected 53 of the ties before timeout. In paired tests
of this matchup over ten repeats of 100 rounds, the new build took
234.5 ms against 338.9 ms for the previous assembly build. In a separate
comparison, it took 236.6 ms against 314.3 ms for optimized exMARS.

The 1,711-pair exMARS benchmark schedule compared the two assembly versions.
All outcomes matched the earlier run. The new build was faster on 1,452
pairs and slower on 259. Small per-pair differences can include timing noise.

| Pass | Previous aMARS | With queue-wrap scan |
|---|---:|---:|
| 1 | 51.955 s | 50.942 s |
| 2 | 51.894 s | 50.892 s |
| 3 | 51.903 s | 50.884 s |

See [every pair ranked by seconds saved](benchmarks/data/gains.csv). The 1.99%
throughput gain is relative to the previous assembly version. The exMARS comparison used a separate baseline.

## Rechecking the last cell

Only 42 of the 259 slower pairs took longer in all three original passes.
To isolate the scan cost, we switched scanning on and off in one executable
over four shuffled passes of those pairs. We then repeated the experiment
with scanning enabled, switching the new location cache on and off.
Each comparison used the same placements and alternating block order as
the full-hill comparison. Negative changes mean less simulation time.

| Group | Scan vs disabled | Cached vs original scan |
|---|---:|---:|
| All 259 | +0.041% | -0.043% |
| 39 with at least 100,000 cell reads per 100 rounds | +0.466% | -0.343% |
| Other 220 | -0.006% | -0.010% |

The 39 pairs stood out in a separate untimed profile. In 37 of them,
the scan never proved a tie. Rechecking the last known DAT, DIV or MOD
reduced the group's elapsed time in each of the four passes. See the
[259 individual results](benchmarks/data/rechecks.csv). Each percentage column
compares elapsed time with its own control.

Across the full hill, the cache reduced cell reads for these checks from
167,937,252 to 113,947,014 (32.1% fewer). Early tie counts and skipped turns matched
for every pair. All 171,100 round outcomes matched. In one fresh pass, the cached build took 52.978 s against
53.998 s for aMARS before queue-wrap detection. The original 259 pairs
gained 0.20% in pooled throughput, though 96 individually took longer.
The 1.93% full-hill gain and the earlier 1.99% share the same baseline
version. Neither measures the incremental benefit of the cache alone.

## Runtime core and process limits

Should all duels use a runtime size? A fixed size lets the CPU use an
immediate displacement to wrap an address. The runtime loop loads the
core length and process limit from the call frame. Both use the same
dispatch generator, lookahead and early tie logic.

The [three-pass test](benchmarks/data/sizes.json) used the same 59 warriors,
1,711 pairs and alternating ten-round blocks as the exMARS comparison.
Both engines used 8,000 cells and 8,000 processes. One always selected
the runtime loop. Each pass simulated 171,100 rounds per engine.

| Pass | Fixed size | Runtime size |
|---|---:|---:|
| 1 | 53.109 s | 55.847 s |
| 2 | 54.990 s | 57.948 s |
| 3 | 54.972 s | 57.962 s |
| Total | 163.071 s | 171.757 s |

Runtime sizing took 5.33% more simulation time (5.06% lower throughput).
All outcomes agreed and all pair scores matched the saved C reference.
This comparison was timed before refreshing the parser and bindings from
exMARS. The assembly loops were identical to the ones retained. Other
core sizes and multiwarrior matches were tested for correctness only.

Keep both loops in the same binary. Use the fixed loop automatically
when the settings match. To repeat the test with the current sources,
supply the same corpus as in the [benchmark guide](benchmarks/README.md).

~~~powershell
py -3 benchmarks/run.py C:\path\to\HILL32 --sizes
~~~

The summary and pair table under benchmarks/sizes label the two engines
fixed and runtime. In the underlying blocks.csv, the harness stores fixed
timings in ex_ticks and runtime timings in asm_ticks.

## Solo tracing

Each core cell has a six-byte trace record. Matching the six-byte core
stride lets an instruction mark a cell by adding a constant pointer
difference. Four byte lanes record execution, reads, writes and addressing
increments or decrements. The SSE2 reduction sums the lanes by sector
after the last turn. Scratch storage grows from one to six bytes per
cell (48,000 bytes for a standard hill). The normal duel and multiwarrior
loops do no trace bookkeeping.

The first statically linked comparison reached 1.66 times C throughput
at 80,000 cycles. A revised harness with multiple cycle budgets measured
1.48 times at that limit. Duplicating dispatch, specializing core size,
pruning operand loads and reordering decoders by frequency gave no clear
improvement over the original runtime-sized implementation. The
[final DLL measurements](benchmarks/README.md#solo-tracing) use the
public native entry point and exclude language binding overhead.

## Checking opcodes once per match

The [specialization experiment](benchmarks/hills/README.md#specialization)
showed little benefit from removing LDP and STP handlers alone. Removing
the full pre-round core scan as well looked promising, but the restricted
test excluded validation cost and its separate runs varied in speed.

The shipping match loop checks all participating warrior instructions once
and passes an exclusive upper bound on the opcode to each freshly loaded
round. DAT fills the rest of the core. MOV.I can only copy an existing
opcode. A bound that includes STP disables early termination even if
the instruction is initially unreachable. The check is per match so
replacing a warrior or reusing a context cannot reuse stale information.
Low-level calls with arbitrary core contents still use the original scan.

The [paired experiment](benchmarks/hills/README.md#per-match-opcode-checks)
kept both P-space opcodes and included classification inside the timer.
Median throughput rose by 0.66% on Standard, 0.99% on Tiny, 1.27% on Nano,
1.44% on P-space and 3.97% with eight processes. Shorter fights leave the
initial scan a larger fraction of total time. The separate queue-wrap
survival check still inspects the live core when needed.

## Expanded duel handlers

The 128 profile-selected handlers covered 74.6% of measured Nano dispatches
and 99.7% on Standard. The expanded set adds MOV.I mode pairs and reuses
code for DAT and SPL where their modifiers do not affect execution.
Predecrement and postincrement side effects are preserved. DJN.X and DJN.I
can use DJN.F because all three decrement and check both fields.

[Four paired passes per configuration](benchmarks/hills/README.md#expanded-instruction-handlers)
on Windows and Ubuntu under WSL favored expansion on Nano, Tiny and the
P-space corpus. The 8,000-cell Standard and eight-process results were
small or mixed. Each build includes both handler sets for its specialized
and runtime-sized loops, at the cost of a larger binary. Selection occurs
once per duel round, with the P-space information normally already known
from the per-match opcode check. No instruction-level branch is needed.

## Separate production and reference interpreters

Production builds select the assembly bridge at compile time. This removes
the old source injection step and excludes the C duel, general and solo
instruction loops. The test suite checks the resulting symbols and builds
a separate C interpreter for state comparisons. The standalone reference
CLI is available with `build.py --reference`.

The bridge accepts one-cell cores, strips loader flags from raw core images
and rejects invalid execution settings, start addresses or instructions.
Raw callers get a full validation scan. Prepared matches validate warrior
fields and modifiers during the existing opcode check. When a previous
survivor count is too large for a field, the bridge reduces it modulo the
core size before LDP can read it. Scoring still records the full count.

### Measuring the fallback removal

[Raw timings and unstripped sizes](benchmarks/data/fallback.json) compare
11a79d0 with a reconstructed control. We restored the queue setup and
C fallback from 082af61 while keeping the newer assembly, automatic handler
selection and prepared warrior checks. Both ran the battles in assembly.
The measurements preceded removal of the -E switch.

Two Windows tests used the [five hills](benchmarks/hills/README.md) with
startup excluded, four passes and alternating order. All pair scores
matched the pMARS digests. The first test alternated per pair in one
process, using hill-specific builds and identical assembly addresses.
It also checked individual outcomes and final P-space. Other builds ran
concurrently during part of this test. The second test alternated separate
benchmark executables per pass with the default 8,000-cell, 8,000-process
specialization.

| Hill | Shared assembly, median throughput change | Separate executables, median throughput change |
|---|---:|---:|
| Nano | -1.15% | +1.76% |
| Tiny | +0.51% | +0.18% |
| Standard | +0.14% | +3.94% |
| Eight processes | -0.53% | +4.00% |
| P-space | +0.38% | +0.61% |

Dividing total control time by total new time gave +0.10% and +1.60%
respectively. Standard gained in all four separate runs. Other hills
changed sign between runs. Code placement and timing noise could affect
these results, so there is no clear general speedup from removing the
fallback.

The Windows CLI shrank from 1,514,666 to 1,494,016 bytes with the same
handler sets. The Linux CLI shrank from 3,350,448 to 3,338,056 bytes.
The older Windows CLI at 082af61 was 803,872 bytes. Adding expanded
handlers and dispatch tables in the same update outweighed the savings.

## Smaller Windows command-line build

On Windows x86-64 with MinGW-w64 GCC 16.2.0, the default executable was
1,493,504 bytes. Stripping symbols alone reduced it to 1,379,840 bytes.
Much of the file consists of assembly handlers, tables of 64-bit addresses
and the relocation records for those addresses.

The optional `py -3 build.py --small` target produced a 299,520-byte CLI.
It links the runtime-sized compact duel engine and multiwarrior scheduler,
omits the library-only solo trace, and uses `-Os -flto -s`. The CLI still
supports all Redcode instructions. The default executable retains its
specialized loops and automatic handler selection.

The Windows [hill adapter](benchmarks/hills/exhaust_adapter.c) ran with
the corresponding build flags, prepared matches and early ties enabled.
The default build specialized 8,000 cells and 8,000 processes. Two passes
reversed the order of the binaries on each hill. All pair scores matched
the stored pMARS digests. Throughput change uses total default time divided
by total small-build time, minus one. These short runs exclude CLI startup
and parsing and give approximate differences.

| Hill | Default seconds | Small seconds | Small throughput change |
|---|---:|---:|---:|
| Nano | 0.272, 0.272 | 0.329, 0.325 | -16.9% |
| Tiny | 3.308, 3.291 | 3.585, 3.550 | -7.5% |
| Standard | 3.888, 4.168 | 4.017, 4.186 | -1.8% |
| Eight processes | 0.886, 0.916 | 0.889, 0.946 | -1.8% |
| P-space | 2.838, 2.725 | 2.990, 3.067 | -8.2% |
