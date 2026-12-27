# Benchmarks

## Assembly vs optimized exMARS

The original test used one native Windows x64 process on an AMD Ryzen 9
5900X. The thread was pinned to logical CPU 6. MinGW-w64 GCC 16.2.0 built
both engines using -O3 and -fomit-frame-pointer. The desktop remained
available to background processes.

The 59 warriors in [the manifest](corpus.json) yield 1,711 unordered pairs
without self-play. All warriors were checked for the absence of LDP and STP.
Each pair used 100 deterministic placements from -F 4000, alternating
starting player. Settings were 8,000 cells, 8,000 processes, 80,000 cycles,
maximum warrior length 100, minimum separation 100 and default safe early
ties. Three shuffled passes gave 513,300 measured rounds per engine.

After warm-up, each engine ran the same ten rounds in a block. The order
reversed between blocks. Each engine went first five times per pair. The
clock surrounded sim_mw, including queue setup and early-exit checks but
excluding startup, assembly, resetting and loading the core, and output.
The harness checks the winner or tie after each round. The throughput ratio
is total control time divided by total candidate time.

| Pass | Optimized exMARS | aMARS before queue-wrap scan | Ratio |
|---|---:|---:|---:|
| 1 | 90.929 s | 51.157 s | 1.7774 |
| 2 | 91.256 s | 51.354 s | 1.7770 |
| 3 | 90.582 s | 51.012 s | 1.7757 |

The assembly engine was faster on 1,710 pairs. All measured outcomes
matched. See [pair scores](data/pairs.csv) and [totals](data/summary.json).

## Quicksilver vs Red Dragon

The exception produced 19 Quicksilver wins, 22 Red Dragon wins and 59 ties.
In 55 ties, every DAT disappeared while no DIV or MOD remained. exMARS
could then prove a tie. The original aMARS continued running. In a separate
trace, disabling this exit in exMARS added 3,688,714 MOV.I instructions.

The current assembly engine checks for the same condition when a queue
head wraps. It detected 53 of the ties before timeout. In paired tests
of this matchup over ten repeats of 100 rounds, the new build took
234.5 ms against 338.9 ms for the previous assembly build. In a separate
comparison, it took 236.6 ms against 314.3 ms for optimized exMARS.

The same full-hill schedule as above compared the two assembly versions.
All outcomes matched the earlier run. The new build was faster on 1,452
pairs and slower on 259. Small per-pair differences can include timing noise.

| Pass | Previous aMARS | With queue-wrap scan |
|---|---:|---:|
| 1 | 51.955 s | 50.942 s |
| 2 | 51.894 s | 50.892 s |
| 3 | 51.903 s | 50.884 s |

See [every pair ranked by seconds saved](data/gains.csv). The 1.99%
throughput gain is relative to the previous assembly version. The two
experiments have separate baselines.

## Rechecking the last cell

Only 42 of the 259 slower pairs took longer in all three original passes.
To isolate the scan cost, we switched scanning on and off in one executable
over four shuffled passes of those pairs. We then repeated the experiment
with scanning enabled, switching the new location cache on and off.
Each comparison used the same placements and alternating block order as
above. Negative changes mean less simulation time.

| Group | Scan vs disabled | Cached vs original scan |
|---|---:|---:|
| All 259 | +0.041% | -0.043% |
| 39 with at least 100,000 cell reads per 100 rounds | +0.466% | -0.343% |
| Other 220 | -0.006% | -0.010% |

The 39 pairs stood out in a separate untimed profile. In 37 of them,
the scan never proved a tie. Rechecking the last known DAT, DIV or MOD
reduced the group's elapsed time in each of the four passes. See the
[259 individual results](data/rechecks.csv). Each percentage column
compares elapsed time with its own control.

Across the full hill, the cache reduced cell reads for these checks from
167,937,252 to 113,947,014. Early tie counts and skipped turns matched
for every pair. In one fresh pass, the current build took 52.978 s against
53.998 s for aMARS before queue-wrap detection. The original 259 pairs
gained 0.20% in pooled throughput, though 96 individually took longer.
The 1.93% full-hill gain and the earlier 1.99% share the same baseline
version. Neither measures the incremental benefit of the cache alone.

## Running the current comparison

The harness compares the bundled C engine with the current assembly code.
Historical results above describe the indicated versions. Provide a folder
with the 59 original .red files named in corpus.json. The script checks
SHA-256 hashes, including line endings. Warrior sources are not bundled.

From the repository root with Python, GCC, nm and objcopy on PATH, run

~~~powershell
py -3 benchmarks/run.py C:\path\to\HILL32 --smoke
py -3 benchmarks/run.py C:\path\to\HILL32
~~~

Smoke mode checks one pair after the warm-up. The full run writes an
input record, execution schedule, per-block timings, a pair table and
summary under benchmarks/run. Copy those files elsewhere before repeating
a run if you want to keep them. The thread uses CPU 6 or the first available
CPU when CPU 6 is outside the process affinity mask. No tournament software
is needed.

## fMARS

fMARS 0.0.207 generates specialized C code for a selected set of Redcode
instructions and addressing modes. The local builds used the union of
the instruction sets from the standard and nano benchmarks. This test
used only the standard 59 warriors and 1,711 pairs. All engines received
the same preassembled instructions and 16 deterministic placements per
pair, with both starting orders. For k from 0 to 15, the second position
was 100 + ((487 * k + 3900) mod 7801).

This is a different timing boundary from the 100-round tests. Each native
adapter timed 54,752 rounds including core clearing, loading, simulation
and scoring. Launch, assembly and output were excluded. The process thread
was pinned to CPU 6 on the same Ryzen 9 5900X. The three passes rotated
engine order. All builds used MinGW-w64 GCC 16.2.0 with -O3,
-fomit-frame-pointer and -fno-strict-aliasing.

| Engine | Median seconds | Pair scores differing from the saved pMARS reference |
|---|---:|---:|
| aMARS with queue-wrap scan | 15.253 | 0 |
| fMARS 0.0.207 with local DIV/MOD correction | 25.952 | 0 |
| fMARS 0.0.207 as distributed | 26.014 | 57 |

The local correction changes the generated DIV and MOD operand order
and tests the source divisor for zero. It is an experimental patch, not
an official release. Only the corrected build is used for the throughput
comparison. The reference was a locally patched pMARS 0.9.6-dev build.
Agreement on this corpus does not establish full interpreter equivalence.
See [individual timings](data/fmars.json). The fMARS builds and their
adapters are separate from the bundled benchmark harness.
