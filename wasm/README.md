# aMARS for WebAssembly

[duel.py](duel.py) generates Wasm assembly for duels, melee, and solo tracing. All three use the same Redcode handler generator. C handles assembly, placement, scoring, and the final reduction of trace flags. The separate `--wasm-reference` target uses the bundled exMARS C interpreter for comparison.

## Build and test

Use an Emscripten SDK with a populated sysroot (tested with 4.0.23 on Windows). Set `EMSDK` to the SDK root containing `upstream`. The defaults are `C:/tools/emsdk` on Windows and `~/emsdk` elsewhere. The build uses the SDK's Clang and static libraries directly. Library names can vary across SDK versions.

From the project root run

```sh
python build.py --wasm
deno run -A wasm/test.mjs
```

Keep the generated `amars.wasm` next to [fighter-client.mjs](fighter-client.mjs). These two files implement the persistent exMARS JavaScript fighter API. Replace the client and add the binary in the same directory. Existing imports of `fighter-client.mjs` can stay unchanged. Update any deployment manifest or pinned hashes that name the old files. The client forwards its URL query to the Wasm request for cache versioning.

The old Emscripten loaders expect their own binaries. This package does not replace the separate CLI, tournament or worker APIs. Serve the files over HTTP for browser use. WebAssembly exception handling is required for parser error recovery. Use a worker for long matches since fights are synchronous.

### Using multiple hills on a site

The default module accepts hill settings at runtime. The client fetches and compiles it once per worker, even for concurrent calls. Each fighter has isolated memory. `configure(hill)` changes settings and clears the loaded handles. Assembly calls share a separate parser instance and return independent copies of their results.

For a dedicated hill, `python build.py --wasm --core 800 --processes 8` additionally produces `wasm/amars-c800-p8.wasm`. The generator embeds the core size and process limit as constants. The loader rejects mismatched settings. Pass the selected bytes or compiled module to `createFighter(hill, {binary})`. Assembly still uses the default module. Omitting `--processes` sets it to the core size. These optional builds leave the default module untouched.

Compare that build against the default with `deno run -A wasm/test.mjs wasm/amars-c800-p8.wasm 800 8`.

### Upstream compatibility tests

Run the exMARS `wasm/test-fighter.mjs` in strict mode with the aMARS client and binary. The [runner](test-exmars.py) stages files in a temporary directory. It requires the exMARS and pMARS CLI builds in the exMARS checkout's `dist/wasm`, Python 3 available as `python3`, and the five benchmark collections (nanobm07, tinybm04, psptop50, 94top50 and lp_koenigstuhl). It accepts flat collections and HILL32 subdirectories.

The released exMARS client rejects Nano duel seed 76. The runner updates that one assertion in a temporary copy to check pMARS's first-round wrap to 5 and rejection above 2³⁰. Pass `--unmodified` to reproduce the original suite's failure on this intentional difference. The upstream checkout stays unchanged.

```sh
python wasm/test-exmars.py path/to/exMARS path/to/warriors_public --python-module path/to/exMARS/build/python
```

Omit `--python-module` to let the upstream suite locate or build its Python binding. The CLI modules act as independent references. Missing comparisons fail the run.

## Interpreter

Each 8-byte cell contains two 16-bit fields, the original instruction encoding, and a predecoded handler index. A Wasm `br_table` dispatches common forms directly. The remaining forms go through two addressing-mode switches and an opcode/modifier switch in the same Wasm function. All paths snapshot operands in Redcode evaluation order. `MOV.I` copies the handler with the encoding so self-modifying programs see changes on the next fetch.

Each iteration executes one turn per warrior with separate dispatch sites. Each warrior has a linear queue with its head and tail pointers in Wasm locals. The head advances when fetching a process, and the tail advances when enqueuing one. The loop returns to C after a chunk of cycles. C moves the queues back to the start of their buffers when needed and checks whether a tie is certain, because no DAT, DIV or MOD is left in core or both warriors have more processes than cycles left. STP disables early ties. In matches without P-space, C also reuses the result of a round when its placement and starting warrior repeat.

The generator specializes the 128 most frequently executed forms in [freq.set](freq.set). Specialized `MOV.I` handlers capture the whole source cell with a single `i64.load` before applying postincrement and resolving B, then write it with `i64.store`.

Melee keeps all queues in one ring, counts DAT cells for its early ties, and rotates through a circular list of live warriors. Elimination removes a warrior and adjusts the remaining turn budget. With two survivors the generated duel loop resumes on the next even turn budget, preserving queue pointers, P-space identity, and death order. Solo uses its own queue, records every executed instruction, and marks per-cell reads, writes and addressing side effects. It runs until death or the requested cycle limit.

## Differential tests and timing

```sh
python wasm/check.py
python wasm/check.py --core 800 --processes 8
python wasm/check.py --core 80
python build.py --wasm-reference
deno run -A wasm/bench.mjs path/to/94nop 30 6 6
deno run -A wasm/bench.mjs --melee path/to/94nop 30 20 6
deno run -A wasm/bench.mjs --solo path/to/94nop 30 20 6
```

Each check builds temporary reference and generated modules and compares cumulative hashes after each case. [Duel tests](../tests/check.c) run 32,260 rounds at the requested core and process settings. [Melee tests](melee_check.c) exercise 8,064 cases with 3–36 warriors and [solo tests](../tests/trace.c) exercise 32,484 cases across six hills, including all 15 metrics. These suites check all legal encodings, queues, P-space, and the final core. The bridge rebuilds handler indices for tests that edit core directly.

The benchmark takes a directory of Standard hill warriors, file count, rounds per pair, and pass count. It sorts filenames case-insensitively and uses seed 1234 for every pair. Both modules warm up once. Timed passes alternate order and include the JS match calls, simulation and scoring. Compilation and Redcode assembly are excluded. Each pass must reproduce the reference scores. Speedup is the reference median divided by the aMARS median.

For a three-way comparison, append the path to a previously saved aMARS Wasm module. The benchmark checks its scores and reports the speedup over that version too.

### Browser comparison

After building both modules, start the loopback server and open the printed URL in a browser. Stop the server with Ctrl+C when finished.

```sh
deno run -A wasm/serve.mjs path/to/94nop
```

The page runs [the same benchmark](benchmark.mjs) in a dedicated Web Worker using the first 30 warriors, six rounds per pair and six alternating passes. Add `--all` to the server command for all three modes. Melee uses 30 overlapping groups of four consecutive warriors with wraparound and 20 rounds per group. Solo runs 20 traces of each warrior with an 80,000-cycle limit. All scores and trace fields must match exMARS. The server serves the selected Redcode sources and benchmark assets only on 127.0.0.1. Reload to repeat.

### Scheduler and dispatch experiments

The default module reads the next warrior's queue head before executing the current turn. It fetches the instruction itself after the turn so core writes take effect immediately. Only splits and deaths require a process count update.

See [browser measurements and reproduction commands](EXPERIMENTS.md) for the comparison with the original scheduler, two tail-call implementations and the other experimental builds.

### Earlier three-mode results

Headless Chrome 159 and Firefox 162 on Windows x86-64, using the Standard corpus listed below. Both ran the default 140,111-byte module. All results matched exMARS on all six alternating passes. Timings are medians in milliseconds per pass. The Chrome melee timings varied considerably (627–1,046 ms for aMARS), so treat these as workload-specific measurements.

| Browser | Workload | aMARS | exMARS | Speedup |
| --- | --- | ---: | ---: | ---: |
| Chrome | 2,610 duel rounds | 1,367.9 | 1,790.6 | 1.31× |
| Chrome | 600 four-warrior rounds | 733.9 | 859.1 | 1.17× |
| Chrome | 600 solo traces | 516.9 | 691.6 | 1.34× |
| Firefox | 2,610 duel rounds | 1,075.5 | 1,786.0 | 1.66× |
| Firefox | 600 four-warrior rounds | 683.5 | 766.5 | 1.12× |
| Firefox | 600 solo traces | 350.5 | 633.0 | 1.81× |

### Optimization experiments

* Counting executed encodings over all 435 pairs at three rounds per pair and seed 1234 found 183 distinct forms. The top 128 covered 99.996% of instructions in this sample. Narrowing specialization to those forms cut the three-mode module from 223,480 bytes to 139,984 before adding the melee handoff. Other encodings use the general Wasm handler. This corpus was used for tuning as well as measurement.
* In a six-pass Deno comparison on 1,305 duel rounds, the initial three-mode build took 693 ms. Caching single-process instruction pointers took 805.5 ms, packed ADD/SUB on Standard took 692.5 ms, and checking for two stationary jump loops took 721.5 ms. None was retained.
* Switching to the duel loop at two survivors lowered the median for 720 four-warrior rounds from 888.5 to 856.5 ms. For three-warrior matches with an immediate DAT death, it lowered the median from 472 to 362 ms.
* An exploratory fixed Standard build improved some timings and regressed others. Use the default unless benchmarking a particular hill justifies the extra binary.

### Earlier duel-only results

On Windows x86-64, the in-app Chromium browser (reported Chrome 159) and a fresh Deno 2.9.10 run agreed with their respective exMARS reference on all 435 pairs in every pass. Each pass ran 2,610 rounds per engine. Neither run included the optional third module.

| Runtime | Engine | Six passes (ms) | Median (ms) | aMARS speedup |
| --- | --- | --- | ---: | ---: |
| Chromium worker | aMARS | 1308.3, 1228.5, 1346.8, 1281.9, 1284.1, 1228.3 | 1283.0 | 1.362× |
| Chromium worker | exMARS | 1712.6, 1632.7, 1747.2, 1901.8, 1801.9, 1748.7 | 1748.0 | |
| Deno | aMARS | 1329.7, 1397.9, 1367.4, 1423.9, 1306.5, 1284.9 | 1348.5 | 1.485× |
| Deno | exMARS | 2057.0, 1990.0, 2097.4, 1985.3, 1999.1, 2005.2 | 2002.1 | |

### Headless Firefox and Chrome

These commands run one browser at a time with a temporary profile. The optional last argument specifies the executable. The worker posts the result to the loopback server after timing finishes. The launcher prints the report, stops its browser and removes the profile.

```sh
deno run -A wasm/serve.mjs path/to/94nop firefox
deno run -A wasm/serve.mjs path/to/94nop chromium "C:/Program Files/Google/Chrome/Application/chrome.exe"
```

Windows x86-64, same 30 warriors and Wasm binaries as above. Each row gives medians across six alternating passes of 2,610 rounds per engine. All 435 pair scores matched in every pass.

| Browser in run order | aMARS (ms) | exMARS (ms) | aMARS speedup |
| --- | ---: | ---: | ---: |
| Firefox 162 (SpiderMonkey) | 1171.0 | 1813.5 | 1.549× |
| Chrome 159 (V8) | 1075.1 | 1461.0 | 1.359× |
| Firefox 162 repeat | 1160.0 | 1823.0 | 1.572× |

Chrome ran both engines faster on this machine. Firefox showed a larger relative gain because the gap between browsers was greater for exMARS. The first Firefox run returned a complete report before profile cleanup failed. The repeat verified cleanup with retries for locked files.

### Earlier three-way Standard result

On Windows x86-64 with Deno 2.9.10 (V8 15.8) and Emscripten SDK 4.0.23, the optimized interpreter achieved **1.552×** median throughput over exMARS and **1.247×** over the previous Wasm duel loop. All 435 pairs agreed across six passes. This measures a single local corpus and runtime.

| Engine | Six passes of 2,610 rounds each (ms) | Median (ms) |
| --- | --- | ---: |
| aMARS Wasm | 1293.6, 1247.9, 1412.1, 1415.9, 1313.2, 1344.2 | 1328.7 |
| Previous aMARS Wasm | 1596.5, 1655.4, 1665.9, 1779.3, 1658.3, 1585.7 | 1656.9 |
| exMARS Wasm | 2131.1, 1904.2, 2093.4, 1994.5, 2031.5, 2096.3 | 2062.5 |

The previous build used a single dispatch site and computed the queue tail from the head and process count. Specializing more handlers and duplicating dispatch increased the binary from 84,520 to 143,910 bytes. A separate experiment prefetching the opponent's next process pointer slowed the 20-warrior sample by about 4% and was dropped.

Warriors came from the local exMARS `warriors/94nop` directory in this order (omitting `.red`).

```text
behemot blade candy candy2 cheephalfoff firestorm Fixed harmonysnoot hazylazy herbalavenger
Jaguar jinx machine nPaperII numb olivia pixie procoptodon purifier QuickSilver
recon2 reepicheep rotpendragon rov silvertalon12 sonofvain Stalker thunderstrike uninvited vanquisher2
```

## Example

```js
import { assemble, createFighter } from "./fighter-client.mjs";

const hill = { coreSize: 80, cycles: 800, processes: 80, maxLength: 5, minDistance: 5 };
const fighter = await createFighter(hill);
try {
  const options = { rounds: 5, position: 20 };
  const handles = [];
  for (const code of ["jmp 0", "dat 0,0"]) {
    const warrior = await assemble(";redcode-94\n;assert 1\n" + code + "\nend\n", hill, { rounds: options.rounds });
    if (!warrior.ok) throw new Error(warrior.errors);
    handles.push(fighter.load(warrior));
  }
  console.log(fighter.fight(...handles, options)); // { wins: 5, ties: 0, losses: 0 }
} finally {
  fighter.dispose();
}
```

`validateHill(hill)` returns a frozen copy of the five required settings. `assemble(source, hill, { rounds = 1, icws88 = false } = {})` returns a promise. Use the intended round count for sources that reference `ROUNDS`. Success yields `{ok: true, instructions, start, pin, name, author, warnings}` with six-integer tuples in [amars.h](../amars.h) order and an array of warnings. Parser errors yield `{ok: false, errors, warnings}` with diagnostic strings. Invalid arguments throw or reject.

| Fighter member | Result |
| --- | --- |
| `hill`, `configure(hill)` | Read or replace the settings. Reconfiguration invalidates handles. |
| `load(warrior)`, `unload(handle)` | Load an assembly result to get a reusable handle, or release one |
| `fight(a, b, {rounds, position})` | `{wins, ties, losses}` for a |
| `exact(a, b, {position} = {})` | Same scores plus `rounds` across all legal separations and both starting orders |
| `fightMany(handles, {rounds, position})` | `{results}` with one row per warrior containing deaths then counts for 1 through n survivors |
| `soloTrace(handle, cycles)` | aMARS extension returning the 15 named `amars_trace` counters |
| `setEarlyExit(on)` | Toggle early tie detection, enabled by default |
| `dispose()` | Release the instance and handles |

Position follows the native `-F` seed convention. Omit it or use zero for random placement. All three match methods accept integers from `minDistance` through `2 ** 30` inclusive, even on small cores. Pass the full seed to preserve the sequence across rounds.

The local tests share [placement expectations](../tests/pmars_compat/placements.json) with the native suite. To check them against a pMARS server build with permutation support, run `python tests/pmars_compat/run.py ./aMARS --pmars path/to/pmars` (use `./aMARS.exe` on Windows).
