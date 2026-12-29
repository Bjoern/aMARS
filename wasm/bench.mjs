import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { argv } from "node:process";
import assert from "node:assert/strict";
import { benchmark } from "./benchmark.mjs";

const args = argv.slice(2);
const mode = args[0]?.startsWith("--") ? args.shift().slice(2) : "duel";
const [dir, count = 10, rounds = 20, passes = 5, baseline] = args;
if (!dir) throw Error("Pass a directory of Standard hill .red warriors");
const files = (await readdir(dir)).filter((f) => /\.red$/i.test(f)).sort((a, b) =>
  a.toLowerCase().localeCompare(b.toLowerCase())
).slice(0, +count);
assert(files.length >= 2 && +passes > 0);
const sources = await Promise.all(files.map((f) => readFile(join(dir, f), "utf8")));
await benchmark({ mode, files, sources, rounds, passes, baseline, load: readFile, log: console.log });
