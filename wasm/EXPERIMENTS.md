# Wasm interpreter experiments

Tested on Windows x86-64 in headless Chrome 159 (V8) and Firefox 162 (SpiderMonkey). The [per-pass times](timings.csv) use stable engine names. In runs 1–5 the default was `original`. Run 6 rebuilt both engines with `schedule` as the default. Every warm-up and timed pass matched exMARS. See the [benchmark description and corpus](README.md#browser-comparison) for the setup.

## Melee

Median milliseconds for 600 rounds across 30 overlapping groups, six alternating passes per engine after warm-up. The last column divides original time by schedule time.

| Run | Browser | Players | exMARS | Original | Schedule | Pipeline | Schedule speedup |
|---|---|---:|---:|---:|---:|---:|---:|
| 2 | Chrome | 4 | 861.5 | 754.3 | 685.8 | 654.4 | 1.100× |
| 2 | Firefox | 4 | 837.0 | 704.5 | 625.5 | 612.5 | 1.126× |
| 5 | Chrome | 8 | 1319.2 | 1162.8 | 905.6 | 936.8 | 1.284× |
| 5 | Firefox | 8 | 1354.5 | 1284.5 | 1111.0 | 1105.0 | 1.156× |
| 6 | Chrome | 4 | 977.5 | 779.9 | 752.9 | — | 1.036× |
| 6 | Firefox | 4 | 772.5 | 689.0 | 608.5 | — | 1.132× |

Schedule reads the next queue head early and skips storing unchanged process counts. Pipeline reads the next head, tail and count early and alternates between two copies of the dispatch loop. Pipeline won the first four-player comparison by 2–5% over schedule, with mixed results at eight players. Schedule adds only 64 bytes to the universal module compared with about 19 KB for pipeline. Chrome's eight-player times dropped sharply partway through run 5. Treat that speedup as especially uncertain.

## Short trials

Speedup over original for the first 20 warriors, four alternating passes. Each pass covers 570 duel rounds, 200 four-player melee rounds and 200 solo traces. Values below 1 mean lower throughput. Tail-call rows use run 4. Other rows use run 3. Run 1 was an initial tail and schedule comparison.

| Variant | Chrome duel | Melee | Solo | Firefox duel | Melee | Solo |
|---|---:|---:|---:|---:|---:|---:|
| tail | 0.595 | 0.622 | 0.977 | 0.551 | 0.639 | 0.657 |
| lean | 0.639 | 0.629 | 0.935 | 0.698 | 0.869 | 0.828 |
| mask | 1.147 | 1.127 | 1.126 | 1.010 | 0.992 | 0.961 |
| compact | 0.863 | 0.934 | 0.927 | 0.927 | 0.910 | 0.765 |
| address | 0.998 | 0.976 | 0.981 | 1.006 | 1.006 | 0.976 |
| blockers | 0.970 | 0.995 | 0.976 | 1.064 | 1.047 | 0.973 |
| simd | 1.181 | 1.100 | 1.041 | 1.069 | 1.049 | 0.805 |
| prefetch | 0.941 | 0.939 | 1.081 | 1.060 | 1.100 | 0.980 |

Both tail-call builds end each handler with `return_call_indirect`. Lean keeps round constants in memory to reduce argument passing. This improved melee timings, especially in Firefox. Neither beat the existing `br_table`.

Mask pads shared process queues to a power of two. Compact uses six-byte cells with a decode table. Address skips unused operand work. Blockers tracks DAT, DIV, MOD and STP to allow more early ties. SIMD vectorizes core clearing and trace reduction. Prefetch uses one pipeline dispatch site. These trials are exploratory. For example, mask leaves solo scheduling unchanged, yet its Chrome solo time differed substantially. No browser-specific build is needed for the default.

## Reproduce the original trials

From the project root, choose the variants to build. Each is checked against the C interpreter before its benchmark binary is written. Mask uses a padded reference for physical queue offsets. The experimental builds are independent changes to the original interpreter.

```sh
python build.py --wasm
python build.py --wasm-reference
python wasm/experiments.py original pipeline prefetch tail lean mask compact address blockers simd
deno run -A wasm/serve.mjs path/to/94nop firefox --melee --compare=original
deno run -A wasm/serve.mjs path/to/94nop chromium "C:/Program Files/Google/Chrome/Application/chrome.exe" --melee --compare=original
```

For either browser, use `--melee --players=8 --compare=original,pipeline,prefetch` for larger groups. Try `--all --quick --compare=original,tail,lean` or `--all --quick --compare=original,mask,compact,address,blockers,simd,prefetch` for the short trials. The server reports each variant relative to the current default. Divide the original median by the variant median to compare with the table.

## SIMD and power-of-two queues with the new scheduler

The [long runs](scheduler-timings.csv) compare three independent builds against the current default on the same Windows machine. All four aMARS builds use the new scheduler. SIMD enables SIMD128 for clearing core and reducing solo trace flags. Mask rounds the shared queue capacity up to a power of two and wraps offsets with a bitwise AND. The combined build enables both changes. The default is 140,176 bytes and the combined build is 140,576 bytes.

Each row covers ten timed passes after one warm-up per engine. Each pass uses all 30 warriors with 2,610 duel rounds, 600 melee rounds or 600 solo traces. The five engines run in forward and reverse order, rotating the starting position after each pair of passes. Each engine occupies every position twice. All results matched exMARS. The three experimental modules also passed the state checks before benchmarking.

SIMD, Mask and Both show median default time divided by median variant time. Wins count passes where Both finished faster than the default. The last column compares Both with exMARS. Values above 1 indicate higher throughput.

| Browser | Workload | SIMD | Mask | Both | Wins | Both vs exMARS |
|---|---|---:|---:|---:|---:|---:|
| Chrome | duel | 1.008 | 0.924 | 0.929 | 2/10 | 1.318 |
| Chrome | 4-player melee | 0.957 | 0.949 | 0.928 | 3/10 | 1.368 |
| Chrome | solo | 1.065 | 1.014 | 1.066 | 8/10 | 1.297 |
| Chrome | 8-player melee | 1.010 | 1.007 | 0.999 | 2/10 | 1.274 |
| Firefox | duel | 0.978 | 1.001 | 0.970 | 0/10 | 1.678 |
| Firefox | 4-player melee | 0.985 | 1.012 | 1.006 | 8/10 | 1.304 |
| Firefox | solo | 0.736 | 0.905 | 0.731 | 0/10 | 1.321 |
| Firefox | 8-player melee | 0.994 | 1.027 | 1.005 | 8/10 | 1.242 |

The earlier Chrome duel and melee gains did not persist. SIMD alone won all ten Chrome solo passes but lost all ten Firefox solo passes. Mask leaves the solo queue logic unchanged, so the solo difference for Mask cannot be attributed to masked queue increments. These are whole-module measurements on one machine. Keep the existing default for a single cross-browser deployment.

### Default aMARS vs exMARS in Chrome

Both engines ran as WebAssembly in a Chrome 159 worker. These medians come from the default and exMARS columns of the same long runs. The default finished faster in all ten passes of each workload. Timings exclude compilation and Redcode assembly.

| Workload | Rounds or traces per pass | aMARS (ms) | exMARS (ms) | Throughput ratio |
|---|---:|---:|---:|---:|
| Duel | 2,610 | 1,123.2 | 1,592.5 | 1.418× |
| 4-player melee | 600 | 532.0 | 784.3 | 1.474× |
| 8-player melee | 600 | 1,049.2 | 1,338.4 | 1.276× |
| Solo | 600 | 494.2 | 600.9 | 1.216× |

### Repeating the long runs

Build the default and reference as above. Run the following from the project root, then repeat both browser commands with `--melee --players=8` in place of `--all`. Long mode uses complete forward and reverse rotations until it has at least ten passes.

```sh
python wasm/experiments.py schedule-simd schedule-mask schedule-both
deno run -A wasm/serve.mjs path/to/94nop firefox --all --long --compare=schedule-simd,schedule-mask,schedule-both
deno run -A wasm/serve.mjs path/to/94nop chromium "C:/Program Files/Google/Chrome/Application/chrome.exe" --all --long --compare=schedule-simd,schedule-mask,schedule-both
```

## Hot-loop, operand, and round-setup optimizations (2026-12-29)

Built on top of the `Schedule` default (`140,374` bytes) and measured on Windows x86-64 in Deno (V8) against both the previous aMARS Wasm build and the exMARS C Wasm reference. All variants passed the 3-hill differential state check (`wasm/check.py` at `8000/8000`, `800/8`, and `80/80`: 16,130 duel cases, 32,484 solo cases, and 8,064 melee cases each) as well as `wasm/test.mjs`.

### Retained changes (`169,418` bytes)

1. **Unrolled duel locals & full-cycle counting** (`wasm/duel.py`, `wasm/wasm_bridge.h`): Bound Player 0 directly to `(head, tail, n)` and Player 1 to `(head2, tail2, other)`, eliminating the six local swaps per turn, decrementing full `cycles` once per pair, and writing queue pointers directly back to `first`/`second` on exit.
2. **Duel queue-head lookahead** (`wasm/duel.py`): Preload the opponent's next PC (`next_ip = *other_head`) before dispatching the current turn. Earlier this regressed by ~4% under high register pressure; after freeing dead locals and removing swaps it won 5/5 A/B passes (**1.043×** on Standard duel).
3. **Static `.bss` `wasm_core` for duel and melee (dynamic `core` kept for solo)** (`wasm/duel.py`, `wasm/wasm_bridge.h`, `vendor/exmars/sim.c`): Placing the 512 KiB core buffer (`_Alignas(4096) insn_t wasm_core[65536]`) in `.bss` (zero `.wasm` file bytes) lets `wasm_duel` and `wasm_melee` use 0-based byte offsets with constant `memarg.offset` relocations (`wasm_core+off`), freeing `core` and `end` across the entire `br_table`. Keeping dynamic `core`/`end` pointers in `wasm_solo` avoids a 27–38% solo regression observed in Chrome and Firefox when `wasm_solo` used static `wasm_core` offsets (4K-aliasing with `stack_flags` + large LEB128 offsets).
4. **Sinking dead pre-dispatch loads & fallthrough epilogue** (`wasm/duel.py`): Moved `ip->in` into `generic`, only pre-capture `ip->b` (`off`) when A can mutate memory and B reads `ip->b`, moved `next = wrap(ip + 8)` out of `turn()`, sunk `w->nprocs` into `split`/`die` in `melee`, and reordered `turn()` blocks so `$done` → `$enqueue` falls straight through to the next turn.
5. **In-place `MOV.I` `dat` optimization** (`wasm/duel.py`): Extract `a->in` from the already-loaded `i64` source cell (and fold `a_is_dat` to `0` statically for `#` immediate sources), and replace the 48 inlined `if (dat == 0)` tie-exit blocks with a single shared `$last_dat` target (`br_if`).
6. **Minimal operand loads, single-load `DJN`, coalesced `i32`/`i64` ops, and handler coalescing + Nano/Tiny/LP coverage** (`wasm/duel.py`, `wasm/freq.set`): Load only the field(s) used by each modifier; skip reloading `b` in `DJN` unless B's postincrement can alias that field; use `i64.load`/`i64.shl 16`/`i64.eq` for `SEQ.I`/`SNE.I`, single `i32.load`/`i32.store` (and `i32.rotl 16`) for `.F`/`.X` moves/compares/branches and `DJN.F` (`!= 65537`); skip dead indirect target wraps for side-effect-only `DAT`/`SPL`/`JMP`/`NOP` operands; normalize equivalent modifiers (`dat.*`, `spl.*`, `jmp.*`, `nop.*`, `djn/jmz/jmn .{x,i}`, `add/sub/mul/div/mod/slt .i`) and non-side-effect B-modes of `DAT`/`SPL`; and added 22 top missing Nano/Tiny/LP forms (mostly `mov.i` indirect pairs, `djn.f $ }`, and `dat.f` modes) to `wasm/freq.set`.
7. **Scalar SWAR solo trace reduction** (`vendor/exmars/sim.c`): Replaced the per-cell 64-bit division loop with a 64-bin loop (`(coresize * bin + 63) >> 6`), 8-byte zero-word skipping, and native `i64.popcnt` (no SIMD128). On short sparse traces (5,000 × 10 cycles), solo trace time dropped from `57.1` to `14.8` ms (**3.86×**).
8. **Warrior predecoding in `amars_load`, fixed-hill constant `span`, & JS wrapper cleanup** (`vendor/exmars/fighter.c`, `match.c`, `sim.c`, `wasm/duel.py`, `wasm/fighter-client.mjs`): Pre-pack `insn_t` and predecode `.handler`, `ops`, and `non_dat` once in `amars_load` so per-round loading in `mars_match` and `sim_solo_trace` is 1–2 `memcpy`s (`memory.copy`); embed `span = size * 8` alongside `size` and `limit` in fixed-hill (`--core`/`--processes`) builds; cache typed-array views and avoid per-call object/array allocations in `fighter-client.mjs`.
9. **Correctness fixes**: Added the `nWarriors >= coreSize` `lastresult %= coresize` guard in `wasm/wasm_bridge.h` (matching `bridge.inc`), added a regression test in `wasm/test.mjs`, and added `_Alignas(8)` on `insn_t` for `AMARS_WASM`.

### Cross-browser 30-warrior `94nop` results (Chrome 159 & Firefox 162)

Measured with `wasm/serve.mjs path/to/94nop <browser> --all --compare=baseline` across all 30 Standard warriors (six alternating passes after warm-up; all results matched exMARS on every pass). `Baseline` is the prior `140,374`-byte `Schedule` build.

| Browser | Workload (30w `94nop`) | exMARS | Baseline aMARS | New aMARS | vs Baseline | vs exMARS |
|---|---|---:|---:|---:|---:|---:|
| Chrome 159 (V8) | Duel (2,610 rds) | 1,514.2 ms | 1,017.1 ms | **995.1 ms** | **1.022×** (6/6) | **1.522×** |
| Chrome 159 (V8) | Melee 4p (600 rds) | 767.3 ms | 525.1 ms | **492.9 ms** | **1.065×** (6/6) | **1.556×** |
| Chrome 159 (V8) | Solo (600 traces) | 577.4 ms | 491.7 ms | **321.1 ms** | **1.531×** (6/6) | **1.798×** |
| Firefox 162 (SpiderMonkey) | Duel (2,610 rds) | 1,810.0 ms | 1,050.5 ms | **889.0 ms** | **1.182×** (6/6) | **2.036×** |
| Firefox 162 (SpiderMonkey) | Melee 4p (600 rds) | 753.0 ms | 615.5 ms | **585.5 ms** | **1.051×** (6/6) | **1.286×** |
| Firefox 162 (SpiderMonkey) | Solo (600 traces) | 632.0 ms | 377.5 ms | **343.5 ms** | **1.099×** (6/6) | **1.840×** |

### Deno (V8) multi-hill & fixed-hill results

Nano (25w × 10 rds), Tiny (20w × 8 rds), and LP 8-process (15w × 10 rds), five alternating passes:

| Workload | Rounds / pass | Baseline aMARS | New aMARS | vs Baseline | vs exMARS |
|---|---:|---:|---:|---:|---:|
| Nano duel | 3,000 | 7.5 ms | **6.0 ms** | **1.245×** | **1.613×** |
| Tiny duel | 1,520 | 73.2 ms | **57.1 ms** | **1.282×** | **1.696×** |
| LP (8-proc) duel | 1,050 | 333.8 ms | **317.3 ms** | **1.052×** | **1.298×** |

Fixed-hill builds (`--core 8000 --processes 8000` and `--core 80 --processes 80`) with constant `size`, `limit`, and `span` vs the universal build (interleaved 7-pass A/B in Deno):

| Fixed-hill workload | Universal | Fixed build | Fixed speedup |
|---|---:|---:|---:|
| Standard duel (6w × 30 rds) | 144.4 ms | **136.8 ms** | **1.052×** (7/7) |
| Standard melee 4p (6g × 30 rds) | 167.7 ms | **156.0 ms** | **1.073×** (7/7) |
| Standard solo (6w × 30 traces) | 115.5 ms | **105.0 ms** | **1.114×** (7/7) |
| Nano duel (25w × 10 rds) | 6.2 ms | **6.1 ms** | **1.099×** (6/7) |

### Discarded experiments

| Experiment | Result vs retained engine | Notes |
|---|---|---|
| Out-of-line `call wasm_generic` + `call wasm_scan_blocker` inside hot loop | **0.82–0.90×** (slower) | Wasm x86-64 ABI has no callee-saved registers; placing any `call` inside `loop $turn` caused V8 TurboFan to spill hot loop state across the call. Keeping the interpreter functions 100% leaf is critical. |
| Sentinel cell (`loop $dispatch` inside `loop $turn`) + inline `scan_loop` | **0.72–0.96×** (slower) | Nested loops inside `$turn` added V8 loop-header checks and inverted TurboFan register-allocation weights; conditional-branch queue wrapping also mispredicted on 8-process LP. |
| Chunked outer-loop blocker scan (100% leaf, no per-`MOV.I` `dat` tracking) | **0.967×** duel, **0.995×** melee, **0.805×** Nano, **0.965×** Tiny, **0.957×** LP | Removing per-`MOV.I` `dat` tracking did not overcome the 2-level loop + `stop` register + delayed `dat == 0` exit; x86-64 RFO already fetches `b`'s cache line before `i64.store`, making the `b->in` read cheap once `a->in` is extracted from `i64_a`. |
| Static `.bss` `wasm_core` in `wasm_solo` | **0.73×** Chrome solo, **0.64×** Firefox solo | Regressed solo sharply in both Chrome and Firefox while helping duel and melee; keeping dynamic `core` in `wasm_solo` gave **1.531×** Chrome solo and **1.099×** Firefox solo over baseline. |
| 0-based masked power-of-two queues (`(off + 4) & qmask`) | **1.016×** Deno duel, but **0.978×** Chrome duel, **0.962×** Firefox duel, **0.932×** Firefox melee | Despite beating the earlier pointer-based `Mask` in Deno V8, the extra `queue + off` address addition on every queue load/store regressed both Chrome duel and Firefox duel+melee vs direct queue pointers with `select`. |
| Turn-ahead handler lookup (`next_h` preloaded alongside `next_ip`) | **1.012×** duel (3/7 passes, within noise) | Added `next_h`/`cur_h` locals and `b == next_ip` checks on every `MOV.I`; not worth the extra size/complexity over plain `next_ip` lookahead. |
| Binaryen `wasm-opt -O3` post-pass | **0.988×** duel, **0.989×** melee, **0.968×** solo | Saved only 46 bytes and slightly regressed all three modes in V8. |

### Open ideas

* **Batched hill-scoring export** (`amars_fight_many_pairs` or similar): For RL / evolutionary loops running hundreds of short Nano duels per candidate, looping over opponents inside Wasm avoids per-match JS↔Wasm call and result-object overhead.

## Linear duel queues, chunked tie checks, and repeated placements (2026-12-31)

`Baseline` is the 169,418-byte build above. The new default is 167,478 bytes. Only duels change, including the last two survivors of a melee. The melee and solo loops are the same, apart from the tie fix below.

### Retained changes

1. **Linear queues** (`wasm/duel.py`, `wasm/wasm_bridge.h`, `vendor/exmars/sim.c`): Each duelist has its own buffer, so the hot loop appends without a wrap test. `wasm_duel` returns to C after each chunk of cycles (1/16 of the round, 256 to 4,096), and C moves the queues back to the start of their buffers when space runs low. A warrior adds at most two entries per cycle, so no bounds check is needed. `queue`, `qend` and `dat` no longer occupy locals.
2. **No DAT count in duels**: `MOV.I` no longer reads the overwritten opcode. Between chunks, `wasm_killer` looks for a DAT, DIV or MOD in core and remembers where it found one, so most checks read one cell. Unlike the counter, this also proves ties when DIV or MOD was loaded but has since been overwritten.
3. **Tie check at the process limit**: The loop compares process counts with the remaining cycles only after a successful `SPL`, which a warrior with a full queue never reaches. C now repeats the check between chunks and ends a chunk early when the check could pass.
4. **Repeated placements** (`vendor/exmars/match.c`): Without `LDP` or `STP`, a duel round depends only on the offset and the starting warrior. `mars_match` keeps each result for the rest of the match and reuses it. There are 142 distinct rounds on Nano, 1,522 on Tiny and 15,602 on Standard. The table is used from 16 rounds, and only if there are at least 1/8 as many rounds as offsets. Exact matches never repeat a round.
5. **Separate duel function** (`build.py`): Clang runs `wasm-opt` after linking. It inlined `wasm_duel`, `wasm_melee` and `sim_proper` into one 73 KB function. Exporting `wasm_duel` prevents that for the duel loop. See the note on code placement below.

### Results

Deno 2.9.10, alternating engines match by match. The control is a second copy of the baseline. Values are median speedups over the baseline with the range over passes.

| Workload | Control | New |
|---|---:|---:|
| Standard, 100 rounds | 1.015 (0.97–1.06) | **1.126** (1.09–1.15) |
| LP (8 processes), 100 rounds | 0.982 (0.96–1.02) | **1.080** (1.07–1.08) |
| Tiny, 8 rounds | 1.011 (0.99–1.03) | **1.096** (1.08–1.12) |
| Tiny, 400 rounds | 0.999 (0.99–1.01) | **1.248** (1.22–1.25) |
| Tiny, 1,000 rounds | 1.016 (1.00–1.02) | **1.422** (1.41–1.47) |
| Tiny, 2,000 rounds | 0.991 (0.95–1.00) | **2.000** (1.90–2.02) |
| Nano, 100 rounds | 1.007 (0.99–1.04) | **1.431** (1.39–1.46) |
| Nano, exact | 1.010 (0.99–1.04) | 1.035 (1.01–1.06) |

Four more Standard runs, two of them with `--no-liftoff`, gave 1.17–1.20×.

Browsers, `wasm/serve.mjs path/to/94nop <browser> --all --compare=baseline,control`, medians of six passes in milliseconds. All results matched exMARS.

| Browser | Workload | exMARS | Baseline | Control | New | vs baseline | vs control |
|---|---|---:|---:|---:|---:|---:|---:|
| Chrome 159 | Duel | 1,799.5 | 1,218.2 | 1,198.5 | **1,039.3** | **1.172×** | **1.153×** |
| Chrome 159 | Melee 4p | 870.8 | 642.1 | 607.2 | 590.0 | 1.088× | 1.029× |
| Chrome 159 | Solo | 714.7 | 394.6 | 401.6 | 398.5 | 0.990× | 1.008× |
| Firefox 162 | Duel | 1,811.5 | 894.0 | 878.0 | 861.0 | 1.038× | 1.020× |
| Firefox 162 | Melee 4p | 760.0 | 581.0 | 584.0 | 573.0 | 1.014× | 1.019× |
| Firefox 162 | Solo | 623.0 | 372.0 | 369.0 | 373.0 | 0.997× | 0.989× |

The Firefox gain is small and close to the noise. Melee and solo show no clear change.

### Code placement

Two prototypes that did the same work differed by 8% on Standard, reproducibly. Moving the buffers did not matter: eight builds that shifted them by one to eight pages all ran at 1.04–1.05×. The order in which V8 compiled the functions did. One unchanged binary went from 1.01–1.06× to 1.12–1.16× with `--no-liftoff`, while two others fell from 1.08–1.13× to 1.01–1.02×. Firefox showed a similar spread of about 4% either way. Compare several variants and compile orders before trusting a difference of a few percent.

With the duel loop in its own function, V8 stayed at 1.12–1.20× in every run and both compile orders. Chrome and Firefox ran the merged and separate forms equally fast.

### Smaller steps and discarded experiments

The first three rows were measured on prototypes with the merged function, so placement may account for part of each step.

| Experiment | Standard duel vs baseline | Notes |
|---|---|---|
| Linear queues only | 1.02–1.05× | |
| + no DAT count | 1.04–1.09× | An earlier trial that scanned from an outer loop inside the Wasm function was slower (0.967×). Returning to C keeps the function a single loop. |
| + tie check at the process limit | 1.11–1.14× | |
| Page-aligned queue buffers | same as `malloc` | An early measurement suggested a large gain. That was code placement. |
| Exporting all three loops | 1.15×, duel only 1.17–1.18× | Solo measured 0.94× in Deno, within its noise. |
| Building with `--no-wasm-opt` | 0.96–0.99× | 189 KB. The LLVM assembly relies on `wasm-opt` for local coalescing. |

A new worker reaches full speed in 45–94 ms, so caching compiled code between workers would gain little.

### Checks

State checks passed at `8000/8000`, `800/8` and `80/80`. The check build uses chunks of 7 cycles so that nearly every round moves its queues. Scores matched exMARS in 5,795 matches from seven collections, including P-space and a 55,440-cell hill, and in 382,850 random duels. New tests in `wasm/test.mjs` rebuild long matches from single rounds, check that P-space disables the lookup, and compare early ties with full rounds. They catch a lookup that ignores the starter or P-space, a missing DAT or DIV check, a premature tie, and missing compaction.

### Fix: melee ties in the last cycle

The random tests also found wrong melee scores in the baseline. About 1 in 4,700 matches disagreed with exMARS, all on short hills (the longest had 287 cycles). After an `SPL`, melee declared a tie if `processes * alive > ticks` for every warrior, where `ticks` includes the current turn. In the last cycle that also held for a warrior with one process that had yet to move and could still die.

The other warriors share the `ticks - 1` turns after the current one, so none gets more than `ceil((ticks - 1) / alive)`. The scan now requires more processes than that from each: `(processes - 1) * alive + 1 >= ticks`. The effect needed an `SPL` in the last cycle, so wrong scores should have been very rare on 80,000-cycle hills. Native aMARS only ends duels early and was not affected.

In 1,369,500 random melees with 3 or 4 warriors, mostly on short hills, the previous build got 12,175 wrong and the fixed build none. `wasm/test.mjs` compares early and full melees for 1 to 24 cycles. In Deno, Standard, Tiny and Nano melee ran at 0.99–1.02× of the previous build over 24 passes, within the control's noise. The module is now 167,484 bytes. The timings above predate this fix.

### Reproducing old variants

`wasm/experiments.py` no longer builds every variant. Tail, lean, pipeline, prefetch, compact and address have failed since the 2026-12-29 rewrite, and mask failed its state check. The mask variants no longer generate, because duels have no ring to mask. Check out `5f04fed` to repeat those trials.

### Open ideas

* **Prove ties sooner**: On Standard, 39% of cycles go to rounds with a winner, 18% to rounds that reach the cycle limit, and 43% to rounds that end in an early tie.
* **Keep placement results across matches**: An evolver that scores the same pair again could reuse them.
* **Fixed-hill builds** for the main hills. The measurements above gave 5–10% for duels.
