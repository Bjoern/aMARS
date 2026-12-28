# aMARS

**aMARS is the fastest published [Core War](https://corewar.co.uk/) emulator
we’ve tested in single-threaded duels.** It led every [benchmark workload](#performance)
on both Apple Silicon and x86-64. On the Standard hill, aMARS ran **63% more
rounds per second than exMARS on an Apple M1** and **81% more on a Ryzen 9 5900X**.

aMARS runs on **macOS on Apple Silicon, Linux x86-64 and Windows x86-64**.
The command-line simulator reads Redcode files, runs battles and reports wins
and ties. All Redcode instructions, including P-space operations `LDP` and
`STP`, run in assembly for duels, multiwarrior battles and solo traces.
The CLI, native library, Python module and Ruby module all use these loops.
C handles Redcode assembly, match setup, scoring, memory management and
language bindings. The exMARS C interpreter is compiled only for testing
and comparison.

[Benchmark tables](#performance) · [Apple Silicon experiments](APPLE.md) · [Optimization log](EXPERIMENTS.md) · [Library guide](LIBRARY.md)

## Run your first battle

On Apple Silicon, use native arm64 Python 3 and the Xcode Command Line
Tools. On Linux, install Python 3 and GCC (the `build-essential` package
on Debian and Ubuntu). Run these commands from the repository directory.

~~~sh
python3 build.py
./aMARS -r 100 -F 4000 examples/copy.red examples/split.red
python3 test.py
~~~

On macOS, `--library` builds `libamars.dylib`. On Linux it builds
`libamars.so`. The extension modules need the Python or Ruby development
headers. The [Apple Silicon harness](APPLE.md) compares
native arm64 engines. The x86-64 cross-engine harness runs on Windows,
and the paired handler tests run on Linux and Windows. Both parsers use signed 32-bit Redcode
expression arithmetic, including overflow checks.

On Windows, install Python 3 and 64-bit MinGW-w64 GCC with the GNU assembler. Put
`gcc` on PATH. The build uses only the Python standard library and the
sources in this repository. Tested with Python 3.14 and GCC 16.2.0 on Windows.

~~~powershell
git clone https://github.com/Bjoern/aMARS.git
cd aMARS
py -3 build.py
.\aMARS.exe -r 100 -F 4000 examples\copy.red examples\split.red
~~~

The example prints two rows, one per warrior in input order. Each row
reports **wins and ties**. Both warriors survive all 100 rounds here.

~~~text
0 100
0 100
~~~

For a match with wins, rows of `19 59` and `22 59` mean the first warrior won 19
rounds, the second won 22 and 59 were drawn. The two rows share the ties.

The default build creates only aMARS. Python is needed to build it and run
the test suite. You can run battles directly from the executable.

On Windows, run `py -3 build.py --small` to create `aMARS-small.exe`
alongside `aMARS.exe`. The smaller CLI retains all battle options, including
multiwarrior fights and P-space. It uses one compact duel loop for all core
sizes and process limits. Choose these at runtime with `-s` and `-p`.
The standard build includes specialized loops and expanded instruction
handlers for higher throughput. The library and language bindings are
unchanged.

| Option | Meaning |
|---|---|
| `-r 100` | Run 100 rounds. The starting warrior alternates. |
| `-F 4000` | Start the second warrior at 4000 initially and use a deterministic sequence for subsequent rounds. |
| `-s 8000` | Core size in cells. |
| `-p 8000` | Maximum processes per warrior. |
| `-c 80000` | Cycle limit per warrior. |
| `-l 100` | Maximum warrior length. |
| `-d 100` | Minimum starting separation. |
| `-X` | Disable the default safe early ties and execute until elimination or timeout. |

## Core sizes and warrior counts

One build runs different hills. Pass the core size, process limit and
other hill settings on the command line. For example, the same executable
can run an 80-cell hill and a standard core with eight processes.

~~~powershell
.\aMARS.exe -s 80 -p 80 -l 5 -d 5 -c 800 -F 40 -r 100 examples\copy.red examples\split.red
.\aMARS.exe -s 8000 -p 8 -r 100 examples\copy.red examples\split.red
~~~

On Apple Silicon the duel, melee and solo loops all use runtime sizes.
The `--core` and `--processes` build options select the test dimensions and
output name there. Use `-s` and `-p` to change the hill at runtime.

On x86-64, the default binary includes a specialized 8,000-cell,
8,000-process loop. Other settings select runtime-sized assembly. To
specialize a different hill, run the following command. The new executable
still accepts other sizes. Supply the hill options at runtime because
compiling a specialization leaves CLI defaults unchanged. See the
[specialization measurements](benchmarks/hills/README.md#specialization).

~~~powershell
py -3 build.py --core 80 --processes 80
.\aMARS-c80-p80.exe -s 80 -p 80 -l 5 -d 5 -c 800 -F 40 -r 100 examples\copy.red examples\split.red
~~~

Build-time specializations accept 16 to 65,535 cells and 1 to 65,535
processes. The process limit defaults to the chosen core size at build
time. Runtime assembly uses 16-bit fields and supports up to 65,535 cells.
Choose settings that fit all warriors and their Redcode assertions.

Pass additional warrior files for a multiwarrior battle. The assembly
scheduler rotates through surviving warriors and adjusts the remaining
turns after each elimination. Both schedulers support LDP and STP,
including shared P-space with PIN. Rounds containing STP run without
early tie shortcuts to preserve writes for the next round.

## Native libraries

Build the interface you need with one of these commands. On Linux and macOS,
replace `py -3` with `python3`.

~~~powershell
py -3 build.py --library
py -3 build.py --python-extension
py -3 build.py --ruby-extension
~~~

For parallel matches, give each worker its own [native context](LIBRARY.md#independent-contexts).
Each context keeps its own warriors and hill settings. A single process
can run standard and nano battles at the same time.

~~~c
amars_context *standard = amars_create(8000, 80000, 8000, 100, 100);
amars_context *nano = amars_create(80, 800, 80, 5, 5);
/* Check both pointers, then load warriors and run matches on each. */
amars_destroy(nano);
amars_destroy(standard);
~~~

See the [complete C example](examples/contexts.c) for loading Redcode,
fighting and tracing. Use one context per worker and wait for its last call
to finish before destroying it.

Existing [exMARS DLL callers](LIBRARY.md#legacy-exmars-interface) can keep
using the shared `ex_*` interface. Python and Ruby keep the exMARS module
name and API. See the [native API guide](LIBRARY.md).

## Solo tracing

Run a warrior alone in an empty core to measure how it spreads. After
building the Python extension, try this from the repository directory.

~~~python
import Mars
m = Mars.standard(2)
w = m.parse_string(";redcode-94\n;assert 1\nmov.i 0,1\nend\n")
t = m.solo_trace(w, cycles=500)
print(t["unique_writes"], t["write_span"])  # 500 5
~~~

The imp writes to 500 distinct cells across five of the 64 sectors.
The [assembly trace loop](solo_loop.inc) records execution, reads, writes,
addressing side effects and process counts. It accepts a warrior or a
loaded handle. See [trace measurements](benchmarks/README.md#solo-tracing)
for the comparison with C.

## Performance

Both tables show **median seconds per pass** on one thread. Lower times
are better. The last column gives the aMARS throughput divided by
exMARS throughput. Compare engines within each table. The two
machines used different compilers and operating systems.

Both suites used the same warriors, placements and starting orders.
All reported pair scores matched pMARS. Timing includes clearing core,
loading warriors, simulation and scoring. It excludes startup and Redcode
assembly. The 8,000-cell hills sample four placements per pair.
The eight-process workload replays the Standard warriors.
The fMARS 0.0.207 builds include a DIV/MOD correction and lack P-space
support. See the [hill settings and methodology](benchmarks/hills/README.md).

### Apple Silicon cross-engine comparison

On the Apple M1, aMARS ran **1.63× as many Standard rounds per second
as exMARS** and **1.39× as many as fMARS**. The optimized loop improved
throughput by 23–40% over the original ARM64 port across the five hills.

| Workload | Rounds | exMARS | fMARS | Original aMARS | Optimized aMARS | vs exMARS |
|---|---:|---:|---:|---:|---:|---:|
| Nano | 173,950 | 0.322 | 0.360 | 0.273 | 0.223 | 1.46× |
| Tiny | 120,000 | 4.903 | 4.250 | 3.997 | 2.958 | 1.66× |
| Standard | 13,688 | 5.983 | 5.080 | 4.791 | 3.663 | 1.63× |
| Eight processes | 13,688 | 1.058 | 0.929 | 1.003 | 0.713 | 1.48× |
| P-space | 11,024 | 3.951 | n/a | 3.147 | 2.265 | 1.75× |

Apple Clang 21.0.0 built all three engines for macOS. We reversed the
engine order on alternate passes and took the median of four throughput
ratios. The [M1 experiment log](APPLE.md) explains why
the production build uses separate warrior loops, pinned dispatch tables,
register process counts, selective direct-threading, early-fetch scheduling
and multiply-add addressing while keeping hill sizes configurable at runtime.
See the [raw M1 timings](benchmarks/data/apple-m1-final.json).

### x86-64 cross-engine comparison

On the Ryzen 9 5900X, the fixed-size build ran **1.81× as many Standard
rounds per second as exMARS**, **1.74× as many as fMARS** and **3.96×
as many as pMARS**. MinGW-w64 GCC 16.2.0 built the Windows binaries.
The [three-pass comparison](benchmarks/data/current.json) used compact
handlers. The last column compares the median times for fixed-size aMARS
and exMARS.

| Workload | Rounds | pMARS | exMARS | fMARS | aMARS generic | aMARS fixed | vs exMARS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nano | 173,950 | 1.094 | 0.428 | 0.598 | 0.326 | 0.330 | 1.30× |
| Tiny | 120,000 | 13.030 | 5.694 | 5.509 | 3.671 | 3.510 | 1.62× |
| Standard | 13,688 | 15.835 | 7.221 | 6.950 | 4.177 | 3.998 | 1.81× |
| Eight processes | 13,688 | 3.345 | 1.434 | 1.085 | 0.862 | 0.820 | 1.75× |
| P-space | 11,024 | 10.497 | 4.522 | n/a | 2.849 | 2.713 | 1.67× |

On x86-64, generic reads core size and process limit at runtime. Fixed compiles both
into the duel loop. Both check the warriors once per match and support
P-space. The default x86-64 executable specializes 8,000 cells and
8,000 processes. For repeated Tiny runs, build
with `py -3 build.py --core 800 --processes 800` and use
`-s 800 -p 800 -c 8000 -l 20 -d 20` at runtime.

The default x86-64 build selects expanded handlers for cores of **800
cells or fewer** or when either warrior contains LDP or STP. Other duels
use compact handlers. [Paired tests](benchmarks/hills/README.md#expanded-instruction-handlers)
on Windows showed about **21% more throughput on Nano**, **9% on Tiny**
and **3% on the P-space hill** with expanded handlers. The two large
non-P-space tests showed little benefit.

See the [benchmark index](benchmarks/README.md) and [optimization log](EXPERIMENTS.md).

## How it works

* On Apple Silicon, [duel.S](arm64/duel.S) gives each warrior its own
  dispatch loop and queue registers. It reads the next queued program
  counter early and uses multiply-add for cell addresses.
  [engine.S](arm64/engine.S) handles multiwarrior battles and solo traces. The
  [ARM64 generator](arm64/generate.py) uses the same opcode ordering,
  modifier mappings and execution profile as the x86-64 generator.
  The solo loop records trace events in assembly and C totals the sectors.

* On x86-64, [duel.S](duel.S) keeps both players' queue pointers in registers. It
  reads the next player's queued program counter early, then fetches the
  actual instruction after the current player has finished writing to core.
* [handlers.py](handlers.py) builds a compact set of 128 handlers from
  a [recorded profile](tuning/profile.json). The expanded set has 252
  handlers per warrior. It covers every MOV.I mode pair and shares code
  between equivalent DAT, SPL and DJN encodings. Other encodings use the
  general assembly decoder.
* Before a match, aMARS validates opcodes, modifiers and fields and checks
  for LDP and STP. It reuses that information for each fresh round. This preserves
  P-space writes and avoids scanning the whole core at startup each round.
  [Paired measurements](benchmarks/hills/README.md#per-match-opcode-checks)
  cover all five workloads.
* A round can end early if neither warrior can lose its remaining processes
  before timeout in a duel. When a queue head wraps, aMARS can also check whether any
  DAT, DIV or MOD remains. If none remain, no process can die. Only MOV.I
  can copy an opcode, so an absent opcode cannot reappear. Before scanning
  again, aMARS rechecks the last known DAT, DIV or MOD. The scan is
  disabled when twice the process limit is smaller than the core.

## Tests

Build the selected target first. `test.py` builds the C reference separately
and checks the CLI and native library symbols with `nm`. To build
a standalone reference CLI, run `python3 build.py --reference` on Linux or macOS, or
`py -3 build.py --reference` on Windows. The resulting `exMARS` or
`exMARS.exe` accepts the same battle options as aMARS.

The tests compare the C and assembly engines across all 8,064 legal
encodings, randomized and boundary
cases, process queues and core contents. They also check early ties and
CLI regressions, including shared P-space.

~~~powershell
py -3 test.py
py -3 test.py --core 80
~~~

On Windows the first command also builds and checks the small CLI.
The second command requires the 80-cell build shown above. The standard
suite compares 32,260 rounds in exact mode, plus tests for different core sizes,
process limits, and up to 36 warriors. The low-level scheduler and solo
trace tests include a one-cell core and all legal encodings.

## Credits and license

aMARS uses the [exMARS](https://github.com/Bjoern/exMARS) CLI and match code.
The Redcode assembler descends from [pMARS](https://corewar.co.uk/pmars.htm)
through exMARS. The simulator also draws on M. Joonas Pihlaja's Exhaust.
**Bounce with Claude** contributed the Linux patch.
See [credits and source history](CREDITS.md).

Distributed under the [GNU General Public License, version 2 or later](LICENSE)
(GPL-2.0-or-later). Original source notices are retained.
