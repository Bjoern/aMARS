# Apple Silicon benchmarks and experiments

## Native duel throughput

All engines ran the same [five workloads](benchmarks/hills/README.md) on one thread, except
that fMARS 0.0.207 has no P-space execution support. Apple Clang 21.0.0
compiled native arm64 binaries with `-O3 -fomit-frame-pointer -fno-strict-aliasing`.
macOS scheduled the thread without CPU pinning.

| Hill | Rounds per pass | Original (s) | New (s) | exMARS (s) | fMARS (s) | vs original | vs exMARS | vs fMARS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Standard | 13,688 | 4.575 | 3.734 | 5.717 | 4.907 | +22.8% | +53.4% | +30.7% |
| Nano | 173,950 | 0.268 | 0.224 | 0.311 | 0.342 | +17.3% | +37.6% | +52.2% |
| Tiny | 120,000 | 3.774 | 3.028 | 4.615 | 4.056 | +24.7% | +51.2% | +31.5% |
| Eight processes | 13,688 | 0.929 | 0.741 | 0.997 | 0.899 | +25.1% | +34.3% | +21.3% |
| P-space | 11,024 | 3.019 | 2.408 | 3.792 | — | +25.2% | +57.5% | — |

Times are seconds per full pass, reported as medians of four
passes with the engine order reversed on alternating passes. Throughput
gains use the median of the four within-pass time ratios. The first
Standard aMARS pass was slower than the second, so we repeated the full
comparison with the same binaries and kept all four observations.
The baseline is the original Apple Silicon port rebuilt alongside the new
engine. See the [final timings](benchmarks/data/apple-m1-final.json),
[intermediate two-loop build](benchmarks/data/apple-m1-duel.json) and
[original four-pass measurement](benchmarks/data/apple-m1.json).

The [adapter](benchmarks/hills/exhaust_adapter.c) times clearing core, loading warriors,
running the rounds and scoring. It excludes process startup, Redcode
assembly, input conversion and fMARS binding. aMARS checks the opcode bound
once per pair. Each engine uses its own default early-exit rules.

Every timed pass reported here reproduced the [pMARS score hashes](benchmarks/data/hills.json)
for all pairs. These checks cover totals for each pair. The separate
`python3 test.py` suite compares individual execution states against exMARS.

## Optimization experiments

Each cell shows the change in throughput against the original ARM64 loop
on that hill. The [screening runs](benchmarks/data/apple-m1-tuning.json) used two
passes per variant with reversed order. Each percentage compares the two
mean elapsed times. Small differences of a few percent can reflect system
load or code layout. The rows are independent comparisons and do not add.

| Change | Nano | Standard | Tiny | Eight processes | P-space |
|---|---:|---:|---:|---:|---:|
| Compile-time hill sizes | -0.9% | +0.0% | +1.3% | +1.5% | +1.7% |
| 16-bit dispatch offsets | -1.9% | -3.9% | -1.6% | -0.3% | -2.5% |
| Multiply-add addresses | +3.4% | +2.6% | +2.4% | +4.1% | +3.1% |
| One indirect dispatch site | +2.5% | +0.4% | +5.0% | +4.7% | +4.5% |
| Read the next queued PC early | +2.3% | +3.2% | +4.1% | +2.4% | +4.7% |
| Separate loops per warrior | +7.6% | +13.7% | +13.3% | +18.1% | +17.3% |
| Separate loops and fixed sizes | +3.2% | +13.2% | +13.3% | +14.2% | +16.1% |
| Separate loops and PC lookahead | +11.3% | +17.8% | +18.6% | +21.4% | +20.3% |

The largest gain came from assigning each player a fixed set of registers
and a private copy of the handlers. This removes six queue-register moves,
a warrior pointer swap and a parity branch per turn. The tradeoff is about
66 KB more in the benchmark executable. The other player's live queue head
can be read early. The instruction itself is fetched after the current turn
because MOV.I may overwrite it. The final loop adds `madd` for six-byte cell
addressing and loads P-space metadata only when needed.

Compile-time dimensions let the test build fold the survival scan threshold
and embed small constants in address and arithmetic instructions. Standard
already keeps both dimensions in registers, and 8,000 does not fit the
ordinary 12-bit immediate in these instructions. Fixed sizes offered no
consistent benefit over the corresponding runtime loops. Only the benchmark
driver builds them. The production executable accepts all hills at runtime.

The historical [Ryzen comparison](README.md#x86-64-cross-engine-comparison)
used Windows, GCC and a different assembly implementation. Even on that
system, fixed sizing contributed about 4.5% on Standard (4.177 s to 3.998 s).
The difference between platforms also depends on the speed of the C
reference. These runs cannot isolate the effect of CPU architecture.

## Native fMARS

The [build helper](benchmarks/hills/apple_fmars.py) generates C from fMARS 0.0.207 in an
ignored directory. It applies the same [DIV/MOD correction](benchmarks/hills/fmars-divmod.patch)
as the Windows comparison, drops the obsolete Guile syncase import and
renames a local `stack_t` typedef that conflicts with Darwin. Standard,
Nano and Eight processes use [standard.set](benchmarks/hills/standard.set) and Tiny uses
[tiny.set](benchmarks/hills/tiny.set).

Clang merged 20 pairs of handler addresses in the initial Standard build.
fMARS uses those addresses as instruction identities in SEQ.I and SNE.I.
That build failed the Standard and Eight processes score checks and its
timings were discarded. A unique inline assembly comment at each generated
label keeps the addresses distinct without adding an instruction. The
[adapter](benchmarks/hills/fmars_adapter.c) verifies address uniqueness before timing.

## Reproduce

From the repository root, use a native arm64 Python with development
headers and the Xcode Command Line Tools. The corpus directory must contain
`94top50`, `nanobm07`, `tinybm04` and `psptop50` with the paths and hashes
in [corpora.json](benchmarks/hills/corpora.json). For a sibling corewar.dev checkout, run

~~~sh
python3 build.py --python-extension
python3 benchmarks/hills/prepare.py ../corewar.dev/warriors_public
python3 benchmarks/hills/apple.py --baseline --trials 4 --fmars ../exMARS/benchmarks/fmars-0.0.207
~~~

Supply a clean fMARS source directory with the portable `fmars.cfg` and
Guile 3 on PATH, or use `--guile /path/to/guile`. Omit `--fmars` to skip
that dependency. The standard command writes `benchmarks/hill-run/apple/results.json`.
Use `--exact` without fMARS to disable early termination.

Run `python3 benchmarks/hills/apple.py --tune --trials 2` to rebuild the
experimental variants and compare them with the baseline, current build
and exMARS. Results and generated assembly go to `benchmarks/hill-run/apple-tuning/`.
Add `--hill nano` for a faster check of all variants on a single workload.
The fixed-size experimental binaries are valid only for their own input hill.
