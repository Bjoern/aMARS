# aMARS

aMARS is a command-line [Core War](https://corewar.co.uk/) simulator for
**Windows x64**. It reads Redcode files, runs battles and reports wins
and ties. Duel and multiwarrior battles run in x86-64 assembly.
The Redcode assembler and general-purpose C simulator come from exMARS.

## Run your first battle

Install Python 3 and 64-bit MinGW-w64 GCC with the GNU assembler. Put
`gcc` on PATH. The build uses only the Python standard library and the
sources in this repository. Tested with Python 3.14 and GCC 16.2.0.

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

The default build creates `aMARS.exe` and `exMARS.exe`, a C reference for
comparison. Both accept the same command-line arguments.

| Option | Meaning |
|---|---|
| `-r 100` | Run 100 rounds. The starting warrior alternates. |
| `-F 4000` | Start the second warrior at 4000 initially and use a deterministic sequence for subsequent rounds. |
| `-s 8000` | Core size in cells. |
| `-p 8000` | Maximum processes per warrior. |
| `-c 80000` | Cycle limit per warrior. |
| `-l 100` | Maximum warrior length. |
| `-d 100` | Minimum starting separation. |
| `-X` | Disable early ties and execute until elimination or timeout. |
| `-E` | Enable safe early ties, the default. |

## Core sizes and warrior counts

One build runs different hills. Pass the core size, process limit and
other hill settings on the command line. For example, the same executable
can run an 80-cell hill and a standard core with eight processes.

~~~powershell
.\aMARS.exe -s 80 -p 80 -l 5 -d 5 -c 800 -F 40 -r 100 examples\copy.red examples\split.red
.\aMARS.exe -s 8000 -p 8 -r 100 examples\copy.red examples\split.red
~~~

For two warriors, the default binary includes a specialized 8,000-cell,
8,000-process loop. Other settings select runtime-sized assembly. To
specialize a different hill, run the following command. The new executable
still accepts other sizes. Supply the hill options at runtime because
compiling a specialization leaves CLI defaults unchanged. See the
[fixed and runtime sizing benchmark](EXPERIMENTS.md#runtime-core-and-process-limits).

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

Build the interface you need with one of these commands.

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

On an AMD Ryzen 9 5900X, aMARS ran **77.67% more rounds per second than
optimized exMARS** in a simulation-only test. Both engines agreed on
every round across all 1,711 pairings of 59 warriors on a 94nop hill.

| Comparison | Rounds per pass | Other simulator | aMARS | aMARS throughput gain |
|---|---:|---:|---:|---:|
| [Optimized exMARS](benchmarks/README.md#assembly-vs-optimized-exmars) | 171,100 | 272.768 s | 153.523 s | 77.67% |
| [fMARS 0.0.207](benchmarks/README.md#fmars) with local DIV/MOD fix | 54,752 | 25.952 s | 15.253 s | 70.1% |

The exMARS times total three passes of simulation only. The fMARS times
are medians of three passes including core clearing, loading and scoring.
Both tests excluded startup and Redcode assembly.

aMARS and the corrected fMARS matched all 1,711 pair scores from
[pMARS 0.9.6-dev](benchmarks/README.md#pmars). Unmodified fMARS differed on
57 pairs. The locally patched pMARS reference took a median of 58.934 s
on the same 54,752 rounds in a separate run with a different GCC version.

See [benchmark methods and results](benchmarks/README.md) for the test
setup and [optimization log](EXPERIMENTS.md) for the experiments behind
the assembly interpreter.

## How it works

* [duel.S](duel.S) keeps both players' queue pointers in registers. It
  reads the next player's queued program counter early, then fetches the
  actual instruction after the current player has finished writing to core.
* [handlers.py](handlers.py) generates assembly for modifiers and 128
  frequent encodings using a [recorded instruction profile](tuning/profile.json).
  Other supported instructions use the general assembly decoder.
* A round can end early if neither warrior can lose its remaining processes
  before timeout in a duel. When a queue head wraps, aMARS can also check whether any
  DAT, DIV or MOD remains. If none remain, no process can die. Only MOV.I
  can copy an opcode, so an absent opcode cannot reappear. Before scanning
  again, aMARS rechecks the last known DAT, DIV or MOD. The scan is
  disabled when twice the process limit is smaller than the core.

## Tests

Build the selected target first. The tests compare the C and assembly
engines across all 8,064 legal encodings, randomized and boundary
cases, process queues and core contents. They also check early ties and
CLI regressions, including shared P-space.

~~~powershell
py -3 test.py
py -3 test.py --core 80
~~~

The second command requires the 80-cell build shown above. The standard
suite compares 32,260 rounds in exact mode, plus tests for different core sizes,
process limits, and up to 36 warriors.

## Credits and license

aMARS uses the [exMARS](https://github.com/Bjoern/exMARS) CLI and fallback
engine. Its Redcode assembler descends from [pMARS](https://corewar.co.uk/pmars.htm)
through exMARS. The simulator also draws on M. Joonas Pihlaja's Exhaust.
See [credits and source history](CREDITS.md).

Distributed under the [GNU General Public License, version 2 or later](LICENSE)
(GPL-2.0-or-later). Original source notices are retained.
