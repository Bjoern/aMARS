# Benchmarks

See the [cross-engine hill benchmarks](hills/README.md) for the comparison
using a common compiler, workload and timer across engines. The [Apple Silicon experiment log](../APPLE.md) covers the M1 port,
eight optimization experiments and native comparisons with exMARS and
fMARS. The separate experiments below use their own workloads and timing
boundaries.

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

| Pass | Optimized exMARS | aMARS | Ratio |
|---|---:|---:|---:|
| 1 | 90.929 s | 51.157 s | 1.7774 |
| 2 | 91.256 s | 51.354 s | 1.7770 |
| 3 | 90.582 s | 51.012 s | 1.7757 |

The assembly engine was faster on 1,710 pairs. All measured outcomes
matched. See [pair scores](data/pairs.csv) and [totals](data/summary.json).

See the [optimization log](../EXPERIMENTS.md) for the assembly builds
used in each experiment and the follow-up tests.

## Running the current comparison

The harness compares the bundled C engine with the current assembly code.
The simulation-only timer excludes checking the warrior code once per pair.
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
| aMARS | 15.253 | 0 |
| fMARS 0.0.207 with local DIV/MOD correction | 25.952 | 0 |
| fMARS 0.0.207 as distributed | 26.014 | 57 |

The local correction changes the generated DIV and MOD operand order
and tests the source divisor for zero. It is an experimental patch, not
an official release. Only the corrected build is used for the throughput
comparison. The reference was a locally patched pMARS 0.9.6-dev build.
Agreement on this corpus does not establish full interpreter equivalence.
See [individual timings](data/fmars.json). The fMARS builds and their
adapters are separate from the bundled benchmark harness.

## pMARS

The pMARS 0.9.6-dev reference used the same 54,752 rounds, placements and
starting orders as the fMARS test. Its three recorded times were 58.934,
59.642 and 58.927 seconds (median 58.934 s). The adapter supplied the
placement schedule. The timed batch included core and queue allocation
per pairing, clearing, loading, simulation and scoring.

This was a separate run on the same Ryzen 9 5900X with GCC 16.1.0.
The aMARS and fMARS run used GCC 16.2.0. The pMARS time provides context
for the score reference. This separate run was used only as a score reference.

## Solo tracing

The [native harness](trace.c) measures complete calls to `sim_solo_trace`
for the same 59 warriors on the 8,000-cell hill. Each warrior runs alone.
The assembly function is loaded from the actual Windows x64 DLL. The C
reference is the bundled exMARS trace implementation built with GCC -O3.
Both include core clearing, warrior loading, P-space setup, execution and
aggregation of all 15 metrics. Source parsing, DLL loading and Python
overhead are outside the timer.

| Cycles per trace | Calls per engine | C seconds | DLL seconds | More traces per second |
|---:|---:|---:|---:|---:|
| 500 | 67,968 | 0.634 | 0.413 | 53.5% |
| 5,000 | 67,968 | 3.697 | 2.462 | 50.2% |
| 80,000 | 8,496 | 6.961 | 4.215 | 65.2% |

Totals cover six passes on logical CPU 6 of a Ryzen 9 5900X. The harness
rotates warrior order and alternates the first engine for each warrior
across passes. Each block contains 192 calls for the shorter budgets or
24 for 80,000 cycles. Each warrior used its full budget. All 15 metrics
matched before timing and at the end of each timed block. Results depend
on the build and workload. See the [experiment log](../EXPERIMENTS.md#solo-tracing)
and [raw block times](data/trace.csv), indexed from zero in corpus.json order.

~~~powershell
py -3 benchmarks/run.py C:\path\to\HILL32 --trace
~~~

This command rebuilds amars.dll and writes block timings to benchmarks/trace-run.
