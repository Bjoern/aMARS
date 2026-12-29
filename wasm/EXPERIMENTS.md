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
