# aMARS

**An assembly-accelerated [Core War](https://corewar.co.uk/) (ICWS '94) emulator built for maximum single-threaded duel throughput.**

New to Core War? For more information about the game, Redcode, and hills, refer to [corewar.co.uk](https://corewar.co.uk/).

aMARS runs the entire Redcode execution loop—duels, multiwarrior battles, P-space (`LDP`/`STP`), and solo tracing—in hand-tuned native assembly on **Apple Silicon (macOS)**, **Linux x86-64**, and **Windows x86-64**, while staying drop-in compatible with pMARS/exMARS CLI flags and language bindings.

[Performance](#performance) · [Quick Start](#quick-start) · [Libraries & Bindings](#libraries-and-bindings) · [Apple Silicon Log](APPLE.md) · [Optimization Log](EXPERIMENTS.md) · [Library Guide](LIBRARY.md)

The [WebAssembly library](wasm/README.md) runs duels, melee, and solo traces in generated Wasm assembly. Build one module for all hill sizes with `python build.py --wasm`.

## Why choose aMARS?

* **Fastest emulator tested**: **1.82× faster than exMARS** and **1.54× faster than fMARS** on the Standard hill on Apple M1; **1.99× / 1.88× / 4.18× faster** than exMARS / fMARS / pMARS on Ryzen 9 5900X.
* **Complete ICWS '94 in assembly**: Full P-space (`LDP`/`STP` with `PIN`), multiwarrior melee, and solo execution tracing—unlike fMARS, there are no missing P-space features or hill restrictions.
* **Drop-in replacement**: Familiar pMARS/exMARS command-line options plus a thread-safe C library (`libamars`), Python module, and Ruby module with zero runtime dependencies.
* **One binary for every hill**: Run Standard, Tiny, Nano, limited-process, and P-space hills from the same executable via `-s`, `-p`, and `-c`.
* **Bit-for-bit verified**: Differential-tested against the bundled exMARS C interpreter across all 8,064 legal Redcode encodings (32,260+ rounds), with pMARS score-hash checks across all five benchmark hills.

## Performance

Both tables report **median seconds per pass** on a single thread (lower is better). All reported pair scores matched pMARS. Timing includes clearing core, loading warriors, simulation, and scoring, and excludes process startup and Redcode assembly. See [methodology and corpora](benchmarks/hills/README.md).

### Apple Silicon cross-engine comparison

Apple M1, Apple Clang 21.0.0, four alternating passes ([raw timings](benchmarks/data/apple-m1-wide.json), [M1 experiment log](APPLE.md)):

| Hill | Rounds | exMARS (s) | fMARS (s) | aMARS (s) | vs exMARS | vs fMARS |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 13,688 | 5.636 | 4.749 | **3.100** | **+82.0% (1.82×)** | **+53.5% (1.54×)** |
| Nano | 173,950 | 0.302 | 0.339 | **0.198** | **+53.6% (1.54×)** | **+70.6% (1.71×)** |
| Tiny | 120,000 | 4.477 | 3.940 | **2.447** | **+83.4% (1.83×)** | **+61.0% (1.61×)** |
| Eight processes | 13,688 | 0.975 | 0.850 | **0.505** | **+93.2% (1.93×)** | **+68.5% (1.68×)** |
| P-space | 11,024 | 3.677 | — | **1.916** | **+91.8% (1.92×)** | — |

Throughput gains are medians of the four within-pass ratios. Compared to the original ARM64 port, the current engine adds 79% with eight processes and 30–52% on the other hills.

### x86-64 cross-engine comparison

AMD Ryzen 9 5900X (Windows x64, pinned to one logical CPU), MinGW-w64 GCC 16.2.0, three passes ([raw timings](benchmarks/data/current.json), [optimization log](EXPERIMENTS.md)):

| Hill | Rounds | pMARS (s) | exMARS (s) | fMARS (s) | aMARS (s) | vs exMARS | vs fMARS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Standard | 13,688 | 15.436 | 7.335 | 6.928 | **3.693** | **+98.6% (1.99×)** | **+87.6% (1.88×)** |
| Nano | 173,950 | 1.068 | 0.430 | 0.611 | **0.251** | **+71.0% (1.71×)** | **+143.1% (2.43×)** |
| Tiny | 120,000 | 12.938 | 5.641 | 5.555 | **3.022** | **+86.6% (1.87×)** | **+83.8% (1.84×)** |
| Eight processes | 13,688 | 3.344 | 1.443 | 1.087 | **0.672** | **+114.9% (2.15×)** | **+61.7% (1.62×)** |
| P-space | 11,024 | 10.388 | 4.536 | — | **2.485** | **+82.6% (1.83×)** | — |

The `aMARS` column shows the hill-specialized x86-64 build (4.18× faster than pMARS on Standard; the runtime-sized generic loop runs Standard in 3.852 s). fMARS 0.0.207 builds include a local DIV/MOD fix and do not support P-space.

exMARS here is the bundled [optimized fork](https://github.com/Bjoern/exMARS). Compared with the [original exMARS](benchmarks/hills/README.md#original-exmars) from 2019, aMARS is 2.3–3.0× as fast.

### Speed progression across versions

![aMARS speed progression across versions, per hill](benchmarks/progression.svg)

## Quick Start

Python 3 is only needed to build and test; the compiled `aMARS` executable is standalone.

### Apple Silicon (macOS)

Requires native arm64 Python 3 and the Xcode Command Line Tools.

~~~sh
python3 build.py
./aMARS -r 100 -F 4000 examples/copy.red examples/split.red
python3 test.py
~~~

The ARM64 engine uses runtime hill sizes for all workloads—pass `-s`, `-p`, and `-c` at runtime.

### Linux (x86-64, ARM64)

Requires Python 3 and GCC (`build-essential` on Debian/Ubuntu).

~~~sh
python3 build.py
./aMARS -r 100 -F 4000 examples/copy.red examples/split.red
python3 test.py
~~~

On 64-bit ARM, the build uses the same engine as on Apple Silicon. It passes all tests with GCC 13 under QEMU, but has not been run or timed on real ARM Linux hardware yet.

### Windows (x86-64)

Requires Python 3 and 64-bit MinGW-w64 GCC on `PATH`.

~~~powershell
py -3 build.py
.\aMARS.exe -r 100 -F 4000 examples\copy.red examples\split.red
py -3 test.py
~~~

Optional x86-64 build targets:
* **Compact Windows CLI (~172 KB)**: `py -3 build.py --small` builds `aMARS-small.exe` (see [size vs. speed trade-offs](EXPERIMENTS.md#smaller-windows-command-line-build)).
* **Hill specialization**: `py -3 build.py --core 800 --processes 800` specializes `aMARS-c800-p800.exe` for Tiny while still accepting any hill at runtime (see [specialization benchmarks](benchmarks/hills/README.md#specialization)).

### Reading output & common flags

Each warrior prints one row of `wins ties` (in input order). For example, `19 59` and `22 59` mean warrior 1 won 19 rounds, warrior 2 won 22, and 59 were drawn. Pass more than two `.red` files for a multiwarrior battle.

| Option | Meaning |
|---|---|
| `-r 100` | Number of rounds (alternates starting warrior) |
| `-F 4000` | Reproducible placement seed. Use 0 for random placement or any integer from `-d` through 1,073,741,824 inclusive. |
| `-s 8000` | Core size in cells (1–65,535) |
| `-p 8000` | Maximum processes per warrior |
| `-c 80000` | Cycle limit per warrior |
| `-l 100` / `-d 100` | Maximum warrior length / minimum separation |
| `-X` | Disable safe early-tie shortcuts and run every round to completion |

In an ordinary duel, the first offset wraps within the legal range. On Standard, `-F 7901` starts warrior 2 at cell 100. Later rounds use the full seed, so `-F 7901` and `-F 100` can produce different scores. With `-P`, the seed determines the order of placements and starting warriors. In melee it seeds the placement of the whole group.

Example non-standard hill (Nano):

~~~sh
./aMARS -s 80 -p 80 -l 5 -d 5 -c 800 -F 40 -r 100 examples/copy.red examples/split.red
~~~

## Libraries and bindings

Build the shared library or language modules with `build.py` (use `py -3` on Windows):

~~~sh
python3 build.py --library           # libamars.dylib / libamars.so / amars.dll
python3 build.py --python-extension  # Mars Python module (needs Python headers)
python3 build.py --ruby-extension    # Mars Ruby module (needs Ruby headers)
~~~

For multi-threaded C/FFI workloads, create one `amars_context` per worker thread (see [examples/contexts.c](examples/contexts.c) and [LIBRARY.md](LIBRARY.md)). Legacy `ex_*` functions are also exported for existing exMARS callers.

### Solo tracing

Profile a single warrior's execution, read/write spread, and process count in assembly:

~~~python
import Mars
m = Mars.standard(2)
w = m.parse_string(";redcode-94\n;assert 1\nmov.i 0,1\nend\n")
t = m.solo_trace(w, cycles=500)
print(t["unique_writes"], t["write_span"])  # 500 5
~~~

See [solo trace benchmarks](benchmarks/README.md#solo-tracing) (50–65% more traces/s than C).

## Documentation & verification

* **[APPLE.md](APPLE.md)** — Apple Silicon ARM64 engine design, optimization experiments, and native fMARS build notes.
* **[EXPERIMENTS.md](EXPERIMENTS.md)** — x86-64 and ARM64 tuning history, dispatch design, early-tie proofs, and compact Windows build.
* **[benchmarks/README.md](benchmarks/README.md)** & **[benchmarks/hills/README.md](benchmarks/hills/README.md)** — Hill workloads, measurement methodology, specialization, and solo-trace numbers.
* **[IDEAS.md](IDEAS.md)** — Untested optimization ideas.
* **[LIBRARY.md](LIBRARY.md)** — Native C API, thread-safe contexts, and Python/Ruby module usage.

Run `python3 test.py` (or `py -3 test.py`) after building to verify assembly vs. C across 32,260 exact rounds, runtime sizing, solo tracing, early ties (including 200,000 random matches with and without the shortcut), pMARS compatibility, and library exports. Build a standalone C reference binary with `python3 build.py --reference`.

## Credits and license

aMARS builds on the [exMARS](https://github.com/Bjoern/exMARS) CLI, bindings, and match loop; the Redcode assembler descends from [pMARS](https://corewar.co.uk/pmars.htm) and the simulator from M. Joonas Pihlaja's Exhaust. **Bounce with Claude** contributed the Linux port. See [CREDITS.md](CREDITS.md).

Distributed under the [GNU General Public License, version 2 or later](LICENSE) (`GPL-2.0-or-later`).
