import { assemble, createFighter } from "./fighter-client.mjs";

const hill = { coreSize: 8000, cycles: 80000, processes: 8000, maxLength: 100, minDistance: 100 };

export async function benchmark(
  {
    mode = "duel",
    files,
    sources,
    rounds,
    passes,
    baseline,
    load,
    log,
    variants = [],
    players = 4,
    rotate = false,
  },
) {
  if (!["duel", "solo", "melee"].includes(mode)) throw Error("Expected duel, melee or solo");
  if (mode === "melee" && files.length < players) throw Error("Need " + players + " warriors");
  if (mode === "melee") log(players, "warriors per match");
  const warriors = await Promise.all(
    sources.map((s) => assemble(s.split("\0")[0], hill, { rounds: mode === "solo" ? 1 : +rounds })),
  );
  const options = { rounds: +rounds, position: 1234 };
  const engines = [];
  try {
    const modules = [
      ["amars", new URL("amars.wasm", import.meta.url)],
      ["exmars", new URL("exmars.wasm", import.meta.url)],
    ];
    if (baseline) modules.push(["previous", baseline]);
    for (const name of variants) modules.push([name, new URL("exp-" + name + ".wasm", import.meta.url)]);
    for (const [name, path] of modules) {
      const sim = name === "amars"
        ? await createFighter(hill)
        : await createFighter(hill, { binary: await load(path) });
      const ids = warriors.map((w) => sim.load(w));
      const groups = ids.map((_, i) =>
        Array.from({ length: players }, (_, d) => ids[(i + d) % ids.length])
      );
      const times = [];
      const run = () => {
        const results = [];
        const start = performance.now();
        if (mode === "solo") {
          for (let r = 0; r < rounds; r++) {
            for (const id of ids) results.push(sim.soloTrace(id, 80000));
          }
        } else if (mode === "melee") {
          for (const group of groups) results.push(sim.fightMany(group, options));
        } else {
          for (let i = 1; i < ids.length; i++) {
            for (let j = 0; j < i; j++) {
              results.push(sim.fight(ids[i], ids[j], options));
            }
          }
        }
        const ms = performance.now() - start;
        return { results, ms };
      };
      engines.push({ name, sim, run, times });
    }
    log(files.join(" "));
    const expected = engines[1].run().results;
    const verify = (actual) => {
      if (actual.length !== expected.length) throw Error("Result count mismatch");
      for (let k = 0; k < actual.length; k++) {
        if (JSON.stringify(actual[k]) !== JSON.stringify(expected[k])) {
          throw Error(mode + " mismatch at result " + k);
        }
      }
    };
    for (const engine of engines) {
      if (engine !== engines[1]) verify(engine.run().results);
    }
    // Each forward/reverse pair starts one position later in long runs.
    const order = [...engines];
    for (let p = 0; p < +passes; p++) {
      if (rotate && p && p % 2 === 0) order.push(order.shift());
      for (const engine of (p % 2 ? [...order].reverse() : order)) {
        const { results, ms } = engine.run();
        verify(results);
        engine.times.push(ms);
      }
      log(engines.map((e) => e.name + " " + e.times.at(-1).toFixed(1) + " ms").join(", "));
    }
    const median = ({ times }) => {
      const t = times.sort((a, b) => a - b);
      return (t[Math.floor(t.length / 2)] + t[Math.floor((t.length - 1) / 2)]) / 2;
    };
    log(mode === "solo" ? expected.length : expected.length * rounds, mode, "rounds per pass");
    for (const engine of engines.slice(1)) {
      if (variants.includes(engine.name)) {
        log(engine.name, "vs amars", (median(engines[0]) / median(engine)).toFixed(3));
      } else {
        log("Median speedup over", engine.name, (median(engine) / median(engines[0])).toFixed(3));
      }
    }
    for (const engine of engines) log(engine.name, "median", median(engine).toFixed(1), "ms");
    log("All", expected.length, mode, "results matched on every pass.");
  } finally {
    for (const e of engines) e.sim.dispose();
  }
}
