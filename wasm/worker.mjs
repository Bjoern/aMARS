import { benchmark } from "./benchmark.mjs";
const lines = [];
const log = (...args) => {
  const line = args.join(" ");
  lines.push(line);
  postMessage(line);
};
let ok = false;
try {
  const corpus = await (await fetch("/corpus.json")).json();
  const sweep = 2 * (2 + corpus.variants.length);
  const passes = corpus.long ? sweep * Math.ceil(10 / sweep) : corpus.quick ? 4 : 6;
  const query = new URL(location.href).searchParams;
  const modes = query.has("all") ? ["duel", "melee", "solo"] : [query.has("melee") ? "melee" : "duel"];
  for (const mode of modes) {
    log("Running", mode);
    await benchmark({
      ...corpus,
      mode,
      rounds: (mode === "duel" ? 6 : 20) / (corpus.quick ? 2 : 1),
      passes,
      rotate: corpus.long,
      load: async (url) => (await fetch(url)).arrayBuffer(),
      log,
    });
  }
  ok = true;
} catch (error) {
  log("Failed:", error.message);
} finally {
  if (new URL(location.href).searchParams.has("report")) {
    await fetch("/result", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ browser: navigator.userAgent, ok, lines }),
    });
  }
  close();
}
