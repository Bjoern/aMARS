# aMARS

aMARS is a command-line [Core War](https://corewar.co.uk/) simulator for
**Windows x64**. It reads Redcode files, runs battles and reports wins
and ties. The two-player interpreter is written in x86-64 assembly.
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

## When assembly runs

The default assembly build targets two warriors with an 8,000-cell core
and a limit of 8,000 processes each. The cycle limit can vary. The engine
checks the loaded core before each round. It selects the C interpreter for
other core or process settings, other warrior counts or instructions using
P-space (LDP or STP). Warriors always execute inside the simulated core.

For a different hill, compile a separate executable. The build settings
select the assembly path. Supply matching runtime options as well,
because the normal CLI defaults stay the same.

~~~powershell
py -3 build.py --core 80
.\aMARS-c80-p80.exe -s 80 -p 80 -l 5 -d 5 -c 800 -F 40 -r 100 examples\copy.red examples\split.red

py -3 build.py --core 8000 --processes 8
.\aMARS-c8000-p8.exe -s 8000 -p 8 -r 100 examples\copy.red examples\split.red
~~~

The build script accepts core sizes from 16 to 65,535 and process limits
from 1 to 65,535. The build-time process limit defaults to the chosen core
size. Other warriors can declare their own hill requirements with Redcode
assertions.

## Performance

On an AMD Ryzen 9 5900X the assembly engine measured **1.777 times the
simulation throughput** of optimized C exMARS on a 59-warrior 94nop hill.
Both engines agreed on every measured round. This measurement predates
the queue-wrap optimization. A second full comparison measured that change
against the previous aMARS build.

| Separate experiments | Control | Candidate | More rounds per second |
|---|---:|---:|---:|
| Optimized exMARS vs original benchmarked aMARS | 272.768 s | 153.523 s | 77.67% |
| Previous aMARS vs aMARS with queue-wrap detection | 155.752 s | 152.719 s | 1.99% |

Each row totals three passes of all 1,711 unordered pairs with 100 rounds
per pair. Timers exclude startup, parsing and core loading. The second
comparison improved 1,452 pairings and took longer on 259. The figures
describe this machine and workload. See [measurements, pair scores and
reproduction instructions](benchmarks/README.md).

The current build remembers where the last scan found a DAT, DIV or MOD.
Across all 1,711 pairs this reduced cell reads for early tie detection by
**32.1%**. In a separate single pass, it ran **1.93% more rounds per second**
than aMARS before queue-wrap detection. All 171,100 outcomes matched.
The [follow-up measurements](benchmarks/README.md#rechecking-the-last-cell)
isolate the cost of scanning for the 259 pairs that previously slowed down.

A separate [fMARS comparison](benchmarks/README.md#fmars) used 54,752
rounds per pass. aMARS took 15.253 s against 25.952 s for a locally
corrected fMARS 0.0.207, a 70.1% throughput advantage. Unmodified fMARS disagreed with the reference
on 57 pairs.

## How it works

* [duel.S](duel.S) keeps both players' queue pointers in registers. It
  reads the next player's queued program counter early, then fetches the
  actual instruction after the current player has finished writing to core.
* [handlers.py](handlers.py) generates assembly for modifiers and 128
  frequent encodings using a [recorded instruction profile](tuning/profile.json).
  Other supported instructions use the general assembly decoder.
* A round can end early if neither warrior can lose its remaining processes
  before timeout. When a queue head wraps, aMARS can also check whether any
  DAT, DIV or MOD remains. If none remain, no process can die. Only MOV.I
  can copy an opcode, so an absent opcode cannot reappear. Before scanning
  again, aMARS rechecks the last known DAT, DIV or MOD. The scan is
  disabled when twice the process limit is smaller than the core.

## Tests

Build the selected target first. The tests compare the C and assembly
engines across all 7,168 non-P-space encodings, randomized and boundary
cases, process queues and core contents. They also check early ties and
CLI regressions, including P-space fallback.

~~~powershell
py -3 test.py
py -3 test.py --core 80
~~~

The second command requires the 80-cell build shown above. The standard
suite compares 28,676 rounds in exact mode, with additional directed tests.

## Credits and license

aMARS uses the [exMARS](https://github.com/Bjoern/exMARS) CLI and fallback
engine. Its Redcode assembler descends from [pMARS](https://corewar.co.uk/pmars.htm)
through exMARS. The simulator also draws on M. Joonas Pihlaja's Exhaust.
See [credits and source history](CREDITS.md).

Distributed under the [GNU General Public License, version 2 or later](LICENSE)
(GPL-2.0-or-later). Original source notices are retained.
