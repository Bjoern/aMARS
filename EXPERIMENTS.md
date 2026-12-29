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
30–54%, and longer queues for small process limits brought eight processes to
79%. Compile-time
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

Each core cell has an eight-byte trace record. Matching the core
stride lets an instruction mark a cell by adding a constant pointer
difference. Four byte lanes record execution, reads, writes and addressing
increments or decrements. The SSE2 reduction sums the lanes by sector
after the last turn. Scratch storage grows from one to eight bytes per
cell (64,000 bytes for a standard hill). The normal duel and multiwarrior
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

## Looking up the next handler a turn ahead

Hardware counters on a Ryzen 9 5900X showed about 16.5 cycles, 36
instructions and 0.30 mispredicted branches per Standard turn. Front-end
and back-end stalls explained under three of those cycles. Much of the rest
appears to be wrong-path work while a mispredicted dispatch waits to resolve.

Each turn now looks up the handler for the following turn. By the time a
jump executes, its queue, core and table loads have usually finished. The
opponent's queue head cannot change in between, and only MOV.I writes
opcodes, so MOV.I compares its destination with the opponent's next address
and repeats the lookup on a match. `tests/schedules.c` covers this case for
all addressing modes.

The same change gives each hot handler a private tail, since a taken branch
cost about two cycles. It also aligns hot handlers to 64 bytes, moves
decrement wraps out of line, uses one load for single-field DJN and stores
duel queue positions as negative offsets so that the addition detects a wrap.

| Hill | Cycles per turn, before | After | Mispredicts, before | After | Windows throughput |
|---|---:|---:|---:|---:|---:|
| Standard | 16.54 | 15.67 | 0.301 | 0.327 | +1.9% |
| Tiny | 16.77 | 16.32 | 0.277 | 0.307 | +2.0% |
| Nano | 20.37 | 19.90 | 0.361 | 0.400 | +1.8% |
| Eight processes | 14.62 | 14.47 | 0.178 | 0.195 | -0.5% |
| P-space | 14.33 | 13.83 | 0.199 | 0.227 | +4.3% |

Cycle counts come from one user-mode run per build under WSL (median of
three for P-space). Windows
figures are medians of paired ratios of the default build, over 5 passes
(24 for Nano and Eight processes). The clock speed drifted by several
percent between Windows runs, so treat those as approximate. All pair
scores matched pMARS. The default executable grew from 1,493,504 to
1,690,860 bytes. The small build skips the alignment
and uses [compact dispatch tables](#compact-dispatch-tables).

Hill-specialized builds gained less over the same starting commit, 625e771:
+1.2% on Standard, +2.2% on Nano, +3.5% on Tiny, +0.4% with eight processes and
+2.3% on P-space (medians of 3 paired passes, 9 for Nano and eight
processes). The [README comparison](README.md#x86-64-cross-engine-comparison)
improved by more, because its previous timings predated the
[expanded handlers](#expanded-duel-handlers).

Variants that did not help:

| Change | Result |
|---|---|
| Private dispatch for only the top 0, 10, 24 or 60 encodings | Up to 26% more cycles. The M1 preferred about 10 |
| 32-bit loads and stores for every pointer update | About 3% more cycles on Standard. Partial store forwarding was rare |
| Expanded handlers on every hill | No measurable change |
| Handlers spread 512 bytes apart instead of 64 | 1.3-2.7% more cycles on four hills. Instruction fetches from L2 stayed below 0.02 per turn |
| 32-bit offsets in the dispatch tables | 1,200,876-byte default and 225,280-byte small executable, but 0.6-4.6% more cycles in the default build |

## Eight-byte core cells on x86-64

The Apple Silicon engine gained from [8-byte cells](APPLE.md#eight-byte-core-cells),
so the x86-64 engines now use them too. They were tried in two steps:

1. Cells grow from six to eight bytes. Addressing needs one `lea` instead of
   two, and MOV.I copies a cell with one 64-bit load and store.
2. The two spare bytes hold a handler number. Many encodings share a handler,
   so the 9,216-entry dispatch tables shrink to 295 entries. All four
   duel engines use the same numbers, so the loader does not need to know which
   one will run. MOV.I copies the number with the opcode.

Cycles per turn on a Ryzen 9 5900X, cross-compiled with Clang and counted
under WSL. The first column is one run, the others are the
mean of two:

| Hill | 6-byte cells (0e87052) | 8-byte cells | With handler numbers | Fewer cycles |
|---|---:|---:|---:|---:|
| Standard | 15.63 | 15.17 | 15.10 | 3.4% |
| Tiny | 16.37 | 15.63 | 15.56 | 5.0% |
| Nano | 19.89 | 19.36 | 19.42 | 2.4% |
| Eight processes | 14.51 | 14.09 | 14.08 | 3.0% |
| P-space | 13.84 | 13.34 | 13.30 | 3.9% |

Hill-specialized Windows builds gained 3.2% on Standard, 1.9% on Tiny, 4.3% on
Nano, 4.7% with eight processes and 2.5% on P-space (medians of three paired
passes, [raw timings](benchmarks/data/current.json)). All pair scores matched
pMARS.

- A Standard core grows from 48 to 64 KB, twice the L1 data cache. L1 fills
  from L2 rose from 0.20 to 0.25 per turn, but three fewer instructions
  per turn outweighed them.
- Handler numbers gave no measurable speedup, because the turn-ahead lookup
  already hides the table load. They reduced the default executable from
  1,690,860 to 979,343 bytes and the small one from 225,280 to 172,032.
- The small build runs 2.5-6.4% more turns per cycle than with 32-bit offsets.
- Solo traces first got slower: 500-cycle calls took about 30% longer, mostly
  in the final sum over the larger trace buffer. Summing two cells per SSE2
  vector fixed this. Pooled seconds, mean of two runs before and after:
  0.416 and 0.403 at 500 cycles, 2.395 and 2.331 at 5,000 and 4.506 and 4.104 at 80,000.
- `benchmarks/run.py` links the C reference and the assembly into one program
  with a shared core, so its C engine is now built with 8-byte cells as well.

A [sentinel cell after core](#sentinel-cells-after-core-on-x86-64) did not help
on x86-64.

## Longer queues for small process limits

With eight processes, aMARS mispredicted 0.197 jumps per turn against 0.112
for fMARS, although both had about the same rate on Standard. The two
warriors share a ring of only 17 queue slots, so its heads and tails wrap
every few turns. Each wrap jumped to a correction and back, which disturbs the
jump history that the branch predictor uses.

Duels with small process limits now repeat the ring in a buffer of up to
2,048 slots, so it rarely wraps. The turn itself has no extra instructions.
After the round, the bridge moves the live entries to their ordinary slots.
Limits from half the core size keep the short ring, because the engine looks
for early ties when a queue wraps.

Standard warriors with 8,000 cells on a Ryzen 9 5900X, counted under WSL:

| Process limit | Cycles per turn, before | Conditional move | Longer queue |
|---:|---:|---:|---:|
| 8 | 14.08 | 13.71 | 12.61 |

Total cycles relative to the previous engine at other limits, prototype with
2,048 slots: -2.9% at 2, -5.5% at 4, -6.5% at 16 and -2.4% at 64.

- With eight processes, mispredictions fell to 0.119 per turn. Hill-specialized
  Windows builds ran 13% faster (median of three paired passes, [raw
  timings](benchmarks/data/current.json)). The small build needs 10% fewer cycles.
- The other four hills changed by less than 0.5% in cycles.
- A conditional move for the wrap also reduced mispredictions, to 0.139, but it
  costs instructions on every turn and was 3% slower at 64 processes.
- Buffers of 256 and 512 slots were up to 3% slower than 2,048.
- A longer queue on Nano (80 processes) cost 4-30% more cycles, because ties
  were noticed later.

`tests/schedules.c` covers queues that wrap often and limits lowered after the
allocation. The ARM64 engine uses the same buffer and gained
[16% with eight processes](APPLE.md#longer-queues-for-small-process-limits).

## Sentinel cells after core on x86-64

Tried and not adopted. The [M1 engine](APPLE.md#eight-byte-core-cells) gained
about 3% from a cell after core whose handler rewinds the PC. The x86-64
prototype used two such cells, so that a skip in the last cell also lands on
one. This removed the end-of-core check from every turn.

The code is on the branch
[experiment/x86-sentinel](https://github.com/Bjoern/aMARS/tree/experiment/x86-sentinel),
based on the engine measured here. It may be worth timing on other CPUs.

Per turn on a Ryzen 9 5900X, counted under WSL. Instructions are for the plain
build. Cycles are means over four builds, with zero, three, six or nine bytes
of padding before the dispatch jump:

| Hill | Instructions, before | With sentinels | Cycles, before | With sentinels | Change |
|---|---:|---:|---:|---:|---:|
| Standard | 34.2 | 32.6 | 15.19 | 15.23 | +0.3% |
| Tiny | 37.6 | 36.0 | 15.59 | 15.71 | +0.8% |
| Nano | 37.5 | 35.9 | 19.55 | 19.47 | -0.4% |
| Eight processes | 37.0 | 35.6 | 12.70 | 12.72 | +0.2% |
| P-space | 34.7 | 33.2 | 13.33 | 13.13 | -1.5% |

- The compare and its branch are almost free here. The branch is hardly ever
  taken, so it is predicted well and does not delay other work.
- Mispredictions depend on where the dispatch jumps are within their 64-byte
  blocks. On Tiny they ranged from 0.291 to 0.310 per turn between the four
  sentinel builds. The plain sentinel build was 2.3% slower than the engine
  there, and the one with three bytes of padding 0.8% faster.
- One sentinel with a check for longer skips performed the same as two.
- With two cells, all tests passed on Windows and Linux. Only the
  default configuration was timed, not the small build.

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

The optional `py -3 build.py --small` target produced a 299,520-byte CLI
(now 172,032, see [below](#compact-dispatch-tables)).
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

### Compact dispatch tables

This was replaced by [handler numbers](#eight-byte-core-cells-on-x86-64), which
reduced the small build further, to 172,032 bytes.

The small build stored 32-bit offsets in its dispatch tables, which also
removed their relocation records. Private handler tails had grown it from
300,032 to 334,336 bytes. The new tables reduced it to 225,280 bytes for one
more addition per lookup. The default build kept 64-bit addresses, because
offsets cost it 0.6-4.6% more cycles.

Cycles per turn of the small configuration on the Ryzen 9 5900X, one run
each, cross-compiled with Clang and counted under WSL. All pair scores of
the final version matched pMARS.

| Hill | Original | Private tails and turn-ahead lookup | With compact tables | Change from original |
|---|---:|---:|---:|---:|
| Standard | 17.09 | 16.78 | 16.92 | -1.0% |
| Tiny | 18.13 | 17.88 | 18.67 | +3.0% |
| Nano | 24.40 | 24.13 | 25.43 | +4.2% |
| Eight processes | 14.74 | 14.62 | 14.90 | +1.1% |
| P-space | 15.43 | 15.33 | 15.57 | +0.9% |

## Further x86-64 hot-path experiments

Six follow-up x86-64 ideas were evaluated against the cleaned 8-byte-cell,
long-queue baseline on Windows x64 (Ryzen 9 5900X pinned to logical CPU 6,
MinGW-w64 GCC 16.2.0 `-O3 -std=gnu17 -fomit-frame-pointer -fno-strict-aliasing`,
early ties and per-match opcode checks enabled).

Initial screening used five suites assembled from `corewar-rl` Koenigstuhl
warriors; final selection and verification used the five canonical hill
corpora (`94top50`, `nanobm07`, `tinybm04`, `psptop50`, and `94top50` at eight
processes) in both a single-process per-pair alternating harness (`ld -r` +
`objcopy --redefine-syms`, 3–5 passes, round-by-round outcome checks) and the
full cross-engine `benchmarks/hills/run.py` suite ([raw timings](benchmarks/data/current.json)).

### Kept: preserve `r11` across all hot handlers

Non-`.I` `MOV` and `LDP` never needed operand B's value, yet were not marked
`cached=1` (and `LDP` also loaded B needlessly), causing a redundant
`load_target`. For `ADD`, `SUB`, `MUL`, `DIV`, `MOD`, `SLT`, `SEQ`, `SNE` and
`STP`, `r8` is dead once operand A is loaded, so loading operand B into `r8d`
keeps the turn-ahead handler in `r11` intact for every hot handler. Hot `SEQ.I`
and `SNE.I` load 8-byte cells into `r10` and `r8` and compare the low 48 bits
(`a`, `b`, `in`) with `xor r10,r8; shl r10,16`, replacing two word loads and
two compares.

Per-pair alternating medians (and pass ranges) on the five canonical corpora.
All round outcomes matched pMARS, and the full `test.py` suite passed:

| Canonical hill | `keep_r11` (hill-specialized) | `keep_r11` (generic 8000/8000) | `+ reuse_head` (specialized, rejected) | `+ reuse_head + cluster` (specialized, rejected) |
|---|---:|---:|---:|---:|
| Standard (`94top50`) | **+0.51%** (+0.23..+0.60%) | **+0.87%** (+0.52..+1.00%) | +0.48% (+0.08..+0.61%) | +0.34% (-0.12..+0.39%) |
| Tiny (`tinybm04`) | **+0.27%** (+0.23..+1.47%) | **+0.10%** (-0.13..+0.17%) | +0.37% (+0.01..+1.59%) | +0.87% (+0.86..+1.73%) |
| Nano (`nanobm07`) | **+0.01%** (-0.38..+0.24%) | -0.14% (-0.23..+0.01%) | +1.33% (+0.96..+1.53%) | +1.88% (+1.67..+1.88%) |
| Eight processes (`94top50`) | **+1.05%** (+0.96..+1.61%) | **+2.11%** (+1.47..+3.17%) | -0.17% (-0.41..+0.01%) | -3.66% (-3.92..-3.33%) |
| P-space (`psptop50`) | **+0.39%** (+0.27..+0.46%) | **+0.68%** (+0.65..+0.72%) | +0.50% (+0.22..+0.73%) | +1.48% (+1.45..+2.04%) |

`keep_r11` alone improved or held flat on every canonical hill in both the
hill-specialized and generic 8000/8000 builds, and brought the hill-specialized
Eight-processes build past 2× exMARS (`0.683 s`, 2.04× exMARS / 1.60× fMARS).

### Tried and not adopted

| Change | Result | Why |
|---|---|---|
| Reuse `[r13+\head]` from `fast_copy` in `fetch` (`reuse_head`) | Canonical: Nano +1.33%, P-space +0.50%, Tiny +0.37%, Standard +0.48%, Eight processes **-0.17%** (down from +1.05%) | Splits the fused `cmp r9,[r13+\head]` micro-op into `mov rax,[r13+\head]; cmp r9,rax`, costing ~1.2% on Eight processes |
| Frequency-cluster hot handlers (`profile.json` order, `.p2align 6`) | Canonical on top of `keep_r11 + reuse_head`: Nano +1.88%, P-space +1.48%, Tiny +0.87%, Standard +0.34%, Eight processes **-3.66%** (and -2.02% on generic LP screening) | Packing the hottest handlers consecutively created BTB/branch-predictor contention on eight-process `94top50` |
| Defer `movzx ecx,[rbx+2]; address r9,rbx` out of `fetch` into handlers that need B | Screening: Standard +0.65%, LP +0.29%, P-space +0.88%, Tiny **-0.82%**, Nano **-1.94%** | Computing `r9` before `jmp rdx` overlaps the `[rbx+2]` load with dispatch and retires it before indirect-branch mispredictions (highest on Nano and Tiny) |
| Check `nprocs >= ebp` instead of `ebp < limit` in `fast_split` | Screening: Nano +2.74%, LP +0.55%, Standard -0.10%, Tiny **-0.82%**, P-space **-2.28%** | Replaces an immediate register compare with a memory load of `[rsp+nprocs0]` on the branch critical path, triggering store-to-load forwarding stalls on back-to-back `SPL`s |
| 32-byte hot-handler alignment (`.p2align 5`) with clustering | Screening: Standard +0.52%, LP -0.63%, Tiny -1.05%, P-space -1.81%, Nano **-7.99%** | Splitting hot handlers across 64-byte Zen 3 fetch/uop-cache windows hurts indirect-branch targets |
| 16-bit relative offsets in `solo.S`'s `trace_table` (18 KB vs 72 KB) | Per-warrior paired: 500 cycles **+14.07%**, 5,000 cycles +1.12%, 80,000 cycles **-7.31%** | Smaller table cuts cold L1D misses right after the 64 KB trace-flag sweep at 500 cycles, but the extra `add` on the dispatch path costs 7.3% on long traces |
