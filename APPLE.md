# Apple Silicon benchmarks and experiments

## Native duel throughput

All engines ran the same [five workloads](benchmarks/hills/README.md) on one thread, except
that fMARS 0.0.207 has no P-space execution support. Apple Clang 21.0.0
compiled native arm64 binaries with `-O3 -fomit-frame-pointer -fno-strict-aliasing`.
macOS scheduled the thread without CPU pinning.

| Hill | Rounds per pass | Original (s) | Previous (s) | New (s) | exMARS (s) | fMARS (s) | vs original | vs previous | vs exMARS | vs fMARS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Standard | 13,688 | 4.492 | 3.434 | 3.100 | 5.636 | 4.749 | +45.3% | +11.0% | +82.0% | +53.5% |
| Nano | 173,950 | 0.257 | 0.213 | 0.198 | 0.302 | 0.339 | +30.0% | +7.7% | +53.6% | +70.6% |
| Tiny | 120,000 | 3.669 | 2.721 | 2.447 | 4.477 | 3.940 | +50.2% | +11.0% | +83.4% | +61.0% |
| Eight processes | 13,688 | 0.903 | 0.633 | 0.505 | 0.975 | 0.850 | +78.8% | +25.0% | +93.2% | +68.5% |
| P-space | 11,024 | 2.924 | 2.107 | 1.916 | 3.677 | — | +52.3% | +10.0% | +91.8% | — |

Times are seconds per full pass, reported as medians of four
passes with the engine order reversed on alternating passes. Throughput
gains use the median of the four within-pass time ratios.
Original is the first Apple Silicon port. Previous is the dual-loop engine
with 6-byte core cells at 625e771. Both were rebuilt alongside the new
engine. fMARS used the binaries generated for the preceding measurement.
The laptop ran on AC power with Low Power Mode off. Eight processes was
measured again, in its own four passes, after adding
[longer queues](#longer-queues-for-small-process-limits).
See the [final timings](benchmarks/data/apple-m1-wide.json),
[dual-loop engine](benchmarks/data/apple-m1-final.json),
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
system, fixed sizing contributed about 4.6% on Standard (3.877 s to 3.706 s).
The difference between platforms also depends on the speed of the C
reference. These runs cannot isolate the effect of CPU architecture.

### Second-round duel optimizations

A second tuning pass measured further changes directly against the
first dual-loop engine (2 passes with reversed order per screening variant,
4 passes for the final build; all pair scores verified against pMARS):

| Variant (vs. first dual-loop engine) | Standard | Nano | Tiny | Eight processes | P-space | Geomean | Kept? |
|---|---:|---:|---:|---:|---:|---:|---|
| Pinned `LdispatchA`/`B`, register `nprocs`, full-cycle counter on B, in-place head increment | +2.3% | +0.1% | +3.0% | +3.8% | +1.4% | +2.1% | Yes |
| + Combined 32-bit `ldr w11, [x8]` fetch | +0.3% | -7.5% | +1.2% | -1.9% | +0.4% | -1.6% | No |
| + Handler cleanups (skip `mov x9, x8` on imm-A, 32-bit `SEQ`/`SNE`, constant P-space offset) | +2.4% | -0.6% | +3.5% | +6.7% | +1.7% | +2.7% | Yes |
| + Clustered bodies, shared `br` (`t0`, 3 sites/side) | +4.2% | +0.1% | +5.1% | +9.1% | +7.3% | +5.1% | Superseded |
| + Clustered direct-threading, top 8 encodings (`t8`) | +4.0% | +0.8% | +6.8% | +12.4% | +10.3% | +6.8% | Superseded |
| + Clustered direct-threading, top 64 encodings (`t64`) | -0.3% | -1.1% | +3.4% | +5.8% | +3.0% | +2.1% | No |
| + Clustered direct-threading, top 128 encodings (`t128`) | -1.1% | -1.1% | +2.0% | +0.5% | +1.2% | +0.3% | No |
| + 16-bit unsigned `ldrh` dispatch tables (`t8_u16`, 37 KB vs 74 KB) | -1.6% | +0.9% | +3.7% | +11.4% | +4.6% | +3.7% | No |
| + Branchless non-threaded `DJN`/`JMZ`/`JMN` merged into `Lenqueue` | +5.8% | +2.6% | +8.4% | +5.0% | +6.3% | +5.6% | No |
| **Final (4 passes)**: `t10` clustered direct-threading + faster `decrement` + early-fetch scheduling | **+6.7%** | **+2.5%** | **+7.0%** | **+14.1%** | **+10.5%** | **+8.1%** | **Yes** |

Key takeaways on Apple M1 (Firestorm):

- **Reclaiming three callee-saved registers** (`warTab[0]` is always `x2 - 48`, `earlyExit` stays on the stack, and the rare queue-wrap blocker pointer spills to a local 16-byte frame slot) frees registers to pin both `LdispatchA` and `LdispatchB` permanently (eliminating `adr` on every turn) and keep both players' `nprocs` in `w24`/`w25` (eliminating memory traffic on `SPL`/`DAT`). Counting full cycles on Player B only removes `subs`/`b.ne` from half of all turns.
- **Selective direct-threading + hot-body clustering** hits a clear sweet spot around the top 8–10 encodings (~62% of dynamic ops). Extending private `br x15` sites to 64 or 128 encodings degraded Standard and Nano due to indirect branch predictor contention.
- **Early-fetch scheduling** provided the second major jump: hoisting the opponent's `ldrh [x23, #4]`/`#2` and `ldrsw` dispatch lookup ahead of `step_pc`, queue tail updates, and cycle/wrap bookkeeping hides most of the 8-cycle dependent dispatch chain.
- **What did not work**:
  - A combined 32-bit `ldr w11, [x8]` instruction fetch caused store-to-load forwarding stalls whenever a 16-bit `strh` modified an adjacent/overlapping field of a 6-byte cell (worst on Nano at -7.5%).
  - Unsigned 16-bit `ldrh` dispatch tables halved table footprint (74 KB to 37 KB) but cost 2.5–5.4% because `add x15, disp, x15, lsl #2` adds a cycle on the dispatch critical path.
  - Folding non-threaded `DJN`/`JMZ`/`JMN` into a single branchless `Lenqueue` merged taken (`Ljump`) and fallthrough (`Lnext`) branch histories, costing ~7% on Eight processes and ~4% on P-space.

### Eight-byte core cells

The second-round results above describe an engine with 6-byte cells. Each
turn loaded the opcode, then its handler offset from a 37 KB table. The
current engine pads cells to eight bytes and keeps the offset in the cell.
The changes were screened cumulatively against the 6-byte engine in one
session with two passes per build, reversed order and matching pair scores.
Differences around 1% are within the noise.

| Cumulative change | Standard | Nano | Tiny | Eight processes | P-space | Geomean |
|---|---:|---:|---:|---:|---:|---:|
| 8-byte cells, one load and store for MOV.I | +1.6% | +1.3% | +1.1% | +1.6% | +1.7% | +1.5% |
| + Handler offset stored in the cell | +7.9% | +7.0% | +7.6% | +4.5% | +6.1% | +6.6% |
| + Sentinel cell after core | +11.3% | +7.8% | +11.1% | +8.3% | +10.4% | +9.8% |

These screening runs were on battery power. The table at the top of this
page is a separate four-pass run on AC power.

- Only MOV.I changes an opcode, and it copies all eight bytes, so the offset
  always matches the instruction. Loading a warrior fills it in. Raw callers
  of `sim_mw` get it from the validation scan.
- One offset serves both players because their handlers have the same layout.
  Two instructions that never execute pad player A's dispatch to the size of
  player B's cycle check. `tests/survival.c` compares both tables.
- Shifted adds replace `madd` for addressing. This frees a register for the
  largest field value, which predecrements use when they wrap.
- The cell after core holds the offset of a handler that moves the process to
  cell zero and dispatches again. Sequential execution no longer checks for
  the end of core. A queue can hold that address when a round stops.
- Raising the number of threaded encodings from 10 to 24, specialized
  encodings from 128 to 512, or both changed the geomean by -0.5% to +0.5%.
  The earlier settings remain.

The multiwarrior and solo loops use the same cells but still dispatch
through a table. The x86-64 engines store a handler number instead of an
offset, see the [experiment log](EXPERIMENTS.md#eight-byte-core-cells-on-x86-64).

### Longer queues for small process limits

The x86-64 engine repeats short duel queues in a buffer of up to 2,048 slots
so that they rarely wrap (see the
[experiment log](EXPERIMENTS.md#longer-queues-for-small-process-limits)).
The ARM64 engine now does the same through the shared bridge. Its assembly did
not change. A head that wraps leaves the normal dispatch path, which with
eight processes happened every 17 turns of each warrior.

Each row compares with the engine before this change on the Standard
warriors, using two passes in reversed order. Pair scores matched.

| Process limit | 1 | 2 | 4 | 8 | 16 | 64 | 512 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Throughput | +1.2% | +6.4% | +6.5% | +16.1% | +11.6% | +2.9% | -0.5% |

Buffers of 512, 2,048 and 8,192 slots gave +16.0%, +16.1% and +16.9% with
eight processes. The size used on x86-64 stays. Limits from half the core
size keep the short queue, so Standard, Tiny, Nano and P-space are unaffected.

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

`--baseline` builds the original and previous engines from commit 625e771
in the local Git history.

Run `python3 benchmarks/hills/apple.py --tune --trials 2` to rebuild the
first-round variants from commit 0130792 and compare them with the older
engines, the current build and exMARS. Results and generated assembly go to `benchmarks/hill-run/apple-tuning/`.
Add `--hill nano` for a faster check of all variants on a single workload.
The fixed-size experimental binaries are valid only for their own input hill.
